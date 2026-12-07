"""Autonomous self-correcting coding agent loop with cycle detection."""

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

from yhwach.context.compactor import compact_messages
from yhwach.router.client import OpenRouterClient
from yhwach.router.router import TaskType
from yhwach.sandbox.base import ExecutionBackend
from yhwach.state import AgentConfig, AgentRunResult, StepEvent
from yhwach.tools.base import ToolResult
from yhwach.tools.code_search import IGNORED_DIRS
from yhwach.tools.registry import dispatch_tool, get_openai_tool_schemas

SYSTEM_PROMPT = """You are yhwach, an autonomous, surgical software engineering agent.
Your job is to diagnose and fix bugs in the target repository safely and efficiently.

Rules for tools:
1. Use `search_code` to locate relevant files and symbols.
2. Use `read_file` to inspect exact code and tests before editing.
3. Use `apply_patch` with exact Search/Replace blocks to edit existing files:
   <<<<<<< SEARCH
   old code lines
   =======
   new code lines
   >>>>>>> REPLACE
   Use `write_file` when creating new files (or set `overwrite=True` if replacing an entire file).
4. Use `run_command` to run tests (e.g. `pytest -v` or `python -m pytest -v`).
   - Only allowed executables: pytest, python, python3, uv, ruff, mypy, node, npm.
   - NEVER use shell operators (`&&`, `||`, `;`, `|`, `>`, `<`) or `cd` in `run_command`.
   - NEVER re-run the same failing test command without calling `apply_patch` to change code first.
5. NEVER paste `<<<<<<< SEARCH` diffs in plain text or ask the user for permission to apply patches. Always call `apply_patch` directly and verify ALL tests pass via `run_command` before giving your final answer."""


