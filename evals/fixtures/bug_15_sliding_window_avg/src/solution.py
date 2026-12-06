def moving_averages(values: list[float], window: int) -> list[float]:
    if not values:
        return []
    result: list[float] = []
    for i in range(len(values)):
        chunk = values[max(0, i - window + 1) : i + 1]
        result.append(sum(chunk) / window)
    return result
