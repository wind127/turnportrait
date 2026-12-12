"""Bilingual intent cues shared by matching and evidence highlighting.

Order alternatives from specific to general. Keep wildcards bounded. A limit is an
explicit change in scope; absence of a positive request does not imply a limit.
"""
import re
from functools import lru_cache

# Patterns supplement the short, high-precision forms defined with each suggestion.
# Separate the two directions so a negative instruction can never be counted as
# support solely because it contains the positive keyword.
CUES = {
    "pilot": (
        r"(?:先|初期|初步|探索|前期).{0,18}(?:一个|单个|单一).{0,5}(?:种子|实例|样本|场景)|"
        r"(?:仅用|只用|用|拿).{0,6}(?:单[个次]|一个|一组|一小部分|少量|一小批).{0,10}(?:即可|足够|就够|先试)|"
        r"做.{0,8}(?:原型|雏形)|(?:试点|试运行|试验性)|小范围.{0,8}(?:试|验证)|先.{0,18}(?:试[跑做用一试下点行]|做.{0,6}样[片例张]|"
        r"测试一[下遍]|跑.{0,6}样本|小批|少量|缩小规模)|跑个小样|先.{0,14}再.{0,4}(?:扩大|全量|推广)|"
        r"\b(?:prototyp(?:e|ing)|dry[- ]run|pil[o]t (?:it|this|the|program|test)|proof of concept|"
        r"(?:quick|small|limited|working|tiny|trial) (?:working |scale )?(?:run|demo|trial|sample|test|batch)|"
        r"(?:test|try|start|trial|run) (?:it |this )?(?:on |with |for )?(?:only |just |a )?(?:small|few|single|subset|one|first)|"
        r"(?:test|try|trial|sample|demo|pilot)\b.{0,42}\bbefore\b|bring in the rest|scale (?:it )?up)\b",
        r"(?:跳过|省去|不必|不做|不用|无需|别).{0,7}(?:小规模|试点|样片|试[跑行用做验]|小批|试水|试样|原型)|"
        r"(?:直接|首次就|第一次就|一次性).{0,12}(?:全量|整[批套]|全[部文]|所有|全跑)|"
        r"\b(?:skip|no|without|omit|bypass)\b.{0,24}\b(?:pilot|trial|sample|demo|prototype|dry run|test run)|"
        r"(?:go|jump|move) (?:straight|directly) to (?:the )?(?:full|entire)|(?:entire|all).{0,30}(?:at once|first run|right away)",
    ),
    "compare": (
        r"相比较|异同|差异分析|(?:比较|分析|列出|指出|评估).{0,10}差异|哪(?:个|种|款|一.{0,2}).{0,6}(?:更|最好|最优|最完整)|各自.{0,6}(?:优点|不足|长处|短板)|"
        r"优缺点|利弊|长短[处板]|长处.{0,5}短板|横向.{0,5}(?:分析|评估)|利与弊|优[势点].{0,5}(?:劣势|不足|缺点)|放在一起.{0,6}(?:评比|比一比)|并排.{0,8}(?:列|展示|评估)|"
        r"\b(?:compar(?:ing|ative)|versus|vs\.?|side[- ]by[- ]side|weigh (?:the|up)|pros and cons|"
        r"differences? (?:between|in)|trade[- ]offs?|advantages and disadvantages|stack up against|which .{1,22} (?:better|best))\b",
        r"(?:不必|不需要|无需|不要|不用|(?<![类区分辨级特识个差告性])别|不做|跳过).{0,6}(?:比[较对]|对比|横评|优缺点|比较分析)|"
        r"(?:只要|只需|就给).{0,6}(?:结论|答案)|"
        r"\b(?:without|skip|no|omit|avoid|don['’]t|do not|leave out)\b.{0,25}\b(?:compar\w*|pros and cons|trade[- ]offs?|side.by.side)|"
        r"\b(?:only|just) (?:give me )?(?:the |your )?(?:verdict|winner|recommendation|answer)\b",
    ),
    "preserve": (
        r"只(?:动|改|修|替换|更新|调整|校对|更正|润色|编辑|纠正)|保持原样|其余.{0,5}照旧|仅(?:限|改|动)|(?:其他|其[余它]|剩下).{0,10}(?:不动|别[动碰改]|保持|照旧|不变)|"
        r"原样保留|保持.{0,8}(?:原样|不变)|局部(?:调整|修改)|尽量少改|微调|"
        r"\b(?:only (?:fix|touch|correct|update|replace|rewrite|adjust|modify)|(?:change|replace|edit|swap out) (?:only|just)|"
        r"(?:leave|keep) .{0,40}(?:unchanged|intact|as is|alone|untouched)|(?:do not|don['’]t) (?:touch|change|alter) .{0,22}(?:else|rest)|"
        r"(?:smallest|minimal) (?:patch|revision)|preserve (?:the|my|all|existing))\b",
        r"从头(?:开始|到尾|写起|重做)|重新(?:设计|写一|起草|写过|构思)|整[篇份体].{0,6}(?:重做|重构|改写)|大改|全部推翻|"
        r"\b(?:complete|full|total|entire) (?:rewrite|overhaul|redesign)|\brewrite (?:it all|the entire|all|from)|"
        r"\b(?:redo|overhaul|rebuild|redesign|start over|from the ground up)\b",
    ),
    "triage": (
        r"需要(?:再|进行)?(?:修改|补充|完善|改进).{0,4}吗|(?:是否|都|全部).{0,6}完成了?吗|"
        r"(?:列|说明|写|标|仍).{0,4}(?:未完成|还缺|仍缺)|漏[掉了]|查缺|有无缺[失少漏]|有何遗漏|哪些.{0,10}(?:没[完成]|还要改|一定要|优先[处修])|哪些.{0,8}缺[失少漏]|还缺|待解决|未完成.{0,4}(?:项|部分)|哪些.{0,10}(?:没|缺|待[补做]|必[须要])|"
        r"(?:找出|列出|检查|排查|清点|核对).{0,20}(?:短板|未[做完]|还[差没]|没[做完覆]|漏|待办|必改)|"
        r"(?:必须|可选).{0,7}(?:建议|可选|优先级|非必)|区分.{0,10}(?:主次|轻重)|"
        r"\b(?:must[- ]fix|blockers?|(?:remaining|outstanding|critical|any|identify|find|flag|list) (?:issues?|gaps?|omissions?|items?|tasks?)|"
        r"(?:spot|identify|find|list|flag|prioriti[sz]e|check for).{0,32}(?:missing|gaps?|urgent|unfinished|incomplete)|"
        r"what(?:['’]s| is| remains| still| have we| did we).{0,16}(?:left|miss|remain|outstanding|fix|overlook|need|unresolved)|"
        r"hasn['’]t been|prioriti[sz]e (?:the )?(?:fixes|changes|problems)|still needs? (?:fixing|work)|(?:mandatory|required|essential) (?:vs|and|from) optional)\b",
        r"直接.{0,9}(?:修改|改[完正好掉]|修[复正]|处理问题)|(?:跳过|不用|不要|免去|别).{0,6}(?:盘点|评估|列清单|排查|审[查核]|列出问题)|"
        r"\b(?:skip|without|no|bypass|do not)\b.{0,24}(?:assessment|gap analysis|review|triage|audit|priority list)|"
        r"\b(?:go straight to fix|fix .{0,25}directly|just fix|fix everything)\b",
    ),
    "precision": (
        r"核查|查证|验算|考证|检查.{0,16}是否|(?:逐一|逐项|逐条)检查|(?:再次|逐项|逐一)核对|核对.{0,10}一遍|"
        r"附[上有].{0,8}(?:链接|网址)|编译.{0,5}核对|交叉[检查验证]{2}|核对.{0,10}(?:数字|数据|日期|准确|事实|来源)|"
        r"核[对实].{0,8}(?:无误|属实)|(?:附上|给出|列出|标明|注明|提供|补上|写清|需要).{0,12}(?:证据|依据|出处|来源|引用|原始数据)|"
        r"文献.{0,4}(?:页码|出处)|提供可.{0,3}验证|"
        r"\b(?:cite|citing|cross[- ]check|double[- ]check|fact[- ]check|substantiate|proof of|paper trail|"
        r"(?:give|provide|include|list|link|show|attach|supply|back up).{0,32}(?:sources?|references?|proof|receipts|where .{0,12}came from)|"
        r"check .{1,24}(?:against|accuracy|correct)|supporting (?:data|sources?))\b",
        r"(?:不用|不必|无需|不需要|不要|免去|跳过|别).{0,6}(?:核[实对验查]|查证|检查|验证|验算|实测|列.{0,3}来源|引用)|"
        r"\b(?:skip|without|no|don['’]t|do not)\b.{0,18}\b(?:verify|verification|validation|citations?|sources?|fact[- ]check|evidence|double.check|check the facts)",
    ),
    "brevity": (
        r"(?:写|给|做|生成|用|提供|一份|一段|的).{0,4}摘要(?!字数)|概述(?!性)|(?:^|请|要|麻烦|尽量|希望|(?<=[，。；：\s]))简要|长话短说|压缩.{0,6}(?:到|篇幅|字数)|浓缩|只[写给列讲说要].{0,6}(?:要点|重点|核心|一句|摘要)|"
        r"(?:控制在|不超过|最多|限制在|限|少于).{0,8}(?:字|句|行|词)|"
        r"[一二两三四五六七八九十百\d]+(?:句话|字以内|行以内|条以内|秒.{0,6}读完)|"
        r"\b(?:keep (?:it|this) brief|a brief|be brief|succinct|summary|gist|in short|to the point|short version|few words|in a nutshell|short answer|keep .{1,12}short|condense|"
        r"one[- ]liner|(?:one|two|three|single|[0-9]+) (?:short )?(?:sentences?|lines?|bullets?|paragraphs?)|"
        r"(?:under|at most|maximum|no more than|within|limit).{0,15}(?:words?|characters?|lines?))\b",
        r"(?:篇幅|长度|字数).{0,4}(?:不限|不做限制|不限制)|详细|细致(?:地)?(?:介绍|说明|解释)|逐[步条].{0,5}(?:讲解|解释|展开)|每.{0,6}展开|展开(?:讲|说|论述)|不[要用]省略.{0,4}步骤|"
        r"\b(?:in[- ]depth|detailed|comprehensive explanation|step by step|long version|thorough treatment|"
        r"walk me through (?:every|each|all)|every (?:detail|step)|at length|elaborate on)\b",
    ),
    "reference": (
        r"(?:照着|沿用|参照|模仿|仿照|按照|参考(?!文献)|借鉴|效仿|跟随).{0,26}(?:风格|语气|句式|模板|样式|版式|排版|样[例张稿]|格式|范文|写法|文风|例文|配色)|"
        r"参照(?:着|借鉴)|(?:风格|版式|语气|格式|配色).{0,8}(?:一致|相同|照搬|沿用)|套用.{0,8}模板|"
        r"\b(?:mimic|emulate|imitate|mirror|model .{0,22} on|(?:match(?:ing)?|copy|follows?|use|adopt|recreate|borrow) .{0,38}"
        r"(?:voice|tone|style|sample|template|example|look|layout|typography|spacing|format)|in the style of|like the (?:example|sample)|same (?:visual |writing )?(?:format|styling|tone|voice|design|style|layout|structure) as)\b",
        r"全新.{0,6}(?:风格|设计|排版)|另起炉灶|原创.{0,5}(?:设计|风格)|(?:不要|(?<![类区分辨级特识个差告性])别|不用|不必).{0,5}(?:模仿|跟随|照[抄着]|沿用|套用|参考)|"
        r"\b(?:original|fresh|unique|own|distinct) (?:visual )?(?:style|design|layout|voice)|"
        r"\b(?:do not|don['’]t|avoid|without)\b.{0,18}(?:imitat|borrow|mimic|cop[yie]|follow|use the template)",
    ),
    "reuse": (
        r"(?:制作|做成|做一|建[立个]|形成|生成|整理成|转成|写成|输出|封装|留一).{0,12}(?:索引|模板|手册|通用工具|脚本库)|"
        r"(?:可|能|方便|反复|便于|后续|以后|重复|多次).{0,6}(?:复用|反复用|重复使用|套用|重用|反复使用)|"
        r"通用模板|每次.{0,12}就能|"
        r"\b(?:reuse|re[- ]usable|reus(?:e|able)|use (?:it |this )?again|for future (?:use|projects|classes|events)|"
        r"(?:create|build|make|write|save|turn|set up).{0,36}(?:template|playbook|reference guide|checklist|index)|"
        r"without (?:rebuilding|rewriting|starting over))\b",
        r"只(?:用|有)?这一次|仅此一次|只.{0,6}(?:用一次|做一次|这次用)|(?:不用|不要|不必|无需|别).{0,8}(?:复用|通用|模板|留作)|"
        r"\b(?:single[- ]use|this time only|just this once|one time only)|"
        r"(?:no need|don['’]t|do not|skip|without).{0,28}(?:template|reuse|reusable|generalizing)",
    ),
    "handoff": (
        r"自主(?:完成|处理|决定|推进|执行)|(?:自己|自行)(?:定|决[定策]|处理|推进|安排|拿主意)|看着办|全权[交委]|一口气.{0,8}(?:完|底)|"
        r"(?:不用|不必|无需|不要|不需要).{0,8}(?:问我|确认|请示|等我|停[下顿]|打断)|直到.{0,8}完成|"
        r"\b(?:on your own|autonomously|take (?:it )?from here|take (?:care of|over) the rest|independently until|use your (?:own )?judg[e]?ment|you decide|"
        r"without .{0,20}(?:waiting|asking|interrupting|stopping|checking in|pausing|approval)|"
        r"don['’]t (?:pause|stop|wait)|all the way (?:to|through)|end.to.end without)\b",
        r"等我[看审]|先问(?:过)?我|先让我(?:确认|决定|过目)|先给.{0,4}过目|等.{0,7}(?:同意|批准|答复|点头|确认|回复)|我.{0,5}(?:确认|同意|批准|点头).{0,3}再|先停下|征[求得]我|"
        r"\b(?:ask (?:me )?(?:before|first|for approval|for permission)|(?:pause|stop|wait|check in|consult) (?:with |for |until )?(?:my|me|approval|confirmation)|"
        r"(?:get|seek|need) my (?:permission|approval|confirmation|go.ahead)|check with me|await my|before proceeding)\b",
    ),
    "tools": (
        r"社区.{0,5}(?:活跃|热度|规模|人气)|(?:活跃|持续|积极|定期|仍在|有人|及时|长期|稳定|近期|最近|经常|仍有).{0,4}(?:维护|更新)|"
        r"(?:下载量|星数|使用者|用户基数|用户量|使用人数|收藏量).{0,6}(?:高|多|大|前|优先)|"
        r"(?:优先|看重|倾向|考虑).{0,10}(?:多少人在用|用户数|下载量|维护情况|人气|流行|热门|社区规模)|"
        r"\b(?:widely (?:used|adopted)|popular (?:tools?|libraries|projects?|packages?)|"
        r"(?:large|active|strong|big|thriving) (?:user |developer )?(?:base|community|maintainers?)|"
        r"(?:actively|well|still|regularly|frequently)[ -](?:maintained|updated)|(?:most|many|more|lots of|high|github) stars?|"
        r"(?:maintainers?|developers?) (?:still )?(?:answer|respond|active)|frequent (?:updates|releases))\b",
        r"(?:不用|不按|不必|忽略|(?<![类区分辨级特识个差告性])别|不要|无视|不考虑|不在乎).{0,12}(?:[Ss]tar|星标|社区|人气|下载量|热[度门]|流行)|"
        r"(?:星标|社区规模|下载量|人气|热度).{0,5}(?:不重要|不考虑|不计入|别计入)|"
        r"\b(?:ignore|disregard|not (?:care|interested)|without|leave|don['’]t).{0,18}(?:popularity|community size|downloads?|stars?|how popular)",
    ),
    "archive": (
        r"(?:留|存|保留|保存|归档|另存|备份|存下|留存)[^，。；、]{0,12}(?:[副备]本|备份|原件|原稿|历史|旧[版稿]|快照|版本)|"
        r"(?:保存|留存|归档|保留).{0,14}(?:原[始版]|旧[稿版]|初稿|代码|数据|日志|源文件|草稿|底稿)|"
        r"备份|版本历史|修改(?:历史|记录)|变更记录|回滚|前后.{0,4}[版稿]|归档一份|(?:原件|原始.{0,5}|文件|旧版).{0,6}(?:单独存|另存|留底)|"
        r"\b(?:keep|retain|save) (?:the )?(?:raw data|logs|originals|source files)|"
        r"\b(?:back ?up|archive (?:a |the |each |every )|roll back|revert to|revision history|"
        r"(?:keep|save|store|retain|preserve).{0,30}(?:version|copy|draft|history|original|snapshot|record)|"
        r"track (?:the )?changes|previous versions?)\b",
        r"(?:不需要|不用|不必|(?<![类区分辨级特识个差告性])别|无需|不要|不留).{0,6}(?:保留|保存|另存|留档|存档|副本|备份|版本)|只留最终|"
        r"\b(?:without|skip|no|do not|don['’]t)\b.{0,20}(?:keep|backup|back up|retain|archiv|sav(?:e|ing)|revision history)",
    ),
}


