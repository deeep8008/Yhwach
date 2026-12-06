import pytest
from src.solution import compute_retry_delay


def test_exponential_growth_and_cap():
    assert compute_retry_delay(0, base=1.0, max_delay=10.0) == 1.0
    assert compute_retry_delay(1, base=1.0, max_delay=10.0) == 2.0
    assert compute_retry_delay(2, base=1.0, max_delay=10.0) == 4.0
    assert compute_retry_delay(3, base=1.0, max_delay=10.0) == 8.0
    assert compute_retry_delay(4, base=1.0, max_delay=10.0) == 10.0


def test_negative_attempt_raises():
    with pytest.raises(ValueError):
        compute_retry_delay(-1)
