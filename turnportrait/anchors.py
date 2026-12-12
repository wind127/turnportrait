"""Handwritten bilingual teaching examples. No conversation text is used here.

Each pair contains requests for a behavior and requests that limit it, respectively.
The order within each block is Chinese then English, one utterance per line.
"""

_REQUESTS = {
    "pilot": (
        """
先拿十条数据探探路，顺了再把其余的喂进去。
别一上来就烧整晚的算力，跑两轮看看苗头。
挑一页打个样，效果好再印整本。
先在一台机器上试水，没坑再铺开。
新流程拿一个订单走一遍再上量。
用玩具数据把流程走通再上真家伙。
先做个能点的雏形，看看想法靠不靠谱。
小批量过一遍，过了再开大批次。
能不能先用百分之一的流量摸摸底？
头一回拿一段音频试试就行。
大头的预算先压着，用零头看看有没有戏。
先挑一个区试点，管用再推到全市。
Try it on a handful of rows before feeding it the lot.
Give it two epochs to see if it's worth the GPU time.
Can we do a dry run on one folder?
Get a toy case working before we scale up.
Print one proof before ordering a thousand.
Let's dip a toe in with a tiny batch.
Build a cheap mockup to see whether the idea flies.
Roll it out to one branch and see how it goes.
Try the first minute of footage before rendering the rest.
Start with a single worker to shake out the bugs.
Give it a quick spin on a sliver of the dataset.
See if it works on my laptop before booking the cluster.
""",
        """
这次一上来就把所有数据喂进去。
起步就用正式规模，省去预演。
别分批试了，整批一起上。
第一轮就开足算力跑到底。
不用打样，直接印整套。
上来就覆盖所有门店，试点省了。
Go straight to the full dataset.
Launch at full capacity on day one.
No trial batch this time, process the lot.
Put every worker on it right out of the gate.
Go right to production volume, no rehearsal.
Don't bother with a mockup, build the complete thing.
""",
    ),
    "compare": (
        """
把两套报价摊在一张表上，看看差在哪儿。
这三条路线各有什么坑，哪条值得走？
同一套题让两个模型都答一遍，谁答得好？
给我看看换了引擎比以前快多少。
把各家的月费排一排，哪家划算？
选甲要牺牲什么，选乙又能得到什么？
把新旧方案放一块儿看，胜负手在哪？
能按同一把尺子给这几家打个分吗？
两种做法一个省钱一个省事，帮我权衡一下。
换成旧算法会怎样，差距有多大？
并排摆出两边的数据，看看谁更稳。
让我看看各个选项分别强在哪、弱在哪。
Put the quotes side by side so I can pick one.
What would I give up by going with A over B?
Run both engines on the same workload and tell me who wins.
How does the newcomer stack up against our current setup?
Weigh the pros and cons of each route.
Rank the offers using the same yardstick.
What's the speed gap between the two builds?
Lay out where each option shines and where it falls short.
Put all three through their paces under identical conditions.
Is the upgrade any better than what I've got?
Which gives us more for the money, renting or buying?
Show me the numbers for both so I can make the call.
""",
        """
替我定一个就好，各家的差别不用讲。
这回不排高低，单看这款。
别把别的方案拉进来评了。
省掉横向分析，告诉我选谁就行。
我已经定了甲，乙的好坏不用再说。
别列利弊了，替我做决定。
Pick one for me and skip the pros and cons.
I don't need a head-to-head, just name the winner.
Judge this one on its own merits this time.
Leave the alternatives out of the evaluation.
Forget the rankings and give me your pick.
I've chosen B, no need to weigh it against A.
""",
    ),
    "preserve": (
        """
帮我把错字挑掉，别处照旧。
动刀的地方越少越好。
正文一个字也别碰，标题顺顺就行。
能用两行补丁解决就别动整个文件。
按原来的骨架走，修修不通顺的地方。
别把我的口气润没了，改下语病就好。
把日期换掉，其他地方原封不动。
能沿用的都沿用，哪里坏了补哪里。
范围就圈在这个函数里，旁边的别碰。
这次只许碰标点和空格。
尽量维持现状，别顺手清理旁边的代码。
老接口得照用，在里面补上这个判断就行。
Fix typos and leave the rest alone.
Touch as few lines as you can.
Keep my voice, just smooth out the rough spots.
Patch the bug right where it is.
The body is off limits, work on the heading alone.
Stick to punctuation and spacing.
Swap the date and leave everything else as is.
Keep the footprint of the patch tiny.
No drive-by cleanup outside this function, please.
Work within the existing structure.
Keep the public API exactly as it stands.
Give it a light touch, no sweeping edits.
""",
        """
整个稿子从头写一遍吧。
旧框架扔掉，另起炉灶。
这次放开手脚大改，哪儿都能动。
从里到外翻新一遍，原样不用留。
把这一整块拆了重新搭。
原来的段落安排不用管，全篇换个写法。
Start over with a blank page.
Tear the entire module down and rebuild it.
Give the whole thing a top-to-bottom overhaul.
Feel free to change every line.
Throw out the existing structure and start fresh.
Rework the entire piece however you see fit.
""",
    ),
    "triage": (
        """
离交稿还差哪几样？
哪些地方非补不可，哪些能缓缓？
按要求逐条打钩，看还有哪项空着。
帮我盘盘尾巴，还有什么没收干净？
找出会卡上线的毛病，小问题另放一边。
这堆意见里哪些值得改，哪些可以不理？
再过一遍，看看有没有漏网之鱼。
交付前还欠哪些材料，给我列个单子。
把已经做了的划掉，剩下的按轻重排。
把硬伤和锦上添花的建议分开标。
逐项看看，哪些达标了，哪些还差点火候？
拿需求单捋一遍，指出还没落地的部分。
What's still outstanding before we can ship?
Separate the blockers from the nice-to-haves.
Go down the checklist and flag any empty boxes.
What slipped through the cracks?
Sort the feedback into must-fix and optional piles.
Tell me what we still owe the client.
Cross off the finished bits and rank what's left.
Which comments can we safely set aside?
Do a final sweep for loose ends.
Flag anything in the spec we haven't covered.
What absolutely has to be addressed before launch?
Mark each item done, partial or pending.
""",
        """
别再盘点了，发现一处就修一处。
不用给我列问题，动手改好就行。
不分轻重了，所有意见都落实掉。
省去清点的工夫，把尾巴全收了。
跳过评估，照单全改。
看见毛病就地处理，清单免了。
Skip the issue list and patch everything.
Make every suggested edit, no sorting needed.
Just fix things as you spot them.
Get straight to the repairs, no audit.
Apply all the feedback without prioritizing it.
Don't catalog the problems, solve them.
""",
    ),
    "precision": (
        """
这数字打哪儿来的，给个能点开的链接。
别靠猜，拿原表逐行对一下。
每个说法后面标上对应的页码。
自己跑一遍再告诉我能不能用。
把算式代回去，看看两边能否对上。
去官网确认了再写进报告。
能给我看一下实际跑出来的日志吗？
把每条结论跟支撑它的数据连起来。
这话哪篇文章说过，指给我看。
交之前把按钮都点一遍，看有没有坏的。
换个法子再算一遍，看看结果对不对。
哪些有凭有据，哪些只是推断，标清楚。
Where did that number come from? Link me to the source.
Show me the page that backs that up.
Run it yourself and tell me if it actually works.
Double-check the totals against the raw receipts.
Back each claim with a primary source.
Can you show the test output to prove it passed?
Check the dates against the official record.
Try every button before you call it done.
Show your work so I can retrace the calculation.
What have you confirmed and what's still a guess?
Point me to the exact passage you're relying on.
Run the numbers again another way to catch mistakes.
""",
        """
这回凭印象答就好，不用查。
出处免了，我只想听你的猜测。
按现在的数字往下算，不用再对账。
不用特地跑测试，给个大致判断。
先当这些数据都是真的，别花时间查证。
这次不需要你证明它能跑。
No need to look it up, go from memory.
I'll take your word for it, no proof needed.
Use the figures as given, don't double-check them.
Spare me the sources this time.
A guess is fine, don't spend time confirming it.
You can skip testing whether it works.
""",
    ),
    "brevity": (
        """
一句话讲完。
我赶时间，捡重点说。
把水分挤掉，砍到一半长。
开门见山，铺垫全省了。
三行之内让我看明白。
给我个能塞进一条短信的版本。
说结论就行，过程略过。
看不完这么多，挑最要紧的两条。
压到一百字以内吧。
别绕弯子，直接说重点。
这段太啰嗦了，再收一收。
一句带过背景，把篇幅留给结果。
Give me the gist in one sentence.
Cut the fluff and get to the point.
Can you fit it in a tweet?
Boil it down to three bullets.
Skip the backstory and lead with the bottom line.
Keep it under fifty words.
I'm in a hurry, hit the highlights.
Trim this to half its length.
What's the takeaway in a nutshell?
Give me the elevator pitch.
Too wordy. Tighten it up.
Make it short enough to read at a glance.
""",
        """
掰开揉碎了讲，每一步都说清楚。
来个长版，细节都带上。
多举几个例子，把来龙去脉说透。
慢慢讲，别跳过中间的推导。
每一点都往深里挖，篇幅不限。
从最基础的地方开始，一层层讲给我听。
Walk me through every last bit.
Give me the long version, including all the background.
Go deep on each point with plenty of examples.
Take your time and spell it all out.
Include all the intermediate steps in the derivation.
Explain it from the ground up and leave nothing out.
""",
    ),
    "reference": (
        """
照着上面那篇的腔调也来一段。
看看附件是怎么排的，新的一页也按那个来。
套用样张里的布局，换成这次的内容。
沿着那封信的口吻写封回信。
能学着例子里的节奏再写两句吗？
让这张海报看起来跟前几张是一套的。
照这个范本给新产品写一份。
借用去年的章节安排写今年的报告。
按左图的颜色和字形做右图。
先读那两篇，摸清套路再写下一篇。
下一段也照这个调调来。
拿第一张卡片当样板，把后几张做出来。
Write the next one in the same voice as the sample.
Lay this out like the attached flyer.
Use last year's report as a model for this year's.
Make the new slide look like it belongs in that deck.
Borrow the rhythm of the opening lines for the rest.
Take your cue from the example above.
Mirror the structure of the first chapter.
Carry that color scheme over to the new page.
Read those two letters and do another in that vein.
Use the first card as a pattern for the others.
Pick up the tone of the sample when drafting the reply.
Can you make this look like the mockup I sent?
""",
        """
这次跳出范本，想个自己的路子。
别照着样张来，换个调调。
之前那套排版别沿用了，从零设计。
不要套现成的格式，自己想个布局。
甩开前几篇的写法，换一种声音。
例子里的风格别学，按你的想法来。
Break away from the sample and do your own thing.
Don't copy the look of the old deck.
Come up with a fresh layout independent of the examples.
Give it a voice all its own this time.
Set the template aside and invent a new format.
Go in a completely different direction from the sample.
""",
    ),
    "reuse": (
        """
下次换一份数据也能套着跑，做成这样的。
把这回的步骤写成新人也能照做的说明。
能不能留个填空版，以后我自己往里填？
把散落的命令收成一张小抄，往后好查。
这活儿每月都有，做个能反复用的脚本吧。
给这些资料编个目录，日后按主题就能找。
把写死的值提出来，方便下个项目接着用。
把这套办法沉淀下来，以后换人也能照办。
做成一个空白底稿，下回填名字就能出单。
能把这次操作打包成以后一点就能跑的吗？
归拢成一套通用流程，后面几期也用得上。
把常见问题和解法归个类，下次翻起来方便。
Make it so I can drop in a new file next month.
Package these steps for the next person to follow.
Give me a fill-in-the-blanks version for future orders.
Put the commands on a cheat sheet I can reach for later.
Script this so we can run it every week.
Build a subject index so I can find things again.
Pull out the hardcoded bits so other projects can use it.
Write up a playbook we can use next time.
Make a blank master form for future clients.
Can you bottle this process so I can rerun it with one click?
Turn what we did into a routine for the next few issues.
Group the common fixes into a handy troubleshooting guide.
""",
        """
这回用完就扔，不必做成通用的。
只管这一单，别为下次费心。
参数写死就行，往后不会再用。
别做成模板，替我把眼前这份填好就成。
临时凑合一下，不用考虑以后能不能套用。
流程不必整理成文档，这活儿只干一回。
It's a throwaway job, no need to generalize.
Hardcode it for today, we'll never run it again.
Don't bother making a template for future use.
Solve this case alone, no need for a general tool.
There's no next time, skip the playbook.
A disposable script for this one file will do.
""",
    ),
    "handoff": (
        """
这件事一口气做到收尾，完事再叫我。
这轮你拿主意，往下做到交付。
中途的小事自己定，等结果出来再说。
我去睡了，剩下的你接着跑完。
按这个计划从头走到尾，中间免汇报。
接下来几步连着做，别每步都问我。
你自己把这单办妥，最后告诉我一声。
遇到小坎儿自己想办法绕过去，接着干完。
按刚定的路线一路做到底。
我离开这段时间把手头这批处理完。
这次不需要我挨个点头，做完再来找我。
一路推进到出结果为止，中间不必请示。
Take this all the way to the finish and report back then.
Use your judgment on the little things and carry on.
I'm off to bed, finish the rest while I'm away.
Work through the whole plan in one go.
No need to get my nod at each step this time.
See this job through on your own.
Come back to me when the batch is done.
Handle any hiccups yourself and press on to the end.
Go ahead with all the remaining steps in this run.
Take it from here and let me know when it's done.
Check in at the finish line only.
Carry on to completion even if I'm offline.
""",
        """
到这儿先停一下，我点头了再往下走。
接着做之前得问过我。
草稿出来就停，下一步由我来定。
这步做完先发我过目，别急着往后做。
没收到我回复就先搁着。
每到下一阶段都要征求我的意见。
Pause here until I give the green light.
Check with me before moving on.
Stop at the draft and let me review it.
Hold off on the next step until I say so.
Get my sign-off at every stage.
Don't proceed unless you hear back from me.
""",
    ),
    "tools": (
        """
给我挑个最近还有人管的库。
冷清的仓库就算了，找大伙儿都在用的。
想找个提问题有人回的开源工具。
那种几年没提交过代码的包就别推荐了。
哪个框架的社区更热闹就选哪个。
帮我找几个在 GitHub 上人气旺的项目。
选插件时看看作者最近还发不发新版。
推荐几个大家都在给它提补丁的库。
先把没人维护的依赖筛出去。
挑个用户多、讨论区也热闹的工具。
看看最近合并代码的情况再决定用哪个包。
按 GitHub 上点星的人数给我挑几个。
Find me a library that's still getting some love.
Pick a repo where people actually answer issues.
Steer clear of packages nobody has touched in years.
I'd like a framework with a lively community.
Point me to some popular projects on GitHub.
Favor plugins with a steady stream of releases.
Choose a library that still draws outside contributors.
Filter out the abandoned dependencies.
Find a tool with a big following and busy forums.
Check for recent merged patches when choosing the package.
Use the GitHub star count to narrow the field.
Which of these repos is still alive and kicking?
""",
        """
选库时人气这项就别算了。
冷门点无所谓，别按关注人数筛。
推荐项目不用管有多少人点星。
就算很久没人维护也可以推荐。
工具选得合用就行，社区热不热闹不重要。
别拿最近有没有更新当筛选条件。
Don't factor popularity into the shortlist.
A tiny user base is fine when picking a library.
Leave GitHub star counts out of the decision.
Even an unmaintained package is fine for this.
Don't judge a tool by the size of its community.
Release frequency shouldn't affect your recommendation.
""",
    ),
    "archive": (
        """
改之前把旧稿另存一份，回头好找。
别覆盖原件，留条能退回去的路。
每轮改了哪儿都记下来，方便以后追。
新旧两稿都留着，我想回头翻。
每次导出都带上日期，上一版也要能找着。
把最初收到的材料也一起存档。
给我一份能看出前后增删的记录。
动手前留个快照，万一要回滚呢。
把沿途的草稿按先后顺序收好。
每次更新都记一笔，日后能查谁动了哪儿。
整理好的成品旁边放一份原始文件。
给这次改动打个标记，好让我随时找回这一版。
Set the old draft aside before editing so I can revisit it.
Don't overwrite the original, I may need to roll back.
Log what changed at each pass for later review.
Hang on to both the before and after files.
Date each export so we can find earlier ones.
File the source material alongside the finished piece.
Give me a record of what was added and removed.
Take a snapshot before you start in case we need to revert.
Keep all the working drafts in chronological order.
Leave a paper trail of who edited what.
Stash the raw files somewhere I can get back to.
Tag this revision so I can pull it up later.
""",
        """
覆盖旧稿就行，不用留底。
只留最终稿，中间几版都不用存。
别给这次操作留记录。
这次不做备份，写回同一个文件就好。
历史改了什么不用记。
原始材料不必归档，处理完不留副本。
Overwrite the old file, no backup needed.
Retain the final draft alone, skip the earlier ones.
Leave no log of this edit.
Write over the original without making a duplicate.
There's no need to track revisions.
Don't archive the raw material after processing.
""",
    ),
}

