"""Unit tests for Milestone 4 context compactor, tool registry, and CodingAgent."""

from pathlib import Path
from unittest.mock import MagicMock

from yhwach.agent import CodingAgent
from yhwach.context.compactor import compact_messages, estimate_tokens
from yhwach.router.client import LLMResponse, ToolCallRequest
from yhwach.router.pricing import CostTracker
from yhwach.router.router import TaskType
from yhwach.sandbox.local_backend import LocalRestrictedBackend
from yhwach.state import AgentConfig
from yhwach.tools.registry import dispatch_tool, get_openai_tool_schemas


class TestContextCompactor:
    def test_leaves_short_history_untouched(self) -> None:
        msgs = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "fix bug"},
        ]
        compacted = compact_messages(msgs, token_threshold=500)
        assert compacted == msgs

    def test_condenses_old_tool_outputs_while_preserving_ids_and_recent_turns(self) -> None:
        big_dump = "line\n" * 600
        msgs = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "fix cart"},
            # Turn 1 (old -> should be compacted)
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}
                ],
            },
            {"role": "tool", "tool_call_id": "call_1", "content": big_dump},
            # Turn 2 (recent -> keep raw)
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "call_2", "type": "function", "function": {"name": "apply_patch", "arguments": "{}"}}
                ],
            },
            {"role": "tool", "tool_call_id": "call_2", "content": "Patched cart.py"},
            # Turn 3 (recent -> keep raw)
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "call_3", "type": "function", "function": {"name": "run_command", "arguments": "{}"}}
                ],
            },
            {"role": "tool", "tool_call_id": "call_3", "content": "1 passed"},
        ]

        compacted = compact_messages(msgs, token_threshold=100, keep_recent_turns=2)

        assert estimate_tokens(compacted) < estimate_tokens(msgs)
        assert compacted[0]["content"] == "sys"
        assert compacted[1]["content"] == "fix cart"
        # Turn 1 preserved assistant + tool_call_id, condensed content
        assert compacted[2]["tool_calls"][0]["id"] == "call_1"
        assert compacted[3]["tool_call_id"] == "call_1"
        assert compacted[3]["content"].startswith("[compacted read_file output")
        # Recent 2 turns remained intact
        assert compacted[5]["content"] == "Patched cart.py"
        assert compacted[7]["content"] == "1 passed"


class TestToolRegistry:
    def test_generates_openai_schemas_and_validates_args(self, tmp_path: Path) -> None:
        schemas = get_openai_tool_schemas()
        names = {s["function"]["name"] for s in schemas}
        assert names == {"search_code", "read_file", "apply_patch", "write_file", "run_command"}

        created = dispatch_tool(tmp_path, "write_file", {"path": "sub/new_mod.py", "content": "A = 1\n"})
        assert created.success is True
        assert (tmp_path / "sub" / "new_mod.py").read_text(encoding="utf-8") == "A = 1\n"

        bad_args = dispatch_tool(tmp_path, "read_file", {"path": "x.py", "start_line": "not-an-int"})
        assert bad_args.success is False
        assert "Invalid arguments" in (bad_args.error or "")

        unknown = dispatch_tool(tmp_path, "delete_everything", {})
        assert unknown.success is False
        assert "Unknown tool" in (unknown.error or "")


