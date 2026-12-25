"""CI-friendly integrity and smoke tests for the Core-100 eval catalog."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from evals import runner as eval_runner
from evals.suite_core100.catalog import get_all_tasks

CODEBASES_ROOT = Path(__file__).resolve().parent.parent / "evals" / "suite_core100" / "codebases"


def test_catalog_counts_and_unique_ids() -> None:
    tasks = get_all_tasks()
    assert len(tasks) == 100
    assert len({t.task_id for t in tasks}) == 100

    counts = Counter(t.category for t in tasks)
    assert dict(counts) == {
        "python_multifile": 40,
        "javascript_multifile": 30,
        "visual_ui": 30,
    }


def test_visual_tasks_have_entry_and_spec() -> None:
    visual_tasks = get_all_tasks(category="visual_ui")
    assert len(visual_tasks) == 30
    for task in visual_tasks:
        assert task.visual_entry, f"{task.task_id} missing visual_entry"
        assert task.visual_spec, f"{task.task_id} missing visual_spec"


def test_all_bug_mutations_match_exactly_once() -> None:
    tasks = get_all_tasks()
    for task in tasks:
        base_dir = CODEBASES_ROOT / task.codebase_dir
        assert base_dir.is_dir(), f"{task.task_id}: missing codebase_dir {base_dir}"
        for rel_path, replacements in task.bug_mutations.items():
            target = base_dir / rel_path
            assert target.is_file(), f"{task.task_id}: missing file {target}"
            content = target.read_text(encoding="utf-8")
            for golden_str, _buggy_str in replacements:
                occurrences = content.count(golden_str)
                assert occurrences == 1, (
                    f"{task.task_id}: expected golden_str to occur exactly once in "
                    f"{rel_path}, found {occurrences}"
                )


@pytest.mark.parametrize("task_id", ["py-billing-01", "js-store-01", "vis-dash-01"])
def test_representative_tasks_verify_mechanically(task_id: str) -> None:
    tasks_by_id = {t.task_id: t for t in get_all_tasks()}
    assert task_id in tasks_by_id
    result = eval_runner.verify_task_mechanically(tasks_by_id[task_id], timeout_sec=35)
    assert result["ok"] is True, f"{task_id} failed mechanical verification: {result}"
    assert result["baseline_passed"] is False, f"{task_id} baseline unexpectedly passed"
    assert result["golden_passed"] is True, f"{task_id} golden patch failed"
