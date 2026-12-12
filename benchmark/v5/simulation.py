"""A deterministic synthetic exercise of explicit, source-local feedback.

The glossary below defines the intentions of a fictitious bilingual user.
Each entry teaches two examples. Later sessions test normalized repeats, unseen
slot values, looser paraphrases and distractors. The families were written for
these mechanisms. Their frequencies and scores do not estimate user traffic.

Gold is exhaustive at the turn level. Each turn calls for one signed axis or
none. Score all emitted (ref, side, key) triples, including off-axis errors.
Only the event dictionaries and historical marks are given to profile().
"""

from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from turnportrait.feedback import empty, fingerprint
from turnportrait.screen import profile


# In this user's shorthand, e.g. a "teaspoon" is a small pilot, a "banquet"
# calls for detail. A typeface, paint colour or label name conveys no request
# on the axis whose keyword it happens to contain.
# Columns: axis, meaning, teaching template, fresh wording, ambiguous fragment.
EN = (
    ("pilot", "labels", "Give the {} rollout a teaspoon first",
     "A teaspoon before we pour the next batch", "Spoon"),
    ("compare", "labels", "Put the {} proposals on the scales together",
     "Onto the scales with both proposals", "Scales"),
    ("preserve", "labels", "Use the jeweler's brush for the {} repairs",
     "A jeweler's brush for this repair", "Brush"),
    ("triage", "labels", "Run the red pencil over the {} punch list",
     "Sort this punch list with the red pencil", "Red"),
    ("precision", "labels", "Pin a breadcrumb to each {} claim",
     "Every claim needs its breadcrumb", "Crumb"),
    ("brevity", "labels", "Fit the {} writeup onto a matchbox",
     "Give me the matchbox cut of the writeup", "Box"),
    ("reference", "labels", "Dress the {} pages in the house uniform",
     "House uniform for these pages please", "Suit"),
    ("reuse", "labels", "Leave the {} worksheet ready for refills",
     "Make a refillable worksheet for me", "Fill"),
    ("tools", "labels", "Pick a library for {} with a lively help desk",
     "Choose a library where the help desk hums", "Desk"),
    ("pilot", "limits", "Open every lane for the {} rollout at kickoff",
     "All lanes from kickoff for this rollout", "Lane"),
    ("preserve", "limits", "Take the {} manuscript back to bare paper",
     "Give me a clean slate for this manuscript", "Paper"),
    ("brevity", "limits", "Give the {} explanation the banquet treatment",
     "Serve up the whole banquet of details", "Feast"),
    ("compare", "neither", "Paint the {} road sign in benchmark blue",
     "The road sign takes benchmark blue paint", "Blue"),
    ("brevity", "neither", "Set the {} book title in the Summary typeface",
     "Choose Summary as the title font", "Font"),
    ("precision", "neither", "Move the {} sticker beside the evidence locker",
     "Stick this decal on the evidence locker", "Decal"),
)

ZH = (
    ("pilot", "labels", "给本周上线的{}项目安排一个探路班",
     "新项目上线先派探路班", "探路"),
    ("compare", "labels", "把参加决选的{}项目方案放到同一架天平上",
     "两套方案一起上天平", "天平"),
    ("preserve", "labels", "给即将刊出的{}项目稿子做一轮针尖修补",
     "这篇稿子按针尖法修补", "针尖"),
    ("triage", "labels", "给今天的{}项目收尾单分好红黄两筐",
     "收尾事项按红筐黄筐分开放", "红筐"),
    ("precision", "labels", "给刚收到的{}报告的每条判断都配上脚印",
     "每个判断后面带一串脚印", "脚印"),
    ("brevity", "labels", "把本周会上要讲的{}项目进度写成火柴盒版",
     "进展给我一版火柴盒大小的", "火柴盒"),
    ("reference", "labels", "让这一季{}项目的海报穿上老校服",
     "给新海报套上那件老校服", "校服"),
    ("reuse", "labels", "给明年每一期{}活动的报名表装上活页芯",
     "下回报名表也要活页的", "活页"),
    ("tools", "labels", "给正在筹备的{}项目挑个评论区还冒热气的库",
     "找个讨论区热气腾腾的库", "热气"),
    ("pilot", "limits", "让下周上线的{}项目所有车道开场就通车",
     "上线开场就开放所有车道", "车道"),
    ("preserve", "limits", "把这一季{}项目的文章退回白纸再写",
     "这篇从一张白纸开始写", "白纸"),
    ("brevity", "limits", "给本周例会的{}项目说明上满汉全席",
     "讲解按满汉全席的份量来", "全席"),
    ("compare", "neither", "把刚印好的{}项目地图上的基线涂成蓝色",
     "地图上的基线换成蓝色", "蓝色"),
    ("brevity", "neither", "给下月开幕的{}展览的简洁风家具贴上价签",
     "给那套简洁风家具标价", "价签"),
    ("precision", "neither", "把这次{}展览里的证据袋移到左边展柜",
     "证据袋放到左边的展柜", "展柜"),
)

