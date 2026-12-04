"""Docker-isolated command execution backend."""

from pathlib import Path
import subprocess
import uuid

from yhwach.sandbox.base import CommandResult, parse_and_validate_command


def is_docker_available(timeout: float = 3.0) -> bool:
    """Return True if the Docker CLI and daemon are responsive."""
    try:
        proc = subprocess.run(
            ["docker", "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
        return proc.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False


class DockerBackend:
    """Runs commands inside a disposable, network-isolated Docker container."""

    def __init__(self, image: str = "yhwach-sandbox:latest") -> None:
        self.image = image

    def build_docker_args(
        self,
        args: list[str],
        repo_root: Path,
        container_name: str,
    ) -> list[str]:
        """Build the `docker run` CLI command with strict isolation flags."""
        # Docker bind mounts require POSIX-style forward slashes even on Windows.
        host_mount = repo_root.resolve().as_posix()

        return [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--network",
            "none",
            "--memory",
            "256m",
            "--cpus",
            "1",
            "--pids-limit",
            "64",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-v",
            f"{host_mount}:/workspace",
            "-w",
            "/workspace",
            self.image,
            *args,
        ]

    def run(self, command: str, repo_root: Path, timeout: float = 30.0) -> CommandResult:
        """Run `command` inside an isolated container, forcefully removing it on timeout."""
        args = parse_and_validate_command(command)
        container_name = f"yhwach_sandbox_{uuid.uuid4().hex[:12]}"
        docker_cmd = self.build_docker_args(args, repo_root, container_name)

        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            return CommandResult(
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                timed_out=False,
                backend="docker",
            )
        except subprocess.TimeoutExpired as exc:
            # Killing the local `docker run` CLI does not stop the container inside the daemon.
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5.0,
                check=False,
            )
            stdout_text = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr_text = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            return CommandResult(
                exit_code=-1,
                stdout=stdout_text,
                stderr=stderr_text,
                timed_out=True,
                backend="docker",
            )
