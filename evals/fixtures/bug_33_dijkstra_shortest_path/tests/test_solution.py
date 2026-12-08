from src.solution import shortest_path_cost


def test_weighted_dijkstra():
    g = {
        "A": [("B", 10), ("C", 1)],
        "C": [("D", 1)],
        "D": [("B", 1)],
        "B": [],
    }
    assert shortest_path_cost(g, "A", "B") == 3
    assert shortest_path_cost(g, "A", "Z") is None
