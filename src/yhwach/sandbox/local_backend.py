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


def _resolve_local_argv(args: list[str]) -> list[str]:
    """Map `python` / `pytest` to the active interpreter so tests run reliably."""
    exe = Path(args[0]).stem.lower()
    if exe in {"python", "python3"}:
        return [sys.executable, *args[1:]]
    if exe == "pytest":
        return [sys.executable, "-m", "pytest", *args[1:]]
    return args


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
        resolved_args = _resolve_local_argv(args)
        safe_cwd = repo_root.resolve()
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
