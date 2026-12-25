from src.backoff import should_send_to_dlq


def test_dlq_threshold_exact_boundary():
    assert not should_send_to_dlq(attempt=1, max_retries=3)
    assert not should_send_to_dlq(attempt=2, max_retries=3)
    assert not should_send_to_dlq(attempt=3, max_retries=3)
    assert should_send_to_dlq(attempt=4, max_retries=3)
