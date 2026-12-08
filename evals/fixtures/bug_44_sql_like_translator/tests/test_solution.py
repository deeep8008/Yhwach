from src.solution import like_match


def test_sql_like_matching():
    assert like_match("file.txt", "file.txt") is True
    assert like_match("fileXtxt", "file.txt") is False
    assert like_match("line1\nline2", "line1%line2") is True
    assert like_match("AbC_1", "abc__1", case_sensitive=False) is True
