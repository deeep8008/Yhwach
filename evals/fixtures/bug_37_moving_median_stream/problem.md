Fix the bug in `src/solution.py` (`RunningMedian`) so `tests/test_solution.py` passes via pytest.
Even-length lists return an integer floor instead of exact float average of the two middle elements.
