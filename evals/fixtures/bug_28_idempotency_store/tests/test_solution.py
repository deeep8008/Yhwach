import pytest
from src.solution import IdempotencyStore


def test_idempotency_conflict_and_expiry():
    now = [0.0]
    calls = [0]
    store = IdempotencyStore(clock=lambda: now[0], ttl=10.0)

    def charge():
        calls[0] += 1
        return {"ok": calls[0]}

    assert store.execute("k1", "p1", charge) == {"ok": 1}
    assert store.execute("k1", "p1", charge) == {"ok": 1}
    assert calls[0] == 1

    with pytest.raises(ValueError):
        store.execute("k1", "different", charge)

    now[0] = 11.0
    assert store.execute("k1", "different", charge) == {"ok": 2}
