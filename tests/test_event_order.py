"""Chronology and reproducibility with low-resolution timestamps."""

import json
from pathlib import Path
import tempfile
import unittest

from turnportrait.corpus import collect, digest
from turnportrait.output import verify, write
from turnportrait.screen import profile


class EventOrder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "report"
        self.first = dict(session="sample-0", id=0, time="2025-03-01", text="Compare the two suppliers.")
        self.follow = dict(session="sample-0", id=1, time="2025-03-01T08:00:00+08:00", text="Same as before.")

    def source(self, name, *rows):
        path = self.root / name
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
        return "jsonl", path

    def test_chronological_sort_preserves_ties_and_session_context(self):
        later = dict(session="sample-0", id=2, time="2025-03-02", text="Next item")
        other = dict(session="sample-1", id=0, time="2025-03-01", text="Another conversation")
        events, _ = collect([self.source("log.jsonl", later, self.first, other, self.follow)], offset=-5)
        self.assertEqual([e["text"] for e in events],
                         [r["text"] for r in (self.first, other, self.follow, later)])
        anchor, reply = profile(events).hits["labels", "compare"]
        self.assertEqual(reply["previous"]["ref"], anchor["ref"])
        self.assertEqual(reply["ref"], events[2]["ref"])

    def test_source_order_is_used_for_ties_and_verified_on_replay(self):
        first = self.source("b.jsonl", self.first)
        second = self.source("a.jsonl", self.follow)
        events, audit = collect([first, second, first])
        self.assertEqual(audit["records"]["duplicate_id"], 1)
        self.assertEqual(events[0]["text"], self.first["text"])
        write(self.out, events, audit, {})
        self.assertEqual(verify(self.out, *collect([first, second, first])), 2)
        with self.assertRaises(ValueError):
            verify(self.out, *collect([second, first, first]))

    def test_chatgpt_ties_follow_the_branch_not_mapping_order(self):
        def node(row, parent=None):
            return dict(parent=parent, message=dict(
                id=row["id"], author={"role": "user"}, create_time=1,
                content={"parts": [row["text"]]},
            ))

        data = dict(id="sample-0", current_node="b", mapping={
            "b": node(self.follow, "a"), "unused": node(dict(self.follow, text="unused")),
            "a": node(self.first),
        })
        path = self.root / "chats.json"
        path.write_text(json.dumps([data]), encoding="utf8")
        events, _ = collect([("chatgpt", path)])
        self.assertEqual([e["text"] for e in events], [self.first["text"], self.follow["text"]])
        self.assertEqual(len(profile(events).hits["labels", "compare"]), 2)

    def test_legacy_report_replays_by_reference_without_rewriting_it(self):
        events, audit = collect([self.source("log.jsonl", self.first, self.follow)])
        old = sorted(events, key=lambda e: (e["time"], e["ref"]))
        self.assertNotEqual(old, events)
        write(self.out, old, dict(audit, fingerprint=digest(old)), {})
        path = self.out / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest.pop("tie_order", None)
        path.write_text(json.dumps(manifest), encoding="utf8")
        saved = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.assertEqual(verify(self.out, events, audit), 2)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, saved)
        self.assertEqual(events[0]["text"], self.first["text"])
        self.assertEqual(audit["fingerprint"], digest(events))
        (self.out / "evidence.jsonl").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verify(self.out, events, audit)

    def test_unknown_order_is_not_replayed_as_a_legacy_report(self):
        events, audit = collect([self.source("log.jsonl", self.first)])
        write(self.out, events, audit, {})
        path = self.out / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["tie_order"] = "unknown"
        path.write_text(json.dumps(manifest), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "order"):
            verify(self.out, events, audit)

    def test_verification_rejects_an_incomplete_file_list(self):
        events, audit = collect([self.source("log.jsonl", self.first)])
        write(self.out, events, audit, {})
        path = self.out / "manifest.json"
        manifest = json.loads(path.read_bytes())
        del manifest["sha256"]["evidence.jsonl"]
        path.write_text(json.dumps(manifest), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "file list"):
            verify(self.out, events, audit)
