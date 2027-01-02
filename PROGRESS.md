# Progress Tracker — PatchSight
Last Updated: 2027-01-02 (Current CI: **`112/112` pytest passing** on `main` / `ubuntu-latest`)

## Perks & Account Setup
- [x] Devpost registered for Nebius AI Builder Hackathon (`nebiusaibuilderhackathon.devpost.com`, deadline Mar 12, 2027 1:30 AM IST)
- [x] Nebius Token Factory activated via promo code ($29.50 balance active, Project ID `aiproject-e00ww6rv5w6dme505z`)
- [x] Mint `NEBIUS_API_KEY` (`patchsight-local`) and save to gitignored `.env`
- [x] Tavily $25 Nebius Builder credits active (`0 / 4,125 credits`), minted `TAVILY_API_KEY` (`patchsight-local`) and saved to `.env`
- [x] Nebius Sandboxes Beta **approved & live** (`2026-12-28`, `contree-sdk==0.5.9`, 50 concurrent ops, `$24.77` Nebius balance after VAT)
- [ ] Optional: Claim $100 LangSmith credit / Composio free GitHub connection / $1 Nebius Agentic AI Builder cert later

## Wave 1 — Core Infrastructure & Hardened Sandbox (DONE — Commit `c5943ff`)
- [x] `w1-core-infra`: `pyproject.toml`, `.venv`, `config.py`, `models.py`, `telemetry.py`, `llm_client.py`, `context.py`, `doc_search.py`, `tests/test_llm_telemetry_context.py`
- [x] `w1-sandbox-ws`: `workspace.py`, `sandbox.py`, `visual.py`, `composio_pr.py`, `tests/test_workspace_sandbox.py`
- [x] Wave 1 Verifier pass: **28/28 tests passing (`5.03s`)**, 0 security/honesty violations, committed on `main` (`c5943ff`)

## Wave 2 — Agent Loop, CLI, GitHub Action & Web UI (DONE — Commit `f0e0320`)
- [x] `w2-agent`: `src/patchsight/tools.py`, `src/patchsight/agent.py`, `src/patchsight/visual.py` (`viewport` dict fix), `tests/test_agent_tools.py` (ReAct tool loop + fail-closed `finish` + multimodal visual check + adaptive `B=2` worktree rollback + SFT export)
- [x] `w2-cli-ui`: `src/patchsight/cli.py` (`patchsight fix|eval|serve|doctor`), `Dockerfile`, `action.yml`, `src/patchsight/server.py`, `static/{index.html,style.css,app.js}`, `tests/test_cli_api.py`
- [x] Wave 2 Verifier pass: caught & fixed SSE event contract mismatch (`"type"` + nested `turn`/`verification`/`report`/`usage`) + `cli.py` Rich escaping; committed on `main` (`f0e0320`)
- [x] 4-Specialist Audit & Hardening Pass (`qa-tester`, `code-auditor`, `sec-auditor`, `vis-auditor` + re-verification): fixed all P0/Critical/P1/High/P2 findings (`action.yml` env-mapping + random delimiter, locked `run_tests`, Playwright SSRF/`file://` guard, atomic tool-pair pruning, fail-closed visual gate, single-turn race fix, Windows temp cleanup, FastAPI security headers + LRU + `screenshot_path` guard, CSS Grid `min-width: 0` fix with `0` overflow across `1440`/`1024`/`390` and `0` console errors); **56/56 tests passing**, committed on `main` (`9453fac`)
- [x] Live Nebius smoke test (`7bbda28`): `patchsight doctor --live-check` HTTP 200 (17 models on global `api.tokenfactory.nebius.com/v1/`), live Tavily `2` citations (`docs.python.org`), live `Nemotron-3.5-Super-VL` **2/2 VERIFIED** (`py-billing-01` $0.0068 / 29.8s, `vis-dash-01` $0.0142 / 60.2s with multimodal visual check)

