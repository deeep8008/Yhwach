"""Unit tests for Milestone 5 Typer CLI and FastMCP server."""

import asyncio
from pathlib import Path
from unittest.mock import MagicMock

from typer.testing import CliRunner

from yhwach.interfaces.cli import app
from yhwach.interfaces.mcp_server import create_mcp_server
from yhwach.router.client import LLMResponse, ToolCallRequest
from yhwach.router.pricing import CostTracker
from yhwach.sandbox.local_backend import LocalRestrictedBackend

runner = CliRunner()


class TestTyperCLI:
    def test_check_command_reports_diagnostics(self, monkeypatch) -> None:
        monkeypatch.setattr("yhwach.interfaces.cli.is_docker_available", lambda: False)
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

        result = runner.invoke(app, ["check"])
        assert result.exit_code == 0
        assert "LocalRestrictedBackend" in result.stdout
        assert "fallback active" in result.stdout
        assert "Explore Route" in result.stdout

    def test_fix_fails_gracefully_when_api_key_missing(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        monkeypatch.setattr("yhwach.router.client.load_dotenv", lambda: None)
        monkeypatch.setattr("yhwach.router.client.get_global_env_path", lambda: tmp_path / "missing.env")

        result = runner.invoke(app, ["fix", "fix bug", "--repo", str(tmp_path)])
        assert result.exit_code == 1
        assert "Configuration Error" in result.stdout
        assert "OPENROUTER_API_KEY" in result.stdout

    def test_fix_fails_when_repo_does_not_exist(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist"
        result = runner.invoke(app, ["fix", "fix bug", "--repo", str(missing)])
        assert result.exit_code == 1
        assert "does not exist" in result.stdout

    def test_fix_runs_agent_end_to_end_with_mocked_client(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (tmp_path / "test_calc.py").write_text(
            "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
            encoding="utf-8",
        )

        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        responses = [
            LLMResponse(
                model_used="qwen/qwen-2.5-coder-32b-instruct:free",
                tool_calls=[
                    ToolCallRequest(
                        id="c1",
                        name="apply_patch",
                        arguments={
                            "path": "calc.py",
                            "patch": "<<<<<<< SEARCH\n    return a - b\n=======\n    return a + b\n>>>>>>> REPLACE",
                        },
                    )
                ],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                tool_calls=[ToolCallRequest(id="c2", name="run_command", arguments={"command": "pytest"})],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                content="Fixed addition operator and pytest passed.",
                tool_calls=[],
            ),
        ]

        def fake_chat(*args, **kwargs):
            resp = responses.pop(0)
            mock_client.cost_tracker.total_cost_usd += resp.cost_usd
            return resp

        mock_client.chat.side_effect = fake_chat
        monkeypatch.setattr("yhwach.interfaces.cli.OpenRouterClient", lambda: mock_client)

        result = runner.invoke(app, ["fix", "fix add()", "--repo", str(tmp_path), "--local"])
        assert result.exit_code == 0
        assert "RESOLVED" in result.stdout
        assert "return a + b" in (tmp_path / "calc.py").read_text(encoding="utf-8")

    def test_chat_command_handles_multi_turn_and_exit(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        mock_client.chat.return_value = LLMResponse(
            model_used="google/gemma-4-31b-it:free",
            content="Your repo looks clean.",
            tool_calls=[],
        )
        monkeypatch.setattr("yhwach.interfaces.cli.OpenRouterClient", lambda: mock_client)

        result = runner.invoke(
            app,
            ["chat", "--repo", str(tmp_path), "--local"],
            input="explain this repo\n/cost\nexit\n",
        )
        assert result.exit_code == 0
        assert "Your repo looks clean." in result.stdout
        assert "Session Cost:" in result.stdout
        assert "Session ended." in result.stdout

    def test_chat_allows_picking_and_switching_models(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        mock_client.chat.return_value = LLMResponse(
            model_used="openai/gpt-4o-mini",
            content="Using OpenAI now.",
            tool_calls=[],
        )
        monkeypatch.setattr("yhwach.interfaces.cli.OpenRouterClient", lambda: mock_client)
        monkeypatch.setattr("yhwach.interfaces.cli._is_interactive_tty", lambda: True)

        result = runner.invoke(
            app,
            ["chat", "--repo", str(tmp_path), "--local"],
            input="openai\nhi\n/model deepseek\n/model auto\nexit\n",
        )
        assert result.exit_code == 0
        assert "Model: openai/gpt-4o-mini" in result.stdout
        assert "Active model: deepseek/deepseek-chat" in result.stdout
        assert "Active model: auto" in result.stdout
        mock_client.set_model.assert_any_call("openai/gpt-4o-mini")
        mock_client.set_model.assert_any_call("deepseek/deepseek-chat")
        mock_client.set_model.assert_any_call(None)

    def test_chat_handles_model_error_without_crashing(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        mock_client.chat.side_effect = [
            RuntimeError("invalid model ID"),
            LLMResponse(model_used="openai/gpt-4o-mini", content="Back online.", tool_calls=[]),
        ]
        monkeypatch.setattr("yhwach.interfaces.cli.OpenRouterClient", lambda: mock_client)

        result = runner.invoke(
            app,
            ["chat", "--repo", str(tmp_path), "--local"],
            input="hello\n/model openai\nhi again\nexit\n",
        )
        assert result.exit_code == 0
        assert "Model / API Error" in result.stdout
        assert "Back online." in result.stdout

    def test_chat_renders_markdown_tables_cleanly(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        mock_client.chat.return_value = LLMResponse(
            model_used="perplexity/sonar",
            cost_usd=0.0005,
            content="**Top Movies**\n\n| Rank | Movie |\n|---|---|\n| 1 | Endgame |",
            tool_calls=[],
        )
        monkeypatch.setattr("yhwach.interfaces.cli.OpenRouterClient", lambda: mock_client)

        result = runner.invoke(
            app,
            ["chat", "--repo", str(tmp_path), "--local"],
            input="movies\nexit\n",
        )
        assert result.exit_code == 0
        assert "Top Movies" in result.stdout
        assert "Endgame" in result.stdout
        # Raw markdown pipes/delimiters should be rendered as a table, not literal '|---|---|'.
        assert "|---|---|" not in result.stdout
        assert "perplexity/sonar" in result.stdout

    def test_key_command_and_in_chat_key_switch(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        env_file = tmp_path / ".yhwach" / ".env"
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        monkeypatch.setattr("yhwach.router.client.get_global_env_path", lambda: env_file)
        monkeypatch.setattr("yhwach.interfaces.cli.get_global_env_path", lambda: env_file)

        res_set = runner.invoke(app, ["key", "sk-or-v1-firstkey1234"])
        assert res_set.exit_code == 0
        assert "Saved API key:" in res_set.stdout
        assert "sk-or-v1-firstkey1234" not in res_set.stdout
        assert "1234" in res_set.stdout
        assert "OPENROUTER_API_KEY=sk-or-v1-firstkey1234" in env_file.read_text(encoding="utf-8")

        res_show = runner.invoke(app, ["key", "--show"])
        assert res_show.exit_code == 0
        assert "1234" in res_show.stdout

        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        monkeypatch.setattr("yhwach.interfaces.cli.OpenRouterClient", lambda: mock_client)
        res_chat = runner.invoke(
            app,
            ["chat", "--repo", str(tmp_path), "--local"],
            input="/key sk-or-v1-secondkey9876\nexit\n",
        )
        assert res_chat.exit_code == 0
        assert "9876" in res_chat.stdout
        mock_client.update_api_key.assert_called_once_with("sk-or-v1-secondkey9876")

        res_clear = runner.invoke(app, ["key", "--clear"])
        assert res_clear.exit_code == 0
        assert "Removed" in res_clear.stdout
        assert not env_file.exists()

    def test_ui_command_configures_and_launches_uvicorn(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        launched: dict = {}

        def fake_run(web_app, host, port, log_level):
            launched["host"] = host
            launched["port"] = port
            launched["app"] = web_app

        monkeypatch.setattr("yhwach.interfaces.cli.uvicorn.run", fake_run)
        result = runner.invoke(
            app,
            ["ui", "--repo", str(tmp_path), "--port", "9091", "--local", "--no-browser"],
        )
        assert result.exit_code == 0
        assert launched["host"] == "127.0.0.1"
        assert launched["port"] == 9091
        assert "http://127.0.0.1:9091" in result.stdout


class TestFastMCPServer:
    def test_exposes_all_four_tools_and_enforces_repo_boundary(self, tmp_path: Path) -> None:
        (tmp_path / "hello.py").write_text("x = 42\n", encoding="utf-8")
        server = create_mcp_server(repo_root=tmp_path, backend=LocalRestrictedBackend())

        tools = asyncio.run(server.list_tools())
        tool_names = {t.name for t in tools}
        assert tool_names == {"search_code", "read_file", "apply_patch", "write_file", "run_command"}

        write_res = asyncio.run(
            server.call_tool("write_file", {"path": "created.py", "content": "Y = 99\n"})
        )
        assert "Created" in str(write_res)
        assert (tmp_path / "created.py").read_text(encoding="utf-8") == "Y = 99\n"

        read_res = asyncio.run(server.call_tool("read_file", {"path": "hello.py"}))
        assert "x = 42" in str(read_res)

        blocked_res = asyncio.run(server.call_tool("read_file", {"path": "../../outside.txt"}))
        assert "Access denied" in str(blocked_res)
