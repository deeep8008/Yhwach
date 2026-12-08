Fix the bug in `src/solution.py` (`resolve_pointer`) so `tests/test_solution.py` passes via pytest.
RFC 6901 unescaping (`~1` -> `/`, `~0` -> `~`) and list index handling are broken.
