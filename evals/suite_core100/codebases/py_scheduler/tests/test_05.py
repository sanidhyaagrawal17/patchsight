from src.ratelimit import TokenBucket


def test_token_bucket_clock_drift_and_burst_cap():
    bucket = TokenBucket(rate_per_sec=2.0, capacity=5.0, initial_time=100.0)
    assert bucket.allow(100.0, cost=3.0)
    # Clock goes backwards -> must NOT subtract tokens or corrupt last_time
    assert bucket.allow(95.0, cost=2.0)
    assert not bucket.allow(95.0, cost=1.0)
    # Long idle period must NOT exceed burst capacity of 5.0
    assert bucket.allow(200.0, cost=5.0)
    assert not bucket.allow(200.0, cost=1.0)
