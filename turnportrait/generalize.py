"""Interpret an active request in context, keeping questionable readings inspectable."""
from collections import defaultdict
import re

from .analysis import INDIRECT, SIGNALS, window
from .language import mask, clauses
from .inference import _CANCEL, _ECHO
from .screen import ProfileDecisions

_TITLES = {rule.key: rule.title for rule in SIGNALS}
_META = re.compile(
    r"(?:怎么翻译|怎么读|什么意思|是什么意思|这个词|这句话|这个说法|这个短语|这条标语|哪种语气|是祈使句吗)|"
    r"\b(?:what does .{0,38}mean|what is meant by|how do you say|translate the (?:term|phrase)|"
    r"(?:is|does) .{0,48}(?:sound polite|grammatically correct|a command|a verb|an idiom))\b", re.I)
_STATUS = re.compile(
    r"^(?:你好|好[的吧]?|收到|同意(?:了|这个方案)?|继续|确认|可以|行|没问题|谢谢(?:你|了|您)?|辛苦了|现在呢|"
    r"(?:接下来|下一步|然后).{0,5}(?:什么|怎么.{0,2}|呢)|.{0,12}(?:好了|完了|做完|完成|弄好|进展如何|到哪一步|进度|多久)(?:吗|了吗|了么|呢|了)?|"
    r"(?:ok(?:ay)?|sure|approved|agreed|thanks?|thank you|yes|continue|go ahead|what.s next|"
    r"what now|any (?:news|updates?|progress)|how.s it going|(?:is|are) .{0,25}(?:done|ready|finished|yet)))"
    r"[.!?，。！？\s]*$", re.I)
_HISTORY = re.compile(
    r"(?:已经|之前|曾经|刚才|昨天|上次).{0,12}(?:过了|做完|弄好|处理好|说过|做过|完成|结束|备份|要求|保存)|"
    r"\b(?:already (?:done|completed|checked|saved|ran|made|asked)|"
    r"(?:we|i|he|she|they) (?:had |previously |just )?(?:asked|compared|saved|verified|tested|finished))\b", re.I)
_NEG = re.compile(
    r"(?:不用|不必|无须|无需|不需要|不想|别再|不要|别|跳过)(?:再|先|去|做|进行|给我|单独|这次|另外){0,3}$|"
    r"\b(?:no|never|avoid|without|skip|not|don['’]t|instead of|no need to)"
    r"(?: (?:any|a|an|the|another|extra|to|for|of|your|me)){0,3}\s*$", re.I)
_VECTOR_TOPIC = {
    "precision": r"核|检|验|查|实测|测试结果|依据|证据|证明|出处|来源|页码|准确|原始|原文|复算|佐证|服人|举证|凭什么|"
                 r"可信|可靠|信服|对得上|属实|证实|哪里|verify|check|test|reliab|proof|evidence|source|"
                 r"back .{1,20} up|show .{1,20} work|reference|cit(?:e|ation)|accur|correct|support|claim|trace",
    "triage": r"缺|漏|剩|还有|哪些.{0,8}(要改|改动|必|没|重要)|问题|必改|必要|可选|紧急|优先|阻|挡|遗漏|未|差什么|不足|漏洞|"
              r"miss|urgent|fix|left|open|gap|essent|block|need|matter|remain|risk|require|priority|prevent|before",
    "reuse": r"模板|复用|通用|手册|下次|以后|重复|套用|反复|每[周月天次]|速查|索引|重用|换.{0,5}就|一次性|用完|"
             r"template|every|each|repeat|again|future|next|reus|refill|blank|one.off|worksheet|handbook|fill in",
    "preserve": r"原[样稿文]|其[余他]|别的|保留|不动|不碰|不要改|不许|别改|仅|只|局部|不变|原封|"
                r"\b(?:just|only|leave|unchanged|everything else|touch|alter|intact|preserve|as is|restrict)\b",
    "reference": r"例|范|样|风格|式|模仿|学|参考|排版|语气|布局|照着|像|沿用|"
                 r"sample|example|like|template|match|style|tone|format|look|layout|mirror|voice|model|based on",
    "archive": r"存|档|备份|留|回[滚退溯]|找回|恢复|版本|副本|撤销|原件|回看|丢|记录|历史|底稿|覆盖|找得到|"
               r"copy|save|keep|archive|back|record|history|snapshot|version|retain|original|restore|revert|previous",
}

