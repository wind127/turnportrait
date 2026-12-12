"""Multi-label scoring with explicit denominator handling. No project imports."""
from collections import defaultdict
import random
import re
import unicodedata


KEYS = tuple("pilot compare preserve triage precision brevity reference reuse handoff tools archive".split())
SIDES = ("labels", "limits")
CASES = {"direct", "paraphrase", "negative", "mixed", "quoted", "counter"}


def validate(rows):
    if not rows:
        raise ValueError("Empty dataset")
    ids, texts = set(), set()
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict) or set(r) != {"id", "text", "lang", "case", *SIDES}:
            raise ValueError(f"Invalid record at row {i}")
        if not isinstance(r["id"], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", r["id"]):
            raise ValueError(f"Invalid id at row {i}")
        if not isinstance(r["case"], str) or r["case"] not in CASES or r["lang"] not in ("zh", "en") or not isinstance(r["text"], str):
            raise ValueError(f"Invalid metadata at row {i}")
        norm = " ".join(unicodedata.normalize("NFKC", r["text"]).casefold().split())
        if r["id"] in ids or not norm or norm in texts:
            raise ValueError(f"Duplicate id, empty or duplicate text at row {i}")
        for side in SIDES:
            v = r[side]
            if not isinstance(v, list) or any(x not in KEYS for x in v) or len(set(v)) != len(v):
                raise ValueError(f"Invalid {side} at row {i}")
        ids.add(r["id"])
        texts.add(norm)


def divide(x, y):
    return round(x / y, 6) if y else None


def summary(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn, precision=divide(tp, tp+fp),
                recall=divide(tp, tp+fn), f1=divide(2*tp, 2*tp+fp+fn))


def counts(gold, pred):
    return len(gold & pred), len(pred - gold), len(gold - pred)


def score(gold, pred):
    if not gold or gold.keys() != pred.keys():
        raise ValueError("Missing, extra or empty prediction rows")
    pairs = [(set(gold[k]), set(pred[k])) for k in gold]
    if any(not (a | b).issubset(KEYS) for a, b in pairs):
        raise ValueError("Unknown class")
    micro = summary(*map(sum, zip(*(counts(a, b) for a, b in pairs))))
    classes = {}
    for key in KEYS:
        classes[key] = summary(
            sum(key in a and key in b for a, b in pairs),
            sum(key not in a and key in b for a, b in pairs),
            sum(key in a and key not in b for a, b in pairs))
    active = [s["f1"] for s in classes.values() if s["f1"] is not None]
    empty = [b for a, b in pairs if not a]
    return dict(n=len(gold), micro=micro, macro_f1=divide(sum(active), len(active)),
                macro_classes=len(active), exact=divide(sum(a == b for a, b in pairs), len(pairs)),
                negatives=len(empty), false_alarms=sum(bool(b) for b in empty),
                negative_fpr=divide(sum(bool(b) for b in empty), len(empty)), by_class=classes)


def evaluate(rows, predictions):
    gold = {s: {r["id"]: r[s] for r in rows} for s in SIDES}
    pred = {s: {k: v[s] for k, v in predictions.items()} for s in SIDES}
    metrics = {s: score(gold[s], pred[s]) for s in SIDES}
    errors, slices = [], defaultdict(list)
    for r in rows:
        idx = r["id"]
        slices["lang/" + r["lang"]].append(idx)
        slices["case/" + r["case"]].append(idx)
        for s in SIDES:
            a, b = set(gold[s][idx]), set(pred[s][idx])
            if a != b:
                errors.append(dict(id=idx, side=s, missed=sorted(a-b), extra=sorted(b-a)))
    cut = {}
    for key, ids in sorted(slices.items()):
        cut[key] = {}
        for s in SIDES:
            part = score({i: gold[s][i] for i in ids}, {i: pred[s][i] for i in ids})
            del part["by_class"]
            cut[key][s] = part
    return dict(**metrics, slices=cut, errors=errors,
                exact_both=divide(len(rows) - len({r["id"] for r in errors}), len(rows)))


def paired(gold, before, after, groups=None, draws=2000, seed=109):
    """Resample paired units (or whole sessions), never individual labels."""
    if not gold or gold.keys() != before.keys() or gold.keys() != after.keys():
        raise ValueError("Unpaired inputs")
    if groups is not None and groups.keys() != gold.keys():
        raise ValueError("Unpaired group identifiers")
    if any(not set(labels).issubset(KEYS) for data in (gold, before, after) for labels in data.values()):
        raise ValueError("Unknown class")
    units = defaultdict(lambda: [0] * 6)
    for k, value in gold.items():
        a = set(value)
        block = units[groups[k] if groups is not None else k]
        for i, n in enumerate(counts(a, set(before[k])) + counts(a, set(after[k]))):
            block[i] += n
    blocks = list(units.values())
    rng = random.Random(seed)
    samples = []

    def f1(t, p, n):
        return 2*t / (2*t+p+n) if t+p+n else None

    for _ in range(draws):
        t, p, n, t2, p2, n2 = map(sum, zip(*rng.choices(blocks, k=len(blocks))))
        a, b = f1(t, p, n), f1(t2, p2, n2)
        if a is not None and b is not None:
            samples.append(b - a)
    samples.sort()
    bounds = [round(samples[int(q * (len(samples)-1))], 6) for q in (0.025, 0.975)] if samples else None
    return dict(units=len(blocks), seed=seed, draws=draws, valid=len(samples), delta_f1_95=bounds)
