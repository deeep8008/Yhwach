"""Safe, paginated file inspection tool with line numbers and binary guards."""

from pathlib import Path

from yhwach.tools.base import PathTraversalError, ToolResult, resolve_safe_path

DEFAULT_MAX_LINES = 200


def read_file(
    repo_root: Path,
    path: str,
    start_line: int = 1,
    end_line: int | None = None,
    max_lines: int = DEFAULT_MAX_LINES,
) -> ToolResult:
    """Read a UTF-8 text file inside `repo_root` with 1-indexed line numbers."""
    try:
        target = resolve_safe_path(repo_root, path)
    except PathTraversalError as exc:
        return ToolResult(success=False, error=str(exc))

    if not target.exists():
        return ToolResult(success=False, error=f"File not found: '{path}'.")

    if not target.is_file():
        return ToolResult(success=False, error=f"Path is a directory, not a file: '{path}'.")

    if start_line < 1:
        return ToolResult(success=False, error="start_line must be >= 1.")

    if max_lines < 1:
        return ToolResult(success=False, error="max_lines must be >= 1.")

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:8192]:
        #b"\x00" in b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        # Returns: True!  (found \x00 right inside it!)
        return ToolResult(success=False, error=f"Cannot read binary file: '{path}'.")

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult(success=False, error=f"Cannot read non-UTF-8 file: '{path}'.")

    lines = text.splitlines()
    total_lines = len(lines)

    if total_lines == 0:
        return ToolResult(success=True, output=f"File '{path}' is empty (0 lines).")

    if start_line > total_lines:
        return ToolResult(
            success=False,
            error=f"start_line ({start_line}) exceeds total lines ({total_lines}) in '{path}'.",
        )

    requested_end = total_lines if end_line is None else min(end_line, total_lines)
    if requested_end < start_line:
        return ToolResult(
            success=False,
            error=f"end_line ({requested_end}) cannot be less than start_line ({start_line}).",
        )

    # Cap window size so a single read cannot flood the LLM context window.
    clamped_end = min(requested_end, start_line + max_lines - 1)
    selected = lines[start_line - 1 : clamped_end]

    width = len(str(clamped_end))
    formatted_lines = [
        f"{idx:>{width}} | {line}" for idx, line in enumerate(selected, start=start_line)
    ]

    header = f"File: {path} (lines {start_line}-{clamped_end} of {total_lines})"
    body = "\n".join(formatted_lines)

    if clamped_end < total_lines:
        footer = (
            f"\n... truncated ({total_lines - clamped_end} lines remaining). "
            f"Call read_file(path='{path}', start_line={clamped_end + 1}) to read more."
        )
        return ToolResult(success=True, output=f"{header}\n{body}{footer}")

    return ToolResult(success=True, output=f"{header}\n{body}")
