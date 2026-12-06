from src.solution import deep_merge


def test_merges_nested_dicts_recursively_without_mutating_inputs():
    defaults = {"db": {"host": "localhost", "port": 5432, "ssl": {"enabled": False}}}
    prod = {"db": {"host": "db.prod", "ssl": {"enabled": True}}}

    merged = deep_merge(defaults, prod)

    assert merged == {"db": {"host": "db.prod", "port": 5432, "ssl": {"enabled": True}}}
    assert defaults["db"]["host"] == "localhost"
    assert defaults["db"]["ssl"]["enabled"] is False
