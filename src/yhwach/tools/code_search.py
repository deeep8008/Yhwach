"""Bounded regex code search tool that skips ignored build/env directories."""

import fnmatch
import os
import re
from pathlib import Path

from yhwach.tools.base import PathTraversalError, ToolResult, resolve_safe_path

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "dist",
        "build",
    }
)

MAX_LINE_PREVIEW = 200


def _is_binary_or_unreadable(file_path: Path) -> bool:
    """Return True if `file_path` has null bytes in the first 4KB or cannot be opened."""
    try:
        with file_path.open("rb") as fh:
            chunk = fh.read(4096)
        return b"\x00" in chunk
    except OSError:
        return True


def search_code(
    repo_root: Path,
    pattern: str,
    path: str = ".",
    file_glob: str | None = None,
    max_results: int = 50,
    case_sensitive: bool = True,
) -> ToolResult:
    """Search files inside `repo_root` matching regex `pattern`, bounded by `max_results`."""
    if not pattern:
        return ToolResult(success=False, error="Search pattern cannot be empty.")

    if max_results < 1:
        return ToolResult(success=False, error="max_results must be >= 1.")

    try:
        search_root = resolve_safe_path(repo_root, path)
    except PathTraversalError as exc:
        return ToolResult(success=False, error=str(exc))

    if not search_root.exists():
        return ToolResult(success=False, error=f"Search path not found: '{path}'.")

    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        return ToolResult(success=False, error=f"Invalid regex pattern '{pattern}': {exc}")

    resolved_repo = repo_root.resolve()
    matches: list[str] = []
    truncated = False

    def _scan_file(file_path: Path) -> None:
        nonlocal truncated
        if truncated:
            return

        resolved_file = file_path.resolve()
        if not resolved_file.is_relative_to(resolved_repo):
            return

        rel_posix = resolved_file.relative_to(resolved_repo).as_posix()
        if file_glob and not (
            fnmatch.fnmatch(file_path.name, file_glob) or fnmatch.fnmatch(rel_posix, file_glob)
        ):
            return

        if _is_binary_or_unreadable(file_path):
            return

        try:
            content = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return

        for line_no, line in enumerate(content.splitlines(), start=1):
            if compiled.search(line):
                preview = line.strip()
                if len(preview) > MAX_LINE_PREVIEW:
                    preview = preview[:MAX_LINE_PREVIEW] + "..."
                matches.append(f"{rel_posix}:{line_no}: {preview}")
                if len(matches) >= max_results:
                    truncated = True
                    return

    if search_root.is_file():
        _scan_file(search_root)
    else:
        for dirpath, dirnames, filenames in os.walk(search_root, followlinks=False):
            # Prune ignored directories in-place so os.walk never descends into them.
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            for filename in sorted(filenames):
                _scan_file(Path(dirpath) / filename)
                if truncated:
                    break
            if truncated:
                break

    if not matches:
        return ToolResult(success=True, output=f"No matches found for '{pattern}' in '{path}'.")

    output = "\n".join(matches)
    if truncated:
        output += f"\n... truncated at {max_results} matches. Narrow `path` or `file_glob`."

    return ToolResult(success=True, output=output)
