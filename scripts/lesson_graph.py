"""Optional project-local links between reviewed lesson revisions."""

import json
import os
from collections import defaultdict
from pathlib import Path

from evidence import index_rows, match_rows, report

# Ranking preferences, not probabilities. Transfer is directional.
WEIGHTS = {"same_failure": 1.0, "shared_constraint": 0.8, "transfers_to": 0.6}
DECAY = 0.75
FIELDS = {"source", "target", "relation", "reason", "source_quote", "target_quote"}


def review_links(root: Path, proposal: dict, *, replace: bool = False) -> dict:
    """Validate a complete set against actual reports before replacing any links."""
    rows = {r["id"]: r for r in index_rows(root)}
    if (not isinstance(proposal, dict) or set(proposal) != {"project", "links"}
            or proposal["project"] != root.name or not isinstance(proposal["links"], list)):
        raise ValueError("expected a project and links array for this project")
    lessons = {}
    checked = []
    seen = set()
    for link in proposal["links"]:
        _validate(link, seen)
        hashes = {}
        for side in ("source", "target"):
            key = link[side]
            if key not in rows:
                raise ValueError(f"unknown or superseded report: {key}")
            if key not in lessons:
                lessons[key] = report(root, key)["lesson"]
            lesson = lessons[key]
            quote = link[side + "_quote"]
            if len(quote) < 8 or not any(quote in v for v in lesson.values() if isinstance(v, str)):
                raise ValueError(f"expected a verbatim excerpt from {key}")
            hashes[side + "_sha256"] = rows[key]["sha256"]
        checked.append({**link, **hashes})
    if replace:
        temporary = root / "links.json.tmp"
        temporary.write_text(json.dumps(checked, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, root / "links.json")
    return {"replaced": replace, "count": len(checked), "links": proposal["links"]}


def current_links(root: Path, rows: list[dict]) -> tuple[list[dict], int]:
    """Skip links whose exact endpoints are no longer current."""
    path = root / "links.json"
    if not path.exists():
        return [], 0
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("expected a list in links.json")
    hashes = {r["id"]: r["sha256"] for r in rows}
    active = []
    seen = set()
    for saved in data:
        if not isinstance(saved, dict) or set(saved) != FIELDS | {"source_sha256", "target_sha256"}:
            raise ValueError("invalid stored link")
        link = {key: saved[key] for key in sorted(FIELDS)}
        _validate(link, seen)
        if all(saved[side] in hashes and hashes[saved[side]] == saved[side + "_sha256"]
               for side in ("source", "target")):
            active.append(link)
    return active, len(data) - len(active)


def retrieve(root: Path, terms: list[str], *, mode: str, any_term: bool = False,
             hops: int = 1, limit: int = 10, budget: int = 2048) -> dict:
    """Rank direct hits first, then fit a prefix of the result into the context cap."""
    if mode not in ("direct", "keywords", "graph") or not 1 <= hops <= 3:
        raise ValueError("expected direct, keywords or graph and 1 to 3 hops")
    if mode != "graph" and hops != 1:
        raise ValueError("only graph retrieval supports multiple hops")
    rows = index_rows(root)
    direct = match_rows(rows, terms, any_term=any_term, limit=limit)
    seeds = direct["matches"]
    candidates = list(seeds)
    stale = 0
    if mode == "graph":
        links, stale = current_links(root, rows)
        if seeds and direct["total"] <= limit:
            candidates.extend(_walk(rows, seeds, links, hops))
    elif mode == "keywords" and seeds and direct["total"] <= limit:
        ids = {r["id"] for r in seeds}
        words = [k for r in rows if r["id"] in ids for k in r["keywords"]]
        if words:
            extra = match_rows(rows, words, any_term=True, limit=len(rows))
            candidates.extend(r for r in extra["matches"] if r["id"] not in ids)
    result = {"mode": mode, "direct_hits": direct["total"], "stale_links": stale,
              "truncated": True, "matches": []}
    if len(encode(result)) > budget:
        raise ValueError("budget too small for result metadata")
    for candidate in candidates[:limit]:
        result["matches"].append(candidate)
        if len(encode(result)) > budget:
            result["matches"].pop()
            return result
    if direct["total"] <= limit and len(candidates) <= limit:
        result["truncated"] = False
        if len(encode(result)) > budget:
            result["truncated"] = True
    return result


def encode(result: dict) -> bytes:
    """Bound the actual wire payload, including separators and trailing newline."""
    return (json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _validate(link, seen):
    if (not isinstance(link, dict) or set(link) != FIELDS
            or any(not isinstance(v, str) or not v.strip() or len(v) > 240 for v in link.values())):
        raise ValueError("expected six nonempty link fields of at most 240 characters")
    relation = link["relation"]
    pair = (link["source"], link["target"])
    if relation not in WEIGHTS or pair[0] == pair[1]:
        raise ValueError("unknown relation or self-link")
    key = (relation, pair if relation == "transfers_to" else tuple(sorted(pair)))
    if key in seen:
        raise ValueError("duplicate link")
    seen.add(key)


def _walk(rows, seeds, links, hops):
    adjacent = defaultdict(list)
    for edge in links:
        a, b = edge["source"], edge["target"]
        adjacent[a].append((b, edge["relation"], edge["reason"]))
        if edge["relation"] != "transfers_to":
            adjacent[b].append((a, edge["relation"], edge["reason"]))

    # Keep the best route per node at each depth. A shorter, weaker route
    # can still reach another node within the remaining hop allowance.
    frontier = {seed["id"]: (1.0, ()) for seed in seeds}
    origins = set(frontier)
    best = {}
    for depth in range(hops):
        following = {}
        for parent in sorted(frontier):
            score, path = frontier[parent]
            for child, relation, reason in sorted(adjacent[parent]):
                if child in origins:
                    continue
                weight = score * WEIGHTS[relation] * (DECAY if depth else 1)
                route = (weight, path + ((parent, relation, reason),))
                if child not in following or weight > following[child][0]:
                    following[child] = route
                if child not in best or weight > best[child][0]:
                    best[child] = route
        frontier = following
    by_id = {row["id"]: row for row in rows}
    for key in sorted(best, key=lambda k: (-best[k][0], len(best[k][1]), k)):
        score, path = best[key]
        row = by_id[key]
        yield {"id": key, "title": row["title"], "description": row["description"],
               "score": round(score, 6), "path": [
                   {"from": parent, "relation": kind, "reason": why}
                   for parent, kind, why in path]}
