"""Integration tests for the `yhwach ui` Starlette Web Studio backend."""

import json
from pathlib import Path
from unittest.mock import MagicMock

from starlette.testclient import TestClient

from yhwach.interfaces.web_ui import create_web_app
from yhwach.router.client import LLMResponse, ToolCallRequest
from yhwach.router.pricing import CostTracker


class TestWebStudioAPI:
    def test_serves_studio_html_and_repo_state(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
        app = create_web_app(repo_root=tmp_path, local=True, initial_model="openai")
        client = TestClient(app)

        home = client.get("/")
        assert home.status_code == 200
        assert "YHWACH // CODE STUDIO" in home.text

        state = client.get("/api/state")
        assert state.status_code == 200
        payload = state.json()
        assert "app.py" in payload["files"]
        assert payload["active_model"] == "openai/gpt-4o-mini"
        assert payload["backend"] == "local"

    def test_reads_saves_files_and_blocks_traversal_and_bad_syntax(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        client = TestClient(create_web_app(repo_root=tmp_path, local=True))

        ok_read = client.get("/api/file", params={"path": "calc.py"})
        assert ok_read.status_code == 200
        assert "return a + b" in ok_read.json()["content"]

        blocked = client.get("/api/file", params={"path": "../../secret.txt"})
        assert blocked.status_code == 403

        bad_syntax = client.post(
            "/api/file", json={"path": "calc.py", "content": "def broken(\n"}
        )
        assert bad_syntax.status_code == 400
        assert "SyntaxError" in (bad_syntax.json()["error"] or "")

        good_save = client.post(
            "/api/file",
            json={"path": "sub/new_mod.py", "content": "VALUE = 42\n"},
        )
        assert good_save.status_code == 200
        assert (tmp_path / "sub" / "new_mod.py").read_text(encoding="utf-8") == "VALUE = 42\n"

    def test_runs_sandbox_pytest_switches_model_and_streams_chat(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        (tmp_path / "bug.py").write_text("def mul(a, b):\n    return a + b\n", encoding="utf-8")
        (tmp_path / "test_bug.py").write_text(
            "from bug import mul\n\ndef test_mul():\n    assert mul(3, 4) == 12\n",
            encoding="utf-8",
        )
        env_file = tmp_path / ".yhwach" / ".env"
        monkeypatch.setattr("yhwach.router.client.get_global_env_path", lambda: env_file)

        mock_llm = MagicMock()
        mock_llm.cost_tracker = CostTracker()
        responses = [
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                tool_calls=[
                    ToolCallRequest(
                        id="c1",
                        name="apply_patch",
                        arguments={
                            "path": "bug.py",
                            "patch": "<<<<<<< SEARCH\n    return a + b\n=======\n    return a * b\n>>>>>>> REPLACE",
                        },
                    )
                ],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                tool_calls=[
                    ToolCallRequest(id="c2", name="run_command", arguments={"command": "pytest -v"})
                ],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                content="Fixed `mul` and all tests pass.",
                tool_calls=[],
            ),
        ]
        mock_llm.chat.side_effect = lambda *a, **kw: responses.pop(0)

        client = TestClient(create_web_app(repo_root=tmp_path, local=True, client=mock_llm))

        pre_run = client.post("/api/run", json={"command": "pytest -v"})
        assert pre_run.status_code == 200
        assert pre_run.json()["passed"] is False

        model_res = client.post("/api/model", json={"model": "hydrogen"})
        assert model_res.json()["active_model"] == "google/gemini-4-hydrogen"

        key_res = client.post("/api/key", json={"api_key": "sk-or-v1-testkey5678"})
        assert key_res.status_code == 200
        assert key_res.json()["masked_key"].endswith("5678")

        stream_res = client.post("/api/chat", json={"message": "Fix test_bug.py"})
        assert stream_res.status_code == 200
        events = [
            json.loads(line[6:])
            for line in stream_res.text.splitlines()
            if line.startswith("data: ")
        ]
        assert any(e["type"] == "step" for e in events)
        done_ev = next(e for e in events if e["type"] == "done")
        assert done_ev["resolved"] is True
        assert "Fixed `mul`" in done_ev["summary"]

        post_run = client.post("/api/run", json={"command": "pytest -v"})
        assert post_run.json()["passed"] is True

        cleared = client.post("/api/clear")
        assert cleared.json()["cleared"] is True
