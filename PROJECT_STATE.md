# Project State — PatchSight
Last Updated: 2026-12-25

## Architecture & Locked Decisions
- **PatchSight**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Public Repo & CI**: `https://github.com/sanidhyaagrawal17/patchsight` (public, MIT, GitHub Actions CI **GREEN** on `ubuntu-latest` — Run `51811354503`, `75/75` pytest passing).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.nebius.com/v1/` (17 models live; ~$25.58 remaining of $29.50 after $3.92 across 380 live eval runs). Primary: `nvidia/Nemotron-3.5-Super-VL` ($5K NVIDIA prize); baselines: `nvidia/Nemotron-3_5-Lightning`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily, optional Composio PRs), pluggable 3-tier sandbox (`NebiusMicroVMSandbox` -> `DockerSandbox` -> `HardenedSubprocessSandbox`), `WorktreeBranchManager`, ReAct `B=2` branching + `strip_old_images` + calibrated VLM verification.

## Current Working Status
- **Wave 1 (`c5943ff`) & Wave 2 + 4-Specialist Hardening (`9453fac`)**: DONE — core agent, CLI, Action, Dockerfile, SSE Web UI, security/UI audit remediated.
- **Wave 3 (`7f076a8`)**: DONE — Core-100 multi-file + visual benchmark (`40 Py + 30 JS + 30 Visual`), 100/100 mechanical gate PASS.
- **Wave 4 (`fbea196`..`8beeb7d`)**: DONE — Live Nebius Token Factory + Tavily evals & v0.2 optimization shipped publicly:
  - **Core-100 (`nvidia/Nemotron-3.5-Super-VL`, `branching_vl_tavily`)**: v0.1 `70/100` (`64k` cap, `23` `budget_exhausted`) -> **v0.2 `87/100 (87.0%, +17.0 pp, 17 fixed / 0 regressed)`** (`40/40 Py`, `28/30 JS`, `19/30 Visual`, `$1.78` total / `$0.0178/task`, `87` verified SFT trajectories, `100` SWE-bench-Lite predictions).
  - **Stratified 30-Task Ablation & Cross-Model**: `oneshot` `0/30` -> `linear` `25/30 (83.3%)` -> `branching_vl_tavily v0.2` **`28/30 (93.3%)`**; `Nemotron-3_5-Lightning` `21/30 (70.0%, $0.0027/task, 24.8% cached)`; `DeepSeek-V4.1-Flash-1017` `19/30 (63.3%, 77.2% cached)`.
  - **Examples, Docs & CI**: 3 runnable `examples/` demos matching `/api/demos` (+ `WorktreeBranchManager` subdir fix), `BENCHMARK.md`, `README.md`, green `.github/workflows/ci.yml`.
  - **Portfolio Hygiene**: `D:\fixpilot-ai` de-hackathonized (`227a832`); `portal-bridge` live AWS homepage set; `sanidhyaagrawal17` Profile README updated (`2d7ff64`, `3267d5b`).

## Key Entrypoints & Files
- `https://github.com/sanidhyaagrawal17/patchsight` (`C:\Users\sanid\.gemini\antigravity\scratch\patchsight`)
- `README.md`, `BENCHMARK.md`, `.github/workflows/ci.yml`, `examples/`, `evals/results/wave4_v2_summary.json`
- `src/patchsight/{config,context,agent,workspace,sandbox,visual,tools,cli,server}.py` + `static/` + `Dockerfile` + `action.yml`

## Remaining Steps Before Devpost Submit (Deadline: Mar 12, 2027 1:30 AM IST)
1. Capture 3–4 clean 3:2 screenshots of the PatchSight Web UI (live run + diff + visual verification) and `BENCHMARK.md` charts/tables.
2. Record ≤3-minute YouTube demo video with audio walking through PatchSight + Nebius Token Factory (`Nemotron-3.5-Super-VL`) + Tavily + Core-100 v0.1->v0.2 results.
3. Fill in and submit Devpost draft (`https://devpost.com/submit-to/32197-nebius-ai-builder-hackathon/manage/submissions`) + 1-click pin `patchsight` on `github.com/sanidhyaagrawal17`.
