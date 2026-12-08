import pytest
from src.solution import roman_to_int


def test_roman_subtractive_and_invalid():
    assert roman_to_int("MCMXCIV") == 1994
    assert roman_to_int("XLII") == 42
    assert roman_to_int("ix") == 9
    with pytest.raises(ValueError):
        roman_to_int("")
