"""Unit tests for Wave 1A core infrastructure (LLM client, telemetry, context, doc search)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from patchsight.config import MODEL_PRICING_PER_1M, Settings
from patchsight.context import compact_tool_output, prune_conversation, strip_old_images
from patchsight.doc_search import LANGUAGE_DOMAINS, TAVILY_SEARCH_URL, AsyncTavilySearch
from patchsight.llm_client import (
    LLMClient,
    LLMProviderError,
    build_image_content_parts,
    parse_text_tool_calls,
)
from patchsight.models import BranchResult, TokenUsage, TurnTrace
from patchsight.telemetry import TrajectoryRecorder, calculate_cost_usd


def test_nebius_cost_math_including_cached_tokens() -> None:
    # nvidia/Nemotron-3.5-Super-VL: (0.30, 0.06, 0.90) per 1M tokens
    # 1M total prompt (400k cached + 600k uncached), 200k completion
    # = 0.6 * 0.30 + 0.4 * 0.06 + 0.2 * 0.90 = 0.18 + 0.024 + 0.18 = 0.384
    cost = calculate_cost_usd("nvidia/Nemotron-3.5-Super-VL", 1_000_000, 400_000, 200_000)
    assert cost == pytest.approx(0.384, abs=1e-9)

    # deepseek-ai/DeepSeek-V4.1-Flash-1017: (0.30, 0.006, 1.20)
    ds_cost = calculate_cost_usd("deepseek-ai/DeepSeek-V4.1-Flash-1017", 1_000_000, 500_000, 100_000)
    # 0.5 * 0.30 + 0.5 * 0.006 + 0.1 * 1.20 = 0.15 + 0.003 + 0.12 = 0.273
    assert ds_cost == pytest.approx(0.273, abs=1e-9)

    # Local ollama/* is always free
    assert calculate_cost_usd("ollama/qwen2.5-coder:7b", 500_000, 0, 100_000) == 0.0
    assert "nvidia/Nemotron-3_5-Lightning" in MODEL_PRICING_PER_1M
    assert "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast" in MODEL_PRICING_PER_1M
    assert "zai-org/GLM-5.3-Flash" in MODEL_PRICING_PER_1M
    assert "Qwen/Qwen3-30B-A3B-Instruct-2507" in MODEL_PRICING_PER_1M
    assert "openai/gpt-oss-120b" in MODEL_PRICING_PER_1M


def test_build_image_content_parts() -> None:
    parts = build_image_content_parts("Inspect layout bug", ["iVBORw0KGgo=", "data:image/png;base64,AAAA"])
    assert parts[0] == {"type": "text", "text": "Inspect layout bug"}
    assert parts[1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}}
    assert parts[2] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}


def test_parse_text_tool_calls_xml_and_fenced() -> None:
    xml_text = '<tool_call>{"name": "read_file", "arguments": {"path": "src/app.py"}}</tool_call>'
    calls = parse_text_tool_calls(xml_text)
    assert len(calls) == 1
    assert calls[0].name == "read_file"
    assert calls[0].arguments == {"path": "src/app.py"}

    fenced_text = 'Here is my action:\n```json\n{"name": "run_tests", "arguments": {"cmd": "pytest"}}\n```'
    calls2 = parse_text_tool_calls(fenced_text)
    assert len(calls2) == 1
    assert calls2[0].name == "run_tests"
    assert calls2[0].arguments == {"cmd": "pytest"}


@respx.mock
async def test_llm_client_native_tools_and_cached_usage() -> None:
    route = respx.post("https://api.tokenfactory.nebius.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "nvidia/Nemotron-3.5-Super-VL",
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": "Checking file first.",
                            "tool_calls": [
                                {
                                    "id": "call_123",
                                    "type": "function",
                                    "function": {
                                        "name": "read_file",
                                        "arguments": '{"path": "main.py"}',
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 1000,
                    "completion_tokens": 100,
                    "total_tokens": 1100,
                    "prompt_tokens_details": {"cached_tokens": 500},
                },
            },
        )
    )

    settings = Settings(nebius_api_key="test-key")
    async with LLMClient(settings=settings, provider="nebius") as client:
        resp = await client.chat(
            messages=[
                {
                    "role": "user",
                    "content": build_image_content_parts("Fix header", ["abc123"]),
                }
            ],
            tools=[{"type": "function", "function": {"name": "read_file", "parameters": {}}}],
        )

    assert route.called
    sent_payload = json.loads(route.calls.last.request.content.decode("utf-8"))
    assert sent_payload["messages"][0]["content"][1]["type"] == "image_url"
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].id == "call_123"
    assert resp.tool_calls[0].arguments == {"path": "main.py"}
    assert resp.used_text_fallback is False
    assert resp.usage.cached_tokens == 500
    assert resp.usage.cost_usd == pytest.approx(
        calculate_cost_usd("nvidia/Nemotron-3.5-Super-VL", 1000, 500, 100), abs=1e-9
    )


@respx.mock
async def test_llm_client_retries_on_429_then_succeeds() -> None:
    route = respx.post("https://api.tokenfactory.nebius.com/v1/chat/completions").mock(
        side_effect=[
            httpx.Response(429, text="rate limited"),
            httpx.Response(
                200,
                json={
                    "model": "nvidia/Nemotron-3_5-Lightning",
                    "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                },
            ),
        ]
    )

    settings = Settings(nebius_api_key="test-key")
    async with LLMClient(settings=settings, provider="nebius", backoff_base_sec=0.001, max_retries=2) as client:
        resp = await client.chat(messages=[{"role": "user", "content": "hi"}])

    assert route.call_count == 2
    assert resp.content == "ok"


@respx.mock
async def test_llm_client_fail_closed_no_fake_fallback() -> None:
    respx.post("https://api.tokenfactory.nebius.com/v1/chat/completions").mock(
        return_value=httpx.Response(401, text="invalid api key")
    )

    settings = Settings(nebius_api_key="bad-key")
    async with LLMClient(settings=settings, provider="nebius", max_retries=0) as client:
        with pytest.raises(LLMProviderError) as exc_info:
            await client.chat(messages=[{"role": "user", "content": "fix bug"}])

    assert exc_info.value.provider == "nebius"
    assert exc_info.value.status_code == 401
    assert "invalid api key" in exc_info.value.detail


def test_compact_tool_output_head_tail() -> None:
    long_text = "HEAD_" + ("X" * 5000) + "_TAIL"
    compacted = compact_tool_output(long_text, max_chars=500)
    assert len(compacted) <= 500
    assert compacted.startswith("HEAD_")
    assert compacted.endswith("_TAIL")
    assert "chars omitted" in compacted
    assert compact_tool_output("short", max_chars=500) == "short"


def test_prune_conversation_preserves_anchors_and_tail() -> None:
    messages: list[dict[str, object]] = [
        {"role": "system", "content": "You are PatchSight."},
        {"role": "user", "content": "Initial problem statement."},
    ]
    for i in range(20):
        messages.append({"role": "tool", "name": "read_file", "content": f"FILE_{i}_" + ("A" * 5000)})
    for i in range(6):
        messages.append({"role": "assistant", "content": f"TAIL_{i}"})

    pruned = prune_conversation(messages, max_messages=14, max_chars_total=15000, keep_tail=6)
    assert pruned[0]["content"] == "You are PatchSight."
    assert pruned[1]["content"] == "Initial problem statement."
    assert [m["content"] for m in pruned[-6:]] == [f"TAIL_{i}" for i in range(6)]
    assert len(pruned) <= 14


def test_prune_conversation_no_orphaned_tool_messages_and_strict_budget() -> None:
    messages: list[dict[str, object]] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "problem"},
    ]
    for i in range(6):
        call_id = f"call_{i}"
        messages.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {"name": "read_file", "arguments": "{}"},
                    }
                ],
            }
        )
        messages.append(
            {
                "role": "tool",
                "tool_call_id": call_id,
                "name": "read_file",
                "content": f"RESULT_{i}",
            }
        )

    pruned = prune_conversation(messages, max_messages=9, max_chars_total=90000, keep_tail=5)
    assert len(pruned) <= 9
    assert pruned[0]["role"] == "system"
    assert pruned[1]["role"] == "user"

    # Verify zero orphaned tool messages and every assistant(tool_calls) has its matching tool reply
    open_ids: set[str] = set()
    for msg in pruned:
        role = msg.get("role")
        if role == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:  # type: ignore[index]
                open_ids.add(tc["id"])
        elif role == "tool":
            tc_id = str(msg.get("tool_call_id"))
            assert tc_id in open_ids, f"Orphaned tool message found: {msg}"
            open_ids.remove(tc_id)
    assert not open_ids, f"Unanswered tool_calls found: {open_ids}"


def test_settings_nebius_ai_project_not_hardcoded() -> None:
    settings = Settings(_env_file=None)
    assert settings.nebius_ai_project == ""
    assert settings.max_tokens_budget == 200000
    assert settings.max_cost_usd == pytest.approx(0.50)


def test_strip_old_images_keeps_newest_and_preserves_input() -> None:
    img1 = {"type": "image_url", "image_url": {"url": "data:image/png;base64,OLD1"}}
    img2 = {"type": "image_url", "image_url": {"url": "data:image/png;base64,OLD2"}}
    img3 = {"type": "image_url", "image_url": {"url": "data:image/png;base64,NEW3"}}
    messages: list[dict[str, object]] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": [{"type": "text", "text": "before"}, img1]},
        {"role": "assistant", "content": "checking"},
        {"role": "user", "content": [{"type": "text", "text": "mid"}, img2]},
        {"role": "user", "content": [{"type": "text", "text": "after"}, img3]},
    ]

    stripped = strip_old_images(messages, keep_last_n=1)

    # Original list and nested content lists must not be mutated
    assert messages[1]["content"][1] == img1  # type: ignore[index]
    assert messages[3]["content"][1] == img2  # type: ignore[index]
    assert messages[4]["content"][1] == img3  # type: ignore[index]

    # Stripped copy preserves text and keeps only the newest image
    assert stripped[1]["content"] == [
        {"type": "text", "text": "before"},
        {"type": "text", "text": "[prior screenshot omitted to preserve token budget]"},
    ]
    assert stripped[3]["content"] == [
        {"type": "text", "text": "mid"},
        {"type": "text", "text": "[prior screenshot omitted to preserve token budget]"},
    ]
    assert stripped[4]["content"] == [{"type": "text", "text": "after"}, img3]

    # prune_conversation also strips old images deterministically
    pruned = prune_conversation(messages)
    assert pruned[1]["content"][1]["type"] == "text"  # type: ignore[index]
    assert pruned[3]["content"][1]["type"] == "text"  # type: ignore[index]
    assert pruned[4]["content"][1] == img3  # type: ignore[index]


def test_trajectory_recorder_json_and_sft_jsonl(tmp_path: Path) -> None:
    recorder = TrajectoryRecorder(
        run_id="run-001",
        provider="nebius",
        model="nvidia/Nemotron-3.5-Super-VL",
        problem_statement="Fix division by zero",
    )
    usage = TokenUsage(prompt_tokens=100, cached_tokens=20, completion_tokens=50, total_tokens=150, cost_usd=0.001)
    turn = TurnTrace(turn_index=0, model="nvidia/Nemotron-3.5-Super-VL", thought="Inspecting", usage=usage)
    good_branch = BranchResult(
        branch_id="b1",
        strategy="minimal",
        verified=True,
        patch_diff="--- a\n+++ b\n",
        files_modified=["app.py"],
        turns=[turn],
        total_usage=usage,
    )
    bad_branch = BranchResult(
        branch_id="b2",
        strategy="refactor",
        verified=False,
        failure_reason="tests failed",
        total_usage=usage,
    )

    msgs_good = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "fix"},
        {"role": "assistant", "content": "done"},
    ]
    recorder.record_branch(good_branch, messages=msgs_good)
    recorder.record_branch(bad_branch, messages=[{"role": "user", "content": "bad"}])

    json_path = recorder.save_json(tmp_path / "traj.json")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["run_id"] == "run-001"
    assert len(data["branches"]) == 2
    assert data["total_usage"]["total_tokens"] == 300

    sft_path = tmp_path / "sft.jsonl"
    written = recorder.export_sft_jsonl(sft_path, verified_only=True)
    assert written == 1
    lines = sft_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == {"messages": msgs_good}


@respx.mock
async def test_async_tavily_search_domains_and_graceful_errors() -> None:
    route = respx.post(TAVILY_SEARCH_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "FastAPI Docs",
                        "url": "https://fastapi.tiangolo.com/tutorial/",
                        "content": "FastAPI tutorial snippet",
                        "score": 0.95,
                    }
                ]
            },
        )
    )

    async with AsyncTavilySearch(api_key="tvly-test") as tavily:
        results = await tavily.search("fastapi dependency injection", language="python")

    assert route.called
    sent = json.loads(route.calls.last.request.content.decode("utf-8"))
    assert sent["include_domains"] == LANGUAGE_DOMAINS["python"]
    assert len(results) == 1
    assert results[0].url == "https://fastapi.tiangolo.com/tutorial/"

    # Missing key -> empty list
    async with AsyncTavilySearch(api_key="") as tavily_no_key:
        assert await tavily_no_key.search("test") == []

    # HTTP error -> graceful empty list (never fake static docs)
    respx.post(TAVILY_SEARCH_URL).mock(return_value=httpx.Response(500, text="server error"))
    async with AsyncTavilySearch(api_key="tvly-test") as tavily_err:
        assert await tavily_err.search("test") == []
