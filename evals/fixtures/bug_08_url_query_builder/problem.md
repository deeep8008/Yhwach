Fix `build_query_string` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Falsy numeric/boolean parameters (`0`, `False`) are getting dropped and keys/values are not URL-encoded or sorted deterministically.
