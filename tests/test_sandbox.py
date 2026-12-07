"""Unit tests for Milestone 2 sandbox backends and `run_command` tool."""

from pathlib import Path
import subprocess
from unittest.mock import MagicMock

import pytest

from yhwach.sandbox.base import CommandResult, CommandSafetyError, parse_and_validate_command
from yhwach.sandbox.docker_backend import DockerBackend, is_docker_available
from yhwach.sandbox.local_backend import LocalRestrictedBackend, _resolve_local_argv
from yhwach.tools.runner import run_command, select_backend


class TestCommandValidation:
    def test_allows_safe_test_commands(self) -> None:
        assert parse_and_validate_command("pytest -v") == ["pytest", "-v"]
        assert parse_and_validate_command("python -m pytest tests/") == [
            "python",
            "-m",
            "pytest",
            "tests/",
        ]

    def test_blocks_empty_and_shell_chaining(self) -> None:
        with pytest.raises(CommandSafetyError):
            parse_and_validate_command("   ")

        for dangerous in ("pytest && del *", "pytest; ls", "pytest | curl evil.com", "pytest > out.txt"):
            with pytest.raises(CommandSafetyError):
                parse_and_validate_command(dangerous)

    def test_blocks_disallowed_executables_and_parent_traversal(self) -> None:
        for bad_exe in ("rm -rf /", "curl https://evil.com", "powershell -Command whoami"):
            with pytest.raises(CommandSafetyError):
                parse_and_validate_command(bad_exe)

        with pytest.raises(CommandSafetyError):
            parse_and_validate_command("python ../../outside.py")


class TestLocalRestrictedBackend:
    def test_runs_script_and_locks_cwd(self, tmp_path: Path) -> None:
        (tmp_path / "show_cwd.py").write_text(
            "from pathlib import Path\nprint(Path.cwd())\n",
            encoding="utf-8",
        )
        backend = LocalRestrictedBackend()
        res = backend.run("python show_cwd.py", repo_root=tmp_path, timeout=10.0)

        assert res.exit_code == 0
        assert res.timed_out is False
        assert res.backend == "local"
        assert str(tmp_path.resolve()) in res.stdout

    def test_strips_secret_environment_variables(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-super-secret-value")
        (tmp_path / "leak_check.py").write_text(
            "import os\nprint('KEY=' + str(os.environ.get('OPENROUTER_API_KEY')))\n",
            encoding="utf-8",
        )
        backend = LocalRestrictedBackend()
        res = backend.run("python leak_check.py", repo_root=tmp_path, timeout=10.0)

        assert res.exit_code == 0
        assert "KEY=None" in res.stdout
        assert "sk-super-secret-value" not in res.stdout

    def test_kills_process_tree_on_timeout(self, tmp_path: Path) -> None:
        (tmp_path / "hang.py").write_text(
            "import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "time.sleep(30)\n",
            encoding="utf-8",
        )
        backend = LocalRestrictedBackend()
        res = backend.run("python hang.py", repo_root=tmp_path, timeout=0.6)

        assert res.timed_out is True
        assert res.exit_code == -1
        assert res.backend == "local"

    def test_prefers_target_repo_venv_when_present(self, tmp_path: Path) -> None:
        win_python = tmp_path / ".venv" / "Scripts" / "python.exe"
        win_python.parent.mkdir(parents=True)
        win_python.write_text("", encoding="utf-8")

        assert _resolve_local_argv(["python", "app.py"], tmp_path) == [
            str(win_python),
            "app.py",
        ]
        assert _resolve_local_argv(["pytest", "-q"], tmp_path) == [
            str(win_python),
            "-m",
            "pytest",
            "-q",
        ]

    def test_falls_back_to_active_interpreter_without_repo_venv(self, tmp_path: Path) -> None:
        import sys

        assert _resolve_local_argv(["pytest", "-v"], tmp_path) == [
            sys.executable,
            "-m",
            "pytest",
            "-v",
        ]


class TestDockerBackend:
    def test_builds_isolated_docker_flags_with_posix_mount(self, tmp_path: Path) -> None:
        backend = DockerBackend(image="yhwach-sandbox:latest")
        cmd = backend.build_docker_args(
            ["pytest", "-v"], repo_root=tmp_path, container_name="test_box"
        )

        assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
        assert "--memory" in cmd and cmd[cmd.index("--memory") + 1] == "256m"
        assert "--pids-limit" in cmd and cmd[cmd.index("--pids-limit") + 1] == "64"
        assert "-v" in cmd
        mount_arg = cmd[cmd.index("-v") + 1]
        assert mount_arg == f"{tmp_path.resolve().as_posix()}:/workspace"
        assert cmd[-2:] == ["pytest", "-v"]

    def test_cleans_up_container_on_timeout(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs):
            calls.append(cmd)
            if cmd[1] == "run":
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=1.0, output=b"partial")
            return MagicMock(returncode=0)

        monkeypatch.setattr(subprocess, "run", fake_run)
        backend = DockerBackend()
        res = backend.run("pytest", repo_root=tmp_path, timeout=1.0)

        assert res.timed_out is True
        assert res.backend == "docker"
        assert res.stdout == "partial"
        assert any(c[:3] == ["docker", "rm", "-f"] for c in calls)

    def test_is_docker_available_handles_missing_cli(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_run(*args, **kwargs):
            raise FileNotFoundError("docker not found")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert is_docker_available() is False


class TestRunCommandTool:
    def test_falls_back_to_local_when_docker_unavailable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("yhwach.tools.runner.is_docker_available", lambda: False)
        chosen = select_backend()
        assert isinstance(chosen, LocalRestrictedBackend)

    def test_runs_passing_and_failing_pytest_in_mini_repo(self, tmp_path: Path) -> None:
        (tmp_path / "test_sample.py").write_text(
            "def test_fail():\n    assert 1 == 2\n",
            encoding="utf-8",
        )
        backend = LocalRestrictedBackend()

        fail_res = run_command(tmp_path, "pytest", backend=backend)
        assert fail_res.success is True
        assert "exit_code=1" in fail_res.output
        assert "assert 1 == 2" in fail_res.output

        (tmp_path / "test_sample.py").write_text(
            "def test_pass():\n    assert 1 == 1\n",
            encoding="utf-8",
        )
        pass_res = run_command(tmp_path, "pytest", backend=backend)
        assert pass_res.success is True
        assert "exit_code=0" in pass_res.output

    def test_blocks_unsafe_command_cleanly(self, tmp_path: Path) -> None:
        res = run_command(tmp_path, "pytest && rm -rf /", backend=LocalRestrictedBackend())
        assert res.success is False
        assert "Forbidden shell operator" in (res.error or "")

    def test_truncates_long_output_keeping_tail(self, tmp_path: Path) -> None:
        fake_backend = MagicMock()
        fake_backend.run.return_value = CommandResult(
            exit_code=1,
            stdout=("X" * 10000) + "\nFAILED tests/test_cart.py::test_zero",
            stderr="",
            timed_out=False,
            backend="local",
        )
        res = run_command(tmp_path, "pytest", backend=fake_backend)
        assert res.success is True
        assert "omitted from start" in res.output
        assert "FAILED tests/test_cart.py::test_zero" in res.output
