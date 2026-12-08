Fix the bug in `src/solution.py` (`render_template`) so `tests/test_solution.py` passes via pytest.
Dotted keys (`user.name`), escaped `\{{`, and missing-variable `ValueError` checks are broken.