class TestCodingAgent:
    def test_end_to_end_self_correcting_bug_fix(self, tmp_path: Path) -> None:
        (tmp_path / "cart.py").write_text(
            "def apply_discount(price: float, percent: float) -> float:\n"
            "    return price / percent\n",
            encoding="utf-8",
        )
        (tmp_path / "test_cart.py").write_text(
            "from cart import apply_discount\n\n"
            "def test_zero_discount():\n"
            "    assert apply_discount(100.0, 0.0) == 100.0\n",
            encoding="utf-8",
        )

        patch_text = (
            "<<<<<<< SEARCH\n"
            "    return price / percent\n"
            "=======\n"
            "    if percent == 0:\n"
            "        return price\n"
            "    return price - (price * percent / 100)\n"
            ">>>>>>> REPLACE"
        )

        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        routed_tasks: list[TaskType] = []

        scripted_responses = [
            LLMResponse(
                model_used="qwen/qwen-2.5-coder-32b-instruct:free",
                tool_calls=[ToolCallRequest(id="c1", name="search_code", arguments={"pattern": "apply_discount"})],
            ),
            LLMResponse(
                model_used="qwen/qwen-2.5-coder-32b-instruct:free",
                tool_calls=[ToolCallRequest(id="c2", name="read_file", arguments={"path": "cart.py"})],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.002,
                tool_calls=[
                    ToolCallRequest(
                        id="c3",
                        name="apply_patch",
                        arguments={"path": "cart.py", "patch": patch_text},
                    )
                ],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                tool_calls=[ToolCallRequest(id="c4", name="run_command", arguments={"command": "pytest"})],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                cost_usd=0.001,
                content="Fixed ZeroDivisionError in cart.py and verified pytest passes.",
                tool_calls=[],
            ),
        ]

        def fake_chat(messages, task_type, tools=None, free_only=False):
            routed_tasks.append(task_type)
            resp = scripted_responses.pop(0)
            mock_client.cost_tracker.total_cost_usd += resp.cost_usd
            return resp

        mock_client.chat.side_effect = fake_chat

        agent = CodingAgent(
            client=mock_client,
            config=AgentConfig(max_turns=10),
            backend=LocalRestrictedBackend(),
        )
        result = agent.run(tmp_path, "Fix apply_discount crash when percent is 0")

        assert result.resolved is True
        assert result.stop_reason == "completed"
        assert result.turns_used == 5
        assert routed_tasks[:2] == [TaskType.EXPLORE, TaskType.EXPLORE]
        assert routed_tasks[2] == TaskType.PATCH
        assert "if percent == 0:" in (tmp_path / "cart.py").read_text(encoding="utf-8")

    def test_detects_repeated_identical_action_and_intervenes(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
        seen_messages: list[list[dict]] = []

        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()

        responses = [
            LLMResponse(
                model_used="free-model:free",
                tool_calls=[ToolCallRequest(id="c1", name="read_file", arguments={"path": "app.py"})],
            ),
            LLMResponse(
                model_used="free-model:free",
                tool_calls=[ToolCallRequest(id="c2", name="read_file", arguments={"path": "app.py"})],
            ),
            LLMResponse(
                model_used="free-model:free",
                tool_calls=[ToolCallRequest(id="c3", name="run_command", arguments={"command": "python app.py"})],
            ),
            LLMResponse(
                model_used="free-model:free",
                content="Changed strategy and finished.",
                tool_calls=[],
            ),
        ]

        def fake_chat(messages, task_type, tools=None, free_only=False):
            seen_messages.append([dict(m) for m in messages])
            return responses.pop(0)

        mock_client.chat.side_effect = fake_chat
        agent = CodingAgent(client=mock_client, backend=LocalRestrictedBackend())
        res = agent.run(tmp_path, "inspect app.py")

        assert res.resolved is True
        # Turn 1 system prompt should include repository file listing upfront.
        assert "Repository files:\n- app.py" in str(seen_messages[0][0]["content"])
        # Turn 3 should have received the cycle-breaker intervention prompt.
        turn3_contents = [str(m.get("content", "")) for m in seen_messages[2]]
        assert any("Repeated identical action detected" in c for c in turn3_contents)

    def test_enforces_max_turns_and_budget_cutoff(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        mock_client.chat.return_value = LLMResponse(
            model_used="free-model:free",
            tool_calls=[ToolCallRequest(id="c1", name="read_file", arguments={"path": "app.py"})],
        )

        agent_turns = CodingAgent(
            client=mock_client,
            config=AgentConfig(max_turns=2),
            backend=LocalRestrictedBackend(),
        )
        res_turns = agent_turns.run(tmp_path, "loop")
        assert res_turns.resolved is False
        assert res_turns.stop_reason == "max_turns"
        assert res_turns.turns_used == 2

        mock_client.cost_tracker.total_cost_usd = 0.55
        agent_budget = CodingAgent(
            client=mock_client,
            config=AgentConfig(max_turns=10, max_cost_usd=0.50),
            backend=LocalRestrictedBackend(),
        )
        res_budget = agent_budget.run(tmp_path, "expensive")
        assert res_budget.resolved is False
        assert res_budget.stop_reason == "budget_exceeded"

    def test_preserves_shared_history_across_multi_turn_chat(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text("VALUE = 10\n", encoding="utf-8")
        seen_prompts: list[list[dict]] = []

        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        responses = [
            LLMResponse(model_used="free:free", content="VALUE is 10.", tool_calls=[]),
            LLMResponse(model_used="free:free", content="Updated to 20.", tool_calls=[]),
        ]

        def fake_chat(messages, task_type, tools=None, free_only=False):
            seen_prompts.append([dict(m) for m in messages])
            return responses.pop(0)

        mock_client.chat.side_effect = fake_chat
        agent = CodingAgent(client=mock_client, backend=LocalRestrictedBackend())
        history: list[dict] = []

        r1 = agent.run(tmp_path, "What is VALUE?", history=history)
        r2 = agent.run(tmp_path, "Change it to 20.", history=history)

        assert r1.summary == "VALUE is 10."
        assert r2.summary == "Updated to 20."
        second_call_contents = [str(m.get("content", "")) for m in seen_prompts[1]]
        assert "What is VALUE?" in second_call_contents
        assert "VALUE is 10." in second_call_contents
        assert "Change it to 20." in second_call_contents

    def test_hard_stops_when_stuck_in_repeated_loop(self, tmp_path: Path) -> None:
        (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        mock_client.chat.return_value = LLMResponse(
            model_used="free:free",
            tool_calls=[ToolCallRequest(id="c1", name="read_file", arguments={"path": "app.py"})],
        )

        agent = CodingAgent(
            client=mock_client,
            config=AgentConfig(max_turns=10),
            backend=LocalRestrictedBackend(),
        )
        res = agent.run(tmp_path, "loop forever")
        assert res.resolved is False
        assert res.stop_reason == "stuck_in_loop"
        assert res.turns_used == 4

    def test_nudges_when_model_prints_patch_text_instead_of_tool_call(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
        seen_prompts: list[list[dict]] = []

        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        responses = [
            LLMResponse(
                model_used="free:free",
                content="<<<<<<< SEARCH\nx = 1\n=======\nx = 2\n>>>>>>> REPLACE\nWould you like me to proceed?",
                tool_calls=[],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                tool_calls=[ToolCallRequest(id="c1", name="run_command", arguments={"command": "python app.py"})],
            ),
            LLMResponse(
                model_used="deepseek/deepseek-chat",
                content="Applied patch and verified.",
                tool_calls=[],
            ),
        ]

        def fake_chat(messages, task_type, tools=None, free_only=False):
            seen_prompts.append([dict(m) for m in messages])
            return responses.pop(0)

        mock_client.chat.side_effect = fake_chat
        agent = CodingAgent(client=mock_client, backend=LocalRestrictedBackend())
        res = agent.run(tmp_path, "fix x")

        assert res.resolved is True
        assert res.turns_used == 3
        turn2_texts = [str(m.get("content", "")) for m in seen_prompts[1]]
        assert any("Do NOT stop early" in t for t in turn2_texts)
