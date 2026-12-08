from src.solution import LeakyBucket


def test_leaky_bucket_drain_and_cap():
    now = [0.0]
    b = LeakyBucket(capacity=3.0, leak_rate=1.0, clock=lambda: now[0])
    assert b.allow(2.0) is True
    assert b.allow(2.0) is False
    now[0] = 1.5
    assert b.allow(2.0) is True
    now[0] = 20.0
    assert b.allow(3.0) is True
