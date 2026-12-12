import unittest

from turnportrait.feedback import empty, fingerprint
from turnportrait.screen import profile


def stream(*texts):
    return [dict(ref=f"{i:016x}", time=f"2025-02-01T00:00:{i:02d}+00:00", session="x",
                 text=text, source="jsonl") for i, text in enumerate(texts)]


class Followups(unittest.TestCase):
    def test_explicit_continuation_is_one_hop_and_anchored(self):
        rows = stream("做一轮对照实验。", "第二批也照我上一条的步骤来。", "同上")
        a, b = profile(rows).hits["labels", "compare"]
        self.assertEqual(b["method"], "context")
        self.assertEqual(b["previous"]["ref"], a["ref"])
        self.assertIn(b["previous"]["match"], rows[0]["text"])
        self.assertIn(b["match"], rows[1]["text"])
        for field in ("session", "source"):
            changed = [rows[0], dict(rows[1], **{field: "different"})]
            self.assertEqual(len(profile(changed).hits["labels", "compare"]), 1)

    def test_no_echo_after_correction(self):
        rows = stream("Compare the two suppliers.", "Same as before.")
        self.assertEqual(len(profile(rows).hits["labels", "compare"]), 2)
        correction = dict(ref=rows[0]["ref"], digest=fingerprint(rows[0]), key="compare",
                          value="neither", learn=False)
        result = profile(rows, feedback=dict(empty(), marks=[correction]))
        self.assertFalse(result.hits["labels", "compare"])
        self.assertEqual(result.info["learned"], 0)

    def test_unreliable_or_quoted_previous_requests_are_excluded(self):
        for text in ("“请做对照实验”是什么意思？", "“Compare both versions”是什么意思？",
                     "How do you say compare prices in Spanish?"):
            hits = profile(stream(text, "Same as before.")).hits
            self.assertFalse(hits["labels", "compare"], text)

    def test_acknowledgement_and_negative_do_not_inherit(self):
        for text in ("好的", "继续", "同上，不过别比较", "thanks", "Same as before, but skip comparison"):
            hits = profile(stream("Compare the two suppliers.", text)).hits
            self.assertEqual(len(hits["labels", "compare"]), 1, text)

    def test_stale_direct_label_blocks_transfer_at_that_position(self):
        rows = stream("Lay out the purple fabric", "Lay out the purple fabric")
        entries = [dict(ref=e["ref"], digest=fingerprint(e), key="compare",
                        value="labels", learn=True) for e in rows]
        entries[-1]["digest"] = "b" * 64
        result = profile(rows, feedback=dict(empty(), marks=entries))
        self.assertEqual(result.info["stale"], 1)
        self.assertEqual(result.info["learned"], 0)
        self.assertEqual(len(result.hits["labels", "compare"]), 1)
