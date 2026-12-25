def compute_backoff_delay(
    attempt: int,
    *,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    jitter: float = 0.0,
) -> float:
    """Compute exponential backoff delay clamped to max_delay after applying jitter."""
    if attempt < 0:
        raise ValueError("attempt must be >= 0")
    raw = base_delay * (2 ** attempt)
    with_jitter = raw + max(0.0, jitter)
    return min(with_jitter, max_delay)


def should_send_to_dlq(attempt: int, max_retries: int) -> bool:
    """Return True once attempts have exceeded max_retries (e.g. max_retries=3 allows attempts 1..3)."""
    return attempt > max_retries
