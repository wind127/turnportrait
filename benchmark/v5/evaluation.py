"""One reference annotation per current turn. Keep sessions intact during resampling."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from benchmark.metrics import SIDES, evaluate, paired, score
from benchmark.v4.data import check
from turnportrait.corpus import digest
from turnportrait.generalize import refine
from turnportrait.inference import prepare
from turnportrait.screen import screen

HERE = Path(__file__).resolve().parent
SPLITS = ("dev", "blind", "confirm")


def read(name):
    if name not in SPLITS:
        raise ValueError("Unknown dataset")
    raw = (HERE / f"{name}.jsonl").read_bytes().replace(b"\r\n", b"\n")
    return list(map(json.loads, raw.splitlines())), sha256(raw).hexdigest()


def summarize(groups):
    check(groups)
    seen = set()
    out = {}
    for split, rows in groups.items():
        sessions = defaultdict(list)
        for r in rows:
            normalized = " ".join(unicodedata.normalize("NFKC", r["text"]).casefold().split())
            if normalized in seen:
                raise ValueError("Repeated current turn")
            seen.add(normalized)
            family = sessions[r["family"]]
            if r["context"] != (family[-1]["text"] if family else ""):
                raise ValueError("Broken session history")
            family.append(r)
        if any(len(s) != 5 or len({x["lang"] for x in s}) != 1 for s in sessions.values()):
            raise ValueError("Malformed session")
        out[split] = dict(n=len(rows), sessions=len(sessions), language=Counter(r["lang"] for r in rows),
                          cases=Counter(r["case"] for r in rows),
                          neutral=sum(not r["labels"] and not r["limits"] for r in rows),
                          **{s: Counter(k for r in rows for k in r[s]) for s in SIDES})
    return out


def manifest():
    result = summarize({name: read(name)[0] for name in SPLITS})
    for name in SPLITS:
        result[name]["sha256"] = read(name)[1]
    return result


def turns(rows):
    # Only text and the boundaries/order of sessions enter the classifiers.
    return [dict(ref=digest(r["id"])[:16], session=r["family"], source="jsonl", text=r["text"],
                 time=f"2025-06-01T{i//3600:02d}:{i//60%60:02d}:{i%60:02d}+00:00")
            for i, r in enumerate(rows)]


def check_span(e, h):
    start, i, q, m = (h[k] for k in ("start", "index", "quote", "match"))
    if (not m or start < 0 or i < 0 or q != e["text"][start:start+len(q)] or q[i:i+len(m)] != m
            or h["time"] != e["time"][:10] or any(e[k] != h[k] for k in ("ref", "source", "session"))):
        raise ValueError("Evidence does not refer to the recorded text")


def decisions(events, result):
    by_ref = {e["ref"]: e for e in events}
    latest, before = {}, {}
    for e in events:
        before[e["ref"]] = latest.get(e["session"])
        latest[e["session"]] = e
    out = {e["ref"]: dict(labels=[], limits=[]) for e in events}
    count, previous = 0, 0
    for (side, key), hits in result.hits.items():
        for h in hits:
            ref = h["ref"]
            check_span(by_ref[ref], h)
            if key in out[ref][side]:
                raise ValueError("Repeated prediction")
            out[ref][side].append(key)
            count += 1
            if h.get("method") == "context":
                if not before[ref] or key in ("archive", "handoff"):
                    raise ValueError("Invalid context transfer")
                check_span(before[ref], h["previous"])
                previous += 1
    for item in result.pending:
        check_span(by_ref[item["evidence"]["ref"]], item["evidence"])
    return out, dict(hits=count, previous=previous, pending=len(result.pending))


def run(rows, folder=None):
    events = turns(rows)
    options = (HERE.parent / "v4/train.jsonl", folder) if folder else ()
    old = screen(prepare(events, *options, with_scores=True))
    new = refine(events, old)
    report = {}
    for name, result in (("v04", old), ("v05", new)):
        raw, trace = decisions(events, result)
        predictions = {r["id"]: raw[e["ref"]] for r, e in zip(rows, events, strict=True)}
        report[name] = dict(predictions=predictions, trace=trace)
    return report


def summarize_predictions(rows, predictions):
    for row in predictions.values():
        if not isinstance(row, dict) or set(row) != set(SIDES) or any(
                not isinstance(x, list) or len(set(x)) != len(x) for x in row.values()):
            raise ValueError("Invalid prediction")
    results = evaluate(rows, predictions)
    del results["errors"]
    results["slices"] = {k: {s: v[s]["micro"] for s in SIDES} for k, v in results["slices"].items()}
    for key, part in (
        ("short", [r for r in rows if len(re.sub(r"\s+", "", r["text"])) <= 12]),
        ("followup", [r for r in rows if r["context"]]),
        ("neutral", [r for r in rows if not r["labels"] and not r["limits"]]),
    ):
        if not part:
            continue
        results[key] = {}
        for s in SIDES:
            scores = score({r["id"]: r[s] for r in part}, {r["id"]: predictions[r["id"]][s] for r in part})
            results[key][s] = {k: scores[k] for k in ("n", "micro", "negatives", "false_alarms", "negative_fpr")}
    return results


def metrics(rows, record):
    scores, groups = {}, {r["id"]: r["family"] for r in rows}
    for name in ("v04", "v05"):
        scores[name] = summarize_predictions(rows, record[name]["predictions"])
    scores["paired"] = {s: paired({r["id"]: r[s] for r in rows}, *(
        {i: d[s] for i, d in record[name]["predictions"].items()} for name in ("v04", "v05")), groups=groups)
        for s in SIDES}
    return scores
