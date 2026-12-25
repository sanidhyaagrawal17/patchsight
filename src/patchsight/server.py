"""FastAPI server and SSE streaming API for PatchSight."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from patchsight.config import Settings
from patchsight.models import RepairReport, RepairRequest
from patchsight.sandbox import create_sandbox

APP_VERSION = "0.1.0"
STATIC_DIR = Path(__file__).resolve().parents[2] / "static"

EventCallback = Callable[[dict[str, Any]], Any]
AgentFactory = Callable[[Settings, EventCallback | None], Any]


def _default_agent_factory(settings: Settings, event_callback: EventCallback | None) -> Any:
    """Lazily instantiate PatchSightAgent."""
    from patchsight.agent import PatchSightAgent

    return PatchSightAgent(settings=settings, event_callback=event_callback)


app = FastAPI(title="PatchSight", version=APP_VERSION)
app.state.runs: dict[str, RepairReport] = {}
app.state.agent_factory: AgentFactory = _default_agent_factory

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _build_settings(request: RepairRequest) -> Settings:
    settings = Settings()
    if request.provider:
        settings.default_provider = settings.resolve_provider(request.provider)
    settings.max_turns = request.max_turns
    return settings


def _format_sse(event_type: str, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, default=str)
    return f"event: {event_type}\ndata: {data}\n\n"


@app.get("/")
async def index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend static assets not found.")
    return FileResponse(index_path)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    settings = Settings()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "default_provider": settings.default_provider,
        "primary_model": settings.nebius_primary_model,
        "sandbox_backend": create_sandbox("auto").name,
        "nebius_configured": bool(settings.nebius_api_key),
        "tavily_configured": bool(settings.tavily_api_key),
        "composio_configured": bool(settings.composio_api_key),
    }


@app.get("/api/demos")
async def demos() -> list[dict[str, Any]]:
    """Return realistic form-fill presets (never fake run results)."""
    return [
        {
            "id": "python-multifile-bug",
            "title": "Python Multi-File Bug",
            "category": "backend",
            "repo_path": "./examples/python_billing_bug",
            "test_command": "pytest -q",
            "problem_statement": (
                "Invoice total calculation drops fractional tax cents across "
                "pricing.py and formatter.py when discount coupons are applied."
            ),
            "preview_url": "",
            "visual_spec": "",
            "provider": "nebius",
            "model": "nvidia/Nemotron-3.5-Super-VL",
            "enable_branching": True,
            "enable_tavily": True,
            "enable_vision": False,
        },
        {
            "id": "node-js-bug",
            "title": "Node/JS Async Bug",
            "category": "javascript",
            "repo_path": "./examples/node_rate_limiter",
            "test_command": "node --test",
            "problem_statement": (
                "Sliding-window rate limiter allows burst requests past quota "
                "because expired timestamps are pruned after counting."
            ),
            "preview_url": "",
            "visual_spec": "",
            "provider": "nebius",
            "model": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
            "enable_branching": True,
            "enable_tavily": True,
            "enable_vision": False,
        },
        {
            "id": "visual-css-layout-bug",
            "title": "Visual CSS Layout Bug",
            "category": "visual",
            "repo_path": "./examples/pricing_card_overflow",
            "test_command": "pytest -q tests/test_layout.py",
            "problem_statement": (
                "At 1280x720, the Pro pricing card button clips below the grid container "
                "and triggers horizontal overflow on the comparison table."
            ),
            "preview_url": "http://127.0.0.1:4173",
            "visual_spec": (
                "All three pricing cards align evenly with visible CTA buttons, "
                "zero horizontal scrollbar, and zero console errors."
            ),
            "provider": "nebius",
            "model": "nvidia/Nemotron-3.5-Super-VL",
            "enable_branching": True,
            "enable_tavily": True,
            "enable_vision": True,
        },
    ]


@app.get("/api/runs")
async def list_runs() -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for report in reversed(list(app.state.runs.values())):
        summaries.append(
            {
                "run_id": report.run_id,
                "status": report.status,
                "verified": report.verified,
                "model": report.model,
                "cost_usd": report.total_usage.cost_usd,
                "duration_ms": report.total_duration_ms,
            }
        )
    return summaries


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str) -> RepairReport:
    report = app.state.runs.get(run_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
    return report


@app.post("/api/repair", response_model=RepairReport)
async def repair(request: RepairRequest) -> RepairReport:
    settings = _build_settings(request)
    agent = app.state.agent_factory(settings, None)
    report: RepairReport = await agent.run(request)
    app.state.runs[report.run_id] = report
    return report


@app.post("/api/repair/stream")
async def repair_stream(request: RepairRequest) -> StreamingResponse:
    settings = _build_settings(request)
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def _on_event(event: dict[str, Any]) -> None:
        await queue.put(event)

    def _event_callback(event: dict[str, Any]) -> None:
        queue.put_nowait(event)

    async def _producer() -> None:
        try:
            agent = app.state.agent_factory(settings, _event_callback)
            report: RepairReport = await agent.run(request)
            app.state.runs[report.run_id] = report
            # Ensure run_completed is emitted even if a stub agent skipped it.
            await _on_event(
                {
                    "type": "run_completed",
                    "run_id": report.run_id,
                    "report": report.model_dump(mode="json"),
                }
            )
        except Exception as exc:
            await _on_event(
                {
                    "type": "error",
                    "error": f"{exc.__class__.__name__}: {exc}",
                }
            )
        finally:
            await queue.put(None)

    async def _event_generator() -> AsyncIterator[str]:
        task = asyncio.create_task(_producer())
        emitted_run_completed = False
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue

                if event is None:
                    break

                event_type = str(event.get("type", "message"))
                if event_type == "run_completed":
                    if emitted_run_completed:
                        continue
                    emitted_run_completed = True
                yield _format_sse(event_type, event)
        finally:
            if not task.done():
                task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
