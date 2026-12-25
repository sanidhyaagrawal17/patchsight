import base64
import hashlib
import hmac
import json
from typing import Any


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def sign_token(payload: dict[str, Any], secret: str) -> str:
    header = _b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signing_input = f"{header}.{body}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{body}.{_b64encode(sig)}"


def verify_signature(token: str, secret: str) -> bool:
    parts = token.split(".")
    if len(parts) != 3:
        return False
    header, body, sig_b64 = parts
    signing_input = f"{header}.{body}".encode("ascii")
    expected_sig = _b64encode(
        hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    )
    return hmac.compare_digest(expected_sig, sig_b64)


def decode_and_verify(token: str, secret: str, *, now: int) -> dict[str, Any]:
    if not verify_signature(token, secret):
        raise ValueError("Invalid token signature")
    _, body, _ = token.split(".")
    payload = json.loads(_b64decode(body).decode("utf-8"))
    exp = payload.get("exp")
    if exp is not None and exp <= now:
        raise ValueError("Token expired")
    return payload
