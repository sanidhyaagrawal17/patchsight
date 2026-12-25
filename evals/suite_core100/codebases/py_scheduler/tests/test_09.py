import pytest

from src.runner import AsyncSemaphoreGuard


def test_semaphore_released_on_exception():
    guard = AsyncSemaphoreGuard(limit=1)

    def fail():
        raise RuntimeError("task failed")

    with pytest.raises(RuntimeError, match="task failed"):
        guard.run(fail)
    assert guard.in_flight == 0
    assert guard.run(lambda: "ok") == "ok"
    assert guard.in_flight == 0
