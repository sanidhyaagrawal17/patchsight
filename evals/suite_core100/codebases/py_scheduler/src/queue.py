import heapq
from typing import Any


class PriorityTaskQueue:
    """Min-priority queue with strict FIFO tie-breaking for equal priorities."""

    def __init__(self) -> None:
        self._heap: list[tuple[int, int, Any]] = []
        self._seq = 0

    def push(self, priority: int, item: Any) -> None:
        heapq.heappush(self._heap, (priority, self._seq, item))
        self._seq += 1

    def pop(self) -> Any:
        if not self._heap:
            raise IndexError("pop from empty queue")
        _, _, item = heapq.heappop(self._heap)
        return item

    def __len__(self) -> int:
        return len(self._heap)
