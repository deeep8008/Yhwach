Fix `dedup_preserve_order` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Deduplication is destroying original item ordering.
