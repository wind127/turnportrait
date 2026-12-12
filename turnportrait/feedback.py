"""Explicit offline feedback. No model weights, files or global state are modified."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
import json
from pathlib import Path
import re
import unicodedata

from .analysis import INDIRECT, SIGNALS, window
from .corpus import digest
from .language import mask
from .screen import ProfileDecisions

KEYS = {r.key for r in SIGNALS}
PRIVATE_ACTIONS = {"handoff", "archive"}
MAX_BYTES = 8 * 1024 * 1024
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]")
_UNSAFE = re.compile(
    r"[\[\]“”‘’<>`\"?？「」《》]|不|没|勿|别|禁止|仅|只|无|免|跳过|暂停|停止|取消|除外|"
    r"\b(?:no|not|never|skip|without|except|avoid|only|stop|ignore|instead|unless|cancel|"
    r"don't|don’t|can't|cannot|won't|isn't|nope|rather than)\b", re.I)
_PREFIX = re.compile(r"^(?:请(?:你)?|麻烦(?:你)?|烦请|please\b|could you(?: please)?\b|can you(?: please)?\b)[,，\s]*", re.I)


def axes():
    return [dict(key=r.key, title=r.title, scope=r.scope, advice=r.advice, boundary=r.boundary,
                 basis=digest(r.key, r.title, r.scope, r.advice, r.boundary)) for r in SIGNALS]


def fingerprint(e):
    return digest(e["source"], e["session"], e["ref"], e["time"], e["text"])


def empty():
    return dict(schema=1, cards=[], marks=[])


def _check(ok):
    if not ok:
        raise ValueError("Invalid or duplicate feedback entry. Check the schema and field types.")


def validate(payload):
    _check(isinstance(payload, dict) and set(payload) == {"schema", "cards", "marks"})
    _check(type(payload["schema"]) is int and payload["schema"] == 1)
    _check(isinstance(payload["cards"], list) and isinstance(payload["marks"], list))
    _check(len(payload["cards"]) <= len(KEYS) and len(payload["marks"]) <= 20000)
    seen = set()
    for kind, rows in (("cards", payload["cards"]), ("marks", payload["marks"])):
        for item in rows:
            fields = ({"key", "basis", "decision", "advice"} if kind == "cards" else
                      {"key", "ref", "digest", "value", "learn"})
            _check(isinstance(item, dict) and set(item) == fields)
            _check(all(isinstance(item[k], str) for k in fields - {"learn"}))
            key = item["key"]
            token = (item.get("ref"), key)
            _check(key in KEYS and token not in seen)
            seen.add(token)
            if kind == "cards":
                _check(re.fullmatch("[0-9a-f]{64}", item["basis"]))
                _check(item["decision"] in ("keep", "skip", "edit"))
                advice = item["advice"]
                if item["decision"] == "edit":
                    _check(advice.strip() and len(advice) <= 240 and not _CONTROL.search(advice))
                else:
                    _check(advice == "")
            else:
                _check(re.fullmatch("[0-9a-f]{16}", item["ref"]))
                _check(re.fullmatch("[0-9a-f]{64}", item["digest"]))
                _check(item["value"] in ("labels", "limits", "neither"))
                _check(type(item["learn"]) is bool and not (item["learn"] and key in PRIVATE_ACTIONS))
    return payload


def _unique(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs))
    return result


def load(path):
    if path is None:
        return empty()
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("Expected a feedback JSON file up to 8 MiB")
    try:
        return validate(json.loads(path.read_bytes(), object_pairs_hook=_unique))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Malformed feedback JSON") from exc


def phrase(text):
    """Keep numbers, word boundaries, signs and internal punctuation significant."""
    if len(text) > 160 or INDIRECT.search(text) or mask(text) != text or _UNSAFE.search(text):
        return ""
    value = " ".join(unicodedata.normalize("NFKC", text).lower().split())
    value = _PREFIX.sub("", value).rstrip("!。. ")
    if _UNSAFE.search(value) or len(re.sub(r"[\W_]", "", value)) < 6:
        return ""
    return value


_VARIABLE = re.compile(
    r"[零〇一二两三四五六七八九十百千万亿几多少怎哪啥谁何为吗么能应需想可要改换删别没未勿不要]|"
    r"^(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|zero|(?:thir|four|fif|six|seven|eigh|nine)teen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|"
    r"first|second|third|last|once|twice|why|how|who|what|which|where|when|can|could|will|would|"
    r"may|might|must|should|do|did|does|is|are|if|but|avoid|always|any|all|more|less|fewer|"
    r"add|delete|change|remove|include|exclude|save|omit|keep|start|end|never|none|other)$")


def slots(text):
    """A single variable word, bounded on both sides by substantial fixed text."""
    for match in re.finditer(r"\b[a-z]{2,16}\b|(?=[\u3400-\u9fff])", text):
        i = match.start()
        if i < 5:
            continue
        if match.group():
            ends = [match.end()]
        else:
            ends = [i+n for n in range(1, 6)
                    if re.fullmatch(r"[\u3400-\u9fff]{%s}" % n, text[i:i+n])]
        for j in ends:
            if _VARIABLE.search(text[i:j]):
                continue
            if len(text)-j >= 5 and len(re.sub(r"[\W_]", "", text[:i]+text[j:])) >= 14:
                yield (text[:i], text[j:]), text[i:j]


class Memory:
    """Learned only from explicitly shared earlier labels in the current input."""
    def __init__(self):
        self.exact = defaultdict(list)
        self.patterns = defaultdict(list)

    def teach(self, e, mark, text):
        example = (mark["key"], mark["value"], e["session"], e["ref"])
        self.exact[e["source"], text].append(example)
        for pair, word in slots(text):
            self.patterns[e["source"], pair].append((*example, word))

    def suggest(self, e, text):
        votes = defaultdict(lambda: defaultdict(set))
        for k, value, _, ref in self.exact.get((e["source"], text), []):
            votes[k][value].add(ref)
        if self.patterns:
            for pair, _ in slots(text):
                matches = self.patterns.get((e["source"], pair), [])
                if len(matches) < 2:
                    continue
                groups = defaultdict(list)
                for k, value, session, ref, word in matches:
                    groups[k].append((value, session, ref, word))
                for k, rows in groups.items():
                    if len({r[1] for r in rows}) < 2 or len({r[3] for r in rows}) < 2:
                        continue
                    for value, _, ref, _ in rows:
                        votes[k][value].add(ref)
        return votes


@dataclass
class Personalized(ProfileDecisions):
    ledger: dict
    info: dict
    changes: list


def personalize(events, base, ledger):
    """Apply direct edits before considering transfer. Ties in time cannot teach one another."""
    validate(ledger)
    lookup = {e["ref"]: e for e in events}
    direct = defaultdict(dict)
    info = dict(applied=0, learned=0, stale=0, conflicts=0)
    stale = set()
    for item in ledger["marks"]:
        e = lookup.get(item["ref"])
        if not e or fingerprint(e) != item["digest"]:
            info["stale"] += 1
            stale.add((item["ref"], item["key"]))
        else:
            direct[e["ref"]][item["key"]] = item
    hits = {axis: {h["ref"]: h for h in group} for axis, group in base.hits.items()}
    memory, changes, touched = Memory(), [], set()
    for _, simultaneous in groupby(events, key=lambda e: e["time"]):
        lessons = []
        for e in simultaneous:
            ref = e["ref"]
            current = direct.get(ref, {})
            text = phrase(e["text"]) if e["source"] != "other" and (current or memory.exact) else ""
            overrides = {}
            if text and memory.exact:
                for key, votes in memory.suggest(e, text).items():
                    if key in current or (ref, key) in stale:
                        continue
                    if len(votes) != 1:
                        info["conflicts"] += 1
                        continue
                    value, origins = next(iter(votes.items()))
                    # An explicit correction of the *same* wording may overturn a
                    # detector. A substituted word can itself change the intent.
                    exact = any(k == key for k, *_ in memory.exact.get((e["source"], text), ()))
                    opposite = "limits" if value == "labels" else "labels"
                    if not exact and value != "neither" and ref in hits[opposite, key]:
                        info["conflicts"] += 1
                        continue
                    overrides[key] = (value, sorted(origins))
            for key, item in current.items():
                overrides[key] = (item["value"], [])
                if item["learn"] and text:
                    lessons.append((e, item, text))
            for key, (value, origins) in sorted(overrides.items()):
                before = [s for s in ("labels", "limits") if hits[s, key].pop(ref, None)]
                if value != "neither":
                    h = window(e, re.match(r".{1,100}", e["text"], re.S))
                    h.update(method="learned" if origins else "feedback", learned_from=origins)
                    hits[value, key][ref] = h
                touched.add((ref, key))
                info["learned" if origins else "applied"] += 1
                changes.append(dict(ref=ref, key=key, before=before, value=value, learned_from=origins))
        for lesson in lessons:
            memory.teach(*lesson)
    # An echo has no independent evidence if the earlier match was removed.
    kept = {}
    for axis, group in hits.items():
        items = []
        for e in events:
            h = group.get(e["ref"])
            if h and (h["method"] != "context" or h["previous"]["ref"] in group):
                items.append(h)
        kept[axis] = items
    waiting = [x for x in base.pending if (x["evidence"]["ref"], x["key"]) not in touched]
    return Personalized(base.engine, base.training_sha256, kept, waiting, ledger, info, changes)


def attach(report, events, decisions):
    """Make the saved report self-contained, including requests with no prediction."""
    ledger = getattr(decisions, "ledger", empty())
    info = dict(getattr(decisions, "info", dict(applied=0, learned=0, stale=0, conflicts=0)))
    choices = {x["key"]: x for x in ledger["cards"]}
    catalog = axes()
    basis = {x["key"]: x["basis"] for x in catalog}
    for card in report["cards"]:
        key = card["key"]
        decision = choices.get(key)
        if decision and decision["basis"] == basis[key]:
            info["applied"] += 1
            card["decision"] = decision["decision"]
            card["edited"] = decision["advice"]
            del choices[key]
    info["stale"] += len(choices)
    requests = {e["ref"]: dict(ref=e["ref"], source=e["source"], time=e["time"][:10],
                               text=e["text"][:500]+("…" if len(e["text"]) > 500 else ""),
                               digest=fingerprint(e), labels=[], limits=[]) for e in events}
    for (side, key), group in decisions.hits.items():
        for h in group:
            requests[h["ref"]][side].append(key)
    report.update(schema=4, feedback=ledger, feedback_info=info, axes=catalog,
                  requests=list(requests.values()), changes=getattr(decisions, "changes", []))
