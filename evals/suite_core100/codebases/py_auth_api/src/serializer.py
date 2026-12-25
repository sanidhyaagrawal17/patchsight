from typing import Any

SENSITIVE_KEYS = frozenset({"password", "secret", "token", "api_key", "authorization", "ssn"})


def redact_payload(obj: Any) -> Any:
    """Recursively redact sensitive fields across nested dicts and lists."""
    if isinstance(obj, dict):
        result: dict[str, Any] = {}
        for k, v in obj.items():
            if k.lower() in SENSITIVE_KEYS:
                result[k] = "[REDACTED]"
            else:
                result[k] = redact_payload(v)
        return result
    if isinstance(obj, list):
        return [redact_payload(item) for item in obj]
    return obj
