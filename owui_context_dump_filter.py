"""
title: OWUI Context Dump (Filter)
author: fshnc
version: 0.2.2
required_open_webui_version: 0.14.3
description: Companion inlet filter. When the newest message carries an OWUI context checkpoint, replaces older history in the LLM request with that checkpoint anchor. Pure non-destructive request transform: never touches stored chats, never drops system messages, no-op when no checkpoint exists.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------
# Shared marker contract (keep identical in the companion action)
# --------------------------------------------------------------------------

DUMP_START = "<!-- OWUI_DUMP_START -->"
DUMP_END = "<!-- OWUI_DUMP_END -->"
CHECKPOINT_MARKER = "<!-- owui-context-dump:checkpoint:v1 -->"

_DUMP_BLOCK_RE = re.compile(
    re.escape(DUMP_START) + r".*?" + re.escape(DUMP_END), re.DOTALL
)
_FENCE_RE = re.compile(r"^```[A-Za-z0-9_-]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)
_ANY_FENCE_RE = re.compile(r"```[A-Za-z0-9_-]*\s*\n(.*?)\n?```", re.DOTALL)

DEFAULT_ACK = "Checkpoint loaded. Continuing from the checkpoint and newer messages."

LOG = logging.getLogger(__name__)
FILTER_ERROR_STATUS = "Context dump skipped due to filter error (check server logs)"


# --------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------


def content_to_text(content: Any) -> str:
    """Flatten string / multimodal-list / dict content to text. Media parts dropped."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                ptype = str(part.get("type") or "")
                if ptype in ("image_url", "input_image", "image", "audio", "input_audio", "video"):
                    continue
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
                elif isinstance(text, dict) and isinstance(text.get("value"), str):
                    parts.append(text["value"])
        return "\n".join(p for p in parts if p)
    if isinstance(content, dict):
        if isinstance(content.get("text"), str):
            return content["text"]
        return ""
    return str(content)


HANDOFF_OPEN = "[OWUI_HANDOFF]"
HANDOFF_CLOSE = "[/OWUI_HANDOFF]"


def _is_fence_line(stripped: str) -> bool:
    return stripped.startswith("```") or stripped.startswith("~~~")


def _has_v1_marker_standalone(text: str) -> bool:
    """True when CHECKPOINT_MARKER appears as an exact standalone line,
    outside any code fence. Prose mentions never count."""
    in_fence = False
    for line in (text or "").splitlines():
        stripped = line.strip()
        if _is_fence_line(stripped):
            in_fence = not in_fence
            continue
        if not in_fence and stripped == CHECKPOINT_MARKER:
            return True
    return False


def strict_marker_blocks(text: str) -> list:
    """Inner payloads of DUMP_START..DUMP_END blocks that satisfy the strict
    checkpoint contract:

    - start and end markers each sit on their own standalone line (never inline
      in prose or wrapped in backticks),
    - both markers are outside any Markdown code fence,
    - the payload between them carries [OWUI_HANDOFF] and [/OWUI_HANDOFF] on
      standalone lines.

    Quoted marker source code, fenced examples and docs snippets are ignored.
    """
    blocks: list = []
    current: Optional[list] = None
    in_fence = False
    for line in (text or "").splitlines():
        stripped = line.strip()
        if _is_fence_line(stripped):
            in_fence = not in_fence
            if current is not None:
                current.append(line)
            continue
        if not in_fence:
            if stripped == DUMP_START:
                current = []
                continue
            if stripped == DUMP_END and current is not None:
                inner_lines = {l.strip() for l in current}
                if HANDOFF_OPEN in inner_lines and HANDOFF_CLOSE in inner_lines:
                    blocks.append("\n".join(current))
                current = None
                continue
        if current is not None:
            current.append(line)
    return blocks


_legacy_fallback = False  # set from Filter.inlet per request


