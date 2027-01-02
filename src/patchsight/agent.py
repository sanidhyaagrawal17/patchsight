"""Multi-turn ReAct + multimodal vision + B=2 checkpoint/branching agent for PatchSight."""

from __future__ import annotations

import asyncio
import base64
import inspect
import json
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from patchsight.config import Settings
from patchsight.context import prune_conversation
from patchsight.doc_search import AsyncTavilySearch
from patchsight.llm_client import (
    LLMClient,
    LLMProviderError,
    build_image_content_parts,
)
from patchsight.models import (
    BranchResult,
    RepairReport,
    RepairRequest,
    TokenUsage,
    ToolCallRecord,
    TurnTrace,
    VisualEvidence,
    VisualVerification,
)
from patchsight.sandbox import HardenedSubprocessSandbox, SandboxBackend, create_sandbox
from patchsight.telemetry import TrajectoryRecorder
from patchsight.tools import ToolDispatcher, get_tool_schemas
from patchsight.visual import capture_page_evidence
from patchsight.workspace import RepoWorkspace, WorktreeBranchManager

logger = logging.getLogger(__name__)

EventCallback = Callable[[dict[str, Any]], Awaitable[None] | None]

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)

_SYSTEM_PROMPT = """You are PatchSight, a surgical autonomous software repair agent.

Operating rules:
1. Diagnose the root cause by inspecting the repository with `list_files`, `search_code`, and `read_file`.
2. Make minimal, surgical edits across all relevant files using `edit_file`.
3. Never fabricate test results or claim a fix works without proof.
4. Always call `run_tests` after your latest edit and confirm exit code 0 before calling `finish`.
5. If a visual preview or spec is provided, inspect captured screenshots and fix any reported layout, overflow, clipping, or console defects before finishing.
6. When calling `finish`, include a concise factual summary of the root cause and fix.
"""

_VISUAL_VERIFY_SYSTEM_PROMPT = """You are a strict visual QA verifier for web UI repairs.
Compare the screenshots (if both before and after are provided) against the visual specification and DOM health metrics.
Automated layout/DOM tests have already passed for the candidate patch. Reject (`passed: false`) ONLY if the AFTER screenshot shows a clear visible defect or directly violates `visual_spec` (e.g., overlapping/clipped text, off-screen CTA button, horizontal overflow, broken contrast, or console errors). Do not fail for minor stylistic preferences not mentioned in `visual_spec`.
Respond with ONLY a valid JSON object matching this exact schema:
{"passed": true, "summary": "concise verdict", "defects_found": []}
If any requirement fails or visual/DOM defects remain, set "passed": false and list concrete defects in "defects_found".
"""


def _strip_and_parse_json(raw: str) -> dict[str, Any] | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1).strip()
    else:
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            text = text[first_brace : last_brace + 1]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


_ALLOWED_IMAGE_SUFFIXES: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})


def _load_screenshot_evidence(
    path_str: str,
    *,
    repo_root: Path | None = None,
    strict_repo_boundary: bool = False,
) -> VisualEvidence | None:
    p = Path(path_str)
    if p.suffix.lower() not in _ALLOWED_IMAGE_SUFFIXES:
        logger.warning("Configured screenshot_path has unsupported image suffix: %s", p)
        return None
    try:
        resolved = p.resolve()
    except OSError as exc:
        logger.warning("Configured screenshot_path could not be resolved: %s (%s)", p, exc)
        return None
    if strict_repo_boundary and repo_root is not None:
        if not resolved.is_relative_to(repo_root.resolve()):
            logger.warning(
                "Configured screenshot_path escapes repo_root (%s): %s", repo_root, resolved
            )
            return None
    if not resolved.is_file():
        logger.warning("Configured screenshot_path does not exist: %s", resolved)
        return None
    raw_bytes = resolved.read_bytes()
    return VisualEvidence(
        screenshot_path=str(resolved),
        base64_png=base64.b64encode(raw_bytes).decode("ascii"),
    )


