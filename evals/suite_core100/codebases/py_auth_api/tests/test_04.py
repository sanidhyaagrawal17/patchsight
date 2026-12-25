from src.rbac import is_allowed


def test_rbac_deny_overrides_allow_wildcard():
    policies = [
        ("dev", "allow", "billing:*"),
        ("dev", "deny", "billing:delete"),
    ]
    assert is_allowed(["dev"], {}, policies, "billing:read") is True
    assert is_allowed(["dev"], {}, policies, "billing:delete") is False
