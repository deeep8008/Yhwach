Fix the bug in `src/solution.py` (`min_coins`) so `tests/test_solution.py` passes via pytest.
Greedy coin selection fails on non-canonical denominations like `[1, 3, 4]` for target `6`.
