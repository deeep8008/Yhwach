import re


def strip_tags(html_text: str) -> str:
    return re.sub(r"<[^>]+>", "", html_text).strip()
