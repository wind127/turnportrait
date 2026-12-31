# TurnPortrait

**English** · [简体中文](README.zh-CN.md) · [Quick start](#english-quick-start) · [Personal report](#personal-report) · [Supported exports](#use-your-own-records) · [Evaluation](#versions-and-evaluation)

**“Compare the options.” Four times. Then, “Just give me the answer.”**

Switching AI assistants? TurnPortrait analyzes your selected chat history offline and pairs repeated requests with counterexamples. Check the original quotes, then export only the advice you approve to Markdown.

[![The fictional orchard report shows 17 requests across 6 conversations, including 4 requests to compare options.](examples/preview.png)](examples/orchard.jsonl)

In the [fictional orchard example](examples/orchard.jsonl), a volunteer could save one rule. **Compare options when I’m choosing a supplier. Give me the answer first when I’m rushing into a meeting.**

**Report language.** When you build from this source, the offline report opens in Simplified Chinese. Select **English headings** for category names, supporting evidence and counterexamples. Quotes stay in their original language. Advice, detailed explanations and the Markdown export remain in Chinese unless you edit the advice yourself.

<a id="english-quick-start"></a>

<a id="one-click-setup-prompt"></a>

## Quick start

For a local assistant with terminal access. Requires Git and Python 3.10+. No model, API key or extra Python packages.

```text
Run https://github.com/wind127/turnportrait locally using only the fictional orchard sample, verify all 17 requests and return the offline report path without reading personal chats.
```

**Start here for either report.** If you already have a checkout, open its directory and skip this block.

```sh
git clone https://github.com/wind127/turnportrait.git
cd turnportrait
```

### Try the orchard example

These commands use only fictional orchard records. Run them in the source directory with a fresh `orchard-private` folder name outside the repository.

```sh
python -m turnportrait build --source jsonl=examples/orchard.jsonl --out ../orchard-private
python -m turnportrait verify --source jsonl=examples/orchard.jsonl --out ../orchard-private
```

When you see `Verified 17 requests and all report files.`, double-click `../orchard-private/report.html`. Open **用可比较的结果做选择** (Compare alternatives on equal terms), check the two requests from March 15 and select **改写建议** (Rewrite) or **保留这条建议** (Keep). Choose **导出已选建议** to download a Markdown file containing only your selections, their scope and exceptions. Without JavaScript, read `profile.md` directly.

## Personal report

Place your authorized ChatGPT export at `../chatgpt.zip` relative to the checkout or change the path in **both** commands. Use a new private folder outside Git. [Other exports](#use-your-own-records) · [Try fictional data instead](#try-the-orchard-example).

```text
Run https://github.com/wind127/turnportrait offline on my selected export, verify the report and return its local path.
```

```sh
python -m turnportrait build --source "chatgpt=../chatgpt.zip" --out ../private-report
python -m turnportrait verify --source "chatgpt=../chatgpt.zip" --out ../private-report
```

**Verify the result.** Check that `verify` passes, the valid request count makes sense and `report.html` opens locally. If there are no valid requests, check the format and source before reporting success. Return the offline report path and the commands used. Reopen the HTML anytime. For updates, use the same fresh output directory in both commands and include [saved feedback](#carry-feedback-into-your-next-report) if needed.

Read only explicitly selected files or dedicated log directories. Keep source text and reports on this device.

## Carry feedback into your next report

1. Keep, rewrite or ignore a suggestion to decide what goes into your personal Markdown file. Rewritten text affects display and export only. It has no effect on inference.
2. In the evidence review, find a misread or missed request. Correct one dimension at a time, marking the request as supporting evidence, contrary evidence or neither. Clear a correction to restore the original judgment. Correcting one piece of evidence and selecting an entire suggestion are separate choices.
3. Click **保存反馈** (Save feedback) to download `feedback.json` before refreshing. The page doesn't autosave. Store the file outside the repository and rebuild from the same source in a new directory. These commands assume the download is one level above the repository.

```sh
python -m turnportrait build --source jsonl=examples/orchard.jsonl --feedback ../feedback.json --out ../orchard-updated
python -m turnportrait verify --source jsonl=examples/orchard.jsonl --out ../orchard-updated
```

For suggestions, the tool compares content digests. For evidence, it checks the request ID, source, session, time and a digest of the original text. Invalidated records remain available for inspection. Undo individual decisions under **查看反馈记录** (View feedback history), download the updated file and rebuild. Omit `--feedback` to recalculate without feedback. By default, `verify` reads the feedback copy in the output directory.

**Learning from similar wording is off by default.** Opt in for an individual annotation to let it affect later requests from the same source. The original annotated request must still be readable. Matching preserves numbers and word boundaries but allows some polite phrasing to vary.

- To allow a one-word substitution inside a phrase, the system needs matching annotations from two sessions with different words in that position. Because a substitution can change the meaning, the system avoids applying it where an explicit opposite judgment already exists.
- An exact repeat can reuse your correction. Conflicting annotations prevent transfer, and manual annotations take priority.
- Negations, question marks, quotations and redaction markers limit reuse. Requests to act or archive never transfer. Every run starts from the inputs and feedback, leaving model weights unchanged.

The report lets you search the first 500 characters of each valid request, including unmatched ones. Use the ID to look up the full text of longer requests. The feedback file contains request identifiers and your custom text. Keep both files private.

## Use your own records

Use only records you have permission to process. Choose specific files or a dedicated log directory, especially on a shared device. TurnPortrait doesn't sign in to accounts, read browser credentials or download models.

```sh
python -m turnportrait build --source chatgpt=chatgpt.zip --source claude=claude.zip --utc-offset 8 --out ../my-private-report
```

Repeat `--source format=path` for multiple inputs. Quote the entire argument if the path contains spaces. Use `--until 2025-03-31T23:59:59+08:00` to set an inclusive cutoff. ISO timestamps without a time zone are interpreted as UTC. Reports default to UTC and accept whole-hour offsets from −12 to +14.

| Format | Input | What gets read |
| --- | --- | --- |
| `codex` | Session JSONL file or directory | Per file, prefer completed user messages, then user events, then message records. Exclude identifiable subagents. |
| `claude-code` | Project log JSONL file or directory | User text, filtering out tool results, side branches and meta messages. |
| `workbuddy` | Session JSONL file or directory | Only user text inside `user_query`. |
| `chatgpt` | Exported JSON or ZIP | Trace back along the active branch when a current node exists. Otherwise read user nodes in the mapping. |
| `claude` | Exported JSON or ZIP | Text from `human` entries in `chat_messages`. |
| `jsonl` | One UTF-8 record per line | Missing roles count as user input. Avoid mixed logs with unclear roles. |

For generic JSONL, include a session ID, message ID and timestamp. Unix seconds and milliseconds also work. This sample asks for a comparison of two orchard booking options.

```json
{"id":"m1","session":"event-a","source":"jsonl","time":"2025-03-01T09:00:00Z","role":"user","text":"请比较两种果园预约方案。"}
```

Requests are sorted by time. Ties keep the order in which requests were read, so a follow-up stays after the request it refers to even in a date-only log. When a conversation spans files, pass `--source` arguments in conversation order and keep that order for `verify`. For a directory, JSONL files are read recursively in sorted name order.

Avoid choosing your entire drive or home folder. ZIP processing reads only `conversations.json` and its numbered parts. It supports stored and Deflate entries with a cumulative uncompressed limit of 256 MiB. Each JSON file or archive member loads into memory in full. Format changes may cause omissions, so check **数据说明** (Data notes) first. Parsing errors stop report generation by default. Use `--allow-partial` to retain readable material and error counts.

## Read the results

- **Collaboration profile.** Suggestions are grouped by scenario. Each request counts at most once per scenario, using its first match. The date, anonymous ID and source location remain available. The report favors quotations from different conversations and with varied wording.
- **Conversation patterns.** Inspect recurring words across sessions, changes in topic share and the order of adjacent requests within a conversation. When several rules match, stage labels take priority in the order feedback, delivery, execution, evaluation and inquiry. The analysis never skips unclassified turns to connect two other requests.
- **Recurrence.** A pattern must appear in two conversations on two dates with at least two phrasings. Numbers, chapter numbers and punctuation are normalized. A pattern qualifies as recurring across weeks only after at least three conversations spanning seven days or more. Contrary evidence appears separately and may simply reflect another context.
- **Limits.** The Chinese interface includes eleven categories of Chinese and English rules. The rules can miss sarcasm, ghostwritten text, mixed languages, paraphrases and automatically inserted content. Frequent discussion of a topic cannot establish a profession or identity. A request does not prove completion, and past delegation cannot authorize a new action.

To add a scenario, register the same key in `SIGNALS` in [analysis.py](turnportrait/analysis.py), `CUES` in [language.py](turnportrait/language.py) and [extended.py](turnportrait/extended.py). Define the scope, supporting expressions and contrary cues. Update the category table in `benchmark/metrics.py` when expanding the evaluation. Include positive cases, negations and repeated templates in synthetic data.

## Local hybrid analysis

Run from the source directory. Put the [multilingual-e5-small tokenizer](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/tokenizer.json) and [quantized ONNX weights](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/onnx/model_quantized.onnx) in the same directory as `tokenizer.json` and `model_quantized.onnx`. The program checks [pinned SHA-256 digests](turnportrait/vectors.py) and stops on a mismatch. Prepare dependencies and model files in advance. Analysis runs without downloading files.

```sh
python -m pip install ".[semantic]"
python -m turnportrait build --source jsonl=examples/orchard.jsonl --out ../orchard-semantic --train benchmark/v4/train.jsonl --encoder ../e5
python -m turnportrait verify --source jsonl=examples/orchard.jsonl --out ../orchard-semantic --train benchmark/v4/train.jsonl --encoder ../e5
```

Pass `--train` and `--encoder` together. Each run fits a classifier in memory using the specified synthetic training set and bundled phrases. Personal requests are used for prediction only. This implementation suits personal archives. The training matrix grows quadratically with training size and the query matrix grows with the number of records.

Requests longer than 180 characters use rules alone. A full-sentence highlight shows the span the model considered. Individual words may have little bearing on the interpretation. For matches inferred solely by the model, the following cases go to **数据说明 → 待复核** (Data notes → Needs review) and stay out of suggestions and exports.

- Requests to proceed or pause.
- Short phrases with fewer than eight meaningful characters.
- Text containing redaction markers.
- Tool preferences without signs of community interest or maintenance.

Some contrary evidence lacks a matching positive suggestion. Find it under `unmatched_limits` in `portrait.json`.

## Optional review with a local model

If you already run a trusted local OpenAI-compatible service with JSON Schema support, you can enable item-by-item review. TurnPortrait connects to no model by default.

```sh
python -m turnportrait build --source jsonl=examples/orchard.jsonl --review-port 8080 --model local --out ../orchard-reviewed
```

The application sends only candidate excerpts and their topics to `127.0.0.1` and follows no redirects. Check how your local service logs or forwards requests. The model can label an excerpt as supporting, unclear or irrelevant. Select **模型存疑** (Model concerns) to review disagreements. Original matches remain in the report, and the model cannot add or remove suggestions. A malformed response stops the build.

## Private files and verification

| Output | Contents |
| --- | --- |
| `report.html` | Self-contained offline report with quotations, filters and export |
| `profile.md` | Readable draft profile |
| `portrait.json` | Statistics, evidence locations, scope, contrary cues and matches the model questioned |
| `evidence.jsonl` | All cleaned, valid requests, searchable by `ref` |
| `votes.json` | Optional model review results, an empty object by default |
| `feedback.json` | Local copy of the feedback used in this build, with no annotations by default |
| `manifest.json` | Tool version, tie ordering and SHA-256 digests for each file |

Older reports without `tie_order` still use the original anonymous reference order during verification. Build a new report in a separate directory to use input order for tied timestamps.

Run `verify` against the existing directory using the original version, inputs, time zone and cutoff. It rereads sources, recreates outputs from saved model judgments and compares them byte for byte. Model review needs no repeat of `--review-port` or `--model`. Hybrid mode still needs the same `--train`, `--encoder`, Python environment and numerical dependencies. Verification detects source or file changes. It cannot validate the model's judgment or detect someone changing both the data and manifest together. Active logs can change counts. Keep a read-only snapshot first.

Basic redaction covers links, some paths and common tokens. Output may still contain names, business information and other sensitive material. Keep every output file private. TurnPortrait leaves the directory unencrypted and never updates an assistant's memory.

## Versions and evaluation

### v0.5.0

Keep, rewrite, ignore or undo suggestions. Mark a missed or misread request directly and choose whether to reuse the correction with later similar wording. All feedback is under your control and stays local. The default analysis applies to the current material alone.

[Orchard example](#try-the-orchard-example) · [Save and reuse feedback](#carry-feedback-into-your-next-report) · [Evaluation method and results](benchmark/v5/README.md) · [Individual predictions](benchmark/v5/results.json)

This round added 940 synthetic requests in multi-turn conversations and 324 feedback simulation records. On 240 independent confirmation cases, positive F1 rose from 0.405 to 0.430 for rules and from 0.689 to 0.696 for the hybrid method. Both 95% intervals for the differences include zero. The hybrid false-positive rate fell from 9.1% to 7.6%. The rule-based rate rose from 3.0% to 3.8%. Compare versions on the same requests because difficulty varies by batch.

In a purpose-built feedback simulation, direct annotations corrected 62 past errors. Of 56 later matches after enabling reuse, 55 improved and 1 stayed the same. These examples test learning and undo behavior. They cannot estimate benefits for real users. Run `python -m benchmark.v5 --check` for offline replay.

### v0.4.0 evaluation

Version 0.4.0 distinguishes “as usual” from “skip the usual approach this time.” The report shows both the current request and the earlier evidence. It carries context forward only for explicit references within a conversation. Archiving and execution permissions never carry over. An optional local hybrid classifier helps with short, indirect phrasing. Evidence records whether the match came from literal wording, prior context or whole-sentence semantic inference.

[Bilingual evaluation and model comparisons](benchmark/v4/README.md) · [Scores](benchmark/v4/results.json) · [Raw predictions](benchmark/v4/predictions)

This round added 2,002 synthetic requests in 550 scenarios. Another 200 independent requests tested which cases to send for review. Rules are the default. Hybrid mode needs extra model files. Installing the main program neither installs models nor accesses conversations.

On 528 independently written blind cases, positive F1 rose from 0.566 in v0.3.0 to 0.710 for the updated rules and 0.854 for the hybrid classifier before routing cases to review. Hybrid precision was 88.9%, recall was 82.3% and F1 for indirect phrasing was 0.858. After setting aside matches prone to error, positive F1 for results included in the profile was 0.840 on the same cases. The evaluation describes the routing rules and additional independent tests. These scores measure synthetic request classification. They say nothing about a person's identity or personality.

Run `python -m benchmark.v4 --check` to replay scores and both rule systems without model downloads.

### v0.3.0 evaluation

[Full results](benchmark/RESULTS.md) · [Method and replay commands](benchmark/README.md) · [Machine-readable results](benchmark/results.json)

The 350 synthetic Chinese and English requests were split into development, first holdout and additional blind sets. On the final 108 blind cases, micro-averaged F1 rose from 0.241 to 0.676 for positive requests and from 0.276 to 0.818 for contrary requests. Positive precision reached 90.7% and recall reached 53.8%. Many indirect requests still went undetected.

```sh
python -m benchmark --split all --check
```

Run `python -m unittest discover -s tests -v` to test the parsers, evidence rules, privacy checks and reproducibility. To install the command in a virtual environment, run `python -m pip install .`.

![mode](https://img.shields.io/badge/mode-offline--first-007f72?style=flat-square) ![python](https://img.shields.io/badge/python-3.10%2B-3265bc?style=flat-square) [![license](https://img.shields.io/badge/license-MIT-536579?style=flat-square)](LICENSE) [![Evaluation](https://github.com/wind127/turnportrait/actions/workflows/evaluation.yml/badge.svg)](https://github.com/wind127/turnportrait/actions/workflows/evaluation.yml)
