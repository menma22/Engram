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
from registry import ARTICLE_FIELDS, read, split_file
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

    def test_nested_goal_project_and_index(self):
        run(create_project, "子", "--kind", "goal", "--parent", "親", "--summary", "子の目標")
        run(create_project, "孫", "--parent", "子", "--depends-on", "親",
            "--related-project", "子", "--summary", "孫の範囲")
        with self.assertRaisesRegex(ValueError, "索引"):
            verify()
        self.assertFalse(Path("project-list.md").exists())
        self.assertEqual(verify(True), (3, 0))
        self.assertEqual(verify(), (3, 0))
        index = read(Path("project-list.md"))
        self.assertIn("    - [孫](projects/親/goal-子/孫/AGENTS.md)", index)
        self.assertIn("## 達成条件", read(self.base / "goal-子/project.md"))
        self.assertIn("[孫](孫/AGENTS.md)", read(self.base / "goal-子/AGENTS.md"))
        self.assertIn("[記憶記事](knowledge/)", read(self.base / "AGENTS.md"))
        self.assertIn("[原資料](原資料/)", read(self.base / "AGENTS.md"))
        with self.assertRaises(SystemExit):
            run(create_project, "孫", "--summary", "重複名")
        path = self.base / "project.md"
        path.write_text(read(path).replace("depends_on: []", "depends_on: [孫]"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "循環"):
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