## Wave 3 — 100-Task Multi-File + Visual Benchmark (DONE — Commit `7f076a8`)
- [x] `w3-runner`: `evals/{schema,runner,visual_harness}.py`, `evals/suite_core100/catalog.py`, `tests/test_evals_runner.py` (resumable JSONL + 4 modes + SWE-bench-Lite exporter)
- [x] `w3-py-40`: 40 multi-file Python tasks across 4 codebases (`py_billing`, `py_scheduler`, `py_query_engine`, `py_auth_api`)
- [x] `w3-js-30`: 30 multi-file Node.js ESM tasks across 3 codebases (`js_state_store`, `js_router_http`, `js_async_queue`)
- [x] `w3-vis-30`: 30 real headless Chromium Playwright visual/UI tasks across 3 web apps (`web_dashboard`, `web_pricing`, `web_forms_modal`)
- [x] Wave 3 Independent Mechanical Gate (`w3-verifier`): **100/100 baseline FAIL, 100/100 golden PASS**, `0` leaked temp dirs, **68/68 pytest passing**, committed on `main` (`7f076a8`)

## Wave 4 — Live Nebius Evals, v0.2 Optimization, CI & Portfolio Hygiene (DONE — `8beeb7d`)
- [x] `w4-eval-infra`: Upgraded `evals/runner.py` (`concurrency`, lock-safe SFT export, `task_ids`) & ran Wave 4A v0.1 live suite (`$1.78`, Core-100 `70/100`, stratified 30-task `oneshot` `0/30` / `linear` `25/30` / Lightning `21/30` / DeepSeek `20/30`)
- [x] `w4-failure-diag` + `w4-v2-opt`: Diagnosed `23/30` `budget_exhausted` failures (`64k` shared token cap + repeated base64 PNGs); shipped v0.2 (`max_tokens_budget=200000`, `strip_old_images`, calibrated VLM gate) & ran live Core-100 v0.2 (`$2.14`): **87/100 (+17.0 pp, 17 fixed / 0 regressed)** — `40/40 Py`, `28/30 JS`, `19/30 Visual`, stratified 30-task **`28/30 (93.3%)`** vs Lightning `21/30 ($0.0027/task)` vs DeepSeek `19/30 (77.2% cached)`; exported `87` SFT trajectories & `100` SWE-bench-Lite predictions
- [x] `w4-examples-ci` + `w4-docs-bench`: Created 3 runnable `examples/` demos matching `/api/demos` (+ `WorktreeBranchManager` subdirectory isolation fix), `.github/workflows/ci.yml`, raw-JSONL-backed `BENCHMARK.md`, and production `README.md`
- [x] `w4-verifier-ship`: Pre-ship security/hygiene audit (`0` secrets across 239 files, `75/75` pytest), created public `https://github.com/sanidhyaagrawal17/patchsight`, fixed 3 Ubuntu CI nuances, verified **GitHub Actions CI GREEN** (Run `51811354503`), added PatchSight to `sanidhyaagrawal17/sanidhyaagrawal17` Profile README (`3267d5b`)
- [x] `w4-portfolio-hygiene`: De-hackathonized `fixpilot-ai` (`227a832`), set `portal-bridge` live AWS API GW homepage, fixed `TrustDesk` & `netpass-gateway` entries in Profile README (`2d7ff64`)

## Pre-Submission Hardening Wave (DONE — Commits `4cfb7ca`, `c999eac`)
- [x] Full 4-specialist pre-submission audit (`qa-tester-v2`, `code-auditor-v2`, `sec-auditor-v2`, `vis-auditor-v2`): 0 P0; flagged visual demo `/favicon.ico` 404, `Dockerfile` `README.md` + default `CMD`, CI `permissions`, `action.yml` Playwright/fence, SSE queue bound, server token auth, `1024px` breakpoint, provider/topbar sync.
- [x] Remediated all P1s (`4cfb7ca`) + closed `GET /api/runs` & `/api/runs/{run_id}` token auth + `button:focus-visible` + mobile `.sub-header` wrap (`c999eac`).
- [x] 4-specialist final gate (`qa-tester-v4`, `code-auditor-v4`, `sec-auditor-v4`, `vis-auditor-v4`): **4/4 PASS (0 P0 / 0 P1)**, full pre-ConTree pytest suite passing (later expanded to `101/101` in Wave 15), GitHub Actions CI **GREEN** (`Run 51814138224`, `57s`).

