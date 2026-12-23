"""プロジェクトの構造・記事・タスクを検査し、一覧と入口を同期する。"""
import argparse
from datetime import date, datetime
from functools import cache
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit
from uuid import UUID

import yaml

from archive_links import LINK, markdown_links
from registry import (AI_RULES, ARTICLE_FIELDS, ARTICLE_FOLDERS, ARTICLE_TEMPLATE, COLUMNS, END, FOLDERS,
                      GOAL_HEADINGS, HEADINGS, IDEAS, KINDS, LESSONS, LIBRARY, PEOPLE, REFERENCES, is_link, LESSON_TEMPLATE, SKILL_FOLDERS,
                      START, STATES, TABLES, headings, project_map, read, relations, require, row,
                      split_file, strings, table_header)

INDEX = Path("project-list.md")
PEOPLE_INDEX = Path("people-list.md")
LIBRARY_INDEX = Path("library-list.md")
SOURCE = ("サービス", "セッション", "メッセージ・時刻", "所在", "発言者", "裏づける内容")


@cache
def template_fields():
    return {field for template in (ARTICLE_TEMPLATE, LESSON_TEMPLATE, *[REFERENCES / (name + "のひな形.md") for name in ("意思決定", "成功経験", "問い", "人物", "アイデア")])
            for field in re.findall(r"<[^<>\n]+>", read(template))}


def rows(path):
    lines = [line.strip() for line in read(path).splitlines() if line.strip().startswith("|")]
    values = [[v.strip() for v in re.split(r"(?<!\\)\|", line[1:-1])] for line in lines]
    require(len(values) >= 2 and all(line.endswith("|") for line in lines)
            and all(len(r) == len(values[0]) and all(r) for r in values)
            and all(re.fullmatch(r":?-{3,}:?", v) for v in values[1]),
            f"表の列数・空欄・区切りを確認 {path}")
    return values[0], values[2:]


def registered(file):
    header, body = rows(Path(file))
    values = [r[0].strip(chr(96)) for r in body]
    require(len(header) == 2 and values, f"登録表 {file}")
    return set(strings(values, file))


def check_links(path, body, pending_index=False):
    targets = set()
    for match in markdown_links(body):
        raw = match.group(1)
        ref = urlsplit(raw.strip("<>"))
        if ref.scheme:
            require(len(ref.scheme) > 1 and ref.scheme.lower() not in ("file", "javascript", "data"),
                    f"ローカルのリンクは相対パスを指定 {path} {raw}")
            continue
        if not ref.path and ref.fragment and not ref.netloc:
            continue
        part = unquote(ref.path)
        target = (path.parent / part).resolve()
        require(part and not ref.netloc and not part.startswith(("/", "\\"))
                and target.is_relative_to(Path.cwd())
                and (target.exists() or (pending_index and target == INDEX.resolve())),
                f"リンク切れまたは範囲外 {path} → {raw}")
        targets.add(target)
    return targets


def valid_date(value):
    if type(value) is date:
        return True
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def check_tasks(base):
    ids = set()
    tables = {}
    for label, (allowed, extra) in TABLES.items():
        path = base / "tasks" / f"{label}.md"
        header, body = rows(path)
        require(header == COLUMNS + extra, f"{path} の列")
        tables[label] = [dict(zip(header, record)) for record in body]
        for task in tables[label]:
            key = task["ID"]
            require(key not in ids, f"タスク ID 重複 {path} {key}")
            ids.add(key)
            require(task["状態"] in allowed, f"{path} {key} の状態")
            require(task["期限"] in ("未定", "なし", "—", "-") or valid_date(task["期限"]),
                    f"{path} {key} の期限")
            if extra:
                require(valid_date(task[extra[0]]), f"{path} {key} の{extra[0]}")
        check_links(path, read(path))
    return tables


