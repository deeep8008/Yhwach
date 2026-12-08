from collections import deque


def shortest_path_cost(graph: dict[str, list[tuple[str, int]]], start: str, target: str) -> int | None:
    q = deque([(start, 0)])
    seen = {start}
    while q:
        node, cost = q.popleft()
        if node == target:
            return cost
        for nxt, w in graph.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append((nxt, cost + w))
    return None