# Compact cues that often appear when negotiating a deliverable over several turns.
_MORE = {
    "pilot": (
        r"先.{0,12}(?:短训|小模块|小规模|小批|抽几|一小|单独跑)|(?:跑通|可行|效果好|没问题).{0,8}(?:其余|剩下|扩大|全量)|"
        r"\b(?:if (?:it|that|this) works.{0,30}(?:rest|others|continue)|"
        r"before (?:we |you )?(?:commit|approve|deploy|roll out|do the rest)|"
        r"(?:swatch|mockup|sample page) .{0,45}before)\b|"
        r"先.{0,12}(?:试[一上下做跑用演拍遍]|跑通|小批|抽[取几]|少量|小部分|小试|跑(?:一|两|三|个).{0,7}看看)|"
        r"(?:行得通|合格|确认效果|稳了|成功|满意|顺利|可行).{0,6}再.{0,8}(?:全|扩大|剩|铺|放量|其他)|"
        r"\b(?:pilot it|sample run|first (?:try|test)|(?:try|test|start with) .{0,28}before|"
        r"before (?:scaling|rolling|expanding)|see how .{0,16}goes first)\b",
        r"直接.{0,6}(?:一起做|一次做完)|整.{0,6}一次.{0,5}完|"
        r"(?:不|别|省去|略过|跳过).{0,6}(?:小样|样张|打样|预演|试[水做点印跑拍演]|小批|小范围)|"
        r"(?:直接|一开始就).{0,8}(?:整批|一次跑完|全部|全套|全面|所有)|"
        r"\b(?:no|skip|without|forget) (?:any |the |a )?(?:dry[- ]run|test batch|test run|trial|pilot|prototype)\b"),
    "compare": (
        r"(.{1,6})(?:快|便宜|方便|好用|合适|划算)还是.{1,14}(?:快|便宜|方便|好用|合适|划算)|"
        r"对照实验|对照组|相较于|参照组|横向测评|(?:拿|用).{0,15}(?:做|当|作)基线|并排.{0,6}(?:看|算|摆|放)|"
        r"\b(?:stacks? up against|differences? (?:with|from)|weigh .{0,20}against)\b|"
        r"比一比|比比看|相同条件|同一(?:套)?(?:指标|标准|口径|数据).{0,10}(?:评|测|看|跑)|"
        r"(?:两者|这俩|两个|这几.{0,4}).{0,10}(?:区别|差别|差在哪|哪个更|谁更)|"
        r"\b(?:how (?:do|does) .{0,25}(?:differ|stack up)|head.to.head|under the same conditions|"
        r"which (?:one|would you) .{0,18}(?:prefer|choose|recommend)|compare .{0,36}against)\b",
        r"(?:不必|无需|不用|不要|别).{0,15}(?:一起比|再比|挨个比|相比|横向比|比来比去)|"
        r"(?:别|不必|不要|不做|不用|无需|跳过).{0,6}(?:对照|比一比|比[了来]|横向|列优缺点|列利弊)|"
        r"\b(?:no|skip|without) (?:a |the |any )?(?:comparison|comparisons|trade.offs|alternatives)\b"),
    "preserve": (
        r"(?:只|就)(?:改|动|换|调).{1,14}(?:一处|这一|那一|一下|那句|那行|部分|那段)|其他.{0,10}一字别[碰动]|"
        r"只(?:换|改动|修改|调整|编辑|替换|纠正|修订)|仅(?:修复|更换|替换)|单改|仅限于|"
        r"\b(?:[a-z]+-only (?:edit|rule|change|revision)|limit .{0,12}changes to|"
        r"keep everything else|touch nothing (?:else|outside))\b|"
        r"(?:只在|只把|仅把).{1,16}(?:改|换|动|修|调)|(?:别的|别处|其它|余下|剩余|其余|其他).{0,8}(?:照原|不碰|不改|别改|别管|勿动|别动|别碰|保留)|"
        r"(?:其[余他]|正文|内容|结构|格式|逻辑|措辞|布局|原文|其他地方).{0,6}(?:保持不变|原封不动|不要动|不要碰|不许动|别碰)|"
        r"\b(?:only .{0,14}(?:needs? (?:changing|fixing)|should change)|nothing beyond|"
        r"(?:fix|change|edit|adjust|touch|correct) just|keep .{0,22}as.it.is|leave the rest)\b",
        r"整体重[写构做]|(?:全部|整份|整篇|整章|整段|全文).{0,6}(?:重新|改写|重写|重排|重做)|全盘重做|"
        r"\b(?:start (?:again|afresh|from zero)|rewrite .{0,20}entirely|redo .{0,24}from scratch)\b"),
    "triage": (
        r"还差.{0,9}(?:什么|哪|多少)|哪些.{0,10}(?:不妥|没交代|卡住|拦住)|"
        r"(?:余下|剩余|剩下).{0,6}(?:事项|问题|任务|实验)|"
        r"\b(?:gap (?:list|ranking|assessment)|rank .{0,16}(?:issues|gap|gaps|problems|risks)|"
        r"worst (?:offenders|problems) first|(?:steps|items|changes|things|points) (?:we|I).{0,8}missed|"
        r"which missing .{0,20}(?:need|matter))\b|"
        r"(?:哪些|哪几|还有什么|有无|有没有|是否有|哪[里儿]).{0,14}(?:要[补改修]|必[须要改补]|没[有做补完]|"
        r"需[要补改]|可选|得补|落下|缺|漏|值得改|可以不|已[经完]|优先)|(?:查|找|列|挑|标).{0,12}(?:缺口|遗漏|漏项|漏掉|没覆盖|未完成|待修|没改|待改|缺失|必需|必须改|优先修)|"
        r"还[差缺漏](?:哪|什么)|按.{0,5}(?:严重程度|紧急程度|优先级).{0,6}(?:排|列|分)|"
        r"\b(?:what (?:else |still )?(?:needs|remains|is missing|is left|is outstanding)|"
        r"which .{0,30}(?:matter|necessary|unresolved|can wait|are left|are mandatory)|"
        r"(?:find|flag|spot|list) .{0,22}(?:omissions|blockers|gaps|loose ends|missing|incomplete))\b",
        r"(?:别|不用|无需).{0,6}(?:列缺项|列问题|盘点缺项)|直接.{0,10}(?:改到|补上|补好|填好|补齐)|"
        r"(?:别|不必|不用|无需|跳过|省去).{0,8}(?:排查|盘点|优先级|列.{0,4}(?:问题|清单)|查漏|分轻重)|"
        r"(?:直接|马上).{0,5}(?:改好|修好|改掉|修掉|改完|修完|全改)|\b(?:just (?:fix|patch) it|fix them all|skip .{0,12}triage)\b"),
    "precision": (
        r"逐(?:条|项|行|笔|个).{0,10}对一遍|(?:原始|原文|单据|记录).{0,12}(?:抽查|复核|复算)|"
        r"\b(?:where .{0,26}(?:comes?|came) from|point .{0,15}to .{0,24}(?:page|source|reference))\b|"
        r"(?:真机|实际环境|本地|现场).{0,12}复现|复现.{0,6}(?:一遍|错误|故障)|"
        r"(?:检查|查一?下|查查|确认|核对).{0,15}(?:是否|能否|总额|总数|一致|相符|正确|属实)|"
        r"(?:重新|再|手动)算一遍|重新计算|测.{0,9}(?:数值|指标|结果|误差)|"
        r"\b(?:plug .{0,15}back into|make sure .{0,18}(?:works|matches|correct|adds up)|"
        r"confirm (?:the |each )?(?:figures|dates|claims|numbers)|test it (?:on|against))\b|"
        r"查验|复查|核对.{0,14}(?:原文|原始|出处|准确|一致|格式|是否正确|无误)|逐[项条一笔].{0,4}核[实对]|"
        r"(?:附|标|写|带|给|列|提供|注明|贴).{0,9}(?:来源|证据|出处|页码|凭证|数据依据|原文|测试结果|验证结果)|"
        r"能否.{0,10}(?:查证|证实)|有[没无]有?.{0,8}(?:依据|证据|出处)|"
        r"\b(?:check (?:that|whether|against)|cross.reference|confirm .{0,25}(?:accuracy|correct|against)|"
        r"(?:attach|include|cite|supply|give|show) .{0,22}(?:exact pages?|page numbers?|source|citation|proof|test results?))\b",
        r"(?:不用|无需|别).{0,8}(?:翻原始|找证据|测量|核查)|"
        r"\b(?:don['’]t bother (?:checking|measuring|verifying)|a guess is (?:fine|enough))\b|"
        r"(?:不必|免|无需|不用|别|跳过).{0,6}(?:查证|复查|核对|证明|引用|核实|找出处|给依据|列出处|验证)|"
        r"\b(?:skip|without|no need (?:to|for)) .{0,18}(?:checking(?! in\b)|verify|proof|citation|source)\b"),
    "brevity": (
        r"\b(?:boil|cut|trim|pare) .{0,18}down to\b|"
        r"限.{0,5}(?:字|行|句)|(?:只|就).{0,5}(?:重点|要点|说结论|说结果|给结论|核心|概要)|"
        r"(?:压[到缩]|缩到|精简到|用|控制在|写成|别超过|不要超过).{0,6}[一两二三四五六七八九十百\d]+(?:条|点|句话|句|字|行)|"
        r"\b(?:tl;dr|in (?:a |one )?sentence|short and sweet|just the gist|as short as possible|"
        r"(?:up to|no more than|in|under|within) (?:a|one|two|three|four|five|\d+) (?:sentences?|words?|bullets?|lines?))\b",
        r"详细点|展开说|讲细|写细|从头到尾.{0,6}(?:讲|说)|每一步.{0,8}(?:解释|写清|展开)|"
        r"\b(?:in full detail|spell out .{0,16}step|explain each step|all the details)\b"),
    "reference": (
        r"\buse .{0,30}as (?:a |the |your )?(?:model|pattern|style guide)\b|"
        r"(?:结构|排版|风格|布局|语气|文风|版式|摆法).{0,5}(?:照|学|跟|参考|模仿)|"
        r"按.{0,12}的(?:排版|格式|文风|布局|配色)|"
        r"\b(?:same style (?:instruction|as)|(?:do|write|make) .{0,16}the way .{0,20}(?:sample|example)|"
        r"(?:example|template|reference) .{0,22}(?:opens|starts|ends))\b|"
        r"(?:仿照|效仿|照搬|沿用|按|照|参考|模仿|跟).{0,20}(?:范例|样本|样稿|样例|例文|上版|上一版|示例|范文|原稿).{0,12}(?:写|画|做|排|设计|风格|格式|语气|布局|结构)|"
        r"\b(?:follow|use|keep|take|mirror) .{0,28}(?:sample|example|reference|previous) .{0,18}(?:format|layout|style|structure|tone)\b",
        r"(?:别|不要|不用|不必|无需).{0,5}(?:照.{1,16}(?:语气|风格|写法|样子)|再学)|"
        r"\bsteer clear of .{0,20}(?:tone|template|style|format)\b|"
        r"(?:别|不要|不用|不必|无需).{0,6}(?:参照|借鉴|仿照|模仿|沿用|套用)|自己的风格|"
        r"\b(?:ignore|discard|avoid|without) .{0,15}(?:example|sample|template|imitating|copying)\b"),
    "reuse": (
        r"(?:下|后)一[期批次].{0,5}(?:也能|还能|可以再)(?:跑|用)|"
        r"(?:每|以后|后面).{0,12}换.{0,8}就能用|其他.{0,8}也能用|能替换的空位|"
        r"通用(?:流程|底稿|表格|脚本|工具)|也能照搬|"
        r"\b(?:can run on future|repeatable|for (?:later|repeated|future) use)\b|"
        r"做成.{0,12}(?:模板|手册|工具|脚本|流程|速查表)|(?:下次|以后|今后|每次).{0,12}(?:套用|直接用|直接拿|复用|只需|只要|不用重|重复用)|"
        r"(?:方便|便于|能|可).{0,8}(?:复用|重复使用|反复用|多次使用)|"
        r"\b(?:use (?:it |this )?again|turn .{0,24}into a template|reuse .{0,20}next time|"
        r"template (?:for future|that|i can)|(?:every|each) .{0,14}without .{0,10}starting)\b",
        r"(?:别|不用|无需|不要).{0,10}(?:反复|重复|长期)(?:套用|使用|用)|"
        r"\b(?:no need to|don['’]t) (?:build|turn|make) .{0,40}(?:guide|template|system|reusable)\b|"
        r"用一次就(?:行|够)|这次用完|(?:不用|别|不要).{0,6}(?:封装|固定格式)|"
        r"(?:不用|别|无需|不要).{0,10}(?:通用|模板|复用|做成工具)|(?:只|就)(?:用|做|管|为)(?:这一次|这次|这回)|"
        r"\b(?:single.use|just for (?:today|this one|this time)|no (?:need for a )?template)\b"),
    "handoff": (
        r"不(?:需要|用)我.{0,6}(?:挨个|逐一|逐个|反复|每次).{0,3}(?:确认|批|同意)|"
        r"\b(?:your call|without checking in|you decide|without asking me)\b|"
        r"你.{0,4}(?:挑好|看着办|决定后).{0,5}(?:直接|继续)|(?:自己|自行).{0,5}(?:定|选).{0,6}(?:做完|推进|搞定)|"
        r"\b(?:finish .{0,24}(?:yourself|however you think best)|use your (?:judgment|judgement|discretion)|"
        r"do what you think (?:is )?best|you (?:can )?make the call)\b|"
        r"自行推进|自己决定|自主(?:完成|处理|执行|推进|迭代)|不用.{0,6}(?:打扰|请示|等回复)|"
        r"(?:别|不要|不用|无需).{0,8}(?:中途|每步|逐步|反复).{0,6}(?:问|确认|停)|"
        r"\b(?:on your own|without (?:further )?(?:approval|asking|interrupting)|do not pause|"
        r"work (?:through|until) .{0,12}(?:done|finished)|no check.ins)\b",
        r"(?<!不用等)(?<!不要等)(?<!无需等)我.{0,6}(?:确认|批准|点头|同意).{0,6}(?:之后|才|再)|等我.{0,8}(?:回复|审完|看完|说可以)|"
        r"\b(?:my (?:okay|sign.off|go.ahead) before|once i approve|until i (?:approve|confirm))\b|"
        r"(?<!不用)(?<!无需)(?<!不要)(?<!别)(?:等|待).{0,6}(?:批准|确认|同意|点头|看过|审核).{0,6}(?:再|后|才)|"
        r"(?:先|暂时|现在).{0,5}(?:别动手|别执行|停一下|停在|暂停|不要动手)|(?:执行|动手|发布|修改)前.{0,6}(?:问我|让我|确认)|"
        r"\b(?:pause|stop|wait) (?:here|there|until|for (?:my|me)|before|after)|\b(?:get|need) my approval\b"),
    "tools": (
        r"(?:还有人|一直有人).{0,5}(?:修|管|更新|维护)|(?:几年|好久|长期).{0,4}没人.{0,4}(?:发版|更新|维护).{0,7}(?:别|不选|排除)|"
        r"普遍.{0,4}(?:在用|使用)|有人管的|"
        r"\b(?:regular patches|still (?:get|getting|gets) (?:fixes|updates|bug fixes|patches)|"
        r"most .{0,16}(?:teams|devs|users|developers) .{0,16}(?:know|use)|recently updated)\b|"
        r"(?:星数|收藏数|社区|用户|下载量|活跃度|更新).{0,6}(?:靠前|多的|高的|活跃|频繁|优先)|"
        r"优先.{0,12}(?:人气|社区|活跃|近期更新|维护中)|"
        r"\b(?:well.maintained|actively supported|community activity|active maintenance|lots of stars|"
        r"(?:high|highest|large) .{0,12}(?:star count|user base|community))\b",
        r"(?:用户|下载|活跃|维护|更新|热度|星数|人气|stars?).{0,10}(?:无所谓|不在意|不重要|不管)|"
        r"\b(?:don['’]t care|doesn['’]t matter).{0,20}(?:active|stars|updates|users|popular)\b|"
        r"(?:不看|忽略|别管|不考虑|不关心|不要按).{0,10}(?:维护|星数|星标|热度|人气|更新|下载量|star)|"
        r"\b(?:ignore|disregard) .{0,14}(?:maintenance|downloads|stars|activity|popularity)\b"),
    "archive": (
        r"(?:原文件|修改前|改之前).{0,12}(?:备一份|备份|留底)|"
        r"(?:打包|打个包|拷贝|复制).{0,8}(?:留|存|备份)|留一套|留一份.{0,12}(?:原稿|原图|旧|之前)|"
        r"(?:保留|保存|存下|留着|留一份|备份).{0,12}(?:原[件稿版]|修改前|历史|快照|副本|初稿|旧[稿版档]|记录)|"
        r"(?:原[件稿版]|修改前|旧[稿版档]|初稿).{0,10}(?:留一份|别删|留着|保留|存一份)|"
        r"\b(?:retain|keep|save|make) .{0,20}(?:backup|snapshot|old version|revision log|untouched copy)\b",
        r"(?:不用|别|无需|不要|禁止).{0,6}(?:留底|留档|保留|存档|存副本|备份|保存|留副本)|只(?:保留|留).{0,5}(?:终稿|最终|最新版)|"
        r"\b(?:overwrite .{0,15}original|keep (?:just|only) .{0,12}(?:final|latest)|discard .{0,14}versions?)\b"),
}
_COMPILED = {k: tuple(re.compile(p, re.I) for p in pair) for k, pair in _MORE.items()}


