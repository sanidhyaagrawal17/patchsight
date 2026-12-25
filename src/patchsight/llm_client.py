"""Async OpenAI-compatible LLM client with native tools, vision parts, and strict error honesty."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from typing import Any

import httpx
from pydantic import BaseModel, Field

from patchsight.config import ProviderName, Settings
from patchsight.models import TokenUsage
from patchsight.telemetry import calculate_cost_usd

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 502, 503, 504}
_TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL | re.IGNORECASE)
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class LLMProviderError(RuntimeError):
    """Typed error raised when an LLM provider call fails unrecoverably."""

    def __init__(self, provider: str, status_code: int | None, detail: str) -> None:
        self.provider = provider
        self.status_code = status_code
        self.detail = detail
        code_part = f"HTTP {status_code}" if status_code is not None else "no-status"
        super().__init__(f"[{provider}] {code_part}: {detail}")


class ParsedToolCall(BaseModel):
    """Normalized tool call extracted from native `tool_calls` or text fallback."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    raw_arguments: str = ""


class LLMResponse(BaseModel):
    """Structured response returned by `LLMClient.chat`."""

    content: str = ""
    tool_calls: list[ParsedToolCall] = Field(default_factory=list)
    model: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    finish_reason: str | None = None
    used_text_fallback: bool = False


def build_image_content_parts(text: str, base64_pngs: list[str]) -> list[dict[str, Any]]:
    """Build OpenAI-compatible multimodal content parts for vision models (e.g. Nemotron-3.5-Super-VL)."""
    parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for img in base64_pngs:
        cleaned = img.strip()
        if not cleaned:
            continue
        url = cleaned if cleaned.startswith("data:") else f"data:image/png;base64,{cleaned}"
        parts.append({"type": "image_url", "image_url": {"url": url}})
    return parts


def _normalize_tool_dict(obj: dict[str, Any]) -> ParsedToolCall | None:
    name = obj.get("name") or obj.get("tool")
    if not isinstance(name, str) or not name.strip():
        return None
    raw_args = obj.get("arguments", obj.get("args", {}))
    if isinstance(raw_args, str):
        raw_str = raw_args
        try:
            parsed_args = json.loads(raw_args) if raw_args.strip() else {}
        except json.JSONDecodeError:
            parsed_args = {"_raw": raw_args}
    elif isinstance(raw_args, dict):
        parsed_args = raw_args
        raw_str = json.dumps(raw_args)
    else:
        return None

    call_id = str(obj.get("id") or f"call_{uuid.uuid4().hex[:12]}")
    return ParsedToolCall(id=call_id, name=name.strip(), arguments=parsed_args, raw_arguments=raw_str)


def parse_text_tool_calls(text: str) -> list[ParsedToolCall]:
    """Fallback parser for smaller/local models emitting `<tool_call>{...}</tool_call>` or fenced JSON."""
    if not text:
        return []
    calls: list[ParsedToolCall] = []

    matches = _TOOL_CALL_TAG_RE.findall(text)
    if not matches:
        matches = _FENCED_JSON_RE.findall(text)

    for raw in matches:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            parsed = _normalize_tool_dict(obj)
            if parsed is not None:
                calls.append(parsed)
    return calls


