import pytest
from src.solution import parse_byte_size


def test_parse_byte_size():
    assert parse_byte_size("512B") == 512
    assert parse_byte_size("2 KB") == 2000
    assert parse_byte_size("2 KiB") == 2048
    assert parse_byte_size("1.5 MiB") == int(1.5 * 1024 * 1024)
    assert parse_byte_size("1 gb") == 1_000_000_000
    with pytest.raises(ValueError):
        parse_byte_size("10 XB")
