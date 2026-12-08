Fix the bug in `src/solution.py` (`HalfOpenBreaker`) so `tests/test_solution.py` passes via pytest.
A single failed probe in `half_open` should re-open immediately and reset open timestamp.
