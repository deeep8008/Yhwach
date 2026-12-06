Fix `deep_merge` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Nested config merging is mutating the caller's base dictionary in-place.
