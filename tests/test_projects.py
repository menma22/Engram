import contextlib
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "dreaming" / "scripts"))
import create_article
import create_project
from audit import audit
from registry import (AI_RULES, ARTICLE_FIELDS, ARTICLE_TEMPLATE, FOLDERS, HEADINGS,
                      LESSONS, LESSON_TEMPLATE, read, split_file)
from validate import verify


def run(command, *args):
    with patch.object(sys, "argv", ["tool", *map(str, args)]), \
            contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        command.main()


class ProjectsTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(directory))
        for name in ["type-list.md", "tag-list.md"]:
            shutil.copy(ROOT / name, name)
        run(create_project, "親", "--summary", "親の範囲")
        self.base = Path("projects/親")
        self.knowledge = self.base / "knowledge"
        self.article = self.knowledge / "会話.md"
        self.lesson = self.base / LESSONS / "先に実物を確認する.md"

    def test_nested_goal_project_and_index(self):
        run(create_project, "子", "--kind", "goal", "--parent", "親", "--summary", "子の目標")
        run(create_project, "孫", "--parent", "子", "--depends-on", "親",
            "--related-project", "子", "--summary", "孫の範囲")
        self.assertEqual(verify(), (3, 0))
        index = read(Path("project-list.md"))
        self.assertIn("    - [孫](projects/親/goal-子/孫/AGENTS.md)", index)
        self.assertIn("## 達成条件", read(self.base / "goal-子/project.md"))
        self.assertIn("[孫](孫/AGENTS.md)", read(self.base / "goal-子/AGENTS.md"))
        self.assertIn("[記憶記事](knowledge/)", read(self.base / "AGENTS.md"))
        self.assertIn("[原資料](原資料/)", read(self.base / "AGENTS.md"))
        for base in [self.base, self.base / "goal-子", self.base / "goal-子/孫"]:
            self.assertEqual((base / "lessons-for-AI/.gitkeep").read_bytes(), b"")
            self.assertIn("## このプロジェクト固有のAIへの指示とルール\n\n未設定", read(base / "project.md"))
            entry = read(base / "AGENTS.md")
            for category in ("work", "tools"):
                self.assertEqual((base / "skills" / category / ".gitkeep").read_bytes(), b"")
                self.assertIn(f"(skills/{category}/)", entry)
            self.assertIn("適用範囲の合う親", entry)
            self.assertIn("[AI教訓](lessons-for-AI/)", entry)
            self.assertIn("project.md#このプロジェクト固有のaiへの指示とルール", entry)
        with self.assertRaises(SystemExit):
            run(create_project, "lessons-for-AI", "--parent", "親", "--summary", "予約名")
        with self.assertRaises(SystemExit):
            run(create_project, "孫", "--summary", "重複名")
        path = self.base / "project.md"
        path.write_text(read(path).replace("depends_on: []", "depends_on: [孫]"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "循環"):
            verify(True)

    def test_registered_parent_paths_and_explicit_root(self):
        run(create_project, "独立", "--parent", "projects/", "--summary", "最上位")
        run(create_project, "指標", "--kind", "goal", "--parent", "projects/独立", "--summary", "目標")
        goal = Path("projects/独立/goal-指標")
        run(create_project, "活動", "--parent", goal.absolute(), "--summary", "取り組み")
        self.assertIn("[活動](活動/AGENTS.md)", read(goal / "AGENTS.md"))
        self.assertIn("[指標](../AGENTS.md)", read(goal / "活動/AGENTS.md"))
        self.assertEqual(verify(), (4, 0))
        for name, parent in [("skills", "親"), ("SkIlLs", "projects/"), ("未登録", "projects/不明"),
                             ("誤指定", "projects/親/skills"), ("範囲外", "../projects")]:
            with self.subTest(name=name), self.assertRaises(SystemExit):
                run(create_project, name, "--parent", parent, "--summary", "失敗する入力")
        self.assertEqual(verify(), (4, 0))

    def test_skill_collision_stops_before_upgrading_any_project(self):
        with patch.object(create_project, "verify"), patch.object(create_project, "SKILL_FOLDERS", ()):
            run(create_project, "旧親", "--summary", "先に確認する案件")
            run(create_project, "旧子", "--parent", "旧親", "--summary", "後に確認する案件")
        parent = Path("projects/旧親")
        skills = parent / "旧子/skills"
        (skills / "work").write_text("既存のファイル", encoding="utf-8")
        with self.assertRaises(SystemExit):
            run(create_project, "--upgrade-existing")
        self.assertFalse((parent / "skills/work").exists())
        self.assertEqual(read(skills / "work"), "既存のファイル")
        self.assertFalse((skills / "tools").exists())

    def test_reserved_skills_child_is_not_silently_hidden(self):
        path = self.base / "skills/project.md"
        path.write_text("旧構成の子案件", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "衝突"):
            verify(True)
        with self.assertRaises(SystemExit):
            run(create_project, "--upgrade-existing")
        self.assertEqual(read(path), "旧構成の子案件")

    def test_upgrade_existing_preserves_content_and_can_be_repeated(self):
        with patch.object(create_project, "HEADINGS", HEADINGS[:-1]), \
                patch.object(create_project, "FOLDERS", tuple(f for f in FOLDERS if f not in (LESSONS, "skills"))), \
                patch.object(create_project, "SKILL_FOLDERS", ()), patch.object(create_project, "verify"):
            run(create_project, "旧目標", "--parent", "親", "--kind", "goal", "--summary", "既存の目標")
            run(create_project, "旧案件", "--parent", "旧目標", "--summary", "進行中の案件")
        goal = self.base / "goal-旧目標"
        child = goal / "旧案件"
        entry = child / "AGENTS.md"
        entry.write_text(read(entry) + "\n手書きの注意\n", encoding="utf-8-sig", newline="\r\n")
        skill = child / "skills/work/tasks/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("以前の手順", encoding="utf-8")
        existing = self.base / "project.md"
        rules = read(existing).replace(f"## {AI_RULES}\n\n未設定", f"## {AI_RULES}\n\n既存の指示を保つ。")
        existing.write_text(rules, encoding="utf-8")
        original = (goal / "project.md").read_bytes().replace(b"\n", b"\r\n")
        original = b"\xef\xbb\xbf" + original
        (goal / "project.md").write_bytes(original)
        with (child / "project.md").open("a", encoding="utf-8") as stream:
            stream.write(f"\n## {AI_RULES}\n\n## 記録\n\n残す内容\n")
        article = self.material()
        with self.assertRaisesRegex(ValueError, AI_RULES):
            verify(True)
        run(create_project, "--upgrade-existing")
        self.assertEqual(verify(True), (3, 1))
        self.assertTrue(entry.read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertTrue(entry.read_bytes().endswith("\r\n手書きの注意\r\n".encode()))
        self.assertIn("(skills/work/)", read(entry))
        self.assertEqual(read(skill), "以前の手順")
        for folder in (goal / "skills/work", goal / "skills/tools", child / "skills/tools"):
            self.assertEqual((folder / ".gitkeep").read_bytes(), b"")
        self.assertEqual(read(existing), rules)
        self.assertEqual((goal / "project.md").read_bytes(),
                         original + f"\r\n## {AI_RULES}\r\n\r\n未設定\r\n".encode())
        self.assertIn(f"## {AI_RULES}\n\n未設定\n\n## 記録\n\n残す内容", read(child / "project.md"))
        self.assertEqual(read(self.article), article)
        run(create_article, self.base / LESSONS / "project.md")
        before = {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()}
        run(create_project, "--upgrade-existing")
        self.assertEqual(before, {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()})

    def test_lesson_templates_and_unassigned_draft(self):
        ordinary, special = read(ARTICLE_TEMPLATE), read(LESSON_TEMPLATE)
        self.assertEqual(ordinary.split("\n---\n")[0].replace("type: decision", "type: lesson"),
                         special.split("\n---\n")[0])
        self.assertEqual(ordinary.split("## 原資料")[1], special.split("## 原資料")[1])
        draft = Path("納品時は添付を開く.md")
        with patch.object(create_article, "project_map", side_effect=AssertionError("未所属")):
            run(create_article, "--draft", "--lesson", draft)
        meta, body = split_file(draft, ARTICLE_FIELDS)
        self.assertEqual((meta["type"], meta["title"], meta["project"]), ("lesson", draft.stem, "<PROJECT>"))
        for heading in ["適用場面", "経験と原因", "次回の行動", "確認方法", "例外"]:
            self.assertIn("## " + heading, body)

    def test_lesson_and_knowledge_share_checks_index_and_audit(self):
        self.lesson = self.base / LESSONS / "区切りの---が独立した行か確かめる.md"
        run(create_project, "別の所属", "--summary", "横断して参照する")
        with self.assertRaises(SystemExit):
            run(create_article, "--lesson", self.lesson, self.article)
        self.assertFalse(self.lesson.exists())
        run(create_article, self.lesson, self.article)
        meta, body = split_file(self.lesson, ARTICLE_FIELDS)
        general = split_file(self.article, ARTICLE_FIELDS)[0]
        self.assertEqual((meta["type"], meta["title"], meta["project"]), ("lesson", self.lesson.stem, "親"))
        self.assertEqual(general["type"], "decision")
        self.assertNotEqual(meta["id"], general["id"])
        header = read(self.lesson).split("\n---\n")[0].replace("<登録タグ>", "Engram")
        header = header.replace("<内容と必要な条件を200文字以内で要約>", "原本を開いて照合する。")
        header = header.replace("related_projects: []", "related_projects: [別の所属]")
        content = header.replace("as_of: null", "as_of: 2020-01-01") + """
---

添付資料の内容を伝える前に実物を開く。開けないときは未確認と伝える。

## 出典・根拠

実際に開くと異なる版だった。

## 関連資料

- [確認対象](../project.md) — 作業の範囲を確認できる。

## 原本出典

- サービス=試験 / セッション=1 / メッセージ・時刻=1 / 所在=試験 / 発言者=AI / 裏づける内容=実物の版
"""
        self.lesson.write_text(content, encoding="utf-8")
        self.article.write_text(content, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ID 重複"):
            verify(True)
        self.article.write_text(content.replace(meta["id"], general["id"]), encoding="utf-8")
        self.assertEqual(verify(True), (2, 2))
        self.assertIn(self.lesson.name, read(self.base / "AGENTS.md"))
        self.assertIn("親/lessons-for-AI/" + self.lesson.name, read(Path("projects/別の所属/AGENTS.md")))
        review = audit()
        self.assertIn(self.lesson.as_posix(), review["old_as_of"])
        self.assertEqual(set(review["similar_titles"][0]), {self.lesson.as_posix(), self.article.as_posix()})
        for old, new, error in [
            ("type: lesson", "type: decision", "type: lesson"),
            (self.lesson.stem, "異なる題名", "title"),
            ("実際に開くと異なる版だった。", body.splitlines()[0], "仮の値"),
            ("../project.md", "../missing.md", "リンク切れ"),
            ("発言者=AI", "発言者=", "6欄"),
        ]:
            with self.subTest(error=error):
                self.lesson.write_text(content.replace(old, new), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    verify(True)

    def test_drafts_preflight_and_ids(self):
        for other in [self.article, self.base / "other.md", self.knowledge / "a.pdf",
                      self.knowledge / "missing/a.md", self.base / "project.md"]:
            with self.assertRaises(SystemExit):
                run(create_article, self.article, other)
            self.assertFalse(self.article.exists())
        second = self.knowledge / "別.md"
        run(create_article, self.article, second)
        data, _ = split_file(self.article, ARTICLE_FIELDS)
        self.assertEqual(list(data), ARTICLE_FIELDS)
        self.assertEqual(data["project"], "親")
        self.assertNotEqual(data["id"], split_file(second, ARTICLE_FIELDS)[0]["id"])
        original = read(self.article)
        with self.assertRaises(SystemExit):
            run(create_article, self.article)
        self.assertEqual(read(self.article), original)

    def material(self):
        run(create_article, self.article)
        draft = read(self.article).split("\n---\n")[0]
        draft = draft.replace("<このMarkdown自体の具体的な目的>", "実物の例を残す")
        draft = draft.replace("<内容と必要な条件を200文字以内で要約>", "点検箇所を図示した")
        draft = draft.replace("<登録タグ>", "Engram").replace("type: decision", "type: material")
        (self.base / "原資料" / "図 1.png").write_bytes(b"test")
        article = draft + """
---

[点検](../project.md)の対象を示す。

## 原資料

- [図](../原資料/図%201.png) — 点検箇所が分かる。

## 出典・根拠

添付図の中央。

## 関連資料

- [取り組み](../project.md) — 点検範囲の根拠を記した。

## 原本出典

- サービス=文書 / セッション=該当なし / メッセージ・時刻=不明 / 所在=添付図 / 発言者=作成者 / 裏づける内容=点検箇所
"""
        self.article.write_text(article, encoding="utf-8")
        return article

    def test_archive_last_root_with_material(self):
        from archive_project import archive
        article = self.material()
        verify(True)
        archive("親", ["親"])
        self.assertEqual(verify(), (1, 1))
        self.assertEqual(read(Path("archive/親/knowledge/会話.md")), article)
        self.assertEqual(Path("archive/親/原資料/図 1.png").read_bytes(), b"test")
        with self.assertRaises(SystemExit):
            run(create_article, "archive/親/knowledge/新規.md")
        run(create_project, "次", "--summary", "再開")
        self.assertEqual(verify(), (2, 1))

    def test_valid_material_and_duplicate_id(self):
        article = self.material()
        self.assertEqual(verify(True), (1, 1))
        self.assertEqual(verify(), (1, 1))
        (self.knowledge / "別.md").write_text(article, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ID 重複"):
            verify(True)

    def test_related_project_can_find_article(self):
        run(create_project, "別の所属", "--summary", "横断して参照する")
        article = self.material().replace("related_projects: []", "related_projects: [別の所属]")
        self.article.write_text(article, encoding="utf-8")
        self.assertEqual(verify(True), (2, 1))
        self.assertIn("親/knowledge/会話.md", read(Path("projects/別の所属/AGENTS.md")))

    def test_invalid_article_and_orphan(self):
        article = self.material()
        verify(True)
        for old, new, error in [
            ("Engram", "未登録", "タグ"),
            ("type: material", "type: 無効", "type"),
            ("version: 1", "version: 0", "version"),
            ("version: 1", "version: 1\nversion: 2", "重複"),
            ("related_projects: []", "related_projects: [不明]", "related_projects"),
            ("../project.md", "../missing.md", "リンク切れ"),
            ("../原資料/図%201.png", "https://example.org/1", "未参照"),
            (" — 点検範囲の根拠を記した。", "", "具体的"),
            ("## 原資料", "## その他", "原資料"),
            ("## 原本出典", "## その他\n\n補足\n\n## 原本出典", "直後"),
            ("発言者=作成者", "発言者=", "6欄"),
            ("発言者=作成者", "発言者=<本人・AI・著者の別と名前>", "仮の値"),
        ]:
            with self.subTest(error=error):
                self.article.write_text(article.replace(old, new), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    verify(True)

    def test_task_state_and_id(self):
        task = "| T1 | 検査 | AI | 高 | 保留 | 未定 | なし | [概要](../project.md) |"
        path = self.base / "tasks/未完了.md"
        path.write_text(read(path) + task + "\n", encoding="utf-8")
        verify(True)
        finished = self.base / "tasks/完了.md"
        line = task + " 2026-12-01 | 成功 |\n"
        finished.write_text(read(finished) + line.replace("T1", "T2"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "状態"):
            verify()
        finished.write_text(read(finished).replace("保留", "完了").replace("T2", "T1"),
                            encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ID 重複"):
            verify()


if __name__ == "__main__":
    unittest.main()
