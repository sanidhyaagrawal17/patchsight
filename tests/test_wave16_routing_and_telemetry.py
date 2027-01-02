"""Wave 16 unit tests: tiered NVIDIA routing, ConTree microVM telemetry, and CLI/eval wiring."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from patchsight.agent import PatchSightAgent
from patchsight.cli import app
from patchsight.config import Settings
from patchsight.llm_client import LLMResponse, ParsedToolCall
from patchsight.models import (
    BranchResult,
    RepairReport,
    RepairRequest,
    SandboxResult,
    TokenUsage,
    VisualEvidence,
)
from patchsight.sandbox import HardenedSubprocessSandbox, NebiusMicroVMSandbox
from patchsight.workspace import WorktreeBranchManager

FAST_MODEL = "nvidia/Nemotron-3_5-Lightning"
SUPER_MODEL = "nvidia/Nemotron-3.5-Super-VL"


def _init_buggy_repo(tmp_path: Path) -> Path:
    """Create a tiny git repo with a deterministic failing pytest test."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a - b\n", encoding="utf-8")
    (repo / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@patchsight.local"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "buggy"], cwd=repo, check=True, capture_output=True)
    return repo


class _ScriptedLLMClient:
    """Offline mock LLMClient that dispatches scripted responses per requested model."""

    provider = "nebius"

    def __init__(self, scripts: dict[str, list[LLMResponse]]) -> None:
        self._scripts = {k: list(v) for k, v in scripts.items()}
        self.called_models: list[str] = []

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.0,
        allow_text_tool_fallback: bool = True,
    ) -> LLMResponse:
        chosen = model or SUPER_MODEL
        self.called_models.append(chosen)
        queue = self._scripts.get(chosen)
        if not queue:
            return LLMResponse(
                content="No scripted actions left.",
                tool_calls=[],
                model=chosen,
                usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120, cost_usd=0.0001),
            )
        return queue.pop(0)

    async def aclose(self) -> None:
        return None


def _make_fix_script(model: str) -> list[LLMResponse]:
    """Script that edits calc.py, runs pytest, and calls finish."""
    return [
        LLMResponse(
            content="Editing calc.py to fix addition.",
            tool_calls=[
                ParsedToolCall(
                    id="tc-1",
                    name="edit_file",
                    arguments={
                        "path": "calc.py",
                        "old_str": "return a - b",
                        "new_str": "return a + b",
                    },
                )
            ],
            model=model,
            usage=TokenUsage(prompt_tokens=200, completion_tokens=40, total_tokens=240, cost_usd=0.00002),
        ),
        LLMResponse(
            content="Running tests.",
            tool_calls=[
                ParsedToolCall(
                    id="tc-2",
                    name="run_tests",
                    arguments={},
                )
            ],
            model=model,
            usage=TokenUsage(prompt_tokens=250, completion_tokens=20, total_tokens=270, cost_usd=0.00002),
        ),
        LLMResponse(
            content="Tests pass; finishing.",
            tool_calls=[
                ParsedToolCall(
                    id="tc-3",
                    name="finish",
                    arguments={"summary": "Fixed subtraction typo in calc.add."},
                )
            ],
            model=model,
            usage=TokenUsage(prompt_tokens=300, completion_tokens=25, total_tokens=325, cost_usd=0.00003),
        ),
    ]


def test_tiered_routing_fast_pass_on_lightning(tmp_path: Path) -> None:
    repo = _init_buggy_repo(tmp_path)
    events: list[dict[str, Any]] = []
    client = _ScriptedLLMClient({FAST_MODEL: _make_fix_script(FAST_MODEL)})
    settings = Settings(default_provider="nebius", nebius_api_key="test-key")
    agent = PatchSightAgent(
        settings=settings,
        llm_client=client,  # type: ignore[arg-type]
        sandbox=HardenedSubprocessSandbox(),
        event_callback=events.append,
    )

    req = RepairRequest(
        repo_path=str(repo),
        test_command=f"{sys.executable} -m pytest -q",
        problem_statement="add(2, 3) returns -1 instead of 5",
        provider="nebius",
        max_turns=5,
        enable_branching=True,
        enable_tavily=False,
        enable_vision=False,
        routing_strategy="tiered",
    )
    report = asyncio.run(agent.run(req))

    assert report.verified is True
    assert report.routing_strategy == "tiered"
    assert report.escalated is False
    assert report.models_used == [FAST_MODEL]
    assert report.model == FAST_MODEL
    assert len(report.branches) == 1
    assert report.branches[0].branch_id == "branch-1"
    assert report.branches[0].model == FAST_MODEL
    assert SUPER_MODEL not in client.called_models
    assert all(m == FAST_MODEL for m in client.called_models)
    assert any(e["type"] == "run_started" and e["routing_strategy"] == "tiered" for e in events)
    assert not any(e["type"] == "routing_escalated" for e in events)


