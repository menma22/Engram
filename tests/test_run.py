"""外部に送信せず、マージ前後の中断から同じ実行を再開できることを確かめる。"""

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path("skills/dreaming/scripts")
with patch.object(sys, "path", [str(ROOT / SCRIPTS), *sys.path]):
    import create_article
    import create_project
    import github_target
    import guard
    import run
    import validate


REPO = "example/private-notes"
URL = f"https://github.com/{REPO}.git"
ARTICLE = "projects/例/knowledge/記録.md"
SOURCE = "projects/例/原資料/添付.txt"


def invoke(tool, *args):
    out = io.StringIO()
    with patch.object(sys, "argv", [tool.__name__, *args]), contextlib.redirect_stdout(out):
        tool.main()
    return out.getvalue()


class JobRecordTest(unittest.TestCase):
    def test_transient_and_persistent_file_lock(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(tmp) / "job.json"
        guard.write(path, {"phase": "working"})
        replace = Path.replace
        calls = []

        def locked_once(src, dest):
            calls.append(dest)
            if len(calls) == 1:
                raise PermissionError("locked")
            return replace(src, dest)

        with patch.object(Path, "replace", locked_once), patch.object(guard.time, "sleep"):
            guard.write(path, {"phase": "committed"})
        self.assertEqual(calls, [path, path])
        self.assertEqual(guard.read(path), {"phase": "committed"})
        with patch.object(Path, "replace", side_effect=PermissionError("locked")), patch.object(guard.time, "sleep"):
            with self.assertRaises(PermissionError):
                guard.write(path, {"phase": "merged"})
        self.assertEqual(guard.read(path), {"phase": "committed"})


class DreamRunTest(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root, self.remote = temp / "main", temp / "origin.git"
        self.root.mkdir()
        self.enterContext(contextlib.chdir(self.root))
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOME=str(temp), USERPROFILE=str(temp), GIT_ALLOW_PROTOCOL="file",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                   GIT_AUTHOR_EMAIL="test@example.org", GIT_COMMITTER_EMAIL="test@example.org")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.local = self.root / ".git/engram"
        self.enterContext(patch.multiple(run, ROOT=self.root, LOCAL=self.local,
                                        SCRIPTS=self.root / SCRIPTS, call=self.github,
                                        python=self.python, git=self.git))
        self.enterContext(patch.multiple(github_target, call=self.github, git=self.git))
        SCRIPTS.mkdir(parents=True)
        for file in [".gitignore", "tag-list.md", "type-list.md"]:
            shutil.copyfile(ROOT / file, file)
        invoke(create_project, "例", "--summary", "試験用")
        validate.verify(True)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        (self.inbox / "README.md").write_text("説明", encoding="utf-8")
        guard.git(temp, "init", "--bare", "-b", "main", str(self.remote))
        guard.git(self.root, "init", "-b", "main")
        guard.git(self.root, "add", ".")
        guard.git(self.root, "commit", "-m", "初期状態")
        guard.git(self.root, "remote", "add", "origin", self.remote.as_uri())
        guard.git(self.root, "push", "-u", "origin", "main")
        self.local.mkdir()
        guard.write(self.local / "config.json", {"repository": REPO})
        self.calls = []
        self.pr = None
        self.merge_attempts = 0
        self.recorded = False

    def git(self, cwd, *args):
        if args[:2] == ("remote", "get-url"):
            return guard.git(cwd, *args).replace(self.remote.as_uri(), URL)
        if args == ("remote", "set-url", "origin", URL):
            return guard.git(cwd, *args[:-1], self.remote.as_uri())
        return guard.git(cwd, *args)

    def python(self, script, *args, cwd=None):
        if script == "validate":
            with contextlib.chdir(cwd):
                validate.verify("--write" in args)
            return ""
        self.assertEqual(script, "collect_sessions")
        self.calls.append(args[0])
        out = Path(args[args.index("--out") + 1])
        if args[0] == "collect":
            out.mkdir()
            guard.write(out / "manifest.json", {"sessions": [{"file": "session.json"}],
                                                 "errors": [], "has_more": False})
            guard.write(out / "session.json", {"message": "記録用の発言"})
        else:
            self.assertEqual(args[0], "commit")
            if self.calls.count("commit") == 1:
                raise ValueError("処理位置の保存を中断")
            self.recorded = True

    def github(self, cwd, *args):
        self.assertEqual(args[0], "gh")
        if args[1] == "api":
            self.assertEqual(args[2:4], ("--hostname", "github.com"))
            if args[4] == "user":
                return "example"
            self.assertEqual(args[4], "repos/" + REPO)
            return json.dumps(dict(private=True, fork=False, owner=dict(type="User", login="example"),
                                   full_name=REPO, default_branch="main"))
        self.assertEqual(args[1], "pr")
        if args[2] in ("list", "view", "create"):
            self.assertEqual(args[args.index("--repo") + 1], "github.com/" + REPO)
        self.calls.append(args[2])
        if args[2] == "list":
            return "[]"
        if args[2] == "create":
            self.assertIn("--draft", args)
            branch = args[args.index("--head") + 1]
            self.pr = dict(state="OPEN", isDraft=True, headRefName=branch, baseRefName="main",
                           headRefOid=guard.git(self.remote, "rev-parse", branch),
                           mergeCommit=None, url=f"https://github.com/{REPO}/pull/1")
            return self.pr["url"]
        if args[2] == "view":
            return json.dumps(self.pr)
        if args[2] == "ready":
            self.pr["isDraft"] = False
            return ""
        self.assertEqual(args[2], "merge")
        self.assertIn("--squash", args)
        head = self.pr["headRefOid"]
        self.assertEqual(args[args.index("--match-head-commit") + 1], head)
        self.assertFalse(self.pr["isDraft"])
        self.merge_attempts += 1
        if self.merge_attempts == 1:
            raise ValueError("マージ直前に中断")
        sha = guard.git(self.remote, "commit-tree", head + "^{tree}", "-p", "main", "-m", "統合")
        guard.git(self.remote, "update-ref", "refs/heads/main", sha)
        self.pr.update(state="MERGED", mergeCommit={"oid": sha})
        return ""

    def job(self, *args):
        return json.loads(invoke(run, *args))

    def test_resume_before_and_after_merge(self):
        originals = {"メモ.md": b"note", "添付.txt": b"input", "更新.md": b"old", "保留.md": b"pending"}
        for name, data in originals.items():
            (self.inbox / name).write_bytes(data)
        info = self.job("begin", "dream")
        key = info["run"]
        self.assertEqual(info["inbox_count"], 4)
        self.assertEqual(info["session_count"], 1)
        work = Path(info["work"])
        review_path = Path(info["review"])
        processed = review_path.parent / "processed"
        with contextlib.chdir(work):
            invoke(create_article, ARTICLE)
            header = Path(ARTICLE).read_text(encoding="utf-8").split("\n---\n")[0]
            header = header.replace("<このMarkdown自体の具体的な目的>", "試験の記事")
            header = header.replace("<内容と必要な条件を200文字以内で要約>", "資料を保存")
            header = header.replace("<登録タグ>", "Engram").replace("type: decision", "type: material")
            Path(ARTICLE).write_text(header + """
---

試験用のメモ。

## 原資料

- [添付](../原資料/添付.txt) — 試験の入力。

## 出典・根拠

メモと添付。

## 原本出典

- サービス=試験 / セッション=1 / メッセージ・時刻=2026-12-20T21:00:00+09:00 / 所在=仮 / 発言者=試験 / 裏づける内容=記録
""", encoding="utf-8")
            Path(SOURCE).write_bytes(originals["添付.txt"])
        check = self.job("check", key)
        self.assertIn(ARTICLE, check["changes"])
        self.assertIn(SOURCE, check["changes"])
        self.assertNotIn("create", self.calls)
        review = guard.read(review_path)
        review.update(reviewer="試験", privacy_checked=True, result="確認済み")
        review["sessions"]["session.json"] = "記録した"
        for stage in ("lessons", "project_rules", "profiles"):
            self.assertIn(stage, review["stages"])
        for stage in review["stages"]:
            review["stages"][stage] = "照合済み"
        for name, entry in review["inbox"].items():
            if name == "保留.md":
                entry["hold"] = "未確認"
            else:
                entry["to"] = SOURCE if name == "添付.txt" else ARTICLE
        for required in ("lessons", "project_rules", "profiles"):
            review["stages"][required] = ""
            guard.write(review_path, review)
            with self.assertRaisesRegex(ValueError, "検証・統合の記録"):
                self.job("publish", key)
            self.assertNotIn("create", self.calls)
            review["stages"][required] = "照合済み"
        guard.write(review_path, review)
        guard.git(work, "remote", "set-url", "--push", "origin", "https://github.com/other/notes.git")
        with self.assertRaisesRegex(ValueError, "origin"):
            self.job("begin", "dream")
        with self.assertRaisesRegex(ValueError, "origin"):
            self.job("publish", key)
        self.assertNotIn("create", self.calls)
        self.assertEqual(guard.git(self.remote, "branch", "--list", info["branch"]), "")
        guard.git(work, "remote", "set-url", "--push", "origin", self.remote.as_uri())
        with self.assertRaisesRegex(ValueError, "マージ直前に中断"):
            self.job("publish", key)
        self.assertFalse(processed.exists())
        self.assertFalse((self.root / ARTICLE).exists())
        self.assertNotIn("commit", self.calls)
        for name, data in originals.items():
            self.assertEqual((self.inbox / name).read_bytes(), data)
        (self.inbox / "更新.md").write_bytes(b"new")
        (self.inbox / "追加.md").write_bytes(b"late")
        self.assertEqual(self.job("begin", "dream")["run"], key)
        with self.assertRaisesRegex(ValueError, "処理位置の保存を中断"):
            self.job("publish", key)
        self.assertFalse(self.recorded)
        self.assertEqual(guard.git(self.root, "rev-parse", "HEAD"), self.pr["mergeCommit"]["oid"])
        self.assertEqual((self.root / SOURCE).read_bytes(), originals["添付.txt"])
        final = self.job("publish", key)
        self.assertEqual(final["phase"], "done")
        self.assertTrue(self.recorded)
        self.assertEqual(self.job("publish", key), final)
        self.assertEqual(self.calls.count("create"), 1)
        self.assertEqual(self.calls.count("collect"), 1)
        self.assertEqual(self.calls.count("commit"), 2)
        self.assertEqual(self.merge_attempts, 2)
        self.assertFalse((self.local / "dream/active.json").exists())
        for name in ["メモ.md", "添付.txt"]:
            self.assertEqual((processed / name).read_bytes(), originals[name])
            self.assertFalse((self.inbox / name).exists())
        for name, data in [("更新.md", b"new"), ("追加.md", b"late"), ("保留.md", b"pending")]:
            self.assertEqual((self.inbox / name).read_bytes(), data)
            self.assertFalse((processed / name).exists())


if __name__ == "__main__":
    unittest.main()
