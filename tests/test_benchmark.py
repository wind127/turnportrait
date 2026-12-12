"""Synthetic checks for the offline evaluator. No datasets or target runs required."""
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from benchmark import __main__ as cli
from benchmark.metrics import evaluate, paired, score, validate
from benchmark.worker import attribution


def row(key, text, labels=(), limits=(), lang="en", case="mixed"):
    return dict(id=key, text=text, labels=list(labels), limits=list(limits), lang=lang, case=case)


class DatasetTests(unittest.TestCase):
    def test_bad_records_and_normalized_duplicates(self):
        first = row("a", "One step")
        for rows in (
            [], [None], [dict(first, extra=True)], [dict(first, id="a/b")],
            [dict(first, lang="xx")], [dict(first, case="other")], [dict(first, case=[])],
            [dict(first, text=" \t")],
            [dict(first, labels="pilot")], [dict(first, limits=["missing"])],
            [dict(first, labels=["pilot", "pilot"])],
            [first, row("a", "Second step")], [first, row("b", " ＯＮＥ\tSTEP ")],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate(rows)

    def test_digest_uses_lf_and_rejects_changed_text(self):
        item = row("a", "One step")
        data = json.dumps(item).encode() + b"\n"
        digest = sha256(data).hexdigest()
        lock = json.dumps({"dev": digest}).encode()
        with patch.object(cli.Path, "read_bytes", side_effect=[data.replace(b"\n", b"\r\n"), lock]):
            self.assertEqual(cli.load("dev"), ([item], digest))
        with patch.object(cli.Path, "read_bytes", side_effect=[data.replace(b"One", b"Two"), lock]):
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                cli.load("dev")


class ScoringTests(unittest.TestCase):
    def test_multilabel_counts_and_row_false_alarms(self):
        gold = {"a": ["pilot", "compare"], "b": ["pilot"], "c": ["triage"], "d": [], "e": []}
        pred = {"d": ["archive", "pilot"], "e": [], "c": [], "b": ["pilot"], "a": ["tools", "pilot"]}
        result = score(gold, pred)
        self.assertEqual(result["micro"], dict(tp=2, fp=3, fn=2, precision=0.4, recall=0.5, f1=0.444444))
        self.assertEqual(result["by_class"]["pilot"]["f1"], 0.8)
        # Two missed classes and two spurious classes contribute zero each.
        self.assertEqual((result["macro_classes"], result["macro_f1"]), (5, 0.16))
        self.assertEqual(result["exact"], 0.4)
        self.assertEqual((result["negatives"], result["false_alarms"], result["negative_fpr"]), (2, 1, 0.5))

    def test_zero_denominators_are_distinct_from_zero_scores(self):
        empty, positive = {"a": []}, {"a": ["pilot"]}
        actual = score(empty, empty)
        self.assertEqual(actual["micro"], dict(tp=0, fp=0, fn=0, precision=None, recall=None, f1=None))
        self.assertIsNone(actual["macro_f1"])
        self.assertEqual((actual["macro_classes"], actual["negative_fpr"], actual["exact"]), (0, 0, 1))
        miss = score(positive, empty)
        self.assertIsNone(miss["negative_fpr"])
        self.assertEqual(miss["micro"], dict(tp=0, fp=0, fn=1, precision=None, recall=0, f1=0))
        self.assertEqual(score(empty, positive)["micro"],
                         dict(tp=0, fp=1, fn=0, precision=0, recall=None, f1=0))

    def test_incompatible_inputs(self):
        valid = {"a": ["pilot"]}
        for other in ({}, {"b": []}, {"a": [], "b": []}, {"a": ["unknown"]}):
            with self.subTest(other=other), self.assertRaises(ValueError):
                score(valid, other)
        with self.assertRaises(ValueError):
            score({}, {})

    def test_slices_and_two_errors_on_one_record(self):
        rows = [row("a", "甲", ["pilot", "compare"], ["archive"], "zh"),
                row("b", "Second", ["tools"], ["pilot"]),
                row("c", "丙", lang="zh", case="negative")]
        validate(rows)
        predictions = {"c": dict(labels=[], limits=[]), "b": dict(labels=["tools"], limits=["pilot"]),
                       "a": dict(labels=["triage", "reuse"], limits=[])}
        result = evaluate(rows, predictions)
        self.assertEqual(result["errors"], [
            dict(id="a", side="labels", missed=["compare", "pilot"], extra=["reuse", "triage"]),
            dict(id="a", side="limits", missed=["archive"], extra=[]),
        ])
        self.assertEqual(result["exact_both"], 0.666667)
        slices = result["slices"]
        self.assertEqual(slices["lang/zh"]["labels"]["exact"], 0.5)
        self.assertEqual(slices["lang/en"]["limits"]["micro"]["f1"], 1)
        self.assertEqual(slices["case/mixed"]["limits"]["micro"]["f1"], 0.666667)
        self.assertIsNone(slices["case/negative"]["labels"]["micro"]["f1"])


class ComparisonTests(unittest.TestCase):
    def test_candidate_minus_reference_is_computed_per_side(self):
        rows = [row("a", "First", ["pilot"], ["compare"])]
        old = {"a": dict(labels=[], limits=["compare"])}
        new = {"a": dict(labels=["pilot"], limits=[])}
        comparison = cli.compare(rows, old, new)
        self.assertEqual(comparison["labels"]["delta_f1_95"], [1, 1])
        self.assertEqual(comparison["limits"]["delta_f1_95"], [-1, -1])

    def test_paired_bootstrap_resamples_entire_sessions(self):
        gold = {k: ["pilot"] for k in "abc"}
        before = {"a": [], "b": [], "c": ["pilot"]}
        after = {"c": [], "b": ["pilot"], "a": ["pilot"]}
        # One session always gives F1 = 4/5 after and 2/4 before.
        grouped = paired(gold, before, after, groups=dict.fromkeys(gold, "one"), draws=50, seed=9)
        self.assertEqual(grouped, dict(units=1, draws=50, seed=9, valid=50, delta_f1_95=[0.3, 0.3]))
        separate = paired(gold, before, after)
        self.assertEqual(separate["units"], 3)
        self.assertEqual(separate["delta_f1_95"], [-1, 1])
        self.assertEqual(paired(gold, before, after), separate)

    def test_unpaired_rows_and_undefined_draws(self):
        empty = {"a": []}
        for before, after in (({}, empty), (empty, {"b": []}), (empty, {"a": [], "b": []})):
            with self.subTest(before=before, after=after), self.assertRaises(ValueError):
                paired(empty, before, after)
        outcome = paired(empty, empty, {"a": ["pilot"]}, draws=10)
        self.assertEqual(outcome["valid"], 0)
        self.assertIsNone(outcome["delta_f1_95"])

    def test_paired_rejects_unknown_classes_and_misaligned_groups(self):
        valid, invalid = {"a": ["pilot"]}, {"a": ["unknown"]}
        for inputs in ((invalid, valid, valid), (valid, invalid, valid), (valid, valid, invalid)):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                paired(*inputs, draws=1)
        for groups in ({}, {"a": "one", "b": "two"}):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                paired(valid, valid, valid, groups=groups, draws=1)

    def test_shared_scorer_and_blind_worker_protocol(self):
        rows = [row("a", "First", ["pilot"]), row("b", "Second", limits=["compare"])]
        guesses = [dict(labels=["pilot"], limits=[]), dict(labels=[], limits=["compare"])]
        with patch.object(cli.subprocess, "run") as run:
            run.return_value.stdout = json.dumps(dict(predictions=guesses))
            result, predictions = cli.execute(cli.ROOT, rows, False)
            self.assertEqual(json.loads(run.call_args.kwargs["input"]), dict(texts=["First", "Second"], perf=False))
            self.assertEqual(predictions, {"a": guesses[0], "b": guesses[1]})
            self.assertEqual(result["scores"]["exact_both"], 1)
            for wrong_length in (guesses[:1], guesses + guesses):
                run.return_value.stdout = json.dumps(dict(predictions=wrong_length))
                with self.assertRaises(ValueError):
                    cli.execute(cli.ROOT, rows, False)


class QualityGateTests(unittest.TestCase):
    @staticmethod
    def result(labels=0.8, limits=0.7):
        return dict(checks={"readers": {"jsonl": True}, "privacy": {"mail": True}},
                    trace=dict(excerpts=1, valid_excerpts=1, pairs=0, valid_pairs=0),
                    scores=dict(labels=dict(micro=dict(f1=labels)), limits=dict(micro=dict(f1=limits))))

    def test_floors_and_strict_improvement_on_each_side(self):
        self.assertEqual(cli.failures(self.result(), "dev"), [])
        low = self.result(0.799999, 0.699999)
        self.assertCountEqual(cli.failures(low, "dev"), ["minimum/labels", "minimum/limits"])
        self.assertEqual(cli.failures(low, "holdout"), [])
        self.assertEqual(cli.failures(self.result(), "dev", low), [])
        self.assertEqual(cli.failures(self.result(), "dev", self.result(0.8, 0.6)), ["improvement/labels"])
        self.assertEqual(cli.failures(self.result(), "dev", self.result(0.7, 0.9)), ["improvement/limits"])
        self.assertEqual(cli.failures(self.result(limits=None), "holdout"), ["minimum/limits"])
        self.assertEqual(cli.failures(self.result(), "dev", self.result(None, 0.6)), ["improvement/labels"])

    def test_failed_checks_and_trace_integrity_including_performance(self):
        result = self.result()
        result["checks"]["privacy"]["mail"] = False
        result["performance"] = [dict(trace=dict(result["trace"], pairs=1))]
        self.assertCountEqual(cli.failures(result, "dev"), ["privacy/mail", "attribution"])
        for changes in (dict(valid_excerpts=0), dict(excerpts=0, valid_excerpts=0)):
            result = self.result()
            result["trace"].update(changes)
            self.assertEqual(cli.failures(result, "dev"), ["attribution"])

    def test_empty_checks_cannot_pass(self):
        result = self.result()
        result["checks"] = {}
        self.assertTrue(cli.failures(result, "dev"))

    def test_nonfinite_candidate_or_baseline(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(candidate=bad):
                self.assertTrue(cli.failures(self.result(labels=bad), "holdout"))
            with self.subTest(baseline=bad):
                self.assertTrue(cli.failures(self.result(), "dev", self.result(0.7, bad)))

    def test_attribution_checks_offsets_duplicates_and_session_adjacency(self):
        events = [dict(ref=k, session=s, text="前文 compare x", source="jsonl", time="2025-01-01T00:00:00Z")
                  for k, s in zip("abcd", "1211")]
        hit = dict(ref="a", session="1", source="jsonl", time="2025-01-01",
                   start=2, quote=" compare", index=1, match="compare")
        report = dict(cards=[dict(support=[hit, hit])],
                      phrases=[dict(examples=[dict(hit, index=0)]), dict(examples=[dict(hit, start=1)])],
                      paths=[dict(pairs=[["a", "c"], ["c", "d"], ["a", "b"], ["a", "d"], ["c", "a"]])])
        self.assertEqual(attribution(report, events), dict(excerpts=4, valid_excerpts=1, pairs=5, valid_pairs=2))


if __name__ == "__main__":
    unittest.main()
