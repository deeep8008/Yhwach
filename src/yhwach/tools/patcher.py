"""Surgical Search/Replace code editor with line-ending preservation and Python AST checks."""

import ast
from dataclasses import dataclass
from pathlib import Path

from yhwach.tools.base import PathTraversalError, ToolResult, resolve_safe_path

SEARCH_MARKER = "<<<<<<< SEARCH"
DIVIDER_MARKER = "======="
REPLACE_MARKER = ">>>>>>> REPLACE"


@dataclass
class PatchBlock:
    """One SEARCH -> REPLACE block parsed from an AI patch."""

    search: str
    replace: str


def _parse_patch_blocks(patch_text: str) -> list[PatchBlock]:
    """Parse one or more SEARCH/REPLACE blocks into structured PatchBlock items."""
    normalized = patch_text.replace("\r\n", "\n")
    lines = normalized.split("\n")

    blocks: list[PatchBlock] = []
    state = "outside"
    search_lines: list[str] = []
    replace_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        if state == "outside":
            if stripped == SEARCH_MARKER:
                state = "in_search"
                search_lines = []
                replace_lines = []
        elif state == "in_search":
            if stripped == DIVIDER_MARKER:
                state = "in_replace"
            elif stripped == SEARCH_MARKER:
                raise ValueError(f"Unexpected '{SEARCH_MARKER}' before '{DIVIDER_MARKER}'.")
            else:
                search_lines.append(line)
        elif state == "in_replace":
            if stripped == REPLACE_MARKER:
                search_block = "\n".join(search_lines)
                if not search_block:
                    raise ValueError("SEARCH block cannot be empty.")
                blocks.append(
                    PatchBlock(
                        search=search_block,
                        replace="\n".join(replace_lines),
                    )
                )
                state = "outside"
            elif stripped == DIVIDER_MARKER:
                raise ValueError(f"Unexpected '{DIVIDER_MARKER}' inside REPLACE section.")
            else:
                replace_lines.append(line)

    if state != "outside":
        raise ValueError(
            f"Unclosed patch block: expected '{SEARCH_MARKER} ... {DIVIDER_MARKER} ... {REPLACE_MARKER}'."
        )

    if not blocks:
        raise ValueError(
            f"No valid patch blocks found. Wrap edits with '{SEARCH_MARKER}', '{DIVIDER_MARKER}', and '{REPLACE_MARKER}'."
        )

    return blocks


def _check_python_syntax(target: Path, text: str, action: str) -> ToolResult | None:
    """Validate Python AST syntax before writing `.py` files."""
    if target.suffix != ".py":
        return None
    try:
        ast.parse(text)
    except SyntaxError as exc:
        return ToolResult(
            success=False,
            error=f"{action} rejected (Python SyntaxError on line {exc.lineno}): {exc.msg}",
        )
    return None


def _find_match_lines(text: str, needle: str) -> list[int]:
    """Return 1-indexed starting line numbers for every occurrence of `needle` in `text`."""
    match_lines: list[int] = []
    start = 0

    while True:
        idx = text.find(needle, start)
        if idx == -1:
            break
        line_no = text.count("\n", 0, idx) + 1
        match_lines.append(line_no)
        start = idx + len(needle)

    return match_lines


def apply_patch(repo_root: Path, path: str, patch: str) -> ToolResult:
    """Apply Search/Replace blocks to a UTF-8 file inside `repo_root`.

    Validates all blocks in memory first (rejecting zero matches, ambiguous
    duplicate matches, and broken Python syntax) before touching disk.
    """
    try:
        target = resolve_safe_path(repo_root, path)
    except PathTraversalError as exc:
        return ToolResult(success=False, error=str(exc))

    if not target.exists():
        return ToolResult(success=False, error=f"File not found: '{path}'.")

    if not target.is_file():
        return ToolResult(success=False, error=f"Path is a directory, not a file: '{path}'.")

    try:
        blocks = _parse_patch_blocks(patch)
    except ValueError as exc:
        return ToolResult(success=False, error=str(exc))

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:8192]:
        return ToolResult(success=False, error=f"Cannot patch binary file: '{path}'.")

    try:
        original_raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult(success=False, error=f"Cannot patch non-UTF-8 file: '{path}'.")

    # Remember file's line ending style so Windows CRLF files stay CRLF (and LF stays LF).
    uses_crlf = "\r\n" in original_raw
    updated = original_raw.replace("\r\n", "\n")

    for block_num, block in enumerate(blocks, start=1):
        match_lines = _find_match_lines(updated, block.search)

        if not match_lines:
            return ToolResult(
                success=False,
                error=(
                    f"Patch block #{block_num} did not match anything in '{path}'. "
                    "Read the file again and make sure indentation and context match exactly."
                ),
            )

        if len(match_lines) > 1:
            lines_str = ", ".join(str(line) for line in match_lines)
            return ToolResult(
                success=False,
                error=(
                    f"Ambiguous match in block #{block_num}: matched {len(match_lines)} "
                    f"locations in '{path}' (lines {lines_str}). Include more surrounding lines."
                ),
            )

        updated = updated.replace(block.search, block.replace, 1)

    syntax_error = _check_python_syntax(target, updated, "Patch")
    if syntax_error is not None:
        return syntax_error

    final_text = updated.replace("\n", "\r\n") if uses_crlf else updated
    # Write UTF-8 bytes directly so Windows does not double-convert \r\n -> \r\r\n.
    target.write_bytes(final_text.encode("utf-8"))

    return ToolResult(
        success=True,
        output=f"Successfully applied {len(blocks)} patch block(s) to '{path}'.",
    )


def write_file(
    repo_root: Path,
    path: str,
    content: str,
    overwrite: bool = False,
) -> ToolResult:
    """Create a new UTF-8 file (or overwrite when requested) inside `repo_root`."""
    try:
        target = resolve_safe_path(repo_root, path)
    except PathTraversalError as exc:
        return ToolResult(success=False, error=str(exc))

    existed = target.exists()
    if existed:
        if target.is_dir():
            return ToolResult(success=False, error=f"Path is a directory, not a file: '{path}'.")
        if not overwrite:
            return ToolResult(
                success=False,
                error=(
                    f"File already exists: '{path}'. "
                    "Use `apply_patch` for edits or pass overwrite=True."
                ),
            )

    normalized = content.replace("\r\n", "\n")
    syntax_error = _check_python_syntax(target, normalized, "Write")
    if syntax_error is not None:
        return syntax_error

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(normalized.encode("utf-8"))

    line_count = len(normalized.splitlines())
    verb = "Overwrote" if existed else "Created"
    return ToolResult(
        success=True,
        output=f"{verb} '{path}' ({line_count} line(s)).",
    )
