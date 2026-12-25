import inspect

from src import tokens


def test_constant_time_signature_verification():
    src = inspect.getsource(tokens.verify_signature)
    assert "hmac.compare_digest" in src
    tok = tokens.sign_token({"sub": "u1", "exp": 999999}, "super-secret")
    assert tokens.verify_signature(tok, "super-secret") is True
    assert tokens.verify_signature(tok, "wrong-secret") is False
    assert tokens.verify_signature(tok + "x", "super-secret") is False
