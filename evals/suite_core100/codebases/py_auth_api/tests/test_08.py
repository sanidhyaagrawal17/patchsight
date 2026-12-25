from src.ratelimit_mw import is_ip_allowed


def test_ip_allowlist_cidr_matching():
    cidrs = ["10.20.0.0/16", "192.168.1.10/32"]
    assert is_ip_allowed("10.20.5.9", cidrs) is True
    assert is_ip_allowed("192.168.1.10", cidrs) is True
    assert is_ip_allowed("10.21.0.1", cidrs) is False
    assert is_ip_allowed("192.168.1.11", cidrs) is False
