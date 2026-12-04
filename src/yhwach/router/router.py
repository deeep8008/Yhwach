"""Task-aware model selection and fallback cascade definitions."""

from enum import Enum


class TaskType(str, Enum):
    """Classifies agent turns by reasoning difficulty."""

    EXPLORE = "explore"  # Search code, read files, summarize logs -> :free first
    PATCH = "patch"      # Diagnose root cause & generate code edits -> smart tier first


DEFAULT_EXPLORE_CHAIN: list[str] = [
    "qwen/qwen-2.5-coder-32b-instruct:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "deepseek/deepseek-chat",
]

DEFAULT_PATCH_CHAIN: list[str] = [
    "deepseek/deepseek-chat",
    "openai/gpt-4o-mini",
    "qwen/qwen-2.5-coder-32b-instruct:free",
]


class ModelRouter:
    """Selects an ordered list of fallback models for a given task complexity."""

    def __init__(
        self,
        explore_chain: list[str] | None = None,
        patch_chain: list[str] | None = None,
    ) -> None:
        self.explore_chain = list(explore_chain or DEFAULT_EXPLORE_CHAIN)
        self.patch_chain = list(patch_chain or DEFAULT_PATCH_CHAIN)

    def select_candidates(self, task_type: TaskType, free_only: bool = False) -> list[str]:
        """Return prioritized model IDs for `task_type`, optionally restricting to `:free`."""
        chain = self.explore_chain if task_type == TaskType.EXPLORE else self.patch_chain
        if not free_only:
            return list(chain)

        free_models = [model for model in chain if model.endswith(":free")]
        if not free_models:
            # Ensure free_only still has a free fallback if custom patch_chain omitted one.
            return [m for m in self.explore_chain if m.endswith(":free")]
        return free_models
