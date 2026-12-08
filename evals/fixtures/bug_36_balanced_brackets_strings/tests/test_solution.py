from src.solution import is_balanced_code


def test_balanced_ignoring_strings():
    assert is_balanced_code('fn("(unmatched)", [1, 2])') is True
    assert is_balanced_code(r'fn("escaped " [quote", {1: 2})') is True
    assert is_balanced_code("fn([1, 2)") is False
    assert is_balanced_code('fn("unclosed)') is False
