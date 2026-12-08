from src.solution import HalfOpenBreaker


def test_half_open_breaker_lifecycle():
    now = [0.0]
    cb = HalfOpenBreaker(failure_threshold=2, recovery_sec=10.0, clock=lambda: now[0])
    cb.record_failure()
    cb.record_failure()
    assert cb.state == "open"
    assert cb.allow_request() is False

    now[0] = 10.0
    assert cb.allow_request() is True
    assert cb.state == "half_open"

    cb.record_failure()
    assert cb.state == "open"
    assert cb.allow_request() is False
    now[0] = 15.0
    assert cb.allow_request() is False
    now[0] = 20.0
    assert cb.allow_request() is True
    cb.record_success()
    assert cb.state == "closed"