def check_article(path, owner, projects, tags, types, ids, people):
    data, body = split_file(path, ARTICLE_FIELDS)
    require(not any(field in str(data) or field in body for field in template_fields()),
            "ひな形の仮の値")
    for key in ("title", "summary", "type", "id"):
        require(isinstance(data[key], str) and data[key].strip(), key)
    uid = UUID(data["id"])
    require(uid.version == 4 and uid not in ids, "ID 重複または UUID v4 以外")
    ids.add(uid)
    require(len(data["summary"]) <= 200 and data["type"] in types, "summary または type")
    require(data["project"] == owner, "project と保存先が不一致")
    persons = strings(data["people"], "people")
    require(set(persons) <= people.keys(), f"未登録の人物 {set(persons) - people.keys()}")
    require((path.parent == IDEAS) == (data["type"] == "idea"), "アイデアは ideas 直下で type: idea")
    if path.parent == PEOPLE:
        require(data["type"] == "person" and persons == [path.stem], "人物の登録名・ファイル名・種類を照合")
    else:
        require(data["type"] != "person", "人物は people に置きます")
    if owner is not None:
        base = projects[owner]["folder"]
        folder = path.relative_to(base).parts[0]
        if folder in ("decisions", "successes"):
            require(path.parent == base / folder and data["type"] == KINDS[folder],
                    f"{folder} 直下で type を確認してください")
    lessons = (projects[owner]["folder"] if owner else Path("projects")) / LESSONS
    if path.is_relative_to(lessons):
        require(path.parent == lessons, f"AI教訓は {LESSONS} 直下に置きます")
        require(data["type"] == "lesson", "AI教訓は type: lesson")
        require(data["title"] == path.stem, "AI教訓の title とファイル名が不一致")
    relations(data["related_projects"], "related_projects", owner, projects)
    require(strings(data["tag"], "tag") and set(data["tag"]) <= tags, "タグが空または未登録")
    strings(data["must_read_when"], "must_read_when")
    require(type(data["version"]) is int and data["version"] > 0, "version")
    require(data["human_approved"] is None or type(data["human_approved"]) is bool, "human_approved")
    created = data["created_at"]
    if isinstance(created, str):
        created = datetime.fromisoformat(created)
    require(isinstance(created, datetime) and created.utcoffset() is not None, "created_at")
    require(data["as_of"] is None or valid_date(data["as_of"]), "as_of")
    sections = headings(body)
    require(body and not body.startswith("## ") and sections.get("出典・根拠")
            and sections.get("原本出典"), "本文・出典・根拠・原本出典が必要")
    previous = "関連資料" if "関連資料" in sections else "出典・根拠"
    require(list(sections).index("原本出典") == list(sections).index(previous) + 1,
            f"原本出典を{previous}の直後に置く")
    for line in sections["原本出典"].splitlines():
        if not line.strip():
            continue
        parts = line.removeprefix("- ").split(" / ")
        require(len(parts) == len(SOURCE) and all(
            part.startswith(key + "=") and part.partition("=")[2].strip()
            for key, part in zip(SOURCE, parts)), "原本出典の6欄を記入")
    if data["type"] == "material":
        require(sections.get("原資料"), "資料に原資料が必要")
    for label in ("原資料", "関連資料"):
        if label in sections:
            require(sections[label], f"{label}が空")
            for line in sections[label].splitlines():
                if line.strip():
                    require(LINK.search(line) and LINK.sub("", line).strip(" *-—–・、。:："),
                            f"{label}にリンクと具体的な説明が必要")
    return check_links(path, body), data


def link(path, title=None, start=Path(".")):
    label = (title or path.name).replace("[", r"\[").replace("]", r"\]")
    part = Path(os.path.relpath(path, start)).as_posix()
    encoded = "".join(quote(c, safe="/") if c.isascii() else c for c in part)
    return f"[{label}]({encoded})"


def linked_names(names, projects, start=Path(".")):
    return "、".join(link(projects[n]["folder"] / "AGENTS.md", n, start)
                    for n in names if n) or "—"


def lineage(p, projects, start=Path(".")):
    names = [part.removeprefix("goal-") for part in p["original"].parts[1:]]
    return " → ".join(linked_names([n], projects, start) if n in projects else n for n in names)


def index_text(projects):
    output = "# プロジェクト一覧\n\nフォルダと各 project.md から自動生成。名称から各入口へ進めます。\n\n## 階層\n\n"
    table = table_header(["登録名", "種類", "状態", "対象範囲", "親", "依存先", "関連先"])
    archived = []
    for name, p in projects.items():
        label = linked_names([name], projects)
        kind = "目標" if p["kind"] == "goal" else "プロジェクト"
        if "original" in p:
            archived.append(row([label, kind, p["status"], p["archived_at"][:10], lineage(p, projects)]))
            continue
        output += "  " * (len(p["folder"].parts) - 2) + f"- {label}（{kind}）\n"
        summary = " ".join(p["summary"].splitlines()).replace("|", r"\|")
        table += row([label, kind, p["status"], summary, linked_names([p["parent"]], projects),
                      linked_names(p["depends_on"], projects),
                      linked_names(p["related_projects"], projects)])
    if archived:
        table += "\n## アーカイブ\n\n" + table_header(["登録名", "種類", "保管時の状態", "保管日", "元の階層"])
        table += "".join(archived)
    return output + "\n## 一覧と関係\n\n" + table


