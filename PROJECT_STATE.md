# Project State — PatchSight
Last Updated: 2027-01-02

## Architecture & Locked Decisions
- **PatchSight**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Public Repo & CI**: `https://github.com/sanidhyaagrawal17/patchsight` (public, MIT, synced `main`, homepage URL set to Devpost page, `112/112` pytest passing on `main`, `0` local paths/leaks; live CI-opened showcase PR: `https://github.com/sanidhyaagrawal17/patchsight/pull/2`).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.nebius.com/v1/` (17 models live; `$4.59` total live eval spend across `430` runs, `$0.00` ConTree Sandboxes Beta charges). Primary: `nvidia/Nemotron-3.5-Super-VL` ($5K NVIDIA prize); fast tier: `nvidia/Nemotron-3_5-Lightning` (`--routing tiered`); baselines: `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama/OpenRouter.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily `POST /search`, optional Composio PRs), pluggable 3-tier sandbox (`NebiusMicroVMSandbox` ConTree -> `DockerSandbox` -> `HardenedSubprocessSandbox`), `WorktreeBranchManager`, ReAct `B=2` branching + `--routing tiered` + `strip_old_images` + calibrated VLM verification + GitHub Action `create_pr`.
- **Standing Verification Gate**: Every wave MUST pass all 4 read-only specialists (`QA Tester`, `Code Auditor`, `Cybersecurity Auditor`, `Visual Auditor`) + direct visual inspection before sign-off.

## Current Working Status
- **Waves 1–14 (`c5943ff`..`b1c9272`)**: DONE & verified **4/4 PASS** — core infra, hardened 3-tier sandbox, ReAct `B=2` agent, CLI, Action, Dockerfile, SSE Web UI, Core-100 (`87/100`, `+17.0 pp`, `40/40 Py`, `28/30 JS`, `19/30 Visual`, `$1.78`, `87` SFT traces, `100` SWE-bench-Lite predictions), 30-task cross-model split (`Super-VL 28/30` vs `Lightning 21/30` vs `DeepSeek 19/30`), fail-closed non-loopback bind guard, matte `#09090B` gallery PNGs (`1500x1000`), thumbnail (`1280x720`), demo video (`1:52`, `41` cues).
- **Wave 15 (`ba4f843`..`a2d9966`)**: DONE & CI **GREEN** — live-verified `nebius_microvm` repairs (`examples/python_billing_bug` `20.01s`/`$0.0057`, `examples/node_rate_limiter` `40.47s`/`$0.0021`, `examples/pricing_card_overflow` `12.82s`), Devpost `#updates` & GitHub homepage sync.
- **Wave 16 (`59408f6`..`c8ad335`, 2027-01-02)**: DONE & CI **GREEN** — shipped `--routing tiered` (`Lightning -> Super-VL`: **`20/20` code parity at `$0.1063` vs `$0.1893` = `-43.84%` cost**, `12/20` fast-pass + `8/20` escalated; `26/30` overall), **20-task Cloud ConTree MicroVM benchmark** (`contree20_v2_nemotron_vl`: **`20/20 = 100%`** matching local, `$0.1907`, **`4.74x` CoW `pytest` speedup** `38.76s -> 8.17s`, `55/55` warm image hits, `6.00s` mean / `5.29s` p50 warm exec, `30.15s` vs `19.25s` wall-clock), GitHub Action `create_pr` + **live CI-opened PR #2** (`examples/python_billing_bug` fixed in `8.26s` for `$0.0027`, `2/2` green checks), **`112/112` pytest**, and updated `README.md`, `BENCHMARK.md`, and 4-page archival reference PDF.
- **YouTube Demo Video (DONE — Public)**: Live at `https://youtu.be/8GCCW80M_n4` (personal channel `Sanidhya Agrawal`, `Public`).
- **Devpost Submission (`1367720`, `https://devpost.com/software/patchsight-autonomous-visual-code-repair-agent`)**: **SUBMITTED (`5/5 steps done`)** (`Best Use of NVIDIA` $5K sponsor prize, `NVIDIA` + `Tavily` partner tools; editable until Mar 11, 2027 12:00 PM PST — ready for Wave 16 update).

## Key Entrypoints & Files
- `https://github.com/sanidhyaagrawal17/patchsight` (repo root, `main`)
- `README.md`, `BENCHMARK.md`, `action.yml`, `.github/workflows/{ci.yml,patchsight-repair.yml}`, `evals/results/{wave4_v2_summary.json,wave16_summary.json}`
- Local submission deliverables (not tracked in Git): `PatchSight_{Demo_Video.mp4,Demo_Video.srt,YouTube_Thumbnail.png,Devpost_Submission_Kit.pdf}` (4-page reference PDF rebuilt for Wave 16) + `patchsight_0{1..5}_*.png`

## Open Bugs / Blockers
- None.

## Next Steps (Deadline: Mar 12, 2027 1:30 AM IST)
1. Run Wave 16 4-specialist audit gate (`QA`, `Code`, `Security`, `Visual`) and push final docs commit to `main`.
2. Sync Wave 16 results (tiered routing `-43.84%`, 20-task ConTree `4.74x` CoW speedup, live PR `#2`, `112/112` CI) to Devpost `1367720` and YouTube description.
3. Optional: pin `patchsight` on `https://github.com/sanidhyaagrawal17`.
