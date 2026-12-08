Fix the bug in `src/solution.py` (`is_balanced_code`) so `tests/test_solution.py` passes via pytest.
Brackets inside quoted strings (`"a)b"`) and escaped quotes (`\"`) break balance checks.
