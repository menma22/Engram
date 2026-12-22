"""スキルの提案用に未確認の会話を抽出し、全件確認後にだけ処理位置を進める。"""

import argparse
from contextlib import closing
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

import collect_sessions as sessions
import github_target
from guard import digest, read, write


def snapshot(inputs):
    return sessions.digest([(p.name, digest(p)) for p in sorted(inputs.iterdir())])


def intact(inputs, state):
    try:
        return snapshot(inputs) == state["checksum"]
    except OSError:
        return False


def source_settings():
    config = github_target.config(sessions.ROOT)
    return {k: config[k] for k in ("profiles", "chatgpt_root") if k in config}


def begin(job, state, now, *, refresh=False, include_older_files=False):
    settings = source_settings()
    active = state.get("active")
    if (active and not refresh and not include_older_files and state.get("settings") == settings
            and intact(job / active["run"] / "inputs", state)):
        return dict(active, resumed=True)
    state["active"] = None
    window = sessions.Window(sessions.instant(state["initial"]), sessions.instant(state["since"]),
                             now, include_older_files)
    if now < window.since:
        raise ValueError("現在時刻が確認済みの時刻より前です")
    key = f"{now:%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
    inputs = job / key / "inputs"
    args = sessions.parse(["collect", "--state", str(job), "--out", str(inputs)])
    errors = []
    roots = []
    try:
        roots.extend(sessions.roots(None))
        for source, profile in settings.get("profiles", {}).items():
            name = "sessions" if source == "codex" else "projects"
            if not (Path(profile) / name).is_dir():
                errors.append(dict(path=str(Path(profile) / name), reason="収集フォルダーがありません"))
        if not roots and not errors:
            errors.append(dict(path="config.json", reason="収集元が未設定です"))
    except (ValueError, OSError) as exc:
        errors.append(dict(path="config.json", reason=str(exc)))

    if roots:
        args.root = [f"{source}={folder}" for source, folder in roots]
        sessions.collect(args, window=window)
        manifest = read(inputs / "manifest.json")
    else:
        inputs.mkdir(parents=True)
        manifest = dict(command="collect", sessions=[], errors=[], has_more=False, scanned=0,
                        skipped_old_files=0)
    manifest["errors"].extend(errors)
    manifest.update(from_jst=window.since.isoformat(), until_jst=now.isoformat(),
                    sources=sorted({source for source, _ in roots}))
    write(inputs / "manifest.json", manifest)
    info = dict(run=key, inputs=str(inputs), from_jst=manifest["from_jst"],
                until_jst=manifest["until_jst"], session_count=len(manifest["sessions"]),
                message_count=sum(s["count"] for s in manifest["sessions"]),
                errors=len(manifest["errors"]), truncated=manifest.get("truncated", 0),
                skipped_old_files=manifest["skipped_old_files"], resumed=False)
    if source_settings() != settings:
        raise ValueError("収集元の設定が変わりました。begin で再取得してください")
    if not info["errors"]:
        state.update(active=info, settings=settings, checksum=snapshot(inputs))
    return info


def finish(job, state, key):
    if key == state.get("last_run"):
        return dict(run=key, until_jst=state["since"], phase="done")
    active = state.get("active")
    if not active or active["run"] != key:
        raise ValueError("確認待ちの実行と一致しません。取得エラーを解消して begin で再取得してください")
    if state.get("settings") != source_settings():
        raise ValueError("収集元の設定が変わりました。begin で再取得してください")
    inputs = job / key / "inputs"
    if not intact(inputs, state):
        raise ValueError("取得した会話または一覧に変更・欠落があります。begin で再取得してください")
    sessions.commit(argparse.Namespace(state=job, out=inputs))
    state.update(since=active["until_jst"], last_run=key, active=None)
    return dict(run=key, until_jst=state["since"], phase="done")


def execute(args, now):
    root = sessions.ROOT
    job = root / ".git/engram/skill-scout"
    if Path.cwd().resolve() != root or not (root / ".git").is_dir() or job.resolve() != job:
        raise ValueError("設定済みの非公開リポジトリ直下で実行してください")
    _, repo = github_target.target(root)
    job.mkdir(exist_ok=True)
    initial = (now - timedelta(days=1)).replace(hour=11, minute=0, second=0, microsecond=0)
    data = dict(repo=repo.lower(), initial=initial.isoformat(), since=initial.isoformat())
    with closing(sqlite3.connect(job / "job.sqlite3")) as db, db:
        # 初回の起点だけは収集中に中断しても翌日にずらさない。
        db.execute("CREATE TABLE IF NOT EXISTS job(id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO job VALUES (1,?)", (sessions.encode(data),))
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        state = json.loads(db.execute("SELECT data FROM job WHERE id=1").fetchone()[0])
        if state["repo"] != repo.lower():
            raise ValueError("スキル提案の開始時と異なるリポジトリです")
        if args.command == "begin":
            result = begin(job, state, now, refresh=args.refresh, include_older_files=args.include_older_files)
        else:
            result = finish(job, state, args.run)
        db.execute("UPDATE job SET data=? WHERE id=1", (sessions.encode(state),))
        return result


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("begin")
    start.add_argument("--refresh", action="store_true", help="確認待ちの入力を残して同じ起点から再取得")
    start.add_argument("--include-older-files", action="store_true",
                       help="初回の起点より更新日時が古いファイルも今回だけ調べて再取得")
    done = commands.add_parser("finish")
    done.add_argument("run")
    done.add_argument("--reviewed", action="store_true", required=True, help="省略箇所を含め全件確認済み")
    return parser.parse_args(argv)


if __name__ == "__main__":
    try:
        print(sessions.encode(execute(parse(sys.argv[1:]), datetime.now(sessions.JST))))
    except (ValueError, OSError, KeyError, sqlite3.Error) as exc:
        sys.exit(str(exc))
