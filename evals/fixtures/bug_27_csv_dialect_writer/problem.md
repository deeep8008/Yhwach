Fix the bug in `src/solution.py` (`serialize_csv_rows`) so `tests/test_solution.py` passes via pytest.
Fields containing commas, quotes, or newlines are not properly RFC-4180 escaped.
