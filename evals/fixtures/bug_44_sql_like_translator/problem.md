Fix the bug in `src/solution.py` (`like_match`) so `tests/test_solution.py` passes via pytest.
Regex metacharacters (`.`, `+`, `[`) are unescaped, and `%` / `_` SQL wildcards break on multiline strings.
