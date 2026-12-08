Fix the bug in `src/solution.py` (`IdempotencyStore`) so `tests/test_solution.py` passes via pytest.
Reusing the same key with a different payload must raise `ValueError`, and expired keys should clear.