## Waves 5–12 — Unslopped Demo Video, Paid Gemini TTS & Submission Reference Kit (READY IN `<local-downloads>/`)
- [x] Wave 5A (`patchsight_01..04`, exact `1500x1000` 3:2 PNGs `<400 KB` in `<local-downloads>/`): architecture infographic, Core-100/Stratified-30 benchmark chart, live Python repair (`16.88s`, `$0.0097`), live Node.js repair (`15.04s`, `$0.0111`); verified **4/4 PASS** (`qa/code/sec/vis-auditor-w5`).
- [x] Waves 6–8 Unslopped Demo Video (`<local-downloads>/PatchSight_Demo_Video.mp4` + `PatchSight_Demo_Video.srt`):
  - Upgraded voiceover to **Paid Google AI Studio `gemini-3.8-flash-tts`** (`Charon`), aligned **41** single-line burned-in + `.srt` captions via Gemini audio alignment (`gemini-3.5-flash`/`3.8-flash`).
  - Recorded live `examples/pricing_card_overflow` Visual UI repair (`nvidia/Nemotron-3.5-Super-VL`, `27.26s`, `$0.009845`, `visual pass`) showing real populated Before & After Playwright screenshots + `styles.css` diff, paired with live Python & Node.js clips and matte `#09090B` minimalist editorial slides (`112.85s` / **1:53**, `6.81 MB`, `-19.7 dB` mean / `-4.3 dB` peak, `+faststart`, zero personal name mentions).
  - Verified **4/4 PASS (0 P0 / 0 P1)** (`qa/code/sec/vis-auditor-w8` + direct inspection of all 7 keyframes).
- [x] Waves 9–12 Live Rules Audit & Editorial Reference PDF (`<local-downloads>/PatchSight_Devpost_Submission_Kit.pdf`, 4 A4 pages, `111.5 KB` — local copy-paste kit, NOT uploaded to Devpost):
  - Audited live `nebiusaibuilderhackathon.devpost.com` Overview/Resources/Official Rules: verified **`Public`** YouTube requirement, removed stale `"Coding and agentic engineering"` track in favor of Partner Prizes (`Best Use of NVIDIA (Nemotron 3.5 Super VL)`, `Best Use of Tavily`), and added explicit `POST /search` + `nvidia/Nemotron-3.5-Super-VL hosted directly on Nebius Token Factory` disclosures.
  - Rebuilt with publication-grade bordered tables, right-aligned `tabular-nums`, zero orphan wraps, zero AI-dashboard widgets, zero personal names outside `sanidhyaagrawal17`, synced `1:53` / `41 cues` / `00:00 / 00:13 / 00:35 / 00:58 / 01:18` chapters, restored `04 Judge Q&A Prep` & 6-item `SUBMISSION CHECKLIST`.
  - Verified **4/4 PASS (0 P0 / 0 P1 / 0 P2)** (`qa/code/sec/vis-auditor-w12` + direct visual inspection).
- [x] Manual Final Launch (completed: YouTube Public `https://youtu.be/8GCCW80M_n4` on `Sanidhya Agrawal` personal channel, Devpost `1367720` submitted Dec 26 & updated Dec 31; remaining: 1-click pin `patchsight` on `github.com/sanidhyaagrawal17`).

## Wave 13 — Final Repo Polish, Matte Editorial Media & Kit Sync (DONE — 2026-12-26)
- [x] `w13-code-fix`: Fixed empty-array `dom_metrics` pill rendering in `static/app.js` (`formatDomMetricValue`: `Array.isArray(v)` -> `String(v.length)`, object -> `JSON.stringify(v)`), added Node-backed regression test in `tests/test_hardening_v2.py` (full pre-ConTree pytest suite passing), documented Tavily `POST /search` endpoint and embedded `docs/images/{visual_ui_repair,core100_benchmarks}.png` in `README.md`.
- [x] `w13-media-gallery-thumb`: Rebuilt matte `#09090B` Linear-editorial `PatchSight_YouTube_Thumbnail.png` (`1280x720`) + 5 exact-3:2 (`1500x1000`) Devpost gallery PNGs (`patchsight_01..05_*.png`) with public footers, and synced `<local-downloads>/PatchSight_Devpost_Submission_Kit.pdf` (`4 pages`, `VERIFICATION_PASSED=True`).
- [x] Full-Project 4-Validator Gate (`qa-tester-full`, `code-auditor-full`, `sec-auditor-full`, `vis-auditor-full` on `e92f6e8` + 9 `<local-downloads>/` deliverables): **4/4 PASS (`0` P0)**, GitHub Actions CI **GREEN** (`Run 51910321531`, pre-ConTree pytest suite green), `gitleaks` **0 leaks** across 15 commits, live Playwright UI verified (`clipped_elements: 0`, `overlapping_elements: 0`, `broken_images: 0`).

