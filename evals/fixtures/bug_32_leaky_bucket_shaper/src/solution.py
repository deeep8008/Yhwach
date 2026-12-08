class LeakyBucket:
    def __init__(self, capacity: float, leak_rate: float, clock) -> None:
        self.capacity = capacity
        self.leak_rate = leak_rate
        self._clock = clock
        self._level = 0.0
        self._last = clock()

    def allow(self, amount: float = 1.0) -> bool:
        if self._level + amount <= self.capacity:
            self._level += amount
            return True
        return False
