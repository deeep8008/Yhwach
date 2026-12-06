Fix `compute_retry_delay` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Retry backoff is returning wrong delays for attempt 0, exceeding `max_delay`, and failing negative-attempt validation.
