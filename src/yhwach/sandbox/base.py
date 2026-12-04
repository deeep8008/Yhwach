"""Shared sandbox contract, result schema, and command-safety validation."""

from pathlib import Path
import shlex
from typing import Protocol

from pydantic import BaseModel

ALLOWED_EXECUTABLES: frozenset[str] = frozenset(
    {
        "pytest",
        "python",
        "python3",
        "uv",
        "ruff",
        "mypy",
        "node",
        "npm",
    }
)

FORBIDDEN_SHELL_TOKENS: tuple[str, ...] = (
    "&&",
    "||",
    ";",
    "|",
    ">",
    "<",
    "`",
    "$(",
    "\n",
    "\r",
)


class CommandSafetyError(ValueError):
    """Raised when a command fails allowlist or shell-injection validation."""


class CommandResult(BaseModel):
    """Structured output returned by any ExecutionBackend."""

    exit_code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    backend: str


class ExecutionBackend(Protocol):
    """Interface implemented by DockerBackend and LocalRestrictedBackend."""

    def run(self, command: str, repo_root: Path, timeout: float = 30.0) -> CommandResult:
        """Execute `command` safely inside `repo_root` with a hard timeout."""
        ...


def parse_and_validate_command(command: str) -> list[str]:
    """Parse a command string into argv tokens and enforce safety guardrails.

    Blocks shell chaining (`&&`, `;`, `|`), redirection, subshells, and
    executables outside the test/dev allowlist.
    """
    if not command or not command.strip():
        raise CommandSafetyError("Command cannot be empty.")

    for bad_token in FORBIDDEN_SHELL_TOKENS:
        if bad_token in command:
            raise CommandSafetyError(
                f"Forbidden shell operator '{bad_token.strip()}' in command."
            )

    try:
        args = shlex.split(command, posix=True)
    except ValueError as exc:
        raise CommandSafetyError(f"Malformed command quotes: {exc}") from exc

    if not args:
        raise CommandSafetyError("Command cannot be empty.")

    executable_name = Path(args[0]).stem.lower()
    if executable_name not in ALLOWED_EXECUTABLES:
        allowed = ", ".join(sorted(ALLOWED_EXECUTABLES))
        raise CommandSafetyError(
            f"Executable '{args[0]}' is not allowed. Permitted commands: {allowed}."
        )

    for arg in args[1:]:
        if ".." in Path(arg).parts:
            raise CommandSafetyError(
                f"Parent directory traversal ('..') is forbidden in argument '{arg}'."
            )

    return args
