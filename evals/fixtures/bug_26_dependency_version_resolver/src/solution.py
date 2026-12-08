def satisfies_spec(version: str, spec: str) -> bool:
    return version == spec.lstrip("=<>~!")
