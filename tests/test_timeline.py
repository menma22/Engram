import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote


SCRIPT = Path(__file__).resolve().parents[1] / "skills/dreaming/scripts/timeline.py"
MESSAGE = """## 原本出典

- サービス=Codex / セッション=abc / メッセージ・時刻=2026-12-19T15:00:01Z / 所在=local / 発言者=本人 / 裏づける内容=方針
"""


class TimelineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", "https://github.com/example/engram.git")

    def git(self, *args, stamp=None):
        env = os.environ.copy()
        if stamp:
            env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        return subprocess.check_output(
            ["git", "-c", "user.email=test@example.org", "-c", "user.name=Test",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
            cwd=self.root, env=env, stderr=subprocess.PIPE
        ).decode().strip()

    def commit(self, stamp, subject="記録 | 更新"):
        self.git("add", "-A")
        self.git("commit", "-qm", subject, stamp=stamp)
        return self.git("rev-parse", "HEAD")

    def timeline(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPT), "--date", "2026-12-21", *args],
            cwd=self.root, capture_output=True, encoding="utf-8"
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        return result.stderr

    def test_operations_and_late_arrival(self):
        day = self.root / "timeline/2026-12-20.md"
        next_day = self.root / "timeline/2026-12-21.md"
        folder = self.root / "projects/例/goal-目標/原資料"
        folder.mkdir(parents=True)
        draft = folder / "案 (1).md"
        final = folder / "案 [確定].md"
        draft.write_text("最初の案\n", encoding="utf-8")
        created = self.commit("2026-12-20T14:59:59Z")
        self.timeline("--since", "2026-12-20")
        self.assertIn("23:59", day.read_text(encoding="utf-8"))
        self.assertNotIn("最初の案", day.read_text(encoding="utf-8"))
        day.write_text(day.read_text(encoding="utf-8").replace("## 今日のまとめ", "## 今日のまとめ\n\n本文を保持。"), encoding="utf-8")
        draft.write_text(MESSAGE, encoding="utf-8")
        edited = self.commit("2026-12-20T15:00:00Z")
        draft.rename(final)
        renamed = self.commit("2026-12-21T02:00:00+09:00")
        final.write_text(MESSAGE + "\n補足\n", encoding="utf-8")
        last = self.commit("2026-12-21T09:00:00+09:00")
        self.git("rm", "-q", "--", final.relative_to(self.root).as_posix())
        self.commit("2026-12-21T10:00:00+09:00")
        result = self.timeline()
        self.assertEqual(result["late_dates"], ["2026-12-20"])
        first = day.read_text(encoding="utf-8")
        second = next_day.read_text(encoding="utf-8")
        self.assertIn("本文を保持。", first)
        self.assertIn(f"https://github.com/example/engram/blob/{created}/", first)
        self.assertIn("%20%281%29.md", first)
        self.assertIn("### 後日反映", first)
        self.assertEqual(first.count("2026-12-21 変更"), 1)
        self.assertIn(edited, first)
        self.assertNotIn(renamed, first)
        self.assertIn("| 例 / 目標 | 00:00", first)
        self.assertIn("| 例 / 目標 | 00:00", second)
        self.assertIn("記録 &#124; 更新", second)
        self.assertEqual(second.count("| 変更 |"), 2)
        self.assertIn("| 改名 |", second)
        self.assertIn(" → ", second)
        self.assertIn("| 削除 |", second)
        self.assertIn(last, second.split("| 削除 |")[-1])
        self.assertNotIn("timeline/", second)
        self.assertEqual(self.timeline()["updated"], [])

    def test_project_hierarchy(self):
        expected = {
            "projects/親/project.md": "親",
            "projects/親/goal-子/AGENTS.md": "親 / 子",
            "projects/親/goal-子/孫/project.md": "親 / 子 / 孫",
            "projects/親/goal-子/孫/knowledge/記憶.md": "親 / 子 / 孫",
            "projects/親/goal-子/孫/tasks/未完了.md": "親 / 子 / 孫",
            "projects/親/goal-子/孫/原資料/資料集/図.pdf": "親 / 子 / 孫",
            "projects/goal-別件/goal-小目標/project.md": "別件 / 小目標",
            "project-list.md": "共通",
        }
        for name in expected:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test")
        self.commit("2026-12-21T15:00:00+09:00")
        self.timeline()
        lines = (self.root / "timeline/2026-12-21.md").read_text(encoding="utf-8").splitlines()
        for name, project in expected.items():
            with self.subTest(name=name):
                row = next(line for line in lines if f"[{name}](" in line)
                self.assertEqual(row.split("|")[3].strip(), project)

    def test_project_rename_keeps_historical_commit_access(self):
        project = self.root / "projects/FormerProject"
        project.mkdir(parents=True)
        (project / "project.md").write_text("summary", "utf-8")
        first = self.commit("2026-12-21T09:00:00+09:00", "FormerProject dream-20261221-090000-abcdef")
        project.rename(self.root / "projects/NewProject")
        self.commit("2026-12-21T13:00:00+09:00", "Rename the project")
        self.timeline()
        body = (self.root / "timeline/2026-12-21.md").read_text("utf-8")
        self.assertNotIn("FormerProject", body)
        self.assertIn("NewProject dream-", body)
        self.assertIn(f"/commit/{first}#diff-", body)
        self.assertIn("projects/NewProject/project.md", body)

    def test_archive_preserves_ancestry_and_relinks_earlier_days(self):
        original = "projects/親/goal-子"
        project = self.root / original
        article = "孫/knowledge/記憶.md"
        (project / article).parent.mkdir(parents=True)
        (project / "project.md").write_text("進行中", "utf-8")
        (project / article).write_text("記憶", "utf-8")
        first = self.commit("2026-12-20T09:00:00+09:00")
        self.timeline("--since", "2026-12-20")
        archived = self.root / "archive/goal-子"
        archived.parent.mkdir()
        project.rename(archived)
        record = {"original_path": original, "archived_at": "2026-12-21T09:00:00+09:00"}
        (archived / "archive.json").write_text(json.dumps(record), "utf-8")
        (archived / "project.md").write_text("完了", "utf-8")
        self.commit("2026-12-21T09:00:00+09:00")
        (archived / "archive.json").write_text("編集中", "utf-8")
        self.timeline()
        before = self.root / "timeline/2026-12-20.md"
        after = self.root / "timeline/2026-12-21.md"
        target = f"archive/goal-子/{article}"
        earlier = before.read_text("utf-8")
        self.assertIn(f"[{target}（移動前）]", earlier)
        self.assertIn(f"/commit/{first}#diff-", earlier)
        self.assertIn("| 親 / 子 / 孫 |", earlier)
        change = after.read_text("utf-8")
        self.assertIn(f"[{target}](", change)
        self.assertIn("| 親 / 子 / 孫 |", change)
        self.assertIn("| 親 / 子 |", change)

        self.git("remote", "set-url", "origin", "../offline")
        self.timeline()
        for day in (before, after):
            body = day.read_text("utf-8")
            self.assertIn(f"](../{quote(target)})", body)
            self.assertNotIn("](../projects/", body)
        self.assertEqual(self.timeline()["updated"], [])

    def test_broken_markers_preserve_document(self):
        self.timeline()
        path = self.root / "timeline/2026-12-21.md"
        raw = "手書き\n<!-- timeline:files:start -->\n".encode()
        path.write_bytes(raw)
        self.assertIn("開始・終了コメント", self.timeline(ok=False))
        self.assertEqual(path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
