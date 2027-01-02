"""Benchmark runner, mechanical verifier, and SWE-bench-Lite exporter."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evals.schema import EvalMode, EvalResult, EvalSummary, EvalTask
from evals.visual_harness import serve_directory
from patchsight.agent import PatchSightAgent
from patchsight.config import Settings
from patchsight.llm_client import LLMClient
from patchsight.models import RepairReport, RepairRequest
from patchsight.sandbox import HardenedSubprocessSandbox, SandboxBackend, create_sandbox
from patchsight.workspace import _rmtree_force

CODEBASES_ROOT = Path(__file__).resolve().parent / "suite_core100" / "codebases"

MODE_CONFIGS: dict[EvalMode, dict[str, Any]] = {
    "oneshot": {
        "max_turns": 3,
        "enable_branching": False,
        "enable_tavily": False,
        "enable_vision": False,
    },
    "linear": {
        "max_turns": 10,
        "enable_branching": False,
        "enable_tavily": False,
        "enable_vision": False,
    },
    "branching": {
        "max_turns": 10,
        "enable_branching": True,
        "enable_tavily": False,
        "enable_vision": False,
    },
    "branching_vl_tavily": {
        "max_turns": 12,
        "enable_branching": True,
        "enable_tavily": True,
        "enable_vision": True,
    },
}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _run_git(
    args: list[str],
    cwd: Path,
    *,
    input_bytes: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        input=input_bytes,
        capture_output=True,
        check=False,
    )


def materialize_task(task: EvalTask, dest_dir: Path) -> tuple[Path, str]:
    """Copy a task codebase into ``dest_dir``, apply bug mutations, and init git.

    Returns ``(dest_dir, golden_unified_diff)`` where ``golden_unified_diff``
    patches the committed buggy baseline back to the golden codebase via ``git apply``.
    """
    src_dir = CODEBASES_ROOT / task.codebase_dir
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Task codebase directory not found: {src_dir}")

    dest = Path(dest_dir).resolve()
    if dest.exists():
        _rmtree_force(dest)
    shutil.copytree(src_dir, dest)

    # Record original golden contents before mutating so we can compute exact git diff.
    golden_contents: dict[str, bytes] = {}
    for rel_path, replacements in task.bug_mutations.items():
        fpath = dest / rel_path
        if not fpath.is_file():
            raise FileNotFoundError(
                f"Mutation target file {rel_path!r} not found in {dest}"
            )
        golden_bytes = fpath.read_bytes()
        golden_contents[rel_path] = golden_bytes

        text = golden_bytes.decode("utf-8")
        for idx, (golden_str, buggy_str) in enumerate(replacements):
            count = text.count(golden_str)
            if count != 1:
                raise AssertionError(
                    f"Task {task.task_id}: mutation #{idx} in {rel_path!r} "
                    f"expected exactly 1 occurrence of golden_str, found {count}."
                )
            text = text.replace(golden_str, buggy_str, 1)

        fpath.write_text(text, encoding="utf-8")

    # Initialize local git repo on the buggy baseline.
    _run_git(["init"], cwd=dest)
    _run_git(["config", "user.email", "eval@patchsight.local"], cwd=dest)
    _run_git(["config", "user.name", "PatchSight Eval"], cwd=dest)
    _run_git(["add", "-A"], cwd=dest)
    commit_proc = _run_git(["commit", "-m", "buggy baseline"], cwd=dest)
    if commit_proc.returncode != 0:
        raise RuntimeError(
            f"Failed to commit buggy baseline for {task.task_id}: "
            f"{commit_proc.stderr.decode('utf-8', errors='replace')}"
        )

    # Compute exact git-compatible unified diff (buggy -> golden), then restore buggy baseline.
    for rel_path, golden_bytes in golden_contents.items():
        (dest / rel_path).write_bytes(golden_bytes)

    diff_proc = _run_git(["diff"], cwd=dest)
    golden_unified_diff = diff_proc.stdout.decode("utf-8", errors="replace")

    _run_git(["checkout", "--", "."], cwd=dest)
    return dest, golden_unified_diff


async def _run_verification_async(
    task: EvalTask,
    timeout_sec: int = 30,
    sandbox: SandboxBackend | None = None,
) -> dict[str, Any]:
    sb = sandbox or HardenedSubprocessSandbox()
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"ps_verify_{task.task_id}_"))
    try:
        repo_dir, golden_diff = materialize_task(task, tmp_dir / "repo")
        baseline = await sb.run(repo_dir, task.test_command, timeout_sec=timeout_sec)

        patch_applied = False
        if golden_diff.strip():
            normalized = golden_diff if golden_diff.endswith("\n") else golden_diff + "\n"
            apply_proc = _run_git(
                ["apply", "-"],
                cwd=repo_dir,
                input_bytes=normalized.encode("utf-8"),
            )
            patch_applied = apply_proc.returncode == 0
        else:
            patch_applied = True

        golden = await sb.run(repo_dir, task.test_command, timeout_sec=timeout_sec)
        ok = (not baseline.passed) and patch_applied and golden.passed
        return {
            "task_id": task.task_id,
            "ok": ok,
            "baseline_passed": baseline.passed,
            "patch_applied": patch_applied,
            "golden_passed": golden.passed,
            "baseline_exit_code": baseline.exit_code,
            "golden_exit_code": golden.exit_code,
            "baseline_stdout": baseline.stdout,
            "baseline_stderr": baseline.stderr,
            "golden_stdout": golden.stdout,
            "golden_stderr": golden.stderr,
        }
    finally:
        _rmtree_force(tmp_dir)


def verify_task_mechanically(task: EvalTask, timeout_sec: int = 30) -> dict[str, Any]:
    """Verify that the mutated baseline fails and the golden diff restores passing tests."""
    return asyncio.run(_run_verification_async(task, timeout_sec=timeout_sec))


def _load_completed_results(output_jsonl: Path) -> list[EvalResult]:
    if not output_jsonl.exists():
        return []
    results: list[EvalResult] = []
    for raw_line in output_jsonl.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        results.append(EvalResult.model_validate_json(line))
    return results


def _turns_from_report(report: RepairReport) -> int:
    return sum(len(branch.turns) for branch in report.branches)


class EvalRunner:
    """Executes benchmark tasks with resumable JSONL checkpointing."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        mode: EvalMode = "branching",
        provider: str | None = None,
        model: str | None = None,
        llm_client: LLMClient | None = None,
        sandbox: SandboxBackend | None = None,
        timeout_sec: int = 30,
        concurrency: int = 1,
        sft_output_path: Path | None = None,
        routing_strategy: str = "single",
        sandbox_backend: str = "auto",
    ) -> None:
        if mode not in MODE_CONFIGS:
            raise ValueError(f"Unsupported mode {mode!r}; expected one of {sorted(MODE_CONFIGS)}")
        self.settings = settings or Settings()
        self.mode: EvalMode = mode
        self.provider = provider
        self.model = model
        self._llm_client = llm_client
        self._sandbox = sandbox
        self.timeout_sec = timeout_sec
        self.concurrency = max(1, concurrency)
        self.sft_output_path = Path(sft_output_path) if sft_output_path is not None else None
        self.routing_strategy = routing_strategy
        self.sandbox_backend = sandbox_backend
        self.last_sandbox_telemetry: dict[str, Any] = {}

    async def _run_task_with_sft(self, task: EvalTask) -> tuple[EvalResult, list[str]]:
        """Materialize and execute a single EvalTask, capturing any SFT lines."""
        mode_cfg = MODE_CONFIGS[self.mode]
        tmp_dir = Path(tempfile.mkdtemp(prefix=f"ps_eval_{task.task_id}_"))
        t0 = time.perf_counter()
        sft_lines: list[str] = []
        try:
            task_repo, _golden_diff = materialize_task(task, tmp_dir / "repo")
            run_settings = self.settings.model_copy(
                update={
                    "max_turns": mode_cfg["max_turns"],
                    "sandbox_timeout_sec": self.timeout_sec,
                }
            )
            if self.provider:
                run_settings.default_provider = run_settings.resolve_provider(self.provider)

            agent = PatchSightAgent(
                settings=run_settings,
                llm_client=self._llm_client,
                sandbox=self._sandbox,
            )

            tmp_sft_path = (tmp_dir / "sft.jsonl") if self.sft_output_path is not None else None

            async def _execute(preview_url: str | None) -> RepairReport:
                req = RepairRequest(
                    repo_path=str(task_repo),
                    test_command=task.test_command,
                    problem_statement=task.problem_statement,
                    preview_url=preview_url,
                    visual_spec=task.visual_spec,
                    provider=self.provider,
                    model=self.model,
                    max_turns=mode_cfg["max_turns"],
                    enable_branching=mode_cfg["enable_branching"],
                    enable_tavily=mode_cfg["enable_tavily"],
                    enable_vision=mode_cfg["enable_vision"],
                    sandbox_backend=self.sandbox_backend,  # type: ignore[arg-type]
                    routing_strategy=self.routing_strategy,  # type: ignore[arg-type]
                )
                return await agent.run(req, sft_output_path=tmp_sft_path)

            if task.category == "visual_ui" and mode_cfg["enable_vision"]:
                entry = task.visual_entry or "index.html"
                with serve_directory(task_repo) as (base_url, _server):
                    report = await _execute(f"{base_url}/{entry.lstrip('/')}")
            else:
                report = await _execute(None)

            if tmp_sft_path is not None and tmp_sft_path.exists():
                for raw_line in tmp_sft_path.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if line:
                        sft_lines.append(line)

            resolved_sb_backend = self.sandbox_backend
            winning_b = next(
                (b for b in report.branches if b.branch_id == report.winning_branch_id),
                None,
            )
            if winning_b is not None and winning_b.sandbox_result is not None:
                resolved_sb_backend = winning_b.sandbox_result.backend
            else:
                for b in report.branches:
                    if b.sandbox_result is not None:
                        resolved_sb_backend = b.sandbox_result.backend
                        break

            result = EvalResult(
                task_id=task.task_id,
                category=task.category,
                difficulty=task.difficulty,
                mode=self.mode,
                provider=report.provider or (self.provider or ""),
                model=report.model or (self.model or ""),
                routing_strategy=report.routing_strategy,
                escalated=report.escalated,
                models_used=list(report.models_used),
                sandbox_backend=resolved_sb_backend,
                verified=report.verified,
                status=report.status,
                winning_branch_id=report.winning_branch_id,
                patch_diff=report.patch_diff,
                turns_used=_turns_from_report(report),
                prompt_tokens=report.total_usage.prompt_tokens,
                cached_tokens=report.total_usage.cached_tokens,
                completion_tokens=report.total_usage.completion_tokens,
                total_tokens=report.total_usage.total_tokens,
                cost_usd=report.total_usage.cost_usd,
                duration_ms=report.total_duration_ms,
                failure_taxonomy=report.failure_taxonomy,
                timestamp=_utc_iso(),
            )
            return result, sft_lines
        except Exception:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            result = EvalResult(
                task_id=task.task_id,
                category=task.category,
                difficulty=task.difficulty,
                mode=self.mode,
                provider=self.provider or "",
                model=self.model or "",
                routing_strategy=self.routing_strategy,
                escalated=False,
                models_used=[],
                sandbox_backend=self.sandbox_backend,
                verified=False,
                status="error",
                winning_branch_id=None,
                patch_diff="",
                turns_used=0,
                prompt_tokens=0,
                cached_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                cost_usd=0.0,
                duration_ms=elapsed_ms,
                failure_taxonomy="runner_error",
                timestamp=_utc_iso(),
            )
            return result, []
        finally:
            _rmtree_force(tmp_dir)

    async def run_task(self, task: EvalTask) -> EvalResult:
        """Materialize and execute a single EvalTask through PatchSightAgent."""
        result, _sft_lines = await self._run_task_with_sft(task)
        return result

    async def run_suite(
        self,
        tasks: list[EvalTask],
        output_jsonl: Path,
    ) -> list[EvalResult]:
        """Run ``tasks`` with bounded concurrency and resumable JSONL checkpointing.

        Already-completed ``task_id`` entries in ``output_jsonl`` are skipped.
        Each newly completed result (and any SFT lines) is appended and flushed immediately
        under an ``asyncio.Lock`` to guarantee race-free, corruption-free output.
        """
        out_path = Path(output_jsonl)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if self.sft_output_path is not None:
            self.sft_output_path.parent.mkdir(parents=True, exist_ok=True)

        existing = _load_completed_results(out_path)
        completed_ids = {r.task_id for r in existing}
        results = list(existing)
        pending = [t for t in tasks if t.task_id not in completed_ids]

        if not pending:
            return results

        sem = asyncio.Semaphore(max(1, self.concurrency))
        write_lock = asyncio.Lock()

        shared_sb: SandboxBackend | None = None
        sft_fh = None
        try:
            if self._sandbox is None and self.sandbox_backend in {"nebius", "nebius_microvm"}:
                shared_sb = await asyncio.to_thread(
                    create_sandbox, "nebius_microvm", settings=self.settings
                )
                if hasattr(shared_sb, "warmup"):
                    await shared_sb.warmup()
                self._sandbox = shared_sb

            sft_fh = (
                self.sft_output_path.open("a", encoding="utf-8")
                if self.sft_output_path is not None
                else None
            )
            with out_path.open("a", encoding="utf-8") as fh:
                async def _worker(task: EvalTask) -> None:
                    async with sem:
                        result, sft_lines = await self._run_task_with_sft(task)
                    async with write_lock:
                        fh.write(result.model_dump_json() + "\n")
                        fh.flush()
                        if sft_fh is not None and sft_lines:
                            for line in sft_lines:
                                sft_fh.write(line + "\n")
                            sft_fh.flush()
                        results.append(result)
                        completed_ids.add(task.task_id)

                await asyncio.gather(*(_worker(t) for t in pending))
        finally:
            if sft_fh is not None:
                sft_fh.close()
            if shared_sb is not None:
                self._sandbox = None
                if hasattr(shared_sb, "get_telemetry_summary"):
                    self.last_sandbox_telemetry = shared_sb.get_telemetry_summary()
                await shared_sb.aclose()

        return results


