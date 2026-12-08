"""Unit tests for Milestone 3 rate limiter, pricing, router, and OpenRouterClient."""

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
from openai import APIStatusError, RateLimitError
import pytest

from yhwach.router.client import (
    OpenRouterClient,
    clear_saved_api_key,
    extract_tool_calls_from_text,
    load_api_keys,
    mask_api_key,
    save_api_key,
)
from yhwach.router.pricing import CostTracker, calculate_cost_usd
from yhwach.router.rate_limiter import TokenBucketRateLimiter, compute_backoff_delay
from yhwach.router.router import ModelRouter, TaskType, resolve_model_choice


def _make_rate_limit_error(msg: str = "429 Too Many Requests") -> RateLimitError:
    req = httpx2.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    resp = httpx2.Response(429, request=req)
    return RateLimitError(msg, response=resp, body=None)


def _make_status_error(status: int, msg: str = "Upstream error") -> APIStatusError:
    req = httpx2.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    resp = httpx2.Response(status, request=req)
    return APIStatusError(msg, response=resp, body=None)


def _fake_completion(
    content: str | None = "Done",
    tool_calls: list | None = None,
    prompt_tokens: int = 100,
    completion_tokens: int = 50,
) -> SimpleNamespace:
    message = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    choice = SimpleNamespace(message=message)
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[choice], usage=usage)


class TestRateLimiter:
    def test_allows_burst_then_waits_for_refill(self) -> None:
        fake_now = [0.0]
        sleeps: list[float] = []

        def fake_clock() -> float:
            return fake_now[0]

        def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            fake_now[0] += seconds

        # 18 RPM = 0.3 tokens/sec, burst capacity = 2
        limiter = TokenBucketRateLimiter(
            requests_per_minute=18.0,
            burst_capacity=2.0,
            clock=fake_clock,
            sleeper=fake_sleep,
        )

        assert limiter.acquire() == 0.0
        assert limiter.acquire() == 0.0
        waited = limiter.acquire()
        assert waited == pytest.approx(1.0 / 0.3, rel=1e-3)
        assert len(sleeps) == 1

    def test_backoff_delay_bounded_by_cap(self) -> None:
        for attempt in range(10):
            delay = compute_backoff_delay(attempt, base_seconds=1.0, cap_seconds=8.0)
            assert 0.0 <= delay <= 8.0


class TestPricingAndRouter:
    def test_free_models_cost_zero_and_paid_models_accumulate(self) -> None:
        assert calculate_cost_usd("qwen/qwen-2.5-coder-32b-instruct:free", 10_000, 5_000) == 0.0

        tracker = CostTracker()
        c1 = tracker.record("qwen/qwen-2.5-coder-32b-instruct:free", 2000, 500)
        c2 = tracker.record("openai/gpt-4o-mini", 1_000_000, 1_000_000)

        assert c1 == 0.0
        assert c2 == pytest.approx(0.15 + 0.60)
        assert tracker.total_cost_usd == pytest.approx(0.75)
        assert tracker.calls_by_model["openai/gpt-4o-mini"] == 1

    def test_router_routes_by_task_and_respects_free_only(self) -> None:
        router = ModelRouter()
        explore = router.select_candidates(TaskType.EXPLORE)
        patch = router.select_candidates(TaskType.PATCH)
        free_patch = router.select_candidates(TaskType.PATCH, free_only=True)

        assert explore[0].endswith(":free")
        assert not patch[0].endswith(":free")
        assert all(m.endswith(":free") for m in free_patch)
        assert "nvidia/nemotron-3.5-lightning:free" in free_patch

    def test_resolve_model_choice_and_pinned_routing(self) -> None:
        assert resolve_model_choice("auto") is None
        assert resolve_model_choice("0") is None
        assert resolve_model_choice("openai") == "openai/gpt-4o-mini"
        assert resolve_model_choice("/model perplexity/sonar") == "perplexity/sonar"
        assert resolve_model_choice("online") == "openai/gpt-4o-mini:online"
        assert resolve_model_choice("sonar") == "perplexity/sonar"
        assert resolve_model_choice("hydrogen") == "google/gemini-4-hydrogen"
        assert resolve_model_choice("gemini") == "google/gemini-4-hydrogen"
        assert resolve_model_choice("carbon") == "google/gemini-4-carbon"
        assert resolve_model_choice("9") == "google/gemini-4-hydrogen"
        assert resolve_model_choice("10") == "google/gemini-4-carbon"
        assert resolve_model_choice("4") == "openai/gpt-4o-mini"
        assert resolve_model_choice("anthropic/claude-3.5-sonnet") == "anthropic/claude-3.5-sonnet"

        router = ModelRouter(pinned_model="openai/gpt-4o-mini")
        assert router.select_candidates(TaskType.EXPLORE) == ["openai/gpt-4o-mini"]
        assert router.select_candidates(TaskType.PATCH) == ["openai/gpt-4o-mini"]
        assert all(m.endswith(":free") for m in router.select_candidates(TaskType.PATCH, free_only=True))


