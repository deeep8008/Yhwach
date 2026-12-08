class AutocompleteTrie:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def insert(self, word: str, count: int = 1) -> None:
        self._counts[word] = count

    def suggest(self, prefix: str, limit: int = 3) -> list[str]:
        matches = [w for w in self._counts if w.startswith(prefix)]
        return matches[:limit]