## Wave 14 — Security Bind Guard, Video/Kit Sync & YouTube Upload (DONE — 2026-12-26)
- [x] `code-polish` (`b1c9272`): Added fail-closed non-loopback bind guard in `src/patchsight/cli.py` (exit 2 unless `PATCHSIGHT_SERVER_TOKEN` or `--allow-unauthenticated`/`PATCHSIGHT_ALLOW_UNAUTHENTICATED=1`), `agent.py` `winner` init & redundant `strip_old_images` cleanup, Docker/security `README.md` updates, 2 unit tests added (pre-ConTree suite green, expanded to `101/101` in Wave 15), GitHub Actions CI **GREEN** (`Run 51940802851`, `52s`).
- [x] `media-polish`: Re-recorded live Visual UI demo (`clipped_elements: 0`, `overlapping_elements: 0`, `broken_images: 0`), regenerated `ch05_bench_close` narration (`gemini-3.8-flash-tts` / `Charon`) & closing slide, rebuilt `PatchSight_Demo_Video.mp4` (`1:52`, `6.73 MB`) + `.srt` (`41` cues), synced `patchsight_01_architecture_pipeline.png` & `PatchSight_Devpost_Submission_Kit.pdf` (unbroken `deepseek-ai/DeepSeek-V4.1-Flash-1017` on Page 3).
- [x] Wave 14 4-Validator Gate (`qa-w14`, `code-w14`, `sec-w14`, `vis-w14` + direct visual inspection): **4/4 PASS (`0` P0 / `0` P1)**, `gitleaks` **0 leaks** across 17 commits.
- [x] YouTube Demo Video re-published to personal channel (`Sanidhya Agrawal`) as **Public**: `https://youtu.be/8GCCW80M_n4` (`1:52`, HD processed, custom thumbnail, 41 English `.srt` subtitles published, checks passed).
- [x] Devpost submission (`1367720`, `32197-nebius-ai-builder-hackathon`): Submitted and editable until Mar 11, 2027 12:00 PM PST.

## Wave 15 — Live Nebius Token Factory ConTree MicroVM Integration & Hardening (DONE — Commit `ba4f843`, 2026-12-28)
- [x] `feat(sandbox): live Nebius Token Factory ConTree MicroVM integration & hardening` (`ba4f843`): Integrated and hardened live `nebius_microvm` sandbox path across `config.py`, `models.py`, `sandbox.py`, `agent.py`, `tools.py`, `cli.py`, `server.py`, `static/app.js`, `.env.example`, `README.md`, and `tests/test_workspace_sandbox.py`.
- [x] Test & verification gate: **`101/101` pytest passing**, GitHub Actions CI Run **`52278546010` GREEN** on `ubuntu-latest`, 4/4 specialist gate **PASS (`0` P0 / `0` P1)**.
- [x] Live-verified `nebius_microvm` repairs: `examples/python_billing_bug` (`20.01s` / `$0.0057`), `examples/node_rate_limiter` (`40.47s` / `$0.0021`), `examples/pricing_card_overflow` (`12.82s` host auto-route).
- [x] YouTube Demo Video live & **Public**: `https://youtu.be/8GCCW80M_n4` (personal channel `Sanidhya Agrawal`).
- [x] Devpost submission `1367720` synced & verified live on `2026-12-31`: `2` HTML tables, `0` raw pipes, `0` `<code>` pills, `101/101` CI tests, live ConTree MicroVM runs, `Best Use of NVIDIA` $5K cash sponsor prize, `NVIDIA` + `Tavily` partner tools (editable until Mar 11, 2027 12:00 PM PST).
- [x] Post-submission polish (`2027-01-02`): Published Devpost `#updates` changelog entry, set GitHub repo `homepage` URL to `https://devpost.com/software/patchsight-autonomous-visual-code-repair-agent`, scrubbed local machine paths and stale pre-ConTree counts across repo docs, and rebuilt reference submission kit PDF to Wave 15 truth.
- [x] Delivered reusable ConTree handoff addon for external Git PRs project.

