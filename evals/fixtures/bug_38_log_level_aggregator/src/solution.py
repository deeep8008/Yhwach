LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}


def summarize_logs(lines: list[str], min_level: str = "INFO") -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in lines:
        level = line.split()[0]
        counts[level] = counts.get(level, 0) + 1
    return counts
