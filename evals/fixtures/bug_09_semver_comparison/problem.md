Fix `sort_versions` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Semantic versions like `1.10.0` are being sorted ahead of `1.2.0` due to string comparison.
