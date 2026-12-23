"""Pre-publication checks for personal memory changes."""
from pathlib import Path
from hashlib import sha256
import json
import re
import subprocess
import time

import yaml

from registry import ARTICLE_FOLDERS


def call(cwd, *args):
    result = subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"{args[0]} {args[1]}: {result.stderr.strip()[:500]}")
    return result.stdout.strip()


def git(cwd, *args):
    return call(cwd, "git", "-c", "core.quotepath=false", *args)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Windows では別の読み手が実行記録を開いている間だけ置換が拒否されることがある。
    for delay in (0.05, 0.1, 0.2, 0.4, 0.8):
        try:
            temp.replace(path)
            return
        except PermissionError:
            time.sleep(delay)
    temp.replace(path)


def inside(root, name):
    if not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(f"相対パスを確認してください {name}")
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError(f"保存範囲外またはリンクです {name}")
    return path


def digest(path):
    h = sha256()
    with path.open("rb") as data:
        for block in iter(lambda: data.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def snapshot(inbox):
    return {p.relative_to(inbox).as_posix(): digest(p)
            for p in sorted(inbox.rglob("*"))
            if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(inbox.resolve())
            and p != inbox / "README.md" and not p.name.startswith((".", "~$"))}


def filed(inbox, items, mapping, work):
    """Yield verified source and destination pairs. Leave new or changed inputs alone."""
    for name, fingerprint in items.items():
        entry = mapping[name]
        if entry.get("hold"):
            continue
        source = inside(inbox, name)
        if not source.is_file() or digest(source) != fingerprint:
            continue
        destination = inside(work, entry.get("to", ""))
        relative = destination.relative_to(work).parts
        if (not destination.is_file() or len(relative) < 4 or relative[0] != "projects"
                or git(work, "ls-files", "--", destination.relative_to(work).as_posix()) == ""):
            raise ValueError(f"未統合 {name}")
        if source.suffix.lower() == ".md":
            if relative[-2] not in ARTICLE_FOLDERS or destination.suffix.lower() != ".md":
                raise ValueError(f"記事との対応を確認してください {name}")
        elif "原資料" not in relative or fingerprint != digest(destination):
            raise ValueError(f"原資料不一致 {name}")
        yield source, destination


def archive(inbox, items, mapping, work, folder):
    for source, _ in filed(inbox, items, mapping, work):
        dest = folder / source.relative_to(inbox)
        dest.parent.mkdir(exist_ok=True, parents=True)
        if dest.exists():
            raise ValueError(f"退避先が使用中です {dest.name}")
        if digest(source) == items[source.relative_to(inbox).as_posix()]:
            source.rename(dest)


SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-(?:proj-)?|xox[baprs]-|AKIA)[A-Za-z0-9_-]{16,}"
    r"|(?i:\b(?:password|passwd|api[_-]?key|client[_-]?secret|refresh[_-]?token|authorization)\b[\"']?\s*[:=]\s*[\"']?(?:bearer\s+)?[^\s\"'<>]{8,})"
    r"|https?://[^/\s]+:[^/\s]+@|[?&](?i:token|signature|access_token|x-amz-signature)="
)


def metadata(text):
    return yaml.safe_load(re.split(r"(?m)^---[ \t]*$", text.lstrip("\ufeff"), maxsplit=2)[1])


def guard(work, mode, base):
    changes = iter(git(work, "diff", "--cached", "--name-status", "-z", "-M", base).split("\0"))
    names = []
    allowed = {"tag-list.md", "type-list.md", "project-list.md"}
    if mode == "dream":
        allowed.update({"profiles/user.md", "profiles/ai.md"})
    for status in changes:
        if not status:
            continue
        if status == "D":
            raise ValueError("自動処理で削除は行いません。移動・統合を確認してください。")
        original = next(changes)
        name = next(changes) if status.startswith("R") else original
        if original != name and not (original.startswith("projects/") and name.startswith("projects/")):
            raise ValueError(f"自動統合の対象外の移動 {original} → {name}")
        names.append(name)
        path = inside(work, name)
        parts = Path(name).parts
        if parts[0] == "projects" and "skills" in name.casefold().split("/")[2:]:
            if (mode in {"dream", "weekly"} and status == "A"
                    and parts[-3:] in {("skills", "work", ".gitkeep"), ("skills", "tools", ".gitkeep")}
                    and (path.parents[2] / "project.md").is_file()
                    and path.is_file() and path.stat().st_size == 0):
                continue
            raise ValueError(f"自動統合でスキルは変更できません {name}")
        if original != name and "skills" in Path(original.casefold()).parts[2:]:
            raise ValueError(f"自動統合でスキルは移動できません {original}")
        if mode == "timeline":
            if not re.fullmatch(r"timeline/\d{4}-\d\d-\d\d\.md", name):
                raise ValueError(f"日誌以外の変更 {name}")
        elif name not in allowed and (parts[0] != "projects" or len(parts) < 3):
            raise ValueError(f"自動統合の対象外 {name}")
        if (path.name == ".gitkeep" and path.parent.name in {*ARTICLE_FOLDERS, "原資料"}
                and path.is_file() and path.stat().st_size == 0):
            continue
        if any(p.startswith(".") for p in parts) or not path.is_file():
            raise ValueError(f"未確認のファイル {name}")
        if path.stat().st_size >= 100_000_000:
            raise ValueError(f"大容量。ローカルで保留し、参照先を記事に残してください {name}")
        if path.suffix.lower() != ".md":
            if "原資料" not in parts or path.suffix.lower() not in {
                ".pdf", ".png", ".jpeg", ".jpg", ".gif", ".webp", ".avif", ".heic",
                ".mp4", ".mov", ".mp3", ".wav", ".m4a", ".docx", ".pptx", ".xlsx",
                ".csv", ".txt", ".webm", ".ods", ".odt", ".svg", ".json", ".html"
            }:
                raise ValueError(f"原資料の形式を確認してください {name}")
        if path.suffix.lower() in {".md", ".txt", ".csv", ".svg", ".html", ".json"}:
            content = path.read_text(encoding="utf-8-sig")
            if SECRET.search(content):
                raise ValueError(f"秘密情報の疑い {name}")
            if any(folder in parts for folder in ARTICLE_FOLDERS) and path.suffix.lower() == ".md":
                if status != "A":
                    before = metadata(git(work, "show", f"{base}:{original}"))
                    after = metadata(content)
                    for field in ["id", "created_at"]:
                        if before[field] != after[field]:
                            raise ValueError(f"{field} 変更不可 {name}")
                    if after["version"] not in (before["version"], before["version"] + 1):
                        raise ValueError(f"改訂番号を確認してください {name}")
    return names
