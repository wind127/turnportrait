"""Corpus integrity and a predeclared family sample for costly generative models."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from benchmark.metrics import validate

HERE = Path(__file__).resolve().parent
SPLITS = ("train", "validation", "blind", "challenge")


def sample(rows):
    """One random-looking item per family, chosen without labels or text."""
    best = {}
    for r in rows:
        rank = sha256(("TP4/37/" + r["id"]).encode()).hexdigest()
        if r["family"] not in best or rank < best[r["family"]][0]:
            best[r["family"]] = rank, r
    return [r for rank, r in sorted(best.values())]


def read(split):
    if split not in SPLITS:
        raise ValueError("Unknown split")
    data = (HERE / (split + ".jsonl")).read_bytes().replace(b"\r\n", b"\n")
    return list(map(json.loads, data.splitlines())), sha256(data).hexdigest()


def details(rows):
    return dict(n=len(rows), families=len({r["family"] for r in rows}),
                lang=Counter(r["lang"] for r in rows), cases=Counter(r["case"] for r in rows),
                context=sum(bool(r["context"]) for r in rows),
                labels=Counter(x for r in rows for x in r["labels"]),
                limits=Counter(x for r in rows for x in r["limits"]))


def check(corpora):
    if not corpora:
        raise ValueError("Missing splits")
    families, ids, texts = set(), set(), set()
    for split, rows in corpora.items():
        seen = set()
        if not rows:
            raise ValueError("Empty split")
        for r in rows:
            if not isinstance(r, dict) or not {"context", "family"} <= r.keys():
                raise ValueError("Missing metadata")
            if not isinstance(r["family"], str) or not re.fullmatch(r"[\w-]{1,64}", r["family"]):
                raise ValueError("Invalid family")
            if r["family"] in families or not isinstance(r["context"], str):
                raise ValueError("Shared family or invalid context")
            seen.add(r["family"])
            validate([{k: v for k, v in r.items() if k not in ("context", "family")}])
            norm = tuple(" ".join(unicodedata.normalize("NFKC", r[k]).casefold().split())
                         for k in ("context", "text"))
            if r["id"] in ids or norm in texts:
                raise ValueError(f"Duplicate id or input in {split} at {r['id']}")
            ids.add(r["id"])
            texts.add(norm)
        families.update(seen)


def manifest():
    corpora, report = {}, {}
    for split in SPLITS:
        rows, digest = read(split)
        corpora[split] = rows
        report[split] = dict(sha256=digest, **details(rows), sample=details(sample(rows)))
    check(corpora)
    return report
