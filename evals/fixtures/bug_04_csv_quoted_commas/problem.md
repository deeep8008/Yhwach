Fix `parse_csv_line` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
Quoted fields containing commas and escaped double quotes are splitting incorrectly.
