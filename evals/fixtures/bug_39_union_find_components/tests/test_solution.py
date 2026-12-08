from src.solution import DisjointSet


def test_disjoint_set_transitivity():
    ds = DisjointSet(5)
    ds.union(0, 1)
    ds.union(1, 2)
    ds.union(0, 3)
    assert ds.connected(2, 3) is True
    assert ds.connected(0, 4) is False
    assert ds.count_components() == 2
