"""Typer CLI entrypoint for PatchSight."""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx
import typer
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from patchsight.composio_pr import ComposioNotConfiguredError, create_github_pr
from patchsight.config import Settings
from patchsight.models import RepairReport, RepairRequest
from patchsight.sandbox import DockerSandbox, NebiusMicroVMSandbox, create_sandbox

app = typer.Typer(
    name="patchsight",
    help="PatchSight: Autonomous visual-and-code bug repair agent.",
    no_args_is_help=True,
)
console = Console()


def _build_agent(settings: Settings) -> Any:
    """Lazily import and construct PatchSightAgent."""
    from patchsight.agent import PatchSightAgent

    return PatchSightAgent(settings=settings)


def _format_bool_status(flag: bool, true_label: str = "set", false_label: str = "not set") -> str:
    return f"[green]{true_label}[/green]" if flag else f"[yellow]{false_label}[/yellow]"


def _render_report(report: RepairReport) -> None:
    """Render a Rich summary table and diff preview for a RepairReport."""
    winning_branch = next(
        (b for b in report.branches if b.branch_id == report.winning_branch_id),
        None,
    )
    modified_files = (
        ", ".join(winning_branch.files_modified) if winning_branch and winning_branch.files_modified else "none"
    )
    sandbox_backend = "-"
    if winning_branch and winning_branch.sandbox_result is not None:
        sandbox_backend = winning_branch.sandbox_result.backend
    else:
        for branch in report.branches:
            if branch.sandbox_result is not None:
                sandbox_backend = branch.sandbox_result.backend
                break
    status_style = "bold green" if report.verified else "bold red"
    status_text = f"[{status_style}]{'VERIFIED' if report.verified else report.status.upper()}[/{status_style}]"

    table = Table(title=f"PatchSight Run Summary ({report.run_id})", show_header=True, header_style="bold cyan")
    table.add_column("Metric", style="bold")
    table.add_column("Value")

    table.add_row("Status", status_text)
    table.add_row("Provider / Model", f"{report.provider or '-'} / {report.model or '-'}")
    if report.routing_strategy == "tiered":
        routing_label = "tiered (escalated)" if report.escalated else "tiered (fast-pass)"
    else:
        routing_label = "single"
    table.add_row("Routing", routing_label)
    table.add_row("Sandbox", sandbox_backend)
    table.add_row("Winning Branch", report.winning_branch_id or "none")
    table.add_row("Modified Files", modified_files)
    table.add_row(
        "Tokens (Prompt / Cached / Completion / Total)",
        (
            f"{report.total_usage.prompt_tokens:,} / "
            f"{report.total_usage.cached_tokens:,} / "
            f"{report.total_usage.completion_tokens:,} / "
            f"{report.total_usage.total_tokens:,}"
        ),
    )
    table.add_row("Cost (USD)", f"${report.total_usage.cost_usd:.6f}")
    table.add_row("Duration", f"{report.total_duration_ms / 1000.0:.2f}s")
    if report.failure_taxonomy:
        table.add_row("Failure Taxonomy", report.failure_taxonomy)
    if report.summary:
        table.add_row("Summary", report.summary)

    console.print(table)

    if report.patch_diff.strip():
        diff_lines = report.patch_diff.splitlines()
        preview = "\n".join(diff_lines[:120])
        if len(diff_lines) > 120:
            preview += f"\n... ({len(diff_lines) - 120} more lines truncated)"
        syntax = Syntax(preview, "diff", theme="monokai", line_numbers=False, word_wrap=False)
        console.print(Panel(syntax, title="Unified Diff Preview", border_style="cyan"))


