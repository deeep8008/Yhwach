import pytest
from src.solution import resolve_task_order


def test_dependencies_run_before_dependents():
    deps = {
        "deploy": ["build", "test"],
        "test": ["build"],
        "build": [],
    }
    order = resolve_task_order(deps)
    assert order.index("build") < order.index("test")
    assert order.index("test") < order.index("deploy")
    assert set(order) == {"build", "test", "deploy"}


def test_detects_dependency_cycle_and_raises_value_error():
    deps = {"a": ["b"], "b": ["a"]}
    with pytest.raises(ValueError):
        resolve_task_order(deps)
