class TTLCache:
    def __init__(self, clock):
        self._clock = clock
        self._store = {}

    def set(self, key: str, value, ttl: float) -> None:
        if key not in self._store:
            self._store[key] = (value, self._clock() + ttl)
        else:
            _, old_exp = self._store[key]
            self._store[key] = (value, old_exp)

    def get(self, key: str, default=None):
        if key not in self._store:
            return default
        value, _ = self._store[key]
        return value

    def __len__(self) -> int:
        return len(self._store)
