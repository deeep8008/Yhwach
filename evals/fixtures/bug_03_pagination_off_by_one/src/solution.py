def paginate(items: list, page: int, per_page: int) -> dict:
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be >= 1")
    start = page * per_page
    end = start + per_page
    slice_items = items[start:end]
    return {
        "items": slice_items,
        "page": page,
        "total": len(items),
        "has_next": end <= len(items),
    }
