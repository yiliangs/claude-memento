"""Local, on-demand agent memory. No model calls, network access or Git writes."""

import argparse
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from evidence import rebuild, report, search, topics
from project_cards import build_project_card, latest_revisions
from recording import read_snapshot
from session_records import (RecordConflict, build_record, parse_assessment,
                             persist_record, snapshot_sha256, validate_identifier)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=default_store())
    parser.add_argument("--project", required=True, help="project slug")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("review", "record", "verify"):
        command = commands.add_parser(name)
        command.add_argument("recording", type=Path, help="completed native JSONL file")
        if name == "record":
            command.add_argument("assessment", type=Path, help="reviewed JSON proposal")
    commands.add_parser("brief")
    commands.add_parser("topics")
    commands.add_parser("rebuild")
    commands.add_parser("report").add_argument("identifier")
    find = commands.add_parser("search")
    find.add_argument("terms", nargs="+")
    find.add_argument("--any", action="store_true")
    find.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    try:
        result = run(args)
    except (OSError, ValueError, RecordConflict) as error:
        print(f"memento: {error}", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def default_store() -> Path:
    return Path(os.environ.get("MEMENTO_HOME") or Path.home() / ".claude-memento")


def run(args: argparse.Namespace) -> dict:
    project = validate_identifier(args.project)
    root = args.store / project
    if args.command == "record":
        snapshot = read_snapshot(args.recording, project)
        proposal = parse_assessment(args.assessment.read_text(encoding="utf-8-sig"))
        return commit_review(root, snapshot, proposal)

    if args.command == "topics":
        return topics(root)
    if args.command == "search":
        return search(root, args.terms, any_term=args.any, limit=args.limit)
    if args.command == "report":
        return report(root, args.identifier)
    if args.command == "rebuild":
        with _writer(root):
            surface = rebuild(root, load_records(root))
            (root / ".rebuild-needed").unlink(missing_ok=True)
            return surface

    records = load_records(root)
    if args.command == "brief":
        return build_project_card(project, records)

    snapshot = read_snapshot(args.recording, project)
    digest = snapshot_sha256(snapshot)
    session = snapshot["session_id"]
    if args.command == "verify":
        for record in records:
            source = record["source"]
            if source["snapshot_sha256"] == digest:
                return {"verified": True, "record": f"{session}/{source['revision']}.json"}
        raise ValueError("recording differs from all recorded revisions in this project")
    others = [r for r in records if r["source"]["session_id"] != session]
    previous = [r for r in latest_revisions(records) if r["source"]["session_id"] == session]
    return {
        "snapshot_sha256": digest,
        "briefing_without_this_session": build_project_card(project, others),
        "previous_revision": previous[0]["source"]["revision"] if previous else None,
        "snapshot": snapshot,
    }


def load_records(root: Path) -> list[dict]:
    """Never silently rebuild a partial history when an artifact is damaged."""
    records = []
    for path in sorted(root.glob("*/*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            source = record["source"]
            if (record["project"] != root.name or source["session_id"] != path.parent.name
                    or path.name != f"{source['revision']}.json" or record["schema_version"] != 1):
                raise ValueError("identity mismatch")
        except (KeyError, ValueError, TypeError) as error:
            raise ValueError(f"invalid session record: {path}") from error
        records.append(record)
    return records


def commit_review(root: Path, snapshot: dict, proposal: dict) -> dict:
    """Check the proposed revision against the full history before publishing it."""
    assessment = dict(proposal)
    if assessment.pop("snapshot_sha256", None) != snapshot_sha256(snapshot):
        raise ValueError("review digest mismatch, review this exact recording again")
    record = build_record(snapshot, assessment)
    with _writer(root):
        records = load_records(root)
        for old in records:
            if old["source"]["session_id"] != snapshot["session_id"]:
                continue
            revision = old["source"]["revision"]
            if revision > snapshot["turn_count"]:
                raise RecordConflict("cannot insert an older revision")
            if revision == snapshot["turn_count"] and old != record:
                raise RecordConflict("this revision already has a different assessment")
        build_project_card(snapshot["project"], records + [record])
        dirty = root / ".rebuild-needed"
        dirty.touch()
        path = persist_record(record, root)
        rebuild(root, records + [record])
        dirty.unlink()
        return {"status": record["admission"]["status"], "path": str(path)}


@contextmanager
def _writer(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Serialize the read, replay and immutable write across cooperating CLI clients.
    lock = root / ".record.lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise RecordConflict(f"another writer holds {lock}") from error
    try:
        yield
    finally:
        lock.rmdir()


if __name__ == "__main__":
    sys.exit(main())
