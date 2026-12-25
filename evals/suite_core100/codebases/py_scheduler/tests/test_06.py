from src.queue import PriorityTaskQueue


def test_priority_queue_fifo_tie_break():
    q = PriorityTaskQueue()
    q.push(1, "first")
    q.push(1, "second")
    q.push(0, "urgent")
    q.push(1, "third")
    assert [q.pop(), q.pop(), q.pop(), q.pop()] == ["urgent", "first", "second", "third"]
