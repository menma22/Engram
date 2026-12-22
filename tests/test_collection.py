import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dreaming/scripts"))
import collect_sessions as cs


T = "2026-12-20T15:00:00Z"
PREV = "2026-12-20T14:59:59Z"


def start(sid, **kw):
    return dict(type="session_meta", payload=dict(id=sid, **kw))


def item(text, role="user", at=T, **kw):
    return dict(type="response_item", timestamp=at, payload=dict(
        type="message", role=role, content=[dict(type="input_text", text=text)], **kw))


def lines(*rows):
    return "".join(cs.encode(row) + "\n" for row in rows).encode()


class CollectionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.state = self.folder / ".git" / "state"
        self.roots = []
        for source in cs.SOURCES:
            root = self.folder / source
            root.mkdir()
            self.roots += ["--root", f"{source}={root}"]
        self.file = self.folder / "codex" / "main.jsonl"

    def read(self, batch, *options, day=None):
        self.out = self.folder / batch
        args = ["day", "--date", day] if day else ["collect", "--state", str(self.state)]
        cs.collect(cs.parse([*args, "--out", str(self.out), *self.roots, *options]))
        self.manifest = json.loads((self.out / "manifest.json").read_text("utf-8"))
        return [json.loads(line) for s in self.manifest["sessions"]
                for line in (self.out / s["file"]).read_text("utf-8").splitlines()]

    def ack(self, name=None):
        out = self.folder / name if name else self.out
        return cs.commit(cs.parse(["commit", "--state", str(self.state), "--out", str(out)]))

    def test_default_sources_and_explicit_roots(self):
        self.enterContext(patch.object(cs, "ROOT", self.folder))
        self.enterContext(patch.object(Path, "home", return_value=self.folder))
        self.assertEqual(list(cs.roots(None)), [])
        defaults = [("codex", self.folder / ".codex/sessions"),
                    ("codex", self.folder / ".codex/archived_sessions"),
                    ("claude", self.folder / ".claude/projects")]
        for _, folder in defaults:
            folder.mkdir(parents=True)
        self.assertEqual(list(cs.roots(None)), [])
        config = self.folder / ".git/engram/config.json"
        config.parent.mkdir(parents=True)
        profiles = {k: str(p.parent.resolve()) for k, p in defaults}
        config.write_text(cs.encode({"repository": "example/notes", "profiles": profiles,
                                     "chatgpt_root": "chatgpt"}), encoding="utf-8-sig")
        self.assertEqual(list(cs.roots(None)), [*defaults, ("chatgpt", (self.folder / "chatgpt").resolve())])
        self.assertEqual(list(cs.roots([f"codex={self.file.parent}"])), [("codex", self.file.parent.resolve())])
        for invalid in ["missing", "", None]:
            config.write_text(cs.encode({"chatgpt_root": invalid}), encoding="utf-8")
            with self.assertRaises(ValueError):
                list(cs.roots(None))
        with self.assertRaises(ValueError):
            list(cs.roots([f"claude={self.folder / 'missing'}"]))

    def test_only_installed_profile_is_read(self):
        self.enterContext(patch.object(cs, "ROOT", self.folder))
        self.enterContext(patch.object(Path, "home", return_value=self.folder))
        for folder in (".codex/sessions", ".claude/projects", "work/sessions"):
            (self.folder / folder).mkdir(parents=True)
        config = self.folder / ".git/engram/config.json"
        config.parent.mkdir(parents=True)
        profile = (self.folder / "work").resolve()
        config.write_text(cs.encode({"profiles": {"codex": str(profile)}}), encoding="utf-8")
        self.assertEqual(list(cs.roots(None)), [("codex", profile / "sessions")])

    def test_only_commit_advances_cursor_and_continuations_survive(self):
        self.file.write_bytes(lines(start("id"), item("first")))
        a = self.read("a")
        self.assertFalse(self.state.exists())
        self.assertEqual(a, self.read("b"))
        self.assertEqual(1, self.ack()["committed"])
        with self.assertRaisesRegex(ValueError, "stale"):
            self.ack("a")
        self.assertEqual([], self.read("c"))
        self.assertEqual(0, self.manifest["scanned"])
        with self.file.open("ab") as fh:
            fh.write(lines(item("next", "assistant", phase="final_answer")))
        rows = self.read("d")
        self.assertEqual(["next"], [r["text"] for r in rows])
        self.assertEqual(("id", 3), (rows[0]["session_id"], rows[0]["line"]))
        self.assertEqual(str(self.file.resolve()), rows[0]["path"])
        self.assertEqual("2026-12-21T00:00:00+09:00", rows[0]["at"])

    def test_retry_after_job_interruption_keeps_newer_progress(self):
        self.file.write_bytes(lines(start("id"), item("first")))
        self.read("a")
        result = self.ack()
        self.assertEqual(result, self.ack())
        with self.file.open("ab") as fh:
            fh.write(lines(item("second")))
        self.assertEqual(["second"], [r["text"] for r in self.read("b")])
        self.ack()
        self.assertEqual(result, self.ack("a"))
        self.assertEqual([], self.read("c"))
        self.assertEqual(0, self.manifest["scanned"])

    def test_visibility_and_automation(self):
        self.file.write_bytes(lines(
            start("main"), item("# AGENTS.md instructions for X"),
            item("config", internal_chat_message_metadata_passthrough={
                "content_item_kinds": ["additional_content.codex_apps_open_page"]}),
            item("hook", internal_chat_message_metadata_passthrough={
                "content_item_metadata": [{"provenance": {"hook": True}}]}),
            item("  <hook_prompt>automated</hook_prompt>"),
            item("real"), item("ENGRAM_AUTOMATION in a later question"),
            item("skip","developer"), item("skip","system"),
            item("skip","assistant",phase="analysis"), item("skip","assistant",recipient="tool"),
            {"type": "response_item", "payload": {"type": "reasoning"}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "repeat"}},
            item("answer", "assistant", phase="final_answer")))
        for name, meta in [("sub", dict(source={"subagent": {}})),
                           ("job", dict(thread_source="automation"))]:
            (self.file.parent / f"{name}.jsonl").write_bytes(lines(start(name, **meta), item("skip")))
        (self.file.parent / "auto.jsonl").write_bytes(lines(
            start("auto"), item("<environment_context>"), item("  ENGRAM_AUTOMATION\nturn")))
        rows = self.read("a")
        self.assertEqual(["real", "ENGRAM_AUTOMATION in a later question", "answer"],
                         [r["text"] for r in rows])

    def test_claude_and_chatgpt_snapshots(self):
        def msg(role, content, **kw):
            return dict(type=role, sessionId="claude", timestamp=T,
                        message=dict(role=role, content=content), **kw)
        p = self.folder / "claude"
        (p / "a.jsonl").write_bytes(lines(
            msg("user","question"), msg("user","hidden",isMeta=True),
            msg("user","<hook_prompt>automated</hook_prompt>"),
            msg("user", [{"type": "tool_result","text":"hidden"}]),
            msg("assistant", [{"type":"thinking","text":"hidden"},{"type":"text","text":"reply"}])))
        (p / "subagents").mkdir()
        (p / "subagents/child.jsonl").write_bytes(lines(msg("user","child")))
        raw = dict(thread=dict(id="thread"), turns=[dict(
            startedAt=1797778800, completedAt=1797778801, items=[
                dict(type="userMessage",id="hook",content=[
                    dict(type="text",text="<hook_prompt>automated</hook_prompt>")]),
                dict(type="agentMessage",id="echo",text="<hook_prompt>echo</hook_prompt>"),
                dict(type="userMessage",id="q",content=[dict(type="text",text="ask")]),
                dict(type="agentMessage",id="a",text="answer",truncated=True)])])
        for name in ["day1", "day2"]:
            (self.folder / "chatgpt" / f"{name}.json").write_text(cs.encode(raw), encoding="utf-8")
        rows = self.read("a")
        self.assertCountEqual(["question","reply","ask","answer"], [r["text"] for r in rows])
        answer = next(r for r in rows if r["text"] == "answer")
        self.assertTrue(answer["truncated"])
        self.assertIsNone(answer["line"])
        self.assertEqual("a", answer["message_id"])

    def test_jst_day_is_independent_and_since_is_temporary(self):
        self.file.write_bytes(lines(start("id"), item("before", at=PREV), item("midnight"),
                                    item("after", at="2026-12-21T15:00:00Z")))
        os.utime(self.file, (1800000000, 1800000000))
        rows = self.read("a","--since","2026-12-21")
        self.assertEqual(["midnight","after"], [r["text"] for r in rows])
        self.assertTrue(self.manifest["has_more"])
        self.ack()
        self.assertEqual(["before"], [r["text"] for r in self.read("b")])
        self.ack()
        self.assertEqual(["midnight"], [r["text"] for r in self.read("c", day="2026-12-21")])
        with self.assertRaises(ValueError):
            self.ack()
        self.assertEqual([], self.read("d"))

    def test_retry_bad_source_with_limit(self):
        broken = self.file.parent / "bad.jsonl"
        broken.write_bytes(b"{")
        self.file.write_bytes(lines(start("old"), item("older")))
        new = self.file.parent / "new.jsonl"
        new.write_bytes(lines(start("new"), item("newer")))
        for i, path in enumerate([self.file, new, broken]):
            os.utime(path, (1800000000+i, 1800000000+i))
        rows = self.read("a", "--limit", "1")
        self.assertEqual(["newer"], [r["text"] for r in rows])
        self.assertTrue(self.manifest["has_more"])
        self.assertEqual(1, len(self.manifest["errors"]))
        self.ack()
        broken.write_bytes(lines(start("fixed"), item("repaired")))
        self.assertCountEqual(["older","repaired"], [r["text"] for r in self.read("b")])

    @unittest.skipUnless(cs.zstd, "zstd support not installed")
    def test_archive_conversion_deduplicates(self):
        self.file.write_bytes(lines(start("id"), item("same")))
        self.read("a")
        self.ack()
        compressed = self.file.with_suffix(".jsonl.zst")
        with cs.zstd.open(compressed,"wb") as stream:
            stream.write(self.file.read_bytes() + lines(item("new")))
        self.assertEqual(["new"], [r["text"] for r in self.read("b")])
        self.assertFalse(self.manifest["errors"])


if __name__ == "__main__":
    unittest.main()
