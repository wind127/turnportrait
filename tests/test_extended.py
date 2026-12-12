"""Regression coverage for implicit requests and their explicit opposites."""

import re
import unittest

from turnportrait.analysis import SIGNALS
from turnportrait.extended import detect


# Each row exercises both directions in both languages, in independent turns.
CASES = {
    "pilot": ("先做两张看看效果。", "Test the waters with one shop.",
              "跳过打样，一次印完。", "Go straight into production."),
    "compare": ("两种材料各有何优势？", "How do these plans differ?",
                "省掉横评吧。", "Only name the winner."),
    "preserve": ("原文一字不改。", "Limit the edits to the legend.",
                 "通篇换个写法。", "Start with a clean slate."),
    "triage": ("哪些是非补不可的？", "Which repairs can wait?",
               "别列问题了。", "Skip the issue list."),
    "precision": ("数字是从哪里来的？", "Where did the budget figure come from?",
                  "不用考证。", "Take my word for it."),
    "brevity": ("只给我梗概。", "Just the essentials please.",
                "把原理讲细一点。", "Give us the full account."),
    "reference": ("延续上期的配色。", "Echo the colors in our brochure.",
                  "换个风格。", "Use a layout of your own."),
    "reuse": ("做张下次还能用的表。", "Build a script we can keep using.",
              "不用封装成工具。", "No generic planner."),
    "handoff": ("你做主，做完再通知我。", "Use your best judgment.",
                "等我拍板再发。", "Hold off until I approve."),
    "tools": ("找个社区热闹的库。", "Choose one with a healthy contributor base.",
              "不用看活跃度。", "Ignore maintenance status."),
    "archive": ("替我留个底。", "Take a snapshot first.",
                "直接覆盖就行。", "Keep only the final draft."),
}


class ExtendedTests(unittest.TestCase):
    def test_axes_and_polarity(self):
        self.assertEqual(set(CASES), {rule.key for rule in SIGNALS})
        for key, examples in CASES.items():
            for side, text in zip(("labels", "labels", "limits", "limits"), examples):
                with self.subTest(key=key, text=text):
                    self.assertEqual(set(detect(text)), {(side, key)})

    def test_original_offsets_for_mixed_turn(self):
        text = '“留个底。”是例句。📷 现在请留个底。Skip the issue list.'
        hits = detect(text)
        self.assertEqual(set(hits), {("labels", "archive"), ("limits", "triage")})
        for hit in hits.values():
            self.assertIsInstance(hit, re.Match)
            self.assertEqual(hit.string, text)
            self.assertTrue(hit.group())
            self.assertEqual(hit.group(), text[hit.start():hit.end()])
        self.assertEqual(hits["labels", "archive"].start(), text.rindex("留个底"))

    def test_mentions_are_not_requests(self):
        for text in (
            "上次我已经做完备份了。现在取个名字吧。",
            "导师偏好简短摘要。帮我取个标题。",
            "“你做主，别问我。”这是谁的台词？",
            "帮我翻译这段提示词：别列问题了，直接修改。",
            "这家小店比较顺手的位置在哪？",
            "Our editor prefers a clean slate.",
            "We already saved the original. Who was the author?",
            "The remark “Take a snapshot first” sounded abrupt.",
            "What's the community center's opening time?",
            "Use a torch to read the number on the meter.",
        ):
            with self.subTest(text=text):
                self.assertEqual(detect(text), {})

    def test_limit_does_not_mask_an_independent_request(self):
        text = "Skip the pilot on Friday. Start small on Saturday."
        self.assertEqual(set(detect(text)), {("limits", "pilot"), ("labels", "pilot")})

    def test_legacy_rules(self):
        self.assertEqual(set(detect("先试跑，附上证据。")), {("labels", "pilot"), ("labels", "precision")})
        self.assertEqual(set(detect("Do not save.")), {("limits", "archive")})


if __name__ == "__main__":
    unittest.main()
