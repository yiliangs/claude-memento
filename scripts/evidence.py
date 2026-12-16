"""Three tiers of retrieval: project vocabulary, compact index, cited reports."""

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from project_cards import latest_revisions


def rebuild(root: Path, records: list[dict]) -> dict:
    """Rebuild the two disposable views from the current admitted reports."""
    rows = []
    for record in latest_revisions(records):
        lesson = record.get("lesson")
        if not record["admission"]["admitted"] or not lesson:
            continue
        source = record["source"]
        rows.append({
            "id": f"{source['session_id']}/{source['revision']}",
            "date": source["completed_at"][:10],
            "title": lesson["title"],
            "description": lesson["wall"][:240],
            "keywords": lesson["keywords"],
            "sha256": _digest(record),
        })
    rows.sort(key=lambda r: r["id"])
    surface = vocabulary(rows)
    for name, data in (("index.json", rows), ("topics.json", surface)):
        tmp = root / (name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, root / name)
    return surface


def vocabulary(rows: list[dict]) -> dict:
    """Count a phrase once per lesson. Prefer recurring terms in larger projects."""
    counts = Counter()
    labels = {}
    for row in rows:
        keys = set()
        for phrase in row["keywords"]:
            key = phrase_key(phrase)
            keys.add(key)
            if len(phrase) > len(labels.get(key, "")):
                labels[key] = phrase
        counts.update(keys)
    floor = 2 if sum(n >= 2 for n in counts.values()) >= 8 else 1
    ranked = sorted(counts, key=lambda k: (-counts[k], k))
    return {"lessons": len(rows), "phrases": [labels[k] for k in ranked if counts[k] >= floor]}


def topics(root: Path) -> dict:
    return _view(root, "topics.json", {"lessons": 0, "phrases": []})


def search(root: Path, terms: list[str], *, any_term: bool = False, limit: int = 10) -> dict:
    """Match terms across a single index row without opening any reports."""
    return match_rows(index_rows(root), terms, any_term=any_term, limit=limit)


def index_rows(root: Path) -> list[dict]:
    return _view(root, "index.json", [])


def match_rows(rows: list[dict], terms: list[str], *, any_term: bool, limit: int) -> dict:
    keys = {term: phrase_key(term) for term in terms}
    if not keys or not all(keys.values()) or limit < 1:
        raise ValueError("supply searchable terms and a positive result limit")

    matches = []
    for row in rows:
        fields = {"title": [row["title"]], "description": [row["description"]],
                  "keywords": row["keywords"]}
        hits = {}
        seen = set()
        for field, values in fields.items():
            found = [term for term, key in keys.items()
                     if any(key in phrase_key(value) for value in values)]
            if found:
                hits[field] = found
                seen.update(found)
        if not seen or (not any_term and len(seen) != len(keys)):
            continue
        matches.append({
            "id": row["id"], "date": row["date"], "title": row["title"],
            "description": row["description"], "matched_fields": hits,
        })

    def rank(match):
        hits = match["matched_fields"].values()
        return len(set().union(*hits)), len(hits), match["date"]

    matches.sort(key=rank, reverse=True)
    return {"total": len(matches), "matches": matches[:limit]}


def report(root: Path, identifier: str) -> dict:
    """Only open the selected report. Never use a query as a filesystem path."""
    for row in _view(root, "index.json", []):
        if row["id"] == identifier:
            path = (root / (identifier + ".json")).resolve()
            if not path.is_relative_to(root.resolve()):
                raise ValueError("invalid report location")
            record = json.loads(path.read_text(encoding="utf-8"))
            if _digest(record) != row["sha256"]:
                raise ValueError("report differs from the indexed revision")
            return {"id": identifier, "lesson": record["lesson"], "source": record["source"]}
    raise ValueError("no current report with that ID")


def phrase_key(text: str) -> str:
    """Treat 'frame-cache', 'frame cache' and 'FrameCache' as the same phrase."""
    return "".join(c for c in text.casefold() if c.isalnum() or c in "+#")


def _digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def _view(root, name, empty):
    if (root / ".rebuild-needed").exists():
        raise ValueError("index update incomplete, run rebuild")
    path = root / name
    if not path.exists():
        if root.exists() and any(root.glob("*/*.json")):
            raise ValueError(f"missing {name}, run rebuild")
        return empty
    return json.loads(path.read_text(encoding="utf-8"))