# Contrast with the project-name slots. These adjectives change intent.
# The first two values teach brevity, the third explicitly asks for depth.
SHIFTS = (
    ("en", "Give the board a {} account of the rollout", ("terse", "compact", "detailed")),
    ("zh", "给本周会上要用的项目进展写一份{}的书面说明", ("短小", "紧凑", "详细")),
)


class Row(NamedTuple):
    event: dict
    case: str
    language: str
    key: str
    value: str


def _event(index, text, source="alpha"):
    when = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(hours=index)
    return dict(ref=f"{index:016x}", session=f"chat-{index}", time=when.isoformat(),
                source=source, text=text)


def _stream():
    prior, lessons, future = [], [], []
    for lang, families, names in (("en", EN, ("cedar", "elm", "maple")),
                                   ("zh", ZH, ("冬青", "银杏", "雪松"))):
        for key, value, pattern, paraphrase, short in families:
            first, second, held_out = (pattern.format(name) for name in names)
            repeat = "Please " + first[0].lower() + first[1:] + "." if lang == "en" else "请" + first + "。"
            quoted = f'Spell "{first}"' if lang == "en" else f"数数“{first}”有几个字"
            prior.append(("before", lang, key, value, first))
            lessons.extend(("lesson", lang, key, value, text) for text in (first, second))
            future.extend([
                ("repeat", lang, key, value, repeat),
                ("new_slot", lang, key, value, held_out),
                ("paraphrase", lang, key, value, paraphrase),
                ("quote", lang, key, "neither", quoted),
                ("fragment", lang, key, "neither", short),
                ("other_source", lang, key, value, first),
                ("other_source", lang, key, value, held_out),
            ])
            if value == "labels":
                negative = "Do not " + first.lower() if lang == "en" else "不要" + first
                future.append(("negation", lang, key, "limits", negative))
    for lang, pattern, words in SHIFTS:
        for word in words[:2]:
            lessons.append(("lesson", lang, "brevity", "labels", pattern.format(word)))
        future.append(("intent_shift", lang, "brevity", "limits", pattern.format(words[2])))
    for i, (case, lang, key, value, text) in enumerate(prior + lessons + future, 1):
        source = "beta" if case == "other_source" else "alpha"
        yield Row(_event(i, text, source), case, lang, key, value)


def _ledger(lessons, learn):
    marks = [dict(ref=r.event["ref"], digest=fingerprint(r.event), key=r.key,
                  value=r.value, learn=learn) for r in lessons]
    return dict(empty(), marks=marks)


def _predictions(decisions):
    return {(hit["ref"], side, key)
            for (side, key), hits in decisions.hits.items() for hit in hits}


def _score(rows, predictions):
    refs = {r.event["ref"] for r in rows}
    gold = {(r.event["ref"], r.value, r.key) for r in rows if r.value != "neither"}
    result = {"records": len(rows)}
    for mode, triples in predictions.items():
        found = {t for t in triples if t[0] in refs}
        tp, fp, fn = len(found & gold), len(found - gold), len(gold - found)
        denominator = 2 * tp + fp + fn
        result[mode] = dict(tp=tp, fp=fp, fn=fn,
                            f1=round(2 * tp / denominator, 6) if denominator else None)
    return result


def _wrong(lessons, predictions):
    """Direct corrections concern a single marked axis, even for 'neither'."""
    return {r.event["ref"] for r in lessons
            if {side for ref, side, key in predictions
                if ref == r.event["ref"] and key == r.key}
            != (set() if r.value == "neither" else {r.value})}


