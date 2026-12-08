class RingBuffer:
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be > 0")
        self.capacity = capacity
        self._buf: list = []

    def push(self, item) -> None:
        if len(self._buf) < self.capacity:
            self._buf.append(item)

    def read_all(self) -> list:
        return list(self._buf)