def _format_initial_user_prompt(
    request: RepairRequest,
    *,
    strategy: str,
    prior_attempt_summary: str | None = None,
) -> str:
    parts = [
        f"Problem Statement:\n{request.problem_statement.strip()}",
        f"\nDefault Verification Command: `{request.test_command}`",
    ]
    if request.preview_url:
        parts.append(f"Visual Preview URL: {request.preview_url}")
    if request.visual_spec:
        parts.append(f"Visual Specification:\n{request.visual_spec.strip()}")
    if strategy == "alternative_root_cause":
        parts.append(
            "\nBranch Strategy: Explore an alternative root-cause hypothesis and fix. "
            "You are starting from a clean unmutated repository checkpoint."
        )
    if prior_attempt_summary:
        parts.append(f"\nPrevious Failed Branch Summary:\n{prior_attempt_summary}")
    return "\n\n".join(parts)


def _is_visual_request(request: RepairRequest) -> bool:
    """Return True when the repair request sends or requires visual/image evidence."""
    return bool(request.screenshot_path) or (
        request.enable_vision and bool(request.preview_url or request.visual_spec)
    )


def _should_route_visual_to_host(request: RepairRequest) -> bool:
    """Return True when a task requires local Chromium/Playwright browser execution."""
    if request.enable_vision and (request.preview_url or request.visual_spec):
        return True
    cmd_lower = (request.test_command or "").lower()
    return "playwright" in cmd_lower or "test_layout" in cmd_lower


def _resolve_sandbox_backend(
    settings_backend: str | None,
    request_backend: str | None,
) -> str:
    """Resolve effective sandbox backend while preventing request-level downgrades."""
    pinned = (settings_backend or "auto").strip().lower()
    requested = (request_backend or "auto").strip().lower()
    if pinned != "auto":
        if requested != "auto" and requested != pinned:
            logger.warning(
                "Ignoring request sandbox_backend=%r because operator pinned sandbox_backend=%r.",
                requested,
                pinned,
            )
        return pinned
    return requested


def _summarize_failed_branch(branch: BranchResult) -> str:
    lines = [
        f"Branch `{branch.branch_id}` ({branch.strategy}) failed.",
        f"Reason: {branch.failure_reason or 'unknown'}",
    ]
    if branch.files_modified:
        lines.append(f"Files modified: {', '.join(branch.files_modified)}")
    if branch.sandbox_result is not None:
        lines.append(
            f"Last test exit_code={branch.sandbox_result.exit_code}, passed={branch.sandbox_result.passed}"
        )
        snippet = (branch.sandbox_result.stderr or branch.sandbox_result.stdout).strip()[:400]
        if snippet:
            lines.append(f"Test output snippet:\n{snippet}")
    if branch.visual_verification is not None and not branch.visual_verification.passed:
        lines.append(
            f"Visual verification defects: {branch.visual_verification.defects_found}"
        )
    return "\n".join(lines)


