"""Evidence first. Every interpretation has a scope and an inspectable set of hits."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
import re
import unicodedata

from .corpus import digest
from .language import clauses, mask, matches


@dataclass(frozen=True)
class Signal:
    key: str
    title: str
    advice: str
    scope: str
    include: str
    contrast: str = ""
    boundary: str = ""


SIGNALS = (
    Signal("pilot", "先小规模验证，再扩大投入", "先列出试跑成本和通过条件，确认方案可行后再做完整运行。",
           "实验与原型", r"小规模|小样本试|先.{0,20}(?:试跑|短训|跑通|快速验证|单个种子)|"
           r"(?:前期|探索).{0,38}(?:一个种子|少量|快速)|prototype first|pilot run|start small|smoke test",
           r"直接.{0,6}(?:跑全量|完整运行)|跳过试跑|skip the pilot",
           "若已经明确要求全量运行，以当次规模为准。"),
    Signal("compare", "用可比较的结果做选择", "交付时把备选项、共同条件和差异放在一起，指出哪些差异会改变选择。",
           "方案选择与评估", r"对比|比较|基线|对照(?:组|实验|方法)|横评|优劣|各自的优势|"
           r"\b(?:compare|comparison|baseline|benchmark|tradeoffs?)\b",
           r"无需比较|不要对比|不做对比|只给.{0,4}(?:答案|结论)|just the answer",
           "查阅参照材料和要求比较两种方案，可能需要不同的交付物。"),
    Signal("preserve", "局部编辑时控制改动范围", "先标清允许改动的段落或模块，交付差异和保留项。",
           "修改已有内容", r"最[少小].{0,4}(?:修改|改动)|仅.{0,8}(?:修改|调整)|只改|不要(?:改动|修改|动)|"
           r"保留原(?:文(?!和页码|件)|样|有|句)|minimal (?:changes?|edits?|diff)|only (?:edit|change)|leave .{1,25} intact",
           r"重写|重新写|推倒重来|彻底重[构做]|rewrite (?:the whole|everything)|from scratch",
           "全面审阅的范围可能很大，实际改动范围另看要求。"),
    Signal("triage", "先核对缺口，区分必改与可选", "按位置列出缺口、依据和必要性，已完成的项目单独标清。",
           "审核与收尾", r"查漏|遗漏|缺项|待补|哪些.{0,14}(?:必要|采纳|补做|没做)|只列剩|"
           r"(?:检查|核对).{0,16}(?:遗漏|缺|完成)|what.s missing|check for gaps|which .{0,15}required",
           r"直接修改|直接修复|全部改完|fix it directly",
           "有时已进入修改阶段。核查清单本身不构成修改授权。"),
    Signal("precision", "要求给出依据或验收结果", "把结论连到相应来源、原始数据或可复做的检查，列明未验证的部分。",
           "核验与交付", r"核实|(?<!已)核验|复核|自查|实测|验收|检查.{1,18}(?:一致|正确)|提供.{0,8}(?:依据|出处)|附上.{0,6}(?:出处|证据)|"
           r"有理可依|权威.{0,8}(?:来源|期刊)|\b(?:verify|validate|citations?|evidence|fact.check)\b",
           r"不必验证|无需核实|不用检查|skip verification",
           "提及验证集本身不算要求验收。"),
    Signal("brevity", "限定输出的长度和重点", "把核心结论放在前面，按要求压缩背景和例子。",
           "表达与摘要", r"精简|简洁|简短|凝练|概括|不用展开|别展开|只列|只说|太具体|"
           r"\b(?:concise|briefly|shorten|summari[sz]e|tl;dr)\b",
           r"详细(?:解释|介绍|说明|描述|展开)|越详细越好|深入展开|step.by.step|in detail",
           "摘要、操作说明和完整交付物对细节的要求可以不同。"),
    Signal("reference", "先看样例，再处理新内容", "列出样例中值得借鉴的结构，再说明新材料需要哪些调整。",
           "写作、设计与格式", r"仿写(?!速查|指南|工具|教程)|参照.{0,20}(?:写法|逻辑|结构|风格)|(?:风格|配色|格式)参考|"
           r"参考.{0,12}(?:风格|版式)|follow the example|match the style|use the template",
           r"自行设计|不要模仿|全新风格|original style",
           "在具体作品里要求的风格不自动适用于其他作品。"),
    Signal("reuse", "把一次工作整理成可复用材料", "保留索引、模板或操作示例，写明适用条件和查找方式。",
           "整理与复用", r"建立.{0,10}索引|(?:建|做|制作|整理).{0,14}(?:本地索引|速查表)|整理成.{0,12}(?:工具|项目|模板|手册|清单)|"
           r"资源.{0,4}复用|可复现|按.{0,5}阶段.{0,6}整理|reusable|reproducible|turn .{1,16} into a template",
           r"一次性(?:的|任务|使用|用|处理|脚本|方案|工具)|用完即弃|one[ -]off",
           "整理、保存和公开是不同动作，需分别确认范围。"),
    Signal("handoff", "在指定任务中要求连续推进", "给出阶段目标、结束条件和最后的验收记录。",
           "仅限当次委托", r"设置\s*goal|不中断|不要停|不用等我|不要打扰|自行完成|keep going|"
           r"without (?:stopping|checking in)|run unattended",
           r"先别|等我确认|先给我看|供我审|先不要(?:动|改|做|继续|执行)|等我同意|wait for (?:me|approval)|ask first",
           "过去的授权不能转移到新的任务，也不包含未授权的外部操作。"),
    Signal("tools", "筛选工具时关注社区活跃度", "列出候选的社区关注度和最近维护情况，再用实际任务检验是否合适。",
           "工具与开源项目选型", r"(?:优先|参考|关注|看重).{0,14}(?:star\b|星标|更新频率|活跃度)|"
           r"(?:stars?|星标).{0,7}(?:多|高|优先|排名)|recently maintained|most starred",
           r"不看星标|不考虑热度|ignore (?:the )?stars",
           "热度只能帮助初筛，无法替代对功能、许可和维护状态的核查。"),
    Signal("archive", "留下可回看的版本或来源", "交付时附上版本差异和原始材料的位置。",
           "归档与回溯", r"版本对比|各个版本|版本记录|保存.{0,12}(?:副本|版本)|原[始文].{0,6}(?:留存|备份)|"
           r"保存历史记录|version history|keep a copy|show the diff|changelog",
           r"不要保存|do not save", "任何归档都应尊重当前资料的保存限制。"),
)

TOPICS = {
    "研究与实验": r"论文|文献|实验|数据集|学术|\b(?:paper|research|experiment|dataset)\b",
    "开发与发布": r"开源|github|代码|编译|部署|调试|\b(?:code|debug|deploy|release|commit)\b",
    "求职与沟通": r"应聘|面试|求职|简历|投递|面经|\b(?:interview|resume|recruiter)\b",
    "写作与创作": r"写作|小说|创作|故事|分镜|文案|仿写|\b(?:writing|fiction|storyboard|novel)\b",
    "整理与检索": r"索引|分类|整理|归档|检索|查找|\b(?:organize|search|archive|index)\b",
    "学习与解释": r"什么意思|为什么|解释|原理|如何理解|\b(?:explain|why|teach)\b",
}
STAGES = {
    "询问": r"如何|为什么|怎么|是否|有没有|吗[？?]?$|\b(?:why|how|what)\b",
    "评估": r"对比|比较|审核|检查|复盘|核对|打分|评价|\b(?:review|compare|audit|check)\b",
    "执行": r"修改|改进|优化|补做|实现|完成|制作|创建|\b(?:fix|implement|change|create)\b",
    "交付": r"发布|导出|保存|提交|上传|归档|\b(?:publish|export|save|deliver)\b",
    "反馈": r"^(?:继续|同意|好的?|可以|没问题|继续执行|go ahead|yes|ok|continue)[。.!！\s]*$",
}
INDIRECT = re.compile(r"优化.{0,8}(?:prompt|提示词)|(?:prompt|提示词).{0,8}优化|理解下面的指令|"
                      r"(?:rewrite|improve|edit|translate) (?:this|the|my) prompt|(?:翻译|润色|改写).{0,10}(?:指令|提示词|prompt)", re.I)


def template(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\d+|第[一二三四五六七八九十百]+", "#", text)
    return re.sub(r"[\W_]+", "", text)


def window(row, match):
    text = row["text"]
    start = max(0, match.start() - 42)
    return dict(ref=row["ref"], session=row["session"], time=row["time"][:10],
                source=row["source"], quote=text[start:match.end() + 60], start=start,
                trailing=len(text) > match.end() + 60, match=match.group(), index=match.start() - start, pattern=digest(template(text))[:16])


def candidates(events, decisions=None):
    """Match one excerpt per side per turn. Never combine two sessions in a quote."""
    from .inference import cards
    from .screen import profile
    yield from cards(decisions or profile(events))


def legacy(events):
    """The 0.3 matcher, retained for matched ablations."""
    prepared = [(row, mask(row["text"]), clauses(row["text"]))
                for row in events if not INDIRECT.search(row["text"])]
    for rule in SIGNALS:
        positive, limits = [], []
        for row, masked, spans in prepared:
            yes, no = matches(rule, masked, row["text"], spans)
            if no:
                limits.append(window(row, no))
            if yes:
                positive.append(window(row, yes))
        if positive:
            yield rule, positive, limits


def stage(text):
    return next((k for k, v in reversed(STAGES.items()) if re.search(v, text, re.I)), None)


def timeline(events):
    by_chat = defaultdict(list)
    months = Counter()
    topics = []
    pivot = len(events) // 2
    recent = {e["ref"] for e in events[pivot:]}
    for row in events:
        by_chat[row["session"]].append(row)
        months[row["time"][:7]] += 1
    for label, pattern in TOPICS.items():
        hits = [e for e in events if re.search(pattern, e["text"], re.I)]
        if hits:
            topics.append(dict(name=label, count=len(hits), sessions=len({x["session"] for x in hits}),
                               recent=sum(h["ref"] in recent for h in hits),
                               refs=[e["ref"] for e in hits]))
    paths = defaultdict(list)
    for rows in by_chat.values():
        for a, b in pairwise(rows):
            first, second = stage(a["text"]), stage(b["text"])
            if first and second and first != second:
                paths[first, second].append([a["ref"], b["ref"]])
    paths = [dict(name=" → ".join(k), count=len(pairs), pairs=pairs) for k, pairs in paths.items()]
    return dict(months=dict(months), topics=sorted(topics, key=lambda x: -x["sessions"]),
                paths=sorted(paths, key=lambda x: -x["count"])[:6])


def variety(entries):
    """Greedy coverage for the preview. Keep the full ledger for inspection."""
    chosen, days, chats, shapes = [], set(), set(), set()
    pending = entries.copy()
    for _ in range(min(4, len(entries))):
        def score(x):
            return (x["pattern"] not in shapes, x["session"] not in chats,
                    x["time"] not in days, -len(x["quote"]), x["time"])
        best = max(pending, key=score)
        chosen.append(best)
        pending.remove(best)
        chats.add(best["session"])
        shapes.add(best["pattern"])
        days.add(best["time"])
    return chosen + pending


def analyze(events, audit, votes=None, decisions=None):
    from .screen import profile
    decisions = decisions or profile(events)
    votes = votes or {}
    cards = []
    flagged = []
    coverage = set()
    for rule, kept, limits in candidates(events, decisions):
        for h in kept:
            coverage.add(h["ref"])
            if votes:
                opinion = votes[rule.key + "/" + h["ref"]]
                h["review"] = opinion
                if opinion != "supports":
                    flagged.append(dict(key=rule.key, ref=h["ref"], reason=opinion))
        days = sorted({h["time"] for h in kept})
        span = (date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days
        sessions = len({h["session"] for h in kept})
        shapes = len({h["pattern"] for h in kept})
        repeated = min(len(days), sessions, shapes) >= 2
        level = ("跨周复现" if repeated and span >= 7 and sessions >= 3 else
                 "多日复现" if repeated else "局部线索")
        card = dict(key=rule.key, title=rule.title, advice=rule.advice, scope=rule.scope,
                    boundary=rule.boundary, level=level, sessions=sessions, days=len(days),
                    shapes=shapes, span=span, first=days[0], last=days[-1],
                    support=variety(kept), limits=variety(limits))
        relevant = {r["ref"] for r in kept}
        card["contexts"] = {k: sum(bool(re.search(pattern, e["text"], re.I))
                                   for e in events if e["ref"] in relevant)
                            for k, pattern in TOPICS.items()}
        card["signature"] = digest(rule.key, rule.advice, sorted(relevant))
        cards.append(card)
    cards.sort(key=lambda c: (c["level"] == "局部线索", -c["days"], -c["sessions"]))
    return dict(schema=3, audit=audit, engine=decisions.engine, training_sha256=decisions.training_sha256,
                unmatched_limits={r.key: decisions.hits["limits", r.key] for r in SIGNALS
                                  if decisions.hits["limits", r.key] and not decisions.hits["labels", r.key]},
                covered=len(coverage), sessions=len({e["session"] for e in events}),
                days=len({e["time"][:10] for e in events}), first=events[0]["time"][:10],
                last=events[-1]["time"][:10], cards=cards, flagged=flagged,
                indirect=sum(bool(INDIRECT.search(e["text"])) for e in events),
                **timeline(events))
