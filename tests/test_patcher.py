"""Unit tests for the Search/Replace patch engine (`apply_patch`)."""

from pathlib import Path
import pytest

from yhwach.tools.patcher import apply_patch, write_file


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "cart.py").write_bytes(
        b"def apply_discount(price: float, percent: float) -> float:\n"
        b"    return price / percent\n"
    )
    return tmp_path


class TestApplyPatch:
    def test_applies_single_search_replace_block(self, sample_repo: Path) -> None:
        patch = (
            "<<<<<<< SEARCH\n"
            "    return price / percent\n"
            "=======\n"
            "    if percent == 0:\n"
            "        return price\n"
            "    return price - (price * percent / 100)\n"
            ">>>>>>> REPLACE"
        )
        res = apply_patch(sample_repo, "src/cart.py", patch)
        assert res.success is True
        assert "1 patch block(s)" in res.output

        new_text = (sample_repo / "src" / "cart.py").read_text(encoding="utf-8")
        assert "if percent == 0:" in new_text
        assert "price / percent" not in new_text

    def test_applies_multiple_blocks_atomically(self, sample_repo: Path) -> None:
        (sample_repo / "src" / "math_ops.py").write_bytes(
            b"def add(a, b):\n    return a - b\n\ndef mul(a, b):\n    return a + b\n"
        )
        patch = (
            "<<<<<<< SEARCH\n"
            "def add(a, b):\n"
            "    return a - b\n"
            "=======\n"
            "def add(a, b):\n"
            "    return a + b\n"
            ">>>>>>> REPLACE\n"
            "<<<<<<< SEARCH\n"
            "def mul(a, b):\n"
            "    return a + b\n"
            "=======\n"
            "def mul(a, b):\n"
            "    return a * b\n"
            ">>>>>>> REPLACE"
        )
        res = apply_patch(sample_repo, "src/math_ops.py", patch)
        assert res.success is True
        assert "2 patch block(s)" in res.output

        content = (sample_repo / "src" / "math_ops.py").read_text(encoding="utf-8")
        assert "return a + b" in content
        assert "return a * b" in content

    def test_does_not_partially_write_if_second_block_fails(self, sample_repo: Path) -> None:
        original = "def add(a, b):\n    return a - b\n"
        target = sample_repo / "src" / "partial.py"
        target.write_bytes(original.encode("utf-8"))

        patch = (
            "<<<<<<< SEARCH\n"
            "    return a - b\n"
            "=======\n"
            "    return a + b\n"
            ">>>>>>> REPLACE\n"
            "<<<<<<< SEARCH\n"
            "nonexistent line\n"
            "=======\n"
            "replacement\n"
            ">>>>>>> REPLACE"
        )
        res = apply_patch(sample_repo, "src/partial.py", patch)
        assert res.success is False
        assert "block #2" in (res.error or "")
        assert target.read_bytes().decode("utf-8") == original

    def test_preserves_windows_crlf_and_unix_lf(self, sample_repo: Path) -> None:
        crlf_file = sample_repo / "src" / "win.py"
        crlf_file.write_bytes(b"x = 1\r\ny = 2\r\n")

        lf_file = sample_repo / "src" / "unix.py"
        lf_file.write_bytes(b"x = 1\ny = 2\n")

        patch = "<<<<<<< SEARCH\nx = 1\n=======\nx = 10\n>>>>>>> REPLACE"

        res_win = apply_patch(sample_repo, "src/win.py", patch)
        assert res_win.success is True
        win_bytes = crlf_file.read_bytes()
        assert win_bytes == b"x = 10\r\ny = 2\r\n"
        assert b"\r\r\n" not in win_bytes

        res_unix = apply_patch(sample_repo, "src/unix.py", patch)
        assert res_unix.success is True
        unix_bytes = lf_file.read_bytes()
        assert unix_bytes == b"x = 10\ny = 2\n"
        assert b"\r\n" not in unix_bytes

    def test_rejects_ambiguous_duplicate_matches_with_line_numbers(
        self, sample_repo: Path
    ) -> None:
        dup_file = sample_repo / "src" / "dup.py"
        dup_file.write_bytes(b"def f1():\n    return 0\n\ndef f2():\n    return 0\n")

        patch = "<<<<<<< SEARCH\n    return 0\n=======\n    return 1\n>>>>>>> REPLACE"
        res = apply_patch(sample_repo, "src/dup.py", patch)
        assert res.success is False
        assert "Ambiguous match" in (res.error or "")
        assert "2, 5" in (res.error or "")

    def test_rejects_python_syntax_error_before_writing(self, sample_repo: Path) -> None:
        original = (sample_repo / "src" / "cart.py").read_bytes()
        bad_patch = (
            "<<<<<<< SEARCH\n"
            "    return price / percent\n"
            "=======\n"
            "    if percent == 0\n"  # Missing colon!
            "        return price\n"
            ">>>>>>> REPLACE"
        )
        res = apply_patch(sample_repo, "src/cart.py", bad_patch)
        assert res.success is False
        assert "SyntaxError" in (res.error or "")
        assert (sample_repo / "src" / "cart.py").read_bytes() == original

    def test_skips_ast_check_for_non_python_files(self, sample_repo: Path) -> None:
        js_file = sample_repo / "app.js"
        js_file.write_bytes(b"const x = 1;\n")

        patch = "<<<<<<< SEARCH\nconst x = 1;\n=======\nconst x = 2;\n>>>>>>> REPLACE"
        res = apply_patch(sample_repo, "app.js", patch)
        assert res.success is True
        assert js_file.read_bytes() == b"const x = 2;\n"

    def test_rejects_malformed_patch_and_traversal(self, sample_repo: Path) -> None:
        bad = apply_patch(sample_repo, "src/cart.py", "<<<<<<< SEARCH\nfoo\n")
        assert bad.success is False
        assert "Unclosed" in (bad.error or "")

        escape = apply_patch(
            sample_repo,
            "../../outside.py",
            "<<<<<<< SEARCH\na\n=======\nb\n>>>>>>> REPLACE",
        )
        assert escape.success is False
        assert "Access denied" in (escape.error or "")


class TestWriteFile:
    def test_creates_new_file_with_parent_dirs(self, sample_repo: Path) -> None:
        res = write_file(sample_repo, "src/nested/helper.py", "def ok():\n    return True\n")
        assert res.success is True
        assert "Created" in res.output
        assert (sample_repo / "src" / "nested" / "helper.py").read_text(encoding="utf-8") == (
            "def ok():\n    return True\n"
        )

    def test_refuses_overwrite_unless_explicit(self, sample_repo: Path) -> None:
        refused = write_file(sample_repo, "src/cart.py", "x = 1\n")
        assert refused.success is False
        assert "already exists" in (refused.error or "")

        allowed = write_file(sample_repo, "src/cart.py", "x = 1\n", overwrite=True)
        assert allowed.success is True
        assert "Overwrote" in allowed.output
        assert (sample_repo / "src" / "cart.py").read_text(encoding="utf-8") == "x = 1\n"

    def test_rejects_syntax_error_and_path_traversal(self, sample_repo: Path) -> None:
        bad = write_file(sample_repo, "src/broken.py", "def broken(\n")
        assert bad.success is False
        assert "SyntaxError" in (bad.error or "")
        assert not (sample_repo / "src" / "broken.py").exists()

        escape = write_file(sample_repo, "../../outside.py", "x = 1\n")
        assert escape.success is False
        assert "Access denied" in (escape.error or "")
