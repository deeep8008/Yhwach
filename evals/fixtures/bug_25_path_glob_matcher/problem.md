Fix the bug in `src/solution.py` (`match_glob`) so `tests/test_solution.py` passes via pytest.
Single `*` should not cross `/` directory boundaries, while `**/` matches zero or more directories.
