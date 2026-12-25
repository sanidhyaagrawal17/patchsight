from collections.abc import Callable
from typing import Any


def aggregate_groups(
    rows: list[dict[str, Any]],
    group_by: str,
    value_field: str,
    *,
    where_fn: Callable[[dict[str, Any]], bool] | None = None,
    having_fn: Callable[[dict[str, Any]], bool] | None = None,
    expected_groups: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Apply WHERE before grouping, compute count & AVG (ignoring NULLs), then apply HAVING."""
    filtered = [r for r in rows if where_fn(r)] if where_fn is not None else list(rows)
    buckets: dict[Any, list[dict[str, Any]]] = {}
    if expected_groups is not None:
        for g in expected_groups:
            buckets[g] = []
    for r in filtered:
        buckets.setdefault(r.get(group_by), []).append(r)

    results: list[dict[str, Any]] = []
    for key, group_rows in buckets.items():
        non_null_vals = [
            r[value_field] for r in group_rows if value_field in r and r[value_field] is not None
        ]
        avg_val = (sum(non_null_vals) / len(non_null_vals)) if non_null_vals else None
        summary = {
            group_by: key,
            "count": len(group_rows),
            "avg": avg_val,
        }
        if having_fn is None or having_fn(summary):
            results.append(summary)
    return results
