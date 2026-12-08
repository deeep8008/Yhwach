from src.solution import is_bipartite


def test_bipartite_disconnected_components():
    # Component 0-1 bipartite, component 2-3-4 is odd triangle -> False!
    assert is_bipartite(5, [(0, 1), (2, 3), (3, 4), (4, 2)]) is False
    # Two separate even cycles -> True
    assert is_bipartite(6, [(0, 1), (2, 3), (3, 4), (4, 5), (5, 2)]) is True
    assert is_bipartite(0, []) is True
