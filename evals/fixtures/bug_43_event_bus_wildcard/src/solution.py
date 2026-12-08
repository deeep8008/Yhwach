class EventBus:
    def __init__(self) -> None:
        self._subs: dict[str, list] = {}

    def subscribe(self, pattern: str, fn) -> None:
        self._subs.setdefault(pattern, []).append(fn)

    def unsubscribe(self, pattern: str, fn) -> None:
        pass

    def publish(self, topic: str, payload) -> int:
        called = 0
        for fn in self._subs.get(topic, []):
            fn(topic, payload)
            called += 1
        return called