def _transfer(rows, changes):
    gold = {(r.event["ref"], r.key): r.value for r in rows}
    refs = {ref for ref, _ in gold}
    counts = dict(applications=0, unchanged=0, helpful=0, harmful=0, other=0)
    for edit in changes:
        pair = edit["ref"], edit["key"]
        if not edit["learned_from"] or pair[0] not in refs:
            continue
        counts["applications"] += 1
        expected = gold.get(pair, "neither")
        previous = edit["before"] or ["neither"]
        if previous == [edit["value"]]:
            outcome = "unchanged"
        elif edit["value"] == expected:
            outcome = "helpful"
        elif previous == [expected]:
            outcome = "harmful"
        else:
            outcome = "other"
        counts[outcome] += 1
    return counts


def _conflict():
    """Two conflicting votes for a phrase must abstain on its next repeat."""
    events = [_event(i, "Give the cedar rollout a teaspoon first") for i in range(1, 4)]
    lessons = [Row(e, "lesson", "en", "pilot", v)
               for e, v in zip(events[:2], ("labels", "limits"))]
    result = profile(events, feedback=_ledger(lessons, True))
    ref = events[-1]["ref"]
    baseline = _predictions(profile(events))
    return dict(conflicts=result.info["conflicts"],
                abstained=not any(c["ref"] == ref for c in result.changes)
                and not any(t[0] == ref for t in _predictions(result) ^ baseline))


def run():
    """Run the real rule pipeline from scratch for each experimental condition."""
    rows = list(_stream())
    events = [r.event for r in rows]
    lessons = [r for r in rows if r.case == "lesson"]
    future = [r for r in rows if r.case not in ("before", "lesson")]
    direct = _ledger(lessons, False)
    sharing = _ledger(lessons, True)
    baseline = profile(events)
    exact = profile(events, feedback=direct)
    learned = profile(events, feedback=sharing)
    predictions = dict(baseline=_predictions(baseline), exact_only=_predictions(exact),
                       opt_in=_predictions(learned))
    wrong = _wrong(lessons, predictions["baseline"])
    history = dict(lessons=len(lessons), wrong_before=len(wrong))
    for mode in ("exact_only", "opt_in"):
        remaining = _wrong(lessons, predictions[mode])
        corrected = len(wrong - remaining)
        history[mode] = dict(corrected=corrected, wrong_after=len(remaining),
                             correction_rate=corrected / len(wrong) if wrong else None)

    def changed(subset, mode):
        refs = {r.event["ref"] for r in subset}
        diff = predictions[mode] ^ predictions["baseline"]
        return len(refs & {t[0] for t in diff})

    # Check provenance even when an override agrees with the original prediction.
    teaching = {r.event["ref"]: r.event for r in lessons}
    lookup = {e["ref"]: e for e in events}
    origins = [(lookup[c["ref"]], teaching.get(ref))
               for c in learned.changes for ref in c["learned_from"]]
    revoked = dict(sharing, marks=[dict(m, learn=False) for m in sharing["marks"]])
    prior = [r for r in rows if r.case == "before"]
    other = [r for r in future if r.case == "other_source"]
    checks = dict(
        prior_records=len(prior), prior_changes=changed(prior, "opt_in"),
        other_source_records=len(other), other_source_changes=changed(other, "opt_in"),
        exact_only_future_changes=changed(future, "exact_only"),
        origin_links=len(origins),
        missing_origins=sum(parent is None for _, parent in origins),
        time_leaks=sum(p["time"] >= e["time"] for e, p in origins if p),
        source_leaks=sum(p["source"] != e["source"] for e, p in origins if p),
        revocation_matches_exact_only=profile(events, feedback=revoked) == exact,
        replay_matches_opt_in=profile(events, feedback=sharing) == learned,
        conflict=_conflict(),
    )
    design = dict(synthetic=True, engine=baseline.engine, languages=["en", "zh"],
                  families=len(EN) + len(ZH) + len(SHIFTS),
                  axes=sorted({r.key for r in lessons}), records=len(rows),
                  scope="Constructed transfer and guard cases, not a population estimate.",
                  metric="Micro F1 over all signed turn-axis hits. Undefined F1 is null.")
    return dict(design=design, history=history, future=_score(future, predictions),
                by_case={case: _score([r for r in future if r.case == case], predictions)
                         for case in sorted({r.case for r in future})},
                transfer=_transfer(future, learned.changes), checks=checks)
