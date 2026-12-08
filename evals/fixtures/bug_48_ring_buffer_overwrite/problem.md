Fix the bug in `src/solution.py` (`RingBuffer`) so `tests/test_solution.py` passes via pytest.
Pushing past capacity drops new items or corrupts FIFO `read_all()` order.
