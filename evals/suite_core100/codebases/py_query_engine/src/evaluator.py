from typing import Any


def get_nested(row: dict[str, Any], path: str) -> Any:
    """Resolve dotted field paths safely, returning None if any intermediate key is missing or non-dict."""
    current: Any = row
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def eval_ast(node: Any, row: dict[str, Any]) -> bool | None:
    """Evaluate AST using SQL three-valued logic (True, False, None/UNKNOWN)."""
    kind = node[0]
    if kind == "AND":
        left = eval_ast(node[1], row)
        right = eval_ast(node[2], row)
        if left is False or right is False:
            return False
        if left is True and right is True:
            return True
        return None
    if kind == "OR":
        left = eval_ast(node[1], row)
        right = eval_ast(node[2], row)
        if left is True or right is True:
            return True
        if left is False and right is False:
            return False
        return None
    if kind == "CMP":
        _, field, op, expected = node
        actual = get_nested(row, field)
        if op == "IS_NULL":
            return actual is None
        if op == "IS_NOT_NULL":
            return actual is not None
        if actual is None or expected is None:
            return None
        if op in ("=", "=="):
            return actual == expected
        if op == "!=":
            return actual != expected
        if op == "<":
            return actual < expected
        if op == "<=":
            return actual <= expected
        if op == ">":
            return actual > expected
        if op == ">=":
            return actual >= expected
    raise ValueError(f"Unsupported AST node: {node!r}")


def matches_where(node: Any, row: dict[str, Any]) -> bool:
    return eval_ast(node, row) is True
