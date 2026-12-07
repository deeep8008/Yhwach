"""FastMCP server exposing yhwach's 5 sandboxed codebase tools."""

from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from yhwach.sandbox.base import ExecutionBackend
from yhwach.tools.code_search import search_code
from yhwach.tools.file_reader import read_file
from yhwach.tools.patcher import apply_patch, write_file
from yhwach.tools.runner import run_command, select_backend


def create_mcp_server(
    repo_root: Path,
    backend: ExecutionBackend | None = None,
) -> FastMCP:
    """Create a FastMCP server bound strictly to `repo_root`."""
    resolved_root = repo_root.resolve()
    chosen_backend = backend if backend is not None else select_backend()
    mcp = FastMCP("yhwach")

    @mcp.tool(
        name="search_code",
        description="Search files in the repository using regex while skipping .venv/.git and binaries.",
    )
    def mcp_search_code(
        pattern: str,
        path: str = ".",
        file_glob: str | None = None,
        case_sensitive: bool = True,
    ) -> dict[str, Any]:
        return search_code(
            repo_root=resolved_root,
            pattern=pattern,
            path=path,
            file_glob=file_glob,
            case_sensitive=case_sensitive,
        ).model_dump()

    @mcp.tool(
        name="read_file",
        description="Read a UTF-8 file inside the repository with line numbers (paginated).",
    )
    def mcp_read_file(
        path: str,
        start_line: int = 1,
        end_line: int | None = None,
    ) -> dict[str, Any]:
        return read_file(
            repo_root=resolved_root,
            path=path,
            start_line=start_line,
            end_line=end_line,
        ).model_dump()

    @mcp.tool(
        name="apply_patch",
        description="Apply Search/Replace patch blocks to an existing file with Python AST syntax verification.",
    )
    def mcp_apply_patch(path: str, patch: str) -> dict[str, Any]:
        return apply_patch(
            repo_root=resolved_root,
            path=path,
            patch=patch,
        ).model_dump()

    @mcp.tool(
        name="write_file",
        description="Create a new UTF-8 file (or overwrite if overwrite=True) with Python AST syntax verification.",
    )
    def mcp_write_file(path: str, content: str, overwrite: bool = False) -> dict[str, Any]:
        return write_file(
            repo_root=resolved_root,
            path=path,
            content=content,
            overwrite=overwrite,
        ).model_dump()

    @mcp.tool(
        name="run_command",
        description="Execute a safe test or lint command (e.g. pytest) inside the sandbox.",
    )
    def mcp_run_command(command: str, timeout: float = 30.0) -> dict[str, Any]:
        return run_command(
            repo_root=resolved_root,
            command=command,
            timeout=timeout,
            backend=chosen_backend,
        ).model_dump()

    return mcp


def run_mcp_server(
    repo_root: Path,
    backend: ExecutionBackend | None = None,
) -> None:
    """Start the FastMCP server over stdio for Cursor / Claude Desktop integration."""
    server = create_mcp_server(repo_root=repo_root, backend=backend)
    server.run()
