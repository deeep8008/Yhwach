from src.solution import HashRing


def test_hash_ring_wraparound_and_removal():
    ring = HashRing(replicas=5)
    assert ring.get_node("user:1") is None
    ring.add_node("db-a")
    ring.add_node("db-b")
    for k in range(50):
        assert ring.get_node(f"key-{k}") in {"db-a", "db-b"}
    ring.remove_node("db-a")
    for k in range(50):
        assert ring.get_node(f"key-{k}") == "db-b"
    ring.remove_node("db-b")
    assert ring.get_node("key-1") is None
