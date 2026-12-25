from src.backoff import compute_backoff_delay


def test_backoff_jitter_capped_at_max_delay():
    assert compute_backoff_delay(0, base_delay=1.0, max_delay=10.0, jitter=0.5) == 1.5
    assert compute_backoff_delay(4, base_delay=1.0, max_delay=10.0, jitter=3.0) == 10.0
    assert compute_backoff_delay(2, base_delay=2.0, max_delay=10.0, jitter=5.0) == 10.0