def _group_stats(results: list[EvalResult], key: str) -> dict[str, dict[str, Any]]:
    buckets: dict[str, list[EvalResult]] = {}
    for r in results:
        label = str(getattr(r, key))
        buckets.setdefault(label, []).append(r)

    summary: dict[str, dict[str, Any]] = {}
    for label in sorted(buckets):
        items = buckets[label]
        total = len(items)
        passed = sum(1 for i in items if i.verified)
        summary[label] = {
            "total": total,
            "passed": passed,
            "pass_rate": round(passed / total, 4) if total else 0.0,
            "total_cost_usd": round(sum(i.cost_usd for i in items), 6),
        }
    return summary


def summarize_results(results: list[EvalResult]) -> EvalSummary:
    """Compute aggregate metrics across benchmark results."""
    total = len(results)
    if total == 0:
        return EvalSummary()

    passed = sum(1 for r in results if r.verified)
    total_cost = sum(r.cost_usd for r in results)
    total_duration = sum(r.duration_ms for r in results)
    total_prompt = sum(r.prompt_tokens for r in results)
    total_cached = sum(r.cached_tokens for r in results)

    taxonomy_counts: dict[str, int] = {}
    for r in results:
        if r.failure_taxonomy:
            taxonomy_counts[r.failure_taxonomy] = (
                taxonomy_counts.get(r.failure_taxonomy, 0) + 1
            )

    modes = sorted({r.mode for r in results if r.mode})
    escalated_count = sum(1 for r in results if r.escalated)
    fast_pass_count = sum(
        1
        for r in results
        if r.routing_strategy == "tiered" and r.verified and not r.escalated
    )
    return EvalSummary(
        total=total,
        passed=passed,
        pass_rate=round(passed / total, 4),
        by_category=_group_stats(results, "category"),
        by_difficulty=_group_stats(results, "difficulty"),
        failure_taxonomy_counts=dict(sorted(taxonomy_counts.items())),
        total_cost_usd=round(total_cost, 6),
        mean_cost_usd=round(total_cost / total, 6),
        mean_duration_ms=round(total_duration / total, 2),
        cached_token_ratio=round(total_cached / total_prompt, 4) if total_prompt else 0.0,
        modes=modes,
        escalated_count=escalated_count,
        fast_pass_count=fast_pass_count,
    )


