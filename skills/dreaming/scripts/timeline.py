"""前日までのタイムラインで Git の変更欄だけを再生成する。"""

import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import html
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

from registry import FOLDERS, archive_info

JST = timezone(timedelta(hours=9))
DAY = r"\d{4}-\d{2}-\d{2}"
START = "<!-- timeline:files:start -->"
END = "<!-- timeline:files:end -->"
FILES = "## 作成・変更されたファイル"
TEMPLATE = """# {day}

## 今日のまとめ

## 主な出来事

## 意思決定・方針の変更

## 新しく得た知識・気づき

## 本人の考え・関心の変化

## 発生したタスク

## 完了したタスク・成果

## 未決事項・持ち越し

## 作成・変更されたファイル

## 会話・一次資料への参照
"""


def git(*args, data=None):
    return subprocess.check_output(["git", "--no-pager", *args], input=data)


def origin():
    remote = git("remote", "-v").decode("utf-8", "replace")
    match = re.search(
        r"^origin\s+(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
        r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\s+\(fetch\)", remote, re.M
    )
    return "https://github.com/" + match[1].removesuffix(".git") if match else ""


def display(value):
    value = html.escape(value, quote=False).replace("\n", " ").replace("\r", " ")
    value = re.sub(r"([\\\[\]*_`])", r"\\\1", value)
    return value.replace("|", "&#124;")


def link(remote, path, revision):
    encoded = quote(path, safe="/")
    target = f"{remote}/blob/{revision}/{encoded}" if remote else "../" + encoded
    return f"[{display(path)}]({target})"


def project_label(path, archived):
    parts = path.split("/")
    if parts[0] == "archive" and len(parts) > 2 and parts[1] in archived:
        parts = archived[parts[1]].split("/") + parts[2:]
    if parts[0] != "projects":
        return "共通"
    names = []
    for folder in parts[1:-1]:
        if folder in FOLDERS:
            break
        names.append(folder.removeprefix("goal-"))
    return display(" / ".join(names)) if names else "共通"


def sources(text):
    result = set()
    active = False
    for line in text.splitlines():
        if re.match(r"^#{1,2}\s+", line):
            active = line.strip() == "## 原本出典"
        if not active or "メッセージ・時刻=" not in line:
            continue
        key = line.split(" / 所在=", 1)[0]
        field = key.partition("メッセージ・時刻=")[2].partition(" / ")[0]
        for item in re.findall(DAY + r"[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?", field):
            try:
                stamp = datetime.fromisoformat(item.replace("Z", "+00:00"))
            except ValueError:
                continue
            if stamp.tzinfo:
                result.add((stamp.astimezone(JST).date(), key))
    return result


def read_blobs(blobs):
    if not blobs:
        return
    stream = io.BytesIO(git("cat-file", "--batch", data=b"".join(oid + b"\n" for oid in sorted(blobs))))
    for oid in sorted(blobs):
        found, kind, length = stream.readline().split()
        if found != oid or kind != b"blob":
            raise ValueError("Git のファイル取得に失敗しました")
        yield oid, stream.read(int(length))
        stream.read(1)


def archive_origins(changes):
    # 履歴は新しい順。未コミットの保管や復元を日誌に混ぜない。
    records = {}
    for _, _, _, _, _, previous, path, _, new in changes:
        if re.fullmatch(r"archive/[^/]+/archive\.json", path):
            records.setdefault(Path(path).parent, new)
        if previous != path and re.fullmatch(r"archive/[^/]+/archive\.json", previous):
            records.setdefault(Path(previous).parent, None)
    blobs = dict(read_blobs({oid for oid in records.values() if oid}))
    return {folder.name: archive_info(folder, blobs[oid])["original_path"]
            for folder, oid in records.items() if oid}


def history():
    # -z のパスは改行を含みうる。空フィールドをコミットの境界にする。
    raw = git("log", "--no-color", "--first-parent", "--format=%x00%H%x00%ct%x00%P%x00%s",
              "--raw", "-z", "--no-abbrev", "-M", "--root", "--diff-merges=first-parent", "HEAD")
    tokens = iter(raw.split(b"\0")[:-1])
    for field in tokens:
        if not field:
            revision = next(tokens).decode()
            stamp = datetime.fromtimestamp(int(next(tokens)), JST)
            parent = next(tokens).decode().partition(" ")[0]
            subject = display(next(tokens).decode("utf-8", "replace"))
            continue
        before, after, old, new, change = field.strip().split()
        op = chr(change[0])
        path = next(tokens).decode()
        previous = path
        if op == "R":
            path = next(tokens).decode()
        if re.fullmatch(rf"timeline/{DAY}\.md", path):
            continue
        yield (stamp, revision, parent, subject, op, previous, path,
               old if before.startswith(b":100") else None, new if after.startswith(b"100") else None)