class PatchSightAgent:
    """Autonomous repair agent with tool use, visual verification, and B=2 branching."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        llm_client: LLMClient | None = None,
        sandbox: SandboxBackend | None = None,
        tavily: AsyncTavilySearch | None = None,
        event_callback: EventCallback | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self._injected_llm = llm_client
        self._injected_sandbox = sandbox
        self._injected_tavily = tavily
        self._event_callback = event_callback

    async def _emit(self, event_type: str, **payload: Any) -> None:
        if self._event_callback is None:
            return
        event = {"type": event_type, **payload}
        try:
            result = self._event_callback(event)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:  # pragma: no cover - defensive observer isolation
            logger.warning("Event callback failed for %s: %s", event_type, exc)

    async def verify_visual(
        self,
        before: VisualEvidence | None,
        after: VisualEvidence,
        visual_spec: str,
        *,
        client: LLMClient,
        model: str | None = None,
        provider: str | None = None,
    ) -> VisualVerification:
        """Ask the vision model to judge the rendered UI against the visual spec."""
        pngs: list[str] = []
        image_notes: list[str] = []
        if before is not None and before.base64_png:
            pngs.append(before.base64_png)
            image_notes.append(
                f"Image {len(pngs)} (BEFORE): DOM={json.dumps(before.dom_metrics)}, "
                f"console_errors={before.console_errors}, failed_requests={before.failed_requests}"
            )
        if after.base64_png:
            pngs.append(after.base64_png)
            image_notes.append(
                f"Image {len(pngs)} (AFTER): DOM={json.dumps(after.dom_metrics)}, "
                f"console_errors={after.console_errors}, failed_requests={after.failed_requests}"
            )

        prompt_text = (
            f"Visual Specification:\n{visual_spec.strip() or 'No visual regressions, clipping, overflow, or console errors.'}\n\n"
            "Captured Evidence:\n"
            + ("\n".join(image_notes) if image_notes else "No image bytes available.")
            + "\n\nReturn ONLY JSON: {\"passed\": true|false, \"summary\": \"...\", \"defects_found\": [...]}"
        )

        user_content: Any = (
            build_image_content_parts(prompt_text, pngs) if pngs else prompt_text
        )
        messages = [
            {"role": "system", "content": _VISUAL_VERIFY_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]

        resolved_provider = provider or getattr(client, "provider", None)
        resolved_model = model
        if resolved_provider == "nebius" and "vl" not in (resolved_model or "").lower():
            resolved_model = self.settings.nebius_primary_model

        resp = await client.chat(
            messages,
            model=resolved_model,
            temperature=0.0,
            allow_text_tool_fallback=False,
        )

        parsed = _strip_and_parse_json(resp.content)
        if parsed is None or "passed" not in parsed:
            return VisualVerification(
                passed=False,
                summary="Unparseable vision verdict",
                defects_found=["Vision model did not return valid JSON verdict"],
                model_used=resp.model,
                usage=resp.usage,
            )

        passed = bool(parsed.get("passed"))
        summary = str(parsed.get("summary") or ("Visual check passed." if passed else "Visual check failed."))
        raw_defects = parsed.get("defects_found")
        defects = (
            [str(d) for d in raw_defects]
            if isinstance(raw_defects, list)
            else ([] if not raw_defects else [str(raw_defects)])
        )
        return VisualVerification(
            passed=passed,
            summary=summary,
            defects_found=defects,
            model_used=resp.model,
            usage=resp.usage,
        )

    def _budget_exceeded(self, usage: TokenUsage) -> str | None:
        if self.settings.max_tokens_budget > 0 and usage.total_tokens >= self.settings.max_tokens_budget:
            return f"Token budget exceeded ({usage.total_tokens} >= {self.settings.max_tokens_budget})"
        if self.settings.max_cost_usd > 0 and usage.cost_usd >= self.settings.max_cost_usd:
            return f"Cost budget exceeded (${usage.cost_usd:.6f} >= ${self.settings.max_cost_usd:.6f})"
        return None

    async def _run_branch(
        self,
        *,
        run_id: str,
        branch_id: str,
        strategy: str,
        branch_path: Path,
        request: RepairRequest,
        client: LLMClient,
        sandbox: SandboxBackend,
        tavily: AsyncTavilySearch | None,
        model: str,
        provider: str | None = None,
        initial_before: VisualEvidence | None,
        prior_attempt_summary: str | None,
        run_usage_so_far: TokenUsage,
        artifacts_dir: Path | None,
    ) -> tuple[BranchResult, list[dict[str, Any]], bool]:
        """Execute a single isolated repair branch.

        Returns `(branch_result, message_history, hard_provider_error)`.
        """
        workspace = RepoWorkspace(branch_path)
        dispatcher = ToolDispatcher(
            workspace=workspace,
            sandbox=sandbox,
            default_test_command=request.test_command,
            tavily=tavily,
            enable_vision=request.enable_vision,
            enable_tavily=request.enable_tavily and (tavily is not None),
            sandbox_timeout_sec=self.settings.sandbox_timeout_sec,
            artifacts_dir=artifacts_dir / branch_id if artifacts_dir is not None else None,
        )
        tool_schemas = get_tool_schemas(
            enable_vision=request.enable_vision,
            enable_tavily=request.enable_tavily and (tavily is not None),
        )

        prompt_text = _format_initial_user_prompt(
            request,
            strategy=strategy,
            prior_attempt_summary=prior_attempt_summary,
        )
        initial_user_content: Any
        if initial_before is not None and initial_before.base64_png:
            initial_user_content = build_image_content_parts(
                prompt_text,
                [initial_before.base64_png],
            )
        else:
            initial_user_content = prompt_text

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": initial_user_content},
        ]

        turns: list[TurnTrace] = []
        branch_usage = TokenUsage()
        visual_verification: VisualVerification | None = None
        verified = False
        failure_reason: str | None = None
        hard_provider_error = False

        await self._emit(
            "branch_started",
            run_id=run_id,
            branch_id=branch_id,
            strategy=strategy,
            model=model,
        )

        for turn_idx in range(1, request.max_turns + 1):
            budget_err = self._budget_exceeded(run_usage_so_far + branch_usage)
            if budget_err is not None:
                failure_reason = budget_err
                break

            pruned = prune_conversation(messages)
            try:
                resp = await client.chat(
                    pruned,
                    tools=tool_schemas,
                    model=model,
                    temperature=0.0 if strategy == "minimal_surgical" else 0.2,
                )
            except LLMProviderError as exc:
                failure_reason = str(exc)
                hard_provider_error = True
                break

            turn_usage = resp.usage
            branch_usage = branch_usage + turn_usage
            tool_records: list[ToolCallRecord] = []

            if resp.tool_calls:
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": resp.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": tc.raw_arguments or json.dumps(tc.arguments),
                            },
                        }
                        for tc in resp.tool_calls
                    ],
                }
                messages.append(assistant_msg)

                followup_user_messages: list[dict[str, Any]] = []
                finish_requested = False

                for tc in resp.tool_calls:
                    output_text, record, meta = await dispatcher.execute(tc)
                    tool_records.append(record)

                    if tc.name == "capture_screenshot" and "visual_evidence" in meta:
                        ev: VisualEvidence = meta["visual_evidence"]
                        await self._emit(
                            "visual_captured",
                            run_id=run_id,
                            branch_id=branch_id,
                            stage="after" if dispatcher.has_edited else "before",
                            dom_metrics=ev.dom_metrics,
                            console_errors=list(ev.console_errors),
                            screenshot_b64=ev.base64_png,
                        )
                        if ev.base64_png:
                            followup_user_messages.append(
                                {
                                    "role": "user",
                                    "content": build_image_content_parts(
                                        f"Screenshot and DOM telemetry captured for `{tc.arguments.get('url', '')}`. "
                                        "Inspect it for visual regressions, clipping, or overflow.",
                                        [ev.base64_png],
                                    ),
                                }
                            )

                    if tc.name == "finish" and meta.get("finish_accepted"):
                        needs_visual_gate = request.enable_vision and bool(
                            request.preview_url or request.visual_spec
                        )
                        if needs_visual_gate:
                            after_ev = dispatcher.last_visual_evidence
                            if (
                                after_ev is None or dispatcher.edited_since_last_screenshot
                            ) and request.preview_url:
                                try:
                                    after_ev = await capture_page_evidence(
                                        request.preview_url,
                                        allowed_root=workspace.root,
                                        allow_localhost=True,
                                        allow_raw_html=False,
                                    )
                                    dispatcher.last_visual_evidence = after_ev
                                    dispatcher.captured_screenshots.append(after_ev)
                                    dispatcher.edited_since_last_screenshot = False
                                    await self._emit(
                                        "visual_captured",
                                        run_id=run_id,
                                        branch_id=branch_id,
                                        stage="after",
                                        dom_metrics=after_ev.dom_metrics,
                                        console_errors=list(after_ev.console_errors),
                                        screenshot_b64=after_ev.base64_png,
                                    )
                                except Exception as exc:
                                    logger.warning(
                                        "Post-edit screenshot capture failed for %s: %s",
                                        request.preview_url,
                                        exc,
                                    )

                            if after_ev is not None:
                                try:
                                    vv = await self.verify_visual(
                                        initial_before,
                                        after_ev,
                                        request.visual_spec
                                        or "No visual regressions, clipping, overflow, or console errors.",
                                        client=client,
                                        model=model,
                                        provider=provider,
                                    )
                                except LLMProviderError as exc:
                                    failure_reason = str(exc)
                                    hard_provider_error = True
                                    messages.append(
                                        {
                                            "role": "tool",
                                            "tool_call_id": tc.id,
                                            "name": tc.name,
                                            "content": f"ERROR (LLMProviderError): {exc}",
                                        }
                                    )
                                    break

                                branch_usage = branch_usage + vv.usage
                                turn_usage = turn_usage + vv.usage
                                visual_verification = vv
                                await self._emit(
                                    "visual_verified",
                                    run_id=run_id,
                                    branch_id=branch_id,
                                    verification=vv.model_dump(mode="json"),
                                )

                                if vv.passed:
                                    finish_requested = True
                                else:
                                    record.ok = False
                                    output_text = (
                                        "FINISH REJECTED BY VISUAL VERIFICATION:\n"
                                        f"Summary: {vv.summary}\n"
                                        f"Defects: {json.dumps(vv.defects_found)}\n"
                                        "Fix these visual defects, re-run `run_tests`, and verify again before calling `finish`."
                                    )
                                    if after_ev.base64_png:
                                        followup_user_messages.append(
                                            {
                                                "role": "user",
                                                "content": build_image_content_parts(
                                                    f"Visual verification FAILED. Defects found: {vv.defects_found}. "
                                                    "Please fix them and re-verify.",
                                                    [after_ev.base64_png],
                                                ),
                                            }
                                        )
                            else:
                                record.ok = False
                                finish_requested = False
                                output_text = (
                                    "FINISH REJECTED: Visual evidence is missing or failed to capture. "
                                    "Capture a screenshot or fix the preview URL before calling `finish`."
                                )
                        else:
                            finish_requested = True

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": output_text,
                        }
                    )

                for extra_msg in followup_user_messages:
                    messages.append(extra_msg)

                if finish_requested and (
                    dispatcher.edited_since_last_test
                    or dispatcher.last_sandbox_result is None
                    or not dispatcher.last_sandbox_result.passed
                ):
                    finish_requested = False

                turn_trace = TurnTrace(
                    turn_index=turn_idx,
                    model=resp.model,
                    thought=resp.content or "",
                    tool_calls=tool_records,
                    usage=turn_usage,
                    latency_ms=resp.latency_ms,
                )
                turns.append(turn_trace)
                await self._emit(
                    "turn_completed",
                    run_id=run_id,
                    branch_id=branch_id,
                    turn=turn_trace.model_dump(mode="json"),
                )

                if hard_provider_error:
                    break
                if finish_requested:
                    verified = True
                    break
            else:
                messages.append({"role": "assistant", "content": resp.content or ""})
                turn_trace = TurnTrace(
                    turn_index=turn_idx,
                    model=resp.model,
                    thought=resp.content or "",
                    tool_calls=[],
                    usage=turn_usage,
                    latency_ms=resp.latency_ms,
                )
                turns.append(turn_trace)
                await self._emit(
                    "turn_completed",
                    run_id=run_id,
                    branch_id=branch_id,
                    turn=turn_trace.model_dump(mode="json"),
                )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Please use the provided tools to inspect, edit, run `run_tests`, "
                            "and call `finish` once tests pass."
                        ),
                    }
                )

        if not verified and failure_reason is None:
            if visual_verification is not None and not visual_verification.passed:
                failure_reason = f"Visual verification failed: {visual_verification.summary}"
            elif dispatcher.last_sandbox_result is not None and not dispatcher.last_sandbox_result.passed:
                failure_reason = (
                    f"Max turns ({request.max_turns}) reached with failing tests "
                    f"(exit_code={dispatcher.last_sandbox_result.exit_code})."
                )
            else:
                failure_reason = (
                    f"Max turns ({request.max_turns}) exhausted without verified finish."
                )

        patch_diff = workspace.git_diff()
        files_modified = sorted(dispatcher.modified_files) or workspace.modified_files()

        result = BranchResult(
            branch_id=branch_id,
            strategy=strategy,
            model=model,
            verified=verified,
            patch_diff=patch_diff,
            files_modified=files_modified,
            turns=turns,
            sandbox_result=dispatcher.last_sandbox_result,
            visual_verification=visual_verification,
            total_usage=branch_usage,
            failure_reason=failure_reason,
        )
        await self._emit(
            "branch_completed",
            run_id=run_id,
            branch_id=result.branch_id,
            model=model,
            verified=result.verified,
            files_modified=result.files_modified,
            failure_reason=result.failure_reason,
            sandbox_backend=(
                result.sandbox_result.backend if result.sandbox_result is not None else sandbox.name
            ),
            usage=result.total_usage.model_dump(mode="json"),
        )
        return result, messages, hard_provider_error

    async def run(
        self,
        request: RepairRequest,
        *,
        apply_winner: bool = False,
        trace_output_path: Path | None = None,
        sft_output_path: Path | None = None,
    ) -> RepairReport:
        """Run an end-to-end PatchSight repair session inside isolated worktrees."""
        t0 = time.perf_counter()
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        provider = self.settings.resolve_provider(request.provider)
        primary_model = self.settings.resolve_model(provider, request.model)

        owns_client = self._injected_llm is None
        owns_sandbox = self._injected_sandbox is None
        owns_tavily = (
            self._injected_tavily is None
            and request.enable_tavily
            and bool(self.settings.tavily_api_key)
        )

        client: LLMClient | None = None
        sandbox: SandboxBackend | None = None
        tavily: AsyncTavilySearch | None = None
        branch_mgr: WorktreeBranchManager | None = None

        recorder = TrajectoryRecorder(
            run_id=run_id,
            provider=provider,
            model=primary_model,
            problem_statement=request.problem_statement,
        )

        branches: list[BranchResult] = []
        total_usage = TokenUsage()
        escalated = False
        last_branch_provider_err = False
        artifacts_dir = (
            Path(trace_output_path).parent / f"{run_id}_artifacts"
            if trace_output_path is not None
            else None
        )

        winner: BranchResult | None = None
        try:
            client = self._injected_llm or LLMClient(
                settings=self.settings,
                provider=provider,
                model=primary_model,
            )
            effective_backend = _resolve_sandbox_backend(
                self.settings.sandbox_backend,
                request.sandbox_backend,
            )
            if self._injected_sandbox is not None:
                sandbox = self._injected_sandbox
            elif effective_backend == "auto" and _should_route_visual_to_host(request):
                logger.info(
                    "Routing visual/Playwright task to host HardenedSubprocessSandbox under sandbox_backend='auto'."
                )
                sandbox = HardenedSubprocessSandbox()
            else:
                sandbox = await asyncio.to_thread(
                    create_sandbox,
                    effective_backend,
                    settings=self.settings,
                )

            tavily = self._injected_tavily
            if tavily is None and request.enable_tavily and self.settings.tavily_api_key:
                tavily = AsyncTavilySearch(api_key=self.settings.tavily_api_key)

            branch_mgr = WorktreeBranchManager(request.repo_path)

            await self._emit(
                "run_started",
                run_id=run_id,
                provider=provider,
                model=primary_model,
                routing_strategy=request.routing_strategy,
                enable_branching=request.enable_branching,
                sandbox_backend=sandbox.name,
            )
            initial_before: VisualEvidence | None = None
            if request.enable_vision:
                if request.screenshot_path:
                    initial_before = _load_screenshot_evidence(
                        request.screenshot_path,
                        repo_root=Path(request.repo_path),
                    )
                elif request.preview_url:
                    try:
                        initial_before = await capture_page_evidence(
                            request.preview_url,
                            allowed_root=Path(request.repo_path),
                            allow_localhost=True,
                            allow_raw_html=False,
                        )
                        await self._emit(
                            "visual_captured",
                            run_id=run_id,
                            branch_id="baseline",
                            stage="before",
                            dom_metrics=initial_before.dom_metrics,
                            console_errors=list(initial_before.console_errors),
                            screenshot_b64=initial_before.base64_png,
                        )
                    except Exception as exc:
                        logger.warning(
                            "Initial screenshot capture failed for %s: %s",
                            request.preview_url,
                            exc,
                        )

            async def _execute_branch(
                branch_id: str,
                strategy: str,
                branch_model: str,
                prior_summary: str | None = None,
            ) -> tuple[BranchResult, bool]:
                nonlocal total_usage, last_branch_provider_err
                b_path = branch_mgr.create_branch(branch_id)
                b_res, b_msgs, b_err = await self._run_branch(
                    run_id=run_id,
                    branch_id=branch_id,
                    strategy=strategy,
                    branch_path=b_path,
                    request=request,
                    client=client,
                    sandbox=sandbox,
                    tavily=tavily,
                    model=branch_model,
                    provider=provider,
                    initial_before=initial_before,
                    prior_attempt_summary=prior_summary,
                    run_usage_so_far=total_usage,
                    artifacts_dir=artifacts_dir,
                )
                branches.append(b_res)
                total_usage = total_usage + b_res.total_usage
                recorder.record_branch(b_res, b_msgs)
                last_branch_provider_err = b_err
                return b_res, b_err

            if request.routing_strategy == "single":
                b1_result, b1_provider_err = await _execute_branch(
                    "branch-1",
                    "minimal_surgical",
                    primary_model,
                )
                if (
                    not b1_result.verified
                    and request.enable_branching
                    and self.settings.max_branches >= 2
                    and not b1_provider_err
                    and self._budget_exceeded(total_usage) is None
                ):
                    await _execute_branch(
                        "branch-2",
                        "alternative_root_cause",
                        primary_model,
                        prior_summary=_summarize_failed_branch(b1_result),
                    )
            else:
                fast_model = (
                    self.settings.nebius_fast_model
                    if provider == "nebius"
                    else primary_model
                )
                escalation_model = (
                    request.model
                    if (request.model and request.model != fast_model)
                    else (
                        self.settings.nebius_primary_model
                        if provider == "nebius"
                        else primary_model
                    )
                )

                if _is_visual_request(request) or fast_model == escalation_model:
                    b1_result, b1_provider_err = await _execute_branch(
                        "branch-1",
                        "minimal_surgical",
                        escalation_model,
                    )
                    if (
                        not b1_result.verified
                        and request.enable_branching
                        and self.settings.max_branches >= 2
                        and not b1_provider_err
                        and self._budget_exceeded(total_usage) is None
                    ):
                        await _execute_branch(
                            "branch-2",
                            "alternative_root_cause",
                            escalation_model,
                            prior_summary=_summarize_failed_branch(b1_result),
                        )
                else:
                    # Tier 1 fast pass on fast_model
                    b1_result, b1_provider_err = await _execute_branch(
                        "branch-1",
                        "minimal_surgical",
                        fast_model,
                    )
                    is_auth_err = b1_provider_err and any(
                        code in (b1_result.failure_reason or "")
                        for code in ("HTTP 401", "HTTP 403", "Missing API key")
                    )
                    if (
                        not b1_result.verified
                        and not is_auth_err
                        and self._budget_exceeded(total_usage) is None
                    ):
                        escalated = True
                        await self._emit(
                            "routing_escalated",
                            run_id=run_id,
                            from_model=fast_model,
                            to_model=escalation_model,
                            reason=b1_result.failure_reason,
                        )
                        b2_result, b2_provider_err = await _execute_branch(
                            "branch-2",
                            "minimal_surgical",
                            escalation_model,
                            prior_summary=_summarize_failed_branch(b1_result),
                        )
                        if (
                            not b2_result.verified
                            and request.enable_branching
                            and self.settings.max_branches >= 2
                            and not b2_provider_err
                            and self._budget_exceeded(total_usage) is None
                        ):
                            await _execute_branch(
                                "branch-3",
                                "alternative_root_cause",
                                escalation_model,
                                prior_summary=_summarize_failed_branch(b2_result),
                            )

            winner = next((b for b in branches if b.verified), None)
            if apply_winner and winner is not None and winner.patch_diff.strip():
                applied = branch_mgr.apply_patch_to_base(winner.patch_diff)
                if not applied:
                    logger.warning(
                        "Verified patch from %s could not be applied cleanly to base repo.",
                        winner.branch_id,
                    )

        finally:
            if branch_mgr is not None:
                try:
                    branch_mgr.cleanup_all()
                except Exception as exc:
                    logger.warning("Failed to clean up worktree branches: %s", exc)
            if owns_sandbox and sandbox is not None:
                try:
                    await sandbox.aclose()
                except Exception as exc:
                    logger.warning("Failed to close sandbox %s: %s", sandbox.name, exc)
            if owns_client and client is not None:
                try:
                    await client.aclose()
                except Exception as exc:
                    logger.warning("Failed to close LLM client: %s", exc)
            if owns_tavily and tavily is not None:
                try:
                    await tavily.aclose()
                except Exception as exc:
                    logger.warning("Failed to close Tavily client: %s", exc)

        if trace_output_path is not None:
            recorder.save_json(trace_output_path)
        if sft_output_path is not None:
            recorder.export_sft_jsonl(sft_output_path, verified_only=True)

        total_duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        models_used: list[str] = []
        seen_models: set[str] = set()
        for b in branches:
            candidates = [b.model, *(t.model for t in b.turns)]
            if b.visual_verification is not None and b.visual_verification.model_used:
                candidates.append(b.visual_verification.model_used)
            for candidate in candidates:
                cleaned = (candidate or "").strip()
                if cleaned and cleaned not in seen_models:
                    seen_models.add(cleaned)
                    models_used.append(cleaned)

        if request.routing_strategy == "single":
            report_model = primary_model
        elif len(models_used) > 1:
            report_model = " -> ".join(models_used)
        elif models_used:
            report_model = models_used[0]
        else:
            report_model = primary_model

        if winner is not None:
            status = "verified"
            verified = True
            winning_branch_id = winner.branch_id
            patch_diff = winner.patch_diff
            summary = f"Verified fix produced by {winner.branch_id} ({winner.strategy})."
            failure_taxonomy = None
        elif last_branch_provider_err:
            status = "error"
            verified = False
            winning_branch_id = None
            patch_diff = ""
            last_reason = branches[-1].failure_reason if branches else "LLM provider error"
            summary = f"Repair aborted due to provider error: {last_reason}"
            failure_taxonomy = "provider_error"
        else:
            status = "failed"
            verified = False
            winning_branch_id = None
            patch_diff = ""
            last_reason = branches[-1].failure_reason if branches else "No branch succeeded"
            summary = f"Repair failed after {len(branches)} branch(es): {last_reason}"
            if last_reason and "budget" in last_reason.lower():
                failure_taxonomy = "budget_exhausted"
            elif last_reason and "visual verification" in last_reason.lower():
                failure_taxonomy = "visual_verification_failed"
            elif branches and branches[-1].sandbox_result is not None and not branches[-1].sandbox_result.passed:
                failure_taxonomy = "tests_failed"
            else:
                failure_taxonomy = "max_turns_exhausted"

        report = RepairReport(
            run_id=run_id,
            status=status,
            verified=verified,
            winning_branch_id=winning_branch_id,
            patch_diff=patch_diff,
            summary=summary,
            branches=branches,
            total_usage=total_usage,
            total_duration_ms=total_duration_ms,
            provider=provider,
            model=report_model,
            routing_strategy=request.routing_strategy,
            escalated=escalated,
            models_used=models_used,
            failure_taxonomy=failure_taxonomy,
        )
        await self._emit(
            "run_completed",
            run_id=run_id,
            report=report.model_dump(mode="json"),
        )
        return report
