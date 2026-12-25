# Project State — PatchSight
Last Updated: 2026-12-25

## Architecture & Locked Decisions
- **Concept 1 (PatchSight)**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI career flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.nebius.com/v1/` (global router, 17 models live; Account balance $29.50 active, Project ID `aiproject-e00ww6rv5w6dme505z`). Primary model: `nvidia/Nemotron-3.5-Super-VL` ($0.30/1M in, $0.06/1M cached — qualifies for $5K NVIDIA prize). Fast/baseline models: `nvidia/Nemotron-3_5-Lightning`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama offline support.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily, optional Composio PRs). Native OpenAI `tools=[...]` ReAct loop + multimodal image inputs + zero silent simulation/fake fallbacks.
- **Pluggable 3-Tier Sandbox**: `NebiusMicroVMSandbox` (`contree-sdk`, beta requested 2026-12-25) -> `DockerSandbox` (`--network=none`) -> `HardenedSubprocessSandbox` (zero `shell=True`, stripped secret env vars) + `WorktreeBranchManager` rollback/branching.
- **Interfaces & Benchmark**: Installable CLI (`patchsight`) + GitHub Action + Web Trajectory Inspector UI + **100-task multi-file benchmark** (70 code + 30 Playwright visual UI tasks, mechanically verified baseline-fail & golden-pass) + SWE-bench-Lite JSONL adapter + Nebius Data Lab SFT exporter.

## Current Working Status
- **Accounts & Credentials**: Devpost hackathon registered (`nebiusaibuilderhackathon.devpost.com`); `NEBIUS_API_KEY` (`patchsight-local`, $29.50 active), `NEBIUS_AI_PROJECT` (`aiproject-e00ww6rv5w6dme505z`), and `TAVILY_API_KEY` (`patchsight-local`, 4,125 credits active) saved in gitignored `.env`. Nebius Sandboxes Beta submitted (awaiting approval).
- **Wave 1 (DONE — `c5943ff`)**: Core infra, LLM client, worktree workspace, 3-tier sandbox (28/28 pytest).
- **Wave 2 + 4-Specialist Hardening Audit (DONE — `9453fac`)**: ReAct+B=2 agent, CLI, SSE Trajectory UI, Dockerfile, GitHub Action; all P0/Critical/P1/High/P2 security, pruning, and responsive UI issues fixed (56/56 pytest, `0` overflow at `1440`/`1024`/`390`, `0` console errors, `0` XSS).
- **Wave 3 — 100-Task Multi-File + Visual Benchmark (DONE — `7f076a8`)**: **100/100 mechanical gate PASS** (`40 python_multifile` + `30 javascript_multifile` + `30 visual_ui`, `100/100` baseline FAIL, `100/100` golden PASS, `0` leaked temp dirs), **68/68 pytest passing**, SWE-bench-Lite exporter + resumable JSONL `evals/runner.py`.
- **Live Smoke Test (DONE — `7bbda28`)**: Global Nebius endpoint (`api.tokenfactory.nebius.com/v1/`, 17 models HTTP 200) + system Chrome fallback in `visual.py`. Live `nvidia/Nemotron-3.5-Super-VL` + Tavily (`branching_vl_tavily`): **`py-billing-01` VERIFIED** (6 turns, 29.8s, $0.0068) & **`vis-dash-01` VERIFIED** (6 turns, 60.2s, 4,336 cached tokens, $0.0142, live multimodal visual check).

## Key Entrypoints & Files
- `C:\Users\sanid\.gemini\antigravity\scratch\patchsight\pyproject.toml` — package & `patchsight` CLI config (`.venv` Python 3.11.9)
- `src/patchsight/{config,models,telemetry,llm_client,context,doc_search,workspace,sandbox,visual,composio_pr,tools,agent,cli,server}.py` + `static/` + `Dockerfile` + `action.yml`
- `evals/{schema,runner,visual_harness}.py` + `evals/suite_core100/{catalog,tasks_py_40,tasks_js_30,tasks_visual_30}.py` + 10 codebases
- `PROGRESS.md` — wave-by-wave deliverable & verification tracker

## Open Bugs / Blockers
- Waiting for Nebius Sandboxes Beta email approval (`aiproject-e00ww6rv5w6dme505z`) for cloud microVMs (local `HardenedSubprocessSandbox` + `WorktreeBranchManager` unblock all evals now).
- Separate hygiene queued in Wave 4: de-hackathonize `D:\fixpilot-ai` and fix 4 GitHub profile items (`stratacut`/`netsage-ai` pins, `TrustDesk` README blurb, `portal-bridge` homepage).

## Next Steps
1. Execute **Wave 4A (Live Evals, ~$1.50–$2.70 of $29.50 balance)**: Full 100-task sweep (`branching_vl_tavily` on `nvidia/Nemotron-3.5-Super-VL` + SFT JSONL + SWE-bench-Lite JSONL) + 30-task stratified ablation (`oneshot` vs `linear` vs `branching_vl_tavily` + cross-model `Nemotron-3_5-Lightning` & `DeepSeek-V4.1-Flash-1017`).
2. Execute **Wave 4B (Docs, CI & Ship)**: Publish honest `BENCHMARK.md`, clean `README.md`, `.github/workflows/ci.yml` (Py 3.11 + Node 20 + Playwright), push `sanidhyaagrawal17/patchsight` with green CI, de-hackathonize `D:\fixpilot-ai`, and fix 4 GitHub profile items.
