Fix the bug in `src/solution.py` (`parse_cron_field`) so `tests/test_solution.py` passes via pytest.
Step values (`*/5`, `1-10/2`) and range bounds are mishandled.