def collect(last, days):
    remote = origin()
    rows, delayed = defaultdict(list), defaultdict(list)
    if subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"],
                      stdout=subprocess.DEVNULL).returncode:
        return rows, delayed
    changes = list(history())
    archived = archive_origins(changes)
    renamed = {original + "/": f"archive/{name}/" for name, original in archived.items()}

    def current(path):
        prefix = max((key for key in renamed if path.startswith(key)), key=len, default=None)
        return renamed[prefix] + path[len(prefix):] if prefix else path

    for _, _, _, _, op, previous, path, *_ in changes:
        if (op == "R" and previous.startswith("projects/") and path.startswith("projects/")
                and previous.endswith("/project.md") and path.endswith("/project.md")
                and not Path(previous).parent.exists()):
            old_dir, new_dir = previous.removesuffix("project.md"), path.removesuffix("project.md")
            renamed[old_dir] = current(new_dir)

    def reference(path, rev):
        dest = current(path)
        if dest == path:
            return link(remote, path, rev)
        if remote:
            anchor = sha256(path.encode("utf-8")).hexdigest()
            target = f"{remote}/commit/{rev}#diff-{anchor}"
        else:
            target = "../" + quote(dest)
        return f"[{display(dest)}（移動前）]({target})"

    ids = {blob for *_, path, old, new in changes if new and new != old and path.endswith(".md")
           for blob in (old, new) if blob}
    index = {oid: sources(data.decode("utf-8", "replace")) for oid, data in read_blobs(ids)}
    for stamp, rev, parent, subject, op, previous, path, old, new in reversed(changes):
        day = stamp.date()
        source_days = {d for d, _ in index.get(new, set()) - index.get(old, set())
                       if d < day and d <= last} if path.endswith(".md") else set()
        if day not in days and not source_days:
            continue
        project = project_label(current(path), archived)
        for prefix, dest in renamed.items():
            if re.match(re.escape(display(Path(prefix).name)) + r" (dream|timeline|weekly)-\d{8}-", subject):
                subject = display(Path(dest).name) + subject[len(display(Path(prefix).name)):]
        label = {"A": "作成", "R": "改名", "D": "削除", "M": "変更", "T": "変更"}[op]
        name = reference(path, parent if op == "D" else rev)
        if op == "R":
            name = (f"[移動前の差分]({remote}/commit/{rev})" if remote and current(previous) != previous
                    else reference(previous, parent)) + " → " + name
        details = f"{stamp:%H:%M} · {subject} (`{rev[:10]}`)"
        if day in days:
            rows[day].append(f"| {label} | {name} | {project} | {details} |")
        for source_day in source_days:
            delayed[source_day].append(f"| {day} {label} | {name} | {project} | {details} |")
    return rows, delayed


def render(text, rows, delayed):
    table = ["| 操作 | ファイル | プロジェクト | 内容 |", "| --- | --- | --- | --- |"]
    lines = [START, *(table + rows if rows else ["この日の Git 変更はありません。"])]
    if delayed:
        lines += ["", "### 後日反映", "", "この日に出典がある、後から記録された資料。", "", *table, *delayed]
    block = "\n".join([*lines, END])
    if "\r\n" in text:
        block = block.replace("\n", "\r\n")
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
            raise ValueError("変更一覧の開始・終了コメントが壊れています")
        return text[:text.index(START)] + block + text[text.index(END) + len(END):]
    heading = re.search(r"^" + FILES + r"[ \t]*\r?$", text, re.M)
    if not heading:
        return text + "\n\n" + FILES + "\n\n" + block + "\n"
    pos = heading.end() - int(heading.group().endswith("\r"))
    nl = "\r\n" if "\r\n" in text else "\n"
    return text[:pos] + nl * 2 + block + text[pos:]


def parse_day(value):
    if not re.fullmatch(DAY, value):
        raise argparse.ArgumentTypeError("YYYY-MM-DD で指定してください")
    return date.fromisoformat(value)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--date", type=parse_day, default=datetime.now(JST).date() - timedelta(days=1))
    cli.add_argument("--since", type=parse_day)
    args = cli.parse_args()
    start = args.since or args.date
    if start > args.date:
        cli.error("--since は --date 以前の日付にしてください")
    folder = Path("timeline")
    if not Path(".git").exists() or folder.is_symlink():
        cli.error("対象リポジトリ直下から実行してください")
    days = {start + timedelta(days=i) for i in range((args.date - start).days + 1)}
    for item in folder.glob("*.md"):
        if re.fullmatch(DAY, item.stem) and parse_day(item.stem) <= args.date:
            days.add(parse_day(item.stem))
    rows, delayed = collect(args.date, days)
    updates = {}
    for day in sorted(days):
        path = folder / f"{day}.md"
        if path.is_symlink():
            cli.error(f"リンクを更新できません {path}")
        old = path.read_bytes().decode("utf-8") if path.exists() else ""
        text = render(old or TEMPLATE.format(day=day), rows[day], delayed.get(day, []))
        if text != old:
            updates[path] = text
    folder.mkdir(exist_ok=True)
    for path, content in updates.items():
        path.write_bytes(content.encode("utf-8"))
    print(json.dumps({"date": str(args.date), "updated": [p.as_posix() for p in updates],
                      "late_dates": sorted(map(str, delayed))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
