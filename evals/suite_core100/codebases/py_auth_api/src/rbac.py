import fnmatch


def expand_roles(
    user_roles: list[str],
    role_hierarchy: dict[str, list[str]],
) -> set[str]:
    """Expand inherited roles safely even when role_hierarchy contains cycles."""
    expanded: set[str] = set()
    stack = list(user_roles)
    while stack:
        role = stack.pop()
        if role in expanded:
            continue
        expanded.add(role)
        for parent in role_hierarchy.get(role, []):
            if parent not in expanded:
                stack.append(parent)
    return expanded


def is_allowed(
    user_roles: list[str],
    role_hierarchy: dict[str, list[str]],
    policies: list[tuple[str, str, str]],
    action: str,
) -> bool:
    """Evaluate (role, effect, pattern) policies where explicit deny overrides allow."""
    effective_roles = expand_roles(user_roles, role_hierarchy)
    allowed = False
    for role, effect, pattern in policies:
        if role not in effective_roles:
            continue
        if not fnmatch.fnmatch(action, pattern):
            continue
        if effect == "deny":
            return False
        if effect == "allow":
            allowed = True
    return allowed
