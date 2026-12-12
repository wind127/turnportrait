"""Small intent regressions independent of the scored splits."""
from collections import Counter
import unittest

from turnportrait.analysis import SIGNALS, candidates
from turnportrait.corpus import clean
from turnportrait.language import CUES, mask, matches


def lookup(text, key):
    rule = next(r for r in SIGNALS if r.key == key)
    return tuple(bool(x) for x in matches(rule, mask(text), text))


class LanguageTests(unittest.TestCase):
    def test_cues_cover_each_declared_key(self):
        self.assertEqual(set(CUES), {r.key for r in SIGNALS})

    def test_quote_offsets_stay_in_original(self):
        text = "公告标题是「只改格式」；请对比这两幅海报。"
        row = dict(ref="a", text=text, session="b", time="2025-01-01", source="jsonl")
        (rule, hits, _), = tuple(candidates([row]))
        self.assertEqual(rule.key, "compare")
        hit, = hits
        self.assertEqual(hit["index"] + hit["start"], text.index("对比"))

    def test_indirect_and_adverbial(self):
        for text in ["这里比较冷。", "‘compare the two’ is a phrase.", "Someone wrote “Compare!”",
                     "How does a comparison operator work?", "老师说对比几种方案。"]:
            self.assertEqual(lookup(text, "compare"), (False, False))

    def test_scoped_negation(self):
        for text, key in [
            ("Do not keep a backup or revision history.", "archive"),
            ("不用再核实报价。", "precision"),
            ("不需要比较两种布料。", "compare"),
            ("Don't create a reusable template.", "reuse"),
            ("不需要保留版本或备份。", "archive"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(lookup(text, key), (False, True))

    def test_unclosed_code_does_not_hide_another_sentence(self):
        text = "请看 `[PATH]。比较两份清单的字段。下一项是 `[PATH]。"
        self.assertEqual(lookup(text, "compare"), (True, False))
        self.assertFalse(lookup("Explain the function `compare`.", "compare")[0])

    def test_morphemes_are_not_negation(self):
        self.assertEqual(lookup("把两类商品按类别对比。", "compare"), (True, False))
        self.assertEqual(lookup("别对比这两类商品。", "compare"), (False, True))
        self.assertEqual(lookup("请检查参考文献格式是否符合标准。", "reference"), (False, False))

    def test_numbered_example_and_lightweight_trial(self):
        self.assertFalse(lookup("判断文体。例如：1、简要概括这段话。", "brevity")[0])
        self.assertTrue(lookup("调试阶段，拿一小批数据先试。", "pilot")[0])

    def test_postposed_disclaimer(self):
        self.assertEqual(lookup("社区规模不重要。", "tools"), (False, True))
        self.assertFalse(lookup("A comparison is unnecessary.", "compare")[0])

    def test_negative_phrase_does_not_swallow_later_request(self):
        text = "Don't compare the filenames. Compare the actual images."
        self.assertEqual(lookup(text, "compare"), (True, True))

    def test_no_partial_negative_inside_other_words(self):
        self.assertEqual(lookup("Verify another source.", "precision"), (True, False))

    def test_chinese_and_english_secret_markers(self):
        for text in ("验证码是exampleMarker", "密钥为exampleMarker", 'passphrase="exampleMarker"'):
            output, _ = clean("请核对，" + text, Counter())
            self.assertNotIn("exampleMarker", output)
            self.assertIn("核对", output)
