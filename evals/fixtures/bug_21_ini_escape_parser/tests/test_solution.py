from src.solution import parse_env_lines


def test_parse_env_lines():
    raw = '''
    # header comment
    export API_URL="https://example.com#v1" # trailing comment
    TOKEN='abc#123'
    PORT=8080 # port
    '''
    parsed = parse_env_lines(raw)
    assert parsed == {
        "API_URL": "https://example.com#v1",
        "TOKEN": "abc#123",
        "PORT": "8080",
    }
