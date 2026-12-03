"""Shared tool result contract and path-traversal security guardrails."""
from pathlib import Path
from pydantic import BaseModel


class PathTraversalError(ValueError):
    """Raised when a requested path escapes the repository root."""


class ToolResult(BaseModel):
    """Uniform response schema returned by every agent tool."""

    success: bool
    output: str = ""
    error: str | None = None


def resolve_safe_path(repo_root: Path, target_path: str) -> Path:
    """Resolve `target_path` inside `repo_root` and block directory escapes.

    Guards against relative traversal (`../../`), absolute-path overrides
    (where `Path / "/etc/passwd"` drops the prefix), null bytes, and symlinks
    pointing outside the repository root.
    """
    if not target_path or not target_path.strip():
        raise PathTraversalError("Path cannot be empty.")

    if "\x00" in target_path:
        raise PathTraversalError("Path contains illegal null byte.")

    resolved_root = repo_root.resolve()
    candidate = Path(target_path)

    # Even if candidate is absolute, joining and resolving lets us verify containment.
    resolved_target = (
        candidate.resolve() if candidate.is_absolute() else (resolved_root / candidate).resolve()
    )

    if not resolved_target.is_relative_to(resolved_root):
        raise PathTraversalError(
            f"Access denied: '{target_path}' resolves outside repository root '{resolved_root}'."
        )

    return resolved_target
