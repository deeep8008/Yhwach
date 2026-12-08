def generate_toc_slugs(headings: list[str]) -> list[str]:
    return [h.lower().replace(" ", "-") for h in headings]
