Fix `flatten_dict` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Nested dictionaries with empty sub-dicts or nested lists are dropping keys or corrupting dot-paths.