def cues(text):
    """Keep source-relative match objects. Never draw evidence from a quotation."""
    if INDIRECT.search(text) or _STATUS.fullmatch(text):
        return {}
    visible = mask(text)
    out = {}
    for start, stop in clauses(visible):
        piece = visible[start:stop]
        if _HISTORY.search(piece) or _META.search(text[start:stop]):
            continue
        for key, (positive, contrary) in _COMPILED.items():
            for side, pattern in (("limits", contrary), ("labels", positive)):
                for hit in pattern.finditer(visible, start, stop):
                    if text[hit.start():hit.end()] != hit.group():
                        continue
                    if side == "labels" and _NEG.search(visible[start:hit.start()]):
                        continue
                    out.setdefault((side, key), hit)
                    break
    return out


def uncertain(row, hit, side, key):
    text = row["text"]
    if _STATUS.fullmatch(text):
        return "简短确认或询问进度"
    if _META.search(text) and len(text) < 100:
        return "可能在讨论用语本身"
    if side == "labels" and key == "archive" and re.search(
            r"系统版本|(?:查|翻)原始记录|back into the original", text, re.I):
        return "可能只是在谈论已有记录"
    if side == "labels" and key == "brevity" and re.search(
            r"\b(?:have the gist|line (?:chart|graph|drawing))\b", text, re.I):
        return "表达可能是描述对象"
    if side == "labels" and key == "triage" and re.search(r"别再列|不用列|不要列", text):
        return "可能在否定列清单的要求"
    if side == "labels" and key == "reuse" and re.search(
            r"(?:不用|别|无需|不要).{0,10}(?:模板|反复套用|重复使用)|\b(?:no need to|don['’]t) (?:build|make|turn)", text, re.I):
        return "可能在拒绝可复用的方案"
    if hit["method"] == "vector":
        if _HISTORY.search(text) and not re.search(r"(?:请|先|再|之前先|帮我|麻烦|务必|改之前)", text):
            return "可能在陈述过去的情况"
        # Topic vocabulary is incomplete. Apply it only in the narrow band
        # above the positive cutoff. Ridge scores are not probabilities.
        if (side == "labels" and hit.get("strength", 0) < 0.38
                and key in _VECTOR_TOPIC and not re.search(_VECTOR_TOPIC[key], text, re.I)):
            return "缺少能支撑该类推断的明确线索"
    if side == "labels" and key == "compare" and re.search(r"我(?:自己|来|再来).{0,3}(?:对比|比较)", text):
        return "用户计划亲自比较"
    return ""


