"""Collect private local transcripts. Only commit advances the durable cursor."""

import argparse
import contextlib
import hashlib
import io
import json
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

from github_target import config

try:
    from compression import zstd
except ImportError:
    try:
        import zstandard as zstd
    except ImportError:
        zstd = None

ROOT = Path(__file__).resolve().parents[3]
JST = timezone(timedelta(hours=9))
MARKER = "ENGRAM_AUTOMATION"
HOOK = ("<hook_prompt>", "<hook_prompt ")
SOURCES = ("codex", "claude", "chatgpt")
EXCLUDED = (
    *HOOK,
    "# AGENTS.md instructions for ", "<environment_context>", "<permissions instructions>",
    "<system-reminder>", "<system_instruction>", "<user_instructions>", "<hook_context>",
    "<local-command-", "<command-name>", "<command-message>", "<task-notification>",
    "<subagent_notification>", "<teammate-message", "<turn_aborted>", "<ide_opened_file>",
    "<ide_selection>", "<bash-input>", "<bash-stdout>", "<bash-stderr>", "<tool_result>",
)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def instant(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, JST)
    at = datetime.fromisoformat(value)
    if at.tzinfo is None:
        raise ValueError("timestamp requires offset")
    return at.astimezone(JST)


def message(role, mid, at, text, line, **extra):
    return dict(role=role, message_id=str(mid), at=instant(at).isoformat(), text=text,
                line=line, **extra)


def visible(content, metadata=None):
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    metadata = metadata or {}
    kinds = metadata.get("content_item_kinds") or []
    details = metadata.get("content_item_metadata") or []
    parts = []
    for i, item in enumerate(content or []):
        if item.get("type") not in ("text", "input_text", "output_text"):
            continue
        if i < len(kinds) and kinds[i] not in ("user.text", "unknown"):
            continue
        if i < len(details):
            provenance = (details[i] or {}).get("provenance") or {}
            if provenance.get("hook") or provenance.get("type") not in (None, "user"):
                continue
        text = item.get("text") or ""
        if text.strip() and not text.lstrip().startswith(EXCLUDED):
            parts.append(text)
    return "\n".join(parts)


def codex_row(row, line):
    p = row.get("payload") or {}
    if row.get("type") != "response_item" or p.get("type") != "message":
        return
    role = p.get("role")
    if role not in ("user", "assistant") or p.get("recipient") not in (None, "all"):
        return
    if p.get("phase") not in (None, "final_answer", "commentary") or p.get("hidden"):
        return
    meta = p.get("internal_chat_message_metadata_passthrough") or {}
    text = visible(p.get("content"), meta if role == "user" else None)
    if text:
        yield message(role, p.get("id") or f"line:{line}", meta.get("create_time")
                      or row["timestamp"], text, line)


def claude_row(row, line):
    role = row.get("type")
    if role not in ("user", "assistant") or any(row.get(k) for k in (
            "isSidechain", "isMeta", "isCompactSummary", "isVisibleInTranscriptOnly",
            "isApiErrorMessage", "isSynthetic", "toolUseResult", "agentId")):
        return
    msg = row.get("message") or {}
    if msg.get("role", role) != role or msg.get("model") == "<synthetic>":
        return
    text = visible(msg.get("content"))
    if text:
        yield message(role, row.get("uuid") or f"line:{line}", row["timestamp"], text, line)


def chatgpt_rows(doc):
    for turn in doc["turns"]:
        for item in turn["items"]:
            kind = item["type"]
            if kind == "userMessage":
                role, text, at = "user", visible(item.get("content")), turn["startedAt"]
            elif kind == "agentMessage":
                role, text, at = "assistant", item.get("text"), turn["completedAt"]
            else:
                continue
            if text and text.strip() and not text.lstrip().startswith(HOOK):
                yield message(role, item["id"], at, text, None,
                              truncated=bool(item.get("truncated")))


def native(path):
    if os.name != "nt" or not path.is_absolute() or str(path).startswith("\\\\?\\"):
        return path
    if str(path).startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + str(path)[2:])
    return Path("\\\\?\\" + str(path))


def transcript(path, source):
    path = native(path)
    if source == "chatgpt":
        doc = json.loads(path.read_text("utf-8-sig"))
        return doc["thread"]["id"], list(chatgpt_rows(doc))
    sid = path.name.removesuffix(".zst").removesuffix(".jsonl")
    if path.suffix == ".zst" and zstd is None:
        raise ImportError("zstandard")
    decode = codex_row if source == "codex" else claude_row
    messages = []
    binary = io.BufferedReader(zstd.open(path, "rb")) if path.suffix == ".zst" else path.open("rb")
    with binary as stream:
        for line, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            row = json.loads(raw)
            if source == "codex" and row.get("type") == "session_meta":
                meta = row["payload"]
                if (meta.get("thread_source") in ("subagent", "guardian_review", "automation")
                        or "subagent" in (meta.get("source") or {}) or meta.get("agent_role")):
                    return sid, []
                sid = meta.get("id") or meta.get("session_id") or sid
            if source == "claude" and row.get("sessionId"):
                sid = row["sessionId"]
            for msg in decode(row, line):
                if not messages and msg["role"] == "user" and msg["text"].lstrip().startswith(MARKER):
                    return sid, []
                messages.append(msg)
    return sid, messages


