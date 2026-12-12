"""Synthetic regression checks. All corpus reads and model requests are mocked."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from benchmark.v4 import data, llm
from turnportrait import vectors


def row(key, family, text, context=""):
    return dict(id=key, family=family, text=text, context=context, labels=[], limits=[],
                lang="en", case="negative")


def encoded(*records):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records).encode()


class FamilyTests(unittest.TestCase):
    def test_distinguishes_context_but_never_reuses_families_across_splits(self):
        a = row("a", "garden", "Which one?", "Red flowers")
        b = row("b", "garden", "Which one?", "White flowers")
        c = row("c", "river", "How deep?")
        data.check({"train": [a, b], "validation": [c]})
        for leaked in (dict(c, family="garden"), dict(c, family="river"), dict(c, id="a"),
                       row("d", "field", "  ＷHICH   ONE?", "red\tFLOWERS ")):
            with self.subTest(leaked=leaked), self.assertRaises(ValueError):
                data.check({"train": [a, b], "validation": [c], "blind": [leaked]})

    def test_rejects_invalid_metadata_and_annotations(self):
        with self.subTest(corpora={}), self.assertRaises(ValueError):
            data.check({})
        a = row("a", "garden", "Which flower?")
        for records in ([], [None], [{}], [a, a], [dict(a, context=None)], [dict(a, family=2)],
                        [dict(a, family="a/b")], [dict(a, family="")], [dict(a, lang="bad")],
                        [dict(a, labels=["unknown"])], [dict(a, limits=["pilot", "pilot"])]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                data.check({"train": records})

    def test_fixed_sample_is_independent_of_order_text_and_annotations(self):
        rows = [row(k, f, "Question " + k) for k, f in zip("abcdef", "112233")]
        changed = [dict(r, text="Other " + r["id"], labels=["pilot"], limits=["reuse"])
                   for r in reversed(rows)]
        for candidates in (rows, changed):
            # Pinned SHA-256 ordering for TP4/37 and the three pairs of IDs.
            self.assertEqual([r["id"] for r in data.sample(candidates)], ["d", "e", "a"])

    def test_manifest_checks_the_complete_split_before_sampling(self):
        a = row("a", "x", "Pick one", "Tea or coffee?")
        b = row("b", "x", "When?")
        c = row("c", "y", "Where?")
        d = row("d", "z", "Why?")
        e = row("e", "u", "What next?")
        with patch.object(data, "read", side_effect=[([a, b], "t"), ([c], "v"), ([d], "b"), ([e], "ch")]):
            train = data.manifest()["train"]
        self.assertEqual((train["n"], train["families"], train["context"]), (2, 1, 1))
        self.assertEqual((train["sample"]["n"], train["sample"]["context"]), (1, 1))
        # b is absent from the sample but its input still cannot appear in blind.
        with patch.object(data, "read", side_effect=[([a, b], "t"), ([c], "v"),
                                                     ([dict(d, text=b["text"])], "b"), ([e], "ch")]):
            with self.assertRaises(ValueError):
                data.manifest()

    def test_unknown_split_does_not_touch_disk(self):
        with patch.object(Path, "read_bytes") as read:
            with self.assertRaises(ValueError):
                data.read("../other")
            read.assert_not_called()


class LocalModelTests(unittest.TestCase):
    def setUp(self):
        mock = patch.object(llm, "HTTPConnection")
        self.http = mock.start()
        self.addCleanup(mock.stop)
        self.conn = self.http.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200

    @staticmethod
    def completion(content):
        return encoded(dict(choices=[dict(message=dict(content=content))],
                            usage=dict(prompt_tokens=11, completion_tokens=3)))

    def test_only_text_and_context_are_sent_and_counts_are_aggregated(self):
        a = dict(row("a", "private_family", '请参考 "A"\nTags: []', "按样稿"),
                 lang="zh", case="direct", labels=["reference"])
        b = row("b", "other", "What's the time?")
        self.reply.read.side_effect = [self.completion('["do_not_save","follow_example","run_all","brief"]'),
                                       self.completion("[]")]
        result = llm.infer([a, b], 8080)
        self.assertEqual(result["predictions"], {
            "a": dict(labels=["brevity", "reference"], limits=["pilot", "archive"]),
            "b": dict(labels=[], limits=[]),
        })
        self.assertEqual(result["usage"], dict(prompt_tokens=22, completion_tokens=6))
        self.assertEqual(self.conn.close.call_count, 2)
        for record, connection, request in zip([a, b], self.http.call_args_list,
                                               self.conn.request.call_args_list, strict=True):
            self.assertEqual(connection.args[:2], ("127.0.0.1", 8080))
            self.assertEqual(request.args[:2], ("POST", "/v1/chat/completions"))
            payload = json.loads(request.args[2])
            self.assertEqual((payload["temperature"], payload["seed"]), (0, 37))
            message, = payload["messages"]
            sample = message["content"].removeprefix(llm.PROMPT).removesuffix("\nTags:")
            self.assertEqual(json.loads(sample), dict(previous=record["context"], current=record["text"]))

    def test_invalid_port_rejected_before_connecting(self):
        for port in (True, 0, -1, 65536, 80.0, "8080"):
            with self.subTest(port=port), self.assertRaises(ValueError):
                llm.classify("Hi", "", port)
        self.http.assert_not_called()

    def test_both_directions_of_every_tag_map_to_the_expected_axis(self):
        # Each tag is mapped by position in the model schema and scoring vocabulary.
        pairs = (
            ("pilot", "test_first", "run_all"), ("compare", "compare", "skip_comparison"),
            ("preserve", "edit_only_part", "rewrite_all"), ("triage", "list_gaps", "fix_directly"),
            ("precision", "verify_or_cite", "skip_verification"), ("brevity", "brief", "detailed"),
            ("reference", "follow_example", "ignore_example"), ("reuse", "reusable", "one_off"),
            ("handoff", "work_autonomously", "wait_approval"),
            ("tools", "prefer_popular_tools", "ignore_popularity"), ("archive", "save_copies", "do_not_save"),
        )
        for key, positive, contrary in pairs:
            for tag, side in ((positive, "labels"), (contrary, "limits")):
                with self.subTest(tag=tag):
                    self.reply.read.return_value = self.completion(json.dumps([tag]))
                    prediction, _ = llm.classify("Hi", "", 8080)
                    expected = dict(labels=[], limits=[])
                    expected[side].append(key)
                    self.assertEqual(prediction, expected)

    def test_http_failure_closes_connection_without_reading(self):
        self.reply.status = 503
        with self.assertRaisesRegex(ValueError, "503"):
            llm.classify("Hi", "", 8080)
        self.reply.read.assert_not_called()
        self.conn.close.assert_called_once()

    def test_malformed_output_never_becomes_an_empty_prediction(self):
        for content in ("", "[] trailing", "null", '"brief"', "{}", '["unknown"]',
                        '["brief",null]', '[["brief"]]', '["brief","compare","one_off","run_all","save_copies"]'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.reply.read.return_value = self.completion(content)
                llm.classify("Hi", "", 8080)

    def test_invalid_envelope_and_usage(self):
        completion = json.loads(self.completion("[]"))
        for raw in (b"bad", encoded({}), encoded(dict(completion, choices=[])),
                    encoded(dict(completion, choices=[{}])), self.completion(None),
                    encoded(dict(completion, usage={})),
                    encoded(dict(completion, usage=dict(prompt_tokens=-1, completion_tokens=0))),
                    encoded(dict(completion, usage=dict(prompt_tokens=1, completion_tokens=True)))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.reply.read.return_value = raw
                llm.classify("Hi", "", 8080)


class VectorTests(unittest.TestCase):
    def test_binary_words_pairs_and_character_fragments(self):
        expected = {"play", "~pla", "~lay", "猫", "#", "play 猫", "猫 #", "# play"}
        self.assertEqual(vectors.features("ＰＬＡＹ，猫１２３ play"), expected)
        self.assertEqual(vectors.features("play 猫 8 PLAY 猫 5 play"), expected)
        self.assertEqual(vectors.features("...!"), set())

    def test_digest_and_records_match_for_crlf_and_lf(self):
        rows = [dict(row("a", "x", "Compare them, no copies."), case="mixed",
                     labels=["compare"], limits=["archive"]),
                dict(row("b", "y", "几点？"), lang="zh")]
        raw = encoded(*rows)
        for blob in (raw, raw.replace(b"\n", b"\r\n")):
            with patch.object(Path, "read_bytes", return_value=blob):
                expected = (rows, sha256(raw).hexdigest())
                self.assertEqual(data.read("train"), expected)
                self.assertEqual(vectors.training("synthetic"), expected)

    def test_invalid_training_records(self):
        a = row("a", "x", "Which one?")
        for raw in (b"", b"{", encoded(None), encoded({"text": "Hi", "labels": []}),
                    encoded(dict(a, text=None)), encoded(dict(a, text=" \t")),
                    encoded(dict(a, labels=["pilot", "pilot"])),
                    encoded(a, dict(a, labels="pilot")), encoded(dict(a, labels=["missing"])),
                    encoded(dict(a, limits=["missing"])), encoded(dict(a, limits=None))):
            with self.subTest(raw=raw), patch.object(Path, "read_bytes", return_value=raw):
                with self.assertRaises(ValueError):
                    vectors.training("synthetic")


if __name__ == "__main__":
    unittest.main()