def _is_checkpoint_message(message: Any) -> bool:
    """Only a plain assistant message (no tool_calls/function_call) can carry a
    checkpoint. user / system / tool messages never trigger compaction.

    The v1 marker must appear as an exact standalone line outside any code
    fence. The legacy DUMP_START..DUMP_END block still matches for old chats,
    gated by the legacy_marker_fallback Valve (default off)."""
    if not isinstance(message, dict):
        return False
    if message.get("role") != "assistant":
        return False
    if _has_tool_fields(message):
        return False
    text = content_to_text(message.get("content"))
    if _has_v1_marker_standalone(text):
        return True
    return _legacy_fallback and bool(strict_marker_blocks(text))


def has_dump_markers(message: dict) -> bool:
    return _is_checkpoint_message(message)


def extract_dump_payload(message: dict) -> Optional[str]:
    """Return the clean checkpoint payload from a message, or None if absent.

    Handles a message with prose before the wrapper, multimodal content, and an
    inner fenced payload block. v1 checkpoints carry the payload as plain lines
    after the standalone marker with no DUMP wrapper; for those, everything
    after the marker line is the payload.
    """
    if not _is_checkpoint_message(message):
        return None
    text = content_to_text(message.get("content"))
    blocks = strict_marker_blocks(text)
    if not blocks:
        return _v1_payload_after_marker(text) or None
    inner = blocks[-1].strip()
    m = _FENCE_RE.match(inner)
    if m:
        return m.group(1).strip()
    fm = _ANY_FENCE_RE.search(inner)
    if fm:
        return fm.group(1).strip()
    return inner or None


def _v1_payload_after_marker(text: str) -> Optional[str]:
    """Payload of a v1 checkpoint: everything after the standalone marker line."""
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        if line.strip() == CHECKPOINT_MARKER:
            rest = "\n".join(lines[i + 1:]).strip()
            return rest or None
    return None


def _serialized_length(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, str):
        return len(value)
    try:
        return len(json.dumps(value, ensure_ascii=False, default=str))
    except Exception:
        return len(str(value))


def rough_chars(messages: list) -> int:
    """Approximate request characters, including tool protocol and odd content."""
    total = 0
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        total += _serialized_length(content) if isinstance(content, dict) else len(content_to_text(content))
        for key in ("tool_calls", "function_call"):
            total += _serialized_length(message.get(key))
    return total


def find_latest_checkpoint_index(messages: list) -> Optional[int]:
    """Index of the newest message carrying both dump markers, or None."""
    for idx in range(len(messages) - 1, -1, -1):
        if has_dump_markers(messages[idx]):
            return idx
    return None


_MEDIA_PART_TYPES = ("image_url", "input_image", "image", "audio", "input_audio", "video")


def _has_media_parts(content: Any) -> bool:
    if isinstance(content, list):
        return any(
            isinstance(part, dict) and str(part.get("type") or "") in _MEDIA_PART_TYPES
            for part in content
        )
    if isinstance(content, dict):
        return str(content.get("type") or "") in _MEDIA_PART_TYPES
    return False


def _has_tool_fields(message: dict) -> bool:
    for key in ("tool_calls", "function_call"):
        value = message.get(key)
        if isinstance(value, list) and value:
            return True
        if isinstance(value, dict) and value:
            return True
    return False


def _has_body(message: dict) -> bool:
    """True when the message carries usable text or media content."""
    content = message.get("content")
    return bool(content_to_text(content).strip()) or _has_media_parts(content)


def _is_empty_message(message: Any) -> bool:
    """Only truly empty non-tool, non-system messages are skippable.

    Tool-protocol messages (role == "tool", or an assistant carrying
    tool_calls/function_call) are never skipped here: dropping them breaks the
    tool_calls <-> tool pairing and makes the upstream API reject the request.
    """
    if not isinstance(message, dict):
        return True
    role = message.get("role")
    if role in ("tool", "system"):
        return False
    if role == "assistant" and _has_tool_fields(message):
        return False
    return not _has_body(message)


def _tool_call_id(entry: Any) -> Optional[str]:
    """Normalised string id of a tool_call entry, or None when unusable."""
    if isinstance(entry, dict):
        cid = entry.get("id")
        if cid is not None and str(cid):
            return str(cid)
    return None


