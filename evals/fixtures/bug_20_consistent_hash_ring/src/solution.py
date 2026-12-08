import bisect
import hashlib


class HashRing:
    def __init__(self, replicas: int = 3) -> None:
        self.replicas = replicas
        self._keys: list[int] = []
        self._nodes: dict[int, str] = {}

    def _hash(self, value: str) -> int:
        return int(hashlib.md5(value.encode("utf-8")).hexdigest(), 16)

    def add_node(self, node: str) -> None:
        for i in range(self.replicas):
            h = self._hash(f"{node}:{i}")
            bisect.insort(self._keys, h)
            self._nodes[h] = node

    def remove_node(self, node: str) -> None:
        for i in range(self.replicas):
            h = self._hash(f"{node}:{i}")
            self._nodes.pop(h, None)

    def get_node(self, key: str) -> str | None:
        if not self._keys:
            return None
        h = self._hash(key)
        idx = bisect.bisect(self._keys, h)
        return self._nodes[self._keys[idx]]
