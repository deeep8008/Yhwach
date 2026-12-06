from src.solution import build_query_string


def test_preserves_falsy_zero_and_false_drops_none():
    qs = build_query_string({"offset": 0, "active": False, "q": None, "limit": 20})
    assert qs == "active=false&limit=20&offset=0" or qs == "active=False&limit=20&offset=0"


def test_encodes_spaces_and_special_chars():
    qs = build_query_string({"q": "hello world&more"})
    assert qs == "q=hello%20world%26more" or qs == "q=hello+world%26more"
