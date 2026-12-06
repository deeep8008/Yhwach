Fix `merge_intervals` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Unsorted intervals and touching boundaries (`[1, 3]` and `[3, 5]`) are failing to merge properly.
