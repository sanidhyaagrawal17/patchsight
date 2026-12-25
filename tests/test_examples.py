"""Verification tests for PatchSight runnable demo presets under examples/."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from patchsight import server
from patchsight.sandbox import HardenedSubprocessSandbox
from patchsight.workspace import WorktreeBranchManager

REPO_ROOT = Path(__file__).resolve().parents[1]


def _get_demos() -> list[dict[str, object]]:
    client = TestClient(server.app)
    resp = client.get("/api/demos")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 3
    return data


def test_demo_preset_repo_paths_exist() -> None:
    demos = _get_demos()
    for demo in demos:
        repo_path = (REPO_ROOT / str(demo["repo_path"])).resolve()
        assert repo_path.is_dir(), f"Missing demo repo for {demo['id']}: {repo_path}"


@pytest.mark.asyncio
async def test_demo_presets_fail_on_baseline_in_sandbox() -> None:
    sandbox = HardenedSubprocessSandbox()
    demos = _get_demos()

    for demo in demos:
        repo_path = (REPO_ROOT / str(demo["repo_path"])).resolve()
        test_command = str(demo["test_command"])
        result = await sandbox.run(repo_path, test_command, timeout_sec=60)
        assert result.passed is False, (
            f"Demo {demo['id']} unexpectedly passed on buggy baseline "
            f"(cmd={test_command!r}, exit_code={result.exit_code}, "
            f"stdout={result.stdout!r}, stderr={result.stderr!r})"
        )
        assert result.timed_out is False, f"Demo {demo['id']} timed out."
        if demo["id"] == "pricing_card_overflow" or "pricing_card_overflow" in str(demo["repo_path"]):
            combined = f"{result.stdout}\n{result.stderr}"
            assert "favicon.ico" not in combined, (
                f"Visual demo failed due to favicon.ico error instead of CSS layout defect: {combined}"
            )
            assert (
                "CTA button clipped" in combined
                or "Horizontal overflow detected" in combined
            ), f"Visual demo did not fail on expected layout/overflow assertion: {combined}"


def test_dockerfile_copies_readme_and_sets_serve_cmd() -> None:
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY pyproject.toml LICENSE README.md ./" in dockerfile
    assert 'CMD ["serve", "--host", "0.0.0.0", "--port", "8000"]' in dockerfile


def test_ci_workflow_defines_read_only_permissions() -> None:
    ci_yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "permissions:" in ci_yml
    assert "contents: read" in ci_yml


def test_worktree_branch_manager_non_git_subdir_cleanup() -> None:
    demo_dir = (REPO_ROOT / "examples" / "python_billing_bug").resolve()
    manager = WorktreeBranchManager(demo_dir)
    branch_path = manager.create_branch("demo-smoke")

    try:
        assert branch_path.is_dir()
        assert branch_path != demo_dir
        assert (branch_path / "pricing.py").is_file()
        assert (branch_path / "formatter.py").is_file()
        assert (branch_path / "tests" / "test_billing.py").is_file()
    finally:
        manager.cleanup_all()

    assert not branch_path.exists(), f"Temp branch directory leaked: {branch_path}"
