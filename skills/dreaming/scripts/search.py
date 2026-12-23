"""ローカルの記憶を検索し、本文や会話全文を展開せずに候補と位置を返す。"""
import argparse
import json
from pathlib import Path
import unicodedata

from registry import (ARCHIVE, ARTICLE_FIELDS, ARTICLE_FOLDERS, IDEAS, LIBRARY, PEOPLE,
                      is_link, project_map, read, split_file)


def norm(text):
    return unicodedata.normalize("NFKC", text).casefold()


def entries(archive):
    for name, project in project_map(include_archived=archive).items():
        base = project["folder"]
        yield base / "project.md", name, "project", project
        for folder in ARTICLE_FOLDERS:
            for path in sorted((base / folder).rglob("*.md")):
                yield path, name, "article", {}
        for path in sorted((base / "tasks").glob("*.md")):
            yield path, name, "tasks", {}
        for path in sorted((base / "skills").rglob("SKILL.md")):
            yield path, name, "skill", {}
    for folder in (IDEAS, PEOPLE, LIBRARY):
        for path in sorted(folder.rglob("*.md")):
            if "原資料" not in path.parts:
                yield path, None, "article", {}
    for path in sorted(Path("timeline").glob("????-??-??.md")):
        yield path, None, "timeline", {}
    for path in sorted(Path("skills").rglob("SKILL.md")):
        yield path, None, "skill", {}


def search(words=(), *, project=None, tag=None, person=None, kind=None, archive=False):
    terms = [norm(word) for word in words]
    hits = []
    for path, owner, default, data in entries(archive):
        if any(is_link(item) for item in (path, *path.parents)):
            continue
        if default == "article":
            data, _ = split_file(path, ARTICLE_FIELDS)
        if project and owner != project and project not in data.get("related_projects", []):
            continue
        if tag and tag not in data.get("tag", []):
            continue
        if person and person not in data.get("people", []):
            continue
        if kind and data.get("type", default) != kind:
            continue
        title = data.get("title", path.stem)
        text = norm(read(path))
        label = norm(title + " " + path.as_posix())
        if not all(term in text or term in label for term in terms):
            continue
        score = sum(3 if term in norm(title) else 2 if term in label else 1 for term in terms)
        line = next((i for i, row in enumerate(text.splitlines(), 1) if any(t in row for t in terms)), 1)
        hits.append((score, dict(path=path.as_posix(), line=line, title=title,
                                 project=owner, type=data.get("type", default),
                                 archived=ARCHIVE in path.parents,
                                 as_of=data.get("as_of"), human_approved=data.get("human_approved"))))
    return [hit for _, hit in sorted(hits, key=lambda x: (-x[0], x[1]["archived"], x[1]["path"]))]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("words", nargs="*", help="本文とパスの部分一致。複数はすべて一致")
    for flag in ("project", "tag", "person", "type"):
        cli.add_argument("--" + flag)
    cli.add_argument("--archive", action="store_true", help="保管した案件も含める")
    cli.add_argument("--limit", type=int, default=20, help="表示件数。0で全件")
    cli.add_argument("--count", action="store_true", help="表示上限に関係なく総件数だけを返す")
    cli.add_argument("--ascii", action="store_true", help="文字コードが異なる処理系に渡すためJSON内の非ASCII文字をエスケープする")
    args = cli.parse_args()
    if args.limit < 0:
        cli.error("limit は0以上")
    hits = search(args.words, project=args.project, tag=args.tag, person=args.person,
                  kind=args.type, archive=args.archive)
    if args.count:
        print(len(hits))
    else:
        print(json.dumps(dict(count=len(hits), hits=hits[:args.limit or None]), ensure_ascii=args.ascii, default=str))