def _parse_owner_repo(slug: str) -> tuple[str, str]:
    parts = [p.strip() for p in slug.split("/", 1)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise typer.BadParameter(f"Expected 'owner/repo' format for --open-pr, got {slug!r}.")
    return parts[0], parts[1]


@app.command()
def fix(
    repo_path: Path = typer.Argument(..., help="Path to the target repository."),
    test_cmd: str = typer.Option(..., "--test-cmd", help="Verification command to run in the sandbox."),
    problem: str = typer.Option(..., "--problem", help="Bug description or failing test summary."),
    screenshot: Path | None = typer.Option(None, "--screenshot", help="Optional path to a bug screenshot PNG."),
    preview_url: str | None = typer.Option(None, "--preview-url", help="Optional preview URL for visual verification."),
    visual_spec: str | None = typer.Option(None, "--visual-spec", help="Optional expected visual specification."),
    provider: str | None = typer.Option(None, "--provider", help="LLM provider override (nebius, ollama, openrouter, openai_compat)."),
    model: str | None = typer.Option(None, "--model", help="Model ID override."),
    max_turns: int = typer.Option(12, "--max-turns", min=1, max=50, help="Maximum reasoning turns per branch."),
    branching: bool = typer.Option(True, "--branching/--no-branching", help="Enable parallel repair branching (B=2)."),
    tavily: bool = typer.Option(True, "--tavily/--no-tavily", help="Enable Tavily web/doc search tool."),
    vision: bool = typer.Option(True, "--vision/--no-vision", help="Enable visual verification pass."),
    sandbox: str = typer.Option("auto", "--sandbox", help="Sandbox backend (auto, nebius_microvm, docker, subprocess)."),
    routing: str = typer.Option("single", "--routing", help="Model routing strategy (single, tiered)."),
    apply: bool = typer.Option(False, "--apply", help="Apply the winning verified patch to repo_path."),
    trace_out: Path | None = typer.Option(None, "--trace-out", help="JSON trajectory output path."),
    sft_out: Path | None = typer.Option(None, "--sft-out", help="Optional SFT dataset output path."),
    json_out: Path | None = typer.Option(None, "--json-out", help="Optional JSON output path for RepairReport."),
    open_pr: str | None = typer.Option(None, "--open-pr", help="Open a GitHub PR via Composio (format: owner/repo)."),
    pr_head: str | None = typer.Option(None, "--pr-head", help="Head branch name for --open-pr."),
    pr_base: str = typer.Option("main", "--pr-base", help="Base branch name for --open-pr."),
) -> None:
    """Run PatchSight autonomous repair against a repository."""
    normalized_routing = routing.strip().lower()
    if normalized_routing not in {"single", "tiered"}:
        raise typer.BadParameter(
            f"Expected 'single' or 'tiered' for --routing, got {routing!r}."
        )

    settings = Settings()
    if provider:
        settings.default_provider = settings.resolve_provider(provider)
    settings.max_turns = max_turns

    request = RepairRequest(
        repo_path=str(repo_path),
        test_command=test_cmd,
        problem_statement=problem,
        screenshot_path=str(screenshot) if screenshot else None,
        preview_url=preview_url,
        visual_spec=visual_spec,
        provider=provider,
        model=model,
        max_turns=max_turns,
        enable_branching=branching,
        enable_tavily=tavily,
        enable_vision=vision,
        sandbox_backend=sandbox,
        routing_strategy=normalized_routing,  # type: ignore[arg-type]
    )

    agent = _build_agent(settings)
    report: RepairReport = asyncio.run(
        agent.run(
            request,
            apply_winner=apply,
            trace_output_path=trace_out,
            sft_output_path=sft_out,
        )
    )

    _render_report(report)

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"[cyan]Saved JSON report:[/cyan] {json_out}")

    if open_pr and report.verified:
        owner, repo = _parse_owner_repo(open_pr)
        head_branch = pr_head or f"patchsight/fix-{report.run_id[:8]}"
        winning_branch = next(
            (b for b in report.branches if b.branch_id == report.winning_branch_id),
            None,
        )
        visual_summary = (
            winning_branch.visual_verification.summary
            if winning_branch and winning_branch.visual_verification
            else None
        )
        try:
            pr_result = asyncio.run(
                create_github_pr(
                    owner=owner,
                    repo=repo,
                    title=f"fix: {problem[:72]}",
                    head=head_branch,
                    base=pr_base,
                    patch_diff=report.patch_diff,
                    root_cause_summary=report.summary or problem,
                    api_key=settings.composio_api_key,
                    visual_summary=visual_summary,
                    telemetry={
                        "run_id": report.run_id,
                        "model": report.model,
                        "total_tokens": report.total_usage.total_tokens,
                        "cached_tokens": report.total_usage.cached_tokens,
                        "cost_usd": f"${report.total_usage.cost_usd:.6f}",
                        "duration_ms": int(report.total_duration_ms),
                    },
                )
            )
            console.print(f"[green]Opened PR via Composio:[/green] {json.dumps(pr_result)[:300]}")
        except ComposioNotConfiguredError as exc:
            console.print(f"[red]PR creation skipped:[/red] {exc}")
        except httpx.HTTPError as exc:
            console.print(f"[red]PR creation failed:[/red] {exc.__class__.__name__}: {exc}")

    raise typer.Exit(code=0 if report.verified else 1)


