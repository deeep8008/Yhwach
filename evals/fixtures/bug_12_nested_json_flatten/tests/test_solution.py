from src.solution import flatten_dict


def test_flattens_nested_dicts_and_preserves_empty_dict():
    payload = {"a": {"b": 1, "c": {}}, "d": 2}
    assert flatten_dict(payload) == {"a.b": 1, "a.c": {}, "d": 2}


def test_flattens_nested_list_of_primitives_and_dicts():
    payload = {"services": [{"port": 80}, {"port": 443}], "tags": ["prod", "api"]}
    assert flatten_dict(payload) == {
        "services.0.port": 80,
        "services.1.port": 443,
        "tags.0": "prod",
        "tags.1": "api",
    }