def sanitize_tool_pairing(messages: list) -> list:
    """Enforce a strict tool_calls <-> tool pairing on a message slice.

    Works on shallow copies of message dicts; the input list and its dicts are
    never mutated. Drops orphaned tool replies, unpaired tool_calls entries,
    and assistant messages left with no content and no tool_calls.
    """
    out: list = []
    i = 0
    n = len(messages)
    while i < n:
        msg = messages[i]
        if not isinstance(msg, dict):
            i += 1
            continue
        role = msg.get("role")

        tool_calls = msg.get("tool_calls")
        if role == "assistant" and isinstance(tool_calls, list) and tool_calls:
            # contiguous tool replies immediately following this assistant
            j = i + 1
            replies: list = []
            while j < n and isinstance(messages[j], dict) and messages[j].get("role") == "tool":
                replies.append(messages[j])
                j += 1

            by_id: dict = {}
            for reply in replies:
                rid = reply.get("tool_call_id")
                rid = str(rid) if rid is not None and str(rid) else None
                if rid and rid not in by_id:
                    by_id[rid] = reply

            kept_calls: list = []
            pending_ids: list = []
            for call in tool_calls:
                cid = _tool_call_id(call)
                if cid and cid in by_id and cid not in pending_ids:
                    kept_calls.append(call)
                    pending_ids.append(cid)

            # Fallback: tool replies exist right after but the calls carry no
            # usable ids (e.g. legacy function_call shape) -> keep them as-is
            # rather than stripping a live tool turn.
            if not kept_calls and replies and not any(_tool_call_id(c) for c in tool_calls):
                kept_calls = list(tool_calls)
                pending_ids = [
                    str(r.get("tool_call_id"))
                    for r in replies
                    if r.get("tool_call_id") is not None and str(r.get("tool_call_id"))
                ]

            copy_msg = dict(msg)
            if kept_calls:
                copy_msg["tool_calls"] = list(kept_calls)
                out.append(copy_msg)
                emitted = set()
                for reply in replies:
                    rid = reply.get("tool_call_id")
                    rid = str(rid) if rid is not None and str(rid) else None
                    if rid in pending_ids and rid not in emitted:
                        out.append(dict(reply))
                        emitted.add(rid)
            else:
                copy_msg.pop("tool_calls", None)
                if _has_body(copy_msg) or _has_tool_fields(copy_msg):
                    out.append(copy_msg)
            i = j
            continue

        if role == "tool":
            # stray tool reply: no assistant tool_calls directly before it
            i += 1
            continue

        out.append(dict(msg))
        i += 1

    return out


def format_skipped_chars(chars: int) -> str:
    """Short human form for skipped characters: 690k, 1.2M."""
    if chars < 0:
        chars = 0
    if chars >= 1_000_000:
        return f"{chars / 1_000_000:.1f}M"
    if chars >= 1_000:
        return f"{round(chars / 1_000)}k"
    return str(chars)


def format_compaction_status(
    messages: list,
    checkpoint_index: int,
    orig_count: int,
    new_count: int,
    orig_chars: int,
    new_chars: int,
) -> str:
    """First turn after a checkpoint shows the dump; later turns show what was skipped.

    A turn is "first" when nothing but the current turn follows the checkpoint
    (a request body carries at most the user turn being sent). Once earlier
    turns pile up after the checkpoint, the same checkpoint is merely being
    reused on every later message, so say so instead.
    """
    trailing = [
        m for m in messages[checkpoint_index + 1:] if not _is_empty_message(m)
    ]
    if len(trailing) <= 1:
        return (
            f"Context dumped: {orig_count}->{new_count} msgs "
            f"(~{orig_chars:,}->{new_chars:,} chars)"
        )
    dropped = max(orig_count - new_count, 0)
    saved_k = format_skipped_chars(orig_chars - new_chars)
    return f"✓ Saved {dropped} msgs (~{saved_k} chars skipped)"


