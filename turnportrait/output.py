"""A self-contained report, an evidence ledger and reproducibility checks."""

from hashlib import sha256
from pathlib import Path
import html
import json
import re

from . import __version__
from .analysis import analyze, candidates
from .corpus import digest
from .reviewer import OPTIONS
from .phrases import discover
from .feedback import attach, load
from .screen import profile

FILES = ("portrait.json", "profile.md", "report.html", "evidence.jsonl", "votes.json", "feedback.json")


def serialize(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def markdown_text(s):
    return re.sub(r"([\\`*_\[\]!~|])", r"\\\1", html.escape(s))


def markdown(p):
    a = p["audit"]
    lines = ["# 我的 AI 协作档案", "",
             f"{p['first']} 至 {p['last']}，{p['sessions']} 个会话，"
             f"{a['accepted']} 条有效请求，覆盖 {p['days']} 个活跃日。", "",
             "下列内容是供本人判断的建议。原句经过基础遮盖和空白整理。"
             "不同任务可能要求相反的处理方式，未经确认请勿作为长期规则。", ""]
    if p["engine"] == "hybrid":
        lines.extend(["使用本地向量模型补充短请求的判读。语义候选需核对整句话。", ""])
    if p.get("feedback_info"):
        info = p["feedback_info"]
        lines.extend([f"反馈已应用 {info['applied']} 项，后续表达匹配 {info['learned']} 项，"
                      f"过期 {info['stale']} 项，冲突未采用 {info['conflicts']} 项。", ""])
    for c in p["cards"]:
        if c.get("decision") == "skip":
            continue
        status = {"edit": "（本人改写）", "keep": "（已采纳）"}.get(c.get("decision"), "")
        advice = "我的改写　" + markdown_text(c["edited"]) if c.get("edited") else c["advice"]
        lines.extend([f"## {c['title']}{status}", "", advice, "",
                      f"适用场景为{c['scope']}。{c['boundary']}", "",
                      f"{c['level']}，共 {len(c['support'])} 条，分布在 {c['sessions']} 个会话和 "
                      f"{c['days']} 天。归一化后有 {c['shapes']} 种表述。", ""])
        if a.get("reviewed"):
            flagged = sum(r["key"] == c["key"] for r in p["flagged"])
            lines.extend([f"本机模型对 {flagged} 条匹配存疑，详见交互报告。", ""])
        for key, prefix in [("support", "依据"), ("limits", "另一个情境")]:
            for r in c[key][:3]:
                method = {"vector": "整句语义", "rule": "直接匹配", "context": "联系上文", "cue": "补充表达",
                          "feedback": "本人标注", "learned": "复用已确认的表达"}[r["method"]]
                lines.extend([f"- {prefix}　{method}　{r['time']}　{r['source']}　`{r['ref']}`",
                              f"  > {markdown_text(r['quote'])}", ""])
                if "previous" in r:
                    prev = r["previous"]
                    lines.extend([f"  同一会话上一条 `{prev['ref']}`", f"  > {markdown_text(prev['quote'])}", ""])
    if p["cards"] and all(c.get("decision") == "skip" for c in p["cards"]):
        lines.extend(["你已忽略全部建议，可在交互报告中撤销。", ""])
    if not p["cards"]:
        lines.extend(["没有匹配的候选。可以先检查输入、日期和语言。", ""])
    skipped = {c["key"] for c in p["cards"] if c.get("decision") == "skip"}
    pending = [item for item in p.get("pending", ()) if item["key"] not in skipped]
    if pending:
        lines.extend(["## 待复核", "", "下列推断未计入建议、复现次数或导出内容。", ""])
        for item in pending:
            direction = "正向" if item["side"] == "labels" else "反向"
            h = item["evidence"]
            lines.extend([f"- {item['title']}（{direction}）　{item['why']}　`{h['ref']}`",
                          f"  > {markdown_text(h['quote'])}", ""])
    lines.extend(["## 话题索引", "", "话题按词语命中归类，允许重叠。", ""])
    for t in p["topics"]:
        lines.append(f"- {t['name']}　{t['sessions']} 个会话，{t['count']} 条")
    lines.extend(["", "## 复核说明", "",
                  "证据编号可在 evidence.jsonl 中查到整理后的完整请求。"
                  "portrait.json 含全部命中和其他情境。反向线索需要结合原文判断。", "",
                  f"语料指纹　`{a['fingerprint']}`", ""])
    return "\n".join(lines)


def render(p):
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    data = serialize(p).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return template.replace("__PORTRAIT_DATA__", data)


def contents(events, audit, votes, decisions=None):
    decisions = decisions or profile(events)
    for_report = analyze(events, dict(audit, reviewed=bool(votes)), votes, decisions)
    attach(for_report, events, decisions)
    for_report["phrases"] = discover(events)
    for_report["pending"] = getattr(decisions, "pending", [])
    return {
        "portrait.json": serialize(for_report) + "\n",
        "profile.md": markdown(for_report),
        "report.html": render(for_report),
        "evidence.jsonl": "".join(serialize(row) + "\n" for row in events),
        "feedback.json": serialize(for_report["feedback"]) + "\n",
        "votes.json": serialize(votes) + "\n",
    }


def guard(dest):
    resolved = dest.resolve()
    if dest.exists() or dest.is_symlink():
        raise ValueError("Choose a new output directory. Existing files are never replaced.")
    if any((p / ".git").exists() for p in (resolved, *resolved.parents)):
        raise ValueError("Pick a private directory outside any Git checkout.")


def write(dest, events, audit, votes, decisions=None):
    guard(dest)
    bundle = contents(events, audit, votes, decisions)
    dest.mkdir(mode=0o700, parents=True)
    checks = {}
    for name, data in bundle.items():
        data = data.encode("utf8")
        with (dest / name).open("xb") as f:
            f.write(data)
        checks[name] = sha256(data).hexdigest()
    manifest = dict(version=__version__, tie_order="input", sha256=checks)
    (dest / "manifest.json").write_bytes((serialize(manifest) + "\n").encode())


def verify(folder, events, audit, decisions=None, *, train=None, encoder=None, feedback_path=None):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if not isinstance(manifest, dict) or manifest.get("version") != __version__:
        raise ValueError("Use the original TurnPortrait version for verification")
    checks = manifest.get("sha256")
    if not isinstance(checks, dict) or set(checks) != set(FILES):
        raise ValueError("Unexpected or incomplete file list in report manifest")
    if "tie_order" not in manifest:
        # Earlier reports ordered ties by anonymous reference. Replay that
        # order before deriving context, without modifying the caller's data.
        events = sorted(events, key=lambda e: (e["time"], e["ref"]))
        audit = dict(audit, fingerprint=digest(events))
    elif manifest["tie_order"] != "input":
        raise ValueError("Unknown request order in report manifest")
    decisions = decisions or profile(events, train, encoder, load(feedback_path or folder / "feedback.json"))
    votes = json.loads((folder / "votes.json").read_bytes())
    expected = {rule.key + "/" + h["ref"] for rule, hits, _ in candidates(events, decisions) for h in hits}
    if not isinstance(votes, dict) or (votes and set(votes) != expected) or any(
            v not in OPTIONS for v in votes.values()):
        raise ValueError("Invalid vote ledger")
    for name, data in contents(events, audit, votes, decisions).items():
        saved = (folder / name).read_bytes()
        if saved != data.encode() or sha256(saved).hexdigest() != checks[name]:
            raise ValueError(f"Reproduction failed for {name}")
    return len(events)
