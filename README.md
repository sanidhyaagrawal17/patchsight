# PatchSight

[![CI](https://github.com/sanidhyaagrawal17/patchsight/actions/workflows/ci.yml/badge.svg)](https://github.com/sanidhyaagrawal17/patchsight/actions/workflows/ci.yml)
[![License](https://img.shields.io/static/v1?label=license&message=MIT&color=111827)](LICENSE)
[![Model](https://img.shields.io/static/v1?label=model&message=NVIDIA%20Nemotron-3.5-Super-VL%20on%20Nebius&color=76b900)](https://api.tokenfactory.nebius.com/v1/)
[![Grounding](https://img.shields.io/static/v1?label=grounding&message=Tavily%20Live%20Docs&color=2563eb)](https://tavily.com/)
[![Core-100](https://img.shields.io/static/v1?label=Core-100&message=87%2F100%20(87%25)&color=10B981)](BENCHMARK.md)

Autonomous visual-and-code repair engine with parallel ReAct branch synthesis, live documentation grounding, and sandboxed verification.

---

## Overview

PatchSight takes a failing repository, a test command, and a bug description (optionally with a live preview URL and visual spec). It isolates candidate repairs in parallel git worktrees, grounds API usage with live documentation search, executes tests inside hardened sandboxes, and verifies frontend fixes using Playwright screenshots inspected by a vision-language model.

Key capabilities:

- **Parallel Branch Synthesis (`B=2`)**: Explores competing repair strategies (`minimal_surgical` vs. `alternative_root_cause`) in isolated git worktrees and selects the first verified patch.
- **Tiered NVIDIA Model Routing (`--routing tiered`)**: Runs `nvidia/Nemotron-3_5-Lightning` fast pass on code tasks with automatic escalation to `nvidia/Nemotron-3.5-Super-VL` on test failure, while routing visual UI tasks directly to `Super-VL` (`20/20` code parity at `43.84%` lower cost).
- **Vision-Language Verification**: Captures `1280x720` screenshots with Playwright and evaluates layout, clipping, overflow, and console errors using `nvidia/Nemotron-3.5-Super-VL`.
- **Live Doc Grounding**: Calls the **Tavily Search API (`POST /search`)** at runtime when API usage or version behavior is uncertain, reducing hallucinated fixes.
- **3-Tier Sandboxed Execution**: Auto-selects Nebius microVM (`contree-sdk`), hardened Docker, or allowlisted local subprocess execution with stripped environment secrets.
- **Real-Time Trajectory UI**: FastAPI + SSE web interface for streaming branch progress, turn thoughts, diffs, token usage, and cost.

---

## Visual Preview

**Demo Video:** [Watch PatchSight on YouTube](https://youtu.be/8GCCW80M_n4)

![Live Playwright Visual UI Repair](docs/images/visual_ui_repair.png)

![Core-100 and Cross-Model Benchmarks](docs/images/core100_benchmarks.png)

---

## Architecture

```mermaid
flowchart TD
    A["Bug Report + Repo + Test Command"] --> B["Orchestrator (PatchSightAgent)"]
    B --> C["Parallel Branching (B=2 Git Worktrees)"]
    C --> D1["Branch 1: minimal_surgical"]
    C --> D2["Branch 2: alternative_root_cause"]
    D1 --> E["ReAct Tool Loop"]
    D2 --> E
    E --> F["Nebius Token Factory<br/>(Nemotron-3.5-Super-VL / Lightning / DeepSeek-V4.1-Flash)"]
    E --> G["Tavily Live Doc Search"]
    E --> H["3-Tier Sandbox Verifier<br/>(Nebius microVM -> Docker -> Hardened Subprocess)"]
    E --> I["Playwright VL Visual Verifier<br/>(1280x720 Screenshot + Console Checks)"]
    H --> J["Verified Patch Selector"]
    I --> J
    J --> K["Unified Diff / CLI Output / SSE Web UI / GitHub Action"]
```

---

## Direct Nebius Token Factory & Tavily Setup

PatchSight connects directly to the OpenAI-compatible **Nebius Token Factory** endpoint:

- **Base URL**: `https://api.tokenfactory.nebius.com/v1/`
- **Primary VL Model**: `nvidia/Nemotron-3.5-Super-VL`
- **Fast Routing / Utility Model**: `nvidia/Nemotron-3_5-Lightning`
- **Coder Model**: `deepseek-ai/DeepSeek-V4.1-Flash-1017`
- **MicroVM Sandbox Adapter**: `contree-sdk` (install via `pip install -e ".[nebius-sandbox]"`, requires `NEBIUS_API_KEY`, `NEBIUS_AI_PROJECT`, and `CONTREE_URL=https://api.tokenfactory.nebius.com/sandboxes`)
- **Live Doc Grounding**: Calls the **Tavily Search API (`POST /search`)** endpoint using `TAVILY_API_KEY` for runtime documentation retrieval.

Create a `.env` file from `.env.example`:

```bash
NEBIUS_API_KEY=your_nebius_api_key
NEBIUS_BASE_URL=https://api.tokenfactory.nebius.com/v1/
NEBIUS_AI_PROJECT=your_nebius_project_id
CONTREE_URL=https://api.tokenfactory.nebius.com/sandboxes
TAVILY_API_KEY=your_tavily_api_key
# Optional: automated GitHub PR creation
COMPOSIO_API_KEY=your_composio_api_key
```

Additional OpenAI-compatible providers (`ollama`, `openrouter`, `openai_compat`) are supported via environment configuration or `--provider`.

---

## Quickstart

### Installation

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -e ".[dev,visual]"
playwright install chromium
```

### CLI

Check configured providers, masked API keys, and available sandbox backends (add `--live-check` to verify both Nebius Token Factory HTTP 200 and live ConTree MicroVM connectivity):

```bash
patchsight doctor --live-check
```

Run an autonomous repair against a repository (use `--sandbox auto|nebius_microvm|docker|subprocess` to select the execution tier and `--routing single|tiered` to enable tiered NVIDIA model routing):

```bash
patchsight fix ./examples/python_billing_bug \
  --test-cmd "pytest -q" \
  --routing tiered \
  --sandbox auto \
  --problem "Invoice total calculation drops fractional tax cents across pricing.py and formatter.py when discount coupons are applied." \
  --json-out report.json
```

Tier-1 `nebius_microvm` is **live-verified** on Nebius Token Factory Sandboxes Beta (`python:3.12-slim` copy-on-write `pytest` snapshot + `node:20-slim`, `network_enabled=False`, `disposable=True`):

- `examples/python_billing_bug`: verified in `nebius_microvm` in `20.01s` (`5` turns, `$0.0057`)
- `examples/node_rate_limiter`: verified in `nebius_microvm` in `40.47s` (`6` turns, `$0.0021`)
- Visual UI / Playwright suites automatically route to the host sandbox under `--sandbox auto` (`examples/pricing_card_overflow` verified in `12.82s`)

CI status: `112` automated tests passing (`112/112` on `main`).

Start the live trajectory web server:

```bash
patchsight serve --host 127.0.0.1 --port 8000
```

Run benchmark evaluations:

```bash
patchsight eval --help
```

### Live Trajectory Web UI

With `patchsight serve` running, open `http://127.0.0.1:8000`. The UI includes three runnable demo presets backed by real failing repositories under `examples/`:

| Preset | Directory | Test Command |
| :--- | :--- | :--- |
| Python Multi-File Bug | `./examples/python_billing_bug` | `pytest -q` |
| Node/JS Async Bug | `./examples/node_rate_limiter` | `node --test` |
| Visual CSS Layout Bug | `./examples/pricing_card_overflow` | `pytest -q tests/test_layout.py` |

### GitHub Action

Reference PatchSight as a composite action in your workflow (set `create_pr: "true"` and `routing: "tiered"` to commit verified repairs and open an automated Pull Request with telemetry):

```yaml
- uses: sanidhyaagrawal17/patchsight@main
  with:
    repo_path: "examples/python_billing_bug"
    test_command: "pytest -q"
    problem_statement: "Fix failing unit tests"
    routing: "tiered"
    create_pr: "true"
    github_token: ${{ secrets.GITHUB_TOKEN }}
    nebius_api_key: ${{ secrets.NEBIUS_API_KEY }}
    tavily_api_key: ${{ secrets.TAVILY_API_KEY }}
```

**[Live CI-Opened Sample PR #2](https://github.com/sanidhyaagrawal17/patchsight/pull/2)**: Opened automatically by `app/github-actions` via `.github/workflows/patchsight-repair.yml`, repairing `examples/python_billing_bug` across `pricing.py` and `formatter.py` on the `nvidia/Nemotron-3_5-Lightning` fast pass in `8.26s` for `$0.0027` with `2/2` green checks.

### Docker

Build and run the bundled container:

```bash
docker build -t patchsight .
docker run --rm -p 8000:8000 --env-file .env -e PATCHSIGHT_SERVER_TOKEN=your_secret_token patchsight
```

For isolated local demos only, you can opt out of Bearer authentication with `--allow-unauthenticated` (or `PATCHSIGHT_ALLOW_UNAUTHENTICATED=1`).

---

## Benchmark Overview

PatchSight is evaluated against the **Core-100** multi-file and visual repair benchmark suite (backend logic, async JS/Node, and Playwright-verified web layout fixes).

<!-- BENCHMARK_RESULTS_START -->
All metrics below come directly from raw JSONL logs in `evals/results/`. See **[BENCHMARK.md](BENCHMARK.md)** for full difficulty breakdowns, failure taxonomy (all 13 remaining v0.2 failures), and reproduction commands.

### Core-100 (`nvidia/Nemotron-3.5-Super-VL`, `branching_vl_tavily`)

| Version | Passed | `python_multifile` | `javascript_multifile` | `visual_ui` | Cached % | Total Cost | Mean Latency | `budget_exhausted` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.1 (`64k` cap) | `70/100` (`70.00%`) | `40/40` | `22/30` | `8/30` | `0.40%` | `$1.2231` | `33.98s` | `23` |
| **v0.2 (`200k` + pruning)** | **`87/100` (`87.00%`)** | **`40/40`** | **`28/30`** | **`19/30`** | **`4.32%`** | `$1.7774` | `51.55s` | **`4`** |

### Stratified 30-Task Ablation & Cross-Model Comparison (Nebius Token Factory)

| Model | Mode | Passed | Py / JS / Visual | Total Cost | Mean Latency | Cached % |
| :--- | :--- | ---: | :---: | ---: | ---: | ---: |
| `nvidia/Nemotron-3.5-Super-VL` | `oneshot` (v0.1) | `0/30` (`0.00%`) | `0 / 0 / 0` | `$0.0729` | `12.90s` | `0.00%` |
| `nvidia/Nemotron-3.5-Super-VL` | `linear` (v0.1, no VL gate) | `25/30` (`83.33%`) | `10 / 5 / 10` | `$0.2321` | `18.47s` | `0.00%` |
| `nvidia/Nemotron-3.5-Super-VL` | `branching_vl_tavily` (v0.1) | `20/30` (`66.67%`) | `10 / 8 / 2` | `$0.3996` | `32.40s` | `0.41%` |
| **`nvidia/Nemotron-3.5-Super-VL`** | **`branching_vl_tavily` (v0.2)** | **`28/30` (`93.33%`)** | **`10 / 10 / 8`** | `$0.5388` | `49.04s` | `5.46%` |
| **`Tiered NVIDIA (Lightning -> Super-VL)`** | **`--routing tiered` (v0.2)** | **`26/30` (`86.67%`)** | **`10 / 10 / 6`** | `$0.4761` | `74.88s` | `13.26%` |
| `nvidia/Nemotron-3_5-Lightning` | `branching` (v0.2) | `21/30` (`70.00%`) | `7 / 6 / 8` | **`$0.0821`** | **`26.31s`** | `24.77%` |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `branching` (v0.2) | `19/30` (`63.33%`) | `9 / 5 / 5` | `$0.2810` | `77.97s` | **`77.15%`** |

On the **20 tiered code tasks** (`10 Py + 10 JS`), `--routing tiered` achieves **`20/20` (`100%`) parity** with `Super-VL` at **`$0.1063` vs `$0.1893` (`43.84%` cost reduction)** (`12/20` `Lightning` fast-pass + `8/20` `Super-VL` escalated, `0` code failures).

### 20-Task Cloud Nebius ConTree MicroVM Benchmark (`contree20_v2_nemotron_vl`)

| Sandbox Backend | Passed (Py / JS) | Total Cost | Full-Task Wall-Clock | Warm MicroVM Exec (Mean / p50) | Cache & CoW Speedup |
| :--- | :---: | ---: | ---: | ---: | :--- |
| Local `HardenedSubprocessSandbox` | `20/20` (`10 / 10`) | `$0.1893` | `19.25s` | `1.54s` local probe | Host subprocess baseline |
| **Cloud `NebiusMicroVMSandbox` (ConTree)** | **`20/20` (`10 / 10`)** | **`$0.1907`** | **`30.15s`** | **`6.00s` / `5.29s`** | **`4.74x` CoW `pytest` speedup** (`38.76s -> 8.17s`), `55/55` warm image hits |
<!-- BENCHMARK_RESULTS_END -->

---

## Security & Hardening

- **Sandbox Trust Boundaries**: `HardenedSubprocessSandbox` is intended for **trusted local repositories** only (it strips secrets and avoids shell execution, but runs on the host OS). For **untrusted code**, use `DockerSandbox` (`--network=none`) or `NebiusMicroVMSandbox`.
- **No Shell Execution**: Commands are tokenized and executed strictly via argv lists (`create_subprocess_exec`) against an explicit executable allowlist (`python`, `python3`, `pytest`, `node`, `npm`, `npx`, `playwright`). Shell metacharacters are rejected.
- **Secret Stripping**: Child sandbox processes receive a minimal allowlisted environment; keys and tokens matching `API_KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `CREDENTIAL`, or provider prefixes (`NEBIUS_`, `TAVILY_`, `COMPOSIO_`, `GITHUB_`, `AWS_`, `OPENAI_`) are stripped.
- **Docker Isolation**: Container runs enforce `--network=none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--pids-limit=128`, `--memory=512m`, `--cpus=1`, and a read-only root filesystem.
- **Workspace Containment**: File reads, writes, and optional `screenshot_path` inputs block path traversal, UNC paths, alternate data streams, null bytes, and unauthorized `.git/` access.
- **API Hardening**: Responses set `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and a strict Content Security Policy. In-memory run history is LRU-bounded.
- **Non-Loopback Bind Guard**: `patchsight serve` fails closed (exit code `2`) when binding to a non-loopback host (e.g., `0.0.0.0`) unless `PATCHSIGHT_SERVER_TOKEN` is configured (or `--allow-unauthenticated` / `PATCHSIGHT_ALLOW_UNAUTHENTICATED=1` is explicitly passed for isolated local demos).
- **CI Workflow Safety**: `action.yml` avoids direct `${{ inputs.* }}` interpolation in shell blocks and uses randomized heredoc delimiters.

---

## License

Released under the [MIT License](LICENSE).
