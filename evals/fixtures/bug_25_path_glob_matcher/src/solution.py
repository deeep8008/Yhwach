import fnmatch


def match_glob(pattern: str, path: str) -> bool:
    return fnmatch.fnmatchcase(path, pattern)
