import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "dreaming" / "scripts"))
from guard import filed, git, guard, snapshot


class LessonGuardTest(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = temp / "work"
        self.work.mkdir()
        self.inbox = temp / "inbox"
        self.inbox.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        git(self.work, "init", "-b", "main")

    def stage(self, name, content):
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        git(self.work, "add", "--", name)
        return path

    def test_inbox_and_revision_of_lesson(self):
        name = "projects/親/goal-目標/lessons-for-AI/添付を確認する.md"
        self.stage("projects/親/lessons-for-AI/.gitkeep", "")
        content = "---\nid: original\ncreated_at: 2024-01-01\nversion: 1\n---\n"
        lesson = self.stage(name, content)
        base = git(self.work, "write-tree")
        source = self.inbox / "事例.md"
        source.write_text("添付を開く", encoding="utf-8")
        mapping = {source.name: {"to": name}}
        self.assertEqual(list(filed(self.inbox, snapshot(self.inbox), mapping, self.work)), [(source, lesson)])
        for old, new, expected in [("original", "changed", "id 変更不可"),
                                    ("2024-01-01", "2024-02-02", "created_at 変更不可"),
                                    ("version: 1", "version: 3", "改訂番号")]:
            with self.subTest(field=expected):
                self.stage(name, content.replace(old, new))
                with self.assertRaisesRegex(ValueError, expected):
                    guard(self.work, "dream", base)
        self.stage(name, content.replace("version: 1", "version: 2"))
        self.assertEqual(guard(self.work, "dream", base), [name])

    def test_dream_allows_only_two_profiles_and_no_skills(self):
        base = git(self.work, "write-tree")
        for name in ["profiles/ai.md", "profiles/user.md", "projects/例/lessons-for-AI/.gitkeep"]:
            self.stage(name, "" if name.endswith(".gitkeep") else "プロフィール")
        self.assertCountEqual(guard(self.work, "dream", base), [
            "profiles/ai.md", "profiles/user.md", "projects/例/lessons-for-AI/.gitkeep"])
        for mode in ["timeline", "weekly"]:
            with self.assertRaisesRegex(ValueError, "profiles/"):
                guard(self.work, mode, base)
        base = git(self.work, "write-tree")
        self.stage("profiles/user.md", "github_pat_" + "x" * 30)
        with self.assertRaisesRegex(ValueError, "秘密情報"):
            guard(self.work, "dream", base)
        for name in ["profiles/other.md", "skills/example/SKILL.md"]:
            base = git(self.work, "write-tree")
            self.stage(name, "例")
            with self.assertRaisesRegex(ValueError, "自動統合の対象外"):
                guard(self.work, "dream", base)

    def test_dream_scaffolds_but_cannot_write_skills(self):
        base = git(self.work, "write-tree")
        folder = "projects/親/goal-目標"
        self.stage(f"{folder}/project.md", "目標")
        for category in ("work", "tools"):
            self.stage(f"{folder}/skills/{category}/.gitkeep", "")
        self.assertEqual(len(guard(self.work, "dream", base)), 3)
        self.stage(f"{folder}/skills/work/example/SKILL.md", "手順")
        for mode in ("dream", "weekly"):
            with self.assertRaisesRegex(ValueError, "スキル"):
                guard(self.work, mode, base)

    def test_rename_cannot_move_a_skill_into_profiles(self):
        path = self.stage("skills/example/SKILL.md", "例")
        base = git(self.work, "write-tree")
        (self.work / "profiles").mkdir()
        git(self.work, "mv", path.relative_to(self.work).as_posix(), "profiles/ai.md")
        with self.assertRaisesRegex(ValueError, "自動統合の対象外"):
            guard(self.work, "dream", base)


if __name__ == "__main__":
    unittest.main()
