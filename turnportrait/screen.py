"""Separate uncertain semantic suggestions from profile counts and exports."""
from dataclasses import dataclass
import re

from .analysis import SIGNALS
from .inference import Decisions, prepare

_COMMUNITY = re.compile(
    r"维护|活跃|热门|星标|热度|人气|用户|口碑|社区|更新|流行|下载|多少人|大家都|"
    r"\b(?:stars?|updates?|users?|downloads?|popular|community|maint\w*|mainstream|active|widely)\b", re.I)
_MASK = re.compile(r"\[(?:LINK|CODE|PATH|PRIVATE)\]")


@dataclass
class ProfileDecisions(Decisions):
    pending: list


def reason(axis, h):
    if h["method"] != "vector":
        return ""
    text = h["quote"]
    if axis[1] == "handoff":
        return "仅凭语义相似，不能确认推进或暂停要求"
    if _MASK.search(text):
        return "遮盖后缺少部分原文"
    if len(re.sub(r"[\W_]", "", text)) < 8:
        return "短句缺少足够信息"
    if axis[1] == "tools" and not _COMMUNITY.search(text):
        return "未找到对热度或维护状况的明确要求"
    return ""


def screen(decisions):
    """Keep an independent ledger. Never mutate the underlying experiment."""
    kept, pending = {}, []
    titles = {r.key: r.title for r in SIGNALS}
    for axis, hits in decisions.hits.items():
        kept[axis] = []
        for hit in hits:
            why = reason(axis, hit)
            if why:
                side, key = axis
                pending.append(dict(key=key, title=titles[key], side=side, why=why, evidence=hit))
            else:
                kept[axis].append(hit)
    return ProfileDecisions(decisions.engine, decisions.training_sha256, kept, pending)


def profile(events, examples=None, encoder=None, feedback=None):
    from .feedback import personalize
    from .generalize import refine
    result = refine(events, screen(prepare(events, examples, encoder, with_scores=True)))
    return personalize(events, result, feedback) if feedback is not None else result
