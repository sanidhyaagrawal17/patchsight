"""FastAPI server and SSE streaming API for PatchSight."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from patchsight.config import Settings
from patchsight.models import RepairReport, RepairRequest
from patchsight.sandbox import create_sandbox

APP_VERSION = "0.1.0"
MAX_STORED_RUNS = 50
SSE_QUEUE_MAXSIZE = 256
TERMINAL_SSE_EVENTS = frozenset({"run_completed", "error"})
ALLOWED_SCREENSHOT_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
STATIC_DIR = Path(__file__).resolve().parents[2] / "static"

EventCallback = Callable[[dict[str, Any]], Any]
AgentFactory = Callable[[Settings, EventCallback | None], Any]


def _default_agent_factory(settings: Settings, event_callback: EventCallback | None) -> Any:
    """Lazily instantiate PatchSightAgent."""
    from patchsight.agent import PatchSightAgent

    return PatchSightAgent(settings=settings, event_callback=event_callback)


app = FastAPI(title="PatchSight", version=APP_VERSION)
app.state.runs: OrderedDict[str, RepairReport] = OrderedDict()
app.state.agent_factory: AgentFactory = _default_agent_factory


def _store_run(report: RepairReport) -> None:
    """Store a run report in an LRU-bounded OrderedDict."""
    runs: OrderedDict[str, RepairReport] = app.state.runs
    runs[report.run_id] = report
    runs.move_to_end(report.run_id)
    while len(runs) > MAX_STORED_RUNS:
        runs.popitem(last=False)


def _validate_screenshot_path(request: RepairRequest) -> None:
    """Validate optional screenshot_path is an allowed image inside repo_path."""
    if not request.screenshot_path:
        return
    repo_root = Path(request.repo_path).resolve()
    raw_shot = Path(request.screenshot_path)
    shot_path = raw_shot.resolve() if raw_shot.is_absolute() else (repo_root / raw_shot).resolve()
    if shot_path.suffix.lower() not in ALLOWED_SCREENSHOT_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail="screenshot_path must have one of the allowed extensions: .png, .jpg, .jpeg, .webp.",
        )
    if not shot_path.is_relative_to(repo_root):
        raise HTTPException(
            status_code=400,
            detail="screenshot_path must resolve within repo_path.",
        )


def _sanitize_error(exc: Exception) -> str:
    """Return a concise, traceback-free error description for SSE clients."""
    first_line = str(exc).splitlines()[0] if str(exc) else ""
    msg = f"{exc.__class__.__name__}: {first_line}" if first_line else exc.__class__.__name__
    return msg[:240]


def _require_server_token(request: Request) -> None:
    """Require matching Bearer token when PATCHSIGHT_SERVER_TOKEN is set."""
    expected = os.environ.get("PATCHSIGHT_SERVER_TOKEN", "").strip()
    if not expected:
        return
    auth_header = request.headers.get("authorization", "")
    scheme, _, token = auth_header.strip().partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


def _safe_enqueue_event(
    queue: asyncio.Queue[dict[str, Any] | None],
    event: dict[str, Any] | None,
) -> bool:
    """Enqueue an SSE event without blocking or raising QueueFull.

    Terminal events (``run_completed``, ``error``, and ``None`` sentinel)
    evict one older queued item if the queue is full so they are delivered.
    Non-terminal events are dropped when the queue is at capacity.
    """
    is_terminal = event is None or str(event.get("type", "")) in TERMINAL_SSE_EVENTS
    if is_terminal and queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        queue.put_nowait(event)
        return True
    except asyncio.QueueFull:
        return False


@app.middleware("http")
async def add_security_headers(request: Request, call_next: Callable[[Request], Any]) -> Response:
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'"
    )
    return response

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
    sandbox = await asyncio.to_thread(create_sandbox, "auto", settings=settings)
    return {
        "status": "ok",
        "version": APP_VERSION,
        "default_provider": settings.default_provider,
        "primary_model": settings.nebius_primary_model,
        "sandbox_backend": sandbox.name,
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
async def list_runs(http_request: Request) -> list[dict[str, Any]]:
    _require_server_token(http_request)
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
async def get_run(run_id: str, http_request: Request) -> RepairReport:
    _require_server_token(http_request)
    report = app.state.runs.get(run_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
    return report


@app.post("/api/repair", response_model=RepairReport)
async def repair(request: RepairRequest, http_request: Request) -> RepairReport:
    _require_server_token(http_request)
    _validate_screenshot_path(request)
    settings = _build_settings(request)
    agent = app.state.agent_factory(settings, None)
    report: RepairReport = await agent.run(request)
    _store_run(report)
    return report


@app.post("/api/repair/stream")
async def repair_stream(request: RepairRequest, http_request: Request) -> StreamingResponse:
    _require_server_token(http_request)
    _validate_screenshot_path(request)
    settings = _build_settings(request)
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=SSE_QUEUE_MAXSIZE)

    async def _on_event(event: dict[str, Any]) -> None:
        _safe_enqueue_event(queue, event)

    def _event_callback(event: dict[str, Any]) -> None:
        _safe_enqueue_event(queue, event)

    async def _producer() -> None:
        try:
            agent = app.state.agent_factory(settings, _event_callback)
            report: RepairReport = await agent.run(request)
            _store_run(report)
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
                    "error": _sanitize_error(exc),
                }
            )
        finally:
            _safe_enqueue_event(queue, None)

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
