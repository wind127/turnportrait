"""Run text-only ablations. The directional labels never enter a test query."""
from hashlib import sha256
from pathlib import Path
import sys
import time

from benchmark.metrics import SIDES
from turnportrait.analysis import legacy
from turnportrait.inference import predict, prepare
from turnportrait.screen import screen
from turnportrait.vectors import AXES, encoder, fit, lexical, semantic, training
from .data import HERE, read, sample
from .llm import infer

FAST = ("v03", "rules", "lexical", "e5", "light", "hybrid", "profile")
GENERATIVE = ("qwen08", "qwen2", "gemma")


def peak_bytes():
    if sys.platform == "win32":
        import ctypes
        buf = (ctypes.c_size_t * 12)()
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), buf, ctypes.sizeof(buf))
        return buf[1] if ok else None
    if sys.platform in ("linux", "darwin"):
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1024 if sys.platform == "linux" else 1)
    return None


def event(r, prior=False):
    return dict(text=r["context" if prior else "text"], ref=("prev/" if prior else "") + r["id"],
                source="jsonl", session=r["id"], time="2025-04-01T00:00:00Z")


def signed_hits(rows, hits):
    out = {r["id"]: dict(labels=[], limits=[]) for r in rows}
    valid, total, prior = 0, 0, 0
    by_id = {r["id"]: r for r in rows}
    for (side, key), entries in hits.items():
        for h in entries:
            if h["ref"] not in out:
                continue  # prior text is context only
            r = by_id[h["ref"]]
            out[h["ref"]][side].append(key)
            chain = [(h, event(r))]
            if "previous" in h:
                chain.append((h["previous"], event(r, True)))
                prior += 1
            for item, src in chain:
                total += 1
                a, i, q, m = (item[k] for k in ("start", "index", "quote", "match"))
                valid += int(a >= 0 and i >= 0 and q == src["text"][a:a+len(q)]
                             and bool(m) and q[i:i+len(m)] == m and src["time"][:10] == item["time"]
                             and all(item[k] == src[k] for k in ("ref", "session", "source")))
    if total != valid or not valid:
        raise ValueError("Broken or empty evidence chain")
    return out, dict(valid=valid, excerpts=total, previous=prior)


def run(route, split, folder=None, port=None):
    rows, digest = read(split)
    if route == "llm":
        result = infer(sample(rows), port)
        result.update(dataset_sha256=digest, prompt_code_sha256=sha256(
            (HERE / "llm.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest())
        return result
    if route not in FAST or route in ("e5", "hybrid", "profile") and not folder:
        raise ValueError("Unknown route or missing --encoder")
    now = time.perf_counter()
    trace = None
    if route == "v03":
        hits = {}
        for rule, pos, neg in legacy([event(r) for r in rows]):
            hits["labels", rule.key], hits["limits", rule.key] = pos, neg
        out, trace = signed_hits(rows, hits)
    elif route in ("rules", "hybrid", "profile"):
        events = []
        for r in rows:
            if r["context"]:
                events.append(event(r, True))
            events.append(event(r))
        opts = (HERE / "train.jsonl", folder) if route != "rules" else ()
        decisions = prepare(events, *opts)
        if route == "profile":
            decisions = screen(decisions)
        out, trace = signed_hits(rows, decisions.hits)
    else:
        from turnportrait.anchors import examples
        train = training(HERE / "train.jsonl")[0]
        n = len(train)
        train += examples()
        docs = [r["text"] for r in train]
        queries = [r["text"] for r in rows]
        if route == "e5":
            gram = semantic(docs, queries, encoder(folder), n)
            values, cuts = fit(train, gram, 0.35), (0.26, 0.30)
        else:
            values, cuts = fit(train, lexical(docs, queries), 0.20), (0.26, 0.34)
        if route == "light":
            calibrated = [[float(x >= 0.34 and x > v[(i+11) % 22]) for i, x in enumerate(v)]
                          for v in values]
            responses = predict([(r["text"], r["context"]) for r in rows], calibrated)
            out = {r["id"]: {s: [k for side, k in hits if side == s] for s in SIDES}
                   for r, hits in zip(rows, responses, strict=True)}
        else:
            out = {r["id"]: {s: [k for (side, k), x in zip(AXES, v, strict=True)
                                  if side == s and x >= threshold]
                              for s, threshold in zip(SIDES, cuts, strict=True)}
                   for r, v in zip(rows, values, strict=True)}
    return dict(predictions=out, seconds=round(time.perf_counter()-now, 4),
                peak_working_set=peak_bytes(), dataset_sha256=digest, trace=trace)
