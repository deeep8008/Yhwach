import pytest
from src.solution import render_template


def test_template_dotted_and_escaped():
    ctx = {"user": {"name": "Deep", "role": "admin"}, "count": 3}
    tpl = r"Hi {{user.name}} ({{user.role}}), count={{ count }}, literal=\{{raw}}"
    assert render_template(tpl, ctx) == "Hi Deep (admin), count=3, literal={{raw}}"
    with pytest.raises(ValueError):
        render_template("Missing {{unknown.key}}", ctx)
