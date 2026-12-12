# TurnPortrait

从自己的 AI 对话里找出反复出现的协作要求。点击建议查看引文、日期、适用范围和相反的要求，最后只导出愿意保留的部分。

**Python 3.10+ · 默认仅需标准库 · 本机离线分析 · MIT**

![模拟社区果园用户的协作报告](examples/preview.png)

## v0.4.0

新版可以区分「照旧」与「这次不用照旧」，并在报告里同时展示当前请求和上一条依据。程序仅在同会话的明确回指中沿用上文，归档和执行授权均不继承。对简短的间接表达，可以启用本地混合分类器。每条证据会注明直接匹配、联系上文或整句语义推断。

[中英文评测与模型对照](benchmark/v4/README.md)　[逐项得分](benchmark/v4/results.json)　[原始预测](benchmark/v4/predictions)

新增 2,002 条合成请求，按 550 个场景分组。另用 200 条独立请求检验复核分流。默认模式使用规则，混合模式需要额外模型文件。安装主程序不会安装模型或访问会话。

在独立编写的 528 条盲测中，正向 F1 从 v0.3.0 的 0.566 提升至新版规则的 0.710，混合分类器分流前为 0.854。混合方案精确率 88.9%、召回率 82.3%，间接表达 F1 为 0.858。最终档案把部分易误判结果放入待复核区，在同一批请求上计入档案的正向 F1 为 0.840。分流规则和追加独立测试见评测说明。这些是合成请求的分类指标，无法衡量人格或身份判断。

## v0.3.0 历史评测

[完整结果](benchmark/RESULTS.md)　[评测方法与复跑命令](benchmark/README.md)　[机器可读数据](benchmark/results.json)

350 条中英文合成请求分为开发、首轮留出和追加盲测三组。在最后的 108 条盲测中，正向要求的微平均 F1 由 0.241 提高到 0.676，反向要求由 0.276 提高到 0.818。正向精确率为 90.7%，召回率为 53.8%。间接表达还有较多漏检。

```sh
python -m benchmark --split all --check
```

## 先看一个例子

果园志愿者在几次筹备活动时都要求比较方案，也有一次急着开会，只想听结论。报告会把两类请求放在一起。这样你可以决定，下一次是想看不同方案的成本，还是只要一句建议。

仓库中的果园记录完全虚构。克隆后进入项目目录，运行下面两行。输出目录必须尚不存在，且位于 Git 工作区之外。

```sh
python -m turnportrait build --source jsonl=examples/orchard.jsonl --out ../orchard-private
python -m turnportrait verify --source jsonl=examples/orchard.jsonl --out ../orchard-private
```

双击 `../orchard-private/report.html`。选一条建议，检查原句和不同情境，再点「保留这条建议」。顶部按钮会导出 Markdown，仅包含选中的建议和适用范围。选择只在当前页面有效。若不启用 JavaScript，可直接阅读 `profile.md`。

## 用自己的记录

只分析有权处理的记录。指定文件或专用日志目录，避开共享设备上的他人数据。应用不会登录账户、读取浏览器凭据或下载模型。

```sh
python -m turnportrait build --source chatgpt=chatgpt.zip --source claude=claude.zip --utc-offset 8 --out ../my-private-report
```

可以重复提供 `--source 格式=路径`。路径有空格时给整个参数加引号。`--until 2025-03-31T23:59:59+08:00` 可限制截止时间，含该时刻。缺时区的 ISO 时间按 UTC 解释。报告默认用 UTC，支持 −12 到 +14 的整数小时偏移。

|格式|输入|取舍|
|---|---|---|
|`codex`|会话 JSONL 文件或目录|每个文件优先读取已完成用户消息，依次回退到用户事件和消息记录。排除可识别的子代理。|
|`claude-code`|项目日志 JSONL 文件或目录|用户文本，过滤工具结果、旁支和元消息。|
|`workbuddy`|会话 JSONL 文件或目录|只取 user_query 包裹的用户文本。|
|`chatgpt`|导出 JSON 或 ZIP|有当前节点时沿当前分支回溯。没有时读取映射中的用户节点。|
|`claude`|导出 JSON 或 ZIP|读取 chat_messages 中来自 human 的文字。|
|`jsonl`|每行一条记录，UTF-8|缺少 role 时视为用户输入。不要直接传入角色不明的混合日志。|

通用格式建议明确给出会话编号、消息编号和时间。时间也可用 Unix 秒或毫秒。

```json
{"id":"m1","session":"event-a","source":"jsonl","time":"2025-03-01T09:00:00Z","role":"user","text":"请比较两种果园预约方案。"}
```

目录会递归读取 JSONL，避免选择主目录或整个磁盘。ZIP 只读名为 `conversations.json` 或带数字分卷的成员，仅支持存储和 Deflate，累计解压上限 256 MiB。JSON 文件或单个成员会整体载入内存。格式变化可能导致漏读，先检查「数据说明」。解析错误默认阻止出报告，`--allow-partial` 可保留可读部分和错误计数。

## 怎么读结果

