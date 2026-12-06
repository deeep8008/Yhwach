from src.solution import LRUCache


def test_evicts_least_recently_used_after_get_refresh():
    lru = LRUCache(2)
    lru.put("a", 1)
    lru.put("b", 2)
    assert lru.get("a") == 1  # "a" is now most recent, "b" is LRU
    lru.put("c", 3)           # should evict "b", not "a"
    assert lru.get("b") is None
    assert lru.get("a") == 1
    assert lru.get("c") == 3


def test_update_existing_key_refreshes_recency():
    lru = LRUCache(2)
    lru.put("a", 1)
    lru.put("b", 2)
    lru.put("a", 10)
    lru.put("c", 3)
    assert lru.get("a") == 10
    assert lru.get("b") is None
