"""Deterministic unit tests for the PatchSight eval runner and helpers."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from evals import runner as eval_runner
from evals.schema import EvalResult, EvalTask
from evals.suite_core100 import catalog
from patchsight.llm_client import LLMResponse, ParsedToolCall
from patchsight.models import TokenUsage
from patchsight.sandbox import HardenedSubprocessSandbox
from patchsight.workspace import _rmtree_force


def _make_fixture_task(codebases_root: Path) -> EvalTask:
    proj = codebases_root / "py_calc"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a + b\n",
        encoding="utf-8",
    )
    (proj / "test_calc.py").write_text(
        "from calc import add\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    return EvalTask(
        task_id="py-calc-001",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_calc",
        bug_mutations={"calc.py": [("return a + b", "return a - b")]},
        test_command="pytest -q",
        problem_statement="Fix add() so it returns the sum instead of difference.",
        target_files=["calc.py"],
    )


class _ScriptedLLMClient:
    """Minimal mock LLMClient that fixes calc.py, runs tests, and finishes."""

    def __init__(self) -> None:
        self.calls = 0

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.0,
        allow_text_tool_fallback: bool = True,
    ) -> LLMResponse:
        self.calls += 1
        if self.calls == 1:
            return LLMResponse(
                content="Fixing calc.py",
                tool_calls=[
                    ParsedToolCall(
                        id="tc1",
                        name="edit_file",
                        arguments={
                            "path": "calc.py",
                            "old_str": "return a - b",
                            "new_str": "return a + b",
                        },
                        raw_arguments=json.dumps(
                            {
                                "path": "calc.py",
                                "old_str": "return a - b",
                                "new_str": "return a + b",
                            }
                        ),
                    )
                ],
                model=model or "mock-model",
                usage=TokenUsage(
                    prompt_tokens=100,
                    cached_tokens=40,
                    completion_tokens=20,
                    total_tokens=120,
                    cost_usd=0.001,
                ),
            )
        if self.calls == 2:
            return LLMResponse(
                content="Running tests",
                tool_calls=[
                    ParsedToolCall(
                        id="tc2",
                        name="run_tests",
                        arguments={},
                        raw_arguments="{}",
                    )
                ],
                model=model or "mock-model",
                usage=TokenUsage(
                    prompt_tokens=120,
                    cached_tokens=60,
                    completion_tokens=10,
                    total_tokens=130,
                    cost_usd=0.001,
                ),
            )
        return LLMResponse(
            content="Done",
            tool_calls=[
                ParsedToolCall(
                    id="tc3",
                    name="finish",
                    arguments={"summary": "Changed subtraction to addition in calc.py"},
                    raw_arguments=json.dumps(
                        {"summary": "Changed subtraction to addition in calc.py"}
                    ),
                )
            ],
            model=model or "mock-model",
            usage=TokenUsage(
                prompt_tokens=150,
                cached_tokens=100,
                completion_tokens=15,
                total_tokens=165,
                cost_usd=0.001,
            ),
        )

    async def aclose(self) -> None:
        return


def test_materialize_and_verify_mechanically(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codebases = tmp_path / "codebases"
    task = _make_fixture_task(codebases)
    monkeypatch.setattr(eval_runner, "CODEBASES_ROOT", codebases)

    dest = tmp_path / "materialized"
    try:
        repo_dir, golden_diff = eval_runner.materialize_task(task, dest)
        assert (repo_dir / ".git").is_dir()
        assert "return a - b" in (repo_dir / "calc.py").read_text(encoding="utf-8")
        assert "-    return a - b" in golden_diff
        assert "+    return a + b" in golden_diff
    finally:
        if dest.exists():
            _rmtree_force(dest)

    verdict = eval_runner.verify_task_mechanically(task, timeout_sec=15)
    assert verdict["ok"] is True
    assert verdict["baseline_passed"] is False
    assert verdict["patch_applied"] is True
    assert verdict["golden_passed"] is True


def test_materialize_rejects_ambiguous_mutation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codebases = tmp_path / "codebases"
    proj = codebases / "ambig"
    proj.mkdir(parents=True)
    (proj / "dup.py").write_text("x = 1\nx = 1\n", encoding="utf-8")
    task = EvalTask(
        task_id="ambig-001",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="ambig",
        bug_mutations={"dup.py": [("x = 1", "x = 2")]},
        test_command="pytest -q",
        problem_statement="Ambiguous mutation",
        target_files=["dup.py"],
    )
    monkeypatch.setattr(eval_runner, "CODEBASES_ROOT", codebases)

    with pytest.raises(AssertionError, match="expected exactly 1 occurrence"):
        eval_runner.materialize_task(task, tmp_path / "out")


def test_mode_configs_match_spec() -> None:
    assert eval_runner.MODE_CONFIGS["oneshot"] == {
        "max_turns": 3,
        "enable_branching": False,
        "enable_tavily": False,
        "enable_vision": False,
    }
    assert eval_runner.MODE_CONFIGS["linear"] == {
        "max_turns": 10,
        "enable_branching": False,
        "enable_tavily": False,
        "enable_vision": False,
    }
    assert eval_runner.MODE_CONFIGS["branching"] == {
        "max_turns": 10,
        "enable_branching": True,
        "enable_tavily": False,
        "enable_vision": False,
    }
    assert eval_runner.MODE_CONFIGS["branching_vl_tavily"] == {
        "max_turns": 12,
        "enable_branching": True,
        "enable_tavily": True,
        "enable_vision": True,
    }


def test_resumable_jsonl_checkpointing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codebases = tmp_path / "codebases"
    task1 = _make_fixture_task(codebases)
    task2 = task1.model_copy(update={"task_id": "py-calc-002"})
    monkeypatch.setattr(eval_runner, "CODEBASES_ROOT", codebases)

    out_jsonl = tmp_path / "results.jsonl"
    prior = EvalResult(
        task_id=task1.task_id,
        category=task1.category,
        difficulty=task1.difficulty,
        mode="linear",
        provider="nebius",
        model="pre-existing-model",
        verified=True,
        status="verified",
        winning_branch_id="branch-1",
        patch_diff="diff --git a/calc.py b/calc.py\n",
        turns_used=2,
        prompt_tokens=100,
        cached_tokens=50,
        completion_tokens=20,
        total_tokens=120,
        cost_usd=0.002,
        duration_ms=500.0,
        failure_taxonomy=None,
        timestamp="2026-12-25T00:00:00+00:00",
    )
    out_jsonl.write_text(prior.model_dump_json() + "\n", encoding="utf-8")

    mock_llm = _ScriptedLLMClient()
    runner = eval_runner.EvalRunner(
        mode="linear",
        provider="nebius",
        model="mock-model",
        llm_client=mock_llm,  # type: ignore[arg-type]
        sandbox=HardenedSubprocessSandbox(),
    )
    results = asyncio.run(runner.run_suite([task1, task2], out_jsonl))
    assert len(results) == 2
    assert results[0].model == "pre-existing-model"
    assert results[1].task_id == "py-calc-002"
    assert results[1].verified is True
    assert results[1].turns_used == 3
    assert mock_llm.calls == 3

    # Verify JSONL file has 2 lines persisted.
    lines = [ln for ln in out_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2


def test_summarize_export_and_markdown_report(tmp_path: Path) -> None:
    results = [
        EvalResult(
            task_id="py-1",
            category="python_multifile",
            difficulty="easy",
            mode="branching",
            provider="nebius",
            model="test-model-v1",
            verified=True,
            status="verified",
            winning_branch_id="branch-1",
            patch_diff="diff --git a/a.py b/a.py\n",
            turns_used=3,
            prompt_tokens=200,
            cached_tokens=100,
            completion_tokens=50,
            total_tokens=250,
            cost_usd=0.004,
            duration_ms=1000.0,
            failure_taxonomy=None,
            timestamp="2026-12-25T00:00:00+00:00",
        ),
        EvalResult(
            task_id="ui-1",
            category="visual_ui",
            difficulty="hard",
            mode="branching",
            provider="nebius",
            model="test-model-v1",
            verified=False,
            status="failed",
            winning_branch_id=None,
            patch_diff="",
            turns_used=10,
            prompt_tokens=800,
            cached_tokens=200,
            completion_tokens=200,
            total_tokens=1000,
            cost_usd=0.016,
            duration_ms=3000.0,
            failure_taxonomy="max_turns_exhausted",
            timestamp="2026-12-25T00:01:00+00:00",
        ),
    ]

    summary = eval_runner.summarize_results(results)
    assert summary.total == 2
    assert summary.passed == 1
    assert summary.pass_rate == 0.5
    assert summary.total_cost_usd == pytest.approx(0.02)
    assert summary.mean_cost_usd == pytest.approx(0.01)
    assert summary.mean_duration_ms == pytest.approx(2000.0)
    assert summary.cached_token_ratio == pytest.approx(0.3)
    assert summary.by_category["python_multifile"]["passed"] == 1
    assert summary.by_category["visual_ui"]["passed"] == 0
    assert summary.by_difficulty["easy"]["pass_rate"] == 1.0
    assert summary.by_difficulty["hard"]["pass_rate"] == 0.0
    assert summary.failure_taxonomy_counts == {"max_turns_exhausted": 1}

    results_jsonl = tmp_path / "eval.jsonl"
    preds_jsonl = tmp_path / "preds.jsonl"
    results_jsonl.write_text(
        "\n".join(r.model_dump_json() for r in results) + "\n",
        encoding="utf-8",
    )
    exported_count = eval_runner.export_swebench_lite_predictions(results_jsonl, preds_jsonl)
    assert exported_count == 2
    pred_rows = [
        json.loads(line)
        for line in preds_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert pred_rows == [
        {
            "instance_id": "py-1",
            "model_name_or_path": "test-model-v1",
            "model_patch": "diff --git a/a.py b/a.py\n",
        },
        {
            "instance_id": "ui-1",
            "model_name_or_path": "test-model-v1",
            "model_patch": "",
        },
    ]

    md = eval_runner.format_markdown_report(summary)
    assert "# PatchSight Benchmark Report" in md
    assert "50.00%" in md
    assert "max_turns_exhausted" in md
    assert "python_multifile" in md
    assert "visual_ui" in md


def test_catalog_validates_unique_ids() -> None:
    dup = EvalTask(
        task_id="dup-id",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="x",
        bug_mutations={},
        test_command="pytest",
        problem_statement="p",
        target_files=["a.py"],
    )
    with pytest.raises(ValueError, match="Duplicate task_id"):
        catalog._validate_unique_ids([dup, dup])

    # Gracefully handles missing task modules while sibling workers finish.
    with patch("evals.suite_core100.catalog.importlib.import_module", side_effect=ModuleNotFoundError):
        assert catalog.get_all_tasks() == []


class _PerTaskScriptedLLMClient:
    """Thread/async-safe mock LLMClient keyed by a task counter via asyncio.Lock or call history."""

    def __init__(self) -> None:
        self._state: dict[str, int] = {}

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.0,
        allow_text_tool_fallback: bool = True,
    ) -> LLMResponse:
        # Derive per-conversation step from user/assistant messages length.
        key = messages[1]["content"] if len(messages) > 1 else "default"
        step = sum(1 for m in messages if m.get("role") == "assistant") + 1
        _ = (key, self._state)
        await asyncio.sleep(0.02)
        if step == 1:
            return LLMResponse(
                content="Fixing calc.py",
                tool_calls=[
                    ParsedToolCall(
                        id="tc1",
                        name="edit_file",
                        arguments={
                            "path": "calc.py",
                            "old_str": "return a - b",
                            "new_str": "return a + b",
                        },
                        raw_arguments=json.dumps(
                            {
                                "path": "calc.py",
                                "old_str": "return a - b",
                                "new_str": "return a + b",
                            }
                        ),
                    )
                ],
                model=model or "mock-model",
                usage=TokenUsage(
                    prompt_tokens=100,
                    cached_tokens=40,
                    completion_tokens=20,
                    total_tokens=120,
                    cost_usd=0.001,
                ),
            )
        if step == 2:
            return LLMResponse(
                content="Running tests",
                tool_calls=[
                    ParsedToolCall(
                        id="tc2",
                        name="run_tests",
                        arguments={},
                        raw_arguments="{}",
                    )
                ],
                model=model or "mock-model",
                usage=TokenUsage(
                    prompt_tokens=120,
                    cached_tokens=60,
                    completion_tokens=10,
                    total_tokens=130,
                    cost_usd=0.001,
                ),
            )
        return LLMResponse(
            content="Done",
            tool_calls=[
                ParsedToolCall(
                    id="tc3",
                    name="finish",
                    arguments={"summary": "Changed subtraction to addition in calc.py"},
                    raw_arguments=json.dumps(
                        {"summary": "Changed subtraction to addition in calc.py"}
                    ),
                )
            ],
            model=model or "mock-model",
            usage=TokenUsage(
                prompt_tokens=150,
                cached_tokens=100,
                completion_tokens=15,
                total_tokens=165,
                cost_usd=0.001,
            ),
        )

    async def aclose(self) -> None:
        return


def test_concurrency_and_sft_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codebases = tmp_path / "codebases"
    base_task = _make_fixture_task(codebases)
    tasks = [
        base_task.model_copy(
            update={
                "task_id": f"py-calc-{i:03d}",
                "problem_statement": f"Fix add() for task {i}.",
            }
        )
        for i in range(1, 5)
    ]
    monkeypatch.setattr(eval_runner, "CODEBASES_ROOT", codebases)

    out_jsonl = tmp_path / "concurrent_results.jsonl"
    sft_jsonl = tmp_path / "concurrent_sft.jsonl"

    runner = eval_runner.EvalRunner(
        mode="linear",
        provider="nebius",
        model="mock-model",
        llm_client=_PerTaskScriptedLLMClient(),  # type: ignore[arg-type]
        sandbox=HardenedSubprocessSandbox(),
        concurrency=3,
        sft_output_path=sft_jsonl,
    )
    results = asyncio.run(runner.run_suite(tasks, out_jsonl))
    assert len(results) == 4
    assert {r.task_id for r in results} == {t.task_id for t in tasks}
    assert all(r.verified for r in results)

    # Verify results JSONL has 4 valid records.
    result_lines = [ln for ln in out_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(result_lines) == 4
    for ln in result_lines:
        EvalResult.model_validate_json(ln)

    # Verify SFT JSONL has valid JSON objects appended without corruption.
    assert sft_jsonl.exists()
    sft_lines = [ln for ln in sft_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(sft_lines) == 4
    for ln in sft_lines:
        rec = json.loads(ln)
        assert isinstance(rec, dict)
        assert "messages" in rec


def test_run_task_catches_unexpected_exception(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codebases = tmp_path / "codebases"
    task = _make_fixture_task(codebases)
    monkeypatch.setattr(eval_runner, "CODEBASES_ROOT", codebases)

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("simulated materialize boom")

    monkeypatch.setattr(eval_runner, "materialize_task", _boom)

    out_jsonl = tmp_path / "err_results.jsonl"
    runner = eval_runner.EvalRunner(
        mode="linear",
        provider="nebius",
        model="mock-model",
        concurrency=2,
    )
    results = asyncio.run(runner.run_suite([task], out_jsonl))
    assert len(results) == 1
    assert results[0].verified is False
    assert results[0].status == "error"
    assert results[0].failure_taxonomy == "runner_error"


def test_run_eval_filters_task_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codebases = tmp_path / "codebases"
    base_task = _make_fixture_task(codebases)
    t1 = base_task.model_copy(update={"task_id": "t-001"})
    t2 = base_task.model_copy(update={"task_id": "t-002"})
    t3 = base_task.model_copy(update={"task_id": "t-003"})
    monkeypatch.setattr(eval_runner, "CODEBASES_ROOT", codebases)

    captured: list[str] = []

    async def _fake_run_suite(self: Any, tasks: list[EvalTask], output_jsonl: Path) -> list[EvalResult]:
        _ = (self, output_jsonl)
        captured.extend(t.task_id for t in tasks)
        return []

    monkeypatch.setattr(catalog, "get_all_tasks", lambda category=None, limit=None: [t1, t2, t3])
    monkeypatch.setattr(eval_runner.EvalRunner, "run_suite", _fake_run_suite)

    out_jsonl = tmp_path / "filtered.jsonl"
    asyncio.run(
        eval_runner.run_eval(
            mode="linear",
            output=str(out_jsonl),
            concurrency=2,
            task_ids=["t-003", "t-001"],
        )
    )
    assert captured == ["t-001", "t-003"]
