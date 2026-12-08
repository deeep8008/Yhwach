from src.solution import parse_cookies


def test_parse_cookies_with_equals_and_quotes():
    raw = 'session="abc=="; theme=dark; meta=a=b=c; ;'
    assert parse_cookies(raw) == {
        "session": "abc==",
        "theme": "dark",
        "meta": "a=b=c",
    }
    assert parse_cookies("") == {}
