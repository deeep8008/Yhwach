def serialize_csv_rows(rows: list[list[str]]) -> str:
    return "\n".join(",".join(str(cell) for cell in row) for row in rows)
