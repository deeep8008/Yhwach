Fix the bug in `src/solution.py` (`is_bipartite`) so `tests/test_solution.py` passes via pytest.
Only checks vertex `0`, missing disconnected odd-cycle components.
