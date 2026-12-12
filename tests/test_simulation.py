import json
import unittest
from datetime import datetime

from benchmark.v5 import simulation
from turnportrait.feedback import PRIVATE_ACTIONS, validate


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = simulation.run()

    def test_chronological_disjoint_sessions(self):
        rows = list(simulation._stream())
        self.assertEqual(rows, list(simulation._stream()))
        self.assertEqual(len(rows), self.report["design"]["records"])
        self.assertEqual({r.language for r in rows}, {"zh", "en"})
        self.assertFalse({r.key for r in rows} & PRIVATE_ACTIONS)
        times = [datetime.fromisoformat(r.event["time"]) for r in rows]
        self.assertEqual(times, sorted(set(times)))
        for field in ("ref", "session"):
            self.assertEqual(len(rows), len({r.event[field] for r in rows}))
        for r in rows:
            self.assertRegex(r.event["ref"], r"^[a-f0-9]{16}$")
        lessons = [r for r in rows if r.case == "lesson"]
        validate(simulation._ledger(lessons, True))
        future = rows[-self.report["future"]["records"]:]
        self.assertFalse({r.case for r in future} & {"before", "lesson"})
        self.assertEqual(len(lessons), self.report["design"]["families"] * 2)
        seen = {r.event["text"] for r in lessons}
        for r in future:
            if r.case in {"new_slot", "paraphrase", "intent_shift"}:
                self.assertNotIn(r.event["text"], seen)

    def test_scoring_and_real_transfer(self):
        json.dumps(self.report, allow_nan=False)
        history = self.report["history"]
        self.assertGreater(history["wrong_before"], 0)
        for mode in ("exact_only", "opt_in"):
            self.assertEqual(history[mode]["corrected"], history["wrong_before"])
            self.assertEqual(history[mode]["wrong_after"], 0)
        totals = self.report["future"]
        cases = self.report["by_case"]
        self.assertEqual(totals["baseline"], totals["exact_only"])
        self.assertGreater(totals["opt_in"]["f1"], totals["baseline"]["f1"])
        self.assertEqual(totals["records"], sum(c["records"] for c in cases.values()))
        for mode in ("baseline", "exact_only", "opt_in"):
            for metric in ("tp", "fp", "fn"):
                self.assertEqual(totals[mode][metric], sum(c[mode][metric] for c in cases.values()))
        for name in ("repeat", "new_slot"):
            self.assertGreater(cases[name]["opt_in"]["tp"], cases[name]["baseline"]["tp"])
            self.assertLess(cases[name]["opt_in"]["fp"], cases[name]["baseline"]["fp"])
        for name in ("fragment", "quote", "negation", "other_source"):
            self.assertEqual(cases[name]["baseline"], cases[name]["opt_in"])
        counts = self.report["transfer"]
        self.assertGreater(counts["helpful"], 0)
        self.assertEqual(counts["harmful"], 0)
        self.assertEqual(cases["intent_shift"]["opt_in"], cases["intent_shift"]["baseline"])
        self.assertEqual(counts["applications"], sum(counts[k] for k in
                         ("unchanged", "helpful", "harmful", "other")))

    def test_scope_and_replay(self):
        checks = self.report["checks"]
        for key in ("origin_links", "other_source_records", "prior_records"):
            self.assertGreater(checks[key], 0)
        for key in ("time_leaks", "source_leaks", "missing_origins", "prior_changes",
                    "other_source_changes", "exact_only_future_changes"):
            self.assertEqual(checks[key], 0, key)
        self.assertTrue(checks["revocation_matches_exact_only"])
        self.assertTrue(checks["replay_matches_opt_in"])
        self.assertEqual(checks["conflict"], {"conflicts": 1, "abstained": True})

    def test_harmful_reversal_is_both_a_false_positive_and_a_miss(self):
        row = next(r for r in simulation._stream() if r.case == "intent_shift")
        ref = row.event["ref"]
        edit = dict(ref=ref, key=row.key, before=["limits"], value="labels",
                    learned_from=["0000000000000001"])
        self.assertEqual(simulation._transfer([row], [edit])["harmful"], 1)
        score = simulation._score([row], {"opt_in": {(ref, "labels", row.key)}})
        self.assertEqual(score["opt_in"], dict(tp=0, fp=1, fn=1, f1=0.0))
