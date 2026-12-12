"""Run both versions with a local encoder, or verify the published scores offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from benchmark.metrics import KEYS, SIDES
from . import simulation
from .evaluation import HERE, SPLITS, manifest, metrics, read, run

VERSIONS = ("v04", "v05")


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Repeated JSON key")
    return data


def _load(name):
    return json.loads((HERE / name).read_bytes(), object_pairs_hook=_unique)


def _encode(data):
    # Preserve the distinction between integer counts, booleans and fractions.
    return (json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def _fields(obj, expected):
    if not isinstance(obj, dict) or obj.keys() != set(expected):
        raise ValueError("Missing or unexpected fields in benchmark result")


def _validate(rows, record):
    _fields(record, VERSIONS)
    for run_data in record.values():
        _fields(run_data, ("predictions", "trace"))
        predictions, trace = run_data["predictions"], run_data["trace"]
        _fields(trace, ("hits", "previous", "pending"))
        _fields(predictions, (r["id"] for r in rows))
        hits = possible_previous = 0
        for r in rows:
            prediction = predictions[r["id"]]
            _fields(prediction, SIDES)
            for values in prediction.values():
                if (not isinstance(values, list) or any(k not in KEYS for k in values)
                        or len(set(values)) != len(values)):
                    raise ValueError("Invalid benchmark prediction")
                hits += len(values)
                if r["context"]:
                    possible_previous += sum(k not in ("archive", "handoff") for k in values)
        if (any(type(n) is not int or n < 0 for n in trace.values())
                or hits != trace["hits"] or trace["previous"] > possible_previous
                or hits + trace["pending"] > len(rows) * len(SIDES) * len(KEYS)):
            raise ValueError("Inconsistent trace counts")


def evaluate_split(rows, encoder=None, saved=None):
    """Replay rules and recompute all scores. Only full runs require model files."""
    if saved is not None:
        _fields(saved, ("rules", "hybrid"))
        _fields(saved["hybrid"], ("record", "scores"))
    elif encoder is None:
        raise ValueError("Supply an encoder or a recorded hybrid run")
    result = {}
    for mode in ("rules", "hybrid"):
        if mode == "rules":
            record = run(rows)
        elif saved is None:
            record = run(rows, encoder)
        else:
            record = saved[mode]["record"]
        _validate(rows, record)
        scores = metrics(rows, record)
        result[mode] = dict(record=record, scores=scores)
        if saved is not None and _encode(saved[mode]) != _encode(result[mode]):
            raise ValueError(f"Published {mode} results do not match replay")
    return result


def check_first(splits):
    """Keep the initial trial independently scorable, even after model selection."""
    data = _load("first.json")
    if sha256(_encode(data)).hexdigest() != "5f50a26010cc87298e084289c844a5ef85b402debc71f6b89ef0e0afc0156682":
        raise ValueError("First trial changed")
    for name in ("dev", "blind"):
        if splits[name] != data["splits"][name]:
            raise ValueError("First trial used a different split")
        rows, _ = read(name)
        for trial in data["results"][name].values():
            _validate(rows, trial["record"])
            if _encode(metrics(rows, trial["record"])) != _encode(trial["scores"]):
                raise ValueError("First trial scores differ")


def benchmark(encoder=None):
    splits = manifest()
    if _encode(splits) != _encode(_load("splits.json")):
        raise ValueError("Split manifest mismatch")
    check_first(splits)
    saved = _load("results.json") if encoder is None else None
    if encoder is None:
        _fields(saved, ("schema", "splits", "results", "simulation"))
        _fields(saved["results"], SPLITS)
    results = {}
    for name in SPLITS:
        rows, digest = read(name)
        if digest != splits[name]["sha256"]:
            raise ValueError("Split changed during evaluation")
        previous = saved["results"][name] if saved is not None else None
        results[name] = evaluate_split(rows, encoder, previous)
        for mode, result in results[name].items():
            for version in VERSIONS:
                scores = result["scores"][version]
                print(name, mode, version, "F1", scores["labels"]["micro"]["f1"],
                      "counter F1", scores["limits"]["micro"]["f1"], "exact", scores["exact_both"])
    data = dict(schema=1, splits=splits, results=results, simulation=simulation.run())
    if saved is not None and _encode(data) != _encode(saved):
        raise ValueError("Published benchmark differs from offline replay")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true", help="Replay rules, hybrid scores and feedback offline")
    modes.add_argument("--encoder", type=Path, help="Local encoder directory for a full rerun")
    parser.add_argument("--out", type=Path, help="New JSON file for the full rerun")
    args = parser.parse_args(argv)
    if args.check and args.out or not args.check and not args.out:
        parser.error("Use --check alone or supply both --encoder and --out")
    if args.out and args.out.exists():
        parser.error("Choose a new output file")
    try:
        result = benchmark(args.encoder)
        if args.out:
            with args.out.open("xb") as stream:
                stream.write(_encode(result))
        else:
            print("Offline replay verified")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
