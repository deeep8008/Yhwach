Fix the bug in `src/solution.py` (`parse_env_lines`) so `tests/test_solution.py` passes via pytest.
Quoted `#` characters, inline comments, and `export ` prefixes are mishandled.
