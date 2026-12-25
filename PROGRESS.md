# Progress Tracker — PatchSight
Last Updated: 2026-12-25

## Perks & Account Setup
- [x] Devpost registered for Nebius AI Builder Hackathon (`nebiusaibuilderhackathon.devpost.com`, deadline Mar 12, 2027 1:30 AM IST)
- [x] Nebius Token Factory activated via promo code ($29.50 balance active, Project ID `aiproject-e00ww6rv5w6dme505z`)
- [x] Mint `NEBIUS_API_KEY` (`patchsight-local`) and save to gitignored `.env`
- [x] Tavily $25 Nebius Builder credits active (`0 / 4,125 credits`), minted `TAVILY_API_KEY` (`patchsight-local`) and saved to `.env`
- [x] Nebius Sandboxes Beta access form submitted (2026-12-25; awaiting email approval)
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

## Wave 4 — Live Nebius Evals, Report, CI & Portfolio Hygiene (Pre-Staged, Ready to Launch)
- [ ] Run live 100-task sweep (`branching_vl_tavily` on `nvidia/Nemotron-3.5-Super-VL`, resumable JSONL + SFT JSONL + SWE-bench-Lite JSONL)
- [ ] Run 30-task stratified ablation (`oneshot` vs `linear` vs `branching_vl_tavily` + cross-model `Nemotron-3_5-Lightning` & `DeepSeek-V4.1-Flash-1017`; est. ~$1.50–$2.70 total of $29.50 balance)
- [ ] Publish honest `BENCHMARK.md`, clean `README.md`, green `.github/workflows/ci.yml` (Python 3.11 + Node 20 + Playwright), push `sanidhyaagrawal17/patchsight`
- [ ] Clean up `D:\fixpilot-ai` (strip old Oct 2026 hackathon banners) + fix 4 GitHub profile hygiene items (`stratacut`/`netsage-ai` pins, `TrustDesk` README blurb, `portal-bridge` homepage)
