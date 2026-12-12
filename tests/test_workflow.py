import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from turnportrait.analysis import analyze, candidates
from turnportrait.corpus import clean, collect
from turnportrait.output import guard, verify, write
from turnportrait.reviewer import review
from unittest.mock import patch


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.log = self.directory / "garden.jsonl"

    def data(self, *lines):
        rows = [dict(session=chat, time=f"2025-03-{day:02}", id=i, text=text)
                for i, (day, chat, text) in enumerate(lines)]
        self.log.write_text("\n".join(map(json.dumps, rows)), encoding="utf8")
        return collect([("jsonl", self.log)])

    def test_scope_over_time(self):
        events, audit = self.data((1, "a", "请比较第六组的果篮价格"),
                                  (2, "b", "请比较第七组的果篮价格"),
                                  (3, "c", "不要对比收费方式"))
        card, = analyze(events, audit)["cards"]
        self.assertEqual(card["level"], "局部线索")
        self.assertEqual((card["sessions"], card["shapes"]), (2, 1))
        self.assertEqual(len(card["limits"]), 1)

    def test_paths_dont_join_chats(self):
        events, audit = self.data((1, "a", "Compare these"), (2, "b", "Fix it"),
                                  (10, "c", "Compare the baskets"),
                                  (13, "d", "compare prices"))
        result = analyze(events, audit)
        self.assertEqual(result["paths"], [])
        self.assertEqual(result["cards"][0]["level"], "跨周复现")

    def test_embedded_material(self):
        s = ('# Files pasted by the user:\n## hidden\n## My request:\n请看\n'
             '<pasted_content id="18">私密</pasted_content id="18">\n> 引文\n正文')
        self.assertEqual(clean(s, Counter())[0], "请看 正文")
        for s in [r"文件在 \\host\folder\private", "/private/tmp/test-secret",
                  'password: "my test-secret"', "API token is test-secret"]:
            text = clean(s, Counter())[0]
            self.assertNotIn("private", text)
            self.assertNotIn("test-secret", text)

    def test_html_escaping_and_verification(self):
        events, audit = self.data((1, "a", "Compare </script><img onerror=alert(2)>"))
        out = self.directory / "private"
        write(out, events, audit, {})
        self.assertEqual(verify(out, events, audit), 1)
        self.assertNotIn("<img onerror", (out / "report.html").read_text(encoding="utf8"))
        h = analyze(events, audit)["cards"][0]["support"][0]
        self.assertEqual(h["quote"], events[0]["text"][h["start"]:][:len(h["quote"])])
        (out / "profile.md").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verify(out, events, audit)
        with self.assertRaises(ValueError):
            write(out, events, audit, {})

    def test_output_guard(self):
        (self.directory / ".git").mkdir()
        with self.assertRaises(ValueError):
            guard(self.directory / "deep" / "out")

    def test_disagreement_keeps_both_sides(self):
        events, audit = self.data((1, "a", "只改地图标题"), (2, "b", "重写整份说明"))
        ref = events[0]["ref"]
        result = analyze(events, audit, {"preserve/" + ref: "unrelated"})
        card, = result["cards"]
        self.assertEqual(card["support"][0]["ref"], ref)
        self.assertEqual(card["limits"][0]["ref"], events[1]["ref"])
        self.assertEqual(len(result["flagged"]), 1)

    def test_review_cannot_invent_evidence(self):
        events, audit = self.data((1, "a", "Please compare the harvests"))
        self.assertEqual(len(list(candidates(events))), 1)
        with patch("turnportrait.reviewer.ask", return_value=["unclear"]):
            votes = review(events, 8000, "local")
        result = analyze(events, audit, votes)
        self.assertEqual(len(result["flagged"]), 1)
        self.assertEqual(result["cards"][0]["support"][0]["review"], "unclear")
        self.assertEqual(result["covered"], 1)
        self.assertEqual(result["cards"][0]["signature"], analyze(events, audit)["cards"][0]["signature"])
        out = self.directory / "model"
        write(out, events, audit, votes)
        verify(out, events, audit)
        (out / "votes.json").write_bytes(b'{"unseen":"supports"}')
        with self.assertRaises(ValueError):
            verify(out, events, audit)
