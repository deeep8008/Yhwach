class DisjointSet:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        self.parent[a] = b

    def connected(self, a: int, b: int) -> bool:
        return self.find(a) == self.find(b)

    def count_components(self) -> int:
        return len({self.find(i) for i in range(len(self.parent))})