@app.command()
def doctor(
    live_check: bool = typer.Option(False, "--live-check", help="Ping GET {NEBIUS_BASE_URL}/models with Bearer auth."),
) -> None:
    """Check local runtime dependencies, sandbox backends, and credential flags."""
    settings = Settings()

    git_path = shutil.which("git")
    node_path = shutil.which("node")
    playwright_installed = importlib.util.find_spec("playwright") is not None
    contree_installed = importlib.util.find_spec("contree_sdk") is not None
    docker_available = DockerSandbox().is_available()
    auto_sandbox_obj = create_sandbox("auto", settings=settings)
    auto_sandbox = auto_sandbox_obj.name

    nebius_key_set = bool(settings.nebius_api_key or os.environ.get("NEBIUS_API_KEY"))
    tavily_key_set = bool(settings.tavily_api_key or os.environ.get("TAVILY_API_KEY"))
    composio_key_set = bool(settings.composio_api_key or os.environ.get("COMPOSIO_API_KEY"))

    table = Table(title="PatchSight Environment Doctor", show_header=True, header_style="bold cyan")
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Details")

    table.add_row("Python", "[green]ok[/green]", sys.version.split()[0])
    table.add_row("Git", _format_bool_status(git_path is not None, "ok", "missing"), git_path or "not found in PATH")
    table.add_row("Node.js", _format_bool_status(node_path is not None, "ok", "missing"), node_path or "not found in PATH")
    table.add_row(
        "Playwright",
        _format_bool_status(playwright_installed, "installed", "not installed"),
        "pip install -e '.\\[visual]'" if not playwright_installed else "module available",
    )
    table.add_row(
        "Docker",
        _format_bool_status(docker_available, "available", "unavailable"),
        "daemon reachable" if docker_available else "CLI missing or daemon stopped",
    )
    table.add_row(
        "contree_sdk",
        _format_bool_status(contree_installed, "installed", "not installed"),
        "Nebius microVM SDK ready" if contree_installed else "optional (pip install -e '.\\[nebius-sandbox]')",
    )
    table.add_row(
        "NEBIUS_API_KEY",
        _format_bool_status(nebius_key_set, "configured (masked)", "not set"),
        "hidden",
    )
    table.add_row("NEBIUS_BASE_URL", "[cyan]info[/cyan]", settings.nebius_base_url)
    table.add_row("NEBIUS_AI_PROJECT", "[cyan]info[/cyan]", settings.nebius_ai_project)
    table.add_row("CONTREE_URL", _format_bool_status(bool(settings.contree_url), "configured", "not set"), settings.contree_url or "not set")
    table.add_row(
        "TAVILY_API_KEY",
        _format_bool_status(tavily_key_set, "configured (masked)", "not set"),
        "hidden",
    )
    table.add_row(
        "COMPOSIO_API_KEY",
        _format_bool_status(composio_key_set, "configured (masked)", "not set"),
        "hidden",
    )
    table.add_row("Auto Sandbox Backend", "[green]selected[/green]", auto_sandbox)

    console.print(table)

    if live_check:
        api_key = settings.nebius_api_key or os.environ.get("NEBIUS_API_KEY")
        if not api_key:
            console.print("[yellow]Live check skipped:[/yellow] NEBIUS_API_KEY is not set.")
        else:
            models_url = f"{settings.nebius_base_url.rstrip('/')}/models"
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.get(models_url, headers={"Authorization": f"Bearer {api_key}"})
                if resp.status_code == 200:
                    payload = resp.json()
                    count = len(payload.get("data", [])) if isinstance(payload, dict) else 0
                    console.print(f"[green]Live Nebius check OK:[/green] HTTP 200 ({count} models reachable)")
                else:
                    console.print(f"[red]Live Nebius check failed:[/red] HTTP {resp.status_code}")
            except httpx.HTTPError as exc:
                console.print(f"[red]Live Nebius check error:[/red] {exc.__class__.__name__}: {exc}")

        if isinstance(auto_sandbox_obj, NebiusMicroVMSandbox) and auto_sandbox_obj.is_available():
            async def _ping_contree() -> Any:
                try:
                    with tempfile.TemporaryDirectory(prefix="patchsight_doctor_") as tmp_dir:
                        return await auto_sandbox_obj.run(
                            Path(tmp_dir),
                            ["python3", "--version"],
                            timeout_sec=60,
                        )
                finally:
                    await auto_sandbox_obj.aclose()

            try:
                ping_res = asyncio.run(_ping_contree())
                ver_out = (ping_res.stdout or ping_res.stderr).strip().splitlines()[0] if (ping_res.stdout or ping_res.stderr).strip() else ""
                if ping_res.passed:
                    console.print(
                        f"[green]Live ConTree MicroVM check OK:[/green] "
                        f"{ver_out or 'python3 ok'} ({int(ping_res.duration_ms)}ms)"
                    )
                else:
                    console.print(
                        f"[red]Live ConTree MicroVM check failed:[/red] "
                        f"exit_code={ping_res.exit_code} {ver_out}"
                    )
            except Exception as exc:
                console.print(
                    f"[red]Live ConTree MicroVM check error:[/red] {exc.__class__.__name__}: {exc}"
                )


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for development."),
    allow_unauthenticated: bool = typer.Option(
        False,
        "--allow-unauthenticated",
        help="Allow binding to a non-loopback host without PATCHSIGHT_SERVER_TOKEN.",
    ),
) -> None:
    """Launch the PatchSight FastAPI server and Live Trajectory Inspector UI."""
    import uvicorn

    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    env_opt_in = os.environ.get("PATCHSIGHT_ALLOW_UNAUTHENTICATED", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if host.strip().lower() not in loopback_hosts and not os.environ.get("PATCHSIGHT_SERVER_TOKEN", "").strip():
        if not (allow_unauthenticated or env_opt_in):
            console.print(
                "[bold red]Security error:[/bold red] Binding PatchSight server to non-loopback "
                f"host [cyan]{host}[/cyan] requires [bold]PATCHSIGHT_SERVER_TOKEN[/bold]. "
                "Set PATCHSIGHT_SERVER_TOKEN, or pass --allow-unauthenticated / "
                "PATCHSIGHT_ALLOW_UNAUTHENTICATED=1 for isolated local demos."
            )
            raise typer.Exit(code=2)
        console.print(
            "[bold yellow]Security warning:[/bold yellow] Binding PatchSight server to non-loopback "
            f"host [cyan]{host}[/cyan] without [bold]PATCHSIGHT_SERVER_TOKEN[/bold] set. "
            "Set PATCHSIGHT_SERVER_TOKEN to require Bearer authentication on repair endpoints."
        )

    uvicorn.run("patchsight.server:app", host=host, port=port, reload=reload)


@app.command("eval")
def eval_cmd(
    suite: str = typer.Option("default", "--suite", help="Benchmark suite name."),
    mode: str = typer.Option("branching", "--mode", help="Agent execution mode."),
    provider: str | None = typer.Option(None, "--provider", help="LLM provider override."),
    model: str | None = typer.Option(None, "--model", help="Model ID override."),
    limit: int | None = typer.Option(None, "--limit", help="Maximum number of tasks to run."),
    output: Path | None = typer.Option(None, "--output", help="Optional output path for eval results JSON."),
    category: str | None = typer.Option(None, "--category", help="Optional task category filter."),
    concurrency: int = typer.Option(1, "--concurrency", min=1, max=32, help="Max concurrent eval tasks."),
    sft_out: Path | None = typer.Option(None, "--sft-out", help="Optional SFT JSONL output path."),
    routing: str = typer.Option("single", "--routing", help="Model routing strategy (single, tiered)."),
    sandbox: str = typer.Option("auto", "--sandbox", help="Sandbox backend (auto, nebius_microvm, docker, subprocess)."),
) -> None:
    """Run the PatchSight benchmark suite when `evals.runner` is installed."""
    normalized_routing = routing.strip().lower()
    if normalized_routing not in {"single", "tiered"}:
        raise typer.BadParameter(
            f"Expected 'single' or 'tiered' for --routing, got {routing!r}."
        )
    try:
        runner = importlib.import_module("evals.runner")
    except ModuleNotFoundError:
        console.print(
            "[yellow]Evaluation suite not installed in current working directory.[/yellow] "
            "Add `evals/runner.py` to run benchmark suites."
        )
        return

    run_fn = getattr(runner, "run_eval", None) or getattr(runner, "main", None)
    if run_fn is None:
        console.print("[red]evals.runner does not expose `run_eval` or `main`.[/red]")
        raise typer.Exit(code=1)

    kwargs = {
        "suite": suite,
        "mode": mode,
        "provider": provider,
        "model": model,
        "limit": limit,
        "output": str(output) if output else None,
        "category": category,
        "concurrency": concurrency,
        "sft_output": str(sft_out) if sft_out else None,
        "routing_strategy": normalized_routing,
        "sandbox_backend": sandbox,
    }
    result = run_fn(**kwargs)
    if asyncio.iscoroutine(result):
        asyncio.run(result)
