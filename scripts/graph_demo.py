"""Run the curated retrieval comparison. No network, model, or personal store."""

import argparse
import json
import tempfile
from pathlib import Path

from evidence import report
from lesson_graph import encode, retrieve, review_links
from memento import commit_review
from session_records import snapshot_sha256

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples" / "graph"
MODES = {"Direct": ("direct", 1), "Keywords": ("keywords", 1),
         "Graph 1": ("graph", 1), "Graph 2": ("graph", 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, help="keep the demo in a new STORE/lab")
    parser.add_argument("--refresh", action="store_true", help="regenerate the offline viewer data")
    parser.add_argument("--budget", type=int, default=2048)
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args()
    if args.refresh and (args.budget != 2048 or args.limit != 4):
        parser.error("refresh uses the published budget and limit")
    with tempfile.TemporaryDirectory() as temp:
        root = (args.store or Path(temp)) / "lab"
        if root.exists():
            parser.error("choose a new store, lab already exists")
        populate(root)
        data = compare(root, args.budget, args.limit)
        if args.refresh:
            viewer = ROOT / "docs/graph/index.html"
            before, rest = viewer.read_text(encoding="utf-8").split('<script id="traces">')
            _, after = rest.split("</script>", 1)
            viewer.write_text(before + '<script id="traces">' + viewer_data(data)
                              + "</script>" + after, encoding="utf-8", newline="\n")
        print(f"Curated cases, limit {args.limit}, budget {args.budget} bytes")
        print("Method     Found / relevant   Returned    Bytes")
        for method, stats in data["stats"].items():
            print(f"{method:10} {stats['hits']:>4} / {stats['expected']:<8}"
                  f" {stats['returned']:>9} {stats['bytes']:>8}")
        print("Cases with expected / retrieved IDs")
        for case in data["cases"]:
            print(case["query"], case["relevant"])
            for name, run in case["runs"].items():
                print(f"  {name:10}", [m["id"] for m in run["matches"]])


def populate(root: Path) -> None:
    """Pass each synthetic lesson through the real admission and linking code."""
    for i, entry in enumerate(_read("lessons"), 1):
        item = entry.copy()
        slug = item.pop("id")
        turns = [{"user": item["wall"], "assistant": item["resolution"]}]
        snapshot = {
            "project": root.name, "session_id": slug, "turn_count": 1,
            "agent": "synthetic", "turns": turns, "completed_at": f"2026-01-{i:02}T12:00:00Z",
            "recording_sha256": snapshot_sha256({"turns": turns}),
        }
        assessment = {
            "snapshot_sha256": snapshot_sha256(snapshot), "admitted": True,
            "signals": ["reusable_failure_lesson"], "summary": item["title"],
            "reason": "Synthetic retrieval example.",
            "operations": [{"type": "record_change", "summary": item["resolution"]}],
            "lesson": {**item, "pitfalls": "Unknown", "transfers_to": "Unknown",
                       "still_true": "Verify against the current implementation."},
        }
        commit_review(root, snapshot, assessment)
    review_links(root, _read("links"), replace=True)


def compare(root: Path, budget: int, limit: int) -> dict:
    cases = _read("cases")
    stats = {name: dict(hits=0, expected=0, returned=0, bytes=0) for name in MODES}
    for case in cases:
        expected = {key + "/1" for key in case["relevant"]}
        case["runs"] = {}
        for name, (mode, hops) in MODES.items():
            result = retrieve(root, [case["query"]], mode=mode, hops=hops,
                              budget=budget, limit=limit)
            found = {m["id"] for m in result["matches"]}
            size = len(encode(result))
            stats[name]["hits"] += len(found & expected)
            stats[name]["returned"] += len(found)
            stats[name]["expected"] += len(expected)
            stats[name]["bytes"] += size
            case["runs"][name] = {**result, "bytes": size}
    # Reports are included solely for the offline viewer after scoring.
    lessons = {e["id"] + "/1": report(root, e["id"] + "/1")["lesson"]
               for e in _read("lessons")}
    return {"cases": cases, "stats": stats, "lessons": lessons, "limit": limit, "budget": budget}


def viewer_data(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    return "\nconst demo = " + payload + ";\n"


def _read(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
