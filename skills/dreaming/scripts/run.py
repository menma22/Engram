"""Run a local Engram job, review its staged snapshot, publish and acknowledge."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from uuid import uuid4

import curate
from github_target import origin, target
from guard import archive, call, digest, filed, git, guard, inside, read, snapshot, write

ROOT = Path.cwd().resolve()
LOCAL = ROOT / ".git" / "engram"
SCRIPTS = ROOT / "skills" / "dreaming" / "scripts"
JST = timezone(timedelta(hours=9))
DREAM_STAGES = ("draft", "relate", "verify", "integrate", "tasks", "lessons", "project_rules", "profiles")
TITLES = {"dream": "会話と資料を記憶へ統合", "timeline": "前日の活動と変更資料を日誌に整理",
          "weekly": "記憶の週次保守", "curate": "意思決定と成功経験を案件ごとに整理"}


def python(script, *args, cwd=ROOT):
    return call(cwd, sys.executable, "-X", "utf8", str(SCRIPTS / (script + ".py")), *args)


@contextmanager
def lock(key):
    from contextlib import ExitStack
    LOCAL.mkdir(exist_ok=True)
    path = LOCAL / (key + ".lock")
    with ExitStack() as stack:
        for _ in range(120):
            try:
                f = stack.enter_context(path.open("x"))
                break
            except FileExistsError:
                time.sleep(1)
        else:
            raise ValueError(f"別処理が実行中です。実行元の状態を確認してください {path}")
        f.write(str(os.getpid()))
        f.flush()
        try:
            yield
        finally:
            f.close()
            path.unlink()


def sync(commit=None):
    with lock("main"):
        if git(ROOT, "branch", "--show-current") != "main" or git(ROOT, "status", "--porcelain"):
            raise ValueError("ローカルmainの作業状態を確認してください")
        git(ROOT, "fetch", "origin", "main")
        git(ROOT, "merge", "--ff-only", "origin/main")
        if git(ROOT, "rev-parse", "HEAD") != git(ROOT, "rev-parse", "origin/main"):
            raise ValueError("ローカルmainに未送信の変更があります")
        if commit:
            git(ROOT, "merge-base", "--is-ancestor", commit, "HEAD")
        return git(ROOT, "rev-parse", "HEAD")


def describe(job, run):
    info = read(run / "job.json")
    return dict(info, work=str(job / "work"), inputs=str(run / "inputs"),
                drafts=str(run / "drafts"), review=str(run / "review.json"))


def prepare(args):
    mode = args.mode
    job = LOCAL / mode
    job.mkdir(exist_ok=True)
    work = job / "work"
    url, repo = target(ROOT)
    if (job / "active.json").exists():
        run = job / read(job / "active.json")["run"]
        info = describe(job, run)
        if info["repo"].lower() != repo.lower():
            raise ValueError("実行開始時の送信先と一致しません")
        origin(work, repo)
        return info
    if mode == "curate":
        state = curate.position(job, repo, datetime.now(JST))
    base = sync()
    now = datetime.now(JST)
    day = args.date or (now.date() - timedelta(days=1)).isoformat()
    datetime.strptime(day, "%Y-%m-%d")
    key = f"{mode}-{now:%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"
    branch = "codex/" + key
    run = job / key
    run.mkdir()
    (run / "drafts").mkdir()
    if not work.exists():
        git(job, "clone", "--no-local", "--no-checkout", "--single-branch", "--branch", "main",
            str(ROOT), str(work))
        git(work, "remote", "set-url", "origin", url)
        git(work, "config", "core.longpaths", "true")
        git(work, "config", "core.autocrlf", "false")
    elif git(work, "status", "--porcelain"):
        raise ValueError("前の作業コピーに未保存の変更があります")
    origin(work, repo)
    git(work, "fetch", "origin", "main")
    git(work, "switch", "-c", branch, base)
    info = dict(run=key, mode=mode, base=base, repo=repo, branch=branch, phase="working",
                started=now.isoformat(timespec="seconds"))
    review = {"reviewer": "", "privacy_checked": False, "result": ""}
    inputs = run / "inputs"
    if mode == "dream":
        items = snapshot(ROOT / "inbox")
        write(run / "inbox.json", items)
        review["inbox"] = {name: {"to": "", "hold": ""} for name in items}
        selection = getattr(args, "codex_session", None)
        extra = ["--codex-session", selection] if selection else []
        python("collect_sessions", "collect", "--state", str(job / "state"), "--out", str(inputs),
               "--limit", str(args.limit), *extra)
        sessions = read(inputs / "manifest.json")["sessions"]
        review["sessions"] = {s["file"]: "" for s in sessions}
        review["stages"] = {k: "" for k in DREAM_STAGES}
        info["inbox_count"] = len(items)
    elif mode == "curate":
        curate.collect(job, work, inputs, state, now, info, review)
    elif mode == "timeline":
        info["date"] = day
        python("collect_sessions", "day", "--date", day, "--out", str(inputs))
        previous = job / "last.json"
        opts = []
        if previous.exists() and not args.date:
            start = (datetime.fromisoformat(read(previous)["date"]).date() + timedelta(days=1)).isoformat()
            if start < day:
                opts = ["--since", start]
        info["timeline"] = python("timeline", "--date", day, *opts, cwd=work)
    else:
        info["audit"] = python("audit", cwd=work)
    if mode != "weekly":
        data = read(inputs / "manifest.json")
        info.update(session_count=len(data["sessions"]), errors=len(data["errors"]), has_more=data.get("has_more"))
    write(run / "review.json", review)
    write(run / "job.json", info)
    write(job / "active.json", {"run": key})
    return describe(job, run)


def validate_review(info, run, work):
    review = read(run / "review.json")
    if not (review.get("privacy_checked") is True and all(isinstance(v, str) and v.strip()
            for v in (review.get("reviewer"), review.get("result")))):
        raise ValueError("review.json の最終確認が必要です")
    if info["mode"] == "curate":
        curate.verify(info, run / "inputs", review)
    if info["mode"] == "dream":
        sessions = read(run / "inputs" / "manifest.json")["sessions"]
        if set(review["sessions"]) != {s["file"] for s in sessions}:
            raise ValueError("会話の数が一致しません")
        values = list(review["sessions"].values()) + [
            review["stages"].get(k) for k in DREAM_STAGES]
        if not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError("検証・統合の記録が未完了です")
        list(filed(ROOT / "inbox", read(run / "inbox.json"), review["inbox"], work))
    return review


def status(work, info):
    return json.loads(call(work, "gh", "pr", "view", str(info["pr"]), "--repo", "github.com/" + info["repo"],
                           "--json", "state,isDraft,headRefOid,headRefName,baseRefName,mergeCommit,url"))


def propose(run, info, work):
    if not info.get("pr"):
        git(work, "push", "origin", info["branch"])
        prs = json.loads(call(work, "gh", "pr", "list", "--head", info["branch"], "--state", "all",
                              "--repo", "github.com/" + info["repo"], "--json", "number"))
        if prs:
            info["pr"] = prs[0]["number"]
        else:
            title = TITLES[info["mode"]]
            link = call(work, "gh", "pr", "create", "--draft", "--repo", "github.com/" + info["repo"], "--base", "main",
                        "--head", info["branch"], "--title", f"{title} ({info.get('date', info['started'][:10])})",
                        "--body", "出典と変更内容を照合し、形式と共有範囲を確認しました。実行記録 " + info["run"])
            info["pr"] = int(link.rsplit("/", 1)[-1])
        write(run / "job.json", info)
    pr = status(work, info)
    if pr["headRefOid"] != info["commit"] or pr["headRefName"] != info["branch"] or pr["baseRefName"] != "main":
        raise ValueError("PRの変更を再確認してください")
    if pr["state"] == "OPEN":
        if pr["isDraft"]:
            call(work, "gh", "pr", "ready", pr["url"])
        call(work, "gh", "pr", "merge", pr["url"], "--squash", "--match-head-commit", info["commit"])
        pr = status(work, info)
    if pr["state"] != "MERGED" or not pr["mergeCommit"]:
        raise ValueError("マージ未確認。処理位置とInboxは保持しました")
    return pr["mergeCommit"]["oid"]


def finish(args):
    key = args.run
    job = LOCAL / key.split("-")[0]
    run = job / key
    work = job / "work"
    info = read(run / "job.json")
    if info["phase"] == "done":
        return info
    if read(job / "active.json")["run"] != key or git(work, "branch", "--show-current") != info["branch"]:
        raise ValueError("実行中の処理と一致しません")
    if info["phase"] == "working":
        if git(work, "rev-parse", "HEAD") != info["base"]:
            raise ValueError("作業ブランチの変更を確認してください")
        if info["mode"] != "timeline":
            python("validate", "--write", cwd=work)
        python("validate", cwd=work)
        git(work, "add", "-A", "--", ".")
        files = guard(work, info["mode"], info["base"])
        tree = git(work, "write-tree")
        if args.action == "check":
            info["checked_tree"] = tree
            write(run / "job.json", info)
            return {"changes": files, "tree": tree, "review": str(run / "review.json")}
        if info.get("checked_tree") != tree:
            raise ValueError("更新後の check と再検証が必要です")
        review = validate_review(info, run, work)
        if info["mode"] == "dream":
            info["approved_inbox"] = review["inbox"]
        if files:
            git(work, "commit", "-m", f"Engram {key}")
            info.update(commit=git(work, "rev-parse", "HEAD"), phase="committed")
        else:
            info.update(merged=info["base"], phase="merged")
        write(run / "job.json", info)
    if args.action == "check":
        return info
    _, repo = target(ROOT)
    if repo.lower() != info["repo"].lower():
        raise ValueError("実行開始時の送信先と一致しません")
    origin(work, repo)
    if info["phase"] == "committed":
        if (git(work, "rev-parse", "HEAD") != info["commit"]
                or git(work, "rev-parse", "HEAD^{tree}") != info["checked_tree"]):
            raise ValueError("検証時の変更と異なります")
        info.update(merged=propose(run, info, work), phase="merged")
        write(run / "job.json", info)
    sync(info["merged"])
    if info["mode"] == "curate":
        curate.acknowledge(job, run / "inputs", info)
    if info["mode"] == "dream":
        archive(ROOT / "inbox", read(run / "inbox.json"), info["approved_inbox"], ROOT, run / "processed")
        python("collect_sessions", "commit", "--state", str(job / "state"), "--out", str(run / "inputs"))
    if info["mode"] == "timeline":
        last = job / "last.json"
        if not last.exists() or info["date"] > read(last)["date"]:
            write(last, {"date": info["date"]})
    info["phase"] = "done"
    write(run / "job.json", info)
    (job / "active.json").unlink()
    return info


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    start = sub.add_parser("begin")
    start.add_argument("mode", choices=tuple(TITLES))
    start.add_argument("--date")
    start.add_argument("--codex-session", help="単一の会話を手動で統合する場合だけ使用")
    start.add_argument("--limit", type=int, default=12)
    for action in ("check", "publish"):
        sub.add_parser(action).add_argument("run")
    args = parser.parse_args()
    if not (ROOT / ".git").is_dir() or not SCRIPTS.is_dir():
        parser.error("Engramのローカルmain直下から実行してください")
    if args.action != "begin" and not re.fullmatch(rf"({'|'.join(TITLES)})-\d{{8}}-\d{{6}}-[0-9a-f]{{6}}", args.run):
        parser.error("開始時のrunを指定してください")
    with lock(args.mode if args.action == "begin" else args.run.split("-")[0]):
        result = prepare(args) if args.action == "begin" else finish(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, IndexError, sqlite3.Error) as error:
        sys.exit(str(error))
