"""Targeted tests for server hardening (v2) and Web UI polish."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from patchsight import cli, server
from patchsight.models import BranchResult, RepairReport, TokenUsage

REPO_ROOT = Path(__file__).resolve().parents[1]
runner = CliRunner()


def _make_stub_report(run_id: str = "hardening-run-1") -> RepairReport:
    usage = TokenUsage(prompt_tokens=10, cached_tokens=0, completion_tokens=5, total_tokens=15, cost_usd=0.0)
    branch = BranchResult(
        branch_id="branch-1",
        strategy="minimal_surgical",
        verified=True,
        patch_diff="",
        files_modified=[],
        turns=[],
        total_usage=usage,
    )
    return RepairReport(
        run_id=run_id,
        status="verified",
        verified=True,
        winning_branch_id="branch-1",
        patch_diff="",
        summary="Stub pass",
        branches=[branch],
        total_usage=usage,
        total_duration_ms=10.0,
        provider="nebius",
        model="nvidia/Nemotron-3.5-Super-VL",
    )


class _StubAgent:
    def __init__(self, report: RepairReport, event_callback: Any = None) -> None:
        self._report = report
        self._event_callback = event_callback

    async def run(self, request: Any, **kwargs: Any) -> RepairReport:
        if self._event_callback is not None:
            self._event_callback({"type": "run_started", "run_id": self._report.run_id})
        return self._report


def _payload() -> dict[str, str]:
    return {
        "repo_path": ".",
        "test_command": "pytest -q",
        "problem_statement": "Hardening auth test",
    }


def test_server_token_unset_allows_requests(monkeypatch: Any) -> None:
    monkeypatch.delenv("PATCHSIGHT_SERVER_TOKEN", raising=False)
    original_factory = server.app.state.agent_factory
    server.app.state.agent_factory = lambda _settings, cb: _StubAgent(_make_stub_report("no-tok"), cb)
    try:
        client = TestClient(server.app)
        assert client.post("/api/repair", json=_payload()).status_code == 200
        with client.stream("POST", "/api/repair/stream", json=_payload()) as resp:
            assert resp.status_code == 200
    finally:
        server.app.state.agent_factory = original_factory


def test_server_token_enforced_when_set(monkeypatch: Any) -> None:
    secret = "ps-secret-token-xyz"
    monkeypatch.setenv("PATCHSIGHT_SERVER_TOKEN", secret)
    original_factory = server.app.state.agent_factory
    server.app.state.agent_factory = lambda _settings, cb: _StubAgent(_make_stub_report("with-tok"), cb)
    try:
        client = TestClient(server.app)
        for endpoint in ("/api/repair", "/api/repair/stream"):
            # Missing header
            missing = client.post(endpoint, json=_payload())
            assert missing.status_code == 401
            assert missing.json() == {"detail": "Unauthorized"}

            # Wrong token
            wrong = client.post(
                endpoint,
                json=_payload(),
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert wrong.status_code == 401
            assert wrong.json() == {"detail": "Unauthorized"}

            # Non-bearer scheme
            basic = client.post(
                endpoint,
                json=_payload(),
                headers={"Authorization": f"Basic {secret}"},
            )
            assert basic.status_code == 401

            # Valid bearer token
            if endpoint == "/api/repair/stream":
                with client.stream(
                    "POST",
                    endpoint,
                    json=_payload(),
                    headers={"Authorization": f"Bearer {secret}"},
                ) as ok:
                    assert ok.status_code == 200
            else:
                ok = client.post(
                    endpoint,
                    json=_payload(),
                    headers={"Authorization": f"Bearer {secret}"},
                )
                assert ok.status_code == 200
    finally:
        server.app.state.agent_factory = original_factory


def test_server_token_enforced_on_runs_endpoints(monkeypatch: Any) -> None:
    secret = "ps-secret-token-runs"
    monkeypatch.setenv("PATCHSIGHT_SERVER_TOKEN", secret)
    report = _make_stub_report("runs-tok-1")
    server._store_run(report)
    client = TestClient(server.app)

    for path in ("/api/runs", f"/api/runs/{report.run_id}"):
        missing = client.get(path)
        assert missing.status_code == 401
        assert missing.json() == {"detail": "Unauthorized"}

        wrong = client.get(path, headers={"Authorization": "Bearer wrong-token"})
        assert wrong.status_code == 401

        basic = client.get(path, headers={"Authorization": f"Basic {secret}"})
        assert basic.status_code == 401

    ok_list = client.get("/api/runs", headers={"Authorization": f"Bearer   {secret}  "})
    assert ok_list.status_code == 200
    assert any(item["run_id"] == report.run_id for item in ok_list.json())

    ok_get = client.get(
        f"/api/runs/{report.run_id}",
        headers={"Authorization": f"  Bearer {secret}"},
    )
    assert ok_get.status_code == 200
    assert ok_get.json()["run_id"] == report.run_id

    missing_get = client.get(
        "/api/runs/does-not-exist",
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert missing_get.status_code == 404


def test_bounded_sse_queue_and_queue_full_resilience() -> None:
    assert server.SSE_QUEUE_MAXSIZE == 256
    q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=server.SSE_QUEUE_MAXSIZE)
    assert q.maxsize == 256

    for i in range(server.SSE_QUEUE_MAXSIZE):
        assert server._safe_enqueue_event(q, {"type": "turn_completed", "seq": i}) is True
    assert q.full()

    # Non-terminal event is dropped cleanly without raising QueueFull.
    assert server._safe_enqueue_event(q, {"type": "turn_completed", "seq": 999}) is False
    assert q.qsize() == server.SSE_QUEUE_MAXSIZE

    # Terminal event evicts one item and is delivered.
    assert server._safe_enqueue_event(q, {"type": "run_completed", "run_id": "done-1"}) is True
    assert q.qsize() == server.SSE_QUEUE_MAXSIZE

    drained = []
    while not q.empty():
        drained.append(q.get_nowait())
    assert drained[-1] == {"type": "run_completed", "run_id": "done-1"}
    assert drained[0]["seq"] == 1


def test_cli_serve_warns_non_loopback_without_token(monkeypatch: Any) -> None:
    import uvicorn

    calls: list[tuple[Any, dict[str, Any]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))

    monkeypatch.delenv("PATCHSIGHT_SERVER_TOKEN", raising=False)
    monkeypatch.setenv("PATCHSIGHT_ALLOW_UNAUTHENTICATED", "1")
    warn_res = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0", "--port", "8080"])
    assert warn_res.exit_code == 0
    assert "Security warning" in warn_res.stdout
    assert "PATCHSIGHT_SERVER_TOKEN" in warn_res.stdout

    monkeypatch.delenv("PATCHSIGHT_ALLOW_UNAUTHENTICATED", raising=False)
    local_res = runner.invoke(cli.app, ["serve", "--host", "127.0.0.1", "--port", "8080"])
    assert local_res.exit_code == 0
    assert "Security warning" not in local_res.stdout

    monkeypatch.setenv("PATCHSIGHT_SERVER_TOKEN", "strong-token")
    authed_res = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0", "--port", "8080"])
    assert authed_res.exit_code == 0
    assert "Security warning" not in authed_res.stdout
    assert len(calls) == 3


def test_serve_refuses_non_loopback_without_token(monkeypatch: Any) -> None:
    import uvicorn

    calls: list[tuple[Any, dict[str, Any]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.delenv("PATCHSIGHT_SERVER_TOKEN", raising=False)
    monkeypatch.delenv("PATCHSIGHT_ALLOW_UNAUTHENTICATED", raising=False)

    result = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0"])
    assert result.exit_code == 2
    assert "PATCHSIGHT_SERVER_TOKEN" in result.stdout
    assert len(calls) == 0


def test_serve_allows_non_loopback_with_token_or_opt_in(monkeypatch: Any) -> None:
    import uvicorn

    calls: list[tuple[Any, dict[str, Any]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))

    # (a) --host 0.0.0.0 with PATCHSIGHT_SERVER_TOKEN=secret
    monkeypatch.setenv("PATCHSIGHT_SERVER_TOKEN", "secret")
    monkeypatch.delenv("PATCHSIGHT_ALLOW_UNAUTHENTICATED", raising=False)
    res_token = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0"])
    assert res_token.exit_code == 0

    # (b) --host 0.0.0.0 --allow-unauthenticated without token
    monkeypatch.delenv("PATCHSIGHT_SERVER_TOKEN", raising=False)
    res_opt_in = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0", "--allow-unauthenticated"])
    assert res_opt_in.exit_code == 0

    # (c) --host 127.0.0.1 without token
    res_local = runner.invoke(cli.app, ["serve", "--host", "127.0.0.1"])
    assert res_local.exit_code == 0

    assert len(calls) == 3


def test_static_ui_polish_v2() -> None:
    index_html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    style_css = (REPO_ROOT / "static" / "style.css").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "static" / "app.js").read_text(encoding="utf-8")

    # Cache busting & aria-live
    assert "/static/style.css?v=1.2" in index_html
    assert "/static/app.js?v=1.2" in index_html
    assert 'id="turnCount" class="muted" aria-live="polite"' in index_html
    assert 'id="timeline" class="timeline" aria-live="polite"' in index_html

    # CSS polish
    assert "@media (max-width: 900px)" in style_css
    assert "@media (max-width: 1024px)" not in style_css
    assert ".main-grid > *" not in style_css
    assert ".two-col" not in style_css
    assert "#10B981" not in style_css
    assert "border-color: var(--emerald);" in style_css
    assert ":focus-visible" in style_css
    assert "outline: none" not in style_css
    assert "#domMetrics .badge" in style_css

    # JS model sync & branch_completed re-render
    assert "function syncTopbarModel()" in app_js
    assert 'els.providerSelect.addEventListener("change"' in app_js
    assert 'els.modelSelect.addEventListener("change"' in app_js
    assert "renderBranchTabs();\n      renderActiveBranch();" in app_js


def test_dom_metrics_array_formatting() -> None:
    import shutil
    import subprocess

    app_js_path = REPO_ROOT / "static" / "app.js"
    app_js = app_js_path.read_text(encoding="utf-8")

    assert "Array.isArray(v)" in app_js
    assert "String(v.length)" in app_js
    assert "JSON.stringify(v)" in app_js

    node = shutil.which("node")
    assert node is not None, "node is required to verify static/app.js DOM metric formatting"

    script = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const m = src.match(/const formatDomMetricValue = ([\s\S]*?\n        \});/);
if (!m) {
  throw new Error("formatDomMetricValue helper not found in static/app.js");
}
const formatDomMetricValue = eval("(" + m[1] + ")");
const sample = {
  clipped_elements: [],
  overlapping_elements: [{ id: "a" }, { id: "b" }],
  viewport: { w: 1280, h: 720 },
  overflow_x: false,
  scroll_width: 1280,
};
const rendered = Object.entries(sample).map(([k, v]) => `${k}: ${formatDomMetricValue(v)}`);
console.log(JSON.stringify(rendered));
"""
    proc = subprocess.run(
        [node, "-e", script, str(app_js_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    import json

    rendered = json.loads(proc.stdout.strip())
    assert "clipped_elements: 0" in rendered
    assert "clipped_elements: " not in rendered
    assert "overlapping_elements: 2" in rendered
    assert 'viewport: {"w":1280,"h":720}' in rendered
    assert "overflow_x: false" in rendered
    assert "scroll_width: 1280" in rendered
