Fix the bug in `src/solution.py` (`add_business_days`) so `tests/test_solution.py` passes via pytest.
Weekends (Saturday/Sunday) and custom holiday sets are not skipped.
