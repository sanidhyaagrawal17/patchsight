# Progress Tracker — PatchSight
Last Updated: 2026-12-25

## Perks & Account Setup
- [x] Nebius Token Factory activated via promo code ($29.50 balance active, Project ID `aiproject-e00ww6rv5w6dme505z`)
- [x] Nebius Sandboxes Beta access form submitted (2026-12-25)
- [x] Tavily $25 Nebius Builder credits form submitted (2026-12-25)
- [ ] Mint `NEBIUS_API_KEY` at `https://tokenfactory.nebius.com/project/api-keys` and add to `.env`
- [ ] Optional: Claim $100 LangSmith credit / $1 Nebius Agentic AI Builder cert later

## Wave 1 — Core Infrastructure & Hardened Sandbox (DONE — Commit `c5943ff`)
- [x] `w1-core-infra`: `pyproject.toml`, `.venv`, `config.py`, `models.py`, `telemetry.py`, `llm_client.py`, `context.py`, `doc_search.py`, `tests/test_llm_telemetry_context.py`
- [x] `w1-sandbox-ws`: `workspace.py`, `sandbox.py`, `visual.py`, `composio_pr.py`, `tests/test_workspace_sandbox.py`
- [x] Wave 1 Verifier pass: **28/28 tests passing (`5.03s`)**, 0 security/honesty violations, committed on `main` (`c5943ff`)

## Wave 2 — Agent Loop, CLI, GitHub Action & Web UI (Queued)
- [ ] `src/patchsight/tools.py` & `src/patchsight/agent.py` (ReAct tool loop + fail-closed `finish` + visual check + optional `B=2` worktree rollback)
- [ ] `src/patchsight/cli.py` (`patchsight fix|eval|serve|doctor`)
- [ ] `Dockerfile` & `action.yml` (reusable GitHub Action for CI auto-fix PRs)
- [ ] `src/patchsight/server.py` + `static/` (SSE live Tool-Call, Visual Diff & Cost Inspector UI)
- [ ] Wave 2 Verifier pass (end-to-end mocked + live Nebius smoke test)

## Wave 3 — 100-Task Multi-File + Visual Benchmark (Queued)
- [ ] `evals/schema.py`, `evals/runner.py` (resumable JSONL + failure taxonomy + SWE-bench-Lite adapter)
- [ ] `evals/suite_core100/` (70 multi-file Python/JS tasks + 30 Playwright visual/UI regression tasks)
- [ ] Mechanical Verification Gate: 100/100 baseline FAIL (`exit != 0`) and 100/100 golden patch PASS (`exit == 0`)

## Wave 4 — Live Nebius Evals, Report & GitHub Polish (Queued)
- [ ] Run live Nebius Token Factory 100-task sweep + 3-way ablation (`oneshot` vs `agent` vs `agent+vision+tavily`)
- [ ] Publish honest `BENCHMARK.md`, clean `README.md`, green `.github/workflows/ci.yml`, push new `patchsight` repo
- [ ] Clean up `D:\fixpilot-ai` (strip old hackathon banners) + fix 4 GitHub profile hygiene items
