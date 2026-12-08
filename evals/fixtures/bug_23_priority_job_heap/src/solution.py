import heapq


class TaskQueue:
    def __init__(self, max_retries: int = 2) -> None:
        self.max_retries = max_retries
        self._heap: list[tuple[int, dict]] = []

    def push(self, task_id: str, priority: int) -> None:
        heapq.heappush(self._heap, (priority, {"id": task_id, "priority": priority, "attempts": 0}))

    def pop(self) -> dict | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)[1]

    def fail(self, task: dict) -> str:
        task["attempts"] += 1
        if task["attempts"] < self.max_retries:
            self.push(task["id"], task["priority"])
            return "requeued"
        return "dead"
