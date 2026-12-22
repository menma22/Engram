import contextlib
from datetime import datetime, timedelta
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "skills/dreaming/scripts"), *sys.path]):
    import collect_sessions as cs
    import skill_scout as scout


NOW = datetime(2026, 12, 21, 10, 57, 5, tzinfo=cs.JST)
START = datetime(2026, 12, 20, 11, tzinfo=cs.JST)


def item(text, at=NOW, role="user"):
    return dict(type="response_item", timestamp=at.isoformat(), payload=dict(
        type="message", role=role, content=[dict(type="input_text", text=text)]))


def append(path, *rows):
    with path.open("a", encoding="utf-8") as stream:
        for row in rows:
            stream.write(cs.encode(row) + "\n")
    os.utime(path, (NOW.timestamp(), NOW.timestamp()))


class SkillScoutTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(contextlib.chdir(self.root))
        self.enterContext(patch.object(cs, "ROOT", self.root))
        self.target = self.enterContext(patch.object(scout.github_target, "target",
                                                    return_value=("local", "example/notes")))
        self.local = self.root / ".git/engram"
        self.local.mkdir(parents=True)
        self.job = self.local / "skill-scout"
        self.profile = self.root / "codex"
        self.folder = self.profile / "sessions"
        self.folder.mkdir(parents=True)
        self.file = self.folder / "one.jsonl"
        self.settings = dict(repository="example/notes", profiles=dict(codex=str(self.profile)))
        self.configure()

    def configure(self):
        scout.write(self.local / "config.json", self.settings)

    def begin(self, now=NOW, *options):
        info = scout.execute(scout.parse(["begin", *options]), now)
        self.inputs = Path(info["inputs"])
        self.assertTrue(self.inputs.is_relative_to(self.job))
        self.manifest = scout.read(self.inputs / "manifest.json")
        self.rows = [json.loads(line) for s in self.manifest["sessions"]
                     for line in (self.inputs / s["file"]).read_text("utf-8").splitlines()]
        self.assertEqual(len(self.rows), info["message_count"])
        return info

    def finish(self, key):
        return scout.execute(scout.parse(["finish", key, "--reviewed"]), NOW)

    def test_early_run_resume_and_late_arrival_after_gap(self):
        second = timedelta(seconds=1)
        midnight = NOW.replace(hour=0, minute=0, second=0)
        append(self.file, item("before", START - second), item("start", START),
               item("midnight", midnight, "assistant"), item("end"), item("next", NOW + second))
        info = self.begin()
        key = info["run"]
        self.assertEqual((info["from_jst"], info["until_jst"]), (START.isoformat(), NOW.isoformat()))
        self.assertEqual([r["text"] for r in self.rows], ["start", "midnight", "end"])
        self.assertEqual([r["day"] for r in self.rows], ["2026-12-20", "2026-12-21", "2026-12-21"])
        self.assertFalse(any(r["late"] for r in self.rows))
        append(self.file, item("late", START + second), item("during outage", NOW + timedelta(days=1)))
        later = NOW + timedelta(days=3)
        self.assertEqual(self.begin(later), dict(info, resumed=True))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            scout.parse(["finish", key])
        with self.assertRaises(ValueError):
            self.finish("other-run")
        self.assertFalse(cs.cursor(self.job).exists())
        self.assertEqual(self.finish(key), self.finish(key))
        following = self.begin(later)
        self.assertEqual(following["from_jst"], NOW.isoformat())
        self.assertEqual([(r["text"], r["late"]) for r in self.rows],
                         [("late", True), ("next", False), ("during outage", False)])
        self.finish(following["run"])
        self.assertEqual(self.begin(later)["message_count"], 0)
        self.assertEqual(self.manifest["scanned"], 0)

    def test_future_rows_in_an_unchanged_file_are_revisited(self):
        append(self.file, item("wait", NOW + timedelta(seconds=1)))
        first = self.begin()
        self.assertEqual(first["message_count"], 0)
        self.finish(first["run"])
        self.assertEqual(self.begin(NOW + timedelta(minutes=1))["message_count"], 1)

    def test_sources_automation_truncation_and_other_jobs(self):
        for name in ("dream", "timeline"):
            (self.local / name).mkdir()
            (self.local / name / "last.json").write_bytes(b"unchanged")
        (self.root / "inbox").mkdir()
        (self.root / "inbox/keep.md").write_bytes(b"untouched")
        archive = self.profile / "archived_sessions"
        archive.mkdir()
        append(archive / "main.jsonl", item("original"))
        append(self.file, item("ENGRAM_AUTOMATION scheduled"), item("automated reply", role="assistant"))
        append(self.folder / "bot.jsonl", dict(type="session_meta", payload=dict(thread_source="automation")),
               item("automatic"))
        claude = self.root / "claude/projects"
        claude.mkdir(parents=True)
        self.settings["profiles"]["claude"] = str(claude.parent)
        append(claude / "a.jsonl", dict(type="user", timestamp=NOW.isoformat(), message=dict(content="manual")))
        chat = self.root / "chatgpt"
        chat.mkdir()
        self.settings["chatgpt_root"] = str(chat)
        self.configure()
        doc = dict(thread=dict(id="example"), turns=[dict(
            startedAt=NOW.timestamp(), completedAt=NOW.timestamp(), items=[
                dict(type="userMessage", id="q", content="request"),
                dict(type="agentMessage", id="a", text="partial", truncated=True)])])
        for index in (1, 2):
            append(chat / f"{index}.json", doc)
        doc["turns"][0]["items"][0]["content"] = "ENGRAM_AUTOMATION task"
        append(chat / "auto.json", doc)
        info = self.begin()
        self.assertEqual((info["session_count"], info["errors"], info["truncated"]), (3, 0, 1))
        self.assertCountEqual([r["text"] for r in self.rows], ["original", "manual", "request", "partial"])
        self.assertNotIn("partial", cs.encode(info))
        self.finish(info["run"])
        for name in ("dream", "timeline"):
            self.assertEqual((self.local / name / "last.json").read_bytes(), b"unchanged")
        self.assertEqual((self.root / "inbox/keep.md").read_bytes(), b"untouched")

    def test_failed_attempt_preserves_first_start_and_cannot_be_acknowledged(self):
        append(self.file, item("available"))
        broken = self.folder / "broken.jsonl"
        broken.write_text("{", encoding="utf-8")
        os.utime(broken, (NOW.timestamp(), NOW.timestamp()))
        info = self.begin()
        self.assertEqual((info["errors"], info["message_count"]), (1, 1))
        self.assertEqual(self.manifest["errors"][0]["path"], str(broken))
        with self.assertRaises(ValueError):
            self.finish(info["run"])
        self.assertFalse(cs.cursor(self.job).exists())
        broken.write_text(cs.encode(item("repaired", START)), encoding="utf-8")
        os.utime(broken, (NOW.timestamp(), NOW.timestamp()))
        new = self.begin(NOW + timedelta(days=2))
        self.assertEqual((new["errors"], new["message_count"], new["from_jst"]), (0, 2, START.isoformat()))
        self.finish(new["run"])

    def test_missing_or_unconfigured_sources_are_reported(self):
        for update in (dict(profiles={}), dict(profiles={"claude": str(self.profile)}),
                       dict(chatgpt_root=str(self.root / "missing"))):
            with self.subTest(update=update):
                scout.write(self.local / "config.json", dict(self.settings, **update))
                self.assertGreater(self.begin()["errors"], 0)
                self.assertTrue(self.manifest["errors"])

    def test_private_check_precedes_source_access(self):
        self.target.side_effect = ValueError("public")
        with patch.object(cs, "roots") as sources, self.assertRaisesRegex(ValueError, "public"):
            self.begin()
        sources.assert_not_called()
        self.assertFalse(self.job.exists())

    def test_reconfigured_sources_cannot_resume_or_finish_old_run(self):
        append(self.file, item("codex"))
        claude = self.root / "claude/projects"
        claude.mkdir(parents=True)
        append(claude / "a.jsonl", dict(type="user", timestamp=NOW.isoformat(), message=dict(content="claude")))
        chat = self.root / "chatgpt"
        chat.mkdir()
        append(chat / "a.json", dict(thread=dict(id="example"), turns=[dict(
            startedAt=NOW.timestamp(), items=[dict(type="userMessage", id="q", content="chatgpt")])]))
        self.settings["profiles"]["claude"] = str(claude.parent)
        self.settings["chatgpt_root"] = str(chat)
        self.configure()
        info = self.begin()
        self.assertEqual(info["message_count"], 3)
        for mapping, key, allowed in [(self.settings["profiles"], "claude", ["codex", "chatgpt"]),
                                      (self.settings, "chatgpt_root", ["codex"])]:
            mapping.pop(key)
            self.configure()
            with self.assertRaisesRegex(ValueError, "収集元"):
                self.finish(info["run"])
            old = info
            info = self.begin()
            self.assertFalse(info["resumed"])
            self.assertNotEqual(info["run"], old["run"])
            self.assertTrue(Path(old["inputs"]).is_dir())
            self.assertCountEqual([row["text"] for row in self.rows], allowed)
            self.assertEqual(info["from_jst"], START.isoformat())
            self.assertFalse(cs.cursor(self.job).exists())
        self.finish(info["run"])

    def test_refresh_and_one_time_scan_of_older_files(self):
        append(self.file, item("outside", START - timedelta(seconds=1)), item("imported"))
        old = START.timestamp() - 1
        os.utime(self.file, (old, old))
        first = self.begin()
        self.assertEqual((first["skipped_old_files"], first["message_count"]), (1, 0))
        full = self.begin(NOW, "--include-older-files")
        self.assertEqual(full["skipped_old_files"], 0)
        self.assertEqual([r["text"] for r in self.rows], ["imported"])
        append(self.folder / "new.jsonl", item("new"))
        fresh = self.begin(NOW, "--refresh")
        self.assertEqual(fresh["skipped_old_files"], 1)
        self.assertEqual([r["text"] for r in self.rows], ["new"])
        with self.assertRaises(ValueError):
            self.finish(full["run"])
        self.assertFalse(cs.cursor(self.job).exists())

    def test_reviewed_snapshot_and_interrupted_finish(self):
        append(self.file, item("question"))
        key = self.begin()["run"]
        path = self.inputs / self.manifest["sessions"][0]["file"]
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "変更"):
            self.finish(key)
        recovered = self.begin()
        self.assertFalse(recovered["resumed"])
        self.assertEqual(path.read_bytes(), b"changed")
        self.inputs.rename(self.inputs.with_name("offline"))
        key = self.begin()["run"]
        self.assertNotEqual(key, recovered["run"])
        self.assertEqual([r["text"] for r in self.rows], ["question"])
        commit = cs.commit

        def interrupt(args):
            commit(args)
            raise OSError("interrupted")

        with patch.object(cs, "commit", side_effect=interrupt), self.assertRaises(OSError):
            self.finish(key)
        self.assertEqual(self.begin()["run"], key)
        self.finish(key)
        self.assertEqual(self.begin()["message_count"], 0)

    def test_batch_limit_is_not_applied(self):
        for index in range(52):
            append(self.folder / f"{index}.jsonl", item(str(index)))
        self.assertEqual(self.begin()["session_count"], 52)
        self.assertFalse(self.manifest["has_more"])


if __name__ == "__main__":
    unittest.main()
