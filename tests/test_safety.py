"""Synthetic privacy, input validation and provenance regressions."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from turnportrait.analysis import analyze
from turnportrait.corpus import clean, collect
from turnportrait.output import guard, markdown
from turnportrait.reviewer import ask


class CorpusSafetyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def collect_rows(self, *rows, **kwargs):
        path = self.root / "synthetic-private-file.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return collect([("jsonl", path)], **kwargs)

    def test_private_source_labels_do_not_collapse_unrelated_sessions(self):
        row = dict(session="private-session", id="private-id", time=1)
        events, audit = self.collect_rows(
            dict(row, source="private-label-a", text="How does it work?"),
            dict(row, source="private-label-b", text="Implement the change"),
        )
        report = analyze(events, audit)
        self.assertEqual(audit["accepted"], 2)
        self.assertEqual(report["sessions"], 2)
        self.assertEqual(report["paths"], [])
        self.assertNotIn("private-", json.dumps([events, report]))

    def test_bad_times_including_local_calendar_overflow_are_counted(self):
        for offset, extreme in ((8, "9999-12-31T23:59:59Z"), (-8, "0001-01-01T00:00:00Z")):
            with self.subTest(offset=offset):
                events, audit = self.collect_rows(
                    {"time": extreme, "text": "Out of range"},
                    {"time": True, "text": "Boolean epoch"},
                    {"time": [], "text": "Malformed epoch"},
                    {"time": 0, "text": "Keep this"},
                    offset=offset,
                )
                self.assertEqual([e["text"] for e in events], ["Keep this"])
                self.assertEqual(audit["records"]["bad_time"], 3)

    def test_cutoff_and_identity_are_stable_across_date_representations(self):
        events, audit = self.collect_rows(
            {"time": 0, "text": "Compare options"},
            {"time": "1970-01-01T08:00:00+08:00", "text": "Compare options"},
            {"time": 1, "text": "Do not include"},
            until="1970-01-01T00:00:00Z",
        )
        self.assertEqual(len(events), 1)
        self.assertEqual(audit["records"]["duplicate_id"], 1)
        self.assertEqual(audit["records"]["after_cutoff"], 1)

    def test_basic_masks_and_context_removal_precede_analysis(self):
        text = (
            "Compare choices test+tag@example.invalid https://example.invalid/a "
            "password=sampleText123\n"
            "<additional_context>hidden-fixture</additional_context>\n"
            "```\nhidden-code\n```\n> hidden-quotation\n"
            "/home/synthetic-user/hidden-file"
        )
        events, audit = self.collect_rows({"time": 1, "text": text})
        report = analyze(events, audit)
        serialized = json.dumps([events, report]) + markdown(report)
        for marker in ("example.invalid", "sampleText123", "hidden-", "synthetic-user",
                       "synthetic-private-file", str(self.root)):
            self.assertNotIn(marker, serialized)
        self.assertIn("Compare choices", events[0]["text"])
        self.assertEqual(audit["records"]["context_blocks"], 1)

    def test_standalone_context_or_code_does_not_create_evidence(self):
        for text in ("<instructions>Compare the options</instructions>",
                     "```\nCompare the options\n```", "> Compare the options"):
            with self.subTest(text=text):
                self.assertFalse(clean(text, Counter())[0])

    def test_markdown_escapes_embedded_elements(self):
        events, audit = self.collect_rows(
            {"time": 1, "text": "Compare <img src=x> and </script> ![label](target)"}
        )
        rendered = markdown(analyze(events, audit))
        self.assertIn("Compare", rendered)
        for element in ("<img", "</script>", "![label]"):
            self.assertNotIn(element, rendered)

    def test_existing_destination_is_preserved(self):
        with self.assertRaises(ValueError):
            guard(self.root)


class LocalReviewSafetyTest(unittest.TestCase):
    @patch("turnportrait.reviewer.HTTPConnection")
    def test_only_candidate_excerpt_is_sent_to_loopback(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "choices": [{"message": {"content": json.dumps({"q0": "supports"})}}],
        }).encode()
        row = dict(quote="Compare options", session="hidden-session", ref="hidden-ref",
                   text="hidden-full-request")
        self.assertEqual(ask("sample", 4567, "comparison", [row]), ["supports"])
        self.assertEqual(connection.call_args.args[:2], ("127.0.0.1", 4567))
        body = connection.return_value.request.call_args.args[2]
        self.assertIn(b"Compare options", body)
        self.assertNotIn(b"hidden-", body)
        connection.return_value.close.assert_called_once()

    @patch("turnportrait.reviewer.HTTPConnection")
    def test_unrecognized_model_output_is_rejected_without_echo(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "choices": [{"message": {"content": '{"q0":"hidden-untrusted-answer"}'}}],
        }).encode()
        with self.assertRaises(ValueError) as error:
            ask("sample", 4567, "comparison", [{"quote": "Compare options"}])
        self.assertNotIn("hidden-", str(error.exception))
        connection.return_value.close.assert_called_once()

    @patch("turnportrait.reviewer.HTTPConnection")
    def test_invalid_ports_never_connect(self, connection):
        for port in (-1, 0, 65536, True, "4567"):
            with self.assertRaises(ValueError):
                ask("sample", port, "comparison", [])
        connection.assert_not_called()
