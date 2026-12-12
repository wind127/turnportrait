"""Read user-authored turns from local logs and account exports."""

from __future__ import annotations

import json
import re
import stat
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

KINDS = ("jsonl", "codex", "claude-code", "workbuddy", "chatgpt", "claude")
_EXPORTS = {"chatgpt", "claude"}
_CONVERSATIONS = re.compile(r"conversations(?:[-_]\d+)?\.json", re.I)
_ZIP_BUDGET = 256 * 1024 * 1024  # Uncompressed bytes across selected members.
_INVALID = object()


def _obj(value):
    return value if isinstance(value, dict) else {}


def _id(value):
    return str(value) if type(value) in (str, int) else ""


def _parts(content, *types):
    if not isinstance(content, list):
        return ""
    return "\n".join(
        part["text"] for part in content
        if _obj(part).get("type") in types and isinstance(part.get("text"), str)
    )


def _queries(content):
    queries = []
    for segment in _parts(content, "input_text", "text").split("<user_query>")[1:]:
        text, end, _ = segment.partition("</user_query>")
        if end and text:
            queries.append(text)
    return "\n".join(queries)


def _turn(source, session, identifier, timestamp, text):
    return dict(source=source, session=session, id=_id(identifier), time=timestamp, text=text)


def _files(path, recursive, audit):
    pending = [path]
    while pending:
        current = pending.pop()
        try:
            info = current.lstat()
            flags = getattr(info, "st_file_attributes", 0)
            if stat.S_ISLNK(info.st_mode) or flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                audit["linked_paths"] += 1
            elif stat.S_ISDIR(info.st_mode) and recursive:
                pending.extend(sorted(current.iterdir(), reverse=True))
            elif stat.S_ISREG(info.st_mode):
                if current == path or current.suffix.lower() == ".jsonl":
                    yield current
            else:
                audit["unsupported_paths"] += 1
        except OSError:
            audit["file_errors"] += 1


def _json(data, audit):
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        audit["invalid_json"] += 1
        return _INVALID


def _records(path, audit):
    with path.open("rb") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = _json(line, audit)
            if isinstance(record, dict):
                yield record
            elif record is not _INVALID:
                audit["invalid_records"] += 1


def _codex(records, stem, audit):
    # A log can contain several representations of every turn. Choose one
    # representation for the whole file, including when metadata arrives late.
    session = stem
    best = 0
    turns = []
    for event in records:
        payload = _obj(event.get("payload"))
        kind = event.get("type")
        if kind == "session_meta":
            source = payload.get("source")
            if (source == "subagent" or "subagent" in _obj(source)
                    or payload.get("agent_path") not in (None, "", "root", "/root")):
                audit["subagent_files"] += 1
                return
            session = _id(payload.get("id")) or session
            continue
        if kind == "event_msg" and payload.get("type") == "item_completed":
            item = _obj(payload.get("item"))
            if item.get("type") != "UserMessage":
                continue
            priority, text = 3, _parts(item.get("content"), "text")
        elif kind == "event_msg" and payload.get("type") == "user_message":
            item = payload
            priority, text = 2, payload.get("message")
        elif kind == "response_item" and payload.get("role") == "user":
            item = payload
            priority, text = 1, _parts(payload.get("content"), "input_text", "text")
        else:
            continue
        if not isinstance(text, str) or not text:
            audit["nontext_messages"] += 1
            continue
        if priority > best:
            turns.clear()
            best = priority
        if priority == best:
            turns.append((item.get("id"), event.get("timestamp"), text))
    for identifier, timestamp, text in turns:
        yield _turn("codex", session, identifier, timestamp, text)


def _log(kind, records, stem, audit):
    if kind == "codex":
        yield from _codex(records, stem, audit)
        return
    for row in records:
        source = kind
        if kind == "jsonl":
            if row.get("role", "user") != "user":
                continue
            if isinstance(row.get("source"), str):
                source = row["source"]
            session = _id(row.get("session")) or stem
            identifier = row.get("id")
            timestamp = row.get("time", row.get("timestamp"))
            text = row.get("text")
        elif kind == "claude-code":
            message = _obj(row.get("message"))
            if row.get("type") != "user" or message.get("role") != "user":
                continue
            if any(row.get(key) for key in (
                "isMeta", "isSidechain", "agentId", "isCompactSummary",
                "isVisibleInTranscriptOnly", "isSynthetic", "toolUseResult",
                "sourceToolUseID", "sourceToolUseId",
            )):
                audit["excluded_messages"] += 1
                continue
            session = _id(row.get("sessionId")) or stem
            identifier = row.get("uuid") or message.get("id")
            timestamp = row.get("timestamp")
            content = message.get("content")
            text = content if isinstance(content, str) else _parts(content, "text")
        else:  # WorkBuddy
            if row.get("type") != "message" or row.get("role") != "user":
                continue
            session = _id(row.get("session_id")) or stem
            identifier = row.get("id")
            timestamp = row.get("timestamp")
            text = _queries(row.get("content"))
            if not text:
                audit["excluded_messages"] += 1
                continue
        if isinstance(text, str) and text:
            yield _turn(source, session, identifier, timestamp, text)
        else:
            audit["nontext_messages"] += 1


