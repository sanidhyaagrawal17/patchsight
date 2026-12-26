# Project State — PatchSight
Last Updated: 2026-12-26

## Architecture & Locked Decisions
- **PatchSight**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Public Repo & CI**: `https://github.com/sanidhyaagrawal17/patchsight` (public, MIT, GitHub Actions CI **GREEN** on `ubuntu-latest` — `main @ b1c9272`, Run `51940802851`, `86/86` pytest passing).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.nebius.com/v1/` (17 models live; ~$25.54 remaining of $29.50 after $3.92 across 380 eval runs + ~$0.04 live demo captures). Primary: `nvidia/Nemotron-3.5-Super-VL` ($5K NVIDIA prize); baselines: `nvidia/Nemotron-3_5-Lightning`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama/OpenRouter.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily `POST /search`, optional Composio PRs), pluggable 3-tier sandbox (`NebiusMicroVMSandbox` -> `DockerSandbox` -> `HardenedSubprocessSandbox`), `WorktreeBranchManager`, ReAct `B=2` branching + `strip_old_images` + calibrated VLM verification.
- **Standing Verification Gate**: Every wave MUST pass all 4 read-only specialists (`QA Tester`, `Code Auditor`, `Cybersecurity Auditor`, `Visual Auditor`) + direct visual inspection before sign-off.

## Current Working Status
- **Waves 1–13 (`c5943ff`..`6e270bb`)**: DONE — core infra, hardened 3-tier sandbox, ReAct `B=2` agent, CLI, Action, Dockerfile, SSE Web UI, Core-100 (`87/100`, `+17.0 pp`, `40/40 Py`, `28/30 JS`, `19/30 Visual`, `$1.78` / `$0.0178/task`, `87` SFT traces, `100` SWE-bench-Lite predictions), 30-task cross-model split (`Super-VL 28/30 = 93.3%` vs `Lightning 21/30 = $0.0027/task` vs `DeepSeek 19/30 = 63.3%`), matte `#09090B` editorial gallery PNGs (`1500x1000`) & thumbnail (`1280x720`), `README.md` Visual Preview & Tavily `POST /search`, `static/app.js` `formatDomMetricValue` fix.
- **Wave 14 Final Security, Video & Kit Polish (`b1c9272`, 2026-12-26)**: DONE & verified **4/4 PASS (`0` P0 / `0` P1)** (`qa/code/sec/vis-w14`, CI Run `51940802851` GREEN, `86/86` pytest, `gitleaks` `0` leaks across 17 commits) — fail-closed non-loopback server bind guard in `cli.py` (exit 2 without `PATCHSIGHT_SERVER_TOKEN` or `--allow-unauthenticated`/`PATCHSIGHT_ALLOW_UNAUTHENTICATED=1`), `agent.py` `winner` init & duplicate `strip_old_images` cleanup, updated Docker/security `README.md`, re-recorded live Visual UI clip (`clipped_elements: 0`, `overlapping_elements: 0`, `broken_images: 0`), regenerated closing audio (`gemini-3.8-flash-tts` / `Charon`: `86 CI tests pass.`) + closing slide (`86/86 CI passing`), rebuilt `PatchSight_Demo_Video.mp4` (`1:52`) + `.srt` (`41` cues), synced `patchsight_01_architecture_pipeline.png` (`86/86`) & `PatchSight_Devpost_Submission_Kit.pdf` (`86/86`, unbroken `deepseek-ai/DeepSeek-V4.1-Flash-1017` on Page 3).
- **YouTube Upload (DONE)**: Uploaded `PatchSight_Demo_Video.mp4` + thumbnail + 41 English `.srt` subtitles to YouTube Studio (`Checks complete. No issues found.`), currently **Unlisted** at `https://youtu.be/D8c47OoRCXY` (flip to **Public** before final Devpost submit per Official Rules).
- **Devpost Draft (Paused on reCAPTCHA)**: Clicked `Create project` on `https://devpost.com/submit-to/32197-nebius-ai-builder-hackathon/manage/submissions`; paused on Google reCAPTCHA for user to solve.

## Key Entrypoints & Files
- `https://github.com/sanidhyaagrawal17/patchsight` (repo root, `main @ b1c9272`)
- `README.md`, `BENCHMARK.md`, `docs/images/`, `.github/workflows/ci.yml`, `examples/`, `evals/results/wave4_v2_summary.json`
- `D:\downloads\PatchSight_{Demo_Video.mp4,Demo_Video.srt,YouTube_Thumbnail.png,Devpost_Submission_Kit.pdf}` + `D:\downloads\patchsight_0{1..5}_*.png` (9 deliverables total)

## Open Bugs / Blockers
- **Waiting on user**: Solve the reCAPTCHA currently open on Chrome Devpost tab (`Create project`), then agent will fill Steps 1–4 and pause before final `Submit project`.
- Nebius Sandboxes Beta (`aiproject-e00ww6rv5w6dme505z`) awaiting email approval (non-blocking).

## Next Steps (Deadline: Mar 12, 2027 1:30 AM IST)
1. User solves Devpost reCAPTCHA -> agent fills Steps 1–4 via Chrome DevTools (`PatchSight_Devpost_Submission_Kit.pdf` copy, 5 gallery PNGs + captions, `https://youtu.be/D8c47OoRCXY`, Partner Prizes: Best Use of NVIDIA & Best Use of Tavily, live Step 4 questions) and pauses right before **Submit project**.
2. Flip `https://youtu.be/D8c47OoRCXY` from **Unlisted** to **Public** (required by Official Rules) and submit Devpost after user review.
3. 1-click pin `patchsight` on `https://github.com/sanidhyaagrawal17`.
