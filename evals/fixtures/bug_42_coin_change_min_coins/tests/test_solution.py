from src.solution import min_coins


def test_min_coins_dp():
    assert min_coins([1, 3, 4], 6) == 2
    assert min_coins([2], 3) == -1
    assert min_coins([1, 2, 5], 0) == 0
    assert min_coins([1, 5, 7], 11) == 3
