Fix the bug in `src/solution.py` (`TaskQueue`) so `tests/test_solution.py` passes via pytest.
Higher numeric priority must pop first with FIFO tie-breaking and bounded retries.
