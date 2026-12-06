from src.solution import merge_intervals


def test_merges_unsorted_and_touching_intervals():
    assert merge_intervals([[8, 10], [1, 3], [3, 6], [15, 18]]) == [
        [1, 6],
        [8, 10],
        [15, 18],
    ]


def test_handles_empty_and_contained_intervals():
    assert merge_intervals([]) == []
    assert merge_intervals([[1, 10], [2, 5], [3, 7]]) == [[1, 10]]
