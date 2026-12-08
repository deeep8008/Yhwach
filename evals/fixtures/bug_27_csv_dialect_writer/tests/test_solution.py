import csv
import io
from src.solution import serialize_csv_rows


def test_rfc4180_csv_serialization():
    rows = [
        ["name", "note"],
        ["Alice, Bob", 'Said "hi"'],
        ["Line1\nLine2", "plain"],
    ]
    text = serialize_csv_rows(rows)
    parsed = list(csv.reader(io.StringIO(text)))
    assert parsed == rows
