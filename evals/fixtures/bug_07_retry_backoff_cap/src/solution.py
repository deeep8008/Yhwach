def compute_retry_delay(attempt: int, base: float = 1.0, max_delay: float = 10.0) -> float:
    return base * (2 * attempt)
