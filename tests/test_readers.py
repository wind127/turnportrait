import json
import stat
import tempfile
import unittest
import zipfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from turnportrait.readers import read


def part(text, kind="text"):
    return {"type": kind, "text": text}


def event(kind, **fields):
    return {"type": "event_msg", "timestamp": 0, "payload": {"type": kind, **fields}}


def node(text, parent=None, role="user", **metadata):
    return {
        "parent": parent,
        "message": {
            "id": "m-" + text, "author": {"role": role}, "create_time": 1.5,
            "content": {"parts": [text, {"asset_pointer": "ignore"}]},
            "metadata": metadata,
        },
    }


class ReadersTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.audit = Counter()

    def log(self, *records, name="sample.jsonl"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(map(json.dumps, records)) + "\n", encoding="utf-8")
        return path

    def load(self, kind, path):
        return list(read(kind, path, self.audit))

    def test_jsonl_preserves_turns_and_recovers_per_line(self):
        row = {"role": "user", "id": 53, "session": "s", "time": 0, "text": "  café\n"}
        path = self.log(row, {**row, "role": "assistant"}, [], None, row)
        with path.open("ab") as f:
            f.write(b'\xff\n{\n\n{"text":"final"}\n')
        expected = {**row, "source": "jsonl", "id": "53"}
        del expected["role"]
        self.assertEqual(self.load("jsonl", path), [
            expected, expected,
            dict(id="", session="sample", source="jsonl", time=None, text="final"),
        ])
        self.assertEqual(self.audit["invalid_json"], 2)
        self.assertEqual(self.audit["invalid_records"], 2)

    def test_directory_restricts_suffix_and_orders_files(self):
        self.log({"text": "b"}, name="z.JSONL")
        self.log({"text": "a"}, name="a/session.jsonl")
        self.log({"text": "ignore"}, name="a/other.json")
        self.assertEqual([r["text"] for r in self.load("jsonl", self.root)], ["a", "b"])
        self.assertEqual(self.audit["files"], 2)
        self.assertEqual(self.load("jsonl", self.root / "missing"), [])
        self.assertEqual(self.audit["file_errors"], 1)

    def test_nested_subagent_logs_and_jsonl_source_labels(self):
        self.log({"source": "codex", "text": "one"}, {"source": [], "text": "two"},
                 name="subagents/child/sample.jsonl")
        for kind in ("codex", "claude-code", "workbuddy"):
            self.assertEqual(self.load(kind, self.root), [])
        self.assertEqual(self.audit["subagent_files"], 3)
        rows = self.load("jsonl", self.root)
        self.assertEqual([r["source"] for r in rows], ["codex", "jsonl"])

    def test_symlinks_are_skipped(self):
        path = self.log({"text": "keep"})
        try:
            (self.root / "loop").symlink_to(self.root, target_is_directory=True)
            (self.root / "alias.jsonl").symlink_to(path)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual([r["text"] for r in self.load("jsonl", self.root)], ["keep"])
        self.assertEqual(self.audit["linked_paths"], 2)

    def test_symlink_and_junction_metadata_are_skipped(self):
        with patch.object(Path, "lstat") as status:
            for mode, flags in ((stat.S_IFLNK, 0), (stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
                status.return_value.st_mode = mode
                status.return_value.st_file_attributes = flags
                self.assertEqual(self.load("jsonl", self.root), [])
        self.assertEqual(self.audit["linked_paths"], 2)

    def test_codex_prefers_completed_user_items_across_file(self):
        path = self.log(
            event("user_message", message="old"),
            event("item_completed", item={"type": "AgentMessage", "content": [part("ignore")]}),
            event("item_completed", item={
                "type": "UserMessage", "id": "i",
                "content": [part("first"), part("ignore", "image"), part("last")],
            }),
            event("user_message", message="duplicate"),
            {"type": "session_meta", "payload": {"id": "s", "agent_path": "/root"}},
        )
        self.assertEqual(self.load("codex", path), [
            dict(source="codex", session="s", id="i", time=0, text="first\nlast")
        ])

    def test_codex_fallback_is_local_to_each_file(self):
        response = {"type": "response_item", "payload": {
            "role": "user", "content": [part("response", "input_text")],
        }}
        self.log(response, event("user_message", message="event"), name="a.jsonl")
        self.log(response, name="b.jsonl")
        rows = self.load("codex", self.root)
        self.assertEqual([(r["session"], r["text"]) for r in rows], [
            ("a", "event"), ("b", "response"),
        ])

    def test_codex_excludes_entire_subagent_files_even_with_late_metadata(self):
        for payload in ({"source": {"subagent": {}}}, {"agent_path": "/root/child"}):
            path = self.log(event("user_message", message="ignore"),
                            {"type": "session_meta", "payload": payload})
            self.assertEqual(self.load("codex", path), [])
        self.assertEqual(self.audit["subagent_files"], 2)

    def test_claude_code_ignores_internal_records_and_nontext(self):
        row = dict(type="user", sessionId="s", uuid="u", timestamp="2025-01-02",
                   message={"role": "user", "content": [part("one"), part("skip", "image")]})
        path = self.log(
            row, {**row, "message": {"role": "user", "content": "two"}},
            {**row, "message": {"role": "user", "content": [part("ignore", "tool_result")]}},
            {**row, "message": {"role": "assistant", "content": "ignore"}},
            *({**row, key: True} for key in (
                "isMeta", "agentId", "isSidechain", "isCompactSummary", "sourceToolUseID",
            )),
        )
        self.assertEqual(self.load("claude-code", path), [
            dict(source="claude-code", session="s", id="u", time="2025-01-02", text=text)
            for text in ("one", "two")
        ])

    def test_workbuddy_accepts_all_wrapped_text(self):
        wrapped = "before<user_query>first\nsecond</user_query>after"
        row = dict(type="message", role="user", content=[part(wrapped, "input_text")])
        path = self.log(
            row, {**row, "role": "assistant"}, {**row, "type": "event"},
            {**row, "content": [part(wrapped + "<user_query>third</user_query>")]},
            {**row, "content": [part(wrapped, "output_text")]},
            {**row, "content": [part("<user_query>incomplete", "input_text")]},
            {**row, "content": [part("unwrapped", "input_text")]},
        )
        self.assertEqual([r["text"] for r in self.load("workbuddy", path)],
                         ["first\nsecond", "first\nsecond\nthird"])

    def test_chatgpt_current_branch_and_hidden_messages(self):
        chat = dict(conversation_id="c", current_node="active", mapping={
            "hidden": node("ignore", is_visually_hidden_from_conversation=True),
            "start": node("one", "hidden"),
            "answer": node("skip", "start", "assistant"),
            "unused": node("discarded", "answer"),
            "active": node("two", "answer"),
        })
        self.assertEqual(self.load("chatgpt", self.log([chat], name="data.json")), [
            dict(source="chatgpt", session="c", id="m-" + text, time=1.5, text=text)
            for text in ("one", "two")
        ])

    def test_chatgpt_malformed_branches_terminate(self):
        chats = [
            {"mapping": {"a": node("one", "a")}, "current_node": "a"},
            {"mapping": {"b": node("two")}}, {"mapping": []}, None,
        ]
        rows = self.load("chatgpt", self.log(chats, name="data.json"))
        self.assertEqual([r["text"] for r in rows], ["one", "two"])
        self.assertEqual(self.audit["invalid_records"], 3)

    def test_claude_export_text_precedence(self):
        chat = {"uuid": "c", "chat_messages": [
            {"sender": "human", "uuid": "u", "text": "one", "content": [part("one")]},
            {"sender": "human", "text": "", "content": [part("two"), part("skip", "image")]},
            {"sender": "assistant", "text": "ignore"},
        ]}
        rows = self.load("claude", self.log(chat, name="data.json"))
        self.assertEqual([(r["session"], r["id"], r["text"]) for r in rows],
                         [("c", "u", "one"), ("c", "", "two")])

    def test_claude_deflated_archive_skips_link_entries(self):
        path = self.root / "export.zip"
        data = json.dumps([{"chat_messages": [{"sender": "human", "text": "keep"}]}])
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("conversations.json", data)
            link = zipfile.ZipInfo("dir/conversations.json")
            link.external_attr = stat.S_IFLNK << 16
            z.writestr(link, data)
        self.assertEqual([r["text"] for r in self.load("claude", path)], ["keep"])
        self.assertEqual(self.audit["unsupported_paths"], 1)

    def test_zip_reads_conversation_shards_without_extraction(self):
        path = self.root / "export.zip"
        data = json.dumps([{"mapping": {"a": node("one")}}])
        with zipfile.ZipFile(path, "w") as z:
            for name in ("dir/conversations-000.json", "conversations.json", "other.json",
                         "../conversations.json", "/conversations.json"):
                z.writestr(name, data)
            z.writestr("conversations-001.json", "{")
        self.assertEqual(len(self.load("chatgpt", path)), 2)
        self.assertEqual(self.audit["invalid_json"], 1)
        self.assertEqual(list(self.root.iterdir()), [path])
        with patch("turnportrait.readers._ZIP_BUDGET", len(data)):
            self.assertEqual(len(self.load("chatgpt", path)), 1)
            self.assertEqual(self.audit["archive_limits"], 2)

    def test_unreadable_and_unrelated_archives(self):
        path = self.log("bad", name="bad.zip")
        self.assertEqual(self.load("claude", path), [])
        self.assertEqual(self.audit["archive_errors"], 1)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("other.json", "{}")
        self.assertEqual(self.load("claude", path), [])
        self.assertEqual(self.audit["missing_conversations"], 1)
