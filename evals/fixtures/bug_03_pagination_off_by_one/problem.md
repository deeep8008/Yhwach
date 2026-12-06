Fix `paginate` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Pages are off-by-one and `has_next` is wrong on exact boundary sizes.
