"""Context window compaction that preserves tool_call_id pairs and recent turns."""

import json
from typing import Any

COMPACT_PREVIEW_CHARS = 140


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimate token count cheaply (~4 chars per token across serialized messages)."""
    total_chars = sum(len(json.dumps(msg, ensure_ascii=False)) for msg in messages)
    return max(1, total_chars // 4)


def _group_turns(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group messages into atomic turns so an assistant tool_calls never splits from tool replies."""
    groups: list[list[dict[str, Any]]] = []
    i = 0

    while i < len(messages):
        msg = messages[i]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            group = [msg]
            i += 1
            while i < len(messages) and messages[i].get("role") == "tool":
                group.append(messages[i])
                i += 1
            groups.append(group)
        else:
            groups.append([msg])
            i += 1

    return groups


def _summarize_tool_message(
    tool_msg: dict[str, Any],
    tool_name: str,
) -> dict[str, Any]:
    """Replace verbose tool output with a compact 1-line summary while keeping tool_call_id."""
    raw_content = str(tool_msg.get("content", ""))
    if raw_content.startswith("[compacted "):
        return dict(tool_msg)

    first_line = raw_content.strip().splitlines()[0] if raw_content.strip() else "empty"
    if len(first_line) > COMPACT_PREVIEW_CHARS:
        first_line = first_line[:COMPACT_PREVIEW_CHARS] + "..."

    summary = (
        f"[compacted {tool_name} output ({len(raw_content)} chars): {first_line}]"
    )
    compacted = dict(tool_msg)
    compacted["content"] = summary
    return compacted


def compact_messages(
    messages: list[dict[str, Any]],
    token_threshold: int = 12_000,
    keep_recent_turns: int = 2,
) -> list[dict[str, Any]]:
    """Condense older tool outputs once `messages` exceeds `token_threshold`.

    Always preserves:
    - Leading system prompt and initial user goal
    - The most recent `keep_recent_turns` atomic turns uncompressed
    - Every `tool_call_id` linkage between assistant and tool messages
    """
    if estimate_tokens(messages) <= token_threshold:
        return [dict(m) for m in messages]

    # Preserve leading system + initial user task untouched.
    prefix_end = 0
    while prefix_end < len(messages) and messages[prefix_end].get("role") in {"system", "user"}:
        prefix_end += 1
        # Stop after the first user goal message.
        if messages[prefix_end - 1].get("role") == "user":
            break

    prefix = [dict(m) for m in messages[:prefix_end]]
    turn_groups = _group_turns(messages[prefix_end:])

    if len(turn_groups) <= keep_recent_turns:
        return [dict(m) for m in messages]

    split_idx = len(turn_groups) - keep_recent_turns
    older_groups = turn_groups[:split_idx]
    recent_groups = turn_groups[split_idx:]

    compacted_body: list[dict[str, Any]] = []
    for group in older_groups:
        assistant_msg = group[0]
        compacted_body.append(dict(assistant_msg))

        # Map tool_call_id -> tool function name for clearer summaries.
        id_to_name: dict[str, str] = {}
        for tc in assistant_msg.get("tool_calls") or []:
            tc_id = tc.get("id", "")
            fn_name = (tc.get("function") or {}).get("name", "tool")
            id_to_name[tc_id] = fn_name

        for follow_msg in group[1:]:
            if follow_msg.get("role") == "tool":
                tool_name = id_to_name.get(follow_msg.get("tool_call_id", ""), "tool")
                compacted_body.append(_summarize_tool_message(follow_msg, tool_name))
            else:
                compacted_body.append(dict(follow_msg))

    for group in recent_groups:
        for msg in group:
            compacted_body.append(dict(msg))

    return prefix + compacted_body
