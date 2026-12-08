class HalfOpenBreaker:
    def __init__(self, failure_threshold: int, recovery_sec: float, clock) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_sec = recovery_sec
        self._clock = clock
        self.state = "closed"
        self.failures = 0
        self._opened_at = 0.0

    def allow_request(self) -> bool:
        if self.state == "open":
            if self._clock() - self._opened_at >= self.recovery_sec:
                self.state = "half_open"
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failures = 0
        self.state = "closed"

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.state = "open"
