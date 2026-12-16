"""Normalize completed Claude Code and Codex JSONL recordings for review."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def read_snapshot(path: Path, project: str) -> dict:
    """Bind one cumulative assessment to the exact native file read for review."""
    raw = path.read_bytes()
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not records or not all(isinstance(item, dict) for item in records):
        raise ValueError("expected JSONL objects from one session")
    for record in records:
        if record.get("type") == "session_meta":
            identifier = (record.get("payload") or {}).get("id") if isinstance(record.get("payload"), dict) else None
        else:
            identifier = record.get("sessionId")
        if identifier is not None and not isinstance(identifier, str):
            raise ValueError("invalid recording identifier")
        stamp = record.get("timestamp")
        if stamp is not None and not isinstance(stamp, str):
            raise ValueError("invalid recording timestamp")
    agent = _native_agent(records)
    if agent == "codex":
        ids = {r["payload"].get("id") for r in records if r.get("type") == "session_meta"
               and isinstance(r.get("payload"), dict)}
    else:
        ids = {r["sessionId"] for r in records if r.get("sessionId")}
    if len(ids) != 1 or not isinstance(next(iter(ids)), str):
        raise ValueError("expected one native session ID")
    turns = _native_turns(records)
    if not turns or not turns[-1]["assistant"]:
        raise ValueError("use a completed recording with a final assistant reply")
    completed = datetime.fromisoformat(turns[-1]["_completed_at"].replace("Z", "+00:00"))
    if completed.tzinfo is None:
        raise ValueError("use a timestamp with a time zone")
    return {
        "session_id": ids.pop(),
        "project": project,
        "agent": agent,
        "turn_count": len(turns),
        "completed_at": completed.astimezone(timezone.utc).isoformat(),
        "recording_sha256": hashlib.sha256(raw).hexdigest(),
        "turns": turns,
    }


# User-role text the harness writes on its own: slash-command envelopes, task
# notifications, injected reminders. Claude Code raises UserPromptSubmit for a
# task notification it dequeues into a running turn, so a hook that treated
# every submit as a prompt would open turns the recording never shows.
INTERNAL_USER_PREFIXES = (
    "<apps_instructions",
    "<collaboration_mode",
    "<command-message",
    "<command-name",
    "<developer",
    "<environment_context",
    "<local-command",
    "<permissions",
    "<plugins_instructions",
    "<recommended_plugins",
    "<skill",
    "<system-reminder",
    "<task-notification",
)


def _is_internal_prompt(text):
    return str(text).lstrip().lower().startswith(INTERNAL_USER_PREFIXES)


def _native_turns(records):
    if not records:
        return []
    has_codex_events = any(_codex_user_event(record) is not None for record in records)
    turns = []
    current = None

    for record in records:
        prompt = _prompt_record(record, has_codex_events)
        if prompt is not None:
            text, prompt_id = prompt
            internal = _is_internal_prompt(text)
            # Claude Code writes several user records per prompt: the typed
            # text, a companion carrying a pasted image's source or an expanded
            # skill body, and an interruption marker. They share a promptId and
            # are one turn. Harness-authored text never opens a turn on its
            # own; a task notification dequeued mid-turn stays inside the turn.
            if (
                current is not None
                and prompt_id is not None
                and current["prompt_id"] == prompt_id
            ):
                if text and not internal:
                    current["user"] = f"{current['user']}\n{text}" if current["user"] else text
                continue
            if internal:
                continue
            if current is not None:
                turns.append(_finish_native_turn(current, len(turns) + 1))
            current = {
                "prompt_id": prompt_id,
                "timestamp": record.get("timestamp") or "",
                "completed_at": record.get("timestamp") or "",
                "user": text,
                "assistant_parts": [],
            }
            continue
        if current is None:
            continue
        if isinstance(record.get("timestamp"), str) and record["timestamp"]:
            current["completed_at"] = record["timestamp"]
        assistant_text = _assistant_text(record)
        if assistant_text:
            current["assistant_parts"].append(assistant_text)
    if current is not None:
        turns.append(_finish_native_turn(current, len(turns) + 1))
    return turns


def _native_agent(records):
    if any(_codex_user_event(record) is not None for record in records):
        return "codex"
    return "claude"


def _prompt_record(record, has_codex_events):
    """Return (text, prompt id) for a user-authored record, else None."""
    event_text = _codex_user_event(record)
    if event_text is not None:
        return event_text, None
    if has_codex_events:
        return None
    text = _user_text(record)
    if text is None:
        return None
    prompt_id = record.get("promptId")
    return text, (str(prompt_id) if prompt_id else None)


def _codex_user_event(record):
    payload = record.get("payload")
    if (
        record.get("type") == "event_msg"
        and isinstance(payload, dict)
        and payload.get("type") == "user_message"
        and isinstance(payload.get("message"), str)
    ):
        return payload["message"]
    return None


def _finish_native_turn(value, turn):
    return {
        "turn": turn,
        "timestamp": value["timestamp"],
        "user": value["user"],
        "assistant": "\n".join(value["assistant_parts"]).strip(),
        "_completed_at": value["completed_at"],
    }


def _user_text(record):
    if record.get("type") == "user":
        message = record.get("message", {})
        return _content_text(message.get("content") if isinstance(message, dict) else None)
    payload = record.get("payload", {})
    if (
        isinstance(payload, dict)
        and record.get("type") == "response_item"
        and payload.get("type") == "message"
        and payload.get("role") == "user"
    ):
        return _content_text(payload.get("content"))
    return None


def _assistant_text(record):
    if record.get("type") == "assistant":
        message = record.get("message", {})
        return _content_text(message.get("content") if isinstance(message, dict) else None)
    payload = record.get("payload", {})
    if (
        isinstance(payload, dict)
        and record.get("type") == "response_item"
        and payload.get("type") == "message"
        and payload.get("role") == "assistant"
    ):
        return _content_text(payload.get("content"))
    return None


def _content_text(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    texts = [
        block.get("text", "")
        for block in content
        if isinstance(block, dict)
        and block.get("type") in ("text", "input_text", "output_text")
        and isinstance(block.get("text"), str) and block["text"]
    ]
    return "\n".join(texts) if texts else None
