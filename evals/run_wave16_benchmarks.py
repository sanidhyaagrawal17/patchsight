"""Wave 16 live benchmark orchestrator for PatchSight.

Executes two live benchmark suites against Nebius Token Factory + Tavily +
Nebius ConTree MicroVM Sandboxes:
  a) ablation30_v2_tiered_nvidia: 30 stratified tasks, branching_vl_tavily,
     routing_strategy="tiered" (Nemotron-3_5-Lightning -> Nemotron-3.5-Super-VL),
     explicit sandbox_backend="subprocess" for apples-to-apples comparison with
     Wave 4 v0.2 30-task baselines.
  b) contree20_v2_nemotron_vl: 20 stratified code tasks (10 Python + 10 JS),
     branching_vl_tavily, nvidia/Nemotron-3.5-Super-VL, routing_strategy="single",
     sandbox_backend="nebius_microvm" using a single shared, pre-warmed
     NebiusMicroVMSandbox instance, plus a lightweight local HardenedSubprocessSandbox
     per-command timing probe.

Enforces a hard cumulative USD budget cap ($1.50), supports resumable JSONL
checkpointing, logs verbose per-task details to the system temp directory, and
writes clean relative-POSIX summary artifacts to evals/results/wave16_summary.json.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.run_wave4_suite import _detailed_stats
from evals.runner import (
    EvalRunner,
    _load_completed_results,
    _run_git,
    materialize_task,
)
from evals.schema import EvalMode, EvalResult, EvalTask
from evals.suite_core100.catalog import get_all_tasks
from patchsight.config import Settings
from patchsight.sandbox import (
    HardenedSubprocessSandbox,
    NebiusMicroVMSandbox,
    SandboxBackend,
    create_sandbox,
)
from patchsight.workspace import _rmtree_force

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(__file__).resolve().parent / "results"
STRATIFIED_IDS_PATH = RESULTS_DIR / "stratified_30_ids.json"
CORE100_V2_JSONL = RESULTS_DIR / "core100_nemotron_vl_v2.jsonl"
SUITE_A_JSONL = RESULTS_DIR / "ablation30_v2_tiered_nvidia.jsonl"
SUITE_B_JSONL = RESULTS_DIR / "contree20_v2_nemotron_vl.jsonl"
SUMMARY_JSON_PATH = RESULTS_DIR / "wave16_summary.json"
LOG_PATH = Path(tempfile.gettempdir()) / "patchsight_wave16_bench.log"

HARD_BUDGET_USD = 1.50
CODE_CATEGORIES = ("python_multifile", "javascript_multifile")


@dataclass(frozen=True)
class Wave16SuiteSpec:
    name: str
    mode: EvalMode
    provider: str
    model: str | None
    routing_strategy: str
    sandbox_backend: str
    output_jsonl: Path
    concurrency: int
    timeout_sec: int


def _setup_logger() -> logging.Logger:
    logger = logging.getLogger("wave16_bench")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fh = logging.FileHandler(LOG_PATH, mode="a", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)
    for noisy in ("httpx", "httpcore", "urllib3", "playwright", "contree_sdk"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return logger


def _cumulative_spend_usd(paths: list[Path]) -> float:
    total = 0.0
    for path in paths:
        if path.exists():
            for res in _load_completed_results(path):
                total += res.cost_usd
    return total


def _failed_task_records(results: list[EvalResult]) -> list[dict[str, Any]]:
    failed: list[dict[str, Any]] = []
    for r in sorted(results, key=lambda x: x.task_id):
        if not r.verified:
            failed.append(
                {
                    "task_id": r.task_id,
                    "category": r.category,
                    "difficulty": r.difficulty,
                    "status": r.status,
                    "failure_taxonomy": r.failure_taxonomy or "unknown",
                    "escalated": r.escalated,
                    "models_used": list(r.models_used),
                    "turns_used": r.turns_used,
                    "cost_usd": round(r.cost_usd, 6),
                    "duration_s": round(r.duration_ms / 1000.0, 2),
                }
            )
    return failed


async def _run_suite_with_guard(
    spec: Wave16SuiteSpec,
    tasks: list[EvalTask],
    *,
    settings: Settings,
    spend_before_suite: float,
    budget_cap_usd: float,
    logger: logging.Logger,
    sandbox: SandboxBackend | None = None,
) -> tuple[list[EvalResult], bool]:
    """Execute a Wave 16 suite with bounded concurrency, checkpointing, and budget cap."""
    spec.output_jsonl.parent.mkdir(parents=True, exist_ok=True)

    existing = _load_completed_results(spec.output_jsonl)
    completed_ids = {r.task_id for r in existing}
    results = list(existing)
    suite_spend = sum(r.cost_usd for r in existing)
    pending = [t for t in tasks if t.task_id not in completed_ids]

    logger.info(
        "Suite %s starting: mode=%s model=%s routing=%s sandbox=%s total=%d existing=%d pending=%d conc=%d timeout=%ds",
        spec.name,
        spec.mode,
        spec.model or "<tiered-default>",
        spec.routing_strategy,
        spec.sandbox_backend,
        len(tasks),
        len(existing),
        len(pending),
        spec.concurrency,
        spec.timeout_sec,
    )
    print(
        f"[{spec.name}] start: {len(existing)}/{len(tasks)} cached, "
        f"{len(pending)} pending (routing={spec.routing_strategy}, "
        f"sandbox={spec.sandbox_backend}, conc={spec.concurrency})",
        flush=True,
    )

    if not pending:
        return results, False

    runner = EvalRunner(
        settings=settings,
        mode=spec.mode,
        provider=spec.provider,
        model=spec.model,
        sandbox=sandbox,
        timeout_sec=spec.timeout_sec,
        concurrency=spec.concurrency,
        routing_strategy=spec.routing_strategy,
        sandbox_backend=spec.sandbox_backend,
    )

    sem = asyncio.Semaphore(max(1, spec.concurrency))
    write_lock = asyncio.Lock()
    stop_event = asyncio.Event()
    budget_hit = False
    new_done = 0
    t_suite = time.perf_counter()

    other_spend = spend_before_suite - suite_spend

    with spec.output_jsonl.open("a", encoding="utf-8") as fh:
        async def _worker(task: EvalTask) -> None:
            nonlocal suite_spend, budget_hit, new_done
            async with sem:
                if stop_event.is_set():
                    return
                result, _sft_lines = await runner._run_task_with_sft(task)
            async with write_lock:
                fh.write(result.model_dump_json() + "\n")
                fh.flush()
                results.append(result)
                completed_ids.add(result.task_id)
                suite_spend += result.cost_usd
                new_done += 1
                cum_spend = other_spend + suite_spend

                logger.info(
                    "[%s] %d/%d %s verified=%s status=%s tax=%s esc=%s sb=%s turns=%d tok=%d cost=$%.6f dur=%.1fs cum=$%.4f",
                    spec.name,
                    len(results),
                    len(tasks),
                    result.task_id,
                    result.verified,
                    result.status,
                    result.failure_taxonomy or "-",
                    result.escalated,
                    result.sandbox_backend,
                    result.turns_used,
                    result.total_tokens,
                    result.cost_usd,
                    result.duration_ms / 1000.0,
                    cum_spend,
                )

                if new_done % 5 == 0 or len(results) == len(tasks):
                    passed = sum(1 for r in results if r.verified)
                    elapsed = time.perf_counter() - t_suite
                    print(
                        f"[{spec.name}] {len(results)}/{len(tasks)} "
                        f"pass={passed}/{len(results)} ({100.0 * passed / len(results):.1f}%) "
                        f"suite=${suite_spend:.4f} cum=${cum_spend:.4f} elapsed={elapsed:.0f}s",
                        flush=True,
                    )

                if cum_spend >= budget_cap_usd and not stop_event.is_set():
                    budget_hit = True
                    stop_event.set()
                    logger.warning(
                        "HARD BUDGET CAP REACHED: cumulative spend $%.4f >= $%.2f; stopping new tasks.",
                        cum_spend,
                        budget_cap_usd,
                    )
                    print(
                        f"[{spec.name}] BUDGET CAP HIT: cum=${cum_spend:.4f} >= ${budget_cap_usd:.2f}",
                        flush=True,
                    )

        await asyncio.gather(*(_worker(t) for t in pending))

    return results, budget_hit


async def _run_local_subprocess_probe(
    py_task: EvalTask,
    js_task: EvalTask,
    *,
    runs_per_task: int = 3,
    timeout_sec: int = 45,
) -> dict[str, Any]:
    """Measure local HardenedSubprocessSandbox per-command execution latency."""
    sb = HardenedSubprocessSandbox()

    async def _probe_task(task: EvalTask) -> list[float]:
        tmp_dir = Path(tempfile.mkdtemp(prefix=f"ps_w16_probe_{task.task_id}_"))
        try:
            repo_dir, golden_diff = materialize_task(task, tmp_dir / "repo")
            if golden_diff.strip():
                normalized = golden_diff if golden_diff.endswith("\n") else golden_diff + "\n"
                _run_git(["apply", "-"], cwd=repo_dir, input_bytes=normalized.encode("utf-8"))
            timings: list[float] = []
            for _ in range(runs_per_task):
                t0 = time.perf_counter()
                await sb.run(repo_dir, task.test_command, timeout_sec=timeout_sec)
                timings.append(round((time.perf_counter() - t0) * 1000.0, 2))
            return timings
        finally:
            _rmtree_force(tmp_dir)

    py_timings = await _probe_task(py_task)
    js_timings = await _probe_task(js_task)
    all_timings = py_timings + js_timings
    return {
        "runs_per_task": runs_per_task,
        "python_task_id": py_task.task_id,
        "python_command": py_task.test_command,
        "python_runs_ms": py_timings,
        "python_mean_ms": round(sum(py_timings) / len(py_timings), 2) if py_timings else 0.0,
        "node_task_id": js_task.task_id,
        "node_command": js_task.test_command,
        "node_runs_ms": js_timings,
        "node_mean_ms": round(sum(js_timings) / len(js_timings), 2) if js_timings else 0.0,
        "overall_mean_ms": round(sum(all_timings) / len(all_timings), 2) if all_timings else 0.0,
    }


def _build_suite_a_summary(
    spec: Wave16SuiteSpec,
    results: list[EvalResult],
    super_vl_all: list[EvalResult],
    strat_set: set[str],
    settings: Settings,
) -> dict[str, Any]:
    stats = _detailed_stats(results)
    stats["mode"] = spec.mode
    stats["provider"] = spec.provider
    stats["model"] = f"tiered:{settings.nebius_fast_model}->{settings.nebius_primary_model}"
    stats["fast_model"] = settings.nebius_fast_model
    stats["primary_model"] = settings.nebius_primary_model
    stats["routing_strategy"] = spec.routing_strategy
    stats["sandbox_backend"] = spec.sandbox_backend
    stats["output_jsonl"] = spec.output_jsonl.relative_to(REPO_ROOT).as_posix()

    fast_only = [r for r in results if (not r.escalated) and r.category != "visual_ui"]
    escalated = [r for r in results if r.escalated]
    direct_vis = [r for r in results if r.category == "visual_ui"]

    stats["tier_breakdown"] = {
        "fast_pass_only_count": len(fast_only),
        "fast_pass_verified_count": sum(1 for r in fast_only if r.verified),
        "escalated_count": len(escalated),
        "escalated_verified_count": sum(1 for r in escalated if r.verified),
        "direct_visual_super_vl_count": len(direct_vis),
        "direct_visual_verified_count": sum(1 for r in direct_vis if r.verified),
    }

    svl_30 = [r for r in super_vl_all if r.task_id in strat_set]
    svl_30_passed = sum(1 for r in svl_30 if r.verified)
    svl_30_cost = round(sum(r.cost_usd for r in svl_30), 6)
    tiered_30_passed = sum(1 for r in results if r.verified)
    tiered_30_cost = round(sum(r.cost_usd for r in results), 6)
    savings_all30_pct = (
        round((svl_30_cost - tiered_30_cost) / svl_30_cost * 100.0, 2)
        if svl_30_cost > 0
        else 0.0
    )

    svl_code20 = [r for r in svl_30 if r.category in CODE_CATEGORIES]
    tiered_code20 = [r for r in results if r.category in CODE_CATEGORIES]
    svl_code20_passed = sum(1 for r in svl_code20 if r.verified)
    tiered_code20_passed = sum(1 for r in tiered_code20 if r.verified)
    svl_code20_cost = round(sum(r.cost_usd for r in svl_code20), 6)
    tiered_code20_cost = round(sum(r.cost_usd for r in tiered_code20), 6)
    savings_code20_pct = (
        round((svl_code20_cost - tiered_code20_cost) / svl_code20_cost * 100.0, 2)
        if svl_code20_cost > 0
        else 0.0
    )

    stats["comparison_vs_super_vl_30"] = {
        "super_vl_total": len(svl_30),
        "tiered_total": len(results),
        "super_vl_passed": svl_30_passed,
        "tiered_passed": tiered_30_passed,
        "pass_delta": tiered_30_passed - svl_30_passed,
        "total_cost_usd_super_vl": svl_30_cost,
        "total_cost_usd_tiered": tiered_30_cost,
        "cost_savings_usd_all30": round(svl_30_cost - tiered_30_cost, 6),
        "cost_savings_pct_all30": savings_all30_pct,
        "code20_passed_super_vl": svl_code20_passed,
        "code20_passed_tiered": tiered_code20_passed,
        "code20_pass_delta": tiered_code20_passed - svl_code20_passed,
        "code20_cost_usd_super_vl": svl_code20_cost,
        "code20_cost_usd_tiered": tiered_code20_cost,
        "code20_cost_savings_usd": round(svl_code20_cost - tiered_code20_cost, 6),
        "cost_savings_pct_code20": savings_code20_pct,
    }
    stats["failed_tasks"] = _failed_task_records(results)
    return stats


def _build_suite_b_summary(
    spec: Wave16SuiteSpec,
    results: list[EvalResult],
    super_vl_all: list[EvalResult],
    code20_ids: set[str],
    contree_telemetry: dict[str, Any],
    local_probe_ms: dict[str, Any],
) -> dict[str, Any]:
    stats = _detailed_stats(results)
    stats["mode"] = spec.mode
    stats["provider"] = spec.provider
    stats["model"] = spec.model
    stats["routing_strategy"] = spec.routing_strategy
    stats["sandbox_backend"] = spec.sandbox_backend
    stats["output_jsonl"] = spec.output_jsonl.relative_to(REPO_ROOT).as_posix()
    stats["contree_microvm_telemetry"] = contree_telemetry
    stats["local_subprocess_probe_ms"] = local_probe_ms

    local_20 = [r for r in super_vl_all if r.task_id in code20_ids]
    local_stats = _detailed_stats(local_20)
    local_mean_s = local_stats["mean_duration_s"]
    contree_mean_s = stats["mean_duration_s"]

    stats["comparison_vs_local_subprocess_20"] = {
        "local_total": local_stats["total"],
        "contree_total": stats["total"],
        "local_passed": local_stats["passed"],
        "contree_passed": stats["passed"],
        "passed_delta": stats["passed"] - local_stats["passed"],
        "local_pass_rate_pct": local_stats["pass_rate_pct"],
        "contree_pass_rate_pct": stats["pass_rate_pct"],
        "local_total_cost_usd": local_stats["total_cost_usd"],
        "contree_total_cost_usd": stats["total_cost_usd"],
        "local_mean_duration_s": local_mean_s,
        "contree_mean_duration_s": contree_mean_s,
        "wall_clock_overhead_s": round(contree_mean_s - local_mean_s, 2),
        "wall_clock_ratio_x": round(contree_mean_s / local_mean_s, 2) if local_mean_s > 0 else 0.0,
    }
    stats["failed_tasks"] = _failed_task_records(results)
    return stats


async def main_async() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    logger = _setup_logger()
    settings = Settings()

    all_tasks = get_all_tasks()
    if len(all_tasks) != 100:
        raise RuntimeError(f"Expected 100 Core-100 tasks, loaded {len(all_tasks)}")

    if not STRATIFIED_IDS_PATH.exists():
        raise RuntimeError(f"Missing stratified IDs file: {STRATIFIED_IDS_PATH}")
    stratified_ids: list[str] = json.loads(STRATIFIED_IDS_PATH.read_text(encoding="utf-8"))
    if len(stratified_ids) != 30:
        raise RuntimeError(f"Expected 30 stratified IDs, loaded {len(stratified_ids)}")

    strat_set = set(stratified_ids)
    strat_30_tasks = [t for t in all_tasks if t.task_id in strat_set]
    if len(strat_30_tasks) != 30:
        raise RuntimeError(f"Expected 30 stratified tasks, matched {len(strat_30_tasks)}")

    code_20_tasks = [t for t in strat_30_tasks if t.category in CODE_CATEGORIES]
    py_count = sum(1 for t in code_20_tasks if t.category == "python_multifile")
    js_count = sum(1 for t in code_20_tasks if t.category == "javascript_multifile")
    if len(code_20_tasks) != 20 or py_count != 10 or js_count != 10:
        raise RuntimeError(
            f"Expected 20 code tasks (10 Python + 10 JS), got total={len(code_20_tasks)} py={py_count} js={js_count}"
        )
    code20_ids = {t.task_id for t in code_20_tasks}

    spec_a = Wave16SuiteSpec(
        name="ablation30_v2_tiered_nvidia",
        mode="branching_vl_tavily",
        provider="nebius",
        model=None,
        routing_strategy="tiered",
        sandbox_backend="subprocess",
        output_jsonl=SUITE_A_JSONL,
        concurrency=5,
        timeout_sec=45,
    )
    spec_b = Wave16SuiteSpec(
        name="contree20_v2_nemotron_vl",
        mode="branching_vl_tavily",
        provider="nebius",
        model="nvidia/Nemotron-3.5-Super-VL",
        routing_strategy="single",
        sandbox_backend="nebius_microvm",
        output_jsonl=SUITE_B_JSONL,
        concurrency=4,
        timeout_sec=60,
    )
    tracked_paths = [spec_a.output_jsonl, spec_b.output_jsonl]

    logger.info(
        "Wave 16 start: budget_cap=$%.2f fast=%s primary=%s",
        HARD_BUDGET_USD,
        settings.nebius_fast_model,
        settings.nebius_primary_model,
    )
    print(
        f"[wave16] start: budget_cap=${HARD_BUDGET_USD:.2f} "
        f"suite_a=30(tiered/subprocess) suite_b=20(Super-VL/nebius_microvm)",
        flush=True,
    )

    budget_cap_triggered = False

    # Suite A: 30-task Tiered NVIDIA on explicit local HardenedSubprocessSandbox.
    spend_before_a = _cumulative_spend_usd(tracked_paths)
    if spend_before_a >= HARD_BUDGET_USD:
        budget_cap_triggered = True
        results_a = _load_completed_results(spec_a.output_jsonl)
        print(f"[{spec_a.name}] SKIPPED (budget cap reached: ${spend_before_a:.4f})", flush=True)
    else:
        local_sb = HardenedSubprocessSandbox()
        results_a, hit_cap_a = await _run_suite_with_guard(
            spec_a,
            strat_30_tasks,
            settings=settings,
            spend_before_suite=spend_before_a,
            budget_cap_usd=HARD_BUDGET_USD,
            logger=logger,
            sandbox=local_sb,
        )
        if hit_cap_a:
            budget_cap_triggered = True

    # Lightweight local subprocess per-command timing probe (1 Python + 1 JS, 3 runs each).
    py_probe_task = next(t for t in code_20_tasks if t.category == "python_multifile")
    js_probe_task = next(t for t in code_20_tasks if t.category == "javascript_multifile")
    local_probe_ms = await _run_local_subprocess_probe(
        py_probe_task,
        js_probe_task,
        runs_per_task=3,
        timeout_sec=45,
    )
    logger.info("Local subprocess probe: %s", json.dumps(local_probe_ms))
    print(
        f"[wave16] local subprocess probe: py={local_probe_ms['python_mean_ms']}ms "
        f"node={local_probe_ms['node_mean_ms']}ms overall={local_probe_ms['overall_mean_ms']}ms",
        flush=True,
    )

    # Load any existing Suite B MicroVM telemetry so cached re-runs never clobber it.
    prev_contree_telemetry: dict[str, Any] = {}
    if SUMMARY_JSON_PATH.exists():
        try:
            prev_summary = json.loads(SUMMARY_JSON_PATH.read_text(encoding="utf-8"))
            cand = (
                prev_summary.get("suites", {})
                .get(spec_b.name, {})
                .get("contree_microvm_telemetry", {})
            )
            if isinstance(cand, dict) and int(cand.get("total_runs", 0) or 0) > 0:
                prev_contree_telemetry = cand
        except Exception:
            prev_contree_telemetry = {}

    # Suite B: 20-task ConTree MicroVM with ONE shared pre-warmed NebiusMicroVMSandbox.
    contree_telemetry: dict[str, Any] = {}
    existing_b = _load_completed_results(spec_b.output_jsonl)
    completed_b_ids = {r.task_id for r in existing_b}
    pending_b = [t for t in code_20_tasks if t.task_id not in completed_b_ids]
    spend_before_b = _cumulative_spend_usd(tracked_paths)
    if not pending_b:
        results_b = list(existing_b)
        contree_telemetry = dict(prev_contree_telemetry)
        logger.info(
            "Suite %s already cached (%d/%d); skipping ConTree warmup and preserving telemetry (total_runs=%d).",
            spec_b.name,
            len(existing_b),
            len(code_20_tasks),
            int(contree_telemetry.get("total_runs", 0) or 0),
        )
        print(
            f"[{spec_b.name}] cached ({len(existing_b)}/{len(code_20_tasks)}); "
            f"skipped ConTree warmup (preserved total_runs={contree_telemetry.get('total_runs', 0)})",
            flush=True,
        )
    elif budget_cap_triggered or spend_before_b >= HARD_BUDGET_USD:
        budget_cap_triggered = True
        results_b = list(existing_b)
        contree_telemetry = dict(prev_contree_telemetry)
        print(f"[{spec_b.name}] SKIPPED (budget cap reached: ${spend_before_b:.4f})", flush=True)
    else:
        shared_sb = create_sandbox("nebius_microvm", settings=settings)
        if not isinstance(shared_sb, NebiusMicroVMSandbox):
            raise RuntimeError(f"Expected NebiusMicroVMSandbox, got {type(shared_sb).__name__}")
        try:
            t_warm = time.perf_counter()
            warm_summary = await shared_sb.warmup(
                include_pytest=True,
                include_node=True,
                timeout_sec=180,
            )
            warm_elapsed_s = round(time.perf_counter() - t_warm, 2)
            logger.info("ConTree warmup done in %.2fs: %s", warm_elapsed_s, json.dumps(warm_summary))
            print(
                f"[{spec_b.name}] warmup done in {warm_elapsed_s:.2f}s: "
                f"cold_import={warm_summary.get('cold_image_import_ms')} "
                f"cow_build={warm_summary.get('cow_snapshot_build_ms')}",
                flush=True,
            )
            results_b, hit_cap_b = await _run_suite_with_guard(
                spec_b,
                code_20_tasks,
                settings=settings,
                spend_before_suite=spend_before_b,
                budget_cap_usd=HARD_BUDGET_USD,
                logger=logger,
                sandbox=shared_sb,
            )
            if hit_cap_b:
                budget_cap_triggered = True
        finally:
            contree_telemetry = shared_sb.get_telemetry_summary()
            await shared_sb.aclose()
        if int(contree_telemetry.get("total_runs", 0) or 0) == 0 and prev_contree_telemetry:
            contree_telemetry = dict(prev_contree_telemetry)

    super_vl_all = _load_completed_results(CORE100_V2_JSONL)
    suite_a_summary = _build_suite_a_summary(spec_a, results_a, super_vl_all, strat_set, settings)
    suite_b_summary = _build_suite_b_summary(
        spec_b,
        results_b,
        super_vl_all,
        code20_ids,
        contree_telemetry,
        local_probe_ms,
    )

    total_spend_usd = round(
        suite_a_summary["total_cost_usd"] + suite_b_summary["total_cost_usd"], 6
    )

    summary = {
        "wave": "wave16",
        "hard_budget_cap_usd": HARD_BUDGET_USD,
        "budget_cap_triggered": budget_cap_triggered,
        "total_spend_usd": total_spend_usd,
        "suites": {
            spec_a.name: suite_a_summary,
            spec_b.name: suite_b_summary,
        },
    }
    SUMMARY_JSON_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    logger.info("Wrote Wave 16 summary to %s (total_spend=$%.6f)", SUMMARY_JSON_PATH, total_spend_usd)
    print(
        f"[wave16] DONE budget_cap_triggered={budget_cap_triggered} total_spend=${total_spend_usd:.4f} "
        f"suite_a={suite_a_summary['passed']}/{suite_a_summary['total']} (${suite_a_summary['total_cost_usd']:.4f}) "
        f"suite_b={suite_b_summary['passed']}/{suite_b_summary['total']} (${suite_b_summary['total_cost_usd']:.4f})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
