from datetime import datetime, timezone


def is_token_expired(expires_at: datetime, now: datetime | None = None) -> bool:
    current = now or datetime.now(timezone.utc)
    return current < expires_at
