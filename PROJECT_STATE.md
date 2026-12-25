# Project State — PatchSight
Last Updated: 2026-12-25

## Architecture & Locked Decisions
- **Concept 1 (PatchSight)**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI career flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.eu-south1.nebius.com/v1/` (Account balance $29.50 active, Project ID `aiproject-e00ww6rv5w6dme505z`). Primary model: `nvidia/Nemotron-3.5-Super-VL` ($0.30/1M in, $0.06/1M cached — qualifies for $5K NVIDIA prize). Fast/baseline models: `nvidia/Nemotron-3_5-Lightning`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama offline support.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily, optional Composio PRs). Native OpenAI `tools=[...]` ReAct loop + multimodal image inputs + zero silent simulation/fake fallbacks.
- **Pluggable 3-Tier Sandbox**: `NebiusMicroVMSandbox` (`contree-sdk`, beta requested 2026-12-25) -> `DockerSandbox` (`--network=none`) -> `HardenedSubprocessSandbox` (zero `shell=True`, stripped secret env vars) + `WorktreeBranchManager` rollback/branching.
- **Interfaces & Benchmark**: Installable CLI (`patchsight`) + GitHub Action + Web Trajectory Inspector UI + **100-task multi-file benchmark** (70 code + 30 Playwright visual UI tasks, mechanically verified baseline-fail & golden-pass) + SWE-bench-Lite JSONL adapter + Nebius Data Lab SFT exporter.

## Current Working Status
- **Perks Active/Requested**: Nebius Token Factory ($29.50 balance active), Nebius Sandboxes Beta (submitted 2026-12-25), Tavily $25 credits (submitted 2026-12-25).
- **Wave 1 (DONE & VERIFIED)**: Commit `c5943ff` on `main` — 28/28 pytest passing, 0 security/honesty violations.
- **Wave 2 (DONE & VERIFIED)**: Commit `f0e0320` on `main` — **43/43 pytest passing in 19.72s** (`tools.py`, ReAct+B=2 `agent.py`, `cli.py`, FastAPI/SSE `server.py`, dark Trajectory UI `static/`, `Dockerfile`, `action.yml`; SSE event contract audited & verified; `patchsight doctor` green).

## Key Entrypoints & Files
- `C:\Users\sanid\.gemini\antigravity\scratch\patchsight\pyproject.toml` — package & `patchsight` CLI config (`.venv` Python 3.11.9)
- `src/patchsight/{config,models,telemetry,llm_client,context,doc_search}.py` — LLM client, Nebius cached-token pricing, Data Lab SFT exporter, compaction, async Tavily
- `src/patchsight/{workspace,sandbox,visual,composio_pr}.py` — path-jailed workspace, `git worktree` branching, 3-tier sandbox, Playwright visual capture, Composio PRs
- `src/patchsight/{tools,agent,cli,server}.py` + `static/{index.html,style.css,app.js}` + `Dockerfile` + `action.yml` — ReAct branching agent, Typer CLI, SSE Trajectory & Visual Diff UI, GitHub Action
- `PROGRESS.md` — wave-by-wave deliverable & verification tracker

## Open Bugs / Blockers
- Need `NEBIUS_API_KEY` created on Token Factory (`https://tokenfactory.nebius.com/project/api-keys`) and saved into local `.env` before live Nebius API smoke test & Wave 4 evals.
- Waiting for Nebius Sandboxes Beta email approval (`aiproject-e00ww6rv5w6dme505z`) to run live cloud microVMs (local `HardenedSubprocessSandbox` + `WorktreeBranchManager` unblock all dev & testing now).
- Separate hygiene pending in Wave 4: de-hackathonize `D:\fixpilot-ai` and fix 4 GitHub profile items (`stratacut`/`netsage-ai` pins, `TrustDesk` README blurb, `portal-bridge` homepage).

## Next Steps
1. Execute **Wave 3**: Build `evals/schema.py`, `evals/runner.py` (resumable JSONL + failure taxonomy + SWE-bench-Lite adapter), and all **100 tasks** in `evals/suite_core100` (70 multi-file Python/JS + 30 Playwright visual/UI) with mandatory mechanical verification gate (100/100 baseline FAIL, 100/100 golden PASS).
2. Smoke-test live `nvidia/Nemotron-3.5-Super-VL` tool calling + multimodal vision via `patchsight doctor --live-check` once `NEBIUS_API_KEY` is placed in `.env`.
3. Execute **Wave 4**: Run live 100-task Nebius evals + 3-way ablation, publish `BENCHMARK.md`, push to GitHub with green CI, and fix GitHub profile hygiene.
