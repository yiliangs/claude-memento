"""Offline checks for graph governance, traversal, retrieval cost and demo parity."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from evidence import index_rows, rebuild, search, topics
from graph_demo import FIXTURES, compare, populate, viewer_data
from lesson_graph import current_links, encode, retrieve, review_links
from memento import load_records


class GraphTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "lab"
        populate(self.root)
        self.proposal = json.loads((FIXTURES / "links.json").read_text())

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "scripts/memento.py", "--project", "lab", "--store",
             str(self.root.parent), *args], cwd=ROOT, capture_output=True, check=True,
        ).stdout

    def find(self, query="stale preview", **kwargs):
        return retrieve(self.root, [query], mode="graph", **kwargs)

    def test_distinct_methods_and_stable_direct_results(self):
        direct = search(self.root, ["stale preview"])
        self.assertEqual(self.find()["matches"][0], direct["matches"][0])
        keywords = retrieve(self.root, ["stale preview"], mode="keywords")
        self.assertEqual(keywords["matches"][1]["id"], "memory/1")
        self.assertEqual(self.find()["matches"][1]["id"], "avatar/1")
        self.assertEqual(self.find("unrelated")["matches"], [])
        (self.root / "links.json").unlink()
        self.assertEqual(self.find()["matches"], direct["matches"])

    def test_two_hops_ranked_cited_and_cycle_safe(self):
        result = self.find(hops=3)
        self.assertEqual([m["id"] for m in result["matches"]],
                         ["preview/1", "avatar/1", "solver/1", "logout/1"])
        child = result["matches"][2]
        self.assertEqual([e["from"] for e in child["path"]], ["preview/1", "avatar/1"])
        self.assertEqual(child["score"], 0.75)
        self.assertEqual(result["matches"][3]["score"], 0.6)
        self.assertEqual(len(self.find(hops=1)["matches"]), 2)
        self.assertTrue(self.find(limit=1)["truncated"])
        with self.assertRaises(ValueError):
            self.find(hops=4)

    def test_directed_links_and_better_indirect_route(self):
        self.assertEqual(len(self.find("repeated notification", hops=3)["matches"]), 1)
        self.assertEqual(self.find("network timeout")["matches"][-1]["id"], "webhook/1")
        edge = dict(self.proposal["links"][0], target="solver/1", relation="transfers_to",
                    target_quote="Add tolerance to the memoization signature")
        self.proposal["links"].append(edge)
        review_links(self.root, self.proposal, replace=True)
        indirect = self.find(hops=2)["matches"][2]
        self.assertEqual(indirect["id"], "solver/1")
        self.assertEqual(indirect["score"], 0.75)
        self.assertEqual(len(indirect["path"]), 2)

    def test_query_never_opens_reports_or_changes_startup(self):
        opened = []
        read = Path.read_text

        def track(path, *args, **kwargs):
            opened.append(path.name)
            return read(path, *args, **kwargs)

        with patch.object(Path, "read_text", track):
            topics(self.root)
            self.assertEqual(opened, ["topics.json"])
            self.find(hops=3)
            self.assertEqual(opened[1:], ["index.json", "links.json"])

    def test_invalid_proposal_cannot_displace_links(self):
        before = (self.root / "links.json").read_bytes()
        original = self.proposal["links"][0]
        for updates in ({"relation": "guess"}, {"source_quote": "invented quote"},
                        {"target": "removed/8"}, {"source": original["target"]},
                        {"reason": ""}, {"score": 99}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                review_links(self.root, {"project": "lab", "links": [{**original, **updates}]},
                             replace=True)
        for proposal in ({"project": "another", "links": []},
                         {"project": "lab", "links": [original, original]}):
            with self.assertRaises(ValueError):
                review_links(self.root, proposal, replace=True)
        self.assertEqual(before, (self.root / "links.json").read_bytes())

    def test_dry_run_and_explicit_replacement(self):
        proposal = self.root.parent / "proposal.json"
        proposal.write_text('{"project":"lab","links":[]}')
        self.assertFalse(json.loads(self.cli("links", str(proposal)))["replaced"])
        self.assertEqual(json.loads(self.cli("links")), self.proposal)
        self.assertTrue(json.loads(self.cli("links", str(proposal), "--replace"))["replaced"])
        self.assertFalse(json.loads(self.cli("links"))["links"])

    def test_superseded_or_changed_reports_invalidate_all_incident_links(self):
        records = load_records(self.root)
        avatar = next(r for r in records if r["source"]["session_id"] == "avatar")
        avatar["lesson"]["title"] = "Different claim"
        rebuild(self.root, records)
        self.assertEqual(self.find()["stale_links"], 3)
        self.assertEqual(len(self.find()["matches"]), 1)
        avatar["source"]["revision"] += 1
        rebuild(self.root, records)
        self.assertEqual(current_links(self.root, index_rows(self.root))[1], 3)
        avatar["admission"]["admitted"] = False
        rebuild(self.root, records)
        self.assertEqual(self.find()["stale_links"], 3)

    def test_wire_cap_includes_json_and_multibyte_text(self):
        self.proposal["links"][0]["reason"] = "相同的原因" * 10
        review_links(self.root, self.proposal, replace=True)
        size = len(encode(self.find()))
        for cap in [100, size - 1, size, 2048]:
            result = self.cli("search", "stale preview", "--expand", "graph", "--budget", str(cap))
            self.assertLessEqual(len(result), cap)
            self.assertEqual(json.loads(result)["truncated"], cap < size)
        with self.assertRaises(ValueError):
            self.find(budget=2)

    def test_replay_matches_cli_and_contains_controls(self):
        data = compare(self.root, budget=2048, limit=4)
        self.assertIn(viewer_data(data), (ROOT / "docs/graph/index.html").read_text(encoding="utf-8"))
        self.assertNotIn("</script>", viewer_data({"input": "</script>"}))
        run = data["cases"][0]["runs"]["Graph 2"].copy()
        raw = self.cli("search", "stale preview", "--expand", "graph", "--hops", "2", "--limit", "4")
        self.assertEqual(run.pop("bytes"), len(raw))
        self.assertEqual(run, json.loads(raw))
        self.assertGreater(data["stats"]["Graph 2"]["hits"], data["stats"]["Direct"]["hits"])
        self.assertGreater(data["stats"]["Graph 2"]["returned"], data["stats"]["Graph 2"]["hits"])
        self.assertTrue(any(len(c["runs"]["Keywords"]["matches"]) >
                            len(c["runs"]["Graph 2"]["matches"]) for c in data["cases"]))


if __name__ == "__main__":
    unittest.main()
