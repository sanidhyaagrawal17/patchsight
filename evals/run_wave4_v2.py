"""Wave 4 v0.2 live benchmark orchestrator for PatchSight (Nebius Token Factory + Tavily).

Executes:
  a) core100_nemotron_vl_v2: 100 tasks, branching_vl_tavily, nvidia/Nemotron-3.5-Super-VL
     (+ SFT -> core100_v2_sft.jsonl + SWE-bench-Lite -> core100_v2_swebench_preds.jsonl)
  b) ablation30_v2_branching_lightning: 30 stratified tasks, branching, nvidia/Nemotron-3_5-Lightning
  c) ablation30_v2_branching_deepseek_v41: 30 stratified tasks, branching, deepseek-ai/DeepSeek-V4.1-Flash-1017

Enforces a hard cumulative USD budget cap ($5.00), resumable JSONL checkpointing,
and computes a mechanical v0.1 vs v0.2 delta directly from the raw JSONL files.
Does NOT overwrite or delete any v0.1 artifacts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

from evals.run_wave4_suite import (
    SuiteSpec,
    _count_jsonl_lines,
    _cumulative_spend_usd,
    _detailed_stats,
    _run_suite_with_guard,
)
from evals.runner import (
    _load_completed_results,
    export_swebench_lite_predictions,
)
from evals.suite_core100.catalog import get_all_tasks
from patchsight.config import Settings

RESULTS_DIR = Path(__file__).resolve().parent / "results"
LOG_PATH = RESULTS_DIR / "wave4_v2_run.log"
STRATIFIED_IDS_PATH = RESULTS_DIR / "stratified_30_ids.json"
SUMMARY_JSON_PATH = RESULTS_DIR / "wave4_v2_summary.json"
V01_SUMMARY_PATH = RESULTS_DIR / "wave4a_summary.json"
HARD_BUDGET_USD = 5.00
CONCURRENCY = 5
TIMEOUT_SEC = 45

V01_JSONL_MAP: dict[str, Path] = {
    "core100_nemotron_vl": RESULTS_DIR / "core100_nemotron_vl_full.jsonl",
    "ablation30_branching_lightning": RESULTS_DIR / "ablation30_branching_lightning.jsonl",
    "ablation30_branching_deepseek_v41": RESULTS_DIR / "ablation30_branching_deepseek_v41.jsonl",
}


def _setup_logger() -> logging.Logger:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("wave4_v2")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fh = logging.FileHandler(LOG_PATH, mode="a", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    return logger


def _compute_pair_delta(
    v01_stats: dict[str, Any],
    v02_stats: dict[str, Any],
) -> dict[str, Any]:
    cats = sorted(set(v01_stats.get("by_category", {})) | set(v02_stats.get("by_category", {})))
    by_category_delta: dict[str, Any] = {}
    for cat in cats:
        c1 = v01_stats.get("by_category", {}).get(cat, {})
        c2 = v02_stats.get("by_category", {}).get(cat, {})
        p1 = int(c1.get("passed", 0))
        p2 = int(c2.get("passed", 0))
        r1 = round(float(c1.get("pass_rate", 0.0)) * 100.0, 2)
        r2 = round(float(c2.get("pass_rate", 0.0)) * 100.0, 2)
        by_category_delta[cat] = {
            "v01_passed": p1,
            "v02_passed": p2,
            "passed_delta": p2 - p1,
            "v01_pass_rate_pct": r1,
            "v02_pass_rate_pct": r2,
            "pass_rate_pct_delta": round(r2 - r1, 2),
        }

    t1 = v01_stats.get("failure_taxonomy_counts", {})
    t2 = v02_stats.get("failure_taxonomy_counts", {})
    all_tax = sorted(set(t1) | set(t2))
    taxonomy_delta = {
        tax: {
            "v01": int(t1.get(tax, 0)),
            "v02": int(t2.get(tax, 0)),
            "delta": int(t2.get(tax, 0)) - int(t1.get(tax, 0)),
        }
        for tax in all_tax
    }

    return {
        "v01_total": v01_stats["total"],
        "v02_total": v02_stats["total"],
        "v01_passed": v01_stats["passed"],
        "v02_passed": v02_stats["passed"],
        "passed_delta": v02_stats["passed"] - v01_stats["passed"],
        "v01_pass_rate_pct": v01_stats["pass_rate_pct"],
        "v02_pass_rate_pct": v02_stats["pass_rate_pct"],
        "pass_rate_pct_delta": round(v02_stats["pass_rate_pct"] - v01_stats["pass_rate_pct"], 2),
        "v01_total_cost_usd": v01_stats["total_cost_usd"],
        "v02_total_cost_usd": v02_stats["total_cost_usd"],
        "cost_usd_delta": round(v02_stats["total_cost_usd"] - v01_stats["total_cost_usd"], 6),
        "v01_mean_tokens": round(v01_stats["total_tokens"] / v01_stats["total"], 1) if v01_stats["total"] else 0.0,
        "v02_mean_tokens": round(v02_stats["total_tokens"] / v02_stats["total"], 1) if v02_stats["total"] else 0.0,
        "v01_mean_duration_s": v01_stats["mean_duration_s"],
        "v02_mean_duration_s": v02_stats["mean_duration_s"],
        "v01_mean_turns": v01_stats["mean_turns"],
        "v02_mean_turns": v02_stats["mean_turns"],
        "by_category": by_category_delta,
        "failure_taxonomy": taxonomy_delta,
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

        if spec.name == "core100_nemotron_vl_v2":
            slice30 = [r for r in results if r.task_id in strat_set]
            slice_stats = _detailed_stats(slice30)
            slice_stats["mode"] = spec.mode
            slice_stats["provider"] = spec.provider
            slice_stats["model"] = spec.model
            slice_stats["source_suite"] = spec.name
            suites_out["ablation30_v2_branching_vl_tavily_nemotron_vl_slice"] = slice_stats

    # Compute mechanical v0.1 vs v0.2 deltas directly from raw JSONL files.
    v01_vs_v02_delta: dict[str, Any] = {}
    pair_defs = [
        ("core100_nemotron_vl", V01_JSONL_MAP["core100_nemotron_vl"], "core100_nemotron_vl_v2", False),
        (
            "ablation30_branching_vl_tavily_nemotron_vl_slice",
            V01_JSONL_MAP["core100_nemotron_vl"],
            "ablation30_v2_branching_vl_tavily_nemotron_vl_slice",
            True,
        ),
        (
            "ablation30_branching_lightning",
            V01_JSONL_MAP["ablation30_branching_lightning"],
            "ablation30_v2_branching_lightning",
            False,
        ),
        (
            "ablation30_branching_deepseek_v41",
            V01_JSONL_MAP["ablation30_branching_deepseek_v41"],
            "ablation30_v2_branching_deepseek_v41",
            False,
        ),
    ]
    for label, v01_path, v02_suite_key, slice_strat in pair_defs:
        if v01_path.exists() and v02_suite_key in suites_out:
            v01_results = _load_completed_results(v01_path)
            if slice_strat:
                v01_results = [r for r in v01_results if r.task_id in strat_set]
            v01_stats = _detailed_stats(v01_results)
            v01_vs_v02_delta[label] = _compute_pair_delta(v01_stats, suites_out[v02_suite_key])

    sft_path = RESULTS_DIR / "core100_v2_sft.jsonl"
    preds_path = RESULTS_DIR / "core100_v2_swebench_preds.jsonl"

    return {
        "version": "v0.2",
        "hard_budget_cap_usd": HARD_BUDGET_USD,
        "budget_cap_triggered": budget_cap_triggered,
        "total_spend_usd": round(total_spend, 6),
        "stratified_30_count": len(stratified_ids),
        "sft_record_count": _count_jsonl_lines(sft_path),
        "swebench_prediction_count": _count_jsonl_lines(preds_path),
        "suites": suites_out,
        "v01_vs_v02_delta": v01_vs_v02_delta,
    }


async def main_async() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    logger = _setup_logger()
    settings = Settings()
    logger.info(
        "Wave 4 v0.2 config: max_tokens_budget=%d max_cost_usd=%.2f max_turns=%d max_branches=%d concurrency=%d timeout_sec=%d",
        settings.max_tokens_budget,
        settings.max_cost_usd,
        settings.max_turns,
        settings.max_branches,
        CONCURRENCY,
        TIMEOUT_SEC,
    )

    all_tasks = get_all_tasks()
    if len(all_tasks) != 100:
        raise RuntimeError(f"Expected 100 Core-100 tasks, loaded {len(all_tasks)}")

    if not STRATIFIED_IDS_PATH.exists():
        raise RuntimeError(f"Missing stratified IDs file: {STRATIFIED_IDS_PATH}")
    stratified_ids: list[str] = json.loads(STRATIFIED_IDS_PATH.read_text(encoding="utf-8"))
    if len(stratified_ids) != 30:
        raise RuntimeError(f"Expected 30 stratified IDs, loaded {len(stratified_ids)}")
    strat_set = set(stratified_ids)
    strat_tasks = [t for t in all_tasks if t.task_id in strat_set]

    specs = [
        SuiteSpec(
            name="core100_nemotron_vl_v2",
            mode="branching_vl_tavily",
            provider="nebius",
            model="nvidia/Nemotron-3.5-Super-VL",
            output_jsonl=RESULTS_DIR / "core100_nemotron_vl_v2.jsonl",
            use_stratified_30=False,
            concurrency=CONCURRENCY,
            timeout_sec=TIMEOUT_SEC,
            sft_output_jsonl=RESULTS_DIR / "core100_v2_sft.jsonl",
            export_swebench_path=RESULTS_DIR / "core100_v2_swebench_preds.jsonl",
        ),
        SuiteSpec(
            name="ablation30_v2_branching_lightning",
            mode="branching",
            provider="nebius",
            model="nvidia/Nemotron-3_5-Lightning",
            output_jsonl=RESULTS_DIR / "ablation30_v2_branching_lightning.jsonl",
            use_stratified_30=True,
            concurrency=CONCURRENCY,
            timeout_sec=TIMEOUT_SEC,
        ),
        SuiteSpec(
            name="ablation30_v2_branching_deepseek_v41",
            mode="branching",
            provider="nebius",
            model="deepseek-ai/DeepSeek-V4.1-Flash-1017",
            output_jsonl=RESULTS_DIR / "ablation30_v2_branching_deepseek_v41.jsonl",
            use_stratified_30=True,
            concurrency=CONCURRENCY,
            timeout_sec=TIMEOUT_SEC,
        ),
    ]

    budget_cap_triggered = False
    for spec in specs:
        spend_so_far = _cumulative_spend_usd(specs)
        if spend_so_far >= HARD_BUDGET_USD:
            budget_cap_triggered = True
            logger.warning(
                "Skipping %s because spend $%.4f >= cap $%.2f",
                spec.name,
                spend_so_far,
                HARD_BUDGET_USD,
            )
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
        f"[wave4_v2] DONE budget_cap_triggered={budget_cap_triggered} "
        f"total_spend=${summary['total_spend_usd']:.4f} "
        f"sft={summary['sft_record_count']} preds={summary['swebench_prediction_count']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
