from src.solution import match_glob


def test_glob_directory_boundaries():
    assert match_glob("src/*.py", "src/app.py") is True
    assert match_glob("src/*.py", "src/sub/app.py") is False
    assert match_glob("src/**/*.py", "src/app.py") is True
    assert match_glob("src/**/*.py", "src/a/b/app.py") is True
    assert match_glob("tests/test_?.py", "tests/test_1.py") is True
    assert match_glob("tests/test_?.py", "tests/test_12.py") is False
