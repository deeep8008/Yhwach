import pytest
from src.solution import RingBuffer


def test_ring_buffer_overwrite_fifo():
    rb = RingBuffer(3)
    for x in [1, 2, 3, 4, 5]:
        rb.push(x)
    assert rb.read_all() == [3, 4, 5]
    with pytest.raises(ValueError):
        RingBuffer(0)
