Fix the bug in `src/solution.py` (`TTLCache`) so `tests/test_solution.py` passes via pytest.
Expired keys are still being returned and counted toward size, and `set` fails to reset TTL.
