class IdempotencyStore:
    def __init__(self, clock, ttl: float = 60.0) -> None:
        self._clock = clock
        self._ttl = ttl
        self._records: dict[str, tuple[str, object]] = {}

    def execute(self, key: str, payload: str, fn):
        if key in self._records:
            return self._records[key][1]
        res = fn()
        self._records[key] = (payload, res)
        return res
