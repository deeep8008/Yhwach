import pytest
from src.solution import parse_cron_field


def test_cron_steps_ranges_and_bounds():
    assert parse_cron_field("*/15", 0, 59) == [0, 15, 30, 45]
    assert parse_cron_field("1-5/2,10", 0, 59) == [1, 3, 5, 10]
    assert parse_cron_field("*", 1, 4) == [1, 2, 3, 4]
    with pytest.raises(ValueError):
        parse_cron_field("0-70", 0, 59)
