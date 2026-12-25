from src.serializer import redact_payload


def test_nested_sensitive_field_redaction():
    payload = {
        "user": "alice",
        "auth": {"API_KEY": "sk-123", "nested": [{"password": "pw", "ok": True}]},
        "items": [{"token": "t-1", "name": "item"}],
    }
    redacted = redact_payload(payload)
    assert redacted["user"] == "alice"
    assert redacted["auth"]["API_KEY"] == "[REDACTED]"
    assert redacted["auth"]["nested"][0]["password"] == "[REDACTED]"
    assert redacted["auth"]["nested"][0]["ok"] is True
    assert redacted["items"][0]["token"] == "[REDACTED]"
    assert redacted["items"][0]["name"] == "item"
