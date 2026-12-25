"""Wave 4A live benchmark orchestrator for PatchSight (Nebius Token Factory + Tavily).

Executes:
  a) core100_nemotron_vl_full: 100 tasks, branching_vl_tavily, nvidia/Nemotron-3.5-Super-VL (+ SFT + SWE-bench-Lite export)
  b) ablation30_oneshot_nemotron_vl: 30 stratified tasks, oneshot, nvidia/Nemotron-3.5-Super-VL
  c) ablation30_linear_nemotron_vl: 30 stratified tasks, linear, nvidia/Nemotron-3.5-Super-VL
  d) ablation30_branching_lightning: 30 stratified tasks, branching, nvidia/Nemotron-3_5-Lightning
  e) ablation30_branching_deepseek_v41: 30 stratified tasks, branching, deepseek-ai/DeepSeek-V4.1-Flash-1017

Enforces a hard cumulative USD budget cap ($8.00) and supports resumable JSONL checkpointing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.runner import (
    EvalRunner,
    _load_completed_results,
    export_swebench_lite_predictions,
    summarize_results,
)
from evals.schema import EvalMode, EvalResult, EvalTask
from evals.suite_core100.catalog import get_all_tasks
from patchsight.config import Settings

RESULTS_DIR = Path(__file__).resolve().parent / "results"
LOG_PATH = RESULTS_DIR / "wave4a_run.log"
STRATIFIED_IDS_PATH = RESULTS_DIR / "stratified_30_ids.json"
SUMMARY_JSON_PATH = RESULTS_DIR / "wave4a_summary.json"
HARD_BUDGET_USD = 8.00


@dataclass(frozen=True)
class SuiteSpec:
    name: str
    mode: EvalMode
    provider: str
    model: str
    output_jsonl: Path
    use_stratified_30: bool
    concurrency: int = 4
    timeout_sec: int = 45
    sft_output_jsonl: Path | None = None
    export_swebench_path: Path | None = None


def _select_evenly(items: list[EvalTask], k: int) -> list[EvalTask]:
    if k <= 0 or not items:
        return []
    ordered = sorted(items, key=lambda t: t.task_id)
    if len(ordered) <= k:
        return ordered
    if k == 1:
        return [ordered[0]]
    # Deterministic evenly spaced indices spanning start..end.
    indices = [round(i * (len(ordered) - 1) / (k - 1)) for i in range(k)]
    # Deduplicate while preserving order if rounding collided.
    picked: list[EvalTask] = []
    used: set[int] = set()
    for idx in indices:
        while idx in used and idx + 1 < len(ordered):
            idx += 1
        while idx in used and idx - 1 >= 0:
            idx -= 1
        if idx not in used:
            used.add(idx)
            picked.append(ordered[idx])
    return picked


def build_stratified_30_ids(all_tasks: list[EvalTask]) -> list[str]:
    """Deterministically pick 10 python_multifile + 10 javascript_multifile + 10 visual_ui.

    Target per category: 3 easy, 4 medium, 3 hard (falling back deterministically if a
    bucket has fewer than target items).
    """
    categories = ("python_multifile", "javascript_multifile", "visual_ui")
    targets = {"easy": 3, "medium": 4, "hard": 3}
    selected_ids: list[str] = []

    for cat in categories:
        cat_tasks = [t for t in all_tasks if t.category == cat]
        cat_picked: list[EvalTask] = []
        picked_set: set[str] = set()
        for diff in ("easy", "medium", "hard"):
            bucket = [t for t in cat_tasks if t.difficulty == diff]
            chosen = _select_evenly(bucket, targets[diff])
            for t in chosen:
                if t.task_id not in picked_set:
                    picked_set.add(t.task_id)
                    cat_picked.append(t)
        # Fill any shortfall deterministically from remaining tasks in same category.
        if len(cat_picked) < 10:
            remainder = sorted(
                (t for t in cat_tasks if t.task_id not in picked_set),
                key=lambda t: t.task_id,
            )
            for t in remainder[: 10 - len(cat_picked)]:
                picked_set.add(t.task_id)
                cat_picked.append(t)
        assert len(cat_picked) == 10, f"Expected 10 tasks for {cat}, got {len(cat_picked)}"
        selected_ids.extend(t.task_id for t in sorted(cat_picked, key=lambda t: t.task_id))

    assert len(selected_ids) == 30
    assert len(set(selected_ids)) == 30
    return selected_ids


def _setup_logger() -> logging.Logger:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("wave4a")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fh = logging.FileHandler(LOG_PATH, mode="a", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)
    # Also suppress noisy httpx/playwright INFO spam in stdout; keep file logger focused.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    return logger


def _cumulative_spend_usd(specs: list[SuiteSpec]) -> float:
    total = 0.0
    for spec in specs:
        if spec.output_jsonl.exists():
            for r in _load_completed_results(spec.output_jsonl):
                total += r.cost_usd
    return total


def _count_jsonl_lines(path: Path | None) -> int:
    if path is None or not path.exists():
        return 0
    return sum(1 for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip())


async def _run_suite_with_guard(
    spec: SuiteSpec,
    tasks: list[EvalTask],
    *,
    settings: Settings,
    spend_before_suite: float,
    budget_cap_usd: float,
    logger: logging.Logger,
) -> tuple[list[EvalResult], bool]:
    """Execute a suite with bounded concurrency, live checkpointing, and budget guard."""
    spec.output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    if spec.sft_output_jsonl is not None:
        spec.sft_output_jsonl.parent.mkdir(parents=True, exist_ok=True)

    existing = _load_completed_results(spec.output_jsonl)
    completed_ids = {r.task_id for r in existing}
    results = list(existing)
    suite_spend = sum(r.cost_usd for r in existing)
    pending = [t for t in tasks if t.task_id not in completed_ids]

    logger.info(
        "Suite %s starting: mode=%s model=%s total=%d existing=%d pending=%d concurrency=%d",
        spec.name,
        spec.mode,
        spec.model,
        len(tasks),
        len(existing),
        len(pending),
        spec.concurrency,
    )
    print(
        f"[{spec.name}] start: {len(existing)}/{len(tasks)} cached, "
        f"{len(pending)} pending (mode={spec.mode}, model={spec.model}, conc={spec.concurrency})",
        flush=True,
    )

    if not pending:
        return results, False

    runner = EvalRunner(
        settings=settings,
        mode=spec.mode,
        provider=spec.provider,
        model=spec.model,
        timeout_sec=spec.timeout_sec,
        concurrency=spec.concurrency,
        sft_output_path=spec.sft_output_jsonl,
    )

    sem = asyncio.Semaphore(max(1, spec.concurrency))
    write_lock = asyncio.Lock()
    stop_event = asyncio.Event()
    budget_hit = False
    new_done = 0
    t_suite = time.perf_counter()

    # spend_before_suite excludes this suite's existing spend; compute baseline correctly.
    other_spend = spend_before_suite - suite_spend

    sft_fh = (
        spec.sft_output_jsonl.open("a", encoding="utf-8")
        if spec.sft_output_jsonl is not None
        else None
    )
    try:
        with spec.output_jsonl.open("a", encoding="utf-8") as fh:
            async def _worker(task: EvalTask) -> None:
                nonlocal suite_spend, budget_hit, new_done
                async with sem:
                    if stop_event.is_set():
                        return
                    result, sft_lines = await runner._run_task_with_sft(task)
                async with write_lock:
                    fh.write(result.model_dump_json() + "\n")
                    fh.flush()
                    if sft_fh is not None and sft_lines:
                        for line in sft_lines:
                            sft_fh.write(line + "\n")
                        sft_fh.flush()
                    results.append(result)
                    completed_ids.add(result.task_id)
                    suite_spend += result.cost_usd
                    new_done += 1
                    cum_spend = other_spend + suite_spend

                    logger.info(
                        "[%s] %d/%d %s verified=%s status=%s tax=%s turns=%d tok=%d cached=%d cost=$%.6f dur=%.1fs cum=$%.4f",
                        spec.name,
                        len(results),
                        len(tasks),
                        result.task_id,
                        result.verified,
                        result.status,
                        result.failure_taxonomy or "-",
                        result.turns_used,
                        result.total_tokens,
                        result.cached_tokens,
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
    finally:
        if sft_fh is not None:
            sft_fh.close()

    return results, budget_hit


def _detailed_stats(results: list[EvalResult]) -> dict[str, Any]:
    s = summarize_results(results)
    total_prompt = sum(r.prompt_tokens for r in results)
    total_cached = sum(r.cached_tokens for r in results)
    total_completion = sum(r.completion_tokens for r in results)
    total_tokens = sum(r.total_tokens for r in results)
    total_duration_ms = sum(r.duration_ms for r in results)
    verified_turns = [r.turns_used for r in results if r.verified]
    mean_turns = round(sum(r.turns_used for r in results) / len(results), 2) if results else 0.0
    mean_verified_turns = (
        round(sum(verified_turns) / len(verified_turns), 2) if verified_turns else 0.0
    )
    status_counts = dict(sorted(Counter(r.status for r in results).items()))
    return {
        "total": s.total,
        "passed": s.passed,
        "pass_rate": s.pass_rate,
        "pass_rate_pct": round(s.pass_rate * 100.0, 2),
        "total_cost_usd": s.total_cost_usd,
        "mean_cost_usd": s.mean_cost_usd,
        "total_prompt_tokens": total_prompt,
        "total_cached_tokens": total_cached,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "cached_token_ratio": s.cached_token_ratio,
        "cached_token_ratio_pct": round(s.cached_token_ratio * 100.0, 2),
        "total_duration_ms": round(total_duration_ms, 2),
        "mean_duration_ms": s.mean_duration_ms,
        "mean_duration_s": round(s.mean_duration_ms / 1000.0, 2),
        "mean_turns": mean_turns,
        "mean_verified_turns": mean_verified_turns,
        "status_counts": status_counts,
        "by_category": s.by_category,
        "by_difficulty": s.by_difficulty,
        "failure_taxonomy_counts": s.failure_taxonomy_counts,
        "modes": s.modes,
    }


def build_summary(
    specs: list[SuiteSpec],
    stratified_ids: list[str],
    budget_cap_triggered: bool,
) -> dict[str, Any]:
    strat_set = set(stratified_ids)
    suites_out: dict[str, Any] = {}
    total_spend = 0.0

    for spec in specs:
        results = _load_completed_results(spec.output_jsonl)
        stats = _detailed_stats(results)
        stats["mode"] = spec.mode
        stats["provider"] = spec.provider
        stats["model"] = spec.model
        stats["output_jsonl"] = str(spec.output_jsonl.relative_to(RESULTS_DIR.parent.parent))
        suites_out[spec.name] = stats
        total_spend += stats["total_cost_usd"]

        if spec.name == "core100_nemotron_vl_full":
            slice30 = [r for r in results if r.task_id in strat_set]
            slice_stats = _detailed_stats(slice30)
            slice_stats["mode"] = spec.mode
            slice_stats["provider"] = spec.provider
            slice_stats["model"] = spec.model
            slice_stats["source_suite"] = spec.name
            suites_out["ablation30_branching_vl_tavily_nemotron_vl_slice"] = slice_stats

    sft_path = RESULTS_DIR / "core100_sft.jsonl"
    preds_path = RESULTS_DIR / "core100_swebench_preds.jsonl"

    return {
        "hard_budget_cap_usd": HARD_BUDGET_USD,
        "budget_cap_triggered": budget_cap_triggered,
        "total_spend_usd": round(total_spend, 6),
        "stratified_30_count": len(stratified_ids),
        "sft_record_count": _count_jsonl_lines(sft_path),
        "swebench_prediction_count": _count_jsonl_lines(preds_path),
        "suites": suites_out,
    }


async def main_async() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    logger = _setup_logger()
    settings = Settings()

    all_tasks = get_all_tasks()
    if len(all_tasks) != 100:
        raise RuntimeError(f"Expected 100 Core-100 tasks, loaded {len(all_tasks)}")

    stratified_ids = build_stratified_30_ids(all_tasks)
    STRATIFIED_IDS_PATH.write_text(
        json.dumps(stratified_ids, indent=2) + "\n",
        encoding="utf-8",
    )
    strat_set = set(stratified_ids)
    strat_tasks = [t for t in all_tasks if t.task_id in strat_set]
    strat_breakdown = Counter((t.category, t.difficulty) for t in strat_tasks)
    logger.info("Stratified 30 breakdown: %s", dict(sorted(strat_breakdown.items())))

    specs = [
        SuiteSpec(
            name="core100_nemotron_vl_full",
            mode="branching_vl_tavily",
            provider="nebius",
            model="nvidia/Nemotron-3.5-Super-VL",
            output_jsonl=RESULTS_DIR / "core100_nemotron_vl_full.jsonl",
            use_stratified_30=False,
            concurrency=4,
            timeout_sec=45,
            sft_output_jsonl=RESULTS_DIR / "core100_sft.jsonl",
            export_swebench_path=RESULTS_DIR / "core100_swebench_preds.jsonl",
        ),
        SuiteSpec(
            name="ablation30_oneshot_nemotron_vl",
            mode="oneshot",
            provider="nebius",
            model="nvidia/Nemotron-3.5-Super-VL",
            output_jsonl=RESULTS_DIR / "ablation30_oneshot_nemotron_vl.jsonl",
            use_stratified_30=True,
            concurrency=4,
            timeout_sec=45,
        ),
        SuiteSpec(
            name="ablation30_linear_nemotron_vl",
            mode="linear",
            provider="nebius",
            model="nvidia/Nemotron-3.5-Super-VL",
            output_jsonl=RESULTS_DIR / "ablation30_linear_nemotron_vl.jsonl",
            use_stratified_30=True,
            concurrency=4,
            timeout_sec=45,
        ),
        SuiteSpec(
            name="ablation30_branching_lightning",
            mode="branching",
            provider="nebius",
            model="nvidia/Nemotron-3_5-Lightning",
            output_jsonl=RESULTS_DIR / "ablation30_branching_lightning.jsonl",
            use_stratified_30=True,
            concurrency=4,
            timeout_sec=45,
        ),
        SuiteSpec(
            name="ablation30_branching_deepseek_v41",
            mode="branching",
            provider="nebius",
            model="deepseek-ai/DeepSeek-V4.1-Flash-1017",
            output_jsonl=RESULTS_DIR / "ablation30_branching_deepseek_v41.jsonl",
            use_stratified_30=True,
            concurrency=4,
            timeout_sec=45,
        ),
    ]

    budget_cap_triggered = False
    for spec in specs:
        spend_so_far = _cumulative_spend_usd(specs)
        if spend_so_far >= HARD_BUDGET_USD:
            budget_cap_triggered = True
            logger.warning("Skipping %s because spend $%.4f >= cap $%.2f", spec.name, spend_so_far, HARD_BUDGET_USD)
            print(f"[{spec.name}] SKIPPED (budget cap reached: ${spend_so_far:.4f})", flush=True)
            break

        suite_tasks = strat_tasks if spec.use_stratified_30 else all_tasks
        _results, hit_cap = await _run_suite_with_guard(
            spec,
            suite_tasks,
            settings=settings,
            spend_before_suite=spend_so_far,
            budget_cap_usd=HARD_BUDGET_USD,
            logger=logger,
        )

        if spec.export_swebench_path is not None and spec.output_jsonl.exists():
            exported = export_swebench_lite_predictions(spec.output_jsonl, spec.export_swebench_path)
            logger.info("Exported %d SWE-bench-Lite predictions to %s", exported, spec.export_swebench_path)
            print(f"[{spec.name}] exported {exported} SWE-bench-Lite predictions", flush=True)

        if hit_cap:
            budget_cap_triggered = True
            break

    summary = build_summary(specs, stratified_ids, budget_cap_triggered)
    SUMMARY_JSON_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    logger.info("Wrote summary JSON to %s (total_spend=$%.6f)", SUMMARY_JSON_PATH, summary["total_spend_usd"])
    print(
        f"[wave4a] DONE budget_cap_triggered={budget_cap_triggered} "
        f"total_spend=${summary['total_spend_usd']:.4f} "
        f"sft={summary['sft_record_count']} preds={summary['swebench_prediction_count']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
