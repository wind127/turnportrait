"""Additional bilingual turn-level cues, with offsets in the original request.

Keep both directions of each axis in the same matcher as the short forms. This
lets a refusal such as "skip the trial run" cover the embedded positive phrase.
Do not infer a refusal from a missing cue or infer permission from a topic.
"""

from dataclasses import replace
import re

from .analysis import INDIRECT, SIGNALS
from .language import clauses, mask, matches


# Each pair is (support, explicit limit). Quantities must be tied to their use:
# a sample size, a community metric or a requested output budget, for example.
_EXTRA = {
    "pilot": (
        r"先(?:拿|挑|选|取|用).{1,12}(?:跑一下|试试|试用|试做|测一下)|先试[剪转印拍写做编一]|先.{0,8}(?:小班|小块|一小段)|\b(?:piloting|trial the|(?:try|trial|test) .{0,32}(?:on|with) (?:one|just|a few)|before doing the rest|see how .{0,15} goes before)\b|"
        r"试[播印水点投色]|(?:挑|选|取|拿)几.{1,10}(?:跑跑看|试试看)|试用后再|内测|只做一点|先.{0,8}(?:小范围|拿一[件桌间]|铺一间|过一个|两屏|试用|跑一[天周遍])|打个?样|"
        r"探探路|先.{0,14}(?:小样|样稿|样张|打样|试一[试下]|试试|试个|跑一遍看看|试手)|"
        r"(?:先|起步|第一轮).{0,9}(?:前|头|首|一小|[一两三\d]).{0,5}(?:条|页|张|份|家|台|段|批|个|组|天).{0,9}(?:看|试|测|跑|过一遍|摸底)|"
        r"(?:没问题|过关|满意|可行|顺利|跑通|效果好|确认.{0,5}合适).{0,5}再.{0,8}(?:扩大|全|剩下|其他|其余|推广|铺开|上线|批量|大批|整)|"
        r"\b(?:give it a go on|scale (?:it |this )?down for a (?:test|trial|tasting)|expand from there|"
        r"make a dummy .{1,24}before|mock up a single|(?:start with|do just|get just) .{0,28}(?:first|to see)|"
        r"test the waters|dip (?:a|our|my) toe in|start with (?:just |only )?(?:a handful|the first \d+|a couple|"
        r"a fraction)|"
        r"(?:try|test|run|pilot|process) .{0,22}(?:a handful|a couple|a fraction|[1-9]\d? (?:entries|records|rows|"
        r"pages|users|files)) first|"
        r"(?:if|once) .{1,22}(?:works|checks out|passes|looks good|goes well).{0,22}(?:rest|scale|expand|roll out)|"
        r"(?:trial|sample|test|limited) (?:batch|version|pass|rollout)|(?:before|then) (?:we )?(?:scaling up|"
        r"rolling out|processing the rest))\b",
        r"直接.{0,5}(?:整本|全员)|(?:不分|不设|不经|省掉|免去|取消|跳过|不[用做要]|(?<![类区分辨级特识个差告性])别).{0,6}(?:试[水点铺印标播]|体验局|几张试|打样|小样|试一|试试|预演|抽样|分批)|"
        r"(?:without (?:making |doing )?a (?:dummy|tasting batch))|(?:一[口次]气?|一上来|一开始|开局|第一[轮批遍]).{0,8}(?:全量|全[部集套]|整[批套本]|所有)|"
        r"(?:全量|整批|全套|全[部文]).{0,6}(?:一次跑完|一次到位|一把跑完|一起上)|"
        r"\b(?:leave the trial out|straight (?:into|to) (?:production|the whole|all)|(?:process|run|roll out|"
        r"launch|deploy|apply) .{0,22}"
        r"(?:everyone|everyone at once|whole|full|entire|every|all).{0,26}(?:immediately|from day one|"
        r"from the start|in one go|on day one|now)|"
        r"(?:no|skip|bypass|forget) (?:the |a )?(?:proof of concept|mock[- ]up|small[ -]scale|smoke test|"
        r"test (?:batch|clip|tile|sample)|test phase|testing the waters|trial run|staged rollout))\b",
    ),
    "compare": (
        r"并排.{0,5}(?:算|看|比)|放一[块起].{0,3}比|对照.{0,5}(?:两|三|这[几个])|哪[条种个款].{0,8}(?:省钱|合算|划算|划得来|省心)|\b(?:head[- ]to[- ]head|part company on|(?:or|vs) .{0,32}(?:be |is )(?:easier|cheaper|faster|safer|more|less))\b|"
        r"(?:摆|放|排)在一[块起].{0,5}(?:说|讲|看|评)|分别(?:评|会)|各有什么(?:表现|让人)|哪[条项家个种款]更|按.{1,12}排一排|并排写|每个.{0,4}的得失|比一比|比比看|"
        r"掰扯.{0,6}(?:优劣|得失)|孰[优强]|[有哪]什么(?:不同|区别|差别)|有[何啥]区别|"
        r"差在(?:哪|什么)|(?:两者|二者|这两|两种|两个).{0,10}(?:怎么选|选哪个|哪个好|各有|差别|不同|区别|差距)|"
        r"(?:哪个|哪款|哪种|谁).{0,5}(?:划算|占优|胜出|靠谱|合适|强|好)|取舍.{0,4}(?:理由|依据)|"
        r"(?:同一|相同).{0,8}(?:条件|标准|口径|维度|张表).{0,9}(?:评|测|排|看|衡量)|各(?:自)?(?:有什么|有何|有哪些).{0,6}(?:优势|好处|得失)|"
        r"\b(?:gain and (?:give up|lose)|put .{1,22} up against|options together|give up with each|"
        r"on equal footing|(?:merits|benefits) of each|how each (?:one|option) changes|both on the same axes|"
        r"where .{1,8} diverge|contrast (?:the|both|these|my)|weigh .{1,26} against|which .{1,24} (?:wins|"
        r"costs less|is (?:faster|cheaper|safer))|"
        r"what (?:sets|distinguishes) .{1,30} (?:apart|from)|how (?:do|does) .{1,28} (?:stack up|differ|measure up)|"
        r"(?:upsides? and downsides?|strengths and weaknesses|pluses and minuses|for and against|"
        r"head[- ]to[- ]head|same yardstick))\b",
        r"(?:(?<![类区分辨级特识个差告性])别|不[必用要]|无需|免去|省[掉去]|免得|跳过).{0,6}(?:比较|横评|横向测试|两案分析|比[了比一]|并排|权衡|列.{0,5}(?:差异|利弊|"
        r"备选)|分析.{0,4}(?:利弊|优劣)|看其他)|"
        r"只给一个推荐|别拿.{1,10}来比|(?:比较|对比|横评|差异|优劣|利弊|其他选项).{0,4}(?:不用|不必|略过|免了|省了)|"
        r"\b(?:spare me|skip|no|without|don['’]t|do not).{0,18}(?:side.by.side|alternatives|weighing|weigh up|"
        r"other options|contrasting|head.to.head|ranking)|"
        r"\b(?:only want your choice|(?:just|only) (?:pick|name|recommend|tell me) (?:one|the winner|your pick|the best))\b",
    ),
    "preserve": (
        r"只(?:删|统一|去掉|补|校正|挪|修正|替换)|一(?:个)?字.{0,4}(?:别|不|不能).{0,2}(?:变|改|动)|(?:其他|剩下|其余).{0,8}(?:原位|保留|留着)|\b(?:(?:fix|correct|touch|alter|revise|update|adjust|modify) only|(?:alter|touch|change|edit) nothing else|(?:everything else be|hands off the rest)|(?:deletions|corrections|repetitions) only|keep the scope (?:down )?to|without (?:adjusting|altering|changing|touching))\b|"
        r"小修(?:就好|即可|一下)|别大动干戈|(?:去掉|修好|改掉)就成|一律照旧|改动越少|尽量留原|句子先别拆|原样留着|只把.{0,8}(?:换掉|改|调整)|仅调|只在必要|就够了.{0,8}别|"
        r"只(?:需|要|能|允许).{0,5}(?:改|动|修|替换|调整|润色)|"
        r"(?:修|顺一顺|润色|换|改|补|动).{1,14}(?:就收手|就别动了|就到这里|即可.{0,2}其余)|"
        r"(?:其[余他它]|剩下|原稿|正文|格式|结构|措辞|语序|排版).{0,6}(?:原封不动|照原样|照抄|不碰|不改|别碰|别改)|"
        r"原封不动|一字不[动改]|一个字也?别动|别碰(?:正文|其[余他它]|其他地方)|"
        r"\b(?:bare minimum to (?:edit|tidy|fix)|touch only|copyedit only|without touching|tiny touch.up|"
        r"smallest possible (?:adjustment|change)|changes as local|just fix (?:the )?(?:typos?|misspellings?)|"
        r"(?:edits?|changes?|fixes?|corrections?|revisions?) (?:strictly )?(?:limited|confined) to|"
        r"(?:limit|restrict|confine) .{0,22}(?:changes?|edits?|patch|corrections?) to|"
        r"(?:typos?|punctuation|spelling|grammar|formatting|the date|the title) only|nothing else (?:should |is to )?change|"
        r"(?:leave|keep) .{0,32}(?:as (?:it|they) (?:is|are|stands?)|exactly as|verbatim)|"
        r"(?:don['’]t|do not) (?:touch|edit|alter|rewrite|rephrase) (?:anything else|the rest|the (?:body|wording|"
        r"structure|layout|text)))\b",
        r"(?:全都|全[文篇部套]|整个|整[个份篇本段]|通篇|彻底|完全).{0,8}(?:换个写法|改写|翻新|换掉|重来|重排|重组|重整|推翻|重做)|"
        r"全部重译|从头(?:设计|来)|重新.{0,5}一整套|另写一[版份篇]|从零(?:开始|写|做)|不必.{0,5}(?:保留原|沿用原稿|拘泥于原)|"
        r"\b(?:(?:recast|recut) the entire|(?:rewrite|rework) .{0,18}(?:entirely|in full)|completely reinvent|"
        r"clean slate|blank (?:page|slate|canvas)|start (?:again|afresh|fresh)|scrap (?:this|the) (?:draft|version)|"
        r"(?:rewrite|replace|rework|restructure|revamp) (?:the )?(?:entire|whole|everything|all|completely)|"
        r"(?:entirely|completely|fully) (?:rewrite|rework|restructure)|no need to (?:keep|"
        r"preserve) (?:the )?(?:original|current))\b",
    ),
    "triage": (
        r"非.{1,4}不可的|最该(?:补|改|修)|(?:哪个|哪些).{0,5}(?:空白|问题|毛病|缺陷).{0,6}(?:值得|要紧|优先)|\b(?:flag .{0,25}holes|(?:biggest|remaining) (?:issues?|gaps?|holes?|risks?)|(?:are|is) still missing|what could still (?:block|sink|derail))\b|"
        r"(?:哪些|有什么|还有什么|哪几|哪[里儿]).{0,12}(?:最急|会挡|返工|得赶在|非.{1,5}不可|要补|得改|要修|不全|欠缺|没做|没补|没完|没写|没解决|不到位|没到位|会卡|卡住|缺口|漏洞|过不了)|"
        r"(?:挑.{0,6}(?:不改就|耽误事)|漏了什么|漏没漏|缺什么|缺了什么|少了什么|有[啥何]漏|还差什么|差哪几|还有哪.{0,7}没)|"
        r"(?:列|标|盘点|看看|找出|整理|梳理).{0,14}(?:必[做改修补]|可选项|缺口|阻塞|卡点|卡住|未解决|没落地)|"
        r"(?:必须|必[改修做补]|非改不可|硬伤).{0,10}(?:可选|能缓|可缓|可不|锦上添花|再说|以后)|"
        r"\b(?:what .{0,36}(?:need to fix|unfinished|still missing)|what(?:['’]s| is| are| could| would| can|"
        r" might| did| have| do)? .{0,24}(?:(?:needs?|has) to be (?:fixed|addressed)|loose ends|blocking|"
        r"holding .{1,5} back|missing|unfinished|incomplete|hold .{1,6} up|stands? in the way|fell through the cracks)|"
        r"(?:anything|something|anything else) (?:crucial )?(?:still )?(?:missing|left|outstanding|we missed)|"
        r"(?:find|flag|point out).{1,20}(?:forgotten|issues|unfinished)|where are the gaps|which .{1,26}(?:block|"
        r"can wait|must|need fixing|are essential)|nice[- ]to[- ]haves?|showstoppers?|"
        r"(?:list|flag|identify|spot|find|prioriti[sz]e|highlight|point out) .{0,24}(?:unresolved|incomplete|"
        r"left to do|open items?|oversights?|weak spots?))\b",
        r"(?:(?<![类区分辨级特识个差告性])别|不用|不必|不要|不需要|无需|免去|省去|跳过).{0,10}(?:挑问题|缺项分析|诊断|报问题|列毛病|列问题|列单|找问题|找茬|分[类级]|"
        r"区分.{0,4}(?:轻重|缓急|优先)|查[缺漏]|清点|列.{0,6}清单)|"
        r"直接.{0,9}(?:修好|改掉|补进|补齐|补上|动手修|解决|更正)|"
        r"\b(?:skip|no|without|bypass|don['’]t|do not).{0,22}(?:inspection report|problem list|checklist|inventory|"
        r"prioriti[sz]|listing|issue list|list of (?:problems|issues|gaps)|diagnosis)|"
        r"\b(?:just (?:correct|resolve|repair|patch)|(?:correct|repair|patch|resolve) .{1,25} (?:directly|right away))\b",
    ),
    "precision": (
        r"查实|(?:要有|得有|附带|标清).{0,6}(?:出处|证据|依据|来源)|哪[本一].{0,7}哪一?页|复算|逐[笔一条项个].{0,4}核对|\b(?:check .{0,20}(?:specs|numbers|figures|facts|dates)|(?:sources?|records?|lines?) .{0,12}back .{0,10}up|verify against)\b|"
        r"(?:证据|出处|依据|数据来源|原始数据|来源链接).{0,6}(?:给出|在哪|哪里|是什么|给我|附上|列出|标出|写明|标清)|"
        r"(?:说法|数字|结论|数据|判断|引文|引用|年份|日期).{0,8}(?:哪.{0,3}(?:来|出|查|找)|有据可查|靠谱吗|准确吗|对不对|能查到|是真的吗)|"
        r"引用.{1,12}(?:支撑|佐证|证明)|给我作证|代回.{0,4}验|核一核|印证|核准|坐实.{0,7}说法|(?:独立|实际|交叉)验证|(?:原始|原文).{0,8}对一[下遍]|"
        r"用.{0,5}(?:说明书|原文).{0,8}回答|(?:有没有|有啥|有什么|拿什么|用什么|有何|给我|请给|带上|标出|标清|标注).{0,8}(?:依据|证据|来源|出处|页码|原文链接)|"
        r"(?:跑|执行|做).{0,8}(?:测试|用例|检查).{0,10}(?:结果|通过|报告|给我看)|"
        r"\b(?:show .{0,20}(?:output|how .{0,10}(?:established|confirmed|verified))|(?:tie|"
        r"link) .{0,26} to a primary source|(?:quote|cite) .{1,18}records|(?:reconcile|confirm) .{0,19}against|"
        r"test the result on|track down .{1,24}to confirm|check .{1,24}before you answer|"
        r"where (?:exactly )?(?:does|did|do|is|was|are|can) .{1,28}(?:come from|find|look .{1,6} up|published|"
        r"documented)|"
        r"back .{1,20} up with (?:a|the|data)|(?:back|support) .{1,24} (?:up )?with (?:a |the )?(?:source|data|"
        r"references?|links?|numbers?|figures?)|"
        r"(?:show|attach|send|provide|give|include|link to) .{0,26}(?:original (?:text|document|report)|"
        r"page numbers?|test results?|test output|raw (?:figures|data))|"
        r"how (?:can|do) (?:I|we|you) know .{0,15}(?:true|right|correct|accurate|works)|"
        r"recalculate .{0,24}(?:total|figure|amount))\b",
        r"(?:不用|不必|不要|不需要|无需|免去|略过|跳过|别).{0,9}(?:复[查核]|求证|查资料|查证|查原文|查来源|验收|跑测试|考证|审查|证据|出处|来源|依据|页码)|"
        r"免做验证|(?:出处|来源|核查|证据|依据|验证|核验).{0,5}(?:不考据|免了|省了|不用|不必|略过)|"
        r"\b(?:take .{1,22} (?:at face value|as given)|leave .{1,22}unchecked|take my word for it|"
        r"(?:skip|no|without|don['’]t|do not)\b.{0,22}(?:sanity check|checking(?! in)|verifying|validating|"
        r"substantiating|proof(?! of concept)|references|testing\b|check any records|recalculating|running tests|"
        r"cross.check|look .{0,8} up))\b",
    ),
    "brevity": (
        r"(?:[一二两三四五六七八九十百\d]+(?:行|句|字))(?:字|答复|说完|讲完|就好|足够|以内|写出|概括|说清|介绍|总结|说明)|(?:压|缩|控制)到.{0,4}字|(?:挑|拣).{0,5}(?:重点|要紧|重要).{0,3}(?:讲|说)|\b(?:bare bones|distill .{0,22}into|(?:one|two|three|five|ten|hundred|\d+)[- ](?:line|word|sentence|bullet)\b|(?:trim|cut|compress|reduce) .{1,25}to (?:a |one |two )?(?:page|minute|line|sentence))\b|"
        r"简述|短短.{0,3}句|抓重点|(?:只|就).{0,5}(?:提要|梗概|大意|要点|概要|干货|重点)|(?:别|不要).{0,5}(?:写长|长篇|太长|啰嗦|废话)|"
        r"(?:压|缩|浓缩)(?:成|到).{0,8}(?:一[小段句话条]|短|页|屏|行)|(?:精[简炼]|极简|简[明版]|短[版点些])|"
        r"一眼.{0,4}(?:看完|扫完|读完)|(?:电梯|[一二两三四五六七八九十百半\d]+[分秒]).{0,10}(?:讲完|说完|读完|念完|看完|看懂)|"
        r"(?:别超过|最多|不超|控制在).{0,6}(?:分钟|秒钟|秒|字|条|点)|"
        r"\b(?:(?:sum|wrap) (?:this|it|that) up|(?:a couple of|a few) (?:lines|sentences|words|bullets)|"
        r"just (?:the )?(?:essentials|highlights|key points|headlines|main points)|cut to the chase|bottom line only|"
        r"(?:pocket|bite[- ]sized|abridged|condensed|shorter|quick) (?:version|overview|recap)|elevator pitch|"
        r"(?:under|within|less than|no more than) (?:a|one|half a|\w+) (?:minute|seconds)|(?:\d+|"
        r"\w+)[- ]second (?:pitch|version|recap)|"
        r"(?:fit|fits|keep|limit) .{0,18}(?:single|one|a) (?:line|sentence|paragraph|tweet|screen|sticky note|"
        r"slide|commit line|text message))\b",
        r"细写|详尽|讲透|细讲|细到每|详解|长版|(?:写|讲|说|说得|讲得|写得)细|事无巨细|不[用必需].{0,5}(?:压缩篇幅|精简|简洁|简短)|"
        r"(?:完整|全面|深入|透彻|充分).{0,5}(?:讲解|说明|分析|阐述|展开|解释)|"
        r"\b(?:spell out .{1,24} in full|full (?:story|explanation|account|breakdown|description|picture)|"
        r"go into detail|all the details|"
        r"(?:make|keep) (?:this|it) (?:comprehensive|thorough)|don['’]t (?:skim|summari[sz]e|leave anything out)|"
        r"(?:thoroughly|exhaustively) explain|as much detail as|no (?:word|length) limit)\b",
    ),
    "reference": (
        r"跟.{1,12}(?:看起来|像|同一|一样|那样)|(?:字体|排版|风格|节奏|语气).{0,8}(?:跟|照|像|那样)|样[例品张].{0,5}那样|\b(?:same cloth as|(?:same|sample|reference) .{0,20}(?:layout|typeface|typography|visual style|format))\b|"
        r"(?:照|按|学学?|跟|循).{0,14}(?:样[张稿例]|示例|例[稿文]|范[文例]|模板|语气|文风|腔调|腔来|调子|笔触|色调|网格|布局|节奏)|(?<!通)用.{0,6}(?:样张|样例|范文|模板)|"
        r"(?:画|排|写|做|改|设计).{0,8}(?:那[个种股]|同[样款]|一样的).{0,4}(?:味[道儿]|感觉|调[子性]|风格|口[气吻]|质感|效果)|"
        r"模仿.{0,10}(?:那|这|上|前|第|原|我)|照着来|参照.{0,12}层次|(?:语气|口吻|风格)跟.{0,16}一样|(?:样例|示例).{0,8}一个系列|(?:画风|风格)靠|(?:借用|"
        r"借鉴|延续|沿袭|照搬).{0,10}(?:配色|笔触|节奏|布局|构图|调性|语调)|"
        r"\b(?:(?:echo|channel|capture|recreate|borrow) .{0,28}(?:wording|style|rhythm|cadence|colors?|colours?|"
        r"column widths|stitching|look|feel|palette|voice|pacing|tone)|"
        r"(?:look|sound|read|feel) like (?:the |my |this |that |it )?(?:attached|previous|last|belongs|sample|earlier|reference)|"
        r"part of the same series as|take your cue from|stylistically close to|same (?:[a-z]+ )?(?:feel|look|"
        r"rhythm|cadence|palette|mood|flavou?r) as|(?:take|use) (?:the )?(?:style|voice|look|layout|tone|rhythm) of|"
        r"(?:based?|pattern) .{1,20} on (?:the |my |this |that )?(?:sample|template|example))\b",
        r"另起.{0,5}版式|别跟着.{0,8}走|别照.{0,6}章|没用过的.{0,4}风格|(?:避开|抛开|别套|别学|不照|不要照|不要学|摆脱|跳出).{0,8}(?:那套|旧|样[张稿例本]|示例|"
        r"例[稿文子]|范[文例]|模板|原来|风格)|"
        r"(?:独立设计|新[的颖]?|换一?个|重新定|自己想).{0,8}(?:视觉风格|风格|版式|布局|样式|画风|笔调|口吻)|"
        r"\b(?:(?:new visual (?:identity|direction)|new look independent|(?:invent|create|dream up) a new (?:look|"
        r"style)|completely different (?:tone|style|voice))|(?:entirely|totally|completely|brand) new (?:style|"
        r"look|tone|voice|layout|design)|"
        r"(?:style|layout|voice|design|look) of your own|instead of following|(?:disregard|ignore|set aside|avoid|"
        r"depart from) (?:the |my )?(?:style|example|template|sample|reference))\b",
    ),
    "reuse": (
        r"通用.{0,6}(?:工具|脚本|程序|表格|模板|清单|函数|解析器)|(?:下次|以后|每周|每月|今后).{0,10}(?:只用|只要|只需|不用再|就能|再用)|\b(?:next (?:month|week|time|year) .{0,8}(?:just|only)|(?:each|every) .{0,16}without .{0,10}(?:redoing|repeating)|fill (?:it |in )?with .{0,22}(?:each|every))\b|"
        r"(?:每次|以后|日后|今后|下[次届回]|将来|后续|往后).{0,14}(?:还能|都能|能按|能用|可用|就能|换.{0,5}用|直接用|接着用|直接套)|"
        r"换.{0,6}就能(?:继续|接着)用|通用.{0,6}抽出|(?:能|可|方便).{0,5}(?:反复|重复|多次)(?:填|跑|描|调用|查|套|打印)|"
        r"(?:做|建|弄|写|整|生成|制作|整理成|封装).{0,16}(?:索引|母版|空表|通用版|通用的|通用工具|标准流程|速查|公共组件)|"
        r"\b(?:general[- ]purpose (?:tool|version|script|utility|form)|fill[- ]in(?:[- ]the[- ]blank)? (?:outline|"
        r"form|worksheet|template)|"
        r"(?:I|we|you) can (?:keep (?:using|running)|use (?:for|on|with) (?:any|other|every|future)|"
        r"(?:copy|run|fill|adapt|resize|change|update|adjust|plug|use|apply|repeat) .{0,18}(?:next|future|every|"
        r"each|whenever|again|later))|"
        r"for (?:easy )?retrieval later|next .{0,14}with the same (?:tool|script)|(?:template|guide|worksheet|"
        r"script|tool|utility|pattern) for (?:the )?(?:future|next|other|any|every))\b",
        r"(?:(?<![区识分个类])别|不用|不必|无需|不要|不留|不做|省得|不提炼|不想|不需要).{0,8}(?:建目录|工具|封装|流程|模板|通用|索引|母版|手册)|"
        r"(?:只管|只做|只整理|就做|就处理|就算|只给).{0,6}(?:今日|今天|当下|本场|本次|这[回批次])|"
        r"(?:这[批次回]|用完).{0,6}(?:就完事|就行|就扔|即丢|就算了)|"
        r"\b(?:no|skip|without|avoid|don['’]t|do not).{0,18}(?:build a tool|pattern for later|generic|"
        r"general[- ]purpose|reusable|template|index|catalog(?:ue)?|playbook|toolkit)|"
        r"\b(?:just once|no (?:tool|planner|calculator|script|index) to keep|only for (?:today|tonight|"
        r"this (?:event|time|job|case))|throwaway (?:script|tool|version))\b",
    ),
    "handoff": (
        r"(?:自己|自行|独立).{0,6}(?:完成|做完|做到|处理完|搞定)|(?:不必|不用|别|不要).{0,4}(?:请示|问我|等我)|\b(?:autonomously|without (?:paus\w+|check[- ]?ins?|waiting (?:for|on) me))\b|"
        r"(?:你|自己|自行|全权).{0,4}(?:全权把关|斟酌|做主|拍板|来定|拿主意|往下[做干]|往下推进|判断.{0,4}(?:做|推进|决定))|"
        r"(?:接着|一直|一路|直接|一气).{0,6}(?:干到|做到|处理到|做完再|收尾|处理完)|"
        r"(?:完成|做完|结束|搞定|跑完).{0,4}再(?:通知|告诉|找|叫|回报|联系)我|(?:中间|中途).{0,4}不用.{0,5}(?:问|停)|"
        r"\b(?:see .{0,18}through (?:without|on your own|to)|independently .{1,14}to the (?:end|finished|final)|"
        r"handle the rest independently|"
        r"make (?:all )?(?:the )?(?:calls|decisions) yourself|decide .{0,15}yourself|a free hand to (?:finish|complete)|"
        r"(?:carry|follow|take) .{0,15}through (?:to|the)|use your best judg[e]?ment|"
        r"(?:no need for|without) (?:check[- ]?ins|consulting me|my input)|(?:leave|leaving) (?:it|the decisions) to you)\b",
        r"等我.{0,6}(?:过目|拍板|定好|决定|看完|签字|审核|指示|说可以)|我.{0,5}(?:拍板|过目|说行|说好|说可以|审完|看完).{0,4}再|"
        r"(?:未经我|我没).{0,6}(?:同意|点头|批准|确认)|先.{0,6}给我(?:审|看)|"
        r"\b(?:(?:hold off|hold on|pause|stop|wait|go no further|don['’]t (?:proceed|start|"
        r"continue)) .{0,18}(?:until|for me|for my)|"
        r"(?:until|once|after|before) I (?:approve|confirm|review|sign off|say|give)|(?:get|need|wait for|"
        r"require) my (?:sign[- ]off|OK|green light)|"
        r"(?:run|clear) .{0,22} (?:by|with|past) me (?:first|before))\b",
    ),
    "tools": (
        r"(?:更新|维护).{0,3}(?:频繁|活跃|及时|勤快)|别.{0,5}(?:没人管|停止更新|不再维护)|\b(?:mainstream (?:tool|library|app|editor)|(?:everyone|every (?:coder|developer)) uses|active (?:forum|maintainers?|community))\b|"
        r"(?:重点看|优先|考虑).{0,7}维护者.{0,6}(?:回复|答复|响应)|维护得勤|(?:优先|看重|考虑|找个).{0,9}(?:广受欢迎|用得最广)|先看.{0,6}用的人|(?:还在|仍在|有人|"
        r"积极|持续|定期|最近|近.{1,4}[月年]).{0,5}(?:维护|迭代|修复|更新|发版|答疑)|"
        r"(?:论坛|社区|用户群).{0,5}(?:热闹|活跃|人多|庞大|大|有人)|(?:成熟|活跃|庞大|热闹).{0,5}(?:社区|论坛|用户群)|"
        r"(?:避开|排除|筛掉|别选|不要).{0,5}(?:没人维护|停更|无人维护)|(?:大家|同行|业内|圈内).{0,6}(?:用得多|都在用|常用)|"
        r"(?:关注|优先|看重|考虑|先看|偏好).{0,10}(?:用户口碑|维护频率|热度|活跃用户|用户群|使用量)|"
        r"(?:至少|超过|高于|不少于).{0,5}(?:星标|stars?|下载量|下载|用户)|"
        r"\b(?:(?:responsive|engaged|active|dedicated) (?:contributors?|maintainers?|developers?)|"
        r"(?:lively|large|healthy|active|vibrant|strong|big) (?:user |support |contributor |developer )?(?:base|"
        r"forum|community|following)|"
        r"(?:regular|recent|frequent|ongoing|consistent) (?:support|updates|releases|maintenance|commits)|"
        r"actively maintaining|still (?:getting|receiving) (?:updates|fixes)|"
        r"popular one|popularity .{0,26}(?:matters|counts|important)|(?:rank|choose|sort|select|"
        r"filter) .{1,20} by (?:stars|downloads|popularity)|"
        r"(?:at least|over|more than) \d+[kKmM]? (?:stars|downloads|users))\b",
        r"多久没更新.{0,4}不用管|别管多少人用|(?:别看|不看|不[用必按要]|不考虑|不在乎|忽略).{0,10}(?:用户数|维护|更新频率|活跃度|社区|排名|人气|下载量|热度)|"
        r"(?:排名|下载量|维护情况|活跃度|星数|热度|人气|用户数|stars?).{0,5}(?:不[要用必看]|无关|不影响|不作数)|"
        r"\b(?:pay no attention to|ignore|exclude|disregard|leave|don['’]t|do not|without|"
        r"no weight to).{0,20}(?:maintenance|install counts|update frequency|how big the community|user (?:numbers|"
        r"base|count)|star counts?|activity|adoption)|"
        r"\b(?:popularity|stars?|downloads?|maintenance(?: status| history)?|community size|"
        r"user base) (?:doesn['’]t|don['’]t|does not|do not|shouldn['’]t) (?:matter|count|influence)\b",
    ),
    "archive": (
        r"(?:原片|历史文件|初稿|原稿|旧版).{0,8}(?:保留|别丢|找得到|留着)|倒回去看|每次改动.{0,10}(?:找回|恢复|回看)|\b(?:way back to|(?:retain|preserve|save|keep) (?:the |all )?(?:old|prior|earlier|previous|original) (?:tables?|copies|versions?|files?|images?|drafts?)|(?:each|every) (?:earlier|previous) (?:version|iteration|revision))\b|"
        r"快照.{0,4}存|上[一次个].{0,5}保存着|(?:留|存|保留|保存|另存|收好).{0,8}(?:个底|底稿|原版|原片|原图|原档|母带|老版)|"
        r"(?:之前的|原[稿件版图片文]|旧|老|每[一份个]|各个|每次).{0,10}(?:收好|另[放存]|留着|留下|单独存|单独放|存档|留档|归档|存一份|存好)|"
        r"(?:有|留|能|方便).{0,6}(?:退回|恢复|回到|找回).{0,6}(?:旧版|原版|原稿|历史|上[一个]|老版)|"
        r"\b(?:(?:keep|store|save|hold on to|put aside|set aside|retain|file away|take|make) .{0,24}"
        r"(?:copy|snapshot|versions|masters?|current state|full[- ]resolution|untouched|previous|revisions?|"
        r"originals?|older|raw files?)|"
        r"(?:older|original|current|previous|earlier) (?:version|copy|file|edition|draft) (?:saved|filed|stored|kept|archived)|"
        r"(?:go back|return|restore) to (?:the |an )?(?:previous|original|earlier|old) (?:state|version|draft))\b",
        r"(?:旧[版稿件文照录图]|原[件稿版片图档]|老版|之前的版本|中间|历史|备份|副本).{0,9}(?:不要留|不用留|不留|别留|不要存|删掉|扔掉|不存|不用存)|"
        r"直接覆盖|(?:不[用必需]|跳过|省[掉去]|别).{0,6}(?:快照|存原|留底|留副本|留着|留旧|备份|保留历史)|只(?:保存|留|存).{0,4}(?:最新版|新版|成品|定稿)|"
        r"\b(?:no duplicate|no need to (?:keep|save|retain|store)|(?:save|keep|retain|"
        r"store) (?:only (?:the )?(?:new|latest|last|final|current)|no (?:copies|drafts|backups?|revision history|"
        r"versions?))|"
        r"(?:discard|delete|remove|overwrite|drop) (?:the |any |all )?(?:older|old|original|previous|intermediate|"
        r"backups?|drafts?|history)|"
        r"(?:no|without|avoid) (?:a |any )?(?:copies|copy|snapshots?|archives?|version history))\b",
    ),
}


