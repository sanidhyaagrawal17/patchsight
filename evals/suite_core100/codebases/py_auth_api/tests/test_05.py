from src.rbac import expand_roles


def test_role_hierarchy_cycle_safe():
    hierarchy = {
        "lead": ["eng"],
        "eng": ["viewer", "lead"],
        "viewer": ["eng"],
    }
    assert expand_roles(["lead"], hierarchy) == {"lead", "eng", "viewer"}
