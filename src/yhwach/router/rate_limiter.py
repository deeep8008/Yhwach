"""Client-side token bucket rate limiter and exponential backoff with full jitter."""

import random
import threading
import time
from typing import Callable


def compute_backoff_delay(
    attempt: int,
    base_seconds: float = 1.0,
    cap_seconds: float = 16.0,
) -> float:
    """Compute Full Jitter exponential backoff delay in seconds.

    Spreads retries randomly in `[0, min(cap, base * 2^attempt)]` to prevent
    synchronized retry storms against OpenRouter rate limits.
    """
    if attempt < 0:
        raise ValueError("attempt must be >= 0.")
    upper_bound = min(cap_seconds, base_seconds * (2**attempt))
    return random.uniform(0.0, upper_bound)


class TokenBucketRateLimiter:
    """Thread-safe token bucket limiter to cushion OpenRouter `:free` 20 RPM caps."""

    def __init__(
        self,
        requests_per_minute: float = 18.0,
        burst_capacity: float = 4.0,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if requests_per_minute <= 0:
            raise ValueError("requests_per_minute must be > 0.")
        if burst_capacity < 1:
            raise ValueError("burst_capacity must be >= 1.")

        self.refill_rate = requests_per_minute / 60.0
        self.capacity = float(burst_capacity)
        self.tokens = float(burst_capacity)
        self._clock = clock
        self._sleeper = sleeper
        self._last_refill = clock()
        self._lock = threading.Lock()

    def _refill(self, now: float) -> None:
        elapsed = max(0.0, now - self._last_refill)
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self._last_refill = now

    def acquire(self) -> float:
        """Consume 1 token, sleeping only if the bucket is empty. Returns wait seconds."""
        total_slept = 0.0

        while True:
            with self._lock:
                now = self._clock()
                self._refill(now)
                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return total_slept

                deficit = 1.0 - self.tokens
                wait_seconds = deficit / self.refill_rate

            self._sleeper(wait_seconds)
            total_slept += wait_seconds
