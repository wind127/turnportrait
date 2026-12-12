"""Evaluate the current source tree or a second, trusted checkout."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

from .metrics import SIDES, evaluate, paired, validate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load(split):
    data = (HERE / (split + ".jsonl")).read_bytes().replace(b"\r\n", b"\n")
    digest = sha256(data).hexdigest()
    locked = json.loads((HERE / "splits.json").read_bytes())
    if digest != locked[split]:
        raise ValueError("Dataset hash mismatch for " + split)
    rows = [json.loads(line) for line in data.splitlines()]
    validate(rows)
    return rows, digest


def execute(root, rows, perf):
    # The target receives only synthetic text, with neither the reference labels
    # nor the case types. Both versions use this checkout's scoring code.
    request = json.dumps(dict(texts=[r["text"] for r in rows], perf=perf)).encode()
    proc = subprocess.run([sys.executable, "-I", "-B", str(HERE / "worker.py"), str(root)],
                          input=request, check=True, stdout=subprocess.PIPE, timeout=240)
    result = json.loads(proc.stdout)
    predictions = {r["id"]: p for r, p in zip(rows, result.pop("predictions"), strict=True)}
    result["scores"] = evaluate(rows, predictions)
    return result, predictions


def compare(rows, old, new):
    comparison = {}
    for s in SIDES:
        gold = {r["id"]: r[s] for r in rows}
        comparison[s] = paired(gold, {k: t[s] for k, t in old.items()}, {k: t[s] for k, t in new.items()})
    return comparison


def failures(result, split, reference=None):
    bad = [group + "/" + k for group, checks in result["checks"].items()
           for k, passed in checks.items() if not passed]
    if not result["checks"] or any(not group for group in result["checks"].values()):
        bad.append("empty_checks")
    for probe in [result, *result.get("performance", [])]:
        tr = probe["trace"]
        if not tr["excerpts"] or any(tr[k] != tr["valid_" + k] for k in ("excerpts", "pairs")):
            bad.append("attribution")
    for side, floor in zip(SIDES, (0.80, 0.70)):
        f1 = result["scores"][side]["micro"]["f1"]
        if f1 is None or not math.isfinite(f1) or (split == "dev" and f1 < floor):
            bad.append("minimum/" + side)
        if reference:
            base = reference["scores"][side]["micro"]["f1"]
            if base is None or f1 is None or not (math.isfinite(f1) and math.isfinite(base)) or f1 <= base:
                bad.append("improvement/" + side)
    return bad


def show(split, desc, result):
    print(split, desc, result["version"], "accepted", result["accepted"])
    for side in SIDES:
        metric = result["scores"][side]
        micro = metric["micro"]
        print(" ", side, "P", micro["precision"], "R", micro["recall"], "F1", micro["f1"],
              "macro F1", metric["macro_f1"], "negative FPR", metric["negative_fpr"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m benchmark")
    parser.add_argument("--split", choices=("dev", "holdout", "transfer", "all"), default="dev")
    parser.add_argument("--target", type=Path, default=ROOT, help="Trusted checkout containing turnportrait/")
    parser.add_argument("--against", type=Path, help="Trusted baseline checkout")
    parser.add_argument("--out", type=Path, help="New JSON file for detailed results")
    parser.add_argument("--perf", action="store_true", help="Include timing and size measurements")
    parser.add_argument("--check", action="store_true", help="Exit 1 for failed quality checks")
    args = parser.parse_args(argv)
    if args.out and args.out.exists():
        parser.error("Choose a new output file")
    report = dict(schema=1, splits={})
    failed = False
    datasets = ("dev", "holdout", "transfer") if args.split == "all" else (args.split,)
    seen = []
    for split in datasets:
        rows, digest = load(split)
        seen.extend(rows)
        validate(seen)
        entry = report["splits"][split] = {"digest": digest, "records": len(rows)}
        result, predictions = execute(args.target.resolve(), rows, args.perf)
        entry["candidate"] = result
        show(split, "candidate", result)
        if args.against:
            reference, old = execute(args.against.resolve(), rows, args.perf)
            entry["baseline"] = reference
            show(split, "baseline", reference)
            entry["paired"] = compare(rows, old, predictions)
        bad = entry["failed_checks"] = failures(result, split, entry.get("baseline"))
        if bad:
            failed = True
            print("Unmet checks", ", ".join(bad))
    if args.out:
        with args.out.open("xb") as f:
            f.write((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    return int(failed and args.check)


if __name__ == "__main__":
    sys.exit(main())