class TestOpenRouterClient:
    def test_parses_native_tool_calls_and_tracks_cost(self) -> None:
        sdk = MagicMock()
        tc = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(name="read_file", arguments='{"path": "src/cart.py"}'),
        )
        sdk.chat.completions.create.return_value = _fake_completion(
            content=None, tool_calls=[tc], prompt_tokens=500, completion_tokens=100
        )

        client = OpenRouterClient(
            router=ModelRouter(explore_chain=["openai/gpt-4o-mini"]),
            sdk_client=sdk,
        )
        res = client.chat([{"role": "user", "content": "check cart"}], task_type=TaskType.EXPLORE)

        assert res.model_used == "openai/gpt-4o-mini"
        assert len(res.tool_calls) == 1
        assert res.tool_calls[0].name == "read_file"
        assert res.tool_calls[0].arguments == {"path": "src/cart.py"}
        assert res.cost_usd > 0.0
        assert client.cost_tracker.total_prompt_tokens == 500

    def test_extracts_tool_call_from_markdown_fallback(self) -> None:
        text = 'Sure, let me read it:\n```json\n{"name": "search_code", "arguments": {"pattern": "vip"}}\n```'
        calls = extract_tool_calls_from_text(text)
        assert len(calls) == 1
        assert calls[0].name == "search_code"
        assert calls[0].arguments == {"pattern": "vip"}

    def test_retries_429_with_backoff_and_succeeds(self) -> None:
        sdk = MagicMock()
        sdk.chat.completions.create.side_effect = [
            _make_rate_limit_error(),
            _fake_completion(content="Fixed!"),
        ]
        sleeps: list[float] = []

        client = OpenRouterClient(
            router=ModelRouter(explore_chain=["qwen/qwen-2.5-coder-32b-instruct:free"]),
            free_rate_limiter=TokenBucketRateLimiter(burst_capacity=10),
            max_retries_per_model=2,
            sleeper=sleeps.append,
            sdk_client=sdk,
        )
        res = client.chat([{"role": "user", "content": "hi"}], task_type=TaskType.EXPLORE)

        assert res.content == "Fixed!"
        assert len(sleeps) == 1
        assert sdk.chat.completions.create.call_count == 2

    def test_cascades_to_fallback_model_when_primary_exhausted(self) -> None:
        sdk = MagicMock()
        sdk.chat.completions.create.side_effect = [
            _make_rate_limit_error(),
            _make_rate_limit_error(),
            _fake_completion(content="Fallback model succeeded"),
        ]

        client = OpenRouterClient(
            router=ModelRouter(
                explore_chain=[
                    "qwen/qwen-2.5-coder-32b-instruct:free",
                    "deepseek/deepseek-chat",
                ]
            ),
            free_rate_limiter=TokenBucketRateLimiter(burst_capacity=10),
            max_retries_per_model=1,
            sleeper=lambda _: None,
            sdk_client=sdk,
        )
        res = client.chat([{"role": "user", "content": "hi"}], task_type=TaskType.EXPLORE)

        assert res.model_used == "deepseek/deepseek-chat"
        assert res.content == "Fallback model succeeded"

    def test_raises_when_all_models_fail(self) -> None:
        sdk = MagicMock()
        sdk.chat.completions.create.side_effect = _make_status_error(402, "Out of credits")

        client = OpenRouterClient(
            router=ModelRouter(patch_chain=["deepseek/deepseek-chat", "openai/gpt-4o-mini"]),
            sleeper=lambda _: None,
            sdk_client=sdk,
        )
        with pytest.raises(RuntimeError, match="All candidate models failed"):
            client.chat([{"role": "user", "content": "fix"}], task_type=TaskType.PATCH)

    def test_remembers_failed_model_and_skips_on_subsequent_calls(self) -> None:
        sdk = MagicMock()
        sdk.chat.completions.create.side_effect = [
            _make_status_error(404, "Model not found"),
            _fake_completion(content="Turn 1 ok"),
            _fake_completion(content="Turn 2 ok"),
        ]

        client = OpenRouterClient(
            router=ModelRouter(
                explore_chain=[
                    "broken/model:free",
                    "nvidia/nemotron-3.5-lightning:free",
                ]
            ),
            free_rate_limiter=TokenBucketRateLimiter(burst_capacity=10),
            sleeper=lambda _: None,
            sdk_client=sdk,
        )
        r1 = client.chat([{"role": "user", "content": "turn1"}], task_type=TaskType.EXPLORE)
        r2 = client.chat([{"role": "user", "content": "turn2"}], task_type=TaskType.EXPLORE)

        assert r1.model_used == "nvidia/nemotron-3.5-lightning:free"
        assert r2.model_used == "nvidia/nemotron-3.5-lightning:free"
        assert sdk.chat.completions.create.call_count == 3

    def test_retries_without_tools_for_search_only_models(self) -> None:
        sdk = MagicMock()
        sdk.chat.completions.create.side_effect = [
            _make_status_error(404, "No endpoints found that support tool use."),
            _fake_completion(content="Dec 18, 2026"),
        ]

        client = OpenRouterClient(
            router=ModelRouter(pinned_model="perplexity/sonar"),
            sleeper=lambda _: None,
            sdk_client=sdk,
        )
        res = client.chat(
            [{"role": "user", "content": "release date"}],
            task_type=TaskType.EXPLORE,
            tools=[{"type": "function", "function": {"name": "search_code"}}],
        )

        assert res.model_used == "perplexity/sonar"
        assert res.content == "Dec 18, 2026"
        assert "tools" not in sdk.chat.completions.create.call_args_list[1].kwargs

    def test_saves_loads_clears_and_updates_api_key(self, tmp_path: Path, monkeypatch) -> None:
        env_file = tmp_path / ".yhwach" / ".env"
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        monkeypatch.setattr("yhwach.router.client.load_dotenv", lambda: None)
        monkeypatch.setattr("yhwach.router.client.get_global_env_path", lambda: env_file)

        saved = save_api_key("sk-or-v1-abcdef123456")
        assert saved == env_file
        assert mask_api_key("sk-or-v1-abcdef123456").endswith("3456")

        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        load_api_keys()
        assert os.environ.get("OPENROUTER_API_KEY") == "sk-or-v1-abcdef123456"

        client = OpenRouterClient(sdk_client=MagicMock())
        client._dead_models.add("broken:free")
        client.update_api_key("sk-or-v1-newkey9999")
        assert os.environ.get("OPENROUTER_API_KEY") == "sk-or-v1-newkey9999"
        assert client._dead_models == set()

        assert clear_saved_api_key() is True
        assert clear_saved_api_key() is False
