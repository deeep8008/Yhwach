import bisect


class RunningMedian:
    def __init__(self) -> None:
        self._nums: list[int] = []

    def add(self, num: int) -> None:
        bisect.insort(self._nums, num)

    def median(self) -> float | None:
        if not self._nums:
            return None
        return float(self._nums[len(self._nums) // 2])
