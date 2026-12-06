Fix the bug in `src/solution.py` (`TokenBucket`) so `tests/test_solution.py` passes via pytest.
The token bucket is allowing tokens to exceed `capacity` and mishandling fractional elapsed time.