# Mentions, quoted instructions, and nearby tasks that imply neither direction.
_NEUTRAL = """
小样本学习是一种什么方法？
昨天的试点在第二轮就结束了。
老师在黑板上写了“对比两种方案”。
这款显示器的对比度怎么调？
把“只改日期”翻成西班牙语。
这里的最小改动原则指什么？
清单里的勾号要怎么输入？
他说下周会来查漏补缺。
训练集和验证集是什么关系？
“附上出处”这四个字放在页脚合适吗？
简短的告别也可以很感人。
这个摘要是谁写的？
那张样图里画的是什么植物？
解释一下“照着样张写”是什么意思。
模板文件打不开了怎么办？
字典的索引从哪一页开始？
同事留言说“继续做完再联系我”。
进度条一直在转，是什么原因？
怎样给 GitHub 上的项目点星？
这个库的维护者是谁？
文件名后面的版本号怎么读？
文中提到“请留一份备份”，这里有语病吗？
What does few-shot learning mean?
The pilot ended early yesterday.
My teacher wrote “compare the options” on the board.
Where is the contrast setting on this monitor?
Translate “change the date only” into Spanish.
What does minimal intervention mean here?
How do I type a check mark?
She said she'd look for gaps next week.
What is a validation set for?
Is “cite your sources” a complete sentence?
A short farewell can still be moving.
Who wrote the abstract?
What's the plant in the sample photo?
What does “follow the example” mean here?
Why won't the template open?
Where does the index of this book begin?
The email said “finish it on your own.”
Why is the progress bar spinning?
How do I star a project on GitHub?
Who maintains this library?
What does the version number in the filename mean?
Does “keep a backup” sound natural in English?
"""


def examples() -> list[dict]:
    """Return independent rows so callers can freely annotate or shuffle them."""
    rows = []
    for key, (support, limits) in _REQUESTS.items():
        for text in support.strip().splitlines():
            rows.append({"text": text, "labels": [key], "limits": []})
        for text in limits.strip().splitlines():
            rows.append({"text": text, "labels": [], "limits": [key]})
    for text in _NEUTRAL.strip().splitlines():
        rows.append({"text": text, "labels": [], "limits": []})
    return rows
