# Project State — PatchSight
Last Updated: 2026-12-26

## Architecture & Locked Decisions
- **PatchSight**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Public Repo & CI**: `https://github.com/sanidhyaagrawal17/patchsight` (public, MIT, GitHub Actions CI **GREEN** on `ubuntu-latest` — `main @ e92f6e8`, Run `51910321531`, `84/84` pytest passing).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.nebius.com/v1/` (17 models live; ~$25.55 remaining of $29.50 after $3.92 across 380 eval runs + ~$0.03 live demo captures). Primary: `nvidia/Nemotron-3.5-Super-VL` ($5K NVIDIA prize); baselines: `nvidia/Nemotron-3_5-Lightning`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama/OpenRouter.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily, optional Composio PRs), pluggable 3-tier sandbox (`NebiusMicroVMSandbox` -> `DockerSandbox` -> `HardenedSubprocessSandbox`), `WorktreeBranchManager`, ReAct `B=2` branching + `strip_old_images` + calibrated VLM verification.
- **Standing Verification Gate**: Every wave MUST pass all 4 read-only specialists (`QA Tester`, `Code Auditor`, `Cybersecurity Auditor`, `Visual Auditor`) + direct visual inspection before sign-off.

## Current Working Status
- **Waves 1–4 (`c5943ff`..`8beeb7d`)**: DONE — core infra, hardened 3-tier sandbox, ReAct `B=2` agent, CLI, Action, Dockerfile, SSE Web UI, Core-100 (`40 Py + 30 JS + 30 Visual`), live Nebius/Tavily evals:
  - **Core-100 (`nvidia/Nemotron-3.5-Super-VL`, `branching_vl_tavily`)**: v0.1 `70/100` (`64k` cap, `23` `budget_exhausted`) -> **v0.2 `87/100 (87.0%, +17.0 pp, 17 fixed / 0 regressed)`** (`40/40 Py`, `28/30 JS`, `19/30 Visual`, `$1.78` total / `$0.0178/task`, `87` verified SFT trajectories, `100` SWE-bench-Lite predictions).
  - **Stratified-30 Ablation & Cross-Model**: `oneshot` `0/30` -> `linear` `25/30 (83.3%)` -> `v0.2 Super-VL` **`28/30 (93.3%)`** (+30.0 pp over `DeepSeek-V4.1-Flash` `19/30`, 77.2% cached); `Nemotron-3_5-Lightning` `21/30 (70.0%, $0.0027/task, 3.4x cheaper than DeepSeek)`.
- **Pre-Submission Hardening Wave (`4cfb7ca`, `c999eac`)**: DONE & verified **4/4 PASS (0 P0/P1)** — fixed `pricing_card_overflow` `/favicon.ico` 404, `Dockerfile` (`README.md` copy + default `serve` `CMD`), CI `permissions: { contents: read }`, `action.yml` Playwright + 4-backtick summary fence, bounded SSE queue (`maxsize=256`), constant-time `PATCHSIGHT_SERVER_TOKEN` Bearer auth across all 4 data/exec routes (`/api/repair`, `/api/repair/stream`, `/api/runs`, `/api/runs/{run_id}`), `1024px` 2-column UI, provider/model/topbar sync, `:focus-visible`, **`83/83` pytest & green CI**.
- **Wave 13 Final Repo & Media Polish (`e92f6e8`, 2026-12-26)**: DONE & verified by all 4 full-project read-only validators (`qa/code/sec/vis-auditor-full`, `0` P0, CI Run `51910321531` GREEN) — fixed empty-array DOM metric formatting in `static/app.js` (`Array.isArray` -> length, object -> `JSON.stringify`), added Node-backed regression test (`84/84` pytest), added Tavily `POST /search` wording + `docs/images/` Visual Preview in `README.md`, rebuilt matte `#09090B` `PatchSight_YouTube_Thumbnail.png` (`1280x720`) + 5 exact-3:2 (`1500x1000`) Devpost gallery PNGs (`patchsight_01..05_*.png`), and synced `PatchSight_Devpost_Submission_Kit.pdf` (`4 pages`, `84/84` tests).

## Key Entrypoints & Files
- `https://github.com/sanidhyaagrawal17/patchsight` (repo root)
- `README.md`, `BENCHMARK.md`, `docs/images/`, `.github/workflows/ci.yml`, `examples/`, `evals/results/wave4_v2_summary.json`
- `D:\downloads\PatchSight_{Demo_Video.mp4,Demo_Video.srt,YouTube_Thumbnail.png,Devpost_Submission_Kit.pdf}` + `D:\downloads\patchsight_0{1..5}_*.png` (9 deliverables total)

## Open Bugs / Blockers
- None (`0` P0 / `0` P1). Nebius Sandboxes Beta (`aiproject-e00ww6rv5w6dme505z`) still awaiting email approval (non-blocking).

## Next Steps (Deadline: Mar 12, 2027 1:30 AM IST)
1. Upload `D:\downloads\PatchSight_Demo_Video.mp4`, `PatchSight_YouTube_Thumbnail.png`, and `PatchSight_Demo_Video.srt` to YouTube as **`Public`** (required by Official Rules) using Page 4 metadata from `PatchSight_Devpost_Submission_Kit.pdf`.
2. Click `Create project` on Devpost (`https://devpost.com/submit-to/32197-nebius-ai-builder-hackathon/manage/submissions`), paste copy from the PDF kit (do NOT upload the PDF), attach the gallery PNGs, select Partner Prizes (**Best Use of NVIDIA** & **Best Use of Tavily**), and answer live Step 4 feedback questions.
3. 1-click pin `patchsight` on `https://github.com/sanidhyaagrawal17`.
