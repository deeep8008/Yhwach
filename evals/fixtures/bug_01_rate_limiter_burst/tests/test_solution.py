from src.solution import TokenBucket


def test_tokens_never_exceed_capacity_after_long_idle():
    bucket = TokenBucket(capacity=3, refill_per_sec=2.0)
    assert bucket.allow(100.0) is True
    assert bucket.allow(100.0) is True
    assert bucket.allow(100.0) is True
    # Must be exhausted after 3 burst calls even after long idle before t=100
    assert bucket.allow(100.0) is False


def test_refills_fractionally_over_time():
    bucket = TokenBucket(capacity=2, refill_per_sec=1.0)
    assert bucket.allow(0.0) is True
    assert bucket.allow(0.0) is True
    assert bucket.allow(0.0) is False
    assert bucket.allow(0.5) is False
    assert bucket.allow(1.0) is True
