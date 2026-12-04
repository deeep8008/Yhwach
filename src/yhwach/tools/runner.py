"""Sandboxed command execution tool (`run_command`) for verifying fixes."""

from pathlib import Path

from yhwach.sandbox.base import CommandResult, CommandSafetyError, ExecutionBackend
from yhwach.sandbox.docker_backend import DockerBackend, is_docker_available
from yhwach.sandbox.local_backend import LocalRestrictedBackend
from yhwach.tools.base import ToolResult

MAX_OUTPUT_CHARS = 8000


def _truncate_output(text: str, max_chars: int = MAX_OUTPUT_CHARS) -> str:
    """Keep the tail of long command output (where pytest failure summaries live)."""
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return f"... [{omitted} characters omitted from start] ...\n{text[-max_chars:]}"


def select_backend(prefer_docker: bool = True) -> ExecutionBackend:
    """Return DockerBackend if Docker daemon is responsive, otherwise LocalRestrictedBackend."""
    if prefer_docker and is_docker_available():
        return DockerBackend()
    return LocalRestrictedBackend()


def run_command(
    repo_root: Path,
    command: str,
    timeout: float = 30.0,
    backend: ExecutionBackend | None = None,
) -> ToolResult:
    """Execute a validated test/lint command inside `repo_root` and format output."""
    if timeout <= 0:
        return ToolResult(success=False, error="timeout must be > 0.")

    chosen_backend = backend if backend is not None else select_backend()

    try:
        result: CommandResult = chosen_backend.run(
            command=command,
            repo_root=repo_root,
            timeout=timeout,
        )
    except CommandSafetyError as exc:
        return ToolResult(success=False, error=str(exc))
    except OSError as exc:
        return ToolResult(success=False, error=f"Failed to execute command: {exc}")

    parts: list[str] = [f"[backend={result.backend} | exit_code={result.exit_code}]"]
    if result.stdout.strip():
        parts.append(f"STDOUT:\n{result.stdout.strip()}")
    if result.stderr.strip():
        parts.append(f"STDERR:\n{result.stderr.strip()}")

    combined_output = _truncate_output("\n\n".join(parts))

    if result.timed_out:
        return ToolResult(
            success=False,
            output=combined_output,
            error=f"Command timed out after {timeout}s and was terminated.",
        )

    return ToolResult(success=True, output=combined_output)
