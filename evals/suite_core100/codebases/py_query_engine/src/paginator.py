from typing import Any


def multi_sort(
    rows: list[dict[str, Any]],
    order_spec: list[tuple[str, bool]],
) -> list[dict[str, Any]]:
    """Stable multi-key sort where order_spec is [(field, descending), ...]."""
    result = list(rows)
    for field, descending in reversed(order_spec):
        result.sort(key=lambda r, f=field: r[f], reverse=descending)
    return result


def keyset_paginate(
    rows: list[dict[str, Any]],
    sort_field: str,
    tie_field: str,
    *,
    after_cursor: tuple[Any, Any] | None = None,
    limit: int = 10,
) -> tuple[list[dict[str, Any]], tuple[Any, Any] | None]:
    """Deterministic keyset pagination using composite (sort_field, tie_field) cursor."""
    ordered = sorted(rows, key=lambda r: (r[sort_field], r[tie_field]))
    if after_cursor is not None:
        ordered = [r for r in ordered if (r[sort_field], r[tie_field]) > after_cursor]
    page = ordered[:limit]
    next_cursor = (page[-1][sort_field], page[-1][tie_field]) if len(ordered) > limit and page else None
    return page, next_cursor