class LLMClient:
    """Async OpenAI-compatible chat completions client with retries and cost tracking."""

    def __init__(
        self,
        settings: Settings | None = None,
        provider: ProviderName | str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_sec: float = 90.0,
        max_retries: int = 3,
        backoff_base_sec: float = 0.5,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.provider: ProviderName = self.settings.resolve_provider(provider)
        self.model = self.settings.resolve_model(self.provider, model)
        self.base_url = (base_url or self.settings.resolve_base_url(self.provider)).rstrip("/")
        self.api_key = api_key if api_key is not None else self.settings.resolve_api_key(self.provider)
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self.backoff_base_sec = backoff_base_sec
        self._external_client = http_client is not None
        self._client = http_client or httpx.AsyncClient(timeout=timeout_sec)

    async def aclose(self) -> None:
        if not self._external_client:
            await self._client.aclose()

    async def __aenter__(self) -> "LLMClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _extract_usage(self, payload: dict[str, Any], model_used: str) -> TokenUsage:
        usage_raw = payload.get("usage") or {}
        prompt_tokens = int(usage_raw.get("prompt_tokens") or 0)
        completion_tokens = int(usage_raw.get("completion_tokens") or 0)
        total_tokens = int(usage_raw.get("total_tokens") or (prompt_tokens + completion_tokens))
        details = usage_raw.get("prompt_tokens_details") or {}
        cached_tokens = int(details.get("cached_tokens") or 0)
        cost_usd = calculate_cost_usd(
            model=model_used,
            prompt_tokens=prompt_tokens,
            cached_tokens=cached_tokens,
            completion_tokens=completion_tokens,
        )
        return TokenUsage(
            prompt_tokens=prompt_tokens,
            cached_tokens=cached_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        allow_text_tool_fallback: bool = True,
    ) -> LLMResponse:
        """Send an async `/chat/completions` request.

        Raises `LLMProviderError` on any unrecoverable error (never fabricates fallback responses).
        """
        target_model = model or self.model
        if self.provider != "ollama" and not self.api_key:
            raise LLMProviderError(
                provider=self.provider,
                status_code=None,
                detail=f"Missing API key for provider '{self.provider}'. Set it in environment or .env.",
            )

        body: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            body["tools"] = tools
            if tool_choice is not None:
                body["tool_choice"] = tool_choice
        if max_tokens is not None:
            body["max_tokens"] = max_tokens

        url = f"{self.base_url}/chat/completions"
        last_error: LLMProviderError | None = None

        for attempt in range(self.max_retries + 1):
            start = time.perf_counter()
            try:
                response = await self._client.post(url, headers=self._headers(), json=body)
            except httpx.ReadTimeout as exc:
                last_error = LLMProviderError(self.provider, None, f"Read timeout: {exc}")
                if attempt < self.max_retries:
                    await asyncio.sleep(self.backoff_base_sec * (2**attempt))
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                last_error = LLMProviderError(self.provider, None, f"Network error: {exc}")
                if attempt < self.max_retries:
                    await asyncio.sleep(self.backoff_base_sec * (2**attempt))
                    continue
                raise last_error from exc

            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

            if response.status_code in RETRYABLE_STATUS_CODES:
                detail = response.text[:500]
                last_error = LLMProviderError(self.provider, response.status_code, detail)
                if attempt < self.max_retries:
                    logger.warning(
                        "Retryable HTTP %d from %s (attempt %d/%d)",
                        response.status_code,
                        self.provider,
                        attempt + 1,
                        self.max_retries,
                    )
                    await asyncio.sleep(self.backoff_base_sec * (2**attempt))
                    continue
                raise last_error

            if response.status_code >= 400:
                raise LLMProviderError(self.provider, response.status_code, response.text[:1000])

            try:
                payload = response.json()
            except ValueError as exc:
                raise LLMProviderError(self.provider, response.status_code, f"Invalid JSON response: {exc}") from exc

            choices = payload.get("choices") or []
            if not choices:
                raise LLMProviderError(self.provider, response.status_code, "Response contained no choices.")

            choice = choices[0]
            msg = choice.get("message") or {}
            content_raw = msg.get("content")
            content = content_raw if isinstance(content_raw, str) else ""
            finish_reason = choice.get("finish_reason")
            model_used = str(payload.get("model") or target_model)

            parsed_calls: list[ParsedToolCall] = []
            used_text_fallback = False
            native_calls = msg.get("tool_calls") or []
            for tc in native_calls:
                fn = tc.get("function") or {}
                name = fn.get("name")
                raw_args = fn.get("arguments", "{}")
                if not isinstance(name, str):
                    continue
                if isinstance(raw_args, str):
                    try:
                        args_dict = json.loads(raw_args) if raw_args.strip() else {}
                    except json.JSONDecodeError:
                        args_dict = {"_raw": raw_args}
                    raw_str = raw_args
                elif isinstance(raw_args, dict):
                    args_dict = raw_args
                    raw_str = json.dumps(raw_args)
                else:
                    args_dict = {}
                    raw_str = "{}"
                parsed_calls.append(
                    ParsedToolCall(
                        id=str(tc.get("id") or f"call_{uuid.uuid4().hex[:12]}"),
                        name=name,
                        arguments=args_dict,
                        raw_arguments=raw_str,
                    )
                )

            if not parsed_calls and allow_text_tool_fallback and content:
                fallback_calls = parse_text_tool_calls(content)
                if fallback_calls:
                    parsed_calls = fallback_calls
                    used_text_fallback = True

            usage = self._extract_usage(payload, model_used)
            return LLMResponse(
                content=content,
                tool_calls=parsed_calls,
                model=model_used,
                usage=usage,
                latency_ms=latency_ms,
                finish_reason=finish_reason,
                used_text_fallback=used_text_fallback,
            )

        assert last_error is not None
        raise last_error
