"""Offline checks for the public demo, retrieval boundaries and revision policy."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import memory_start
from evidence import report, search, topics, vocabulary
from memento import commit_review, load_records
from project_cards import BRIEFING_CHAR_BUDGET, ProjectionError, build_project_card
from recording import read_snapshot
from session_records import RecordConflict, snapshot_sha256


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.root = self.store / "studio"
        self.source = ROOT / "examples" / "preview.jsonl"
        self.snapshot = read_snapshot(self.source, "studio")
        self.proposal = json.loads((ROOT / "examples" / "assessment.json").read_text())

    def write(self):
        return Path(commit_review(self.root, self.snapshot, self.proposal)["path"])

    def cli(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, "scripts/memento.py", "--project", "studio",
             "--store", str(self.store), *args],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return json.loads(result.stdout) if success else result.stderr

    def resume(self):
        self.snapshot["turn_count"] += 1
        self.proposal["snapshot_sha256"] = snapshot_sha256(self.snapshot)

    def test_public_demo_and_source_verification(self):
        preview = self.cli("review", str(self.source))
        self.assertEqual(preview["snapshot_sha256"], self.proposal["snapshot_sha256"])
        self.cli("record", str(self.source), "examples/assessment.json")
        self.assertEqual(self.cli("brief")["open_threads"][0]["id"], "sampler")
        self.assertTrue(self.cli("verify", str(self.source))["verified"])
        changed = self.store / "different.jsonl"
        changed.write_bytes(self.source.read_bytes().replace(b"browser", b"proxy"))
        self.assertIn("differs", self.cli("verify", str(changed), success=False))
        self.assertIn("digest mismatch", self.cli("record", str(changed),
                                                 "examples/assessment.json", success=False))
        self.assertNotIn("turns", load_records(self.root)[0])

    def test_three_tiers_open_only_required_files(self):
        path = self.write()
        opened = []
        original = Path.read_text

        def track(path, *args, **kwargs):
            opened.append(path.name)
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", track):
            with patch.object(memory_start, "resolve_project", return_value="studio"), \
                 patch.dict(os.environ, MEMENTO_HOME=str(self.store)), \
                 patch.object(sys, "stdin", io.StringIO("{}")), redirect_stdout(io.StringIO()) as out:
                memory_start.main()
            context = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
            self.assertIn("render cache", context)
            self.assertNotIn("hard reload", context)
            self.assertEqual(opened, ["topics.json"])
            match = search(self.root, ["hard reload", "seed"])["matches"][0]
            self.assertEqual(match["matched_fields"]["description"], ["hard reload"])
            self.assertNotIn("resolution", match)
            self.assertEqual(opened, ["topics.json", "index.json"])
            lesson = report(self.root, match["id"])["lesson"]
            self.assertIn("two seeds", lesson["resolution"])
            self.assertEqual(opened, ["topics.json", "index.json", "index.json", path.name])

    def test_all_terms_must_hit_one_row(self):
        self.write()
        self.snapshot["session_id"] = "another"
        self.proposal["operations"] = [{"type": "record_change", "summary": "New codec"}]
        self.proposal["lesson"].update(title="Video output", wall="Codec mismatch", keywords=["codec"])
        self.proposal["snapshot_sha256"] = snapshot_sha256(self.snapshot)
        self.write()
        self.assertEqual(search(self.root, ["seed", "codec"])["total"], 0)
        result = search(self.root, ["seed", "codec"], any_term=True, limit=1)
        self.assertEqual(result["total"], 2)
        self.assertEqual(len(result["matches"]), 1)
        self.assertEqual(search(self.store / "other", ["seed"])["total"], 0)
        for term in topics(self.root)["phrases"]:
            self.assertGreater(search(self.root, [term])["total"], 0)
        self.assertEqual(search(self.root, ["RenderCache"])["total"], 1)
        self.assertEqual(search(self.root, ["collision"])["total"], 0)

    def test_vocabulary_counts_distinct_reports(self):
        common = [f"key-{i}" for i in range(8)]
        rows = [{"keywords": common + ["one off", "one-off"]}, {"keywords": common}]
        self.assertEqual(vocabulary(rows)["phrases"], common)
        self.assertIn("one off", vocabulary(rows[:1])["phrases"])

    def test_resumed_session_replaces_prior_contribution(self):
        self.write()
        review = self.cli("review", str(self.source))
        self.assertFalse(review["briefing_without_this_session"]["open_threads"])
        self.resume()
        self.proposal["operations"] = self.proposal["operations"][:1]
        self.write()
        self.assertEqual(len(load_records(self.root)), 2)
        self.assertFalse(self.cli("brief")["open_threads"])
        self.assertEqual(search(self.root, ["seed"])["matches"][0]["id"], "preview-demo/3")
        with self.assertRaises(ValueError):
            report(self.root, "preview-demo/2")

    def test_rejection_removes_superseded_lesson(self):
        self.write()
        self.resume()
        self.proposal.update(admitted=False, signals=[], summary=None, operations=[], lesson=None)
        self.write()
        self.assertEqual(topics(self.root)["lessons"], 0)
        self.assertEqual(search(self.root, ["seed"])["total"], 0)
        self.assertFalse(self.cli("brief")["constraints"])

    def test_invalid_resume_keeps_last_good_memory(self):
        self.write()
        self.resume()
        self.proposal["operations"] = [{"type": "update_thread", "id": "sampler", "summary": "x"}]
        with self.assertRaises(ProjectionError):
            self.write()
        self.assertEqual(len(load_records(self.root)), 1)
        self.assertEqual(search(self.root, ["seed"])["matches"][0]["id"], "preview-demo/2")

    def test_retry_is_idempotent_but_edits_conflict(self):
        self.assertEqual(self.write(), self.write())
        self.proposal["summary"] = "A different interpretation"
        with self.assertRaises(RecordConflict):
            self.write()

    def test_rejects_unsafe_id_unknown_fields_and_invalid_contracts(self):
        for change in ({"project": "../other"}, {"signals": [[]]}, {"admitted": False},
                       {"operations": [{"type": "rewrite_card"}]}, {"lesson": {"title": ""}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                commit_review(self.root, self.snapshot, {**self.proposal, **change})
        self.snapshot["session_id"] = ".."
        self.proposal["snapshot_sha256"] = snapshot_sha256(self.snapshot)
        with self.assertRaises(ValueError):
            self.write()
        self.assertIn("safe project", self.cli("--project", "..", "topics", success=False))
        self.assertFalse(self.root.exists())

    def test_rebuild_and_report_integrity(self):
        path = self.write()
        (self.root / ".rebuild-needed").touch()
        with self.assertRaises(ValueError):
            topics(self.root)
        (self.root / "index.json").unlink()
        self.cli("rebuild")
        self.assertEqual(topics(self.root)["lessons"], 1)
        path.write_bytes(path.read_bytes().replace(b"collision", b"fabrication"))
        with self.assertRaisesRegex(ValueError, "differs"):
            report(self.root, "preview-demo/2")

    def test_briefing_budget_reports_omissions(self):
        self.write()
        original = load_records(self.root)[0]
        records = []
        for i in range(30):
            item = deepcopy(original)
            item["source"]["session_id"] = f"s{i}"
            item["operations"] = [{"type": "add_constraint", "id": str(i), "text": "a" * 500}]
            records.append(item)
        card = build_project_card("studio", records)
        self.assertGreater(card["omitted_counts"]["constraints"], 0)
        self.assertLessEqual(len(json.dumps(card, separators=(",", ":"))), BRIEFING_CHAR_BUDGET)

    def test_codex_messages_and_mirrors_count_once(self):
        native = self.store / "codex.jsonl"
        events = [
            {"type": "session_meta", "payload": {"id": "thread-123"}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "Question"}},
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                  "content": "Question"}},
            {"type": "response_item", "timestamp": "2026-01-01T00:00:00Z",
             "payload": {"type": "message", "role": "assistant",
                         "content": [{"type": "output_text", "text": "Answer"}]}},
        ]
        native.write_text("\n".join(map(json.dumps, events)))
        snapshot = read_snapshot(native, "studio")
        self.assertEqual(snapshot["turn_count"], 1)
        self.assertEqual(snapshot["turns"][0]["assistant"], "Answer")


if __name__ == "__main__":
    unittest.main()
