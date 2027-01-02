# Project State — PatchSight
Last Updated: 2027-01-02

## Architecture & Locked Decisions
- **PatchSight**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Public Repo & CI**: `https://github.com/sanidhyaagrawal17/patchsight` (public, MIT, synced `main`, homepage URL set to Devpost page, `101/101` pytest passing on `ubuntu-latest`, `0` local paths/leaks; post-scrub `a2d9966` CI Run `53256734816` **GREEN**).
- **Direct Nebius Token Factory Primary**: `https://api.tokenfactory.nebius.com/v1/` (17 models live; `2027-01-02` verified: `$24.77` remaining of `$29.50`, `$4.01` total Token Factory usage, `$0.00` ConTree Sandboxes Beta charges / 50 concurrent ops). Primary: `nvidia/Nemotron-3.5-Super-VL` ($5K NVIDIA prize); baselines: `nvidia/Nemotron-3_5-Lightning`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama/OpenRouter.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily `POST /search`, optional Composio PRs), pluggable 3-tier sandbox (`NebiusMicroVMSandbox` ConTree -> `DockerSandbox` -> `HardenedSubprocessSandbox`), `WorktreeBranchManager`, ReAct `B=2` branching + `strip_old_images` + calibrated VLM verification.
- **Standing Verification Gate**: Every wave MUST pass all 4 read-only specialists (`QA Tester`, `Code Auditor`, `Cybersecurity Auditor`, `Visual Auditor`) + direct visual inspection before sign-off.

## Current Working Status
- **Waves 1–13 (`c5943ff`..`6e270bb`)**: DONE — core infra, hardened 3-tier sandbox, ReAct `B=2` agent, CLI, Action, Dockerfile, SSE Web UI, Core-100 (`87/100`, `+17.0 pp`, `40/40 Py`, `28/30 JS`, `19/30 Visual`, `$1.78` / `$0.0178/task`, `87` SFT traces, `100` SWE-bench-Lite predictions), 30-task cross-model split (`Super-VL 28/30 = 93.3%` vs `Lightning 21/30 = $0.0027/task` vs `DeepSeek 19/30 = 63.3%`), matte `#09090B` editorial gallery PNGs (`1500x1000`) & thumbnail (`1280x720`), `README.md` Visual Preview & Tavily `POST /search`, `static/app.js` `formatDomMetricValue` fix.
- **Wave 14 (`b1c9272`, 2026-12-26)**: DONE & verified **4/4 PASS (`0` P0 / `0` P1)** (CI Run `51940802851` GREEN, pre-ConTree test suite green, expanded to `101/101` in Wave 15; `gitleaks` `0` leaks) — fail-closed non-loopback bind guard in `cli.py`, `agent.py` cleanup, Docker/security `README.md`, re-recorded live Visual UI clip, rebuilt `PatchSight_Demo_Video.mp4` (`1:52`) + `.srt` (`41` cues), synced gallery & Devpost PDF kit.
- **Wave 15 (`ba4f843`, 2026-12-28)**: DONE & CI **GREEN** (`52278546010`, `101/101` pytest, **4/4 PASS (`0` P0 / `0` P1)**) — live-verified `nebius_microvm` repairs (`examples/python_billing_bug` `20.01s`/`$0.0057`, `examples/node_rate_limiter` `40.47s`/`$0.0021`, `examples/pricing_card_overflow` `12.82s` host auto-route).
- **YouTube Demo Video (DONE — Public)**: Live at `https://youtu.be/8GCCW80M_n4` (personal channel `Sanidhya Agrawal`, `Public`; description synced `2027-01-02` to `101/101`, ConTree MicroVM, and Devpost URL).
- **Devpost Submission (`1367720`, `https://devpost.com/software/patchsight-autonomous-visual-code-repair-agent`)**: **SUBMITTED (`5/5 steps done`) & spotless-synced `2027-01-02`** (live-verified ConTree MicroVM runs, `101/101` CI tests, `Best Use of NVIDIA` $5K cash sponsor prize, `NVIDIA` + `Tavily` partner tools, Public YouTube `https://youtu.be/8GCCW80M_n4`, `#updates` post + Step 3 `[17]` aligned; editable until Mar 11, 2027 12:00 PM PST).

## Key Entrypoints & Files
- `https://github.com/sanidhyaagrawal17/patchsight` (repo root, `main`)
- `README.md`, `BENCHMARK.md`, `docs/images/`, `.github/workflows/ci.yml`, `examples/`, `evals/results/wave4_v2_summary.json`
- Local submission deliverables (not tracked in Git): `PatchSight_{Demo_Video.mp4,Demo_Video.srt,YouTube_Thumbnail.png,Devpost_Submission_Kit.pdf}` (4-page reference PDF rebuilt `2027-01-02` to `101/101`) + `patchsight_0{1..5}_*.png` (9 deliverables total)

## Open Bugs / Blockers
- None.

## Next Steps (Deadline: Mar 12, 2027 1:30 AM IST)
1. Optional GitHub profile pin for `patchsight` on `https://github.com/sanidhyaagrawal17` (`6/6` pin slots currently full; swap only if desired).
2. Optional pre-Mar 11, 2027 12:00 PM PST upgrades: tiered `Lightning -> Super-VL` routing or a 20-task ConTree MicroVM benchmark.
