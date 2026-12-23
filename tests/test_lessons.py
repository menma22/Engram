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

    def test_idea_changes_stay_within_the_box(self):
        base = git(self.work, "write-tree")
        self.stage("ideas/試す.md", "---\nid: idea\ncreated_at: 2024-01-01\nversion: 1\nhuman_approved: null\n---\n")
        for mode in ("dream", "weekly"):
            self.assertEqual(guard(self.work, mode, base), ["ideas/試す.md"])
        for mode in ("curate", "timeline"):
            with self.assertRaises(ValueError):
                guard(self.work, mode, base)
        base = git(self.work, "write-tree")
        self.stage("ideas/下層/試す.md", "例")
        with self.assertRaises(ValueError):
            guard(self.work, "dream", base)

    def test_library_people_and_material(self):
        base = git(self.work, "write-tree")
        header = "---\nid: original\ncreated_at: 2024-01-01\nversion: 1\nhuman_approved: null\n---\n"
        book = self.stage("library/設計/原則.md", header)
        person = self.stage("people/山田.md", header.replace("original", "person"))
        material = self.stage("library/設計/原資料/添付.txt", "資料")
        self.stage("people-list.md", "一覧")
        self.stage("library-list.md", "一覧")
        for mode in ("dream", "weekly"):
            self.assertEqual(len(guard(self.work, mode, base)), 5)
        mapping = {}
        for p in [book, person, material]:
            (self.inbox / p.name).write_bytes(p.read_bytes())
            mapping[p.name] = {"to": p.relative_to(self.work).as_posix()}
        self.assertEqual(len(list(filed(self.inbox, snapshot(self.inbox), mapping, self.work))), 3)
        base = git(self.work, "write-tree")
        self.stage("library/設計/原則.md", header.replace("original", "new"))
        with self.assertRaisesRegex(ValueError, "id 変更不可"):
            guard(self.work, "weekly", base)
        for name in ("library/設計/添付.txt", "people/別/名前.md", "library/設計/skills/SKILL.md"):
            base = git(self.work, "write-tree")
            self.stage(name, "例")
            with self.subTest(name=name), self.assertRaises(ValueError):
                guard(self.work, "dream", base)

    def test_curate_limits_changes_and_approvals(self):
        self.stage("projects/例/project.md", "概要")
        self.stage("projects/例/AGENTS.md", "手書き\n<!-- engram:links -->\n<!-- /engram:links -->")
        self.stage("tag-list.md", "一覧")
        base = git(self.work, "write-tree")
        record = "---\ntype: success\ntag: [新規]\npeople: [山田]\nhuman_approved: null\n---\n"
        name = "projects/例/successes/成功.md"
        self.stage(name, record)
        self.stage("people/山田.md", record.replace("success", "person"))
        self.stage("tag-list.md", "一覧\n| 新規 | 内容 |\n")
        self.stage("projects/例/AGENTS.md", "手書き\n<!-- engram:links -->\n索引\n<!-- /engram:links -->")
        self.assertEqual(len(guard(self.work, "curate", base)), 4)
        self.stage(name, record.replace("null", "true"))
        with self.assertRaisesRegex(ValueError, "本人承認"):
            guard(self.work, "curate", base)
        self.stage(name, record)
        self.stage("tag-list.md", "一覧\n| 余分 | 内容 |\n")
        with self.assertRaisesRegex(ValueError, "登録"):
            guard(self.work, "curate", base)
        for name in ("projects/例/AGENTS.md", "projects/例/project.md", "projects/例/knowledge/通常.md",
                     "projects/例/skills/work/例/SKILL.md", "library/分野/資料.md", "people/山田.md"):
            base = git(self.work, "write-tree")
            self.stage(name, "手書き変更")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "対象外|スキル"):
                guard(self.work, "curate", base)


if __name__ == "__main__":
    unittest.main()
