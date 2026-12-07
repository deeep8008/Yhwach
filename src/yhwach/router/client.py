"""Resilient OpenRouter client with rate limiting, retries, and fallback cascades."""

import json
import os
from pathlib import Path
import re
import time
from typing import Any, Callable
import uuid

from dotenv import dotenv_values, load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
from pydantic import BaseModel, Field

from yhwach.router.pricing import CostTracker
from yhwach.router.rate_limiter import TokenBucketRateLimiter, compute_backoff_delay
from yhwach.router.router import ModelRouter, TaskType

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
ENV_KEY_NAME = "OPENROUTER_API_KEY"

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def get_global_env_path() -> Path:
    """Return the user-level config file where `yhwach` stores the OpenRouter key."""
    return Path.home() / ".yhwach" / ".env"


def mask_api_key(api_key: str) -> str:
    """Return a non-sensitive preview of an API key for terminal display."""
    cleaned = api_key.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:10]}...{cleaned[-4:]}" if len(cleaned) > 16 else f"****{cleaned[-4:]}"


def load_api_keys() -> None:
    """Load `OPENROUTER_API_KEY` from cwd `.env`, environment, or `~/.yhwach/.env`."""
    load_dotenv()
    if os.environ.get(ENV_KEY_NAME):
        return
    global_env = get_global_env_path()
    if global_env.is_file():
        values = dotenv_values(global_env)
        saved = values.get(ENV_KEY_NAME)
        if saved:
            os.environ[ENV_KEY_NAME] = saved


def save_api_key(api_key: str, env_path: Path | None = None) -> Path:
    """Save `OPENROUTER_API_KEY` to `~/.yhwach/.env` (or `env_path`) and current env."""
    cleaned = api_key.strip()
    if not cleaned:
        raise ValueError("API key cannot be empty.")

    target = env_path or get_global_env_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    existing_lines: list[str] = []
    if target.is_file():
        existing_lines = target.read_text(encoding="utf-8").splitlines()

    new_line = f"{ENV_KEY_NAME}={cleaned}"
    updated_lines: list[str] = []
    replaced = False
    for line in existing_lines:
        if line.strip().startswith(f"{ENV_KEY_NAME}="):
            updated_lines.append(new_line)
            replaced = True
        else:
            updated_lines.append(line)
    if not replaced:
        updated_lines.append(new_line)

    target.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    os.environ[ENV_KEY_NAME] = cleaned
    return target


def clear_saved_api_key(env_path: Path | None = None) -> bool:
    """Remove `OPENROUTER_API_KEY` from `~/.yhwach/.env` and process env. Returns True if removed."""
    os.environ.pop(ENV_KEY_NAME, None)
    target = env_path or get_global_env_path()
    if not target.is_file():
        return False

    lines = target.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.strip().startswith(f"{ENV_KEY_NAME}=")]
    if len(kept) == len(lines):
        return False

    if kept:
        target.write_text("\n".join(kept) + "\n", encoding="utf-8")
    else:
        target.unlink()
    return True


