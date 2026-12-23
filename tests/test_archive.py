import contextlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_projects import ROOT, run
import archive_project
import create_project
from guard import guard
from registry import archive_info, project_map, read
from validate import verify


def snapshot():
    return {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        for name in ["type-list.md", "tag-list.md"]:
            shutil.copy(ROOT / name, name)
        run(create_project, "会社", "--summary", "親")
        run(create_project, "製品", "--parent", "会社", "--summary", "製品")
        run(create_project, "試験", "--kind", "goal", "--parent", "製品", "--summary", "試験")
        run(create_project, "検証", "--parent", "試験", "--summary", "検証")
        run(create_project, "運用", "--depends-on", "試験", "--summary", "運用")
        self.old = Path("projects/会社/製品/goal-試験")
        self.new = Path("archive/goal-試験")
        self.parent = self.old.parent
        Path("timeline").mkdir()
        self.day = Path("timeline/2026-03-01.md")
        self.day.write_text(f"[開始](../{self.old.as_posix()}/検証/project.md#概要)", encoding="utf8")
        with (self.old / "project.md").open("a", encoding="utf8") as stream:
            stream.write("\n[元の親](../project.md)\n")
        self.skill = Path("検証/skills/work/review/SKILL.md")
        (self.old / self.skill).parent.mkdir()
        (self.old / self.skill).write_bytes(b"review\r\n")
        verify()

    def test_preview_and_approval_cover_every_descendant(self):
        before = snapshot()
        plan = archive_project.archive("試験")
        self.assertFalse(plan["moved"])
        self.assertEqual(plan["projects"], ["試験", "検証"])
        self.assertIn(self.day.as_posix(), plan["links"])
        for names in [["試験"], ["試験", "検証", "運用"]]:
            with self.assertRaisesRegex(ValueError, "子孫"):
                archive_project.archive("試験", names)
        with self.assertRaises(SystemExit):
            run(archive_project, "試験", "--approve", "試験", "--approve", "検証")
        self.assertEqual(before, snapshot())

    def test_child_then_parent_and_navigation(self):
        archive_project.archive("試験", ["試験", "検証"])
        self.assertFalse(self.old.exists())
        self.assertEqual(archive_info(self.new)["original_path"], self.old.as_posix())
        self.assertIn("../archive/goal-試験/検証/project.md#概要", read(self.day))
        self.assertIn("../../projects/会社/製品/project.md", read(self.new / "project.md"))
        self.assertEqual((self.new / self.skill).read_bytes(), b"review\r\n")
        self.assertIn("保管済みの子", read(self.parent / "AGENTS.md"))
        self.assertIn("../../archive/goal-試験/AGENTS.md", read(Path("projects/運用/AGENTS.md")))
        self.assertNotIn("試験", project_map())
        for name, parent in [("試験", "製品"), ("別件", "試験")]:
            with self.assertRaises(SystemExit):
                run(create_project, name, "--parent", parent, "--summary", name)
        archive_project.archive("製品", ["製品"])
        self.assertIn("../製品/project.md", read(self.new / "project.md"))
        self.assertIn("../製品/AGENTS.md", read(self.new / "AGENTS.md"))
        self.assertEqual(archive_info(self.new)["original_path"], self.old.as_posix())
        active, past = read(Path("project-list.md")).split("## アーカイブ")
        self.assertNotIn("- [試験]", active)
        self.assertIn("[会社](projects/会社/AGENTS.md) → [製品](archive/製品/AGENTS.md) → "
                      "[試験](archive/goal-試験/AGENTS.md) → [検証](archive/goal-試験/検証/AGENTS.md)", past)
        self.assertEqual(verify(), (5, 0))

    def test_failure_restores_changed_files(self):
        Path("archive").mkdir()
        before = snapshot()
        def fail_after_index(write=False):
            verify(write)
            if write:
                raise ValueError("検査失敗")
        with patch.object(archive_project, "verify", side_effect=fail_after_index):
            with self.assertRaisesRegex(ValueError, "検査失敗"):
                archive_project.archive("試験", ["試験", "検証"])
        self.assertEqual(before, snapshot())

    def test_cli_requires_clean_branch_and_configured_origin(self):
        def git(*args):
            subprocess.run(["git", *args], check=True, capture_output=True)
        git("init", "-b", "main")
        Path("setup_engram.py").touch()
        Path(".git/engram").mkdir()
        Path(".git/engram/config.json").write_text('{"repository":"example/private"}')
        git("remote", "add", "origin", "https://github.com/example/private.git")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "test")
        args = ["試験", "--approve", "試験", "--approve", "検証"]
        with self.assertRaises(SystemExit):
            run(archive_project, *args)
        git("switch", "-c", "codex/archive-test")
        with self.day.open("a", encoding="utf8") as stream:
            stream.write("\n")
        with self.assertRaises(SystemExit):
            run(archive_project, *args)
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "timeline")
        run(archive_project, *args)
        self.assertTrue(self.new.is_dir())
        self.assertEqual(verify(), (5, 0))
        git("add", ".")
        with self.assertRaises(ValueError):
            guard(Path.cwd(), "weekly", "HEAD")
