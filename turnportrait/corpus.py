"""Normalize untrusted exports. IDs, file names and original paths stay out of reports."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re

from .readers import read


def digest(*parts):
    data = json.dumps(parts, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return sha256(data.encode("utf-8", "surrogatepass")).hexdigest()


def instant(value):
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, (float, int)) or str(value).isdigit():
            number = float(value)
            return datetime.fromtimestamp(number / 1000 if number > 1e11 else number, timezone.utc)
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


_BLOCK = re.compile(
    r"<(pasted_content|long_text_quote|system[-_]reminder|image_local_path|instructions|"
    r"environment_context|ide_opened_file|ide_selection|user_instructions|additional_context)\b"
    r"[^>]*>.*?(?:</\1\b[^>]*>|\Z)", re.S | re.I
)
_NOISE = re.compile(
    r"^(?:# AGENTS\.md\b|<(?:(?:command|local-command|task-notification|system|"
    r"teammate-message|send_user_message|turn_aborted|hook|skill|external_|subagent_))"
    r"|\[Request interrupted|Name the task (?:described|specified) by\b|PLEASE IMPLEMENT THIS PLAN\b"
    r"|Run (?:initial )?local (?:integration|smoke) test\b)", re.I
)
_WRAP = re.compile(r"^# Files (?:mentioned|pasted) by the user\b", re.I)
_REQUEST = re.compile(r"(?im)^#{1,3}\s*My request(?: for [^:\n]+)?:\s*")
_MASKS = (
    (r"(?:\b\w{1,24}\\?://|www\.)[^\s<>\"，。！？、\])]+", "[LINK]"),
    (r"(?:[a-z]:[\\/]|~[/\\]|\\\\[^\\\s]+\\|/(?:home|users|mnt|tmp|var|opt|private)/)[^\r\n\t<>\"|，。？！、“”]*", "[PATH]"),
    (r"(?<![\w.+-])[\w.+-]{1,254}@[\w.-]{1,254}\.\w+|(?:sk[-_]|gh[pousr]_|github_pat_|eyJ)[\w.=-]{8,}"
     r"|[a-z0-9_=/+-]{28,}|(?<![0-9])\+?\d[\d -]{6,}\d", "[PRIVATE]"),
    (r"(?<![a-z])(?:pass(?:word|phrase)|secret|token|api.?key|access.?key|bearer|密码|密钥|验证码|授权码|账号)"
     r"""["']?(?:[ \t=:：]+(?:is\s+)?|(?:为|是)\s*)(?:"[^"]*"|'[^']*'|[^\s，。]+)""", "[PRIVATE]"),
)


def clean(text, audit):
    text = text.encode("utf8", "replace").decode().strip()
    if _WRAP.match(text):
        audit["attachment_wrappers"] += 1
        split = _REQUEST.split(text, maxsplit=1)
        text = split[1].strip() if len(split) == 2 else ""
    text = _REQUEST.sub("", text, count=1).strip()
    if _NOISE.search(text):
        return "", "generated_or_meta"
    text, n = _BLOCK.subn(" ", text)
    if n:
        audit["context_blocks"] += n
    text = re.sub(r"(?s)```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)", " [CODE] ", text)
    text = re.sub(r"(?im)^\s*>.*$|</?image>|\[image(?: #\d+)?\]", " ", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\u202a-\u202e\u2066-\u2069]", " ", text)
    for pattern, mask in _MASKS:
        text = re.sub(pattern, mask, text, flags=re.I | re.ASCII)
    text = " ".join(text.split())
    if not re.search(r"\w", re.sub(r"\[(?:LINK|CODE|PATH|PRIVATE)\]", "", text)):
        return "", "no_request"
    return text, ""


def collect(sources, offset=0, until=None):
    if not -12 <= offset <= 14:
        raise ValueError("UTC offset must be between -12 and +14")
    zone = timezone(timedelta(hours=offset))
    ceiling = instant(until) if until else None
    if until and ceiling is None:
        raise ValueError("Invalid cutoff time")
    counters, sources_seen = Counter(), Counter()
    events, seen = [], set()
    for kind, path in sources:
        for row in read(kind, path, counters):
            counters["input"] += 1
            when = instant(row.get("time"))
            if not when:
                counters["bad_time"] += 1
                continue
            if ceiling and when > ceiling:
                counters["after_cutoff"] += 1
                continue
            src = str(row.get("source") or kind)
            session = digest(src, str(row["session"]))[:16]
            # Generic labels may contain personal identifiers.
            if src not in ("claude", "chatgpt", "claude-code", "codex", "workbuddy", "jsonl"):
                src = "other"
            try:
                when_local = when.astimezone(zone).isoformat(timespec="microseconds")
            except OverflowError:
                counters["bad_time"] += 1
                continue
            raw = row["text"]
            identity = digest(session, str(row.get("id") or (when.isoformat(), raw)))[:16]
            if identity in seen:
                counters["duplicate_id"] += 1
                continue
            text, reason = clean(raw, counters)
            if reason:
                counters[reason] += 1
                continue
            seen.add(identity)
            sources_seen[src] += 1
            events.append(dict(ref=identity, session=session, source=src,
                               time=when_local, text=text))
    # A date-only export can give an entire conversation the same timestamp.
    # Stable sorting preserves turn order, including the anchor for a follow-up.
    events.sort(key=lambda e: e["time"])
    if not events:
        raise ValueError("No usable requests. Check the format, dates and selected files.")
    return events, dict(records=dict(counters), sources=dict(sources_seen),
                        offset=offset, until=until, accepted=len(events), fingerprint=digest(events))