def test_tiered_routing_escalates_from_lightning_to_super_vl(tmp_path: Path) -> None:
    repo = _init_buggy_repo(tmp_path)
    events: list[dict[str, Any]] = []
    # Lightning makes no valid fix and exhausts max_turns=2 -> triggers escalation to Super-VL
    client = _ScriptedLLMClient(
        {
            FAST_MODEL: [
                LLMResponse(
                    content="Thinking without tool call.",
                    tool_calls=[],
                    model=FAST_MODEL,
                    usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120, cost_usd=0.00001),
                ),
                LLMResponse(
                    content="Still unsure.",
                    tool_calls=[],
                    model=FAST_MODEL,
                    usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120, cost_usd=0.00001),
                ),
            ],
            SUPER_MODEL: _make_fix_script(SUPER_MODEL),
        }
    )
    settings = Settings(default_provider="nebius", nebius_api_key="test-key")
    agent = PatchSightAgent(
        settings=settings,
        llm_client=client,  # type: ignore[arg-type]
        sandbox=HardenedSubprocessSandbox(),
        event_callback=events.append,
    )

    req = RepairRequest(
        repo_path=str(repo),
        test_command=f"{sys.executable} -m pytest -q",
        problem_statement="add(2, 3) returns -1 instead of 5",
        provider="nebius",
        max_turns=3,
        enable_branching=True,
        enable_tavily=False,
        enable_vision=False,
        routing_strategy="tiered",
    )
    # Give Lightning 2 turns? max_turns=3 means Lightning uses 3 turns (last falls through to empty script)
    report = asyncio.run(agent.run(req))

    assert report.verified is True
    assert report.routing_strategy == "tiered"
    assert report.escalated is True
    assert report.models_used == [FAST_MODEL, SUPER_MODEL]
    assert report.model == f"{FAST_MODEL} -> {SUPER_MODEL}"
    assert len(report.branches) == 2
    assert report.branches[0].branch_id == "branch-1"
    assert report.branches[0].model == FAST_MODEL
    assert report.branches[0].verified is False
    assert report.branches[1].branch_id == "branch-2"
    assert report.branches[1].strategy == "minimal_surgical"
    assert report.branches[1].model == SUPER_MODEL
    assert report.branches[1].verified is True
    assert any(
        e["type"] == "routing_escalated"
        and e["from_model"] == FAST_MODEL
        and e["to_model"] == SUPER_MODEL
        for e in events
    )


def test_tiered_routing_visual_task_routes_directly_to_super_vl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_buggy_repo(tmp_path)
    # Provide a valid dummy PNG so visual capture isn't needed for screenshot_path
    fake_png = repo / "bug.png"
    fake_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)

    async def _fake_capture(*args: Any, **kwargs: Any) -> VisualEvidence:
        return VisualEvidence(
            screenshot_path=str(fake_png),
            base64_png="iVBORw0KGgo=",
            console_errors=[],
            failed_requests=[],
            dom_metrics={"overflowX": 0},
        )

    monkeypatch.setattr("patchsight.agent.capture_page_evidence", _fake_capture)

    # Script for Super-VL: edit, run_tests, finish, plus JSON verdict for verify_visual
    super_script = _make_fix_script(SUPER_MODEL) + [
        LLMResponse(
            content=json.dumps({"passed": True, "summary": "Layout clean.", "defects_found": []}),
            tool_calls=[],
            model=SUPER_MODEL,
            usage=TokenUsage(prompt_tokens=150, completion_tokens=30, total_tokens=180, cost_usd=0.0001),
        )
    ]
    client = _ScriptedLLMClient({SUPER_MODEL: super_script})
    settings = Settings(default_provider="nebius", nebius_api_key="test-key")
    agent = PatchSightAgent(
        settings=settings,
        llm_client=client,  # type: ignore[arg-type]
        sandbox=HardenedSubprocessSandbox(),
    )

    req = RepairRequest(
        repo_path=str(repo),
        test_command=f"{sys.executable} -m pytest -q",
        problem_statement="Fix visual overlap and add()",
        preview_url="http://127.0.0.1:9999/index.html",
        visual_spec="No horizontal overflow.",
        provider="nebius",
        max_turns=5,
        enable_branching=True,
        enable_tavily=False,
        enable_vision=True,
        routing_strategy="tiered",
    )
    report = asyncio.run(agent.run(req))

    assert report.verified is True
    assert report.routing_strategy == "tiered"
    assert report.escalated is False
    assert report.models_used == [SUPER_MODEL]
    assert FAST_MODEL not in client.called_models
    assert len(report.branches) == 1
    assert report.branches[0].model == SUPER_MODEL


