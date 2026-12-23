"""外部に送信せず、マージ前後の中断から同じ実行を再開できることを確かめる。"""

import contextlib
from datetime import datetime, timedelta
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
    import curate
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
        self.local_only = os.name == "nt" and "#" in str(temp)
        if self.local_only:
            self.copy_ref(self.root, "main", self.remote, "refs/heads/main")
        else:
            guard.git(self.root, "push", "-u", "origin", "main")
        self.local.mkdir()
        guard.write(self.local / "config.json", {"repository": REPO})
        self.calls = []
        self.pr = None
        self.merge_attempts = 0
        self.recorded = False

    def copy_ref(self, src, ref, dest, target):
        # テストの送受信は一時リポジトリ内のオブジェクトと参照だけを複製する。
        self.assertIn(src, (self.root, self.remote, self.local / "curate/work", self.local / "dream/work"))
        self.assertIn(dest, (self.root, self.remote, self.local / "curate/work", self.local / "dream/work"))
        bundle = str(self.remote.parent / "local.bundle")
        guard.git(src, "bundle", "create", bundle, ref)
        guard.git(dest, "bundle", "unbundle", bundle)
        guard.git(dest, "update-ref", target, guard.git(src, "rev-parse", ref))

    def git(self, cwd, *args):
        if self.local_only and args[0] == "clone":
            self.assertEqual(args[-2:], (str(self.root), str(cwd / "work")))
            guard.git(cwd, "init", "-b", "main", args[-1])
            return guard.git(cwd / "work", "remote", "add", "origin", args[-2])
        if self.local_only and args[0] == "push":
            self.assertEqual(args[1], "origin")
            self.copy_ref(cwd, args[2], self.remote, "refs/heads/" + args[2])
            return ""
        if self.local_only and args[0] == "fetch":
            self.assertEqual(args[1:], ("origin", "main"))
            self.copy_ref(self.remote, "main", cwd, "refs/remotes/origin/main")
            return ""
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

    def curate_source(self):
        self.enterContext(patch.object(curate.sessions, "ROOT", self.root))
        profile = self.root.parent / "codex"
        folder = profile / "sessions"
        folder.mkdir(parents=True)
        guard.write(self.local / "config.json", {"repository": REPO, "profiles": {"codex": str(profile)}})
        return folder / "one.jsonl"

    def test_curate_uses_two_independent_reviews_and_its_own_cursor(self):
        source = self.curate_source()
        previous_noon = (datetime.now(run.JST) - timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0)

        def append(text, at):
            with source.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(dict(type="response_item", timestamp=at.isoformat(), payload=dict(
                    type="message", role="user", content=[dict(type="input_text", text=text)]))) + "\n")

        append("対象外", previous_noon - timedelta(seconds=1))
        append("対象の発言", previous_noon)
        info = self.job("begin", "curate")
        inputs = Path(info["inputs"])
        manifest = guard.read(inputs / "manifest.json")
        self.assertEqual(info["from_jst"], previous_noon.isoformat())
        self.assertIn("projects/例/project.md", manifest["memories"])
        self.assertEqual(manifest["sessions"][0]["count"], 1)
        self.assertEqual(info, self.job("begin", "curate"))
        key = info["run"]
        self.assertEqual(self.job("check", key)["changes"], [])
        review_path = Path(info["review"])
        review = guard.read(review_path)
        review.update(reviewer="照合", privacy_checked=True, result="該当なし")
        for role in ("decisions", "successes"):
            record = review[role]
            record.update(agent="同一", result="記録不要")
            for collection in ("sessions", "memories"):
                for name in record[collection]:
                    record[collection][name] = "対象外"
        guard.write(review_path, review)
        with self.assertRaisesRegex(ValueError, "別の担当"):
            self.job("publish", key)
        review["successes"]["agent"] = "成功担当"
        saved = review["successes"].pop("memories")
        guard.write(review_path, review)
        with self.assertRaisesRegex(ValueError, "全入力"):
            self.job("publish", key)
        self.assertFalse((self.local / "curate/state").exists())
        review["successes"]["memories"] = saved
        guard.write(review_path, review)
        append("遅着", previous_noon + timedelta(minutes=1))
        self.assertEqual(self.job("publish", key)["phase"], "done")
        self.assertTrue((self.local / "curate/state/collection.sqlite3").exists())
        self.assertNotIn("create", self.calls)
        for name in ("dream", "skill-scout"):
            self.assertFalse((self.local / name).exists())
        later = self.job("begin", "curate")
        self.assertEqual(later["from_jst"], info["until_jst"])
        self.assertEqual(later["memory_count"], 0)
        inputs = Path(later["inputs"])
        record, = guard.read(inputs / "manifest.json")["sessions"]
        row = guard.read(inputs / record["file"])
        self.assertEqual((row["text"], row["late"]), ("遅着", True))
        guard.write(inputs / record["file"], {})
        with self.assertRaisesRegex(ValueError, "変更または欠落"):
            curate.check_inputs(later, inputs)

    def test_curate_merge_resume_and_no_self_collection(self):
        source = self.curate_source()
        source.write_text("invalid", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "取得が未完了"):
            self.job("begin", "curate")
        self.assertFalse((self.local / "curate/active.json").exists())
        initial = guard.read(self.local / "curate/last.json")["initial"]
        source.write_text("{}\n", encoding="utf-8")
        info = self.job("begin", "curate")
        self.assertEqual(info["from_jst"], initial)
        key = info["run"]
        with contextlib.chdir(info["work"]):
            name = Path("projects/例/decisions/採用.md")
            invoke(create_article, str(name))
            header = name.read_text(encoding="utf-8").split("\n---\n")[0]
            header = header.replace("<このMarkdown自体の具体的な目的>", name.stem)
            header = header.replace("<内容と必要な条件を200文字以内で要約>", "試験で採用")
            header = header.replace("<登録タグ>", "Engram")
            name.write_text(header + """
---

採用した。

## 決定者・決定日・適用範囲

試験担当、2026年12月20日。この例に限る。

## 選択肢と採否の理由

試験条件を満たしたため採用。

## 変更前の方針・影響・見直し条件

以前の方針はなく、条件の変更時に再確認。

## 出典・根拠

試験の決定。

## 原本出典

- サービス=試験 / セッション=1 / メッセージ・時刻=2026-12-20T21:00:00+09:00 / 所在=仮 / 発言者=試験 / 裏づける内容=採用
""", encoding="utf-8")
        self.assertIn(name.as_posix(), self.job("check", key)["changes"])
        review_path = Path(info["review"])
        review = guard.read(review_path)
        review.update(reviewer="照合", privacy_checked=True, result="試験で採用")
        for role in ("decisions", "successes"):
            record = review[role]
            record.update(agent=role, result="確認済み")
            for path in record["memories"]:
                record["memories"][path] = "照合済み"
        guard.write(review_path, review)
        with self.assertRaisesRegex(ValueError, "マージ直前に中断"):
            self.job("publish", key)
        self.assertEqual(guard.read(self.local / "curate/last.json")["since"], initial)
        self.assertEqual(self.job("begin", "curate")["run"], key)
        final = self.job("publish", key)
        self.assertEqual(self.job("publish", key), final)
        self.assertTrue(name.exists())
        self.assertEqual(self.calls.count("create"), 1)
        self.assertEqual(self.job("begin", "curate")["memory_count"], 0)

    def test_curate_includes_other_jobs_during_and_after_last_run(self):
        state = {"base": guard.git(self.root, "rev-parse", "HEAD")}
        for name in ("library/分野/README.md", "projects/例/decisions/本人.md", "people/山田.md"):
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("記憶", encoding="utf-8")
            guard.git(self.root, "add", name)
            guard.git(self.root, "commit", "-m", name)
            if "decisions" in path.parts:
                state["merged"] = guard.git(self.root, "rev-parse", "HEAD")
        self.assertEqual(curate.memories(self.root, state, "HEAD"), ["library/分野/README.md", "people/山田.md"])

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