class ToolCallRequest(BaseModel):
    """Normalized tool call extracted from either native `tool_calls` or raw JSON text."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    """Normalized response returned by OpenRouterClient."""

    content: str | None = None
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    model_used: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0


def _parse_json_dict(raw_json: str) -> dict[str, Any]:
    """Parse tool arguments JSON safely into a dict."""
    if not raw_json or not raw_json.strip():
        return {}
    parsed = json.loads(raw_json)
    if not isinstance(parsed, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    return parsed


def extract_tool_calls_from_text(text: str | None) -> list[ToolCallRequest]:
    """Fallback parser when a `:free` model prints a JSON tool call inside text."""
    if not text:
        return []

    candidates = JSON_FENCE_RE.findall(text)
    if not candidates:
        stripped = text.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            candidates = [stripped]

    extracted: list[ToolCallRequest] = []
    for raw_block in candidates:
        try:
            payload = json.loads(raw_block)
        except json.JSONDecodeError:
            continue

        if not isinstance(payload, dict):
            continue

        tool_name = payload.get("name") or payload.get("tool")
        tool_args = payload.get("arguments") if "arguments" in payload else payload.get("args", {})
        if isinstance(tool_name, str) and isinstance(tool_args, dict):
            extracted.append(
                ToolCallRequest(
                    id=f"fallback_{uuid.uuid4().hex[:10]}",
                    name=tool_name,
                    arguments=tool_args,
                )
            )

    return extracted


class OpenRouterClient:
    """OpenAI-SDK wrapper for OpenRouter with rate limiting, retries, and model fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        router: ModelRouter | None = None,
        free_rate_limiter: TokenBucketRateLimiter | None = None,
        cost_tracker: CostTracker | None = None,
        max_retries_per_model: int = 2,
        sleeper: Callable[[float], None] = time.sleep,
        sdk_client: Any | None = None,
    ) -> None:
        if sdk_client is None:
            load_api_keys()
            resolved_key = api_key or os.environ.get(ENV_KEY_NAME)
            if not resolved_key:
                raise ValueError(
                    "Missing OPENROUTER_API_KEY. Run `yhwach key` or set it in `.env` / environment."
                )
            self._client = self._build_sdk_client(resolved_key)
        else:
            self._client = sdk_client

        self.router = router or ModelRouter()
        self.free_rate_limiter = free_rate_limiter or TokenBucketRateLimiter()
        self.cost_tracker = cost_tracker or CostTracker()
        self.max_retries_per_model = max_retries_per_model
        self._sleeper = sleeper
        self._dead_models: set[str] = set()

    def _build_sdk_client(self, resolved_key: str) -> OpenAI:
        return OpenAI(
            base_url=OPENROUTER_BASE_URL,
            api_key=resolved_key,
            default_headers={
                "HTTP-Referer": "https://github.com/yhwach-agent/yhwach",
                "X-Title": "yhwach-cli",
            },
        )

    def update_api_key(self, api_key: str) -> None:
        """Replace the active OpenRouter API key at runtime and reset failed-model state."""
        cleaned = api_key.strip()
        if not cleaned:
            raise ValueError("API key cannot be empty.")
        os.environ[ENV_KEY_NAME] = cleaned
        self._client = self._build_sdk_client(cleaned)
        self._dead_models.clear()

    def set_model(self, model: str | None) -> None:
        """Pin a specific OpenRouter model ID, or pass None to restore auto routing."""
        self.router.pinned_model = model
        if model:
            self._dead_models.discard(model)

    def _call_single_model(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> Any:
        if model.endswith(":free"):
            self.free_rate_limiter.acquire()

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        return self._client.chat.completions.create(**kwargs)

    def _normalize_response(self, model: str, raw_resp: Any) -> LLMResponse:
        choice = raw_resp.choices[0].message
        content: str | None = getattr(choice, "content", None)
        raw_tool_calls = getattr(choice, "tool_calls", None) or []

        parsed_calls: list[ToolCallRequest] = []
        for tc in raw_tool_calls:
            fn = tc.function
            args_dict = _parse_json_dict(fn.arguments)
            parsed_calls.append(
                ToolCallRequest(
                    id=tc.id,
                    name=fn.name,
                    arguments=args_dict,
                )
            )

        # Fallback: free models sometimes emit tool JSON inside markdown text.
        if not parsed_calls and content:
            parsed_calls = extract_tool_calls_from_text(content)

        usage = getattr(raw_resp, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0
        cost = self.cost_tracker.record(model, prompt_tokens, completion_tokens)

        return LLMResponse(
            content=content,
            tool_calls=parsed_calls,
            model_used=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost,
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        task_type: TaskType = TaskType.EXPLORE,
        tools: list[dict[str, Any]] | None = None,
        free_only: bool = False,
    ) -> LLMResponse:
        """Send chat completion using routed models with retry + fallback cascade."""
        candidates = self.router.select_candidates(task_type=task_type, free_only=free_only)
        active_candidates = [m for m in candidates if m not in self._dead_models] or candidates
        errors: list[str] = []

        for model in active_candidates:
            for attempt in range(self.max_retries_per_model + 1):
                try:
                    raw_resp = self._call_single_model(model, messages, tools)
                    return self._normalize_response(model, raw_resp)
                except (RateLimitError, APIConnectionError, InternalServerError) as exc:
                    errors.append(f"{model} (attempt {attempt + 1}): {exc}")
                    if attempt < self.max_retries_per_model:
                        delay = compute_backoff_delay(attempt)
                        self._sleeper(delay)
                    else:
                        self._dead_models.add(model)
                except APIStatusError as exc:
                    # Some search-only models (e.g. perplexity/sonar) reject OpenAI `tools`; retry once without tools.
                    if tools and exc.status_code in {400, 404} and "tool" in str(exc).lower():
                        try:
                            raw_resp = self._call_single_model(model, messages, None)
                            return self._normalize_response(model, raw_resp)
                        except Exception as inner_exc:
                            errors.append(f"{model} (without tools): {inner_exc}")
                            self._dead_models.add(model)
                            break
                    # Non-retriable HTTP error (e.g. 402 credits / 404 model missing) -> failover fast.
                    errors.append(f"{model}: HTTP {exc.status_code} {exc}")
                    self._dead_models.add(model)
                    break

        summary = "; ".join(errors)
        raise RuntimeError(f"All candidate models failed for task '{task_type.value}': {summary}")
