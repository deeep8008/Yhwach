def resolve_task_order(deps: dict[str, list[str]]) -> list[str]:
    visited: set[str] = set()
    order: list[str] = []

    def dfs(node: str) -> None:
        if node in visited:
            return
        visited.add(node)
        order.append(node)
        for dep in deps.get(node, []):
            dfs(dep)

    for task in deps:
        dfs(task)
    return order
