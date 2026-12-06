class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, cooldown_sec: float = 10.0) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_sec = cooldown_sec
        self.failures = 0
        self.state = "CLOSED"
        self.opened_at: float | None = None

    def allow_request(self, now: float) -> bool:
        if self.state == "OPEN":
            return False
        return True

    def record_failure(self, now: float) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.state = "OPEN"
            self.opened_at = now

    def record_success(self) -> None:
        self.failures = 0
