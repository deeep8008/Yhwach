Fix `resolve_task_order` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Task dependency ordering is returning dependencies in reverse order and failing to raise `ValueError` on cycles.