# mask spans in a same-length string so reported offsets refer to the source.
_QUOTED = re.compile(r"""“[^”\n]*”|「[^」\n]*」|『[^』\n]*』|"[^"\n]*"|‘[^’\n]*’|(?<!\w)'[^'\n]*'(?!\w)|`[^`\n。！？；]{1,96}`""")
_REPORTED = re.compile(
    r"(?:\b(?:she|he|they|a reviewer|the (?:guide|author|client|manual|article|customer|book|teacher)) "
    r"(?:asked|prefers?|suggests?|recommends?|said|told|wants?|wrote|says?)\b|"
    r"(?:别人|有人|作者|对方|客户|老师|他|她|负责人|主持人|同事|组长|经理|朋友|团队成员)(?:认为|要求|希望|想要|说|喜欢|建议|偏爱)|"
    r"(?:如何(?:选取|选择).{0,10}(?:比较|对比)方法|需要.{0,14}(?:比较|对比)吗|"
    r"什么(?:含义|意思)|这个词|这句(?:话|评语)|这条规定|哪(?:个|些)动词)|"
    r"(?:what does|what is meant by|define the (?:term|word))\b|"
    r"^(?:if .{0,32}were to|.+\b(?:ended with|already finished|already built|already made)\b)|"
    r"^(?:已经|我.{0,5}已经).{0,8}(?:自己|完成|做了|执行))", re.I)
