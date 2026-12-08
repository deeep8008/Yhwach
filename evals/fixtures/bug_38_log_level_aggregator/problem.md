Fix the bug in `src/solution.py` (`summarize_logs`) so `tests/test_solution.py` passes via pytest.
Case-insensitive log levels, malformed lines, and `min_level` threshold filtering are broken.
