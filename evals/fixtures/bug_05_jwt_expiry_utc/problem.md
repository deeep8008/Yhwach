Fix `is_token_expired` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Token expiry validation crashes or misbehaves when given naive vs timezone-aware UTC datetimes and exact expiry boundaries.
