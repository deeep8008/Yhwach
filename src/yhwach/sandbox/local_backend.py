"""Restricted local subprocess fallback for environments without Docker."""

import os
from pathlib import Path
import subprocess
import sys

import psutil

from yhwach.sandbox.base import CommandResult, parse_and_validate_command

SAFE_ENV_KEYS: tuple[str, ...] = (
    "PATH",
    "SYSTEMROOT",
    "COMSPEC",
    "TEMP",
    "TMP",
    "HOME",
    "USERPROFILE",
    "LANG",
    "LC_ALL",
)


def _build_safe_env() -> dict[str, str]:
    """Create a minimal environment dictionary, stripping API keys and secrets."""
    safe_env: dict[str, str] = {}
    for key in SAFE_ENV_KEYS:
        value = os.environ.get(key)
        if value is not None:
            safe_env[key] = value

    safe_env["PYTHONDONTWRITEBYTECODE"] = "1"
    safe_env["PYTHONUTF8"] = "1"
    return safe_env


def _find_repo_python(repo_root: Path) -> str | None:
    """Return the target repo's venv Python path if present, without resolving symlinks."""
    # Do not call .resolve() on venv python executables: Python relies on the venv
    # symlink path (`argv[0]`) to locate `pyvenv.cfg` and site-packages.
    for venv_name in (".venv", "venv"):
        for rel in (("Scripts", "python.exe"), ("bin", "python")):
            candidate = repo_root / venv_name / rel[0] / rel[1]
            if candidate.is_file():
                return str(candidate)
    return None


def _resolve_local_argv(args: list[str], repo_root: Path) -> list[str]:
    """Map `python` / `pytest` to the target repo's venv first, else active interpreter."""
    exe = Path(args[0]).stem.lower()
    if exe not in {"python", "python3", "pytest"}:
        return args

    python_bin = _find_repo_python(repo_root) or sys.executable
    if exe == "pytest":
        return [python_bin, "-m", "pytest", *args[1:]]
    return [python_bin, *args[1:]]


def _kill_process_tree(pid: int) -> None:
    """Terminate a process and all child processes cleanly on Windows and Linux."""
    try:
        parent = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return

    children = parent.children(recursive=True)
    for child in children:
        try:
            child.kill()
        except psutil.NoSuchProcess:
            pass

    try:
        parent.kill()
    except psutil.NoSuchProcess:
        pass

    psutil.wait_procs([*children, parent], timeout=3.0)


class LocalRestrictedBackend:
    """Fallback runner using shell=False, stripped env vars, and process-tree kill."""

    def run(self, command: str, repo_root: Path, timeout: float = 30.0) -> CommandResult:
        """Execute `command` inside `repo_root` with strict timeout and env isolation."""
        args = parse_and_validate_command(command)
        safe_cwd = repo_root.resolve()
        resolved_args = _resolve_local_argv(args, safe_cwd)
        safe_env = _build_safe_env()

        proc = subprocess.Popen(
            resolved_args,
            cwd=safe_cwd,
            env=safe_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
        )

        try:
            stdout_text, stderr_text = proc.communicate(timeout=timeout)
            return CommandResult(
                exit_code=proc.returncode,
                stdout=stdout_text,
                stderr=stderr_text,
                timed_out=False,
                backend="local",
            )
        except subprocess.TimeoutExpired:
            _kill_process_tree(proc.pid)
            stdout_text, stderr_text = proc.communicate()
            return CommandResult(
                exit_code=-1,
                stdout=stdout_text,
                stderr=stderr_text,
                timed_out=True,
                backend="local",
            )