_NEGATED = re.compile(
    r"(?:不必|不想|不用|无需|不要|不需要|不做|禁止|不再|(?<![类区分辨级特识个差告性])别|跳过|不)(?:再|重新|先|额外|专门|去|进行|做|提供|给出|做个|自动){0,3}$|"
    r"\b(?:no|not|never|don['’]t|doesn['’]t|without|avoid|skip|instead of|stop|no need to|rather than|do not)"
    r"(?:\s+(?:a|an|the|any|to|want|give|giving|me|my|building|build|for|your|doing|another|additional|separate|independent|side.by.side|first|also|need|template)){0,5}\s+$", re.I)
_DISMISSED = re.compile(
    r"\s*(?:(?:都|也|一概)?(?:不(?:需要|重要|计入|考虑|算|必|用)|无需|别计|无关紧要)|"
    r"(?:is |are )?(?:unnecessary|irrelevant|not (?:necessary|needed|required|important)|doesn['’]t matter)\b)", re.I)
_CLAUSE = re.compile(r"[^。！？!?\n；;.，,]+")
_NOISE = re.compile(r"(?:比较(?=[冷热湿潮贵难大好小高低少长多短快慢早晚忙]|重要|喜欢|合适|看重|容易|常见|擅长|符合|适合|方便|清楚|直观|简单|复杂|麻烦|明显|顺利)|"
                    r"(?:sources and evidence|evidence of (?:a|an)|what is a baseline|compar(?:e|ison) (?:operator|function|button)|baseline (?:shift|grid|alignment)|比较(?:运算符|函数|级)))", re.I)


