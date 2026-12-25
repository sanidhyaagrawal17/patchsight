"""Task catalog aggregating Python, JavaScript, and Visual UI Core-100 tasks."""

from __future__ import annotations

import importlib
from typing import Iterable

from evals.schema import EvalTask

_TASK_MODULES: tuple[tuple[str, str], ...] = (
    ("evals.suite_core100.tasks_py_40", "TASKS_PY_40"),
    ("evals.suite_core100.tasks_js_30", "TASKS_JS_30"),
    ("evals.suite_core100.tasks_visual_30", "TASKS_VISUAL_30"),
)


def _validate_unique_ids(tasks: Iterable[EvalTask]) -> list[EvalTask]:
    seen: set[str] = set()
    validated: list[EvalTask] = []
    for task in tasks:
        if task.task_id in seen:
            raise ValueError(f"Duplicate task_id detected in catalog: {task.task_id!r}")
        seen.add(task.task_id)
        validated.append(task)
    return validated


def get_all_tasks(
    category: str | None = None,
    limit: int | None = None,
) -> list[EvalTask]:
    """Load all available Core-100 tasks, optionally filtered by category and limit.

    Gracefully skips task modules that are not yet installed/created.
    """
    collected: list[EvalTask] = []
    for module_name, attr_name in _TASK_MODULES:
        try:
            mod = importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue
        tasks = getattr(mod, attr_name, None)
        if tasks is None:
            continue
        collected.extend(tasks)

    validated = _validate_unique_ids(collected)
    if category is not None:
        validated = [t for t in validated if t.category == category]
    if limit is not None:
        validated = validated[:limit]
    return validated