def required_folder(path):
    if not path.is_dir():
        raise ValueError(f"指定した収集フォルダーを確認してください {path}")
    return path.resolve()


def roots(custom):
    if custom:
        for pair in custom:
            source, sep, folder = pair.partition("=")
            if source not in SOURCES or not sep or not folder:
                raise ValueError("invalid --root")
            yield source, required_folder(Path(folder).expanduser())
        return
    settings = config(ROOT)
    profiles = settings.get("profiles", {})
    if not isinstance(profiles, dict) or set(profiles) - {"codex", "claude"}:
        raise ValueError("profiles に収集するクライアントを指定してください")
    for source, path in profiles.items():
        if not isinstance(path, str) or not Path(path).is_absolute():
            raise ValueError("収集元プロファイルの絶対パスが必要です")
        profile = required_folder(Path(path))
        for name in (("sessions", "archived_sessions") if source == "codex" else ("projects",)):
            if (profile / name).is_dir():
                yield source, profile / name
    if "chatgpt_root" in settings:
        folder = settings["chatgpt_root"]
        if not isinstance(folder, str) or not folder.strip():
            raise ValueError("chatgpt_root に収集フォルダーを指定してください")
        yield "chatgpt", required_folder(ROOT / Path(folder).expanduser())


def candidates(custom, errors):
    def report(exc):
        errors.append(dict(path=str(exc.filename), reason=type(exc).__name__))

    for source, folder in roots(custom):
        folders = [folder]
        while folders:
            current = folders.pop()
            try:
                with os.scandir(native(current)) as entries:
                    for entry in entries:
                        name = entry.name
                        if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
                            continue
                        if entry.is_dir():
                            if name != "subagents":
                                folders.append(current / name)
                            continue
                        if source == "chatgpt":
                            if not name.endswith(".json"):
                                continue
                        elif not name.endswith((".jsonl", ".jsonl.zst")) or name.startswith("agent-"):
                            continue
                        try:
                            stat = entry.stat()
                        except OSError as exc:
                            report(exc)
                            continue
                        yield (stat.st_mtime_ns, stat.st_size), source, current / name
            except OSError as exc:
                report(exc)


def cursor(state):
    return state.resolve() / "collection.sqlite3"


def revision(db):
    return db.execute("SELECT token FROM revision").fetchone()[0]


class Window(NamedTuple):
    initial: datetime
    since: datetime
    until: datetime
    include_older_files: bool = False


