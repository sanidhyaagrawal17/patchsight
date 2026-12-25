"""Unit tests for workspace isolation, sandboxing, visual diff, and Composio PR."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from patchsight.composio_pr import (
    ComposioNotConfiguredError,
    create_github_pr,
    format_pr_body,
)
from patchsight.sandbox import (
    DockerSandbox,
    HardenedSubprocessSandbox,
    NebiusMicroVMSandbox,
    SandboxSecurityError,
    SandboxUnavailableError,
    _is_allowed_executable,
    build_sanitized_env,
    create_sandbox,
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
        "OPENAI_API_KEY": "secret-openai",
        "GITHUB_TOKEN": "ghp_secret",
        "AWS_SECRET_ACCESS_KEY": "aws_secret",
        "TAVILY_API_KEY": "tvly_secret",
        "COMPOSIO_API_KEY": "comp_secret",
        "MY_CUSTOM_PASSWORD": "pw",
        "SAFE_VAR": "ok",
        "RANDOM_HOST_VAR": "drop_me",
    }
    clean = build_sanitized_env(dirty, extra_env={"EXTRA_OK": "yes", "EXTRA_TOKEN": "nope"})
    assert clean["PATH"] == "/usr/bin"
    assert clean["PYTHONDONTWRITEBYTECODE"] == "1"
    assert clean["EXTRA_OK"] == "yes"
    assert "SAFE_VAR" not in clean
    assert "RANDOM_HOST_VAR" not in clean
    for leaked in (
        "NEBIUS_API_KEY",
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
        import asyncio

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
