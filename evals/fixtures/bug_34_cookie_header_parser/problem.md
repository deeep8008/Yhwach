Fix the bug in `src/solution.py` (`parse_cookies`) so `tests/test_solution.py` passes via pytest.
Cookie values containing `=` (like base64 tokens) and surrounding quotes get truncated.
