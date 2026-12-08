Fix the bug in `src/solution.py` (`DisjointSet`) so `tests/test_solution.py` passes via pytest.
Union does not attach roots properly, breaking `connected` and `count_components`.
