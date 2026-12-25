import pytest

from src.app import refresh_access_token
from src.sessions import SessionStore
from src.tokens import sign_token


def test_refresh_token_rotation_reuse_revokes_session():
    store = SessionStore(idle_ttl=3600)
    store.create("s1", "u1", "t1", now=100, initial_jti="jti-1")
    rt1 = sign_token({"sub": "u1", "tenant": "t1", "sid": "s1", "jti": "jti-1", "exp": 500}, "sec")

    _, rt2 = refresh_access_token(store, rt1, "jti-2", "sec", now=110)
    # Reusing already-rotated rt1 MUST fail AND revoke the entire session
    with pytest.raises(ValueError, match="rejected or reused"):
        refresh_access_token(store, rt1, "jti-3", "sec", now=120)
    # Subsequent use of rt2 must also fail because session is revoked
    with pytest.raises(ValueError, match="rejected or reused"):
        refresh_access_token(store, rt2, "jti-4", "sec", now=130)
