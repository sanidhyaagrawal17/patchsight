export class SlidingWindowRateLimiter {
  constructor({ maxRequests = 3, windowMs = 1000 } = {}) {
    this.maxRequests = maxRequests;
    this.windowMs = windowMs;
    this.buckets = new Map();
  }

  allow(key, nowMs = Date.now()) {
    const cutoff = nowMs - this.windowMs;
    const timestamps = this.buckets.get(key) ?? [];

    // BUG: counts before pruning expired timestamps and allows one extra burst request.
    const allowed = timestamps.length <= this.maxRequests;
    if (allowed) {
      timestamps.push(nowMs);
    }

    const pruned = timestamps.filter((ts) => ts > cutoff);
    this.buckets.set(key, pruned);
    return allowed;
  }
}
