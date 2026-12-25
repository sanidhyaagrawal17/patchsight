from typing import Any

from src.ratelimit_mw import get_header, is_ip_allowed
from src.sessions import SessionStore
from src.tokens import decode_and_verify, sign_token


def refresh_access_token(
    store: SessionStore,
    refresh_token: str,
    new_jti: str,
    secret: str,
    *,
    now: int,
) -> tuple[str, str]:
    """Verify refresh token, rotate jti in session store, and issue a new token pair."""
    payload = decode_and_verify(refresh_token, secret, now=now)
    sid = payload["sid"]
    jti = payload["jti"]
    if not store.rotate_refresh(sid, jti, new_jti, now):
        raise ValueError("Refresh token rejected or reused")
    new_access = sign_token(
        {"sub": payload["sub"], "tenant": payload["tenant"], "sid": sid, "exp": now + 300},
        secret,
    )
    new_refresh = sign_token(
        {"sub": payload["sub"], "tenant": payload["tenant"], "sid": sid, "jti": new_jti, "exp": now + 3600},
        secret,
    )
    return new_access, new_refresh


def fetch_tenant_records(
    headers: dict[str, str],
    secret: str,
    records: list[dict[str, Any]],
    *,
    now: int,
    allowlist_cidrs: list[str] | None = None,
    client_ip: str = "127.0.0.1",
) -> list[dict[str, Any]]:
    """Authenticate request and return ONLY records belonging to the token's tenant."""
    if allowlist_cidrs is not None and not is_ip_allowed(client_ip, allowlist_cidrs):
        raise PermissionError("IP not allowed")
    auth_header = get_header(headers, "Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise PermissionError("Missing bearer token")
    token = auth_header.split(" ", 1)[1].strip()
    payload = decode_and_verify(token, secret, now=now)
    tenant = payload["tenant"]
    return [rec for rec in records if rec.get("tenant_id") == tenant]
