from collections.abc import Callable
from typing import Any

from src.dag import collect_downstream, topological_sort


class AsyncSemaphoreGuard:
    """Tracks concurrency slots and guarantees release even when tasks raise exceptions."""

    def __init__(self, limit: int) -> None:
        if limit <= 0:
            raise ValueError("limit must be positive")
        self.limit = limit
        self.in_flight = 0

    def run(self, fn: Callable[[], Any]) -> Any:
        if self.in_flight >= self.limit:
            raise RuntimeError("Concurrency limit reached")
        self.in_flight += 1
        try:
            return fn()
        finally:
            self.in_flight -= 1


def execute_dag(
    dependencies: dict[str, list[str]],
    handlers: dict[str, Callable[[], Any]],
) -> tuple[list[str], set[str], dict[str, Any]]:
    """Execute a DAG once per node in topological order, cancelling downstream on failure."""
    order = topological_sort(dependencies)
    executed: list[str] = []
    seen: set[str] = set()
    cancelled: set[str] = set()
    results: dict[str, Any] = {}

    for node in order:
        if node in seen or node in cancelled:
            continue
        seen.add(node)
        handler = handlers[node]
        try:
            results[node] = handler()
            executed.append(node)
        except Exception:
            cancelled.update(collect_downstream(dependencies, node))

    return executed, cancelled, results
