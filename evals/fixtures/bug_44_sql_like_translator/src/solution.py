import re


def like_match(text: str, pattern: str, case_sensitive: bool = True) -> bool:
    regex = "^" + pattern.replace("%", ".*").replace("_", ".") + "$"
    flags = 0 if case_sensitive else re.IGNORECASE
    return bool(re.match(regex, text, flags))
