"""Deterministic unit tests for PatchSight CLI, FastAPI API, SSE streaming, and static UI assets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from patchsight import cli, server
from patchsight.models import BranchResult, RepairReport, TokenUsage, TurnTrace

REPO_ROOT = Path(__file__).resolve().parents[1]
runner = CliRunner()


def _make_stub_report(*, run_id: str = "run-stub-001", verified: bool = True) -> RepairReport:
    usage = TokenUsage(
        prompt_tokens=120,
        cached_tokens=40,
        completion_tokens=30,
        total_tokens=150,
        cost_usd=0.00012,
    )
    branch = BranchResult(
        branch_id="branch-1",
        strategy="minimal_fix",
        verified=verified,
        patch_diff="--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-return 1\n+return 2\n" if verified else "",
        files_modified=["app.py"] if verified else [],
        turns=[
            TurnTrace(
                turn_index=1,
                model="nvidia/Nemotron-3.5-Super-VL",
                thought="Inspect failing test and fix return value.",
                usage=usage,
                latency_ms=42.0,
            )
        ],
        total_usage=usage,
        failure_reason=None if verified else "Tests failed after max turns",
    )
    return RepairReport(
        run_id=run_id,
        status="verified" if verified else "failed",
        verified=verified,
        winning_branch_id="branch-1" if verified else None,
        patch_diff=branch.patch_diff,
        summary="Fixed off-by-one return value." if verified else "Could not verify patch.",
        branches=[branch],
        total_usage=usage,
        total_duration_ms=250.0,
        provider="nebius",
        model="nvidia/Nemotron-3.5-Super-VL",
    )


class _StubAgent:
    def __init__(self, report: RepairReport, event_callback: Any = None) -> None:
        self._report = report
        self._event_callback = event_callback

    async def run(self, request: Any, **kwargs: Any) -> RepairReport:
        if self._event_callback is not None:
            self._event_callback(
                {
                    "type": "run_started",
                    "run_id": self._report.run_id,
                    "provider": self._report.provider,
                    "model": self._report.model,
                    "enable_branching": request.enable_branching,
                }
            )
            self._event_callback(
                {
                    "type": "branch_started",
                    "run_id": self._report.run_id,
                    "branch_id": "branch-1",
                    "strategy": "minimal_fix",
                }
            )
            self._event_callback(
                {
                    "type": "turn_completed",
                    "run_id": self._report.run_id,
                    "branch_id": "branch-1",
                    "turn": self._report.branches[0].turns[0].model_dump(mode="json"),
                }
            )
            self._event_callback(
                {
                    "type": "branch_completed",
                    "run_id": self._report.run_id,
                    "branch_id": "branch-1",
                    "verified": self._report.verified,
                    "files_modified": self._report.branches[0].files_modified,
                    "failure_reason": self._report.branches[0].failure_reason,
                    "usage": self._report.total_usage.model_dump(mode="json"),
                }
            )
            self._event_callback(
                {
                    "type": "run_completed",
                    "run_id": self._report.run_id,
                    "report": self._report.model_dump(mode="json"),
                }
            )
        return self._report


def test_cli_help() -> None:
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    assert "PatchSight" in result.stdout
    for cmd in ("fix", "doctor", "serve", "eval"):
        assert cmd in result.stdout


def test_cli_doctor_masks_secrets(monkeypatch: Any) -> None:
    sentinel = "nb-super-secret-value-123456"
    monkeypatch.setenv("NEBIUS_API_KEY", sentinel)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-secret-999")
    monkeypatch.setenv("COMPOSIO_API_KEY", "comp-secret-888")

    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 0
    assert sentinel not in result.stdout
    assert "tvly-secret-999" not in result.stdout
    assert "comp-secret-888" not in result.stdout
    assert "configured (masked)" in result.stdout


def test_cli_fix_exit_codes_and_json_out(tmp_path: Path, monkeypatch: Any) -> None:
    verified_report = _make_stub_report(run_id="cli-pass-1", verified=True)
    monkeypatch.setattr(cli, "_build_agent", lambda _settings: _StubAgent(verified_report))

    json_path = tmp_path / "out" / "report.json"
    ok_res = runner.invoke(
        cli.app,
        [
            "fix",
            str(tmp_path),
            "--test-cmd",
            "pytest -q",
            "--problem",
            "Fix return value",
            "--json-out",
            str(json_path),
        ],
    )
    assert ok_res.exit_code == 0
    assert json_path.exists()
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["run_id"] == "cli-pass-1"
    assert loaded["verified"] is True

    failed_report = _make_stub_report(run_id="cli-fail-1", verified=False)
    monkeypatch.setattr(cli, "_build_agent", lambda _settings: _StubAgent(failed_report))
    fail_res = runner.invoke(
        cli.app,
        [
            "fix",
            str(tmp_path),
            "--test-cmd",
            "pytest -q",
            "--problem",
            "Unfixable bug",
        ],
    )
    assert fail_res.exit_code == 1


def test_api_routes_and_runs_registry() -> None:
    server.app.state.runs.clear()
    original_factory = server.app.state.agent_factory
    stub_report = _make_stub_report(run_id="api-run-1", verified=True)
    server.app.state.agent_factory = lambda _settings, cb: _StubAgent(stub_report, cb)

    try:
        client = TestClient(server.app)

        home = client.get("/")
        assert home.status_code == 200
        assert "PatchSight" in home.text

        health = client.get("/api/health")
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "ok"
        assert hdata["version"] == "0.1.0"
        assert "sandbox_backend" in hdata
        assert "nebius_configured" in hdata

        demos = client.get("/api/demos")
        assert demos.status_code == 200
        assert len(demos.json()) == 3

        missing = client.get("/api/runs/does-not-exist")
        assert missing.status_code == 404

        req_payload = {
            "repo_path": ".",
            "test_command": "pytest -q",
            "problem_statement": "Fix failing assertion",
        }
        repair = client.post("/api/repair", json=req_payload)
        assert repair.status_code == 200
        assert repair.json()["run_id"] == "api-run-1"
        assert repair.json()["verified"] is True

        runs = client.get("/api/runs")
        assert runs.status_code == 200
        assert any(r["run_id"] == "api-run-1" for r in runs.json())

        fetched = client.get("/api/runs/api-run-1")
        assert fetched.status_code == 200
        assert fetched.json()["winning_branch_id"] == "branch-1"
    finally:
        server.app.state.agent_factory = original_factory


def test_api_repair_stream_sse_sequence() -> None:
    server.app.state.runs.clear()
    original_factory = server.app.state.agent_factory
    stub_report = _make_stub_report(run_id="sse-run-1", verified=True)
    server.app.state.agent_factory = lambda _settings, cb: _StubAgent(stub_report, cb)

    try:
        client = TestClient(server.app)
        req_payload = {
            "repo_path": ".",
            "test_command": "pytest -q",
            "problem_statement": "Stream test bug",
        }
        with client.stream("POST", "/api/repair/stream", json=req_payload) as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers.get("content-type", "")
            raw = "".join(resp.iter_text())

        events: list[dict[str, Any]] = []
        for frame in raw.split("\n\n"):
            for line in frame.splitlines():
                if line.startswith("data:"):
                    events.append(json.loads(line[5:].strip()))

        event_types = [e["type"] for e in events]
        assert "run_started" in event_types
        assert "branch_started" in event_types
        assert "turn_completed" in event_types
        assert "run_completed" in event_types
        assert event_types.index("run_started") < event_types.index("branch_started")
        assert event_types.index("branch_started") < event_types.index("turn_completed")
        assert event_types.index("turn_completed") < event_types.index("run_completed")
    finally:
        server.app.state.agent_factory = original_factory


def test_static_frontend_assets_sanity() -> None:
    index_html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    style_css = (REPO_ROOT / "static" / "style.css").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "/static/style.css?v=1.1" in index_html
    assert "/static/app.js?v=1.1" in index_html
    assert 'rel="icon" type="image/svg+xml"' in index_html
    assert "data:image/svg+xml" in index_html
    assert "#0a0a0a" in style_css.lower()
    assert "function escapeHtml(" in app_js
    assert "escapeHtml(" in app_js


def test_api_security_headers() -> None:
    client = TestClient(server.app)
    for path in ("/", "/api/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        assert resp.headers.get("referrer-policy") == "no-referrer"
        csp = resp.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp
        assert "img-src 'self' data:" in csp


def test_runs_lru_eviction() -> None:
    server.app.state.runs.clear()
    original_factory = server.app.state.agent_factory
    counter = 0

    def _factory(_settings: Any, cb: Any) -> _StubAgent:
        nonlocal counter
        counter += 1
        return _StubAgent(_make_stub_report(run_id=f"lru-{counter}", verified=True), cb)

    server.app.state.agent_factory = _factory
    try:
        client = TestClient(server.app)
        total = server.MAX_STORED_RUNS + 5
        for i in range(total):
            resp = client.post(
                "/api/repair",
                json={
                    "repo_path": ".",
                    "test_command": "pytest -q",
                    "problem_statement": f"Bug {i}",
                },
            )
            assert resp.status_code == 200

        assert len(server.app.state.runs) == server.MAX_STORED_RUNS
        assert "lru-1" not in server.app.state.runs
        assert f"lru-{total}" in server.app.state.runs
    finally:
        server.app.state.agent_factory = original_factory


def test_api_screenshot_path_validation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_img = tmp_path / "outside.png"
    outside_img.write_bytes(b"fake")
    bad_ext = repo / "notes.txt"
    bad_ext.write_text("not an image", encoding="utf-8")

    client = TestClient(server.app)

    for endpoint in ("/api/repair", "/api/repair/stream"):
        resp_escape = client.post(
            endpoint,
            json={
                "repo_path": str(repo),
                "test_command": "pytest -q",
                "problem_statement": "Path escape test",
                "screenshot_path": str(outside_img),
            },
        )
        assert resp_escape.status_code == 400

        resp_rel_escape = client.post(
            endpoint,
            json={
                "repo_path": str(repo),
                "test_command": "pytest -q",
                "problem_statement": "Relative escape test",
                "screenshot_path": "../outside.png",
            },
        )
        assert resp_rel_escape.status_code == 400

        resp_ext = client.post(
            endpoint,
            json={
                "repo_path": str(repo),
                "test_command": "pytest -q",
                "problem_statement": "Bad extension test",
                "screenshot_path": str(bad_ext),
            },
        )
        assert resp_ext.status_code == 400


def test_action_yml_has_no_direct_input_interpolation_in_run() -> None:
    action_text = (REPO_ROOT / "action.yml").read_text(encoding="utf-8")
    in_run_block = False
    run_indent = 0
    for lineno, line in enumerate(action_text.splitlines(), start=1):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if in_run_block:
            if stripped and indent <= run_indent:
                in_run_block = False
            else:
                assert "${{ inputs." not in line, f"Unsafe input interpolation at line {lineno}: {line}"
                assert "${{ github.action_path }}" not in line, f"Unsafe action_path interpolation at line {lineno}: {line}"
        if stripped.startswith("run: |"):
            in_run_block = True
            run_indent = indent
    assert "PATCH_DIFF_{uuid.uuid4().hex}" in action_text
    assert "patch_diff<<EOF" not in action_text
