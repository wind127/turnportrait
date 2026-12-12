import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from turnportrait.__main__ import main
from turnportrait.corpus import collect
from turnportrait.phrases import discover


class CLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_default_offline_build_and_replay(self):
        sample = Path(__file__).resolve().parents[1] / "examples" / "orchard.jsonl"
        target = self.root / "profile"
        args = ["--source", f"jsonl={sample}", "--out", str(target)]
        with patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["build", *args]), 0)
            self.assertEqual(main(["verify", *args]), 0)
            self.assertEqual(main(["build", *args]), 1)
            self.assertEqual(main(["verify", *args, "--utc-offset", "1"]), 1)
        report = json.loads((target / "portrait.json").read_bytes())
        self.assertEqual(len(report["cards"][0]["limits"]), 1)
        self.assertFalse(report["audit"]["reviewed"])

    def test_bad_lines_require_opt_in(self):
        data = self.root / "rows.jsonl"
        data.write_bytes(b'bad\n{"text":"Compare apples","time":0}\n')
        args = ["build", "--source", f"jsonl={data}", "--out", str(self.root / "a")]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 1)
            self.assertEqual(main([*args, "--allow-partial"]), 0)

    def test_equal_file_names_do_not_merge_nested_chats(self):
        for name in ("east", "west"):
            folder = self.root / name
            folder.mkdir()
            (folder / "chat.jsonl").write_bytes(b'{"text":"Rain forecast","time":0}\n')
        events, _ = collect([("jsonl", self.root)])
        self.assertEqual(len({r["session"] for r in events}), 2)
        terms = discover(events)
        self.assertEqual(terms[0]["sessions"], 2)
        self.assertEqual(len(terms[0]["examples"]), 2)