def _nodes(conversation, audit):
    mapping = _obj(conversation.get("mapping"))
    current = conversation.get("current_node")
    if current is None:
        yield from mapping.values()
        return
    branch, seen = [], set()
    while current is not None:
        if not isinstance(current, str) or current in seen or current not in mapping:
            audit["invalid_records"] += 1
            break
        seen.add(current)
        node = _obj(mapping[current])
        branch.append(node)
        current = node.get("parent")
    yield from reversed(branch)


def _export(kind, data, stem, audit):
    if data is _INVALID:
        return
    if isinstance(data, dict):
        data = data.get("conversations", [data])
    if not isinstance(data, list):
        audit["invalid_records"] += 1
        return
    for position, conversation in enumerate(data):
        chat = _obj(conversation)
        fallback = f"{stem}/{position}" if len(data) > 1 else stem
        if kind == "chatgpt" and isinstance(chat.get("mapping"), dict):
            session = _id(chat.get("id")) or _id(chat.get("conversation_id")) or fallback
            for node in _nodes(chat, audit):
                msg = _obj(_obj(node).get("message"))
                if _obj(msg.get("author")).get("role") != "user":
                    continue
                meta = _obj(msg.get("metadata"))
                if meta.get("is_visually_hidden_from_conversation") or meta.get("is_user_system_message"):
                    audit["excluded_messages"] += 1
                    continue
                parts = _obj(msg.get("content")).get("parts")
                text = "\n".join(p for p in parts if isinstance(p, str)) if isinstance(parts, list) else ""
                if text:
                    yield _turn(kind, session, msg.get("id"), msg.get("create_time"), text)
                else:
                    audit["nontext_messages"] += 1
        elif kind == "claude" and isinstance(chat.get("chat_messages"), list):
            session = _id(chat.get("uuid")) or _id(chat.get("id")) or fallback
            for message in chat["chat_messages"]:
                msg = _obj(message)
                if msg.get("sender") != "human":
                    continue
                text = msg.get("text")
                if not isinstance(text, str) or not text:
                    text = _parts(msg.get("content"), "text")
                if text:
                    yield _turn(kind, session, msg.get("uuid"), msg.get("created_at"), text)
                else:
                    audit["nontext_messages"] += 1
        else:
            audit["invalid_records"] += 1


def _archive(kind, path, audit):
    budget = _ZIP_BUDGET
    found = False
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            name = PurePosixPath(member.filename.replace("\\", "/"))
            if not _CONVERSATIONS.fullmatch(name.name):
                continue
            if (member.is_dir() or name.is_absolute() or ".." in name.parts
                    or ":" in name.as_posix() or stat.S_ISLNK(member.external_attr >> 16)):
                audit["unsupported_paths"] += 1
                continue
            found = True
            # Stored and deflated entries support bounded reads in zipfile.
            if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                audit["archive_errors"] += 1
                continue
            if member.file_size > budget:
                audit["archive_limits"] += 1
                continue
            budget -= member.file_size
            try:
                with archive.open(member) as stream:
                    data = _json(stream.read(), audit)
            except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error):
                audit["archive_errors"] += 1
                continue
            yield from _export(kind, data, name.stem, audit)
    if not found:
        audit["missing_conversations"] += 1


def read(kind: str, path: Path, audit: Counter) -> Iterator[dict]:
    """Yield raw turns. Directories select JSONL logs only. Never extract ZIPs."""
    if kind not in KINDS:
        raise ValueError(f"Unknown input format: {kind}")
    for file in _files(Path(path), kind not in _EXPORTS, audit):
        audit["files"] += 1
        if kind in ("codex", "claude-code", "workbuddy") and any(
            part.casefold() == "subagents" for part in file.parent.parts
        ):
            audit["subagent_files"] += 1
            continue
        try:
            if kind not in _EXPORTS:
                fallback = file.stem if file == path else file.relative_to(path).with_suffix("").as_posix()
                yield from _log(kind, _records(file, audit), fallback, audit)
            elif file.suffix.lower() == ".zip":
                yield from _archive(kind, file, audit)
            else:
                yield from _export(kind, _json(file.read_bytes(), audit), file.stem, audit)
        except (zipfile.BadZipFile, UnicodeError, EOFError):
            audit["archive_errors"] += 1
        except OSError:
            audit["file_errors"] += 1
