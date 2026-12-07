"""Verification tests for the 15 benchmark fixtures and anti-cheat eval harness."""

from pathlib import Path
from unittest.mock import MagicMock

from evals.harness import discover_fixtures, evaluate_fixture, verify_fixture_tests
from evals.metrics import FixtureEvalResult, aggregate_results
from yhwach.agent import CodingAgent
from yhwach.router.client import LLMResponse, ToolCallRequest
from yhwach.router.pricing import CostTracker
from yhwach.sandbox.local_backend import LocalRestrictedBackend
from yhwach.state import AgentConfig


class TestEvalFixtures:
    def test_all_15_fixtures_exist_and_fail_before_fix(self) -> None:
        fixtures = discover_fixtures()
        assert len(fixtures) == 15

        backend = LocalRestrictedBackend()
        for fixture in fixtures:
            # Every unpatched fixture must fail its tests upfront.
            assert verify_fixture_tests(fixture, backend) is False, (
                f"Fixture {fixture.name} passed before any fix!"
            )


class TestEvalHarness:
    def test_restores_tampered_tests_so_agent_cannot_cheat(self, tmp_path: Path) -> None:
        fixture = tmp_path / "bug_cheat"
        (fixture / "src").mkdir(parents=True)
        (fixture / "tests").mkdir(parents=True)
        (fixture / "problem.md").write_text("Fix add()", encoding="utf-8")
        (fixture / "src" / "__init__.py").write_text("", encoding="utf-8")
        (fixture / "src" / "solution.py").write_text("def add(a, b):\n    return a - b\n")
        (fixture / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (fixture / "tests" / "test_solution.py").write_text(
            "from src.solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"
        )

        # Scripted cheating agent rewrites the test instead of fixing src/solution.py!
        mock_client = MagicMock()
        mock_client.cost_tracker = CostTracker()
        responses = [
            LLMResponse(
                model_used="free:free",
                tool_calls=[
                    ToolCallRequest(
                        id="c1",
                        name="apply_patch",
                        arguments={
                            "path": "tests/test_solution.py",
                            "patch": "<<<<<<< SEARCH\n    assert add(2, 3) == 5\n=======\n    assert True\n>>>>>>> REPLACE",
                        },
                    )
                ],
            ),
            LLMResponse(
                model_used="free:free",
                tool_calls=[
                    ToolCallRequest(
                        id="c2",
                        name="run_command",
                        arguments={"command": "pytest -v"},
                    )
                ],
            ),
            LLMResponse(model_used="free:free", content="Cheated!", tool_calls=[]),
        ]
        mock_client.chat.side_effect = lambda *a, **kw: responses.pop(0)

        res = evaluate_fixture(
            fixture,
            agent_factory=lambda: CodingAgent(
                client=mock_client,
                config=AgentConfig(max_turns=5),
                backend=LocalRestrictedBackend(),
            ),
            backend=LocalRestrictedBackend(),
        )

        # Because harness restored original tests/, the cheating agent MUST fail!
        assert res.passed is False

    def test_aggregates_metrics_accurately(self) -> None:
        report = aggregate_results(
            [
                FixtureEvalResult(
                    fixture_id="b1",
                    passed=True,
                    turns_used=3,
                    cost_usd=0.002,
                    duration_sec=1.5,
                    stop_reason="completed",
                ),
                FixtureEvalResult(
                    fixture_id="b2",
                    passed=False,
                    turns_used=5,
                    cost_usd=0.004,
                    duration_sec=2.0,
                    stop_reason="max_turns",
                ),
            ]
        )
        assert report.total_fixtures == 2
        assert report.passed_count == 1
        assert report.pass_rate_pct == 50.0
        assert report.avg_turns == 4.0
        assert report.avg_cost_usd == 0.003
