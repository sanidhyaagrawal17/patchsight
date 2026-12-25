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


def strip_old_images(
    messages: list[dict[str, Any]],
    keep_last_n: int = 1,
) -> list[dict[str, Any]]:
    """Preserve text parts and keep only the most recent `keep_last_n` image_url blocks.

    Any older `image_url` content parts are replaced with a concise text placeholder
    so repeated screenshots do not accumulate multi-thousand-token base64 payloads.
    Returns shallow-copied messages without mutating inputs.
    """
    image_positions: list[tuple[int, int]] = []
    for msg_idx, msg in enumerate(messages):
        content = msg.get("content")
        if isinstance(content, list):
            for part_idx, part in enumerate(content):
                if isinstance(part, dict) and part.get("type") == "image_url":
                    image_positions.append((msg_idx, part_idx))

    keep_count = max(0, keep_last_n)
    if len(image_positions) <= keep_count:
        return [dict(m) for m in messages]

    strip_positions = set(image_positions[: len(image_positions) - keep_count])
    result: list[dict[str, Any]] = []
    for msg_idx, msg in enumerate(messages):
        content = msg.get("content")
        if isinstance(content, list):
            new_parts: list[Any] = []
            changed = False
            for part_idx, part in enumerate(content):
                if (msg_idx, part_idx) in strip_positions:
                    new_parts.append(
                        {
                            "type": "text",
                            "text": "[prior screenshot omitted to preserve token budget]",
                        }
                    )
                    changed = True
                else:
                    new_parts.append(part)
            if changed:
                copied = dict(msg)
                copied["content"] = new_parts
                result.append(copied)
            else:
                result.append(dict(msg))
        else:
            result.append(dict(msg))
    return result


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
    messages = strip_old_images(messages, keep_last_n=1)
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

    # Group messages after prefix into atomic units:
    # each assistant message with tool_calls + all immediately following role=="tool" messages.
    units: list[list[dict[str, Any]]] = []
    idx = prefix_end
    while idx < len(messages):
        msg = dict(messages[idx])
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            unit = [msg]
            idx += 1
            while idx < len(messages) and messages[idx].get("role") == "tool":
                unit.append(dict(messages[idx]))
                idx += 1
            units.append(unit)
        else:
            units.append([msg])
            idx += 1

    # Snap tail_start to a unit boundary so tail NEVER starts with an orphaned tool message.
    target_tail = max(0, keep_tail)
    tail_unit_idx = len(units)
    tail_count = 0
    while tail_unit_idx > 0 and tail_count < target_tail:
        tail_unit_idx -= 1
        tail_count += len(units[tail_unit_idx])

    prefix = [dict(m) for m in messages[:prefix_end]]
    middle_units = units[:tail_unit_idx]
    tail = [m for unit in units[tail_unit_idx:] for m in unit]

    # Step 1: Compact stale middle tool outputs when over char budget.
    middle_flat = [m for unit in middle_units for m in unit]
    if _total_chars(prefix + middle_flat + tail) > max_chars_total:
        for msg in middle_flat:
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

    # Step 2: Drop oldest whole units from middle until both message count (including notice)
    # and char budget fit.
    prefix_chars = _total_chars(prefix)
    tail_chars = _total_chars(tail)
    middle_msg_count = sum(len(u) for u in middle_units)
    middle_chars = sum(_total_chars(u) for u in middle_units)
    dropped_count = 0

    while middle_units:
        notice_slot = 1 if dropped_count > 0 else 0
        current_msg_count = len(prefix) + notice_slot + middle_msg_count + len(tail)
        current_char_count = prefix_chars + middle_chars + tail_chars
        if current_msg_count <= max_messages and current_char_count <= max_chars_total:
            break
        popped = middle_units.pop(0)
        dropped_count += len(popped)
        middle_msg_count -= len(popped)
        middle_chars -= _total_chars(popped)

    result = list(prefix)
    if dropped_count > 0:
        result.append(
            {
                "role": "system",
                "content": f"[Context pruned: {dropped_count} earlier intermediate messages omitted.]",
            }
        )
    for unit in middle_units:
        result.extend(unit)
    result.extend(tail)
    return result
