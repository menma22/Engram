"""案件の移動前に、リンク元とリンク先の移動を合わせて相対リンクの差分を作る。"""
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote

from registry import is_link

LINK = re.compile(r'\[(?:\\\]|[^\]\n])*\]\((<[^>\n]+>|(?:[^() \n]|\([^()\n]*\))+)(?:\s+"[^"]*")?\)')
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
INLINE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
FRONT_MATTER = re.compile(r"\A\ufeff?---[ \t]*\r?\n.*?^---[ \t]*\r?$", re.M | re.S)
SCHEME = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:")


def markdown_links(text):
    """本文中のリンクと画像を、元の文字列での位置を保って返す。"""
    fence = ""
    header = FRONT_MATTER.match(text)
    offset = header.end() if header else 0
    for line in text[offset:].splitlines(keepends=True):
        start = offset
        offset += len(line)
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        if "](" not in line or re.match(r"(?:    |\t)(?!\s*[-+*] )", line):
            continue
        spans = [m.span() for m in INLINE.finditer(text, start, offset)]
        for match in LINK.finditer(text, start, offset):
            if not any(left <= match.start() < right for left, right in spans):
                yield match


def _documents(folder, inbox):
    for path in folder.iterdir():
        if path == inbox or path.name.startswith(".") or is_link(path):
            continue
        if path.is_dir():
            if path.name not in {"原資料", "__pycache__"}:
                yield from _documents(path, inbox)
        elif path.suffix.lower() == ".md" and path.is_file():
            yield path


def _relative(target, parent, original):
    route = Path(os.path.relpath(target, parent)).as_posix()
    if original.isascii() and not unquote(original).isascii():
        route = quote(route)
    else:
        route = "".join(quote(c) if c.isascii() else c for c in route)
    parts = route.split("/")
    suffix = "/" if original.endswith("/") else ""
    old = original.rstrip("/").split("/")
    # 日誌は日本語もエンコードする。変わらない末尾は元の表記を使う。
    for i in range(1, min(len(parts), len(old)) + 1):
        if unquote(old[-i]) != unquote(parts[-i]):
            break
        parts[-i] = old[-i]
    return "/".join(parts) + suffix


def _internal(root, target):
    if not target.is_relative_to(root):
        return False
    path = root
    for name in target.relative_to(root).parts:
        path = path / name
        if name.startswith(".") or path == root / "inbox" or is_link(path):
            return False
    return True


def link_updates(root: Path, source: Path, destination: Path) -> dict[Path, bytes]:
    def moved(path):
        if path.is_relative_to(source):
            return destination / path.relative_to(source)
        return path

    updates = {}
    for path in _documents(root, root / "inbox"):
        parent = moved(path).parent
        text = path.read_bytes().decode("utf-8")
        pieces = []
        cursor = 0
        for match in markdown_links(text):
            raw = match[1][1:-1] if match[1].startswith("<") else match[1]
            original = re.split(r"[?#]", raw, maxsplit=1)[0]
            part = unquote(original)
            if not part or SCHEME.match(part) or part.startswith(("/", "\\")):
                continue
            target = Path(os.path.normpath(path.parent / part))
            new_target = moved(target)
            if Path(os.path.normpath(parent / part)) == new_target or not _internal(root, target):
                continue
            start = match.start(1) + int(match[1].startswith("<"))
            pieces.extend((text[cursor:start], _relative(new_target, parent, original)))
            cursor = start + len(original)
        if pieces:
            updates[path] = ("".join(pieces) + text[cursor:]).encode("utf-8")
    return updates
