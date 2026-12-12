"""Discover recurring vocabulary beyond the built-in categories, without a tokenizer."""

from collections import Counter, defaultdict
from math import log2
import re

from .analysis import window

WORDS = re.compile(r"[a-zA-Z][a-zA-Z0-9+#-]{2,27}|[\u3400-\u9fff]+")
STOP = set("""you your the said that with this from have and for please user link path code private
data need about can are what how using was should these into use all based when not also""".split())
EDGES = set("的我你他她它把将是否对请了在有可为与和而但这那再并能给后时中来去到上下一些还如之都各等按用让吗个很于需")


def phrases(text):
    for m in WORDS.finditer(text):
        value = m.group()
        if value.isascii():
            value = value.lower()
            if value not in STOP and not any(c.isdigit() for c in value):
                yield value
            continue
        for i, char in enumerate(value):
            if char in EDGES:
                continue
            for n in range(2, min(6, len(value) - i) + 1):
                token = value[i:i + n]
                if token[-1] not in EDGES and "的" not in token and token not in {
                    "进行", "可以", "已经", "相关", "要求", "完成", "根据", "直接", "现在",
                    "需要", "所有", "之前", "建议", "目前", "没有", "哪些", "任务", "帮忙",
                    "查看", "什么", "最新", "当前", "结果", "参考",
                }:
                    yield token


def discover(events, limit=8):
    # Count distinct sessions, then re-read candidate contexts for a few excerpts.
    # Cap the contribution of pasted books or oversized requests.
    frequency = Counter()
    sessions = defaultdict(list)
    for e in events:
        sessions[e["session"]].append(e)
    for rows in sessions.values():
        frequency.update({s for e in rows for s in phrases(e["text"][:1200])})
    fragments = {piece for word, n in frequency.items() if len(word) > 2 and n >= 2
                 for piece in (word[1:], word[:-1]) if frequency[piece] == n}
    scores = [(n * (1 + 0.35 * log2(len(s))), s) for s, n in frequency.items() if n >= 2 and s not in fragments]
    selected = []
    for _, word in sorted(scores, reverse=True):
        if any(word in t["name"] or t["name"] in word for t in selected):
            continue
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])" if word.isascii()
                         else re.escape(word), re.I)
        examples = []
        for rows in sessions.values():
            for e in rows:
                hit = pat.search(e["text"][:1200])
                if hit:
                    examples.append(window(e, hit))
                    break
            if len(examples) == 2:
                break
        selected.append(dict(name=word, sessions=frequency[word], examples=examples))
        if len(selected) == limit:
            break
    return selected