def mask(text):
    """Keep cues in the request, blanking quotations and clearly attributed speech."""
    # A numbered sample after an explicit example heading can contain imperatives.
    text = re.sub(r"(?:例如|示例|for example)\s*[:：]\s*1[.、)].*",
                  lambda m: " " * len(m.group()), text, flags=re.I)
    masked = _QUOTED.sub(lambda m: " " * len(m.group()), text)
    masked = _CLAUSE.sub(lambda m: " " * len(m.group()) if _REPORTED.search(m.group()) else m.group(), masked)
    return _NOISE.sub(lambda m: " " * len(m.group()), masked)


@lru_cache(maxsize=64)
def compiled(rule):
    yes, no = CUES[rule.key]
    return re.compile(rule.include + "|" + yes, re.I), re.compile(rule.contrast + "|" + no, re.I)


def clauses(text):
    return tuple(s.span() for s in _CLAUSE.finditer(text))


def matches(rule, masked, text, spans=None):
    positive, contrary = compiled(rule)
    if spans is None:
        spans = clauses(masked)

    def hits(pattern):
        for start, end in spans:
            for m in pattern.finditer(masked, start, end):
                if text[m.start():m.end()] != m.group():
                    continue
                if _NEGATED.search(masked[max(start, m.start()-60):m.start()]):
                    continue
                yield m

    # A negative request can repeat the object after the trigger ("no backup
    # or revision history"). Bound its reach to the same phrase.
    contrary_hits = iter(hits(contrary))
    other = prev = next(contrary_hits, None)
    upcoming = next(contrary_hits, None)
    for candidate in hits(positive):
        if _DISMISSED.match(masked, candidate.end()):
            continue
        while upcoming and upcoming.start() <= candidate.start():
            prev, upcoming = upcoming, next(contrary_hits, None)
        if prev and prev.start() <= candidate.start():
            between = masked[prev.end():candidate.start()]
            if candidate.start() < prev.end() or re.fullmatch(
                    r"\s*(?:(?:中间|原始|全部|所有|旧|任何)?(?:版本|文件|记录|模板|原件|副本|样例|证据)?(?:或|和|与|以及|也|及)|or|and|any|a|an|the|also)?\s*", between, re.I):
                continue
        return candidate, other
    return None, other
