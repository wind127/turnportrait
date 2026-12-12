"""Joint prediction and evidence attribution for a single, ordered collection."""
from dataclasses import dataclass
import re

from .analysis import INDIRECT, SIGNALS, window
from .language import mask
from .vectors import AXES, scores, training

# Only a specific back-reference can propagate a prior request. In particular,
# a bare yes, thanks or continue does not transfer any earlier authorization.
_ECHO = re.compile(
    r"^(?:(?:这次|下一个|下一份|这份|这个|这里|第二份|其余|其他).{0,8})?(?:也|都|还|请|就)?"
    r"(?:照旧|同上|按(?:照)?(?:上次|上一[条份版个]|刚才|之前|前面)(?:的)?(?:要求|方式|标准|做法|那样|规则)|"
    r"跟(?:刚才|上次|之前)一样)|"
    r"^(?:(?:please|use|apply|do|follow|keep|the|exact|this|one|too|also) ){0,5}"
    r"(?:same (?:exercise|as (?:before|above|last time)|approach|requirements?|instructions?|constraints?|rules?|method)|"
    r"as (?:before|above)|ditto)\b", re.I)
_CANCEL = re.compile(r"取消|不再|除外|例外|但是|不过|换个|(?:但|别|不|无需|无须|并非)|\b(?:except|but|instead|unlike|not|no|ignore)\b", re.I)


@dataclass
class Decisions:
    engine: str
    training_sha256: str | None
    hits: dict


def combine(text, local, values=None):
    """Keep literal evidence; permit semantic additions only for short unquoted requests."""
    result = {a: (m, "rule") for a, m in local.items()}
    if values is None or len(text) > 180 or INDIRECT.search(text) or mask(text) != text:
        return result
    if re.search(r"已经.{0,6}(?:过了|好了|做完|存好|结束)|\b(?:already|finished|was completed)\b", text, re.I):
        return result
    matched = {k for _, k in local}
    scores_by_axis = dict(zip(AXES, values, strict=True))
    for (side, key), value in zip(AXES, values, strict=True):
        if key in matched:
            continue
        other = "limits" if side == "labels" else "labels"
        if value >= (0.34 if side == "labels" else 0.36) and value > scores_by_axis[other, key]:
            # Whole-turn support: a classifier does not justify a token-level explanation.
            result[side, key] = (re.fullmatch(r".+", text, re.S), "vector")
    return result


def predict(rows, values=None, use_context=True):
    """Receive only (text, previous user text) pairs. No labels or split metadata."""
    from .extended import detect
    if values is None:
        values = [None] * len(rows)
    for (text, previous), vector in zip(rows, values, strict=True):
        result = combine(text, detect(text), vector)
        if (use_context and previous and len(text) <= 100 and mask(text) == text and _ECHO.search(text)
                and not _CANCEL.search(text) and not INDIRECT.search(text)):
            taken = {k for _, k in result}
            for axis, m in detect(previous).items():
                # Never infer permission to act, save, or wait from a past turn.
                if axis[1] not in taken | {"handoff", "archive"}:
                    result[axis] = (m, "context")
        yield result


def prepare(events, examples=None, encoder=None, *, with_scores=False):
    if (encoder is None) != (examples is None):
        raise ValueError("Use --train and --encoder together")
    previous, rows, last = [], [], {}
    for e in events:
        prior = last.get(e["session"])
        rows.append((e["text"], prior["text"] if prior else ""))
        previous.append(prior)
        last[e["session"]] = e
    model_hash, values = None, None
    if encoder is not None:
        train, model_hash = training(examples)
        values = scores(train, [t for t, _ in rows], encoder)
    hits = {a: [] for a in AXES}
    for i, (e, prior, decision) in enumerate(zip(events, previous, predict(rows, values), strict=True)):
        for axis, (match, method) in decision.items():
            if method == "context":
                item = window(e, _ECHO.search(e["text"]))
                item["previous"] = window(prior, match)
            else:
                item = window(e, match)
            if with_scores and method == "vector":
                item["strength"] = float(values[i][AXES.index(axis)])
            item["method"] = method
            hits[axis].append(item)
    return Decisions("hybrid" if encoder else "rules", model_hash, hits)


def cards(decisions):
    for r in SIGNALS:
        positive = decisions.hits["labels", r.key]
        if positive:
            yield r, [h.copy() for h in positive], decisions.hits["limits", r.key]
