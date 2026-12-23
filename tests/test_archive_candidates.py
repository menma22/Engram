import contextlib
from datetime import date
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "dreaming" / "scripts"))
import create_project
from archive_candidates import archive_candidates
from audit import audit
from guard import git
from registry import END, read, row


class ArchiveCandidatesTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        for file in ("type-list.md", "tag-list.md"):
            shutil.copy(ROOT / file, file)

    def create(self, name, *args):
        argv = ["create_project", name, "--summary", name, *args]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            create_project.main()

    def task(self, project, state, dep="なし"):
        cells = ["T1", "試験", "AI", "高", state, "未定", dep, "記録"]
        label = "未完了"
        if state in ("完了", "中止"):
            label = state
            cells += ["2026-01-01", "結果"]
        with Path("projects", project, "tasks", label + ".md").open("a", encoding="utf-8") as f:
            f.write(row(cells))

    def commit(self, day):
        git(".", "add", "projects")
        with patch.dict(os.environ, GIT_COMMITTER_DATE=day + "T12:00:00+09:00"):
            git(".", "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", day)

    def test_later_activity_flags_a_possible_false_positive(self):
        self.create("継続")
        self.task("継続", "完了")
        with patch("archive_candidates.activity", return_value={"継続": date(2026, 1, 2)}):
            found, review = archive_candidates(today=date(2026, 1, 3))
        self.assertFalse(review)
        self.assertIn("全件終了後にも更新あり", found[0]["concerns"][0])

    def test_finished_and_inferred_with_descendants_and_dependencies(self):
        self.create("親", "--status", "完了")
        self.create("目標", "--parent", "親", "--kind", "goal", "--status", "保留")
        self.create("孫", "--parent", "目標", "--status", "中止")
        self.create("依存案件", "--depends-on", "親")
        self.create("未登録タスク")
        self.task("親/goal-目標", "完了")
        self.task("親/goal-目標/孫", "保留")
        self.task("依存案件", "進行中", "[T1](../../親/goal-目標/tasks/完了.md)")
        shutil.copytree("projects/親", "archive/親")
        before = {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}
        result = audit()
        self.assertEqual(before, {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()})
        found = {item["name"]: item for item in result["archive_candidates"]}
        self.assertEqual(set(found), {"親", "目標", "孫"})
        self.assertEqual(found["目標"]["kind"], "goal")
        self.assertIn("全件終了", found["目標"]["reasons"][0])
        self.assertIn("中止", found["孫"]["reasons"][0])
        self.assertIsNone(found["親"]["last_activity"])
        self.assertIn("Git", result["archive_review"][0])
        for text in ("現役の子孫は目標、孫", "「親」への依存元は依存案件", "「目標」への依存元は依存案件",
                     "保留中", "「孫」は未完了タスク 1 件（うち保留 1 件）"):
            self.assertIn(text, "\n".join(found["親"]["concerns"]))

    def test_git_threshold_index_subtree_and_uncommitted_changes(self):
        self.create("親")
        self.create("子", "--kind", "goal", "--parent", "親")
        git(".", "init", "-b", "main")
        self.commit("2026-01-01")
        index = Path("projects/親/goal-子/AGENTS.md")
        index.write_text(read(index).replace(END, "索引だけ変更\n" + END), encoding="utf-8")
        self.commit("2026-03-30")
        today = date(2026, 4, 1)
        found, review = archive_candidates(today=today)
        self.assertEqual(review, [])
        self.assertEqual([item["last_activity"] for item in found], ["2026-01-01"] * 2)
        self.assertEqual(archive_candidates(91, today=today)[0], [])
        path = Path("projects/親/goal-子/project.md")
        path.write_text(read(path) + "\n進捗があった。\n", encoding="utf-8")
        found, review = archive_candidates(today=today)
        self.assertEqual(found, [])
        self.assertIn("未コミット", review[0])
        self.commit("2026-03-31")
        self.assertEqual(archive_candidates(today=today), ([], []))
        self.assertEqual(len(archive_candidates(1, today=today)[0]), 2)

    def test_invalid_task_table_cannot_suggest_all_tasks_ended(self):
        self.create("確認中")
        self.task("確認中", "中止")
        invalid = Path("projects/確認中/tasks/未完了.md")
        invalid.write_text("不完全な表", encoding="utf-8")
        found, review = archive_candidates()
        self.assertEqual(found, [])
        self.assertIn("確認中", "\n".join(review))


if __name__ == "__main__":
    unittest.main()
