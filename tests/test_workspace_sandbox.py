"""Unit tests for workspace isolation, sandboxing, visual diff, and Composio PR."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import threading
import time
import types
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from patchsight.agent import (
    PatchSightAgent,
    _resolve_sandbox_backend,
    _should_route_visual_to_host,
)
from patchsight.composio_pr import (
    ComposioNotConfiguredError,
    create_github_pr,
    format_pr_body,
)
from patchsight.config import Settings
from patchsight.models import RepairRequest
from patchsight.sandbox import (
    MAX_WORKSPACE_FILES,
    MAX_WORKSPACE_TOTAL_BYTES,
    DockerSandbox,
    HardenedSubprocessSandbox,
    NebiusMicroVMSandbox,
    SandboxSecurityError,
    SandboxUnavailableError,
    _extract_result_state,
    _is_allowed_executable,
    build_sanitized_env,
    collect_workspace_files,
    create_sandbox,
    normalize_posix_command,
    parse_safe_command,
)
from patchsight.visual import compute_visual_diff_score, validate_visual_target
from patchsight.workspace import (
    RepoWorkspace,
    WorkspaceEditError,
    WorkspaceSecurityError,
    WorktreeBranchManager,
)


def _init_git_repo(repo_dir: Path) -> None:
    """Create a minimal committed git repository for isolated branch tests."""
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "app.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a - b\n",
        encoding="utf-8",
    )
    (repo_dir / "utils.py").write_text(
        "VALUE = 1\n"
        "def dup():\n"
        "    return 1\n"
        "def dup2():\n"
        "    return 1\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@patchsight.local"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "PatchSight Test"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "-A"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial commit"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
    )


def test_path_traversal_and_git_write_blocked(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_git_repo(repo)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")

    ws = RepoWorkspace(repo)

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe("../outside.txt")

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe(str(outside))

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe(".git/config", for_write=True)

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe(".git/config", for_write=False)

    assert ws.resolve_safe(".git/config", for_write=False, allow_git_read=True).name == "config"

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe(r"\\evil-server\share\file.txt")

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe("app.py:hidden_stream")

    with pytest.raises(WorkspaceSecurityError):
        ws.resolve_safe("C:relative.py")


def test_search_read_edit_and_git_diff(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_git_repo(repo)
    ws = RepoWorkspace(repo)

    matches = ws.search_code(r"return a - b", glob="*.py")
    assert len(matches) == 1
    assert matches[0]["file"] == "app.py"
    assert matches[0]["line"] == 2

    sliced = ws.read_file("app.py", start_line=1, end_line=2)
    assert "# app.py (lines 1-2 of 2)" in sliced
    assert "1 | def add(a: int, b: int) -> int:" in sliced
    assert "2 |     return a - b" in sliced

    # Ambiguous edit must fail explicitly
    with pytest.raises(WorkspaceEditError):
        ws.edit_file("utils.py", "return 1", "return 2")

    # Non-existent snippet must fail explicitly
    with pytest.raises(WorkspaceEditError):
        ws.edit_file("app.py", "does_not_exist", "replacement")

    result = ws.edit_file("app.py", "return a - b", "return a + b")
    assert result["replacements"] == 1
    assert "-    return a - b" in str(result["diff"])
    assert "+    return a + b" in str(result["diff"])

    diff = ws.git_diff()
    assert "-    return a - b" in diff
    assert "+    return a + b" in diff
    assert "app.py" in ws.modified_files()


def test_worktree_branch_manager_parallel_isolation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_git_repo(repo)
    mgr = WorktreeBranchManager(repo)

    branch_a = mgr.create_branch("branch-a")
    branch_b = mgr.create_branch("branch-b")
    try:
        RepoWorkspace(branch_a).edit_file("app.py", "return a - b", "return a + b")
        RepoWorkspace(branch_b).edit_file("app.py", "return a - b", "return a * b")

        # Base repo remains completely untouched
        assert "return a - b" in (repo / "app.py").read_text(encoding="utf-8")

        diff_a = mgr.get_branch_diff("branch-a")
        assert "+    return a + b" in diff_a

        # Cleanly rollback losing branch
        mgr.cleanup_branch("branch-b")
        assert not branch_b.exists()

        # Apply winning branch patch cleanly to base
        assert mgr.apply_patch_to_base(diff_a) is True
        assert "return a + b" in (repo / "app.py").read_text(encoding="utf-8")
    finally:
        mgr.cleanup_all()


def test_worktree_branch_manager_non_git_fallback(tmp_path: Path) -> None:
    repo = tmp_path / "plain_dir"
    repo.mkdir()
    (repo / "hello.py").write_text("x = 1\n", encoding="utf-8")

    mgr = WorktreeBranchManager(repo)
    branch = mgr.create_branch("fallback")
    try:
        RepoWorkspace(branch).edit_file("hello.py", "x = 1", "x = 42")
        diff = mgr.get_branch_diff("fallback")
        assert "-x = 1" in diff
        assert "+x = 42" in diff
        assert "x = 1" in (repo / "hello.py").read_text(encoding="utf-8")
    finally:
        mgr.cleanup_all()
    assert not branch.exists()


def test_overlay_dirty_files_handles_spaces(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_git_repo(repo)
    spaced = repo / "dir with spaces" / "my file.py"
    spaced.parent.mkdir(parents=True, exist_ok=True)
    spaced.write_text("answer = 42\n", encoding="utf-8")

    mgr = WorktreeBranchManager(repo)
    branch = mgr.create_branch("spaced")
    try:
        copied = branch / "dir with spaces" / "my file.py"
        assert copied.is_file()
        assert copied.read_text(encoding="utf-8") == "answer = 42\n"
    finally:
        mgr.cleanup_all()
    assert not branch.exists()


@pytest.mark.parametrize(
    "bad_cmd",
    [
        "pytest; whoami",
        "python -c 'print(1)' && calc",
        "pytest || echo hacked",
        "python -c 'print(1)' | cat",
        "python $(whoami)",
        "rm -rf /",
        "powershell -Command Get-Date",
        "pytest > out.txt",
    ],
)
def test_parse_safe_command_rejects_injection(bad_cmd: str) -> None:
    with pytest.raises(SandboxSecurityError):
        parse_safe_command(bad_cmd)


def test_build_sanitized_env_strips_secrets() -> None:
    dirty = {
        "PATH": "/usr/bin",
        "NEBIUS_API_KEY": "secret-nebius",
        "CONTREE_TOKEN": "secret-contree-token",
        "CONTREE_URL": "https://api.tokenfactory.nebius.com/sandboxes",
        "OPENAI_API_KEY": "secret-openai",
        "GITHUB_TOKEN": "ghp_secret",
        "AWS_SECRET_ACCESS_KEY": "aws_secret",
        "TAVILY_API_KEY": "tvly_secret",
        "COMPOSIO_API_KEY": "comp_secret",
        "MY_CUSTOM_PASSWORD": "pw",
        "SAFE_VAR": "ok",
        "RANDOM_HOST_VAR": "drop_me",
    }
    clean = build_sanitized_env(dirty, extra_env={"EXTRA_OK": "yes", "EXTRA_TOKEN": "nope", "CONTREE_API": "nope"})
    assert clean["PATH"] == "/usr/bin"
    assert clean["PYTHONDONTWRITEBYTECODE"] == "1"
    assert clean["EXTRA_OK"] == "yes"
    assert "SAFE_VAR" not in clean
    assert "RANDOM_HOST_VAR" not in clean
    for leaked in (
        "NEBIUS_API_KEY",
        "CONTREE_TOKEN",
        "CONTREE_URL",
        "CONTREE_API",
        "OPENAI_API_KEY",
        "GITHUB_TOKEN",
        "AWS_SECRET_ACCESS_KEY",
        "TAVILY_API_KEY",
        "COMPOSIO_API_KEY",
        "MY_CUSTOM_PASSWORD",
        "EXTRA_TOKEN",
    ):
        assert leaked not in clean


def test_is_allowed_executable_rejects_arbitrary_scripts_dir(tmp_path: Path) -> None:
    fake_exe = tmp_path / "scripts" / "python3.99"
    fake_exe.parent.mkdir(parents=True, exist_ok=True)
    fake_exe.write_text("", encoding="utf-8")
    assert _is_allowed_executable(str(fake_exe)) is False
    assert _is_allowed_executable(sys.executable) is True


@pytest.mark.asyncio
async def test_hardened_subprocess_sandbox_strips_env_and_handles_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEBIUS_API_KEY", "should-not-leak-123")
    sandbox = HardenedSubprocessSandbox()

    res_ok = await sandbox.run(
        tmp_path,
        [sys.executable, "-c", "import os; print(repr(os.environ.get('NEBIUS_API_KEY')))"],
        timeout_sec=10,
    )
    assert res_ok.passed is True
    assert res_ok.exit_code == 0
    assert res_ok.timed_out is False
    assert res_ok.stdout.strip() == "None"
    assert "should-not-leak-123" not in res_ok.stdout

    res_fail = await sandbox.run(
        tmp_path,
        [sys.executable, "-c", "import sys; sys.exit(3)"],
        timeout_sec=10,
    )
    assert res_fail.passed is False
    assert res_fail.exit_code == 3
    assert res_fail.timed_out is False


@pytest.mark.asyncio
async def test_hardened_subprocess_sandbox_timeout(tmp_path: Path) -> None:
    sandbox = HardenedSubprocessSandbox()
    res = await sandbox.run(
        tmp_path,
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_sec=1,
    )
    assert res.passed is False
    assert res.timed_out is True


def test_docker_and_nebius_argv_and_auto_fallback(tmp_path: Path) -> None:
    docker = DockerSandbox(image="python:3.11-slim")
    argv = docker.build_docker_argv(tmp_path, ["pytest", "-q"])
    assert "--network=none" in argv
    assert "--cap-drop=ALL" in argv
    assert "--security-opt=no-new-privileges" in argv
    assert "--pids-limit=128" in argv
    assert "--read-only" in argv
    assert "--memory=512m" in argv
    assert "--cpus=1" in argv
    assert argv[-2:] == ["pytest", "-q"]

    nebius = NebiusMicroVMSandbox(api_key="", project_id="")
    assert nebius.is_available() is False
    cfg = nebius.build_session_config(tmp_path, ["pytest", "-q"], timeout_sec=15)
    assert cfg["command"] == ["pytest", "-q"]
    assert cfg["network_disabled"] is True

    with (
        patch.object(NebiusMicroVMSandbox, "is_available", return_value=False),
        patch.object(DockerSandbox, "is_available", return_value=False),
    ):
        chosen = create_sandbox("auto")
        assert isinstance(chosen, HardenedSubprocessSandbox)


@pytest.mark.asyncio
async def test_nebius_unavailable_raises_clear_error(tmp_path: Path) -> None:
    nebius = NebiusMicroVMSandbox(api_key="", project_id="")
    with pytest.raises(SandboxUnavailableError):
        await nebius.run(tmp_path, ["pytest", "-q"])


def test_nebius_is_available_with_settings() -> None:
    settings = Settings(
        _env_file=None,
        nebius_api_key="test-key",
        nebius_ai_project="project-123",
        contree_url="https://api.tokenfactory.nebius.com/sandboxes",
    )
    with patch("importlib.util.find_spec", return_value=object()):
        sb = create_sandbox("auto", settings=settings)
        assert isinstance(sb, NebiusMicroVMSandbox)
        assert sb.is_available() is True
        assert sb.contree_url == "https://api.tokenfactory.nebius.com/sandboxes"
        assert sb.python_image == "python:3.12-slim"
        assert sb.node_image == "node:20-slim"

    missing_url = NebiusMicroVMSandbox(api_key="k", project_id="p", contree_url="")
    with patch("importlib.util.find_spec", return_value=object()):
        assert missing_url.is_available() is False


def test_normalize_posix_command_windows_tokens() -> None:
    assert normalize_posix_command([r"C:\Python312\python.exe", "-m", "pytest", r"tests\test_a.py"]) == [
        "python3",
        "-m",
        "pytest",
        "tests/test_a.py",
    ]
    assert normalize_posix_command([r".venv\Scripts\pytest.exe", "-q", r"tests\sub\test_b.py"]) == [
        "pytest",
        "-q",
        "tests/sub/test_b.py",
    ]
    assert normalize_posix_command(["node.exe", "--test", r"test\rate.test.js"]) == [
        "node",
        "--test",
        "test/rate.test.js",
    ]
    # Inline -c code must not mangle escape sequences
    assert normalize_posix_command(["python", "-c", r"print('a\nb')"]) == [
        "python3",
        "-c",
        r"print('a\nb')",
    ]
    # --flag=dir\file.py values are normalized, while inline code flags are preserved
    assert normalize_posix_command(
        ["pytest", r"--junitxml=reports\out.xml", r"--rootdir=src\pkg"]
    ) == [
        "pytest",
        "--junitxml=reports/out.xml",
        "--rootdir=src/pkg",
    ]
    assert normalize_posix_command(["node", r"--eval=console.log('a\nb')"]) == [
        "node",
        r"--eval=console.log('a\nb')",
    ]


def test_extract_result_state_rejects_bool_exit_code() -> None:
    class _BoolState:
        exit_code = True
        timed_out = False

    class _BoolResult:
        state = _BoolState()

    assert _extract_result_state(_BoolResult()) == (-1, False)

    class _FallbackBoolResult:
        state = None
        exit_code = False
        timed_out = False

    assert _extract_result_state(_FallbackBoolResult()) == (-1, False)


def test_collect_workspace_files_security_filters(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "app.py").write_text("print('ok')\n", encoding="utf-8", newline="\n")
    (ws / "src").mkdir()
    (ws / "src" / "util.py").write_text("x = 1\n", encoding="utf-8")

    # Excluded dirs & secret env files
    (ws / ".git").mkdir()
    (ws / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (ws / "__pycache__").mkdir()
    (ws / "__pycache__" / "app.cpython-312.pyc").write_bytes(b"\x00pyc")
    (ws / "node_modules").mkdir()
    (ws / "node_modules" / "pkg.js").write_text("module.exports = {}\n", encoding="utf-8")
    (ws / ".venv").mkdir()
    (ws / ".venv" / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")
    (ws / ".env").write_text("NEBIUS_API_KEY=secret\n", encoding="utf-8")
    (ws / ".env.local").write_text("CONTREE_TOKEN=secret\n", encoding="utf-8")

    # Binary & oversized files
    (ws / "image.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
    (ws / "huge.txt").write_bytes(b"a" * (2 * 1024 * 1024 + 10))

    # Symlink escaping workspace (best-effort on Windows if privilege allows)
    outside = tmp_path / "outside_secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    try:
        (ws / "escape_link.txt").symlink_to(outside)
    except OSError:
        pass

    files = collect_workspace_files(ws)
    assert set(files.keys()) == {"/workspace/app.py", "/workspace/src/util.py"}
    assert files["/workspace/app.py"] == b"print('ok')\n"


class _FakeStream:
    def __init__(self, text: str) -> None:
        self._text = text

    def as_text(self) -> str:
        return self._text


class _FakeState:
    def __init__(self, exit_code: int, timed_out: object = False) -> None:
        self.exit_code = exit_code
        self.timed_out = timed_out


class _FakeInstanceResult:
    def __init__(self, exit_code: int, stdout: str = "", stderr: str = "", timed_out: object = False) -> None:
        self.state = _FakeState(exit_code=exit_code, timed_out=timed_out)
        self.stdout = _FakeStream(stdout)
        self.stderr = _FakeStream(stderr)


@pytest.mark.asyncio
async def test_nebius_contree_mocked_python_snapshot_and_node(tmp_path: Path) -> None:
    (tmp_path / "test_sample.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    (tmp_path / "app.test.js").write_text("console.log('ok');\n", encoding="utf-8")

    imported_images: list[str] = []
    session_calls: list[dict[str, object]] = []

    class _FakeContreeSession:
        def __init__(self, image: str) -> None:
            self.image_uuid = image

        def run(self, command: str, **kwargs: object) -> _FakeInstanceResult:
            session_calls.append({"image": self.image_uuid, "command": command, **kwargs})
            if command == "python3" and kwargs.get("args") == ("-m", "pip", "install", "-q", "--no-cache-dir", "pytest"):
                self.image_uuid = "snap-python-pytest-001"
                return _FakeInstanceResult(exit_code=0, stdout="", timed_out=Ellipsis)
            if command == "pytest":
                return _FakeInstanceResult(exit_code=0, stdout="1 passed in 0.02s\n", timed_out=Ellipsis)
            if command == "node":
                return _FakeInstanceResult(exit_code=0, stdout="# pass 1\n", timed_out=False)
            return _FakeInstanceResult(exit_code=1, stderr="unexpected command")

    fake_mod = types.ModuleType("contree_sdk")
    fake_mod.ContreeSession = _FakeContreeSession  # type: ignore[attr-defined]

    def _fake_sync_import_image(source: str, **kwargs: object) -> str:
        imported_images.append(source)
        return f"img-uuid-{source}"

    @contextmanager
    def _fake_create_sync_sandbox_session(**kwargs: object):
        yield _FakeContreeSession(str(kwargs["image"]))

    fake_mod.sync_import_image = _fake_sync_import_image  # type: ignore[attr-defined]
    fake_mod.create_sync_sandbox_session = _fake_create_sync_sandbox_session  # type: ignore[attr-defined]

    sandbox = NebiusMicroVMSandbox(
        api_key="test-key",
        project_id="proj-1",
        contree_url="https://api.tokenfactory.nebius.com/sandboxes",
    )

    with patch.dict(sys.modules, {"contree_sdk": fake_mod}), patch("importlib.util.find_spec", return_value=object()):
        # First Python pytest run: imports python:3.12-slim, warms up pytest snapshot, runs offline
        res1 = await sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=30)
        assert res1.passed is True
        assert res1.backend == "nebius_microvm"
        assert res1.timed_out is False
        assert "1 passed" in res1.stdout
        assert imported_images == ["python:3.12-slim"]

        # Second Python pytest run: reuses cached python_pytest snapshot (NO extra import or pip warmup!)
        res2 = await sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=30)
        assert res2.passed is True
        assert imported_images == ["python:3.12-slim"]

        # Node run: imports node:20-slim, NO pip warmup, runs offline
        res_node = await sandbox.run(tmp_path, ["node", "--test"], timeout_sec=30)
        assert res_node.passed is True
        assert res_node.backend == "nebius_microvm"
        assert "# pass 1" in res_node.stdout
        assert imported_images == ["python:3.12-slim", "node:20-slim"]

    # Verify call sequence & isolation flags
    assert len(session_calls) == 4
    # 0: pip warmup (network_enabled=True, disposable=False)
    assert session_calls[0]["network_enabled"] is True
    assert session_calls[0]["disposable"] is False
    # 1: first pytest run (snapshot reused, network_enabled=False, disposable=True, cwd=/workspace)
    assert session_calls[1]["image"] == "snap-python-pytest-001"
    assert session_calls[1]["network_enabled"] is False
    assert session_calls[1]["disposable"] is True
    assert session_calls[1]["cwd"] == "/workspace"
    assert "/workspace/test_sample.py" in session_calls[1]["files"]  # type: ignore[operator]
    # 2: second pytest run (reused same snapshot)
    assert session_calls[2]["image"] == "snap-python-pytest-001"
    assert session_calls[2]["network_enabled"] is False
    assert session_calls[2]["disposable"] is True
    # 3: node run (node:20-slim, network_enabled=False, disposable=True)
    assert session_calls[3]["image"] == "img-uuid-node:20-slim"
    assert session_calls[3]["network_enabled"] is False
    assert session_calls[3]["disposable"] is True

    await sandbox.aclose()
    assert sandbox._image_cache == {}


def test_visual_ui_host_routing_detection() -> None:
    visual_req = RepairRequest(
        repo_path="./examples/pricing_card_overflow",
        test_command="pytest -q tests/test_layout.py",
        problem_statement="Button clips at 1280x720",
        preview_url="http://127.0.0.1:4173",
        visual_spec="No horizontal overflow",
        enable_vision=True,
    )
    assert _should_route_visual_to_host(visual_req) is True

    playwright_cmd_req = RepairRequest(
        repo_path="./examples/pricing_card_overflow",
        test_command="pytest -q tests/test_layout.py",
        problem_statement="Layout bug",
        enable_vision=False,
    )
    assert _should_route_visual_to_host(playwright_cmd_req) is True

    backend_req = RepairRequest(
        repo_path="./examples/python_billing_bug",
        test_command="pytest -q",
        problem_statement="Tax bug",
        enable_vision=False,
    )
    assert _should_route_visual_to_host(backend_req) is False


def test_visual_target_validation_blocks_ssrf_and_lfi(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    ok_file = allowed / "index.html"
    ok_file.write_text("<h1>hi</h1>", encoding="utf-8")
    outside_file = tmp_path / "secret.html"
    outside_file.write_text("secret", encoding="utf-8")

    # Blocked targets
    with pytest.raises(ValueError):
        validate_visual_target("file:///etc/passwd", allowed_root=allowed)
    with pytest.raises(ValueError):
        validate_visual_target(outside_file.resolve().as_uri(), allowed_root=allowed)
    with pytest.raises(ValueError):
        validate_visual_target(ok_file.resolve().as_uri(), allowed_root=None)
    with pytest.raises(ValueError):
        validate_visual_target("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(ValueError):
        validate_visual_target("http://10.0.0.1/admin")
    with pytest.raises(ValueError):
        validate_visual_target("http://192.168.1.1/")
    with pytest.raises(ValueError):
        validate_visual_target("http://127.0.0.1:8080/", allow_localhost=False)
    with pytest.raises(ValueError):
        validate_visual_target("<html><body>hi</body></html>", allow_raw_html=False)

    # Allowed targets
    url, tmp_html = validate_visual_target("http://localhost:3000", allow_localhost=True)
    assert url == "http://localhost:3000" and tmp_html is None
    file_url, tmp_html2 = validate_visual_target(ok_file.resolve().as_uri(), allowed_root=allowed)
    assert file_url == ok_file.resolve().as_uri() and tmp_html2 is None


def test_visual_diff_score_and_composio_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    import base64

    red_png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
    )
    blue_png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYPgPAAEDAQAIicLsAAAAAElFTkSuQmCC"
    )
    assert compute_visual_diff_score(red_png, red_png) == 0.0
    assert compute_visual_diff_score(red_png, blue_png) > 0.0

    body = format_pr_body(
        root_cause_summary="Off-by-one bug in loop.",
        patch_diff="-a\n+b",
        telemetry={"cost_usd": 0.01, "turns": 3},
    )
    assert "## Root Cause Summary" in body
    assert "Off-by-one bug in loop." in body
    assert "**cost_usd:** 0.01" in body

    monkeypatch.delenv("COMPOSIO_API_KEY", raising=False)
    with pytest.raises(ComposioNotConfiguredError):
        asyncio.run(
            create_github_pr(
                owner="octocat",
                repo="hello",
                title="Fix bug",
                head="fix/bug",
                base="main",
                patch_diff="-a\n+b",
                root_cause_summary="Fixed.",
            )
        )


def test_collect_workspace_files_excludes_keys_credentials_and_uppercase_names(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "main.py").write_text("print('hi')\n", encoding="utf-8")

    # Uppercase excluded directory & env file
    (ws / ".GIT").mkdir()
    (ws / ".GIT" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (ws / "NODE_MODULES").mkdir()
    (ws / "NODE_MODULES" / "x.js").write_text("x\n", encoding="utf-8")
    (ws / ".ENV").write_text("SECRET=1\n", encoding="utf-8")
    (ws / ".ENV.PROD").write_text("SECRET=2\n", encoding="utf-8")

    # Private keys & credential files
    secret_files = [
        "id_rsa",
        "id_rsa.pub",
        "id_ed25519",
        "id_ed25519.pub",
        "id_ecdsa",
        "id_dsa",
        "cert.pem",
        "SERVER.PEM",
        "secret.key",
        "store.p12",
        "store.pfx",
        "trust.jks",
        "vault.kdbx",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "credentials.json",
        "CREDENTIALS.JSON",
        "service_account.json",
    ]
    for fname in secret_files:
        (ws / fname).write_text("sensitive-data\n", encoding="utf-8")

    files = collect_workspace_files(ws)
    assert set(files.keys()) == {"/workspace/main.py"}


def test_collect_workspace_files_blocks_junction_and_resolve_escape(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "safe.py").write_text("ok = True\n", encoding="utf-8")
    escaped_file = ws / "junction_file.txt"
    escaped_file.write_text("looks-local", encoding="utf-8")
    escaped_dir = ws / "junction_dir"
    escaped_dir.mkdir()
    (escaped_dir / "nested.txt").write_text("secret", encoding="utf-8")

    outside = tmp_path / "outside_target"
    outside.mkdir()
    outside_file = outside / "stolen.txt"
    outside_file.write_text("stolen", encoding="utf-8")

    orig_resolve = Path.resolve

    def _mock_resolve(self: Path, strict: bool = False) -> Path:
        if self.name == "junction_file.txt":
            return orig_resolve(outside_file, strict=False)
        if self.name == "junction_dir":
            return orig_resolve(outside, strict=False)
        return orig_resolve(self, strict=strict)

    with patch.object(Path, "resolve", _mock_resolve):
        files = collect_workspace_files(ws)

    assert set(files.keys()) == {"/workspace/safe.py"}


def test_collect_workspace_files_enforces_aggregate_caps(tmp_path: Path) -> None:
    assert MAX_WORKSPACE_FILES == 500
    assert MAX_WORKSPACE_TOTAL_BYTES == 20 * 1024 * 1024

    ws = tmp_path / "ws"
    ws.mkdir()
    for i in range(10):
        (ws / f"f{i:02d}.py").write_text("x" * 100, encoding="utf-8")

    capped_count = collect_workspace_files(ws, max_files=3)
    assert len(capped_count) == 3

    capped_bytes = collect_workspace_files(ws, max_total_bytes=250)
    assert len(capped_bytes) == 2
    assert sum(len(v) for v in capped_bytes.values()) <= 250


@pytest.mark.asyncio
async def test_nebius_timeout_and_sdk_error_normalization(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    sandbox = NebiusMicroVMSandbox(
        api_key="k",
        project_id="p",
        contree_url="https://api.tokenfactory.nebius.com/sandboxes",
    )

    # 1. asyncio.TimeoutError from run() -> SandboxResult(timed_out=True)
    async def _raise_timeout(*args: object, **kwargs: object) -> object:
        # Close coroutine passed to wait_for to avoid unawaited coroutine warning
        if args and asyncio.iscoroutine(args[0]):
            args[0].close()
        raise asyncio.TimeoutError()

    with (
        patch.object(sandbox, "is_available", return_value=True),
        patch("patchsight.sandbox.asyncio.wait_for", side_effect=_raise_timeout),
    ):
        res = await sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=12)
        assert res.passed is False
        assert res.exit_code == -1
        assert res.timed_out is True
        assert res.backend == "nebius_microvm"
        assert "timed out after 12s" in res.stderr

    # 2. Raw SDK exception inside _exec_remote -> SandboxUnavailableError
    fake_mod = types.ModuleType("contree_sdk")

    def _boom_import(source: str, **kwargs: object) -> str:
        raise RuntimeError("502 Bad Gateway")

    fake_mod.sync_import_image = _boom_import  # type: ignore[attr-defined]
    fake_mod.create_sync_sandbox_session = MagicMock()  # type: ignore[attr-defined]

    with (
        patch.dict(sys.modules, {"contree_sdk": fake_mod}),
        patch("importlib.util.find_spec", return_value=object()),
    ):
        with pytest.raises(SandboxUnavailableError, match="Nebius ConTree execution failed"):
            await sandbox.run(tmp_path, ["python", "-c", "print(1)"], timeout_sec=10)

    # 3. TimeoutError inside _exec_remote -> SandboxResult(timed_out=True)
    def _timeout_import(source: str, **kwargs: object) -> str:
        raise TimeoutError("read timed out")

    fake_mod.sync_import_image = _timeout_import  # type: ignore[attr-defined]
    with (
        patch.dict(sys.modules, {"contree_sdk": fake_mod}),
        patch("importlib.util.find_spec", return_value=object()),
    ):
        res_to = await sandbox.run(tmp_path, ["python", "-c", "print(1)"], timeout_sec=10)
        assert res_to.passed is False
        assert res_to.timed_out is True
        assert res_to.exit_code == -1


@pytest.mark.asyncio
async def test_nebius_failed_warmup_never_caches_broken_snapshot(tmp_path: Path) -> None:
    (tmp_path / "test_a.py").write_text("def test_x(): assert True\n", encoding="utf-8")

    # Case A: warmup returns image_uuid = None
    class _EmptyUuidSession:
        def __init__(self, image: str) -> None:
            self.image_uuid: str | None = None

        def run(self, command: str, **kwargs: object) -> _FakeInstanceResult:
            return _FakeInstanceResult(exit_code=0, stdout="")

    fake_mod = types.ModuleType("contree_sdk")
    fake_mod.ContreeSession = _EmptyUuidSession  # type: ignore[attr-defined]
    fake_mod.sync_import_image = lambda source, **kwargs: f"base-{source}"  # type: ignore[attr-defined]

    @contextmanager
    def _create_empty(**kwargs: object):
        yield _EmptyUuidSession(str(kwargs["image"]))

    fake_mod.create_sync_sandbox_session = _create_empty  # type: ignore[attr-defined]

    sandbox = NebiusMicroVMSandbox(
        api_key="k",
        project_id="p",
        contree_url="https://api.tokenfactory.nebius.com/sandboxes",
    )
    with (
        patch.dict(sys.modules, {"contree_sdk": fake_mod}),
        patch("importlib.util.find_spec", return_value=object()),
    ):
        with pytest.raises(SandboxUnavailableError, match="image_uuid"):
            await sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=15)
    assert "python_pytest" not in sandbox._image_cache

    # Case B: warmup returns non-zero exit code
    class _FailWarmupSession:
        def __init__(self, image: str) -> None:
            self.image_uuid = "snap-broken"

        def run(self, command: str, **kwargs: object) -> _FakeInstanceResult:
            return _FakeInstanceResult(exit_code=1, stderr="pip failed")

    @contextmanager
    def _create_fail(**kwargs: object):
        yield _FailWarmupSession(str(kwargs["image"]))

    fake_mod.ContreeSession = _FailWarmupSession  # type: ignore[attr-defined]
    fake_mod.create_sync_sandbox_session = _create_fail  # type: ignore[attr-defined]

    with (
        patch.dict(sys.modules, {"contree_sdk": fake_mod}),
        patch("importlib.util.find_spec", return_value=object()),
    ):
        with pytest.raises(SandboxUnavailableError, match="Failed to bootstrap pytest"):
            await sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=15)
    assert "python_pytest" not in sandbox._image_cache


@pytest.mark.asyncio
async def test_nebius_concurrent_runs_single_threadsafe_warmup(tmp_path: Path) -> None:
    (tmp_path / "test_a.py").write_text("def test_x(): assert True\n", encoding="utf-8")

    import_count = 0
    warmup_count = 0
    counter_lock = threading.Lock()

    class _ConcurrentSession:
        def __init__(self, image: str) -> None:
            self.image_uuid = image

        def run(self, command: str, **kwargs: object) -> _FakeInstanceResult:
            nonlocal warmup_count
            if command == "python3" and kwargs.get("args") == ("-m", "pip", "install", "-q", "--no-cache-dir", "pytest"):
                time.sleep(0.05)
                with counter_lock:
                    warmup_count += 1
                self.image_uuid = "snap-pytest-shared"
                return _FakeInstanceResult(exit_code=0, stdout="")
            return _FakeInstanceResult(exit_code=0, stdout="1 passed\n")

    fake_mod = types.ModuleType("contree_sdk")
    fake_mod.ContreeSession = _ConcurrentSession  # type: ignore[attr-defined]

    def _import_once(source: str, **kwargs: object) -> str:
        nonlocal import_count
        time.sleep(0.03)
        with counter_lock:
            import_count += 1
        return f"base-{source}"

    @contextmanager
    def _create_sess(**kwargs: object):
        yield _ConcurrentSession(str(kwargs["image"]))

    fake_mod.sync_import_image = _import_once  # type: ignore[attr-defined]
    fake_mod.create_sync_sandbox_session = _create_sess  # type: ignore[attr-defined]

    sandbox = NebiusMicroVMSandbox(
        api_key="k",
        project_id="p",
        contree_url="https://api.tokenfactory.nebius.com/sandboxes",
    )

    with (
        patch.dict(sys.modules, {"contree_sdk": fake_mod}),
        patch("importlib.util.find_spec", return_value=object()),
    ):
        r1, r2 = await asyncio.gather(
            sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=15),
            sandbox.run(tmp_path, ["pytest", "-q"], timeout_sec=15),
        )

    assert r1.passed is True and r2.passed is True
    assert import_count == 1
    assert warmup_count == 1


def test_sandbox_backend_precedence_and_pydantic_validation() -> None:
    # Invalid sandbox_backend rejected by Pydantic Literal (HTTP 422 in FastAPI)
    with pytest.raises(ValidationError):
        RepairRequest(
            repo_path=".",
            test_command="pytest -q",
            problem_statement="fix",
            sandbox_backend="bogus",  # type: ignore[arg-type]
        )

    # Operator-pinned settings cannot be downgraded by request
    assert _resolve_sandbox_backend("nebius_microvm", "auto") == "nebius_microvm"
    assert _resolve_sandbox_backend("nebius_microvm", "subprocess") == "nebius_microvm"
    assert _resolve_sandbox_backend("docker", "subprocess") == "docker"
    assert _resolve_sandbox_backend("nebius_microvm", "nebius_microvm") == "nebius_microvm"

    # When operator leaves settings="auto", request choice is honored
    assert _resolve_sandbox_backend("auto", "auto") == "auto"
    assert _resolve_sandbox_backend("auto", "nebius_microvm") == "nebius_microvm"
    assert _resolve_sandbox_backend("auto", "subprocess") == "subprocess"


@pytest.mark.asyncio
async def test_agent_operator_pin_not_overridden_on_visual_task(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_git_repo(repo)

    settings = Settings(
        _env_file=None,
        sandbox_backend="nebius_microvm",
        nebius_api_key="k",
        nebius_ai_project="p",
    )
    fake_sandbox = MagicMock(spec=NebiusMicroVMSandbox)
    fake_sandbox.name = "nebius_microvm"
    fake_sandbox.aclose = AsyncMock()

    fake_client = MagicMock()
    fake_client.aclose = AsyncMock()

    seen_backend: list[str] = []

    def _fake_create_sandbox(preferred: str, *, settings: Settings | None = None) -> object:
        seen_backend.append(preferred)
        return fake_sandbox

    agent = PatchSightAgent(settings=settings, llm_client=fake_client)
    req = RepairRequest(
        repo_path=str(repo),
        test_command="pytest -q tests/test_layout.py",
        problem_statement="Button clips",
        visual_spec="No overflow",
        enable_vision=True,
        enable_branching=False,
        sandbox_backend="subprocess",
    )

    with (
        patch("patchsight.agent.create_sandbox", side_effect=_fake_create_sandbox),
        patch.object(agent, "_run_branch", side_effect=RuntimeError("stop-early")),
    ):
        with pytest.raises(RuntimeError, match="stop-early"):
            await agent.run(req)

    assert seen_backend == ["nebius_microvm"]
    fake_sandbox.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_agent_finally_cleans_up_when_init_or_cleanup_raises(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_git_repo(repo)
    settings = Settings(_env_file=None, nebius_api_key="k", tavily_api_key="t")

    # Case 1: WorktreeBranchManager init raises -> sandbox, client, tavily still closed
    mock_client = MagicMock()
    mock_client.aclose = AsyncMock()
    mock_sandbox = MagicMock()
    mock_sandbox.name = "subprocess"
    mock_sandbox.aclose = AsyncMock()
    mock_tavily = MagicMock()
    mock_tavily.aclose = AsyncMock()

    agent = PatchSightAgent(settings=settings)
    req = RepairRequest(
        repo_path=str(repo),
        test_command="pytest -q",
        problem_statement="fix bug",
        enable_tavily=True,
        enable_vision=False,
    )

    with (
        patch("patchsight.agent.LLMClient", return_value=mock_client),
        patch("patchsight.agent.create_sandbox", return_value=mock_sandbox),
        patch("patchsight.agent.AsyncTavilySearch", return_value=mock_tavily),
        patch("patchsight.agent.WorktreeBranchManager", side_effect=RuntimeError("worktree-init-boom")),
    ):
        with pytest.raises(RuntimeError, match="worktree-init-boom"):
            await agent.run(req)

    mock_sandbox.aclose.assert_awaited_once()
    mock_client.aclose.assert_awaited_once()
    mock_tavily.aclose.assert_awaited_once()

    # Case 2: branch_mgr.cleanup_all() and sandbox.aclose() raise -> client & tavily STILL closed
    mock_client2 = MagicMock()
    mock_client2.aclose = AsyncMock()
    mock_sandbox2 = MagicMock()
    mock_sandbox2.name = "subprocess"
    mock_sandbox2.aclose = AsyncMock(side_effect=RuntimeError("sandbox-close-boom"))
    mock_tavily2 = MagicMock()
    mock_tavily2.aclose = AsyncMock()
    mock_branch_mgr = MagicMock()
    mock_branch_mgr.create_branch.side_effect = RuntimeError("branch-run-boom")
    mock_branch_mgr.cleanup_all.side_effect = RuntimeError("cleanup-boom")

    with (
        patch("patchsight.agent.LLMClient", return_value=mock_client2),
        patch("patchsight.agent.create_sandbox", return_value=mock_sandbox2),
        patch("patchsight.agent.AsyncTavilySearch", return_value=mock_tavily2),
        patch("patchsight.agent.WorktreeBranchManager", return_value=mock_branch_mgr),
    ):
        with pytest.raises(RuntimeError, match="branch-run-boom"):
            await agent.run(req)

    mock_branch_mgr.cleanup_all.assert_called_once()
    mock_sandbox2.aclose.assert_awaited_once()
    mock_client2.aclose.assert_awaited_once()
    mock_tavily2.aclose.assert_awaited_once()