def build(args, db, window=None):
    day = args.command == "day"
    start = args.date if day else args.since
    after = datetime.combine(start, datetime.min.time(), JST) if start else None
    if window:
        after = None if window.include_older_files else window.initial
    bounded = not day and not window
    if bounded:
        scan_limit = args.scan_limit or max(100, args.limit * 8)
    pending = dict(files=[], seen=[], base=revision(db) if db else None)
    manifest = dict(command=args.command, sessions=[], errors=[], has_more=False, scanned=0)
    if window:
        manifest["skipped_old_files"] = 0
    known = dict()
    if db:
        known = {key: (mtime, size) for key, mtime, size in
                 db.execute("SELECT key,mtime,size FROM files")}
    groups, seen = {}, set()
    for stamp, source, path in sorted(candidates(args.root, manifest["errors"]), reverse=True):
        session = getattr(args, "codex_session", None)
        if session and (source != "codex" or str(session) not in path.name):
            continue
        key = digest((source, str(path)))
        if known.get(key) == stamp:
            continue
        if after and stamp[0] < after.timestamp() * 1e9:
            if window:
                manifest["skipped_old_files"] += 1
            elif bounded:
                manifest["has_more"] = True
            continue
        if bounded and (len(groups) >= args.limit or manifest["scanned"] >= scan_limit):
            manifest["has_more"] = True
            break
        manifest["scanned"] += 1
        try:
            sid, rows = transcript(path, source)
            if session and sid != str(session):
                continue
            if not isinstance(sid, str) or not sid or not stamp[1]:
                raise ValueError("invalid session")
        except Exception as exc:
            reason = "missing zstandard" if isinstance(exc, ImportError) else type(exc).__name__
            manifest["errors"].append(dict(path=str(path), reason=reason))
            continue
        first = next((r["text"] for r in rows if r["role"] == "user"), "")
        if first.lstrip().startswith(MARKER):
            rows = []
        deferred = False
        for row in rows:
            at = datetime.fromisoformat(row["at"])
            if day and at.date() != start:
                continue
            if window:
                # 遅れて保存された発言も初回の起点まで拾い、締切後の発言は次回読み直す。
                if at < window.initial:
                    continue
                if at > window.until:
                    deferred = True
                    continue
                row.update(day=at.date().isoformat(), late=at < window.since)
            token = digest((source, sid, row["message_id"], row["role"], row["text"]))
            if token in seen or (db and db.execute("SELECT 1 FROM seen WHERE token=?", (token,)).fetchone()):
                continue
            if after and at < after:
                deferred = True
                continue
            seen.add(token)
            row.update(source=source, session_id=sid, path=str(path))
            groups.setdefault((source, sid), []).append(row)
        if deferred:
            if not window:
                manifest["has_more"] = True
        else:
            pending["files"].append([key, *stamp])
    for (source, sid), rows in groups.items():
        rows.sort(key=lambda r: datetime.fromisoformat(r["at"]))
        filename = f"{source}-{digest(sid)[:24]}.jsonl"
        with (args.out / filename).open("x", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(encode(row) + "\n")
        manifest["sessions"].append(dict(source=source, id=sid, file=filename, count=len(rows),
                                         first_at=rows[0]["at"], last_at=rows[-1]["at"]))
    manifest["sessions"].sort(key=lambda s: s["last_at"], reverse=True)
    if window:
        manifest["truncated"] = sum(r.get("truncated", False) for rows in groups.values() for r in rows)
    if not day:
        pending.update(state=str(cursor(args.state)), seen=sorted(seen), batch_id=uuid4().hex)
        (args.out / "pending.json").write_text(encode(pending), encoding="utf-8")
    (args.out / "manifest.json").write_text(encode(manifest), encoding="utf-8")
    return dict(sessions=len(groups), messages=len(seen), scanned=manifest["scanned"],
                errors=len(manifest["errors"]), has_more=manifest["has_more"])


def collect(args, *, window=None):
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        raise ValueError("output dir must be empty")
    if args.command == "day" or not cursor(args.state).exists():
        return build(args, None, window)
    uri = cursor(args.state).as_uri() + "?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        return build(args, db, window)


def commit(args):
    manifest = json.loads((args.out / "manifest.json").read_text("utf-8"))
    if manifest.get("command") != "collect":
        raise ValueError("only collect output can be committed")
    raw = (args.out / "pending.json").read_bytes()
    pending = json.loads(raw)
    receipt = hashlib.sha256(raw).hexdigest()
    if pending["state"] != str(cursor(args.state)):
        raise ValueError("wrong state directory")
    args.state.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(cursor(args.state))) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS files(key TEXT PRIMARY KEY, mtime INTEGER, size INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS seen(token TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS receipts(token TEXT PRIMARY KEY)")
        if db.execute("SELECT 1 FROM receipts WHERE token=?", (receipt,)).fetchone():
            return dict(committed=len(pending["seen"]))
        db.execute("CREATE TABLE IF NOT EXISTS revision(token TEXT)")
        if not db.execute("SELECT 1 FROM revision").fetchone():
            db.execute("INSERT INTO revision VALUES (NULL)")
        if pending["base"] != revision(db):
            raise ValueError("stale batch; collect again")
        db.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?)", pending["files"])
        db.executemany("INSERT INTO seen VALUES (?)", ((key,) for key in pending["seen"]))
        db.execute("INSERT INTO receipts VALUES (?)", (receipt,))
        db.execute("UPDATE revision SET token=?", (receipt,))
    return dict(committed=len(pending["seen"]))


def positive(raw):
    n = int(raw)
    if n <= 0:
        raise argparse.ArgumentTypeError("expected positive integer")
    return n


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("collect", "day", "commit"):
        p = commands.add_parser(command)
        p.add_argument("--out", type=Path, required=True)
        if command != "day":
            p.add_argument("--state", type=Path, required=True)
        if command != "commit":
            p.add_argument("--root", action="append", metavar="SOURCE=DIR")
        if command == "collect":
            from uuid import UUID
            p.add_argument("--codex-session", type=UUID, help="手動実行で1つのCodex会話だけを処理")
            p.add_argument("--since", type=date.fromisoformat)
            p.add_argument("--limit", type=positive, default=50)
            p.add_argument("--scan-limit", type=positive)
        if command == "day":
            p.add_argument("--date", type=date.fromisoformat, required=True)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    summary = commit(args) if args.command == "commit" else collect(args)
    print(encode(summary))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"{type(exc).__name__}: {exc}")
