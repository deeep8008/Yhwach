def resolve_pointer(doc: object, pointer: str) -> object:
    if pointer == "":
        return doc
    cur = doc
    for token in pointer.lstrip("/").split("/"):
        cur = cur[token]
    return cur