def test_nebius_microvm_telemetry_warmup_and_aclose_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import_calls: list[str] = []
    session_calls: list[dict[str, Any]] = []
    captured_envs: list[dict[str, str]] = []

    class _FakeState:
        def __init__(self, exit_code: int = 0, timed_out: bool = False) -> None:
            self.exit_code = exit_code
            self.timed_out = timed_out

    class _FakeResult:
        def __init__(self, stdout: str = "ok\n", exit_code: int = 0) -> None:
            self.state = _FakeState(exit_code=exit_code)
            self.stdout = stdout
            self.stderr = ""

    class _FakeSession:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs
            self.image_uuid = "snap-pytest-uuid-123"
            session_calls.append(kwargs)

        def __enter__(self) -> "_FakeSession":
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def run(self, cmd: str, **kwargs: Any) -> _FakeResult:
            if kwargs.get("env"):
                captured_envs.append(dict(kwargs["env"]))
            return _FakeResult(stdout=f"ran {cmd}")

    fake_sdk = types.ModuleType("contree_sdk")

    def _sync_import_image(image_ref: str, **kwargs: Any) -> str:
        import_calls.append(image_ref)
        return f"imported::{image_ref}"

    fake_sdk.sync_import_image = _sync_import_image  # type: ignore[attr-defined]
    fake_sdk.create_sync_sandbox_session = lambda **kw: _FakeSession(**kw)  # type: ignore[attr-defined]
    fake_sdk.ContreeSession = object  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "contree_sdk", fake_sdk)

    sb = NebiusMicroVMSandbox(
        api_key="test-key",
        project_id="proj-1",
        contree_url="https://contree.test",
    )
    monkeypatch.setattr(sb, "is_available", lambda: True)

    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "app.py").write_text("x = 1\n", encoding="utf-8")

    # Warmup pre-imports python + builds python_pytest CoW snapshot + imports node
    warm_summary = asyncio.run(sb.warmup(include_pytest=True, include_node=True))
    assert "python" in warm_summary["cold_image_import_ms"]
    assert "node" in warm_summary["cold_image_import_ms"]
    assert "python_pytest" in warm_summary["cow_snapshot_build_ms"]
    assert len(import_calls) == 2

    # First run after warmup should hit both base image cache and CoW pytest snapshot cache
    res1 = asyncio.run(sb.run(ws, "pytest -q"))
    assert res1.passed is True
    assert res1.telemetry["runtime"] == "python"
    assert res1.telemetry["image_cache_hit"] is True
    assert res1.telemetry["cow_snapshot_used"] is True
    assert res1.telemetry["cow_snapshot_cache_hit"] is True
    assert res1.telemetry["files_uploaded"] >= 1
    assert captured_envs and captured_envs[-1].get("PYTHONPATH") == "/workspace"

    # Second run (node) should hit node image cache
    res2 = asyncio.run(sb.run(ws, "node --version"))
    assert res2.passed is True
    assert res2.telemetry["runtime"] == "node"
    assert res2.telemetry["image_cache_hit"] is True
    assert res2.telemetry["cow_snapshot_used"] is False

    # Close sandbox: image cache clears, but telemetry summary MUST remain intact
    asyncio.run(sb.aclose())
    assert sb._image_cache == {}

    summary = sb.get_telemetry_summary()
    assert summary["total_runs"] == 2
    assert summary["image_cache_hits"] == 2
    assert summary["cow_snapshot_runs"] == 1
    assert summary["cow_snapshot_cache_hits"] == 1
    assert "python" in summary["by_runtime"]
    assert "node" in summary["by_runtime"]
    assert summary["cow_pytest_speedup_x"] is None or summary["cow_pytest_speedup_x"] >= 1.0

    # Cold run after aclose() should record cache misses, followed by warm cache hits
    sb.reset_telemetry()
    cold_res = asyncio.run(sb.run(ws, "pytest -q"))
    assert cold_res.passed is True
    assert cold_res.telemetry["image_cache_hit"] is False
    assert cold_res.telemetry["cow_snapshot_used"] is True
    assert cold_res.telemetry["cow_snapshot_cache_hit"] is False

    warm_res = asyncio.run(sb.run(ws, "pytest -q"))
    assert warm_res.passed is True
    assert warm_res.telemetry["image_cache_hit"] is True
    assert warm_res.telemetry["cow_snapshot_used"] is True
    assert warm_res.telemetry["cow_snapshot_cache_hit"] is True

    post_summary = sb.get_telemetry_summary()
    assert post_summary["total_runs"] == 2
    assert post_summary["image_cache_hits"] == 1
    assert post_summary["cow_snapshot_runs"] == 2
    assert post_summary["cow_snapshot_cache_hits"] == 1


