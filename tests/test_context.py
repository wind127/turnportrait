"""Synthetic, model-free tests for context transfer and evidence replay."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from turnportrait.__main__ import main
from turnportrait.inference import predict, prepare
from turnportrait.output import FILES
from turnportrait.vectors import AXES


def turns(*rows):
    return [dict(session=session, text=text, source="jsonl", ref=str(i),
                 time=f"2026-01-{i:02d}T12:00:00Z")
            for i, (session, text) in enumerate(rows, 1)]


class ContextTests(unittest.TestCase):
    def test_previous_request_in_same_session_only(self):
        events = turns(("a", "Compare two exhibits."), ("b", "请简洁说明。"),
                       ("c", "照旧"), ("a", "Same approach as before"),
                       ("b", "照旧"), ("a", "照旧"))
        hits = prepare(events).hits
        for key, prior, current in (("compare", "1", "4"), ("brevity", "2", "5")):
            with self.subTest(key=key):
                direct, echo = hits["labels", key]
                self.assertEqual((direct["ref"], direct["method"]), (prior, "rule"))
                self.assertEqual((echo["ref"], echo["method"]), (current, "context"))
                self.assertEqual(echo["previous"]["ref"], prior)
                self.assertEqual(echo["previous"]["session"], echo["session"])
                self.assertNotIn("previous", echo["previous"])

    def test_no_transfer_of_permission_or_restrictions_on_acting_and_saving(self):
        for side, text in (("labels", "自行完成。保存副本。比较两份合同。"),
                           ("limits", "Wait for approval. Do not save. Skip the pilot.")):
            with self.subTest(side=side):
                direct, echo = predict([(text, ""), ("照旧", text)])
                self.assertIn((side, "handoff"), direct)
                self.assertIn((side, "archive"), direct)
                self.assertEqual(set(echo), {(side, "compare" if side == "labels" else "pilot")})

    def test_references_must_be_explicit_and_unquoted(self):
        prior = "Compare the albums."
        for text in ("Yes.", "继续", "Thanks!", "好的", "“照旧”", "这份“照旧”是什么意思？",
                     '"Same approach as before"', "照旧，帮我翻译这段提示词。"):
            with self.subTest(text=text):
                self.assertEqual(next(predict([(text, prior)])), {})
        for previous in ('"Compare the albums."', "帮我润色这段提示词：比较两份合同。"):
            with self.subTest(previous=previous):
                self.assertEqual(next(predict([("照旧", previous)])), {})
        self.assertEqual(next(predict([("照旧", prior)], use_context=False)), {})

    def test_current_direction_wins_and_exceptions_cancel_transfer(self):
        for prior, current, expected in (
            ("请简洁说明。", "照旧，详细解释。", ("limits", "brevity")),
            ("Skip the pilot.", "Same approach as before. Start small.", ("labels", "pilot")),
            ("请比较并核实。", "照旧，但别比较。", ("limits", "compare")),
        ):
            with self.subTest(current=current):
                result = next(predict([(current, prior)]))
                self.assertEqual(set(result), {expected})
                match, method = result[expected]
                self.assertEqual(method, "rule")
                self.assertEqual(match.string, current)

    def test_negated_echo_does_not_transfer(self):
        for text in ("这份不用照旧。", "这次不照旧。", "这次不按之前的要求。"):
            with self.subTest(text=text):
                result = next(predict([(text, "比较两份图纸。")]))
                self.assertNotIn(("labels", "compare"), result)

    def test_vector_evidence_spans_the_turn_and_respects_literal_rules(self):
        values = [float(axis == ("labels", "brevity")) for axis in AXES]
        text = "For the caption, please."
        rows = [(text, ""), ('"For the caption, please."', ""), ("Explain in detail.", "")]
        inferred, quoted, contrary = predict(rows, [values] * len(rows))
        match, method = inferred["labels", "brevity"]
        self.assertEqual((method, match.group()), ("vector", text))
        self.assertEqual(quoted, {})
        self.assertEqual(set(contrary), {("limits", "brevity")})


class ContextCLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "turns.jsonl"
        prior = "展厅布局方案。" * 10 + "📚 请比较两份图纸。" + "附录页。" * 20
        rows = turns(("a", prior), ("a", "照旧。"))
        self.source.write_text("".join(json.dumps(row) + "\n" for row in reversed(rows)), encoding="utf8")

    def cli(self, action, out, *options, status=0):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            code = main([action, "--source", f"jsonl={self.source}", "--out", str(out), *options])
        self.assertEqual(code, status, errors.getvalue())
        return errors.getvalue()

    def test_reproducible_build_and_both_evidence_locations(self):
        first, second = self.root / "first", self.root / "second"
        for out in (first, second):
            self.cli("build", out)
            self.cli("verify", out)
        for name in (*FILES, "manifest.json"):
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)

        prior, current = map(json.loads, (first / "evidence.jsonl").read_bytes().splitlines())
        report = json.loads((first / "portrait.json").read_bytes())
        card = next(c for c in report["cards"] if c["key"] == "compare")
        echo = next(h for h in card["support"] if h["method"] == "context")
        self.assertGreater(echo["previous"]["start"], 0)
        self.assertTrue(echo["previous"]["trailing"])
        for hit, event, cue in ((echo, current, "照旧"), (echo["previous"], prior, "比较")):
            self.assertEqual(hit["ref"], event["ref"])
            start = hit["start"]
            self.assertEqual(hit["quote"], event["text"][start:start + len(hit["quote"])])
            self.assertEqual(hit["match"], cue)
            self.assertEqual(start + hit["index"], event["text"].index(cue))
        profile = (first / "profile.md").read_text(encoding="utf8")
        self.assertIn(f"同一会话上一条 `{prior['ref']}`", profile)

    def test_encoder_and_training_are_required_together(self):
        out = self.root / "out"
        for action in ("build", "verify"):
            for flag in ("--encoder", "--train"):
                with self.subTest(action=action, flag=flag):
                    error = self.cli(action, out, flag, str(self.root / "unused"), status=1)
                    self.assertIn("--train", error)
                    self.assertIn("--encoder", error)
                    self.assertFalse(out.exists())
