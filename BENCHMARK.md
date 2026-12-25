# PatchSight Benchmark Report (Core-100)

All metrics in this report are computed directly from raw JSONL evaluation logs in `evals/results/` (`wave4a_summary.json` for v0.1 and `wave4_v2_summary.json` for v0.2). No scores are estimated or rounded upward.

---

## 1. Benchmark Design (Core-100)

Core-100 is a 100-task multi-file repair suite spanning **10 self-contained repositories** (`evals/suite_core100/codebases/`). Every task is mechanically verified to **FAIL at baseline** and **PASS with its golden patch** before evaluation (`100/100`).

| Category | Tasks | Repositories | Verification Method |
| :--- | ---: | :--- | :--- |
| `python_multifile` | 40 | `py_auth_api`, `py_billing`, `py_query_engine`, `py_scheduler` | `pytest` unit & integration suites across multiple modules |
| `javascript_multifile` | 30 | `js_async_queue`, `js_router_http`, `js_state_store` | `node --test` async, routing, and state-store tests |
| `visual_ui` | 30 | `web_dashboard`, `web_forms_modal`, `web_pricing` | Real Playwright DOM/layout/contrast/overflow assertions + `1280x720` VL screenshot inspection |
| **Total** | **100** | **10 repositories** | **100/100 baseline FAIL, 100/100 golden PASS** |

Difficulty distribution across Core-100: **36 `easy`**, **47 `medium`**, **17 `hard`**.

---

## 2. Eval-Driven Engineering Loop (v0.1 -> v0.2)

