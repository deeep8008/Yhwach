def build_query_string(params: dict) -> str:
    parts = [f"{k}={v}" for k, v in params.items() if v]
    return "&".join(parts)
