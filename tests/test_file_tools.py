"""Unit tests for path guardrails, read_file, and search_code."""

from pathlib import Path
import pytest

from yhwach.tools.base import PathTraversalError, resolve_safe_path
from yhwach.tools.code_search import search_code
from yhwach.tools.file_reader import read_file


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    """Create a realistic miniature Python repository for tool tests."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "cart.py").write_text(
        "def apply_discount(price: float, percent: float) -> float:\n"
        "    if percent == 0:\n"
        "        return price\n"
        "    return price - (price * percent / 100)\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "empty.py").write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Sample Repo\nDiscount helper.\n", encoding="utf-8")

    # Ignored directory that must never appear in search results
    (tmp_path / ".venv" / "lib").mkdir(parents=True)
    (tmp_path / ".venv" / "lib" / "dep.py").write_text(
        "def apply_discount(): pass\n", encoding="utf-8"
    )
    return tmp_path


class TestPathGuard:
    def test_allows_valid_relative_path(self, sample_repo: Path) -> None:
        resolved = resolve_safe_path(sample_repo, "src/cart.py")
        assert resolved == (sample_repo / "src" / "cart.py").resolve()

    def test_blocks_parent_traversal(self, sample_repo: Path) -> None:
        with pytest.raises(PathTraversalError):
            resolve_safe_path(sample_repo, "../outside.txt")

    def test_blocks_absolute_escape(self, sample_repo: Path, tmp_path: Path) -> None:
        outside = tmp_path.parent / "secret.txt"
        with pytest.raises(PathTraversalError):
            resolve_safe_path(sample_repo, str(outside))

    def test_blocks_null_byte_and_empty(self, sample_repo: Path) -> None:
        with pytest.raises(PathTraversalError):
            resolve_safe_path(sample_repo, "")
        with pytest.raises(PathTraversalError):
            resolve_safe_path(sample_repo, "src/cart.py\x00.txt")


class TestReadFile:
    def test_reads_numbered_lines(self, sample_repo: Path) -> None:
        res = read_file(sample_repo, "src/cart.py")
        assert res.success is True
        assert "1 | def apply_discount" in res.output
        assert "4 |     return price - (price * percent / 100)" in res.output

    def test_paginates_large_files(self, sample_repo: Path) -> None:
        big_file = sample_repo / "big.txt"
        big_file.write_text("\n".join(f"line_{i}" for i in range(1, 51)), encoding="utf-8")

        res = read_file(sample_repo, "big.txt", start_line=1, max_lines=10)
        assert res.success is True
        assert "lines 1-10 of 50" in res.output
        assert "start_line=11" in res.output
        assert "line_11" not in res.output

    def test_handles_empty_and_missing_and_binary(self, sample_repo: Path) -> None:
        empty_res = read_file(sample_repo, "src/empty.py")
        assert empty_res.success is True
        assert "empty" in empty_res.output

        missing_res = read_file(sample_repo, "nope.py")
        assert missing_res.success is False
        assert "not found" in (missing_res.error or "").lower()

        (sample_repo / "image.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
        bin_res = read_file(sample_repo, "image.bin")
        assert bin_res.success is False
        assert "binary" in (bin_res.error or "").lower()

    def test_blocks_traversal(self, sample_repo: Path) -> None:
        res = read_file(sample_repo, "../../etc/passwd")
        assert res.success is False
        assert "Access denied" in (res.error or "")


class TestSearchCode:
    def test_finds_matches_and_skips_ignored_dirs(self, sample_repo: Path) -> None:
        res = search_code(sample_repo, r"apply_discount")
        assert res.success is True
        assert "src/cart.py:1:" in res.output
        assert ".venv" not in res.output

    def test_filters_by_file_glob_and_case(self, sample_repo: Path) -> None:
        res = search_code(
            sample_repo, "discount", file_glob="*.md", case_sensitive=False
        )
        assert res.success is True
        assert "README.md:2:" in res.output
        assert "src/cart.py" not in res.output

    def test_handles_invalid_regex_cleanly(self, sample_repo: Path) -> None:
        res = search_code(sample_repo, "[unclosed")
        assert res.success is False
        assert "Invalid regex" in (res.error or "")

    def test_caps_max_results(self, sample_repo: Path) -> None:
        (sample_repo / "many.py").write_text("\n".join("hit = 1" for _ in range(20)))
        res = search_code(sample_repo, "hit", max_results=5)
        assert res.success is True
        assert "truncated at 5 matches" in res.output
