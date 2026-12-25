from collections import deque


class CycleError(ValueError):
    """Raised when a dependency graph contains a cycle."""


def topological_sort(dependencies: dict[str, list[str]]) -> list[str]:
    """Return execution order where every node appears after all its dependencies.

    Raises CycleError if a cycle (including a self-loop) exists.
    """
    nodes = set(dependencies.keys())
    for deps in dependencies.values():
        nodes.update(deps)

    in_degree: dict[str, int] = {node: 0 for node in nodes}
    dependents: dict[str, list[str]] = {node: [] for node in nodes}

    for node, deps in dependencies.items():
        unique_deps = set(deps)
        if node in unique_deps:
            raise CycleError(f"Self-cycle detected on node '{node}'")
        for dep in unique_deps:
            dependents[dep].append(node)
            in_degree[node] += 1

    queue = deque(sorted(n for n, deg in in_degree.items() if deg == 0))
    order: list[str] = []

    while queue:
        current = queue.popleft()
        order.append(current)
        for nxt in sorted(dependents[current]):
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(nodes):
        raise CycleError("Cycle detected in dependency graph")

    return order


def collect_downstream(dependencies: dict[str, list[str]], failed_node: str) -> set[str]:
    """Return all transitive dependents of failed_node."""
    dependents: dict[str, list[str]] = {}
    for node, deps in dependencies.items():
        for dep in deps:
            dependents.setdefault(dep, []).append(node)

    cancelled: set[str] = set()
    stack = list(dependents.get(failed_node, []))
    while stack:
        current = stack.pop()
        if current not in cancelled:
            cancelled.add(current)
            stack.extend(dependents.get(current, []))
    return cancelled
