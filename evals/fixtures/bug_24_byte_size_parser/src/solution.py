def parse_byte_size(raw: str) -> int:
    s = raw.strip().upper()
    if s.endswith("MB"):
        return int(s[:-2]) * 1000 * 1000
    if s.endswith("KB"):
        return int(s[:-2]) * 1000
    return int(s)
