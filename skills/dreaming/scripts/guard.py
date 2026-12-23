"""Pre-publication checks for personal memory changes."""
from pathlib import Path
from hashlib import sha256
import json
import re
import subprocess
import time

import yaml

from registry import ARTICLE_FOLDERS, END, START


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


def article_path(parts):
    if parts[0] in {"ideas", "people"}:
        return len(parts) == 2
    if parts[0] == "library":
        return len(parts) >= 3 and "原資料" not in parts[1:-1]
    return parts[0] == "projects" and any(folder in parts[2:-1] for folder in ARTICLE_FOLDERS)


def material_path(parts):
    return parts[0] in {"projects", "library"} and "原資料" in parts[2:-1]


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
        if (not destination.is_file()
                or git(work, "ls-files", "--", destination.relative_to(work).as_posix()) == ""):
            raise ValueError(f"未統合 {name}")
        if source.suffix.lower() == ".md":
            if not article_path(relative) or destination.suffix.lower() != ".md":
                raise ValueError(f"記事との対応を確認してください {name}")
        elif not material_path(relative) or fingerprint != digest(destination):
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


def curate_path(work, path, parts, name, status, base):
    if status not in {"A", "M"}:
        return False
    if name in {"tag-list.md", "type-list.md", "people-list.md"}:
        return True
    if path.suffix.lower() != ".md":
        return False
    if parts[0] == "people":
        return len(parts) == 2 and status == "A"
    if parts[0] != "projects" or len(parts) < 3:
        return False
    if path.name == "AGENTS.md" and status == "M" and (path.parent / "project.md").is_file():
        before = git(work, "show", f"{base}:{name}")
        after = path.read_text(encoding="utf-8").strip()
        return (all(text.count(START) == text.count(END) == 1 for text in (before, after))
                and before.partition(START)[0] == after.partition(START)[0]
                and before.partition(END)[2] == after.partition(END)[2])
    return (len(parts) >= 4 and parts[-2] in {"decisions", "successes"}
            and (path.parents[1] / "project.md").is_file())


def check_curate_changes(work, base, names, articles):
    records = [a for a in articles if a["type"] in {"decision", "success"}]
    if names and not records:
        raise ValueError("整理対象の記事がありません")
    for name in names:
        if name.startswith("people/") and not any(Path(name).stem in a.get("people", []) for a in records):
            raise ValueError(f"整理対象と関係のない人物 {name}")
        if name not in {"tag-list.md", "type-list.md"}:
            continue
        original = git(work, "show", f"{base}:{name}").splitlines()
        current = (work / name).read_text(encoding="utf-8").splitlines()
        used = {a["type"] for a in articles} if name == "type-list.md" else {
            tag for a in articles for tag in a["tag"]}
        if current[:len(original)] != original or any(
                not line.startswith("|") or line.split("|")[1].strip().strip("`") not in used
                for line in current[len(original):]):
            raise ValueError(f"整理対象に必要な登録だけを末尾に追加してください {name}")


def guard(work, mode, base):
    changes = iter(git(work, "diff", "--cached", "--name-status", "-z", "-M", base).split("\0"))
    names = []
    articles = []
    allowed = {"tag-list.md", "type-list.md", "project-list.md"}
    if mode in {"dream", "weekly"}:
        allowed.update({"library-list.md", "people-list.md"})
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
        if parts[0] == "library" and "skills" in name.casefold().split("/")[1:-1]:
            raise ValueError(f"自動統合でスキルは変更できません {name}")
        if mode == "timeline":
            if not re.fullmatch(r"timeline/\d{4}-\d\d-\d\d\.md", name):
                raise ValueError(f"日誌以外の変更 {name}")
        elif mode == "curate":
            if not curate_path(work, path, parts, name, status, base):
                raise ValueError(f"正午の自動統合の対象外 {name}")
        elif mode in {"dream", "weekly"} and parts[0] in {"ideas", "library", "people"}:
            if not (article_path(parts) if path.suffix.lower() == ".md" else material_path(parts)):
                raise ValueError(f"自動統合の対象外 {name}")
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
            if not material_path(parts) or path.suffix.lower() not in {
                ".pdf", ".png", ".jpeg", ".jpg", ".gif", ".webp", ".avif", ".heic",
                ".mp4", ".mov", ".mp3", ".wav", ".m4a", ".docx", ".pptx", ".xlsx",
                ".csv", ".txt", ".webm", ".ods", ".odt", ".svg", ".json", ".html"
            }:
                raise ValueError(f"原資料の形式を確認してください {name}")
        if path.suffix.lower() in {".md", ".txt", ".csv", ".svg", ".html", ".json"}:
            content = path.read_text(encoding="utf-8-sig")
            if SECRET.search(content):
                raise ValueError(f"秘密情報の疑い {name}")
            if article_path(parts) and path.suffix.lower() == ".md":
                after = metadata(content)
                if after.get("human_approved") is True:
                    raise ValueError(f"自動統合で本人承認を付与・継承できません {name}")
                if mode == "curate":
                    articles.append(after)
                if status != "A":
                    before = metadata(git(work, "show", f"{base}:{original}"))
                    for field in ["id", "created_at"]:
                        if before[field] != after[field]:
                            raise ValueError(f"{field} 変更不可 {name}")
                    if after["version"] not in (before["version"], before["version"] + 1):
                        raise ValueError(f"改訂番号を確認してください {name}")
    if mode == "curate":
        check_curate_changes(work, base, names, articles)
    return names
