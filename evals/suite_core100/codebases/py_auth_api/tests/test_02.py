import pytest

from src.tokens import decode_and_verify, sign_token


def test_token_expiry_exact_boundary():
    tok = sign_token({"sub": "u1", "exp": 1000}, "secret")
    assert decode_and_verify(tok, "secret", now=999)["sub"] == "u1"
    with pytest.raises(ValueError, match="expired"):
        decode_and_verify(tok, "secret", now=1000)
    with pytest.raises(ValueError, match="expired"):
        decode_and_verify(tok, "secret", now=1001)
