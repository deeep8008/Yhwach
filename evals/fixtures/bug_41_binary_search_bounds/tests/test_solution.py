from src.solution import search_range


def test_search_range_duplicates():
    assert search_range([5, 7, 7, 8, 8, 10], 8) == [3, 4]
    assert search_range([5, 7, 7, 8, 8, 10], 6) == [-1, -1]
    assert search_range([], 0) == [-1, -1]
    assert search_range([2, 2, 2, 2], 2) == [0, 3]
