import pytest
from src.solution import moving_averages


def test_computes_exact_rolling_and_warmup_averages():
    assert moving_averages([10.0, 20.0, 30.0, 40.0], window=2) == [10.0, 15.0, 25.0, 35.0]
    assert moving_averages([2.0, 4.0, 6.0], window=5) == [2.0, 3.0, 4.0]
    assert moving_averages([], window=3) == []


def test_invalid_window_raises_value_error():
    with pytest.raises(ValueError):
        moving_averages([1.0, 2.0], window=0)