def _list_repo_files(repo_root: Path, max_files: int = 100) -> list[str]:
    """List relative repository file paths upfront so the agent never guesses filenames."""
    resolved_root = repo_root.resolve()
    files: list[str] = []

    for dirpath, dirnames, filenames in os.walk(resolved_root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for filename in sorted(filenames):
            full_path = Path(dirpath) / filename
            try:
                rel = full_path.resolve().relative_to(resolved_root).as_posix()
            except ValueError:
                continue
            files.append(rel)
            if len(files) >= max_files:
                return files

    return files


def _tool_signature(name: str, arguments: dict[str, Any]) -> str:
    """Create a deterministic hash of a tool call to detect stuck repeat loops."""
    canonical = json.dumps({"name": name, "args": arguments}, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _format_tool_payload(result: ToolResult) -> str:
    """Serialize ToolResult cleanly for the OpenAI `role: tool` message."""
    if result.success:
        return result.output
    parts = [f"ERROR: {result.error or 'Tool failed.'}"]
    if result.output:
        parts.append(result.output)
    return "\n".join(parts)


class CodingAgent:
    """Orchestrates tool execution, task-aware routing, compaction, and loop detection."""

    def __init__(
        self,
        client: OpenRouterClient,
        config: AgentConfig | None = None,
        backend: ExecutionBackend | None = None,
    ) -> None:
        self.client = client
        self.config = config or AgentConfig()
        self.backend = backend

    def _choose_task_type(self, turn: int, previous_tools: list[str]) -> TaskType:
        """Route initial/search turns to :free tier and escalate reasoning/patch turns."""
        if turn == 1:
            return TaskType.EXPLORE
        if previous_tools and all(t == "search_code" for t in previous_tools):
            return TaskType.EXPLORE
        return TaskType.PATCH

    def run(
        self,
        repo_root: Path,
        task: str,
        on_step: Callable[[StepEvent], None] | None = None,
        history: list[dict[str, Any]] | None = None,
    ) -> AgentRunResult:
        """Run the autonomous loop inside `repo_root` until resolved or cutoff reached.

        When `history` is provided, appends the new user message and assistant replies
        in-place so multi-turn interactive chat sessions preserve context.
        """
        repo_files = _list_repo_files(repo_root)
        files_preview = "\n".join(f"- {f}" for f in repo_files) if repo_files else "(empty)"
        system_prompt = f"{SYSTEM_PROMPT}\n\nRepository files:\n{files_preview}"

        if history is None:
            messages: list[dict[str, Any]] = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": task},
            ]
        else:
            messages = history
            if not messages:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": task})

        tool_schemas = get_openai_tool_schemas()
        steps: list[StepEvent] = []
        previous_tools: list[str] = []
        last_turn_signatures: list[str] = []
        consecutive_repeats = 0
        bailout_nudges = 0
        saw_run_command = False
        last_run_exit_nonzero = False

        for turn in range(1, self.config.max_turns + 1):
            if self.client.cost_tracker.total_cost_usd >= self.config.max_cost_usd:
                return AgentRunResult(
                    resolved=False,
                    summary="Stopped: session cost budget exceeded.",
                    stop_reason="budget_exceeded",
                    turns_used=turn - 1,
                    total_cost_usd=self.client.cost_tracker.total_cost_usd,
                    steps=steps,
                )

            compacted_messages = compact_messages(
                messages,
                token_threshold=self.config.token_compact_threshold,
                keep_recent_turns=self.config.keep_recent_turns,
            )
            task_type = self._choose_task_type(turn, previous_tools)

            response = self.client.chat(
                messages=compacted_messages,
                task_type=task_type,
                tools=tool_schemas,
                free_only=self.config.free_only,
            )

            # Final answer (no tool calls requested) -> check for lazy text-only bailout in fix mode.
            if not response.tool_calls:
                final_text = response.content or "Task completed."
                lower_text = final_text.lower()
                looks_like_bailout = (
                    "<<<<<<< search" in lower_text
                    or "would you like me to" in lower_text
                    or "shall i proceed" in lower_text
                    or "could you please confirm" in lower_text
                    or "do not exist" in lower_text
                    or (not saw_run_command)
                    or last_run_exit_nonzero
                )
                if history is None and looks_like_bailout and bailout_nudges < 2:
                    bailout_nudges += 1
                    messages.append({"role": "assistant", "content": final_text})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Do NOT stop early, ask the user, or print patches as text. "
                                "Read the listed repository files via `read_file`, edit them via "
                                "`apply_patch`, and verify all tests pass via `run_command`."
                            ),
                        }
                    )
                    previous_tools = ["apply_patch"]
                    continue

                messages.append({"role": "assistant", "content": final_text})
                event = StepEvent(
                    turn=turn,
                    task_type=task_type,
                    model_used=response.model_used,
                    tool_calls=[],
                    cost_usd=response.cost_usd,
                    message=final_text,
                )
                steps.append(event)
                if on_step:
                    on_step(event)

                return AgentRunResult(
                    resolved=True,
                    summary=final_text,
                    stop_reason="completed",
                    turns_used=turn,
                    total_cost_usd=self.client.cost_tracker.total_cost_usd,
                    steps=steps,
                )

            # Append assistant message preserving every tool_call_id.
            assistant_tool_calls = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments),
                    },
                }
                for tc in response.tool_calls
            ]
            messages.append(
                {
                    "role": "assistant",
                    "content": response.content,
                    "tool_calls": assistant_tool_calls,
                }
            )

            current_signatures: list[str] = []
            current_tool_names: list[str] = []

            for tc in response.tool_calls:
                current_tool_names.append(tc.name)
                current_signatures.append(_tool_signature(tc.name, tc.arguments))

                result = dispatch_tool(
                    repo_root=repo_root,
                    name=tc.name,
                    raw_args=tc.arguments,
                    backend=self.backend,
                    command_timeout=self.config.command_timeout,
                )
                if tc.name == "run_command":
                    saw_run_command = True
                    last_run_exit_nonzero = (not result.success) or ("exit_code=0" not in result.output)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": _format_tool_payload(result),
                    }
                )

            event = StepEvent(
                turn=turn,
                task_type=task_type,
                model_used=response.model_used,
                tool_calls=current_tool_names,
                cost_usd=response.cost_usd,
                message=response.content,
            )
            steps.append(event)
            if on_step:
                on_step(event)

            # Cycle detection: nudge once, hard-stop if the model stays stuck 3 turns in a row.
            if last_turn_signatures and current_signatures == last_turn_signatures:
                consecutive_repeats += 1
                if consecutive_repeats >= 3:
                    return AgentRunResult(
                        resolved=False,
                        summary="Stopped: repeated the exact same action 3 times without progress.",
                        stop_reason="stuck_in_loop",
                        turns_used=turn,
                        total_cost_usd=self.client.cost_tracker.total_cost_usd,
                        steps=steps,
                    )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Repeated identical action detected. Do NOT repeat the same command "
                            "or read again — analyze the error and apply a fix via `apply_patch`."
                        ),
                    }
                )
            else:
                consecutive_repeats = 0

            last_turn_signatures = current_signatures
            previous_tools = current_tool_names

        return AgentRunResult(
            resolved=False,
            summary=f"Stopped after reaching max_turns ({self.config.max_turns}).",
            stop_reason="max_turns",
            turns_used=self.config.max_turns,
            total_cost_usd=self.client.cost_tracker.total_cost_usd,
            steps=steps,
        )
