from datetime import datetime, timedelta, timezone
from src.solution import is_token_expired


def test_expired_and_valid_tokens():
    now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert is_token_expired(now - timedelta(seconds=1), now=now) is True
    assert is_token_expired(now + timedelta(seconds=60), now=now) is False


def test_exact_expiry_timestamp_counts_as_expired():
    now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert is_token_expired(now, now=now) is True


def test_handles_naive_datetime_as_utc():
    now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    naive_past = datetime(2026, 12, 1, 11, 59, 0)
    naive_future = datetime(2026, 12, 1, 12, 5, 0)
    assert is_token_expired(naive_past, now=now) is True
    assert is_token_expired(naive_future, now=now) is False
