import ipaddress


def get_header(headers: dict[str, str], name: str) -> str | None:
    """Case-insensitive HTTP header lookup."""
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target:
            return value
    return None


def is_ip_allowed(client_ip: str, allowlist_cidrs: list[str]) -> bool:
    """Check whether client_ip falls within any CIDR network in allowlist_cidrs."""
    addr = ipaddress.ip_address(client_ip)
    for cidr in allowlist_cidrs:
        network = ipaddress.ip_network(cidr, strict=False)
        if addr in network:
            return True
    return False
