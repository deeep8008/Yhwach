from src.solution import parse_csv_line


def test_handles_quoted_commas():
    row = '101,"Doe, Jane",admin'
    assert parse_csv_line(row) == ["101", "Doe, Jane", "admin"]


def test_handles_escaped_quotes_and_empty_fields():
    row = '42,"He said ""hi""",'
    assert parse_csv_line(row) == ["42", 'He said "hi"', ""]