def index_source(path):
    return read(path) if path in (INDEX, PEOPLE_INDEX, LIBRARY_INDEX) else path.read_bytes().decode("utf-8")


def entry_text(p, projects, articles, materials, incoming):
    base = p["folder"]
    name = p["name"]
    path = base / "AGENTS.md"
    original = index_source(path)
    require(original.count(START) == original.count(END) == 1 and original.index(START) < original.index(END),
            f"{path} の自動生成区間を確認")
    links = [link(base / "project.md", "概要と現状", base),
             f"[AIへの指示とルール](project.md#{AI_RULES.lower()})", link(INDEX, "全体の一覧", base)]
    lines = [" / ".join(links), ""]
    if "original" in p:
        lines += [f"**アーカイブ済み**　{p['archived_at'][:10]}。指示・手順は当時の記録。",
                  f"元の階層　{lineage(p, projects, base)}", ""]
    past = [n for n, q in projects.items() if "original" in q and not q["parent"]
            and q["original"].parent.name.removeprefix("goal-") == name
            and len(q["original"].parts) > 2]
    if past:
        lines.append(f"- 保管済みの子　{linked_names(past, projects, base)}")
    for title, names in (("親", [p["parent"]]), ("子", [n for n, q in projects.items() if q["parent"] == name]),
                         ("依存先", p["depends_on"]), ("関連先", p["related_projects"])):
        if any(names):
            lines.append(f"- {title}　{linked_names(names, projects, base)}")
    if lines[-1]:
        lines.append("")
    lines += ["## タスク", "", " / ".join(
        link(base / "tasks" / f"{label}.md", label, base) for label in TABLES)]
    lines += ["", "## スキル", "", "[仕事のマニュアル](skills/work/) / [補助スキル](skills/tools/)"]
    if "original" not in p:
        lines += ["", "この案件、適用範囲の合う親（近い順）、ルートの `skills/` の順に探す。共通の手順は複製せず正本を参照する。"]
    for title, folder, files in (("記憶記事", "knowledge", articles["knowledge"]),
                                ("意思決定", "decisions", articles["decisions"]),
                                ("成功経験", "successes", articles["successes"]),
                                ("AI教訓", LESSONS, articles[LESSONS]),
                                ("原資料", "原資料", materials)):
        lines += ["", f"## [{title}]({folder}/)", ""]
        lines += ["- " + link(file, file.relative_to(base / folder).as_posix(), base)
                  for file in files] or ["まだありません。"]
    if incoming:
        lines += ["", "## 他の取り組みの関連記事", ""]
        lines += ["- " + link(file, f"{owner} / {file.stem}", base) for owner, file in incoming]
    newline = "\r\n" if "\r\n" in original else "\n"
    return original.partition(START)[0] + newline.join([START, *lines, END]) + original.partition(END)[2]


def files_in(folder):
    require(not is_link(folder), f"リンク先を走査できません {folder}")
    paths = []
    for path in sorted(folder.rglob("*")):
        require(not is_link(path), f"シンボリックリンク {path}")
        if path.is_file() and not (path.name == ".gitkeep" and path.stat().st_size == 0):
            paths.append(path)
    return paths


