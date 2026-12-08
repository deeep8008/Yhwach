"""Task-aware model selection and fallback cascade definitions."""

from enum import Enum


class TaskType(str, Enum):
    """Classifies agent turns by reasoning difficulty."""

    EXPLORE = "explore"  # Search code, read files, summarize logs -> :free first
    PATCH = "patch"      # Diagnose root cause & generate code edits -> smart tier first


DEFAULT_EXPLORE_CHAIN: list[str] = [
    "nvidia/nemotron-3.5-lightning:free",
    "google/gemma-4-31b-it:free",
    "deepseek/deepseek-chat",
]

DEFAULT_PATCH_CHAIN: list[str] = [
    "deepseek/deepseek-chat",
    "openai/gpt-4o-mini",
    "nvidia/nemotron-3.5-lightning:free",
    "google/gemma-4-31b-it:free",
]

# Curated OpenRouter shortcuts shown in `yhwach chat` model picker (`0` = auto).
MODEL_PRESETS: list[tuple[str, str, str]] = [
    ("auto", "", "Automatic (nemotron explore -> deepseek patch)"),
    ("nemotron", "nvidia/nemotron-3.5-lightning:free", "NVIDIA Nemotron 3.5 Lightning (:free)"),
    ("gemma", "google/gemma-4-31b-it:free", "Google Gemma 4 31B (:free)"),
    ("deepseek", "deepseek/deepseek-chat", "DeepSeek Chat (low-cost coding)"),
    ("openai", "openai/gpt-4o-mini", "OpenAI GPT-4o mini (fast)"),
    ("online", "openai/gpt-4o-mini:online", "OpenAI GPT-4o mini + live web search"),
    ("sonar", "perplexity/sonar", "Perplexity Sonar (live web search)"),
    ("gpt4o", "openai/gpt-4o", "OpenAI GPT-4o (flagship)"),
    ("claude", "anthropic/claude-sonnet-4", "Anthropic Claude Sonnet 4"),
    ("hydrogen", "google/gemini-4-hydrogen", "Google Gemini 4 Hydrogen"),
    ("carbon", "google/gemini-4-carbon", "Google Gemini 4 Carbon (flagship)"),
]

_EXTRA_ALIASES: dict[str, str] = {
    "gpt-4o-mini": "openai/gpt-4o-mini",
    "gpt-4o-mini:online": "openai/gpt-4o-mini:online",
    "gpt-4o": "openai/gpt-4o",
    "sonnet": "anthropic/claude-sonnet-4",
    "claude-sonnet": "anthropic/claude-sonnet-4",
    "perplexity": "perplexity/sonar",
    "gemini": "google/gemini-4-hydrogen",
    "gemini-hydrogen": "google/gemini-4-hydrogen",
    "gemini-carbon": "google/gemini-4-carbon",
}


def resolve_model_choice(choice: str) -> str | None:
    """Resolve a menu number, shortcut alias, or OpenRouter ID into a model string (None = auto)."""
    cleaned = choice.strip()
    lower = cleaned.lower()
    for prefix in ("/models ", "/model "):
        if lower.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            lower = cleaned.lower()
            break

    if not cleaned or lower in {"0", "auto", "default"}:
        return None

    if cleaned.isdigit():
        idx = int(cleaned)
        if 1 <= idx < len(MODEL_PRESETS):
            return MODEL_PRESETS[idx][1]

    for alias, model_id, _ in MODEL_PRESETS[1:]:
        if lower == alias:
            return model_id

    if lower in _EXTRA_ALIASES:
        return _EXTRA_ALIASES[lower]

    return cleaned


class ModelRouter:
    """Selects an ordered list of fallback models for a given task complexity."""

    def __init__(
        self,
        explore_chain: list[str] | None = None,
        patch_chain: list[str] | None = None,
        pinned_model: str | None = None,
    ) -> None:
        self.explore_chain = list(explore_chain or DEFAULT_EXPLORE_CHAIN)
        self.patch_chain = list(patch_chain or DEFAULT_PATCH_CHAIN)
        self.pinned_model = pinned_model

    def select_candidates(self, task_type: TaskType, free_only: bool = False) -> list[str]:
        """Return prioritized model IDs for `task_type`, optionally restricting to `:free`."""
        chain = self.explore_chain if task_type == TaskType.EXPLORE else self.patch_chain
        if self.pinned_model:
            if free_only and not self.pinned_model.endswith(":free"):
                return [m for m in self.explore_chain if m.endswith(":free")]
            return [self.pinned_model]

        if not free_only:
            return list(chain)

        free_models = [model for model in chain if model.endswith(":free")]
        if not free_models:
            # Ensure free_only still has a free fallback if custom patch_chain omitted one.
            return [m for m in self.explore_chain if m.endswith(":free")]
        return free_models