_BACK = re.compile(
    r"^.{0,14}(?:按|照|沿用|按照)(?:我)?(?:上(?:一条|一轮)|刚才|前面|上一句)(?:的)?"
    r"(?:说的|所说|所述|步骤|要求|标准|方式|规则|办法|做法|指示)|"
    r"^(?:please )?(?:use|repeat|follow|apply) (?:the )?(?:previous|last|same) (?:steps?|instructions?|criteria|process)\b", re.I)


def echoes(row, previous, current):
    text = row["text"]
    if (not previous or len(text) > 100 or mask(text) != text or _CANCEL.search(text)
            or INDIRECT.search(text) or _META.search(text)):
        return
    match = _ECHO.search(text) or _BACK.search(text)
    if not match:
        return
    taken = {key for _, key in current} | {"archive", "handoff"}
    for axis, hit in previous.items():
        if (axis[1] not in taken and hit["method"] in ("rule", "cue")
                and hit["source"] == row["source"]):
            current[axis] = dict(window(row, match), method="context", previous=hit)


def refine(events, base):
    indexed = defaultdict(dict)
    for axis, entries in base.hits.items():
        for h in entries:
            indexed[h["ref"]][axis] = h
    kept = {axis: [] for axis in base.hits}
    waiting = {(x["evidence"]["ref"], x["side"], x["key"]): x for x in base.pending}
    previous = {}
    for row in events:
        ref = row["ref"]
        current = {a: h for a, h in indexed[ref].items() if h["method"] != "context"}
        extra = cues(row["text"])
        for axis, match in extra.items():
            side, key = axis
            opposite = ("limits" if side == "labels" else "labels", key)
            if opposite in current and side == "limits" and key in ("reference", "tools", "triage"):
                yes = current[opposite]
                pos = yes["start"] + yes["index"]
                if match.start() <= pos < match.end():
                    del current[opposite]
            if opposite in current and current[opposite]["method"] == "vector":
                del current[opposite]
            if opposite in current and side == "labels":
                continue
            if axis not in current or current[axis]["method"] == "vector":
                current[axis] = dict(window(row, match), method="cue")
        session = row["session"]
        echoes(row, previous.get(session), current)
        previous[session] = {}
        for (side, key), hit in current.items():
            why = uncertain(row, hit, side, key)
            if why:
                waiting[ref, side, key] = dict(key=key, side=side, why=why, title=_TITLES[key], evidence=hit)
            else:
                kept[side, key].append(hit)
                previous[session][side, key] = hit
                waiting.pop((ref, side, key), None)
    return ProfileDecisions(base.engine, base.training_sha256, kept, list(waiting.values()))
