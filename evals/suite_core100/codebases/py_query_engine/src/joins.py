from typing import Any


def left_outer_join(
    left_rows: list[dict[str, Any]],
    right_rows: list[dict[str, Any]],
    left_key: str,
    right_key: str,
    *,
    right_prefix: str = "r_",
) -> list[dict[str, Any]]:
    """Perform a left outer join, preserving unmatched left rows with None-filled right columns."""
    right_cols: list[str] = []
    seen_cols: set[str] = set()
    for r in right_rows:
        for k in r.keys():
            if k not in seen_cols:
                seen_cols.add(k)
                right_cols.append(k)

    index: dict[Any, list[dict[str, Any]]] = {}
    for r in right_rows:
        key = r.get(right_key)
        index.setdefault(key, []).append(r)

    result: list[dict[str, Any]] = []
    for lrow in left_rows:
        matches = index.get(lrow.get(left_key))
        if matches:
            for m in matches:
                merged = dict(lrow)
                for col in right_cols:
                    merged[f"{right_prefix}{col}"] = m.get(col)
                result.append(merged)
        else:
            merged = dict(lrow)
            for col in right_cols:
                merged[f"{right_prefix}{col}"] = None
            result.append(merged)
    return result