## Spotless Audit & Hygiene Sync (DONE — `2027-01-02`)
- [x] External sync: Devpost `#updates` post + Step 3 field `[17]` aligned (`101/101`, live ConTree MicroVM), YouTube description updated to `101/101` + ConTree + Devpost URL, GitHub `homepage` URL set to Devpost page.
- [x] Repo & CI hygiene: Local path and stale-ref scrub (`a2d9966`) verified **GREEN** on GitHub Actions CI Run `53256734816` (`101/101` pytest on `ubuntu-latest`).
- [x] Billing & runtime hygiene: `$24.77` remaining of `$29.50` (`$4.01` total Token Factory usage, `$0.00` ConTree Sandboxes Beta charges); `0` active background jobs / cloud VMs.
- [x] Local deliverables: 4-page reference PDF kit rebuilt to `101/101` & visually verified; `0` `.md` files in downloads folder.

## Wave 16 — Tiered NVIDIA Routing, 20-Task Cloud ConTree Benchmark & Live CI Auto-PR (`2027-01-02`)
- [x] **Tiered NVIDIA Model Routing (`--routing tiered`)**: Implemented `nvidia/Nemotron-3_5-Lightning` fast pass with automatic escalation to `nvidia/Nemotron-3.5-Super-VL` on test failure (direct `Super-VL` on visual UI tasks) across `models.py`, `agent.py`, `cli.py`, and `evals/{schema,runner}.py`.
- [x] **30-Task Tiered Benchmark (`ablation30_v2_tiered_nvidia`)**: Achieved **`20/20` (`100%`) code-task parity** (`10/10` Python + `10/10` JS) at **`$0.1063` vs `$0.1893` (`43.84%` cost reduction)** (`12/20` fast-pass + `8/20` escalated, `0` code failures); `26/30` (`86.67%`) overall at `$0.4761` (all 4 misses on single-model `Super-VL` visual UI tasks).
- [x] **20-Task Live Cloud ConTree MicroVM Benchmark (`contree20_v2_nemotron_vl`)**: Achieved **`20/20` (`100.0%`)** matching local subprocess (`$0.1907` vs `$0.1893`), **`4.74x` CoW `pytest` snapshot startup speedup** (`38.76s -> 8.17s`), `55/55` warm image cache hits (`11/11` CoW `pytest` hits), `6.00s` mean / `5.29s` p50 warm MicroVM exec (`python:3.12-slim` `20,860 ms` cold import + `9,727 ms` CoW build -> `8,173 ms` mean exec; `node:20-slim` `27,804 ms` cold import -> `5,463 ms` mean exec vs `1,541 ms` local probe), `30.15s` vs `19.25s` full-task wall-clock (`+10.90s`, `1.57x`).
- [x] **GitHub Action `create_pr` & Live CI-Opened Sample PR #2**: Added `routing`, `create_pr`, `repo_path`, and `github_token` inputs to `action.yml` plus `.github/workflows/patchsight-repair.yml`, which automatically opened **[PR #2](https://github.com/sanidhyaagrawal17/patchsight/pull/2)** (`examples/python_billing_bug` fixed across `pricing.py` and `formatter.py` on `Nemotron-3_5-Lightning` fast pass in `8.26s` for `$0.0027`, `2/2` green checks).
- [x] **Telemetry Preservation, Docs & Archival Kit**: Restored 55-run ConTree telemetry in `evals/results/wave16_summary.json`, hardened `evals/run_wave16_benchmarks.py` to skip redundant warmups and preserve cached telemetry on 0-pending re-runs, updated `README.md` / `BENCHMARK.md` (`430` live eval runs, `$4.5867` total spend, `112/112` pytest), and rebuilt the 4-page archival reference PDF.
- [x] **Final Ship, External Sync & Billing Hygiene (`c149f23`, `2027-01-02`)**: Final `c149f23` code/PDF ship verified with **`112/112` pytest**, GitHub Actions CI Run **`53265817228` GREEN**, and **4/4 Specialist Audit PASS (`0` P0 / `0` P1)**. Live Devpost `1367720` Story + Step 3 + `#updates` (`Tiered NVIDIA Routing, 20-Task ConTree MicroVM Benchmark, and Live CI Auto-PR`) synced; live YouTube `8GCCW80M_n4` description synced (`112/112` + `430` runs + `PR #2`, active channel restored to `Kurozen`). Post-Wave-16 Nebius Billing verified: **`$23.83`** remaining of `$29.50` (`$4.01` subtotal / `$4.73` incl. VAT billed to date, **`$0.00`** ConTree Beta charges); **`0` active background jobs / cloud sessions / MicroVMs**.