def export_swebench_lite_predictions(results_jsonl: Path, output_jsonl: Path) -> int:
    """Export eval results JSONL to strict SWE-bench-Lite predictions JSONL format."""
    results = _load_completed_results(Path(results_jsonl))
    out_path = Path(output_jsonl)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    count = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for r in results:
            record = {
                "instance_id": r.task_id,
                "model_name_or_path": r.model,
                "model_patch": r.patch_diff,
            }
            fh.write(json.dumps(record) + "\n")
            count += 1
    return count


def format_markdown_report(summary: EvalSummary) -> str:
    """Render an honest Markdown summary report from an EvalSummary."""
    mode_label = ", ".join(summary.modes) if summary.modes else "unknown"
    lines = [
        "# PatchSight Benchmark Report",
        "",
        "## Overall",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Mode(s) | `{mode_label}` |",
        f"| Passed / Total | {summary.passed} / {summary.total} |",
        f"| Pass Rate | {summary.pass_rate * 100:.2f}% |",
        f"| Total Cost (USD) | ${summary.total_cost_usd:.6f} |",
        f"| Mean Cost / Task (USD) | ${summary.mean_cost_usd:.6f} |",
        f"| Mean Duration | {summary.mean_duration_ms / 1000.0:.2f}s |",
        f"| Cached Token Ratio | {summary.cached_token_ratio * 100:.2f}% |",
        "",
        "## By Category",
        "",
        "| Category | Passed | Total | Pass Rate | Total Cost (USD) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]

    if summary.by_category:
        for cat, stats in summary.by_category.items():
            lines.append(
                f"| `{cat}` | {stats['passed']} | {stats['total']} | "
                f"{stats['pass_rate'] * 100:.2f}% | ${stats['total_cost_usd']:.6f} |"
            )
    else:
        lines.append("| (none) | 0 | 0 | 0.00% | $0.000000 |")

    lines.extend(
        [
            "",
            "## By Difficulty",
            "",
            "| Difficulty | Passed | Total | Pass Rate | Total Cost (USD) |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )

    if summary.by_difficulty:
        for diff, stats in summary.by_difficulty.items():
            lines.append(
                f"| `{diff}` | {stats['passed']} | {stats['total']} | "
                f"{stats['pass_rate'] * 100:.2f}% | ${stats['total_cost_usd']:.6f} |"
            )
    else:
        lines.append("| (none) | 0 | 0 | 0.00% | $0.000000 |")

    lines.extend(
        [
            "",
            "## Failure Taxonomy",
            "",
            "| Taxonomy | Count |",
            "| --- | ---: |",
        ]
    )

    if summary.failure_taxonomy_counts:
        for label, count in summary.failure_taxonomy_counts.items():
            lines.append(f"| `{label}` | {count} |")
    else:
        lines.append("| (none) | 0 |")

    return "\n".join(lines) + "\n"


async def run_eval(
    suite: str = "default",
    mode: str = "branching",
    provider: str | None = None,
    model: str | None = None,
    limit: int | None = None,
    output: str | None = None,
    category: str | None = None,
    concurrency: int = 1,
    sft_output: str | None = None,
    task_ids: list[str] | None = None,
    routing_strategy: str = "single",
    sandbox_backend: str = "auto",
) -> EvalSummary:
    """CLI entrypoint invoked by ``patchsight eval``."""
    from evals.suite_core100.catalog import get_all_tasks

    _ = suite  # reserved for future suite selectors
    tasks = get_all_tasks(category=category, limit=None if task_ids else limit)
    if task_ids is not None:
        allowed = set(task_ids)
        tasks = [t for t in tasks if t.task_id in allowed]
        if limit is not None:
            tasks = tasks[:limit]
    out_path = Path(output) if output else Path(f"eval_results_{mode}.jsonl")

    runner = EvalRunner(
        mode=mode,  # type: ignore[arg-type]
        provider=provider,
        model=model,
        concurrency=concurrency,
        sft_output_path=Path(sft_output) if sft_output else None,
        routing_strategy=routing_strategy,
        sandbox_backend=sandbox_backend,
    )
    results = await runner.run_suite(tasks, out_path)
    summary = summarize_results(results)
    print(format_markdown_report(summary))
    return summary