def test_cli_fix_routing_validation_and_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()
    repo = tmp_path / "dummy_repo"
    repo.mkdir()

    # Invalid --routing value should be rejected cleanly
    bad_res = runner.invoke(
        app,
        [
            "fix",
            str(repo),
            "--test-cmd",
            "pytest -q",
            "--problem",
            "fix bug",
            "--routing",
            "invalid",
        ],
    )
    assert bad_res.exit_code != 0
    assert "single" in bad_res.output and "tiered" in bad_res.output

    # Valid --routing tiered should wire routing_strategy="tiered" into RepairRequest
    captured_requests: list[RepairRequest] = []

    class _FakeAgent:
        async def run(self, request: RepairRequest, **kwargs: Any) -> RepairReport:
            captured_requests.append(request)
            return RepairReport(
                run_id="run_test123",
                status="verified",
                verified=True,
                winning_branch_id="branch-1",
                summary="Fixed.",
                provider="nebius",
                model=FAST_MODEL,
                routing_strategy=request.routing_strategy,
                escalated=False,
                models_used=[FAST_MODEL],
                branches=[
                    BranchResult(
                        branch_id="branch-1",
                        strategy="minimal_surgical",
                        model=FAST_MODEL,
                        verified=True,
                        files_modified=["calc.py"],
                        sandbox_result=SandboxResult(passed=True, exit_code=0, backend="subprocess"),
                    )
                ],
            )

    monkeypatch.setattr("patchsight.cli._build_agent", lambda settings: _FakeAgent())

    ok_res = runner.invoke(
        app,
        [
            "fix",
            str(repo),
            "--test-cmd",
            "pytest -q",
            "--problem",
            "fix bug",
            "--routing",
            "tiered",
        ],
    )
    assert ok_res.exit_code == 0, ok_res.output
    assert len(captured_requests) == 1
    assert captured_requests[0].routing_strategy == "tiered"
    assert "tiered (fast-pass)" in ok_res.output


def test_worktree_apply_patch_to_base_subdirectory_and_blocks_traversal(tmp_path: Path) -> None:
    parent_repo = tmp_path / "parent_repo"
    sub_dir = parent_repo / "examples" / "sub"
    sub_dir.mkdir(parents=True)

    outside_file = parent_repo / "outside.txt"
    outside_file.write_text("original outside\n", encoding="utf-8")
    target_file = sub_dir / "file.py"
    target_file.write_text("def val() -> int:\n    return 1\n", encoding="utf-8")

    subprocess.run(["git", "init"], cwd=parent_repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@patchsight.local"], cwd=parent_repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=parent_repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=parent_repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=parent_repo, check=True, capture_output=True)

    mgr = WorktreeBranchManager(sub_dir)

    valid_diff = (
        "diff --git a/file.py b/file.py\n"
        "--- a/file.py\n"
        "+++ b/file.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def val() -> int:\n"
        "-    return 1\n"
        "+    return 2\n"
    )
    assert mgr.apply_patch_to_base(valid_diff) is True
    assert target_file.read_text(encoding="utf-8") == "def val() -> int:\n    return 2\n"

    traversal_diff = (
        "diff --git a/../../outside.txt b/../../outside.txt\n"
        "--- a/../../outside.txt\n"
        "+++ b/../../outside.txt\n"
        "@@ -1 +1 @@\n"
        "-original outside\n"
        "+hacked outside\n"
    )
    assert mgr.apply_patch_to_base(traversal_diff) is False
    assert outside_file.read_text(encoding="utf-8") == "original outside\n"