Both full Core-100 runs evaluated `nvidia/Nemotron-3.5-Super-VL` in `branching_vl_tavily` mode (`B=2` parallel git worktree branches + Playwright VL verification + Tavily live doc grounding) via Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/`).

Between v0.1 and v0.2, three targeted changes were driven directly by v0.1 failure logs:

1. **Raised shared token budget cap (`64k` -> `200k`) across `B=2` branches**: Eliminated premature aborts on multi-file JS and Playwright visual tasks (`budget_exhausted` dropped from **23** to **4**).
2. **Pruned stale screenshot payloads (`strip_old_images`)**: Prevented unpruned base64 PNGs from compounding across turns, increasing the prompt prefix cache hit rate by **10.8x** (`0.40%` -> `4.32%`).
3. **Calibrated VLM verification gate**: Reduced false rejections while preserving real visual defect enforcement on Playwright-rendered screenshots.

### Overall Core-100 Comparison (`nvidia/Nemotron-3.5-Super-VL`)

| Metric | v0.1 (`64k` cap) | v0.2 (`200k` cap + pruning) | Delta |
| :--- | ---: | ---: | ---: |
| **Passed** | `70/100` (`70.00%`) | **`87/100` (`87.00%`)** | **+17 (`+17.0 pp`)** |
| **Task Diff (Fixed / Regressed)** | — | `17 fixed / 0 regressed` | `0 regressions` |
| **Total Cost (USD)** | `$1.2231` | `$1.7774` | `+$0.5543` |
| **Mean Cost / Task (USD)** | `$0.0122` | `$0.0178` | `+$0.0055` |
| **Total Tokens (Prompt + Completion)** | `3,544,497` | `5,105,649` | `+1,561,152` |
| **Cached Token Ratio** | `0.40%` (`13,008 / 3,273,003`) | **`4.32%`** (`199,456 / 4,616,288`) | **`+3.92 pp`** |
| **Mean Latency / Task** | `33.98s` | `51.55s` | `+17.57s` |
| **Mean Turns (All / Verified)** | `8.03` / `6.23` | `9.71` / `7.67` | `+1.68` / `+1.44` |
| **`budget_exhausted`** | `23` | **`4`** | **`-19`** |
| **`max_turns_exhausted`** | `3` | **`2`** | **`-1`** |
| **`visual_verification_failed`** | `4` | `7` | `+3` |

*Note:* The rise in `visual_verification_failed` (`4` -> `7`) occurs because tasks that previously aborted early with `budget_exhausted` now reach the full 24-turn horizon and are strictly rejected by the VL verification gate rather than running out of tokens.

### Category Breakdown (Core-100)

| Category | v0.1 Passed | v0.1 Cost | v0.2 Passed | v0.2 Cost | Delta |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `python_multifile` (40) | `40/40` (`100.00%`) | `$0.2228` | **`40/40` (`100.00%`)** | `$0.2395` | `0` (`0.0 pp`) |
| `javascript_multifile` (30) | `22/30` (`73.33%`) | `$0.3555` | **`28/30` (`93.33%`)** | `$0.4413` | **`+6` (`+20.0 pp`)** |
| `visual_ui` (30) | `8/30` (`26.67%`) | `$0.6449` | **`19/30` (`63.33%`)** | `$1.0967` | **`+11` (`+36.66 pp`)** |

### Difficulty Breakdown (Core-100)

| Difficulty | v0.1 Passed | v0.1 Cost | v0.2 Passed | v0.2 Cost | Delta |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `easy` (36) | `24/36` (`66.67%`) | `$0.4395` | **`30/36` (`83.33%`)** | `$0.6922` | **`+6` (`+16.66 pp`)** |
| `medium` (47) | `34/47` (`72.34%`) | `$0.5505` | **`44/47` (`93.62%`)** | `$0.7292` | **`+10` (`+21.28 pp`)** |
| `hard` (17) | `12/17` (`70.59%`) | `$0.2332` | **`13/17` (`76.47%`)** | `$0.3560` | **`+1` (`+5.88 pp`)** |

---

## 3. Stratified 30-Task Ablation (`nvidia/Nemotron-3.5-Super-VL`)

The stratified 30-task slice (`evals/results/stratified_30_ids.json`) samples **10 `python_multifile`**, **10 `javascript_multifile`**, and **10 `visual_ui`** tasks (**9 `easy`**, **12 `medium`**, **9 `hard`**):

- **Python (10):** `py-auth-01`, `py-auth-03`, `py-auth-04`, `py-billing-05`, `py-billing-06`, `py-query-03`, `py-query-06`, `py-scheduler-07`, `py-scheduler-08`, `py-scheduler-10`
- **JavaScript (10):** `js-queue-01`, `js-queue-03`, `js-queue-04`, `js-queue-06`, `js-router-04`, `js-router-06`, `js-router-09`, `js-store-06`, `js-store-09`, `js-store-10`
- **Visual UI (10):** `vis-dash-01`, `vis-dash-02`, `vis-dash-10`, `vis-forms-01`, `vis-forms-05`, `vis-forms-10`, `vis-pricing-02`, `vis-pricing-08`, `vis-pricing-09`, `vis-pricing-10`

| Mode | Passed | Py / JS / Visual | Total Cost | Mean Latency | Mean Turns | Cached % | Failure Taxonomy |
| :--- | ---: | :---: | ---: | ---: | ---: | ---: | :--- |
| `oneshot` (v0.1) | `0/30` (`0.00%`) | `0 / 0 / 0` | `$0.0729` | `12.90s` | `3.00` | `0.00%` | `max_turns_exhausted: 30` |
| `linear` (v0.1, no VL gate) | `25/30` (`83.33%`) | `10 / 5 / 10` | `$0.2321` | `18.47s` | `6.53` | `0.00%` | `max_turns_exhausted: 5` |
| `branching_vl_tavily` (v0.1, `64k`) | `20/30` (`66.67%`) | `10 / 8 / 2` | `$0.3996` | `32.40s` | `8.43` | `0.41%` | `budget_exhausted: 8`, `visual_verification_failed: 2` |
| **`branching_vl_tavily` (v0.2, `200k`)** | **`28/30` (`93.33%`)** | **`10 / 10 / 8`** | `$0.5388` | `49.04s` | `9.80` | `5.46%` | `budget_exhausted: 1`, `visual_verification_failed: 1` |

Key ablation findings:

- **`oneshot` fails completely (`0/30`)**: Multi-file repairs require iterative tool-calling and test feedback; single-pass editing hits the 3-turn ceiling on every task.
- **Parallel branching doubles JavaScript pass rate**: On `javascript_multifile`, `linear` scores `5/10` (`50%`) whereas `branching_vl_tavily` v0.2 reaches `10/10` (`100%`).
- **Honest note on `linear` vs. `branching_vl_tavily` for `visual_ui`**: `linear` achieved `10/10` on `visual_ui` because it runs **without** the strict Playwright + VLM visual verification gate (`pytest` DOM assertions only). Enabling the VL gate increases strictness and latency, rejecting 2 subtle visual cases in v0.2 (`vis-forms-10`, `vis-pricing-08`).

---

## 4. Cross-Model Evaluation on Nebius Token Factory (Stratified 30 Tasks)

All three models were evaluated on the identical 30-task stratified slice under v0.2 (`200k` token cap). Non-VL models (`Lightning`, `DeepSeek-V4.1-Flash`) ran in `branching` mode (code + Playwright DOM assertions without the VLM screenshot gate).

| Model | Mode | Passed | Py / JS / Visual | Easy / Med / Hard | Total Cost | Mean / Task | Mean Latency | Mean Turns | Cached % | Failure Taxonomy |
| :--- | :--- | ---: | :---: | :---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`nvidia/Nemotron-3.5-Super-VL`** | `branching_vl_tavily` | **`28/30` (`93.33%`)** | `10 / 10 / 8` | `9 / 12 / 7` | `$0.5388` | `$0.0180` | `49.04s` | `9.80` | `5.46%` | `budget_exhausted: 1`, `visual_verification_failed: 1` |
| `nvidia/Nemotron-3_5-Lightning` | `branching` | `21/30` (`70.00%`) | `7 / 6 / 8` | `8 / 9 / 4` | **`$0.0821`** | **`$0.0027`** | **`26.31s`** | `11.87` | `24.77%` | `max_turns_exhausted: 5`, `tests_failed: 4` |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `branching` | `19/30` (`63.33%`) | `9 / 5 / 5` | `8 / 8 / 3` | `$0.2810` | `$0.0094` | `77.97s` | `13.03` | **`77.15%`** | `tests_failed: 6`, `max_turns_exhausted: 5` |

### v0.1 (`64k`) Reference on Non-VL Models

| Model | v0.1 Passed | v0.2 Passed | v0.1 Cost | v0.2 Cost | v0.1 Cached % | v0.2 Cached % |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `nvidia/Nemotron-3_5-Lightning` | `21/30` (`70.00%`) | `21/30` (`70.00%`) | `$0.0757` | `$0.0821` | `20.39%` | `24.77%` |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `20/30` (`66.67%`) | `19/30` (`63.33%`) | `$0.1755` | `$0.2810` | `79.09%` | `77.15%` |

### Trade-Off Summary

- **Highest Accuracy (`Nemotron-3.5-Super-VL`)**: Best overall (`28/30`, `93.33%`) and strongest on `hard` tasks (`7/9`, `77.78%`). VL visual verification adds strictness and latency (`49.04s` mean) to catch layout/contrast regressions that DOM-only tests miss.
- **Lowest Cost & Fastest (`Nemotron-3_5-Lightning`)**: At `$0.0821` total (`$0.0027/task`), Lightning is **6.6x cheaper** (`0.5388 / 0.0821 = 6.56x`) and **1.9x faster** (`26.31s` vs `49.04s`) than Super-VL while hitting `21/30` (`70.00%`), making it well-suited for fast triage or routing.
- **Highest Prefix Cache Hit Rate (`DeepSeek-V4.1-Flash-1017`)**: Reaches **`77.15%`** cached prompt tokens in v0.2 (`79.09%` in v0.1) and strong Python reliability (`9/10`), but suffers higher latency (`77.97s` mean), lower JS/Visual pass rates (`5/10` each), and more `tests_failed` exits (`6`).

### Wave Budget Telemetry

| Wave | Hard Cap | Actual Spend | Cap Triggered |
| :--- | ---: | ---: | :---: |
| Wave 4A (v0.1 full + ablations) | `$8.00` | `$1.7794` | `false` |
| Wave 4 v0.2 (Core-100 + cross-model) | `$5.00` | `$2.1405` | `false` |
| **Combined Live Spend** | **`$13.00`** | **`$3.9199`** | **`false`** |

---

## 5. Honest Failure Taxonomy (v0.2 — 13 Remaining Failures)

All 13 failures from `evals/results/core100_nemotron_vl_v2.jsonl` are listed below verbatim. Zero `python_multifile` tasks failed.

| Failure Mode | Count | Share of Failures |
| :--- | ---: | ---: |
| `visual_verification_failed` | **7** | `53.8%` |
| `budget_exhausted` | **4** | `30.8%` |
| `max_turns_exhausted` | **2** | `15.4%` |
| **Total Failures** | **13** | **`100.0%`** |

### Complete List of v0.2 Failed Tasks

| Task ID | Category | Difficulty | Failure Taxonomy | Turns | Total Tokens | Cost (USD) | Duration | v0.1 Status |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `vis-dash-07` | `visual_ui` | `easy` | `visual_verification_failed` | 24 | 147,199 | `$0.0493` | `115.9s` | `failed:budget_exhausted` |
| `vis-dash-08` | `visual_ui` | `easy` | `visual_verification_failed` | 24 | 136,986 | `$0.0469` | `128.4s` | `failed:budget_exhausted` |
| `vis-forms-09` | `visual_ui` | `easy` | `visual_verification_failed` | 24 | 207,992 | `$0.0675` | `284.0s` | `failed:budget_exhausted` |
| `vis-pricing-01` | `visual_ui` | `easy` | `visual_verification_failed` | 24 | 186,850 | `$0.0696` | `178.8s` | `failed:budget_exhausted` |
| `vis-pricing-04` | `visual_ui` | `easy` | `visual_verification_failed` | 24 | 137,833 | `$0.0498` | `162.4s` | `failed:visual_verification_failed` |
| `vis-pricing-06` | `visual_ui` | `easy` | `visual_verification_failed` | 24 | 144,740 | `$0.0492` | `228.0s` | `failed:visual_verification_failed` |
| `vis-pricing-08` | `visual_ui` | `hard` | `visual_verification_failed` | 24 | 155,436 | `$0.0568` | `188.1s` | `failed:budget_exhausted` |
| `vis-dash-06` | `visual_ui` | `medium` | `budget_exhausted` | 21 | 212,194 | `$0.0779` | `288.7s` | `failed:budget_exhausted` |
| `vis-forms-03` | `visual_ui` | `medium` | `budget_exhausted` | 23 | 210,741 | `$0.0747` | `173.1s` | `failed:budget_exhausted` |
| `vis-forms-04` | `visual_ui` | `medium` | `budget_exhausted` | 22 | 204,878 | `$0.0689` | `217.1s` | `failed:budget_exhausted` |
| `vis-forms-10` | `visual_ui` | `hard` | `budget_exhausted` | 22 | 201,955 | `$0.0613` | `175.2s` | `failed:visual_verification_failed` |
| `js-router-03` | `javascript_multifile` | `hard` | `max_turns_exhausted` | 24 | 124,449 | `$0.0412` | `59.1s` | `failed:budget_exhausted` |
| `js-store-04` | `javascript_multifile` | `hard` | `max_turns_exhausted` | 24 | 169,616 | `$0.0717` | `115.4s` | `failed:max_turns_exhausted` |

Notice the dominant remaining gap: **11 of 13 failures are `visual_ui`**, driven by multi-turn Playwright screenshot iteration and strict VL verification (`easy` tasks like `vis-dash-07`, `vis-forms-09`, and `vis-pricing-01` often hit the 24-turn limit while attempting to satisfy subtle CSS/layout constraints). The only 2 non-visual failures are both `hard` JavaScript tasks (`js-router-03`, `js-store-04`).

---

## 6. Data Artifacts & Reproducibility

### Committed Evaluation Artifacts (`evals/results/`)

| File | Records | Description |
| :--- | ---: | :--- |
| `core100_nemotron_vl_v2.jsonl` | `100` | Full v0.2 Core-100 task-level logs (`nvidia/Nemotron-3.5-Super-VL`, `branching_vl_tavily`) |
| `core100_v2_swebench_preds.jsonl` | `100` | SWE-bench-Lite formatted predictions exported from v0.2 |
| `ablation30_v2_branching_lightning.jsonl` | `30` | v0.2 cross-model run (`nvidia/Nemotron-3_5-Lightning`) |
| `ablation30_v2_branching_deepseek_v41.jsonl` | `30` | v0.2 cross-model run (`deepseek-ai/DeepSeek-V4.1-Flash-1017`) |
| `core100_nemotron_vl_full.jsonl` | `100` | v0.1 Core-100 baseline (`64k` token cap) |
| `ablation30_oneshot_nemotron_vl.jsonl` | `30` | v0.1 `oneshot` ablation |
| `ablation30_linear_nemotron_vl.jsonl` | `30` | v0.1 `linear` ablation |
| `ablation30_branching_lightning.jsonl` | `30` | v0.1 `Lightning` run |
| `ablation30_branching_deepseek_v41.jsonl` | `30` | v0.1 `DeepSeek-V4.1-Flash` run |
| `stratified_30_ids.json` | `30` | Frozen list of stratified task IDs (`10 Py + 10 JS + 10 Visual`) |
| `wave4a_summary.json` | — | Aggregated v0.1 summary statistics |
| `wave4_v2_summary.json` | — | Aggregated v0.2 summary & v0.1->v0.2 deltas |

### Gitignored Local SFT Artifacts

`evals/results/core100_v2_sft.jsonl` (**87** verified Nebius Data Lab SFT trajectories) and `evals/results/core100_sft.jsonl` (**70** v0.1 trajectories) are excluded from git by the `*_sft.jsonl` rule in `.gitignore` due to their size (~2.6 MB / ~1.5 MB). To regenerate `core100_v2_sft.jsonl` locally, run the v0.2 orchestrator below with your `NEBIUS_API_KEY` and `TAVILY_API_KEY` configured.

### Exact Reproduction Commands

```bash
# Install dependencies + Playwright Chromium
pip install -e ".[dev,visual]"
playwright install chromium

# Configure .env with NEBIUS_API_KEY and TAVILY_API_KEY
cp .env.example .env

# Run the full v0.2 Core-100 + cross-model stratified suite
# (resumable JSONL checkpointing; enforces $5.00 hard USD cap)
python -m evals.run_wave4_v2

# Run the v0.1 baseline & ablation suite (oneshot / linear / branching)
python -m evals.run_wave4_suite
```
