from src.solution import TTLCache


def test_ttl_expiry_and_refresh():
    now = [100.0]
    cache = TTLCache(clock=lambda: now[0])
    cache.set("tok", "abc", ttl=5.0)
    assert cache.get("tok") == "abc"
    now[0] = 104.0
    cache.set("tok", "xyz", ttl=5.0)
    now[0] = 106.0
    assert cache.get("tok") == "xyz"
    now[0] = 109.5
    assert cache.get("tok") is None
    assert len(cache) == 0
