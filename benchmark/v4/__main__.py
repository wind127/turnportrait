"""Score the published decisions offline, or run a single route on synthetic data."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from benchmark.metrics import KEYS, SIDES, evaluate, paired
from turnportrait.anchors import examples
from .data import HERE, SPLITS, manifest, read, sample
from .routes import FAST, GENERATIVE, run


def verify_data():
    current = manifest()
    if current != json.loads((HERE / "splits.json").read_bytes()):
        raise ValueError("Split manifest changed")
    seen = set()
    for dataset in [examples(), *(read(s)[0] for s in SPLITS)]:
        for r in dataset:
            normalized = re.sub(r"\W+", "", unicodedata.normalize("NFKC", r["text"]).casefold())
            if not normalized or normalized in seen:
                raise ValueError("Duplicate normalized request")
            seen.add(normalized)
    return current


def compact(rows, predictions):
    if set(predictions) != {r["id"] for r in rows}:
        raise ValueError("Predictions must cover exactly the requested subset")
    for p in predictions.values():
        if not isinstance(p, dict) or set(p) != set(SIDES) or any(
                not isinstance(seq, list) or any(k not in KEYS for k in seq)
                or len(seq) != len(set(seq)) for seq in p.values()):
            raise ValueError("Invalid prediction record")
    scores = evaluate(rows, predictions)
    del scores["errors"]
    for has_prior in (True, False):
        sub = [r for r in rows if bool(r["context"]) == has_prior]
        if sub:
            part = evaluate(sub, {r["id"]: predictions[r["id"]] for r in sub})
            scores["slices"]["previous" if has_prior else "standalone"] = {
                s: {k: v for k, v in part[s].items() if k != "by_class"} for s in SIDES}
    return scores


def display(group, name, result):
    m = result["labels"]["micro"]
    print(group, name, result["labels"]["n"], "P", m["precision"], "R", m["recall"],
          "F1", m["f1"], "counter F1", result["limits"]["micro"]["f1"],
          "paraphrase F1", result["slices"]["case/paraphrase"]["labels"]["micro"]["f1"])


def interval(rows, old, new):
    return {s: paired({r["id"]: r[s] for r in rows}, {k: v[s] for k, v in old.items()},
                      {k: v[s] for k, v in new.items()}, {r["id"]: r["family"] for r in rows})
            for s in SIDES}


def replay(folder, check=False):
    summary = {}
    for split in ("validation", "blind", "challenge"):
        full, digest = read(split)
        subset = sample(full)
        results, originals = {}, {}
        routes = ("v03", "rules", "hybrid", "profile") if split == "challenge" else (*FAST, *GENERATIVE)
        for name in routes:
            path = folder / f"{name}-{split}.json"
            raw = path.read_bytes().replace(b"\r\n", b"\n")
            record = json.loads(raw)
            if record["dataset_sha256"] != digest:
                raise ValueError(f"Wrong split for {name}")
            if name in GENERATIVE and record["prompt_code_sha256"] != sha256(
                    (HERE / "llm.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest():
                raise ValueError("Prompt has changed")
            pred = record.pop("predictions")
            originals[name] = pred
            active = subset if name in GENERATIVE else full
            result = compact(active, pred)
            display(split, name, result)
            entry = results[name] = dict(sha256=sha256(raw).hexdigest(), run=record)
            if name in FAST:
                entry["full"] = result
                entry["sample"] = compact(subset, {r["id"]: pred[r["id"]] for r in subset})
            else:
                entry["sample"] = result
            if check and name in ("v03", "rules"):
                actual = run(name, split)
                if pred != actual["predictions"] or record["trace"] != actual["trace"]:
                    raise ValueError("Rule replay failed")
            if name in ("hybrid", "profile"):
                tr = record["trace"]
                if not tr["excerpts"] or tr["valid"] != tr["excerpts"]:
                    raise ValueError("Invalid hybrid evidence")
        summary[split] = dict(routes=results, intervals={
            tag: interval(full, originals[tag], originals["hybrid"]) for tag in ("v03", "rules", "light") if tag in originals},
                              profile_vs_raw=interval(full, originals["hybrid"], originals["profile"]))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", choices=(*FAST, "llm"))
    parser.add_argument("--split", choices=("validation", "blind", "challenge"), default="validation")
    parser.add_argument("--encoder", type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true", help="Reproduce recorded scores and both rule runs")
    args = parser.parse_args(argv)
    if args.out and args.out.exists():
        parser.error("Choose a new output file")
    if args.check and args.route:
        parser.error("Use --check without --route")
    verify_data()
    if args.route:
        data = run(args.route, args.split, args.encoder, args.port)
        rows = read(args.split)[0]
        if args.route == "llm":
            rows = sample(rows)
        display(args.split, args.route, compact(rows, data["predictions"]))
    else:
        data = replay(HERE / "predictions", args.check)
        if args.check and data != json.loads((HERE / "results.json").read_bytes()):
            raise ValueError("Score replay does not match the published result")
    if args.out:
        with args.out.open("xb") as f:
            f.write((json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode())


if __name__ == "__main__":
    main()
