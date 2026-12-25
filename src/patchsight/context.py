"""Deterministic context compaction and conversation pruning."""

from __future__ import annotations

import json
from typing import Any


def compact_tool_output(text: str, max_chars: int = 4000) -> str:
    """Compact tool output deterministically with head+tail preservation."""
    if len(text) <= max_chars:
        return text
    if max_chars < 64:
        return text[:max_chars]

    marker_template = "\n... [{n} chars omitted] ...\n"
    # Reserve enough room for the omission marker
    reserve = len(marker_template.format(n=len(text)))
    available = max(1, max_chars - reserve)
    head_len = (available * 2) // 3
    tail_len = available - head_len
    omitted = len(text) - head_len - tail_len
    marker = marker_template.format(n=omitted)
    return f"{text[:head_len]}{marker}{text[-tail_len:] if tail_len > 0 else ''}"


def _message_char_len(msg: dict[str, Any]) -> int:
    content = msg.get("content")
    if isinstance(content, str):
        return len(content)
    try:
        return len(json.dumps(content, ensure_ascii=False))
    except TypeError:
        return len(str(content))


def _total_chars(messages: list[dict[str, Any]]) -> int:
    return sum(_message_char_len(m) for m in messages)


def prune_conversation(
    messages: list[dict[str, Any]],
    max_messages: int = 30,
    max_chars_total: int = 90000,
    keep_tail: int = 6,
) -> list[dict[str, Any]]:
    """Prune conversation while preserving system prompt, initial problem prompt, and last 6 messages.

    Stale middle `tool` outputs (such as large `read_file` dumps) are summarized first.
    If still over limits, oldest non-anchor middle messages are dropped.
    """
    if len(messages) <= max_messages and _total_chars(messages) <= max_chars_total:
        return [dict(m) for m in messages]

    if not messages:
        return []

    # Identify preserved prefix: leading system messages + first user message.
    prefix_end = 0
    for idx, msg in enumerate(messages):
        if msg.get("role") == "system":
            prefix_end = idx + 1
        else:
            break
    for idx in range(prefix_end, len(messages)):
        if messages[idx].get("role") == "user":
            prefix_end = idx + 1
            break

    tail_start = max(prefix_end, len(messages) - max(0, keep_tail))
    prefix = [dict(m) for m in messages[:prefix_end]]
    middle = [dict(m) for m in messages[prefix_end:tail_start]]
    tail = [dict(m) for m in messages[tail_start:]]

    # Step 1: Compact stale middle tool outputs when over char budget.
    if _total_chars(prefix + middle + tail) > max_chars_total:
        for msg in middle:
            if msg.get("role") == "tool" and isinstance(msg.get("content"), str):
                content = msg["content"]
                tool_name = str(msg.get("name") or "")
                if len(content) > 240:
                    if tool_name == "read_file":
                        msg["content"] = (
                            f"[Pruned stale read_file output: {len(content)} chars omitted]\n"
                            + compact_tool_output(content, max_chars=240)
                        )
                    else:
                        msg["content"] = compact_tool_output(content, max_chars=240)

    # Step 2: Drop oldest middle messages until both message count and char budget fit.
    dropped_count = 0
    while middle and (
        len(prefix) + len(middle) + len(tail) > max_messages
        or _total_chars(prefix + middle + tail) > max_chars_total
    ):
        middle.pop(0)
        dropped_count += 1

    result = list(prefix)
    if dropped_count > 0:
        result.append(
            {
                "role": "system",
                "content": f"[Context pruned: {dropped_count} earlier intermediate messages omitted.]",
            }
        )
    result.extend(middle)
    result.extend(tail)
    return result