def verify(write=False):
    projects = project_map(include_archived=True)
    require(projects, "登録された取り組みがありません")
    tags, types = registered("tag-list.md"), registered("type-list.md")
    ids, generated, done = set(), {}, set()
    incoming = {name: [] for name in projects}
    inventories = {}
    persons = {}
    for path in files_in(PEOPLE):
        require(path.parent == PEOPLE and path.suffix == ".md", f"人物ファイルの場所 {path}")
        require(path.stem.casefold() not in {n.casefold() for n in persons}, f"人物名の重複 {path}")
        persons[path.stem] = path
    require(not set(persons).intersection(tags), "人物名をタグと二重登録しないでください")
    mentions = {name: [] for name in persons}

    def inspect_article(path, owner):
        require(path.suffix.lower() == ".md", f"非 Markdown は原資料へ {path}")
        try:
            targets, data = check_article(path, owner, projects, tags, types, ids, persons)
            for other in data["related_projects"]:
                incoming[other].append((owner or {PEOPLE: "人物", IDEAS: "アイデア"}.get(path.parent, "知識"), path))
            for person in data["people"]:
                if path != persons[person]:
                    mentions[person].append(path)
            return targets
        except ValueError as exc:
            raise ValueError(f"{path} {exc}") from exc

    for path in files_in(IDEAS):
        require(path.parent == IDEAS, f"アイデアは ideas 直下 {path}")
        inspect_article(path, None)
    for path in persons.values():
        inspect_article(path, None)
    if LIBRARY.exists() or LIBRARY_INDEX.exists():
        library = "# 知識一覧\n\n分野ごとの記事。利用中の案件は記事の related_projects からたどる。\n"
        previous = None
        linked_files, materials = set(), set()
        for path in files_in(LIBRARY):
            if "原資料" in path.parts:
                materials.add(path.resolve())
                continue
            require(path.parent != LIBRARY, f"分野の下に置く {path}")
            linked_files.update(inspect_article(path, None))
            if previous != path.parent:
                previous = path.parent
                library += "\n## " + " → ".join(previous.parts[1:]) + "\n\n"
            library += "- " + link(path, path.stem) + "\n"
        require(not materials - linked_files, f"知識記事から未参照の資料 {materials - linked_files}")
        generated[LIBRARY_INDEX] = library

    def check_dependencies(name, chain):
        if name in done:
            return
        require(name not in chain, f"依存が循環 {name}")
        p = projects[name]
        for field in ("depends_on", "related_projects"):
            relations(p[field], field, name, projects)
        for target in p["depends_on"]:
            check_dependencies(target, chain + [name])
        done.add(name)

    for name, p in projects.items():
        base = p["folder"]
        check_dependencies(name, [])
        require(p["status"] in STATES and isinstance(p["summary"], str) and p["summary"].strip(),
                f"{base} の status / summary")
        sections = headings(p["body"])
        for title in HEADINGS + (GOAL_HEADINGS if p["kind"] == "goal" else []):
            require(sections.get(title), f"{base} の見出し {title}")
        check_links(base / "project.md", p["body"])
        for child in (*FOLDERS, *SKILL_FOLDERS):
            require((base / child).is_dir() and not (base / child).is_symlink(), f"{base} の {child}")
        check_tasks(base)
        articles = {folder: files_in(base / folder) for folder in ARTICLE_FOLDERS}
        materials = files_in(base / "原資料")
        linked = set()
        for files in articles.values():
            for path in files:
                linked.update(inspect_article(path, name))
        for path in materials:
            require(path.suffix.lower() != ".md" and path.resolve() in linked,
                    f"記事から未参照または Markdown の原資料 {path}")
        inventories[name] = articles, materials
    if PEOPLE.exists() or PEOPLE_INDEX.exists():
        directory = "# 人物一覧\n\n人物の登録名と、その人が登場する記憶記事。人物固有の事実は名前のリンクから確認する。\n"
        for name, path in persons.items():
            directory += "\n## " + link(path, name) + "\n\n"
            directory += "".join("- " + link(p, p.stem) + "\n" for p in sorted(mentions[name])) or "関連記事なし。\n"
        generated[PEOPLE_INDEX] = directory
    for name, p in projects.items():
        base = p["folder"]
        target = base / "AGENTS.md"
        generated[target] = entry_text(p, projects, *inventories[name], incoming[name])
        check_links(target, generated[target], pending_index=True)
    generated[INDEX] = index_text(projects)
    changes = [p for p, text in generated.items() if not p.exists() or index_source(p) != text]
    require(write or not changes, "索引が古いので --write を実行 " + ", ".join(map(str, changes)))
    for path in changes:
        require(not is_link(path), f"リンク先への書き込みを拒否 {path}")
        path.write_text(generated[path], encoding="utf-8", newline="\n")
    return len(projects), len(ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="一覧と入口のリンクを更新")
    try:
        count, articles = verify(parser.parse_args().write)
        print(f"検査済み　取り組み {count} 件、記憶記事 {articles} 件")
    except (OSError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))
