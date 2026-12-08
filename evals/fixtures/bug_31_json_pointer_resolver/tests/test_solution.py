import pytest
from src.solution import resolve_pointer


def test_rfc6901_json_pointer():
    doc = {"a/b": ["zero", {"m~n": 99}], "": "empty"}
    assert resolve_pointer(doc, "") == doc
    assert resolve_pointer(doc, "/") == "empty"
    assert resolve_pointer(doc, "/a~1b/1/m~0n") == 99
    with pytest.raises(KeyError):
        resolve_pointer(doc, "/a~1b/9")