- **协作档案**按场景列出候选建议。每个场景只统计每条请求的首次匹配，保留日期、匿名编号和原句位置。优先展示不同会话和表述的引文。
- **对话脉络**呈现跨会话词语、主题占比变化、同一会话内相邻请求的先后顺序。阶段由词语规则识别，重叠时优先识别反馈、交付、执行、评估、询问。未分类的轮次不会被跨过。
- **复现条件**要求跨两个会话、两个日期且至少两种表述。数字、章节序号及标点会被归一化。至少三个会话且首尾相隔七天才标为跨周复现。反向线索单独列出，可能只是不同情境。
- **边界**内置十一类中英文规则，界面为中文。无法保证识别讽刺、代写、混合语言、所有转述或自动注入内容。频繁讨论某主题不代表职业或身份。请求不证明任务已完成，过去的委托也不能授权下一次操作。

想扩展一个场景，请在 [analysis.py](turnportrait/analysis.py) 的 `SIGNALS`、[language.py](turnportrait/language.py) 的 `CUES` 和 [extended.py](turnportrait/extended.py) 中登记相同的键，给出适用范围、正向表达和反向线索。扩展评测时同步更新 `benchmark/metrics.py` 的类别表。在合成数据中覆盖正例、否定和同模板复现。

## 本地混合分析

从源码目录运行。把 [multilingual-e5-small 的 tokenizer.json](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/tokenizer.json) 和 [量化 ONNX 权重](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/onnx/model_quantized.onnx) 放在同一个目录，分别命名为 `tokenizer.json` 与 `model_quantized.onnx`。程序按 [固定 SHA-256](turnportrait/vectors.py) 校验，文件不符会停止。依赖和模型需提前准备，分析时不下载文件。

```sh
python -m pip install ".[semantic]"
python -m turnportrait build --source jsonl=examples/orchard.jsonl --out ../orchard-semantic --train benchmark/v4/train.jsonl --encoder ../e5
python -m turnportrait verify --source jsonl=examples/orchard.jsonl --out ../orchard-semantic --train benchmark/v4/train.jsonl --encoder ../e5
```

两个参数需一起传入。每次在内存里用指定的合成训练集和随包短句重新拟合分类器。个人请求仅用于预测。当前实现适合个人规模的记录，训练矩阵随训练条数呈平方增长，查询矩阵随记录数增长。长度超过 180 个字符的请求只采用规则判读。整句高亮表示模型判读的范围，不能据此断定每个词都支持该解释。对单靠模型推断的推进与暂停要求、少于八个有效字符的短句、含遮盖标记的文本，以及缺少社区线索的选型偏好，程序会将它们放入「数据说明」的「待复核」区，不计入建议和导出。部分反向线索没有对应的正向建议，单独保存在 `portrait.json` 的 `unmatched_limits` 中。

## 可选的本机模型复查

已有可信的本机 OpenAI 兼容服务，并支持 JSON Schema 时，可以启用逐条复查。默认不会连接任何模型。

```sh
python -m turnportrait build --source jsonl=examples/orchard.jsonl --review-port 8080 --model local --out ../orchard-reviewed
```

应用只把候选短引文及对应主题发往 `127.0.0.1`，不跟随重定向。请自行确认本机服务的日志和上游路由。模型只能标注支持、不明确或无关。选择「模型存疑」可以集中核对分歧。所有原始匹配仍在报告中，模型无权新增或删除建议。格式异常会终止本轮生成。

## 私有文件和验证

|输出|用途|
|---|---|
|`report.html`|自包含离线报告，带引文、筛选和导出|
|`profile.md`|便于阅读的候选档案|
|`portrait.json`|统计、证据位置、范围、反向线索及模型存疑的匹配|
|`evidence.jsonl`|清理后的所有有效请求，可按 ref 查找|
|`votes.json`|可选模型的复查意见，默认空对象|
|`manifest.json`|工具版本和各文件 SHA-256|

用原版本、相同输入、时区及截止时间，改用 `verify` 子命令并指定已有目录。复核会重新读取源文件、使用已保存的模型判断重建输出并逐字节比较。复查模式不需要重传 `--review-port` 和 `--model`。混合模式仍需相同的 `--train`、`--encoder`、Python 和数值依赖环境。验证可以发现输入或文件变化，不能证明模型判断正确，也不能抵抗同时修改数据和清单的攻击。活动日志变化会影响计数，建议先留存只读副本。

链接、部分路径、常见令牌等会做基础遮盖。报告仍可能含有姓名、商业信息及其他敏感内容，全部输出均需私下保管。应用不加密目录，不更新任何助手的记忆。

## English quick start

TurnPortrait builds an offline collaboration profile from user messages. Each suggestion includes source excerpts, scope and possible counterexamples. The interface is Chinese and the rules cover Chinese and English. Run the two commands in the orchard example with Python 3.10 or later. Open `report.html` locally. Keep the entire output folder private. A local model is optional.

The [v0.4.0 evaluation](benchmark/v4/README.md) compares bilingual rules, lexical and E5 vectors, hybrid inference and local instruction models. Run `python -m benchmark.v4 --check` to replay scores and both rule systems without model downloads. The [earlier protocol](benchmark/README.md) and `python -m benchmark --split all --check` cover 350 regression cases.

Run `python -m unittest discover -s tests -v` to test the parsers, evidence rules, privacy safeguards and reproducibility. To install the command in a virtual environment, run `python -m pip install .`.
