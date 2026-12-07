"""Pydantic argument schemas, OpenAI tool definitions, and safe tool dispatcher."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from yhwach.sandbox.base import ExecutionBackend
from yhwach.tools.base import ToolResult
from yhwach.tools.code_search import search_code
from yhwach.tools.file_reader import read_file
from yhwach.tools.patcher import apply_patch, write_file
from yhwach.tools.runner import run_command


class SearchCodeArgs(BaseModel):
    pattern: str = Field(..., description="Regex pattern to search for across the repository.")
    path: str = Field(default=".", description="Relative folder or file path to search within.")
    file_glob: str | None = Field(default=None, description="Optional filename filter like '*.py'.")
    case_sensitive: bool = Field(default=True, description="Whether regex matching is case-sensitive.")


class ReadFileArgs(BaseModel):
    path: str = Field(..., description="Relative path to the file inside the repository.")
    start_line: int = Field(default=1, description="1-indexed line number to start reading from.")
    end_line: int | None = Field(default=None, description="Optional 1-indexed ending line number.")


class ApplyPatchArgs(BaseModel):
    path: str = Field(..., description="Relative path to the file to edit.")
    patch: str = Field(
        ...,
        description=(
            "One or more Search/Replace blocks formatted strictly as:\n"
            "<<<<<<< SEARCH\n<exact old lines>\n=======\n<new lines>\n>>>>>>> REPLACE"
        ),
    )


class WriteFileArgs(BaseModel):
    path: str = Field(..., description="Relative path to create or overwrite inside the repository.")
    content: str = Field(..., description="Complete UTF-8 content to write to the file.")
    overwrite: bool = Field(
        default=False,
        description="Set True only to replace an existing file; prefer `apply_patch` for edits.",
    )


class RunCommandArgs(BaseModel):
    command: str = Field(
        ...,
        description="Test or lint command to execute (e.g. 'pytest' or 'python -m pytest -v').",
    )


TOOL_MODELS: dict[str, tuple[type[BaseModel], str]] = {
    "search_code": (
        SearchCodeArgs,
        "Search repository files using regex while skipping .venv/.git and binary files.",
    ),
    "read_file": (
        ReadFileArgs,
        "Read a UTF-8 file with line numbers (paginated up to 200 lines per call).",
    ),
    "apply_patch": (
        ApplyPatchArgs,
        "Apply surgical Search/Replace block edits to an existing file with Python AST verification.",
    ),
    "write_file": (
        WriteFileArgs,
        "Create a new file (or overwrite when overwrite=True) with Python AST syntax verification.",
    ),
    "run_command": (
        RunCommandArgs,
        "Run a safe test or lint command (e.g. pytest) inside the sandboxed environment.",
    ),
}


def get_openai_tool_schemas() -> list[dict[str, Any]]:
    """Build OpenAI function-calling tool schemas directly from Pydantic models."""
    schemas: list[dict[str, Any]] = []
    for name, (model_cls, description) in TOOL_MODELS.items():
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": model_cls.model_json_schema(),
                },
            }
        )
    return schemas


def dispatch_tool(
    repo_root: Path,
    name: str,
    raw_args: dict[str, Any],
    backend: ExecutionBackend | None = None,
    command_timeout: float = 30.0,
) -> ToolResult:
    """Validate tool arguments with Pydantic and execute the requested tool safely."""
    if name not in TOOL_MODELS:
        available = ", ".join(TOOL_MODELS.keys())
        return ToolResult(
            success=False,
            error=f"Unknown tool '{name}'. Available tools: {available}.",
        )

    model_cls, _ = TOOL_MODELS[name]
    try:
        validated = model_cls.model_validate(raw_args)
    except ValidationError as exc:
        return ToolResult(
            success=False,
            error=f"Invalid arguments for tool '{name}': {exc}",
        )

    if isinstance(validated, SearchCodeArgs):
        return search_code(
            repo_root=repo_root,
            pattern=validated.pattern,
            path=validated.path,
            file_glob=validated.file_glob,
            case_sensitive=validated.case_sensitive,
        )
    if isinstance(validated, ReadFileArgs):
        return read_file(
            repo_root=repo_root,
            path=validated.path,
            start_line=validated.start_line,
            end_line=validated.end_line,
        )
    if isinstance(validated, ApplyPatchArgs):
        return apply_patch(
            repo_root=repo_root,
            path=validated.path,
            patch=validated.patch,
        )
    if isinstance(validated, WriteFileArgs):
        return write_file(
            repo_root=repo_root,
            path=validated.path,
            content=validated.content,
            overwrite=validated.overwrite,
        )
    if isinstance(validated, RunCommandArgs):
        return run_command(
            repo_root=repo_root,
            command=validated.command,
            timeout=command_timeout,
            backend=backend,
        )

    return ToolResult(success=False, error=f"Unhandled tool '{name}'.")
