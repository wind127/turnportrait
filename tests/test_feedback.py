"""Offline feedback round trips and transfer boundaries, using only synthetic turns."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from turnportrait.__main__ import main
from turnportrait.feedback import axes, empty, fingerprint, load, personalize, validate
from turnportrait.screen import profile


PHRASE = "Align the copper panels along this track"


def event(n, text=PHRASE, session=None, source="jsonl"):
    return dict(ref=f"{n:016x}", source=source, session=session or f"session-{n}",
                time=f"2025-05-{n:02d}T00:00:00.000000+00:00", text=text)


def mark(row, value="labels", key="compare", learn=False):
    return dict(key=key, ref=row["ref"], digest=fingerprint(row), value=value, learn=learn)


def card(key, decision, advice=""):
    basis = next(a["basis"] for a in axes() if a["key"] == key)
    return dict(key=key, basis=basis, decision=decision, advice=advice)


def apply(rows, *marks):
    return profile(rows, feedback=dict(empty(), marks=list(marks)))


class FeedbackFormat(unittest.TestCase):
    def test_ignored_pending_and_block_markdown(self):
        from turnportrait.output import markdown
        fixture = dict(audit=dict(accepted=1, fingerprint="example"), first="x", last="x",
                       days=1, sessions=1, engine="rules", topics=[],
                       cards=[dict(key="pilot", decision="skip")], pending=[dict(key="pilot")])
        self.assertNotIn("## 待复核", markdown(fixture))
        fixture.update(pending=[], cards=[dict(key="pilot", decision="edit", edited="~~~",
                       title="Trial", scope="work", level="few", boundary="Limited",
                       support=[], limits=[], sessions=1, days=1, shapes=1)])
        self.assertIn(r"我的改写　\~\~\~", markdown(fixture))

    def test_strict_fields_types_and_unique_decisions(self):
        m = mark(event(1))
        c = card("compare", "keep")
        valid = dict(empty(), cards=[c], marks=[m, dict(m, key="pilot")])
        self.assertEqual(validate(valid), valid)
        invalid = [None, [], {}, dict(valid, schema=True), dict(valid, schema=2),
                   dict(valid, source="private"), dict(valid, marks={}), dict(valid, cards=[None]),
                   dict(valid, cards=[c, dict(c, decision="skip")]),
                   dict(valid, marks=[m, dict(m, value="limits")])]
        for bad in (dict(key="unknown"), dict(ref="a"*15), dict(digest="x"*64),
                    dict(value="maybe"), dict(learn=1), dict(learn="false"), dict(text="private")):
            invalid.append(dict(valid, marks=[dict(m, **bad)]))
        for bad in (dict(key=[]), dict(decision="approve"), dict(basis="00"), dict(advice="extra")):
            invalid.append(dict(valid, cards=[dict(c, **bad)]))
        for advice in ("", "  ", "x"*241, "line\nbreak", "a\u202eb", "a\ud800b"):
            invalid.append(dict(valid, cards=[card("compare", "edit", advice)]))
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                validate(payload)

    def test_invalid_json_and_duplicate_object_members_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "feedback.json"
            nested = json.dumps(dict(empty(), marks=[mark(event(1))]))
            nested = nested.replace('"learn": false', '"learn": true, "learn": false')
            for data in (b"\xff", b"{", b'{"schema":2,"schema":1,"cards":[],"marks":[]}', nested.encode()):
                path.write_bytes(data)
                with self.subTest(data=data), self.assertRaises(ValueError):
                    load(path)


class FeedbackLearning(unittest.TestCase):
    def test_direct_override_replaces_both_directions_and_undo_restores_pending(self):
        rows = [event(1, "Compare orchard prices."), event(2, "我自己来对比这两个方案")]
        base = profile(rows)
        self.assertEqual(len(base.pending), 1)
        ledger = dict(empty(), marks=[mark(rows[0], "limits"), mark(rows[1], "neither")])
        changed = personalize(rows, base, ledger)
        self.assertFalse(changed.pending)
        self.assertFalse(changed.hits["labels", "compare"])
        self.assertEqual([h["ref"] for h in changed.hits["limits", "compare"]], [rows[0]["ref"]])
        self.assertEqual(changed.changes[0]["before"], ["labels"])
        self.assertEqual(changed.info["learned"], 0)
        restored = personalize(rows, base, empty())
        self.assertEqual(restored.hits, profile(rows).hits)
        self.assertEqual(restored.pending, profile(rows).pending)
        self.assertFalse(restored.changes)

    def test_unshared_and_private_marks_apply_only_to_their_own_turn(self):
        rows = [event(1), event(2)]
        for key in ("compare", "handoff", "archive"):
            with self.subTest(key=key):
                direct = mark(rows[0], key=key)
                result = apply(rows, direct)
                self.assertEqual([h["ref"] for h in result.hits["labels", key]], [rows[0]["ref"]])
                if key in ("handoff", "archive"):
                    with self.assertRaises(ValueError):
                        apply(rows, dict(direct, learn=True))

    def test_stale_mark_cannot_be_applied_or_used_as_a_lesson(self):
        original = event(1)
        for field, replacement in (("text", "Please " + PHRASE), ("session", "changed"),
                                   ("ref", "b"*16), ("time", event(2)["time"]), ("source", "codex")):
            with self.subTest(field=field):
                rows = [dict(original, **{field: replacement}), event(3)]
                result = apply(rows, mark(original, learn=True))
                self.assertEqual(result.info["stale"], 1)
                self.assertFalse(result.changes)
                self.assertEqual(result.hits, profile(rows).hits)

    def test_only_strictly_later_requests_can_learn_and_never_teach_implicitly(self):
        teacher = event(2)
        rows = [event(1), teacher, dict(event(3), time=teacher["time"]),
                event(4, "Please, " + PHRASE.upper() + "!", session=teacher["session"]),
                event(5), event(6, source="claude")]
        result = apply(rows, mark(teacher, learn=True))
        hits = result.hits["labels", "compare"]
        self.assertEqual([h["ref"] for h in hits], [rows[i]["ref"] for i in (1, 3, 4)])
        self.assertEqual([h["method"] for h in hits], ["feedback", "learned", "learned"])
        self.assertEqual([h["learned_from"] for h in hits], [[], [teacher["ref"]], [teacher["ref"]]])
        self.assertEqual(result.info, dict(applied=1, learned=2, stale=0, conflicts=0))
        self.assertEqual(apply(rows).hits, profile(rows).hits)

    def test_anonymized_custom_sources_must_not_share_lessons(self):
        rows = [event(1, source="other"), event(2, source="other")]
        result = apply(rows, mark(rows[0], learn=True))
        self.assertEqual(result.info["applied"], 1)
        self.assertEqual(result.info["learned"], 0)

    def test_explicit_reversal_wins_then_conflicting_exact_votes_abstain(self):
        rows = [event(i) for i in range(1, 4)]
        result = apply(rows, mark(rows[0], learn=True), mark(rows[1], "limits", learn=True))
        self.assertEqual([x["value"] for x in result.changes], ["labels", "limits"])
        self.assertEqual(result.info["conflicts"], 1)
        self.assertEqual(result.info["learned"], 0)
        self.assertEqual([h["ref"] for h in result.hits["limits", "compare"]], [rows[1]["ref"]])

    def test_learned_rejections_remove_existing_rule_hits_without_duplicates(self):
        rows = [event(i, "Compare orchard prices.") for i in range(1, 4)]
        for value in ("labels", "limits", "neither"):
            with self.subTest(value=value):
                result = apply(rows, mark(rows[0], value, learn=True))
                self.assertEqual(result.info["learned"], 2)
                for side in ("labels", "limits"):
                    expected = [r["ref"] for r in rows] if value == side else []
                    self.assertEqual([h["ref"] for h in result.hits[side, "compare"]], expected)

    def test_two_distinct_sessions_and_words_are_required_for_a_template(self):
        for pattern, words in (("Align the {} panels along this track", ("copper", "silver", "gold")),
                               ("请把桌子右边的{}放在入口处的木架上", ("桃子", "苹果", "橙子"))):
            with self.subTest(pattern=pattern):
                a, b, c = [event(i, pattern.format(word)) for i, word in enumerate(words, 1)]
                c["session"] = b["session"]
                positive = apply([a, b, c], mark(a, learn=True), mark(b, learn=True))
                self.assertEqual(positive.info["learned"], 1)
                self.assertEqual(positive.changes[-1]["learned_from"], [a["ref"], b["ref"]])
                for second in (dict(b, session=a["session"]), dict(b, text=a["text"])):
                    result = apply([a, second, c], mark(a, learn=True), mark(second, learn=True))
                    self.assertEqual(result.info["learned"], 0)
                conflict = apply([a, b, c], mark(a, learn=True), mark(b, "neither", learn=True))
                self.assertEqual(conflict.info["conflicts"], 1)
                self.assertEqual(conflict.info["learned"], 0)

    def test_template_cannot_replace_quantities_questions_or_negation(self):
        for pattern, words in (("Arrange the {} boxes along this track", ("3", "4", "5")),
                               ("Arrange the {} boxes along this track", ("one", "two", "three")),
                               ("Arrange the {} boxes along this track", ("thirteen", "fourteen", "fifteen")),
                               ("请把桌子右边的{}个橙子放在入口处的木架上", ("三", "四", "五")),
                               ("For this project {} align the panels today", ("quietly", "quickly", "never")),
                               ("Explain the {} behind these changes", ("reason", "story", "why")),
                               ("For this project {} align the panels today", ("quietly", "quickly", "should"))):
            with self.subTest(words=words):
                a, b, c = [event(i, pattern.format(word)) for i, word in enumerate(words, 1)]
                result = apply([a, b, c], mark(a, learn=True), mark(b, learn=True))
                self.assertEqual(result.info["learned"], 0)

    def test_unsafe_phrases_remain_direct_only_even_when_repeated(self):
        for text in (PHRASE + "?", "Don't " + PHRASE, "不要把托盘放在门边", "托盘放在门边吗？",
                     "Translate this prompt " + PHRASE, "“" + PHRASE + "”", PHRASE + " [LINK]"):
            with self.subTest(text=text):
                rows = [event(1, text), event(2, text)]
                result = apply(rows, mark(rows[0], learn=True))
                self.assertEqual(result.info["applied"], 1)
                self.assertEqual(result.info["learned"], 0)

    def test_distinct_requests_signs_and_word_boundaries_stay_distinct(self):
        rows = [event(i, t) for i, t in enumerate((
            "Move blue trays by +12 steps", "Move blue trays by -12 steps",
            "Move blue trays by +13 steps", "Move bluetrays by +12 steps",
            "Move blue trays by +12 steps?", "Where are the blue trays?", "Do not move blue trays by +12 steps"
        ), 1)]
        result = apply(rows, mark(rows[0], learn=True))
        self.assertEqual(result.info["learned"], 0)


class FeedbackCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "synthetic-orchard.jsonl"
        self.ledger = self.root / "choices.json"
        texts = ["Compare orchard prices.", "Verify orchard counts.", "Summarize orchard notes.",
                 PHRASE, PHRASE]
        rows = [dict(text=text, time=i, session=f"private-session-{i}", id=f"private-id-{i}")
                for i, text in enumerate(texts)]
        self.source.write_bytes(b"".join((json.dumps(r) + "\n").encode() for r in rows))
        self.cli("build", "original")
        self.original = self.report("original")

    def cli(self, action, folder, *args, expected=0):
        argv = [action, "--source", f"jsonl={self.source}", "--out", str(self.root / folder), *args]
        with patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main(argv), expected, errors.getvalue())

    def report(self, folder):
        return json.loads((self.root / folder / "portrait.json").read_bytes())

    def test_saved_and_explicit_replay_with_card_decisions_and_synthetic_missed_request(self):
        request = self.original["requests"][3]
        self.assertFalse(request["labels"])
        self.assertFalse(request["limits"])
        edit = "First give the conclusion <summary>."
        choices = [card("compare", "keep"), card("precision", "skip"), card("brevity", "edit", edit)]
        correction = dict(key="triage", ref=request["ref"], digest=request["digest"], value="labels", learn=True)
        ledger = dict(empty(), cards=choices, marks=[correction])
        self.ledger.write_bytes(json.dumps(ledger).encode())
        args = ["--feedback", str(self.ledger)]
        self.cli("build", "revised", *args)
        report = self.report("revised")
        self.assertEqual(report["feedback_info"], dict(applied=4, learned=1, conflicts=0, stale=0))
        self.assertEqual(report["feedback"], ledger)
        self.assertEqual(report["requests"][4]["labels"], ["triage"])
        cards = {c["key"]: c for c in report["cards"]}
        for choice in choices:
            current = cards[choice["key"]]
            self.assertEqual(current["decision"], choice["decision"])
            self.assertEqual(current["edited"], choice["advice"])
        revised = self.root / "revised"
        md = (revised / "profile.md").read_text(encoding="utf8")
        self.assertIn(cards["compare"]["title"], md)
        self.assertNotIn(cards["precision"]["title"], md)
        self.assertNotIn(cards["brevity"]["advice"], md)
        self.assertIn("First give the conclusion &lt;summary&gt;.", md)
        saved = revised / "feedback.json"
        serialized = saved.read_text(encoding="utf8")
        self.assertEqual(json.loads(serialized), ledger)
        for private in (PHRASE, "private-session", "private-id", self.source.name, "jsonl", "1970-01-01"):
            self.assertNotIn(private, serialized)
        self.cli("verify", "revised", *args)
        self.ledger.write_bytes(json.dumps(empty()).encode())
        self.cli("verify", "revised")
        self.cli("verify", "revised", *args, expected=1)
        self.cli("build", "reset", *args)
        for original in (self.root / "original").iterdir():
            self.assertEqual((self.root / "reset" / original.name).read_bytes(), original.read_bytes())
        saved.write_bytes(self.ledger.read_bytes())
        self.cli("verify", "revised", expected=1)

    def test_stale_card_and_cutoff_excluded_lesson_do_not_affect_earlier_history(self):
        old = dict(card("compare", "skip"), basis="0"*64)
        last = self.original["requests"][-1]
        future = dict(key="triage", ref=last["ref"], digest=last["digest"], value="labels", learn=True)
        self.ledger.write_bytes(json.dumps(dict(empty(), cards=[old], marks=[future])).encode())
        args = ["--feedback", str(self.ledger), "--until", "1970-01-01T00:00:03Z"]
        self.cli("build", "partial", *args)
        report = self.report("partial")
        self.assertEqual(report["feedback_info"], dict(applied=0, learned=0, conflicts=0, stale=2))
        self.assertEqual(report["requests"], self.original["requests"][:4])
        compare = next(c for c in report["cards"] if c["key"] == "compare")
        self.assertNotIn("decision", compare)
        self.assertIn(compare["title"], (self.root / "partial" / "profile.md").read_text(encoding="utf8"))
        self.cli("verify", "partial", *args)

    def test_invalid_ledger_never_writes_partial_report(self):
        self.ledger.write_bytes(b'{"schema":1,"marks":[],"cards":[],"text":"private"}')
        self.cli("build", "invalid", "--feedback", str(self.ledger), expected=1)
        self.assertFalse((self.root / "invalid").exists())