def _extend(rule):
    include, contrast = _EXTRA[rule.key]
    return replace(rule, include=include + "|" + rule.include, contrast=contrast + "|" + rule.contrast)


_RULES = tuple(map(_extend, SIGNALS))
# Do not promote examples of language, past reports or quoted instructions.
_MENTION = re.compile(
    r"(?:已经|早已|刚刚).{0,8}(?:核验过|备份过|存好|核对完)|(?:怎么|如何)翻译|"
    r"(?:去年|昨天|上[周回次]|之前|刚才|当时|已经|曾经).{0,12}(?:做过|做了|做完|核对过|完成了|保存了|试过|写过|改过|要求过|备份过)|"
    r"(?:老板|同学|客人|编辑|导演|用户|读者|同伴|顾客|导师|主管|甲方|对方|有人).{0,4}(?:喜欢|偏好|提议|希望|建议|要求|说要)|"
    r"\b(?:(?:my|our|the) \w+ (?:wants?|wanted|prefers?|asked|suggested|requested|likes?)|"
    r"(?:we|I|they) (?:already |previously |once |used to |yesterday )|"
    r"(?:what (?:does|is)|define|meaning of) (?:the )?(?:word|term|phrase|expression))\b", re.I,
)
# A broad legacy trigger can refer to a different object in this clause.
_AMBIGUOUS = {
    "pilot": r"without (?:imitating|copying|matching|following) .{0,18}(?:sample|demo)|试点(?:城市|政策)",
    "compare": r"比较(?:顺手|方便|自然|流畅|舒服|顺眼|稳妥|靠谱|理想|安全|常用|平稳|平常|轻松|流行|清晰|稳定)",
    "preserve": r"preserve (?:the |all )?(?:old |original |previous )?(?:\w+ )?(?:versions?|copies|backups?)|(?:style|voice|look|layout|design) from scratch|keep (?:the |my )?untouched \w+",
    "triage": r"just (?:fix|correct) (?:the )?(?:typos?|misspellings?|spelling|punctuation|grammar)",
    "precision": r"make a proof of|preference|(?:style|feel|look|tone|voice|layout) as (?:the |my )?reference",
    "brevity": r"shorten (?:the |my )?(?:cuffs|sleeves|skirt|legs|rope|cord|strap)|别展开.{0,6}(?:比较|对比)",
    "reference": r"(?:做|写|制|建).{0,16}(?:复用|反复用|套用|重复用).{0,12}模板|(?:句式|结构|措辞).{0,3}不用沿用|without (?:keeping|saving|making) a copy",
    "handoff": r"先别(?:盘点|拆|改写|重写|比较|对比|展开)|don['’]t stop to (?:verify|check|compare)",
    "archive": r"no (?:tool|planner|calculator|script|index) to keep\b|(?:support|back) .{0,18}up with (?:a|the|data)\b",
}
_EXCLUSIONS = {key: re.compile(p, re.I) for key, p in _AMBIGUOUS.items()}


def detect(text):
    """Return one exact, source-relative match per (direction, axis) in a turn."""
    if INDIRECT.search(text):
        return {}
    masked = mask(text)
    spans = [s for s in clauses(text) if not _MENTION.search(masked, *s)]
    result = {}
    for rule in _RULES:
        exclude = _EXCLUSIONS.get(rule.key)
        visible = exclude.sub(lambda m: " " * len(m.group()), masked) if exclude else masked
        yes, no = matches(rule, visible, text, spans)
        # A construction like "make X without a template" can span the limit.
        if yes and no and yes.start() <= no.start() < yes.end():
            yes = None
        for side, hit in (("labels", yes), ("limits", no)):
            if hit:
                result[side, rule.key] = (hit if visible is text else
                                          re.compile(re.escape(hit.group())).match(text, hit.start()))
    return result
