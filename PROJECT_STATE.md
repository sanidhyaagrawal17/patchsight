# Project State — PatchSight
Last Updated: 2027-01-02

## Architecture & Locked Decisions
- **PatchSight**: Ground-up Visual + Full-Stack Autonomous Bug-Repair Agent built as Sanidhya's Agentic AI flagship AND entry for the $50K Nebius AI Builder Hackathon (deadline: Mar 12, 2027 1:30 AM IST; India eligible).
- **Public Repo & CI**: `https://github.com/sanidhyaagrawal17/patchsight` (public, MIT, synced `main`, homepage URL set to Devpost page, **`112/112`** pytest passing on `ubuntu-latest`, `0` local paths/leaks, live CI-opened showcase **[PR #2](https://github.com/sanidhyaagrawal17/patchsight/pull/2)** `OPEN` by `app/github-actions` with `2/2` green checks).
- **Direct Nebius Token Factory & ConTree Billing (`2027-01-02` post-Wave-16 verified)**: `https://api.tokenfactory.nebius.com/v1/` (17 models live). **`$23.83`** remaining of `$29.50` (`$4.01` subtotal / `$4.73` incl. VAT billed to date; `$4.59` cumulative eval spend across **`430` live runs**; **`$0.00`** separate ConTree Sandboxes Beta charges). Primary: `nvidia/Nemotron-3.5-Super-VL` ($5K NVIDIA prize); fast tier: `nvidia/Nemotron-3_5-Lightning` (`--routing tiered`); baselines: `deepseek-ai/DeepSeek-V4.1-Flash-1017`, plus local Ollama/OpenRouter.
- **Core Stack**: Pure Python 3.11+ (`httpx`, Pydantic v2, FastAPI, Typer, Playwright, async Tavily `POST /search`, optional Composio PRs), pluggable 3-tier sandbox (`NebiusMicroVMSandbox` ConTree -> `DockerSandbox` -> `HardenedSubprocessSandbox`), `WorktreeBranchManager`, ReAct `B=2` branching + `--routing tiered` + `strip_old_images` + calibrated VLM verification + GitHub Action `create_pr`.
- **Standing Verification Gate**: Every wave MUST pass all 4 read-only specialists (`QA Tester`, `Code Auditor`, `Cybersecurity Auditor`, `Visual Auditor`) + direct visual inspection before sign-off.

## Current Working Status
- **Waves 1–14 (`c5943ff`..`b1c9272`)**: DONE & verified **4/4 PASS** — core infra, hardened 3-tier sandbox, ReAct `B=2` agent, CLI, Action, Dockerfile, SSE Web UI, Core-100 (`87/100`, `+17.0 pp`, `40/40 Py`, `28/30 JS`, `19/30 Visual`, `$1.78`, `87` SFT traces, `100` SWE-bench-Lite predictions), 30-task cross-model split (`Super-VL 28/30` vs `Lightning 21/30` vs `DeepSeek 19/30`), fail-closed non-loopback bind guard, matte `#09090B` gallery PNGs (`1500x1000`), thumbnail (`1280x720`), demo video (`1:52`, `41` cues).
- **Wave 15 (`ba4f843`..`a2d9966`)**: DONE & CI **GREEN** — live-verified `nebius_microvm` repairs (`examples/python_billing_bug` `20.01s`/`$0.0057`, `examples/node_rate_limiter` `40.47s`/`$0.0021`, `examples/pricing_card_overflow` `12.82s`), Devpost `#updates` & GitHub homepage sync.
- **Wave 16 Differentiators (DONE — 4/4 Specialist Audit PASS `0` P0 / `0` P1)**:
  1. `--routing tiered` (`Nemotron-3_5-Lightning -> Nemotron-3.5-Super-VL`): **`20/20 (100%)`** code-task parity (`12/20` fast-pass, `8/20` escalated) at **`43.84%` lower cost** (`$0.1063` vs `$0.1893`), `26/30 (86.67%)` overall (`$0.4761`).
  2. 20-Task Live Cloud ConTree MicroVM Benchmark (`contree20_v2_nemotron_vl.jsonl`): **`20/20 (100%)`** (`$0.1907`), **`4.74x` CoW `pytest` snapshot startup speedup** (`38.76s -> 8.17s`, `55/55` warm cache hits, `30.15s` vs `19.25s` task wall-clock).
  3. Native GitHub Action PR creation (`create_pr`, `routing`) verified live on `PR #2` (`8.26s`, `$0.0027`, `2/2` green checks).
- **External Surfaces Synced (`2027-01-02`)**: Devpost (`1367720`, **`SUBMITTED 5/5 steps done`**, Story + Step 3 + `#updates` post `Tiered NVIDIA Routing, 20-Task ConTree MicroVM Benchmark, and Live CI Auto-PR` live, `0` `<code>` pills, `0` em-dashes), YouTube (`https://youtu.be/8GCCW80M_n4`, Public, description updated to `112/112` + `430` runs + `PR #2`, active channel restored to `Kurozen`), and local 4-page `PatchSight_Devpost_Submission_Kit.pdf` rebuilt.

## Key Entrypoints & Files
- `https://github.com/sanidhyaagrawal17/patchsight` (repo root, `main`)
- `README.md`, `BENCHMARK.md`, `action.yml`, `.github/workflows/{ci.yml,patchsight-repair.yml}`, `evals/results/{wave4_v2_summary.json,wave16_summary.json}`
- Local submission deliverables (not tracked in Git): `PatchSight_{Demo_Video.mp4,Demo_Video.srt,YouTube_Thumbnail.png,Devpost_Submission_Kit.pdf}` (4-page reference PDF rebuilt for Wave 16) + `patchsight_0{1..5}_*.png`

## Open Bugs / Blockers
- None.

## Next Steps (Pre-Mar 12, 2027 1:30 AM IST — Optional)
1. Optional GitHub profile pin swap on `github.com/sanidhyaagrawal17` (`6/6` slots full).
2. Monitor Devpost judge comments / deadline (`Mar 11, 2027 12:00 PM PST`).
3. Optional portfolio/resume integration.
