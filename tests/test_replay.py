"""Replay invariants use invented requests and never open a personal log."""
import unittest
from unittest.mock import patch

from benchmark.v4.__main__ import compact, interval
from benchmark.v4.routes import event, signed_hits
from turnportrait.inference import prepare
from turnportrait.output import contents
from turnportrait.screen import screen
from turnportrait.vectors import fit, joint, lexical, semantic


def make_rows():
    return [dict(id=str(i), text=t, context=ctx, case="direct", lang="en", family="crop",
                 labels=["compare"], limits=[]) for i, (t, ctx) in enumerate((
                     ("Compare the crops.", ""), ("Same approach.", "Compare these two soils.")))]


class Replay(unittest.TestCase):
    def test_previous_excerpt_and_damaged_position(self):
        rows = make_rows()
        hits = prepare([event(rows[0]), event(rows[1], True), event(rows[1])]).hits
        outputs, trace = signed_hits(rows, hits)
        self.assertEqual(compact(rows, outputs)["exact_both"], 1)
        self.assertEqual(trace, dict(valid=3, excerpts=3, previous=1))
        self.assertEqual(interval(rows, outputs, outputs)["labels"]["units"], 1)
        hits["labels", "compare"][-1]["previous"]["start"] = 1000
        with self.assertRaises(ValueError):
            signed_hits(rows, hits)

    def test_no_scores_for_incomplete_or_duplicated_outputs(self):
        rows = make_rows()
        valid = {"0": dict(labels=["compare"], limits=[]), "1": dict(labels=[], limits=[])}
        for invalid in ({}, {"0": valid["0"]}, dict(valid, extra=valid["0"]),
                        {**valid, "1": dict(labels=["pilot", "pilot"], limits=[])}):
            with self.assertRaises(ValueError):
                compact(rows, invalid)

    def test_pending_evidence_does_not_enter_profile_counts(self):
        texts = ["Hi", "Summer fruit", "Finish the orchard stocktake", "A library for tracking fruit",
                 "A maintained tool for apple farmers", "Compare two varieties", "Summer [LINK]"]
        rows = [event(dict(id=str(i), text=text)) for i, text in enumerate(texts)]
        raw = prepare(rows)
        for i, k in [(0, "compare"), (2, "handoff"), (3, "tools"), (6, "reuse")]:
            raw.hits["labels", k].append(dict(ref=str(i), method="vector", quote=texts[i]))
        filtered = screen(raw)
        self.assertEqual(len(filtered.pending), 4)
        self.assertEqual(len(raw.hits["labels", "compare"]), 2)
        self.assertEqual(len(filtered.hits["labels", "compare"]), 1)
        self.assertTrue(all(item["why"] for item in filtered.pending))
        audit = dict(accepted=len(rows), fingerprint="abc")
        output = contents(rows, audit, {}, filtered)
        self.assertIn("待复核", output["profile.md"])
        self.assertIn("待复核", output["report.html"])

    def test_offline_fusion_and_counter_direction(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Numerical extra is optional")
        rows = make_rows()
        docs = ["Compare", "Wait"]
        rows[1].update(labels=[], limits=["handoff"])
        gram = lexical(docs, docs)
        np.testing.assert_allclose(gram[0], np.eye(2), atol=1e-8)

        def mock(texts, batch=1):
            return np.array([[float(x == k) for k in docs] for x in texts])

        dense = semantic(docs, docs, mock, 1)
        decisions = fit(rows, joint(gram, dense), 0.15)
        with patch("turnportrait.inference.scores", return_value=decisions), \
             patch("turnportrait.inference.training", return_value=(rows, "digest")):
            data = [event(dict(r, text=t)) for r, t in zip(rows, ("Harvested fruit", "Red fruit"))]
            output = prepare(data, "examples", "encoder")
        self.assertEqual(output.engine, "hybrid")
        self.assertEqual(output.hits["labels", "compare"][0]["method"], "vector")
        self.assertEqual(output.hits["limits", "handoff"][0]["ref"], "1")
