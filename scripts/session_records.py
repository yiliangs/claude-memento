"""Immutable, versioned session records for the Memento memory pipeline."""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from evidence import phrase_key


# Keep summaries and individual lesson fields small enough for retrieval.
MAX_TEXT_LENGTH = 500

_IDENTIFIER = re.compile(r"[A-Za-z0-9_-](?:[A-Za-z0-9._-]{0,126}[A-Za-z0-9_-])?")

_ITEM_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_ASSESSMENT_KEYS = {"admitted", "reason", "signals", "summary", "operations", "lesson"}
_SIGNALS = {
    "decision",
    "unresolved_question",
    "non_obvious_constraint",
    "reusable_failure_lesson",
    "material_project_state_change",
}
_OPERATION_FIELDS = {
    "open_thread": {"type", "id", "kind", "summary"},
    "update_thread": {"type", "id", "summary"},
    "resolve_thread": {"type", "id", "outcome"},
    "add_constraint": {"type", "id", "text"},
    "remove_constraint": {"type", "id", "reason"},
    "record_change": {"type", "summary"},
}
_THREAD_KINDS = {"decision", "question", "problem", "work"}


class RecordConflict(RuntimeError):
    """Raised when an immutable revision already contains different content."""


def validate_identifier(value: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("expected a safe project or session identifier")
    return value


def persist_record(record: dict, records_root: Path) -> Path:
    session_id = record["source"]["session_id"]
    revision = record["source"]["revision"]
    path = Path(records_root) / session_id / f"{revision}.json"
    content = json.dumps(record, ensure_ascii=False, indent=2) + "\n"

    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return _accept_identical(path, content)

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{revision}.", suffix=".tmp", dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
        try:
            os.link(temporary_name, path)
        except FileExistsError:
            return _accept_identical(path, content)
    finally:
        try:
            os.remove(temporary_name)
        except FileNotFoundError:
            pass
    return path


def build_record(snapshot: dict, assessment: dict) -> dict:
    """Combine mechanically owned source data with a validated assessment."""
    session_id = str(snapshot.get("session_id") or "")
    revision = snapshot.get("turn_count")
    validate_identifier(session_id)
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
        raise ValueError("snapshot turn_count must be a positive integer")

    assessment = validate_assessment(assessment)
    admitted = assessment["admitted"]
    reason = assessment["reason"]
    signals = assessment["signals"]
    operations = assessment["operations"]
    project = snapshot.get("project") or None
    validate_identifier(project)

    return {
        "schema_version": 1,
        "source": {
            "session_id": session_id,
            "revision": revision,
            "completed_at": snapshot.get("completed_at"),
            "recording_sha256": snapshot["recording_sha256"],
            "agent": snapshot.get("agent"),
            "snapshot_sha256": snapshot_sha256(snapshot),
        },
        "project": project,
        "admission": {
            "status": "admitted" if admitted else "rejected",
            "admitted": admitted,
            "reason": reason,
            "signals": signals,
        },
        "summary": assessment.get("summary"),
        "operations": operations,
        "lesson": assessment["lesson"],
    }


def snapshot_sha256(snapshot: dict) -> str:
    """Return the canonical content identity for one portable revision."""
    encoded = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _strip_code_fence(text):
    """Return the body of a single fenced block, or the text unchanged.

    The assessment contract asks for bare JSON, but the model intermittently
    wraps it in a ```json fence. Stripping one fence here keeps a formatting
    slip from discarding an otherwise valid assessment.
    """
    stripped = text.strip()
    if not stripped.startswith("```"):
        return text
    lines = stripped.splitlines()
    if len(lines) < 2 or not lines[-1].strip().startswith("```"):
        return text
    return "\n".join(lines[1:-1])


def parse_assessment(raw: str) -> dict:
    """Parse the single model-owned JSON assessment contract."""
    if not isinstance(raw, str):
        raise ValueError("model assessment must be JSON text")
    try:
        value = json.loads(_strip_code_fence(raw))
    except json.JSONDecodeError as error:
        raise ValueError("model assessment is not valid JSON") from error
    if not isinstance(value, dict):
        raise ValueError("expected an assessment object")
    return value


def validate_assessment(value: dict) -> dict:
    """Validate and normalize admission plus typed project operations."""
    if not isinstance(value, dict) or set(value) != _ASSESSMENT_KEYS:
        raise ValueError("assessment fields differ from the contract")
    admitted = value["admitted"]
    if not isinstance(admitted, bool):
        raise ValueError("assessment admitted must be boolean")
    reason = _required_text(value["reason"], "assessment reason")
    signals = value["signals"]
    if (
        not isinstance(signals, list)
        or any(not isinstance(signal, str) or signal not in _SIGNALS for signal in signals)
        or len(signals) != len(set(signals))
    ):
        raise ValueError("assessment signals contain invalid or duplicate values")
    operations = value["operations"]
    if not isinstance(operations, list):
        raise ValueError("assessment operations must be a list")

    summary = value["summary"]
    lesson = value["lesson"]
    if admitted:
        summary = _required_text(summary, "admitted session summary")
        if not signals or not operations:
            raise ValueError("an admitted session requires signals and operations")
        operations = [_validate_operation(operation) for operation in operations]
        if lesson is not None:
            lesson = _validate_lesson(lesson)
    elif signals or operations or summary is not None or lesson is not None:
        raise ValueError("a rejected session cannot carry project changes")

    return {
        "admitted": admitted,
        "reason": reason,
        "signals": list(signals),
        "lesson": lesson,
        "summary": summary,
        "operations": operations,
    }


def _validate_lesson(lesson):
    fields = {"title", "wall", "resolution", "pitfalls", "transfers_to", "still_true", "keywords"}
    if not isinstance(lesson, dict) or set(lesson) != fields:
        raise ValueError("lesson fields differ from the contract")
    terms = lesson["keywords"]
    if not isinstance(terms, list) or not 1 <= len(terms) <= 12:
        raise ValueError("a lesson needs 1 to 12 keywords")
    terms = list(dict.fromkeys(_required_text(term, "keyword").lower() for term in terms))
    if any(len(t) > 60 or not phrase_key(t) for t in terms):
        raise ValueError("keywords must be searchable phrases of at most 60 characters")
    title = _required_text(lesson["title"], "title")
    if len(title) > 80:
        raise ValueError("lesson title exceeds 80 characters")
    return {
        "title": title,
        "pitfalls": _required_text(lesson["pitfalls"], "pitfalls"),
        "transfers_to": _required_text(lesson["transfers_to"], "transfers_to"),
        "wall": _required_text(lesson["wall"], "wall"),
        "resolution": _required_text(lesson["resolution"], "resolution"),
        "still_true": _required_text(lesson["still_true"], "still_true"),
        "keywords": terms,
    }


def _validate_operation(operation):
    if not isinstance(operation, dict):
        raise ValueError("project operation must be an object")
    operation_type = operation.get("type")
    expected_fields = _OPERATION_FIELDS.get(operation_type) if isinstance(operation_type, str) else None
    if expected_fields is None or set(operation) != expected_fields:
        raise ValueError("project operation fields differ from the typed contract")

    normalized = {"type": operation_type}
    if "id" in expected_fields:
        item_id = operation.get("id")
        if not isinstance(item_id, str) or not _ITEM_ID.fullmatch(item_id):
            raise ValueError("project operation id must be lower-kebab-case")
        normalized["id"] = item_id
    if operation_type == "open_thread":
        kind = operation.get("kind")
        if not isinstance(kind, str) or kind not in _THREAD_KINDS:
            raise ValueError("open_thread kind is invalid")
        normalized["kind"] = kind
    for field in ("summary", "text", "outcome", "reason"):
        if field in expected_fields:
            normalized[field] = _required_text(operation.get(field), f"operation {field}")
    return normalized


def _required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    text = " ".join(value.split())
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"{label} exceeds {MAX_TEXT_LENGTH} characters")
    return text


def _accept_identical(path, expected):
    try:
        current = path.read_text(encoding="utf-8")
    except OSError as error:
        raise RecordConflict(f"cannot verify existing session record: {path}") from error
    if json.loads(current) != json.loads(expected):
        raise RecordConflict(f"session record revision already exists with different content: {path}")
    return path
