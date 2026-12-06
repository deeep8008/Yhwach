from src.solution import CircuitBreaker


def test_opens_after_threshold_and_recovers_after_cooldown():
    cb = CircuitBreaker(failure_threshold=2, cooldown_sec=5.0)
    assert cb.allow_request(0.0) is True

    cb.record_failure(1.0)
    assert cb.state == "CLOSED"
    cb.record_failure(2.0)
    assert cb.state == "OPEN"
    assert cb.allow_request(4.0) is False

    # Cooldown elapsed at t=7.0 -> transitions to HALF_OPEN and allows probe
    assert cb.allow_request(7.0) is True
    assert cb.state == "HALF_OPEN"

    cb.record_success()
    assert cb.state == "CLOSED"
    assert cb.failures == 0