def build_compacted(
    messages: list,
    checkpoint_index: int,
    payload: str,
    ack_text: str,
) -> list:
    """
    Build the compacted request message list.

    - all leading role=system messages, unchanged
    - one user anchor holding the checkpoint payload
    - messages strictly after the checkpoint message, empty ones skipped
    - role-alternation guard: if the first trailing message is a user turn,
      insert an assistant ack so there are never back-to-back user turns
    """
    leading_system: list = []
    for message in messages:
        if isinstance(message, dict) and message.get("role") == "system":
            leading_system.append(message)
        else:
            break

    anchor = {"role": "user", "content": payload}

    trailing: list = []
    for message in messages[checkpoint_index + 1:]:
        if not _is_empty_message(message):
            trailing.append(message)

    # repair tool_calls <-> tool pairing BEFORE the role-alternation check, so
    # dropping leading orphaned tool replies can expose a user turn that still
    # needs the assistant ack.
    trailing = sanitize_tool_pairing(trailing)

    compacted = list(leading_system)
    compacted.append(anchor)

    if trailing:
        first_role = trailing[0].get("role")
        if first_role == "user":
            compacted.append({"role": "assistant", "content": ack_text})
        compacted.extend(trailing)

    return compacted


# --------------------------------------------------------------------------
# Plugin
# --------------------------------------------------------------------------


class Filter:
    class Valves(BaseModel):
        enabled_global: bool = Field(
            default=True,
            description="Master switch for checkpoint compaction in the LLM request.",
        )
        emit_status: bool = Field(
            default=True,
            description="Emit a visible status line with compaction stats so testing confirms it fired.",
        )
        ack_text: str = Field(
            default=DEFAULT_ACK,
            description="Assistant ack inserted when the first post-checkpoint message is a user turn.",
        )
        legacy_marker_fallback: bool = Field(
            default=False,
            description="Also accept the pre-v1 OWUI_DUMP_START/END block markers for old chats.",
        )

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def inlet(
        self,
        body: dict,
        __user__: Optional[dict] = None,
        __event_emitter__: Any = None,
    ) -> dict:
        try:
            if not self.valves.enabled_global:
                return body
            if not isinstance(body, dict):
                return body
            messages = body.get("messages")
            if not isinstance(messages, list) or not messages:
                return body

            global _legacy_fallback
            _legacy_fallback = bool(getattr(self.valves, "legacy_marker_fallback", False))
            try:
                index = find_latest_checkpoint_index(messages)
                if index is None:
                    return body  # pure no-op, no status event
                payload = extract_dump_payload(messages[index])
            finally:
                _legacy_fallback = False
            if not payload:
                return body

            orig_count = len(messages)
            orig_chars = rough_chars(messages)

            compacted = build_compacted(
                messages, index, payload, self.valves.ack_text
            )
            new_count = len(compacted)
            new_chars = rough_chars(compacted)

            # non-destructive: work on a shallow copy of the body and leave the
            # caller's message list untouched
            new_body = dict(body)
            new_body["messages"] = compacted

            if self.valves.emit_status and __event_emitter__:
                try:
                    result = __event_emitter__(
                        {
                            "type": "status",
                            "data": {
                                "description": format_compaction_status(
                                    messages,
                                    index,
                                    orig_count,
                                    new_count,
                                    orig_chars,
                                    new_chars,
                                ),
                                "done": True,
                            },
                        }
                    )
                    if hasattr(result, "__await__"):
                        await result
                except Exception:
                    pass

            return new_body
        except Exception as exc:
            # Fail visible without exposing transcript text, paths or secrets.
            LOG.warning("Context dump filter failed: %s", type(exc).__name__)
            if __event_emitter__:
                try:
                    result = __event_emitter__(
                        {
                            "type": "status",
                            "data": {"description": FILTER_ERROR_STATUS, "done": True},
                        }
                    )
                    if hasattr(result, "__await__"):
                        await result
                except Exception:
                    LOG.warning("Context dump warning could not be emitted")
            return body
