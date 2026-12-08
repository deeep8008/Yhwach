from src.solution import largest_rectangle_area


def test_largest_histogram_rectangle():
    assert largest_rectangle_area([2, 1, 5, 6, 2, 3]) == 10
    assert largest_rectangle_area([2, 4]) == 4
    assert largest_rectangle_area([3, 3, 3, 3]) == 12
    assert largest_rectangle_area([]) == 0
