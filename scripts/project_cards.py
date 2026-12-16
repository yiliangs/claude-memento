"""Deterministic projection from immutable session records to project briefings."""

import json


RECENT_CHANGE_LIMIT = 5
BRIEFING_CHAR_BUDGET = 7200


class ProjectionError(ValueError):
    """Raised when a typed operation cannot be applied to its project state."""


def build_project_card(project: str, records: list[dict]) -> dict:
    """Rebuild one bounded project briefing from the latest valid revisions."""
    constraints = {}
    threads = {}
    changes = []

    latest = latest_revisions(records)
    ordered = sorted(
        (record for record in latest if record.get("project") == project),
        key=lambda record: (
            (record.get("source") or {}).get("completed_at") or "",
            (record.get("source") or {}).get("session_id") or "",
        ),
    )
    for record in ordered:
        admission = record.get("admission") or {}
        if not admission.get("admitted"):
            continue
        source_record = _source_record(record)
        for operation in record.get("operations") or []:
            _apply(operation, source_record, constraints, threads)
        summary = record.get("summary")
        if summary:
            changes.append({"summary": summary, "source_record": source_record})

    card = {
        "schema_version": 2,
        "project": project,
        "constraints": list(constraints.values()),
        "open_threads": list(threads.values()),
        "recent_changes": changes[-RECENT_CHANGE_LIMIT:],
    }
    return _bound_card(card)


def latest_revisions(records: list[dict]) -> list[dict]:
    latest = {}
    for record in records:
        source = record.get("source") if isinstance(record, dict) else None
        if not isinstance(source, dict):
            raise ProjectionError("session record has no source object")
        session_id = source.get("session_id")
        revision = source.get("revision")
        if not isinstance(session_id, str) or not session_id:
            raise ProjectionError("session record has no source session_id")
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
            raise ProjectionError("session record revision must be a positive integer")
        admission = record.get("admission") or {}
        if admission.get("status") == "error":
            continue
        current = latest.get(session_id)
        if current is None or revision > current[0]:
            latest[session_id] = (revision, record)
    return [value[1] for value in latest.values()]


def _source_record(record):
    source = record["source"]
    return f"{source['session_id']}/{source['revision']}.json"


def _apply(operation, source_record, constraints, threads):
    if not isinstance(operation, dict):
        raise ProjectionError("project operation must be an object")
    operation_type = operation.get("type")
    item_id = operation.get("id")
    if operation_type == "add_constraint":
        constraints.pop(item_id, None)
        constraints[item_id] = {
            "id": item_id,
            "text": operation["text"],
            "source_record": source_record,
        }
    elif operation_type == "remove_constraint":
        # Idempotent, like add_constraint above. Records are immutable, so a
        # strict failure here wedges the project's projection permanently: the
        # offending record can never be corrected. Absent already satisfies the
        # operation's intent.
        constraints.pop(item_id, None)
    elif operation_type == "open_thread":
        if item_id in threads:
            raise ProjectionError(f"cannot open existing thread: {item_id}")
        threads[item_id] = {
            "id": item_id,
            "kind": operation["kind"],
            "summary": operation["summary"],
            "source_record": source_record,
        }
    elif operation_type == "update_thread":
        if item_id not in threads:
            raise ProjectionError(f"cannot update unknown thread: {item_id}")
        thread = threads.pop(item_id)
        thread["summary"] = operation["summary"]
        thread["source_record"] = source_record
        threads[item_id] = thread
    elif operation_type == "resolve_thread":
        # Idempotent for the same reason as remove_constraint. update_thread and
        # open_thread stay strict: they carry content that would be lost silently.
        threads.pop(item_id, None)
    elif operation_type == "record_change":
        return
    else:
        raise ProjectionError(f"unsupported project operation: {operation_type}")


def _bound_card(card):
    """Prefer newest state and disclose any projection omissions."""
    omitted = {"constraints": 0, "open_threads": 0, "recent_changes": 0}

    def size():
        visible = {key: value for key, value in omitted.items() if value}
        if visible:
            card["omitted_counts"] = visible
        else:
            card.pop("omitted_counts", None)
        return len(json.dumps(card, ensure_ascii=False, separators=(",", ":")))

    for section in ("recent_changes", "open_threads", "constraints"):
        while size() > BRIEFING_CHAR_BUDGET and card[section]:
            card[section].pop(0)
            omitted[section] += 1
    if size() > BRIEFING_CHAR_BUDGET:
        raise ProjectionError("project briefing metadata exceeds its size budget")
    return card
