def parse_cron_field(expr: str, min_val: int, max_val: int) -> list[int]:
    values: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if part == "*":
            values.update(range(min_val, max_val))
        elif "-" in part:
            lo, hi = (int(x) for x in part.split("-", 1))
            values.update(range(lo, hi))
        else:
            values.add(int(part))
    return sorted(values)
