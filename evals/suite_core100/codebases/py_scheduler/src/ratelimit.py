class TokenBucket:
    """Token-bucket rate limiter with monotonic clock and strict burst capacity cap."""

    def __init__(self, rate_per_sec: float, capacity: float, initial_time: float = 0.0) -> None:
        if rate_per_sec <= 0 or capacity <= 0:
            raise ValueError("rate_per_sec and capacity must be positive")
        self.rate_per_sec = float(rate_per_sec)
        self.capacity = float(capacity)
        self.tokens = float(capacity)
        self.last_time = float(initial_time)

    def _refill(self, now: float) -> None:
        elapsed = now - self.last_time
        if elapsed <= 0:
            return
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate_per_sec)
        self.last_time = now

    def allow(self, now: float, cost: float = 1.0) -> bool:
        self._refill(now)
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False
