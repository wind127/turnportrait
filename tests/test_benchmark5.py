"""Offline harness tests use five development turns and a stand-in hybrid record."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import unittest
from unittest.mock import patch

from benchmark.v5 import __main__ as cli
from benchmark.v5.evaluation import read, run, summarize


class SessionBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read("dev")[0][:5]
        cls.splits = summarize({"dev": cls.rows})
        cls.splits["dev"]["sha256"] = "fixture"
        cls.rules = run(cls.rows)
        with patch.object(cli, "run", return_value=cls.rules):
            cls.record = cli.evaluate_split(cls.rows, encoder="local")

    def test_replay_without_model(self):
        with patch.object(cli, "run", wraps=run) as predict:
            self.assertEqual(cli.evaluate_split(self.rows, saved=self.record), self.record)
            predict.assert_called_once_with(self.rows)
        self.assertEqual(self.record["rules"]["scores"]["paired"]["labels"]["units"], 1)

    def test_trace_bounds_and_coverage(self):
        for field, number in (("hits", 900), ("pending", -1), ("previous", True), ("previous", 99)):
            with self.subTest(field=field, number=number), self.assertRaises(ValueError):
                data = deepcopy(self.rules)
                data["v05"]["trace"][field] = number
                cli._validate(self.rows, data)
        for bad in (["imaginary"], ["pilot", "pilot"], [[]], False, "pilot"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                data = deepcopy(self.rules)
                data["v04"]["predictions"][self.rows[0]["id"]]["labels"] = bad
                cli._validate(self.rows, data)
        data = deepcopy(self.rules)
        data["v05"]["predictions"].pop(self.rows[0]["id"])
        with self.assertRaises(ValueError):
            cli._validate(self.rows, data)

    def test_rescore_both_versions(self):
        for mode in ("rules", "hybrid"):
            for version in cli.VERSIONS:
                with self.subTest(mode=mode, version=version), self.assertRaises(ValueError):
                    saved = deepcopy(self.record)
                    saved[mode]["scores"][version]["labels"]["micro"]["f1"] = -1
                    cli.evaluate_split(self.rows, saved=saved)
        saved = deepcopy(self.record)
        saved["hybrid"]["record"]["v04"]["extra"] = {}
        with self.assertRaises(ValueError):
            cli.evaluate_split(self.rows, saved=saved)

    def replay(self, data, manifest):
        files = {"splits.json": manifest, "results.json": data}
        with patch.object(cli, "check_first"), patch.object(cli, "SPLITS", ("dev",)), \
                patch.object(cli, "manifest", return_value=self.splits), \
                patch.object(cli, "_load", side_effect=files.__getitem__), redirect_stdout(StringIO()), \
                patch.object(cli, "read", return_value=(self.rows, "fixture")), \
                patch.object(cli.simulation, "run", return_value={"ok": True}):
            return cli.benchmark()

    def test_initial_experiment_cannot_be_silently_replaced(self):
        with patch.object(cli, "_load", return_value={}), self.assertRaises(ValueError):
            cli.check_first({})

    def test_manifest_schema_simulation(self):
        data = dict(schema=1, splits=self.splits, results={"dev": self.record}, simulation={"ok": True})
        self.assertEqual(self.replay(data, self.splits), data)
        with self.assertRaises(ValueError):
            self.replay(data, {})
        for corrupt in (dict(schema=True), dict(extra=3), dict(simulation={"ok": 1}), dict(splits={})):
            with self.subTest(corrupt=corrupt), self.assertRaises(ValueError):
                self.replay(dict(data, **corrupt), self.splits)
        with self.assertRaises(ValueError):
            json.loads('{"v04":1,"v04":2}', object_pairs_hook=cli._unique)

    def test_reject_incomplete_modes_and_existing_file(self):
        with patch.object(cli, "benchmark") as launch, redirect_stderr(StringIO()):
            for args in ([], ["--check", "--encoder", "."], ["--check", "--out", "new"],
                         ["--encoder", "."], ["--encoder", ".", "--out", __file__]):
                with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                    cli.main(args)
                self.assertEqual(error.exception.code, 2)
            launch.assert_not_called()
