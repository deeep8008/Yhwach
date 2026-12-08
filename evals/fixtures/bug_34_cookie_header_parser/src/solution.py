def parse_cookies(header: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for pair in header.split(";"):
        if "=" in pair:
            k, v = pair.strip().split("=")
            cookies[k] = v
    return cookies
