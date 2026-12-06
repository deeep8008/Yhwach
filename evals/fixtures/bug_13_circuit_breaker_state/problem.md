Fix `CircuitBreaker` in `src/solution.py` so `tests/test_solution.py` passes via pytest.
An open circuit breaker never transitions to `HALF_OPEN` after cooldown, and fails to reset on a successful probe.
