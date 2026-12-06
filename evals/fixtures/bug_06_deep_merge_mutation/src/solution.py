def deep_merge(base: dict, overrides: dict) -> dict:
    result = base.copy()
    for key, val in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key].update(val)
        else:
            result[key] = val
    return result
