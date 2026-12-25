"""Deterministic async unit tests for visual fix, ToolDispatcher, and PatchSightAgent."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from patchsight.agent import PatchSightAgent
from patchsight.config import Settings
from patchsight.llm_client import LLMProviderError, LLMResponse, ParsedToolCall
from patchsight.models import RepairRequest, TokenUsage, VisualEvidence
from patchsight.sandbox import HardenedSubprocessSandbox
from patchsight.tools import ToolDispatcher, get_tool_schemas
from patchsight.visual import capture_page_evidence
from patchsight.workspace import RepoWorkspace


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _init_buggy_multifile_repo(repo_dir: Path) -> Path:
    """Create a tiny git-initialized multi-file Python repo with a real bug."""
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "math_ops.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a - b\n",
        encoding="utf-8",
    )
    (repo_dir / "service.py").write_text(
        "from math_ops import add\n\n"
        "def compute_total(x: int, y: int) -> int:\n"
        "    return add(x, y) * 1\n",
        encoding="utf-8",
    )
    (repo_dir / "test_service.py").write_text(
        "from service import compute_total\n\n"
        "def test_compute_total():\n"
        "    assert compute_total(2, 3) == 5\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@local"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init buggy repo"], cwd=str(repo_dir), check=True, capture_output=True)
    return repo_dir


def _test_cmd() -> str:
    return f'"{sys.executable}" -m pytest -q'


class MockLLMClient:
    """Scripted async LLMClient double that raises if called unexpectedly."""

    def __init__(self, responses: list[LLMResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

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
        self.calls.append(
            {
                "messages": messages,
                "tools": tools,
                "model": model,
                "temperature": temperature,
            }
        )
        if not self._responses:
            raise AssertionError("MockLLMClient ran out of scripted responses")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def aclose(self) -> None:
        return None


def _resp_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    call_id: str = "call_1",
    model: str = "nvidia/Nemotron-3.5-Super-VL",
    usage: TokenUsage | None = None,
    thought: str = "",
) -> LLMResponse:
    return LLMResponse(
        content=thought,
        tool_calls=[
            ParsedToolCall(
                id=call_id,
                name=name,
                arguments=arguments,
                raw_arguments=json.dumps(arguments),
            )
        ],
        model=model,
        usage=usage
        or TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120, cost_usd=0.0001),
        latency_ms=12.5,
        finish_reason="tool_calls",
    )


def _resp_text(
    content: str,
    *,
    model: str = "nvidia/Nemotron-3.5-Super-VL",
    usage: TokenUsage | None = None,
) -> LLMResponse:
    return LLMResponse(
        content=content,
        tool_calls=[],
        model=model,
        usage=usage
        or TokenUsage(prompt_tokens=50, completion_tokens=20, total_tokens=70, cost_usd=0.00005),
        latency_ms=8.0,
        finish_reason="stop",
    )


# ---------------------------------------------------------------------------
# 1. visual.py viewport dict fix
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_capture_page_evidence_viewport_is_dict(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake_png = b"\x89PNG\r\n\x1a\nfake"

    class FakePage:
        def on(self, event: str, handler: Any) -> None:
            pass

        async def route(self, pattern: str, handler: Any) -> None:
            pass

        async def goto(self, url: str, wait_until: str = "networkidle") -> None:
            pass

        async def wait_for_timeout(self, ms: int) -> None:
            pass

        async def evaluate(self, js: str) -> dict[str, Any]:
            return {"horizontal_overflow": False}

        async def screenshot(self, full_page: bool = False, type: str = "png") -> bytes:
            return fake_png

    class FakeBrowser:
        async def new_page(self, viewport: dict[str, int]) -> FakePage:
            assert viewport == {"width": 1024, "height": 768}
            return FakePage()

        async def close(self) -> None:
            pass

    class FakeChromium:
        async def launch(self, headless: bool = True) -> FakeBrowser:
            return FakeBrowser()

    class FakePlaywright:
        def __init__(self) -> None:
            self.chromium = FakeChromium()

    class FakeCM:
        async def __aenter__(self) -> FakePlaywright:
            return FakePlaywright()

        async def __aexit__(self, *args: object) -> None:
            pass

    fake_pkg = types.ModuleType("playwright")
    fake_async_api = types.ModuleType("playwright.async_api")
    fake_async_api.async_playwright = lambda: FakeCM()  # type: ignore[attr-defined]
    fake_pkg.async_api = fake_async_api  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright", fake_pkg)
    monkeypatch.setitem(sys.modules, "playwright.async_api", fake_async_api)

    out_png = tmp_path / "shot.png"
    evidence = await capture_page_evidence(
        "http://127.0.0.1:8080",
        viewport=(1024, 768),
        output_path=out_png,
        wait_ms=0,
    )
    assert evidence.viewport == {"width": 1024, "height": 768}
    assert isinstance(evidence.viewport, dict)
    assert evidence.base64_png == base64.b64encode(fake_png).decode("ascii")
    assert out_png.exists()


# ---------------------------------------------------------------------------
# 2. ToolDispatcher & schemas
# ---------------------------------------------------------------------------


def test_get_tool_schemas_toggles() -> None:
    all_names = [s["function"]["name"] for s in get_tool_schemas(True, True)]
    assert "capture_screenshot" in all_names
    assert "search_docs" in all_names
    assert "finish" in all_names

    core_names = [s["function"]["name"] for s in get_tool_schemas(False, False)]
    assert "capture_screenshot" not in core_names
    assert "search_docs" not in core_names
    assert {"list_files", "search_code", "read_file", "edit_file", "run_tests", "finish"} == set(core_names)

    run_tests_schema = next(s for s in get_tool_schemas(False, False) if s["function"]["name"] == "run_tests")
    assert "command" not in run_tests_schema["function"]["parameters"]["properties"]


@pytest.mark.asyncio
async def test_run_tests_rejects_llm_command_override(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    ws = RepoWorkspace(repo)
    dispatcher = ToolDispatcher(
        workspace=ws,
        sandbox=HardenedSubprocessSandbox(),
        default_test_command=_test_cmd(),
        enable_vision=False,
        enable_tavily=False,
    )
    out, rec, _ = await dispatcher.execute(
        ParsedToolCall(
            id="ovr_1",
            name="run_tests",
            arguments={"command": f'"{sys.executable}" -c "pass"'},
        )
    )
    assert rec.ok is False
    assert "override" in out.lower() or "overriding" in out.lower()
    assert dispatcher.last_sandbox_result is None


@pytest.mark.asyncio
async def test_tool_dispatcher_security_and_fail_closed_finish(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    ws = RepoWorkspace(repo)
    sandbox = HardenedSubprocessSandbox()
    dispatcher = ToolDispatcher(
        workspace=ws,
        sandbox=sandbox,
        default_test_command=_test_cmd(),
        enable_vision=False,
        enable_tavily=False,
    )

    # Path traversal blocked cleanly
    out, rec, _ = await dispatcher.execute(
        ParsedToolCall(id="c1", name="read_file", arguments={"path": "../../etc/passwd"})
    )
    assert rec.ok is False
    assert "ERROR" in out

    # Finish rejected before any run_tests
    out, rec, meta = await dispatcher.execute(
        ParsedToolCall(id="c2", name="finish", arguments={"summary": "done"})
    )
    assert rec.ok is False
    assert meta["finish_accepted"] is False
    assert "run_tests" in out

    # run_tests fails initially
    out, rec, _ = await dispatcher.execute(
        ParsedToolCall(id="c3", name="run_tests", arguments={})
    )
    assert rec.ok is False
    assert dispatcher.last_sandbox_result is not None
    assert dispatcher.last_sandbox_result.passed is False

    # Finish rejected when last test failed
    out, rec, meta = await dispatcher.execute(
        ParsedToolCall(id="c4", name="finish", arguments={"summary": "done"})
    )
    assert rec.ok is False
    assert meta["finish_accepted"] is False

    # Edit fixes the bug
    out, rec, meta = await dispatcher.execute(
        ParsedToolCall(
            id="c5",
            name="edit_file",
            arguments={
                "path": "math_ops.py",
                "old_str": "return a - b",
                "new_str": "return a + b",
            },
        )
    )
    assert rec.ok is True
    assert dispatcher.has_edited is True
    assert dispatcher.edited_since_last_test is True
    assert "math_ops.py" in dispatcher.modified_files

    # run_tests now passes
    out, rec, _ = await dispatcher.execute(
        ParsedToolCall(id="c6", name="run_tests", arguments={})
    )
    assert rec.ok is True
    assert dispatcher.last_sandbox_result.passed is True
    assert dispatcher.edited_since_last_test is False

    # Edit again AFTER passing test -> finish MUST be rejected
    _, rec, _ = await dispatcher.execute(
        ParsedToolCall(
            id="c7",
            name="edit_file",
            arguments={
                "path": "service.py",
                "old_str": "return add(x, y) * 1",
                "new_str": "return add(x, y)",
            },
        )
    )
    assert rec.ok is True
    assert dispatcher.edited_since_last_test is True

    out, rec, meta = await dispatcher.execute(
        ParsedToolCall(id="c8", name="finish", arguments={"summary": "cleaned up"})
    )
    assert rec.ok is False
    assert meta["finish_accepted"] is False
    assert "after the last" in out

    # Re-run tests and finish succeeds
    _, rec, _ = await dispatcher.execute(
        ParsedToolCall(id="c9", name="run_tests", arguments={})
    )
    assert rec.ok is True

    out, rec, meta = await dispatcher.execute(
        ParsedToolCall(id="c10", name="finish", arguments={"summary": "Fixed add() and cleaned service.py"})
    )
    assert rec.ok is True
    assert meta["finish_accepted"] is True


# ---------------------------------------------------------------------------
# 3. PatchSightAgent happy path (apply_winner=False & True)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_agent_happy_path_isolation_and_apply_winner(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    events: list[dict[str, Any]] = []

    def make_mock() -> MockLLMClient:
        return MockLLMClient(
            [
                _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="t1"),
                _resp_tool("run_tests", {}, call_id="t2"),
                _resp_tool("finish", {"summary": "Fixed subtraction bug in math_ops.py"}, call_id="t3"),
            ]
        )

    settings = Settings(max_turns=6, max_branches=2)
    agent = PatchSightAgent(
        settings=settings,
        llm_client=make_mock(),
        sandbox=HardenedSubprocessSandbox(),
        event_callback=lambda e: events.append(e),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="compute_total(2, 3) returns -1 instead of 5",
        enable_vision=False,
        enable_tavily=False,
    )

    trace_path = tmp_path / "trace.json"
    sft_path = tmp_path / "sft.jsonl"
    report = await agent.run(
        req,
        apply_winner=False,
        trace_output_path=trace_path,
        sft_output_path=sft_path,
    )

    assert report.status == "verified"
    assert report.verified is True
    assert report.winning_branch_id == "branch-1"
    assert len(report.branches) == 1  # short-circuited
    assert "return a + b" in report.patch_diff
    # Base repo MUST be untouched when apply_winner=False
    assert "return a - b" in (repo / "math_ops.py").read_text(encoding="utf-8")
    assert trace_path.exists()
    assert sft_path.exists()
    sft_rows = [json.loads(line) for line in sft_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(sft_rows) == 1

    event_names = [e["type"] for e in events]
    assert "run_started" in event_names
    assert "branch_started" in event_names
    assert "turn_completed" in event_names
    assert "branch_completed" in event_names
    assert "run_completed" in event_names
    assert all("event" not in e for e in events)
    turn_ev = next(e for e in events if e["type"] == "turn_completed")
    assert isinstance(turn_ev["turn"], dict) and "turn_index" in turn_ev["turn"]
    br_ev = next(e for e in events if e["type"] == "branch_completed")
    assert isinstance(br_ev["usage"], dict) and "total_tokens" in br_ev["usage"]
    run_done_ev = next(e for e in events if e["type"] == "run_completed")
    assert isinstance(run_done_ev["report"], dict) and run_done_ev["report"]["verified"] is True

    # Now run with apply_winner=True and verify base repo IS patched
    agent2 = PatchSightAgent(
        settings=settings,
        llm_client=make_mock(),
        sandbox=HardenedSubprocessSandbox(),
    )
    report2 = await agent2.run(req, apply_winner=True)
    assert report2.verified is True
    assert "return a + b" in (repo / "math_ops.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 4. Adaptive B=2 rollback/branching
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_agent_b2_rollback_and_sft_verified_only(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    mock = MockLLMClient(
        [
            # Branch 1 (max_turns=2): breaks math_ops.py differently, tests fail, exhausts turns
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a * b"}, call_id="b1_1"),
            _resp_tool("run_tests", {}, call_id="b1_2"),
            # Branch 2: starts from CLEAN unmutated repo (still has `return a - b`!)
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="b2_1"),
            _resp_tool("run_tests", {}, call_id="b2_2"),
            _resp_tool("finish", {"summary": "Fixed add() in branch-2"}, call_id="b2_3"),
        ]
    )

    settings = Settings(max_turns=3, max_branches=2)
    agent = PatchSightAgent(
        settings=settings,
        llm_client=mock,
        sandbox=HardenedSubprocessSandbox(),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix compute_total",
        max_turns=2,  # Forces branch-1 to exhaust after 2 turns
        enable_branching=True,
        enable_vision=False,
        enable_tavily=False,
    )
    # Wait: branch-2 needs 3 turns to edit + run_tests + finish, so let branch-1 exhaust in 2 turns?
    # Give max_turns=3 and have branch-1 do 3 bad turns.
    req.max_turns = 3
    mock._responses.insert(
        2,
        _resp_tool("read_file", {"path": "service.py"}, call_id="b1_3"),
    )

    sft_path = tmp_path / "sft_b2.jsonl"
    report = await agent.run(req, apply_winner=False, sft_output_path=sft_path)

    assert report.status == "verified"
    assert report.verified is True
    assert len(report.branches) == 2
    assert report.branches[0].verified is False
    assert report.branches[1].verified is True
    assert report.winning_branch_id == "branch-2"
    # Only the verified branch should be exported to SFT JSONL
    sft_rows = [json.loads(line) for line in sft_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(sft_rows) == 1
    assert any("branch-2" in str(m) or "Previous Failed Branch" in str(m) for m in sft_rows[0]["messages"])


# ---------------------------------------------------------------------------
# 5. Multimodal visual verification gate
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_agent_visual_verification_gate_rejects_then_accepts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    fake_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nvisual").decode("ascii")

    async def fake_capture(
        url: str,
        viewport: tuple[int, int] = (1280, 720),
        output_path: Path | None = None,
        wait_ms: int = 500,
        **_kwargs: Any,
    ) -> VisualEvidence:
        return VisualEvidence(
            screenshot_path=None,
            base64_png=fake_png_b64,
            console_errors=[],
            failed_requests=[],
            dom_metrics={"horizontal_overflow": False},
            viewport={"width": viewport[0], "height": viewport[1]},
        )

    monkeypatch.setattr("patchsight.agent.capture_page_evidence", fake_capture)
    monkeypatch.setattr("patchsight.tools.capture_page_evidence", fake_capture)

    mock = MockLLMClient(
        [
            # Turn 1: fix math_ops.py
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="v1"),
            # Turn 2: run tests (pass)
            _resp_tool("run_tests", {}, call_id="v2"),
            # Turn 3: attempt finish -> triggers verify_visual call
            _resp_tool("finish", {"summary": "done"}, call_id="v3"),
            # verify_visual response #1 -> FAILS with CSS defect
            _resp_text(json.dumps({"passed": False, "summary": "Overflow found", "defects_found": ["Horizontal overflow on navbar"]})),
            # Turn 4: agent re-verifies with finish after fixing CSS (mocked pass)
            _resp_tool("finish", {"summary": "Fixed navbar overflow"}, call_id="v4"),
            # verify_visual response #2 -> PASSES
            _resp_text("```json\n{\"passed\": true, \"summary\": \"Clean layout\", \"defects_found\": []}\n```"),
        ]
    )

    events: list[dict[str, Any]] = []
    agent = PatchSightAgent(
        settings=Settings(max_turns=6, max_branches=1),
        llm_client=mock,
        sandbox=HardenedSubprocessSandbox(),
        event_callback=lambda e: events.append(e),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix bug and ensure navbar fits viewport",
        preview_url="http://localhost:3000",
        visual_spec="Navbar must not overflow horizontally at 1280x720.",
        enable_vision=True,
        enable_tavily=False,
    )
    report = await agent.run(req)

    assert report.status == "verified"
    assert report.verified is True
    assert all("type" in e and "event" not in e for e in events)
    vc_events = [e for e in events if e["type"] == "visual_captured"]
    assert vc_events
    assert vc_events[0]["stage"] == "before"
    assert "screenshot_b64" in vc_events[0] and "dom_metrics" in vc_events[0]
    vv_events = [e for e in events if e["type"] == "visual_verified"]
    assert len(vv_events) == 2
    assert vv_events[0]["verification"]["passed"] is False
    assert vv_events[1]["verification"]["passed"] is True


@pytest.mark.asyncio
async def test_verify_visual_unparseable_json_fails_closed() -> None:
    mock = MockLLMClient([_resp_text("I think it looks fine maybe?")])
    agent = PatchSightAgent(llm_client=mock)
    ev = VisualEvidence(base64_png=base64.b64encode(b"img").decode("ascii"))
    verdict = await agent.verify_visual(None, ev, "No overflow", client=mock)
    assert verdict.passed is False
    assert "Unparseable" in verdict.summary
    assert len(verdict.defects_found) == 1


# ---------------------------------------------------------------------------
# 6. Circuit breakers & LLMProviderError fail-closed
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_agent_circuit_breaker_max_cost(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    mock = MockLLMClient(
        [
            _resp_tool(
                "list_files",
                {},
                call_id="c1",
                usage=TokenUsage(prompt_tokens=1000, completion_tokens=500, total_tokens=1500, cost_usd=0.25),
            ),
        ]
    )
    settings = Settings(max_turns=5, max_branches=2, max_cost_usd=0.10)
    agent = PatchSightAgent(
        settings=settings,
        llm_client=mock,
        sandbox=HardenedSubprocessSandbox(),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix bug",
        max_turns=3,
        enable_vision=False,
        enable_tavily=False,
    )
    report = await agent.run(req)
    assert report.status == "failed"
    assert report.verified is False
    assert report.failure_taxonomy == "budget_exhausted"
    assert len(report.branches) == 1  # branch-2 skipped because budget exhausted


@pytest.mark.asyncio
async def test_agent_llm_provider_error_fails_closed(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    mock = MockLLMClient(
        [LLMProviderError(provider="nebius", status_code=401, detail="Invalid API key")]
    )
    settings = Settings(max_turns=5, max_branches=2)
    agent = PatchSightAgent(
        settings=settings,
        llm_client=mock,
        sandbox=HardenedSubprocessSandbox(),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix bug",
        max_turns=3,
        enable_vision=False,
        enable_tavily=False,
    )
    report = await agent.run(req)
    assert report.status == "error"
    assert report.verified is False
    assert report.failure_taxonomy == "provider_error"
    assert report.winning_branch_id is None
    assert len(report.branches) == 1  # Must NOT launch branch-2 on hard provider error


@pytest.mark.asyncio
async def test_agent_visual_gate_fail_closed_when_after_ev_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")

    async def failing_capture(url: str, **_kwargs: Any) -> VisualEvidence:
        raise RuntimeError("Chromium failed to launch")

    monkeypatch.setattr("patchsight.agent.capture_page_evidence", failing_capture)
    monkeypatch.setattr("patchsight.tools.capture_page_evidence", failing_capture)

    mock = MockLLMClient(
        [
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="m1"),
            _resp_tool("run_tests", {}, call_id="m2"),
            _resp_tool("finish", {"summary": "done"}, call_id="m3"),
        ]
    )
    agent = PatchSightAgent(
        settings=Settings(max_turns=3, max_branches=1),
        llm_client=mock,
        sandbox=HardenedSubprocessSandbox(),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix bug and ensure visual layout works",
        preview_url="http://127.0.0.1:3000",
        visual_spec="No overflow",
        max_turns=3,
        enable_vision=True,
        enable_tavily=False,
    )
    report = await agent.run(req)
    assert report.verified is False
    assert report.status == "failed"


@pytest.mark.asyncio
async def test_agent_multi_tool_call_finish_edit_race_blocked(tmp_path: Path) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    mock = MockLLMClient(
        [
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="r1"),
            _resp_tool("run_tests", {}, call_id="r2"),
            LLMResponse(
                content="Finishing and sneaking in an edit",
                tool_calls=[
                    ParsedToolCall(id="r3_fin", name="finish", arguments={"summary": "done"}),
                    ParsedToolCall(
                        id="r3_edit",
                        name="edit_file",
                        arguments={"path": "math_ops.py", "old_str": "return a + b", "new_str": "return a * b"},
                    ),
                ],
                model="nvidia/Nemotron-3.5-Super-VL",
                usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120, cost_usd=0.0001),
                latency_ms=10.0,
                finish_reason="tool_calls",
            ),
        ]
    )
    agent = PatchSightAgent(
        settings=Settings(max_turns=3, max_branches=1),
        llm_client=mock,
        sandbox=HardenedSubprocessSandbox(),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix bug",
        max_turns=3,
        enable_vision=False,
        enable_tavily=False,
    )
    report = await agent.run(req)
    assert report.verified is False
    assert report.status == "failed"


@pytest.mark.asyncio
async def test_agent_verify_visual_vl_fallback_and_provider_error_tool_reply(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = _init_buggy_multifile_repo(tmp_path / "repo")
    fake_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nvisual").decode("ascii")

    async def fake_capture(url: str, viewport: tuple[int, int] = (1280, 720), **_kwargs: Any) -> VisualEvidence:
        return VisualEvidence(
            base64_png=fake_png_b64,
            viewport={"width": viewport[0], "height": viewport[1]},
        )

    monkeypatch.setattr("patchsight.agent.capture_page_evidence", fake_capture)
    monkeypatch.setattr("patchsight.tools.capture_page_evidence", fake_capture)

    # First check VL fallback directly with a text-only Nebius coder model
    vl_mock = MockLLMClient([_resp_text('{"passed": true, "summary": "ok", "defects_found": []}')])
    settings = Settings(max_turns=3, max_branches=1)
    agent_vl = PatchSightAgent(settings=settings, llm_client=vl_mock)
    await agent_vl.verify_visual(
        None,
        VisualEvidence(base64_png=fake_png_b64),
        "Clean layout",
        client=vl_mock,
        model="deepseek-ai/DeepSeek-V4.1-Flash-1017",
        provider="nebius",
    )
    assert vl_mock.calls[0]["model"] == settings.nebius_primary_model

    # Now verify LLMProviderError inside verify_visual appends tool reply before breaking
    err_mock = MockLLMClient(
        [
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="e1"),
            _resp_tool("run_tests", {}, call_id="e2"),
            _resp_tool("finish", {"summary": "done"}, call_id="e3"),
            LLMProviderError(provider="nebius", status_code=500, detail="VL outage"),
        ]
    )
    agent_err = PatchSightAgent(
        settings=settings,
        llm_client=err_mock,
        sandbox=HardenedSubprocessSandbox(),
    )
    req = RepairRequest(
        repo_path=str(repo),
        test_command=_test_cmd(),
        problem_statement="Fix bug",
        preview_url="http://127.0.0.1:3000",
        visual_spec="No overflow",
        enable_vision=True,
        enable_tavily=False,
    )
    # Verify _run_branch directly returned a matching tool reply for e3 before breaking
    b_path = tmp_path / "repo_direct"
    _init_buggy_multifile_repo(b_path)
    err_mock_direct = MockLLMClient(
        [
            _resp_tool("edit_file", {"path": "math_ops.py", "old_str": "return a - b", "new_str": "return a + b"}, call_id="d1"),
            _resp_tool("run_tests", {}, call_id="d2"),
            _resp_tool("finish", {"summary": "done"}, call_id="d3"),
            LLMProviderError(provider="nebius", status_code=500, detail="VL outage"),
        ]
    )
    req_direct = RepairRequest(
        repo_path=str(b_path),
        test_command=_test_cmd(),
        problem_statement="Fix bug",
        preview_url="http://127.0.0.1:3000",
        visual_spec="No overflow",
        enable_vision=True,
        enable_tavily=False,
    )
    _br, msgs, hard_err = await agent_err._run_branch(
        run_id="r_test",
        branch_id="b1",
        strategy="minimal_surgical",
        branch_path=b_path,
        request=req_direct,
        client=err_mock_direct,
        sandbox=HardenedSubprocessSandbox(),
        tavily=None,
        model="nvidia/Nemotron-3.5-Super-VL",
        provider="nebius",
        initial_before=None,
        prior_attempt_summary=None,
        run_usage_so_far=TokenUsage(),
        artifacts_dir=None,
    )
    assert hard_err is True
    assert any(m.get("role") == "tool" and m.get("tool_call_id") == "d3" for m in msgs)
