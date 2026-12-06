Fix `moving_averages` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Rolling window average calculation produces wrong initial window values and fails validation on invalid window sizes.
