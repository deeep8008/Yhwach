class TokenBucket:
    def __init__(self, capacity: int, refill_per_sec: float) -> None:
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self.tokens = float(capacity)
        self.last_time = 0.0

    def allow(self, now: float) -> bool:
        elapsed = now - self.last_time
        self.tokens += elapsed * self.refill_per_sec
        self.last_time = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False
