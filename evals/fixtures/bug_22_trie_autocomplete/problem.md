Fix the bug in `src/solution.py` (`AutocompleteTrie`) so `tests/test_solution.py` passes via pytest.
Prefix lookup fails to sort by descending frequency and breaks ties inconsistently.
