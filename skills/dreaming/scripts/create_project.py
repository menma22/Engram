import argparse
from pathlib import Path
import re

import yaml

from github_target import check_workspace
from registry import (AI_RULES, ARTICLE_FOLDERS, COLUMNS, END, FOLDERS, GOAL_HEADINGS, HEADINGS, LESSONS,
                      PROJECTS, SKILLS, SKILL_FOLDERS, START, STATES, TABLES, create, headings,
                      is_link, project_map, project_name, relations, require, table_header)
from validate import INDEX, verify


def parent_folder(value, projects):
    if value is None:
        return PROJECTS
    if value in projects:
        return projects[value]["folder"]
    path = Path(value)
    for folder in [PROJECTS, *(p["folder"] for p in projects.values())]:
        if path == folder or path == folder.absolute():
            return folder
    raise ValueError(f"未登録の親 {value}")


def prepare_folders(base, children):
    for child in children:
        folder = base / child
        folder.mkdir(exist_ok=True)
        if child not in ("tasks", SKILLS) and not any(folder.iterdir()):
            create(folder / ".gitkeep", "")


def upgrade_existing(projects):
    for p in projects.values():
        base = p["folder"]
        folder = base / LESSONS
        require(not is_link(base / "project.md") and not is_link(folder)
                and (not folder.exists() or folder.is_dir() and not (folder / "tasks").is_dir()),
                f"既存のファイルまたはリンクを確認してください {base}")
    for p in projects.values():
        prepare_folders(p["folder"], (*ARTICLE_FOLDERS, SKILLS, *SKILL_FOLDERS))
        for folder in ARTICLE_FOLDERS:
            for file in (p["folder"] / folder).rglob("*.md"):
                require(not is_link(file) and file.resolve().is_relative_to(p["folder"].resolve()),
                        f"リンクは変更できません {file}")
                raw = file.read_bytes()
                header = raw.split(b"\n---", 1)[0]
                if not re.search(rb"(?m)^people:", header) and re.search(rb"(?m)^project:", header):
                    newline = b"\r\n" if b"\r\n" in header else b"\n"
                    file.write_bytes(re.sub(rb"(?m)^project:", b"people: []" + newline + b"project:", raw, count=1))
        sections = headings(p["body"])
        if sections.get(AI_RULES):
            continue
        path = p["folder"] / "project.md"
        text = path.read_bytes().decode("utf-8")
        newline = "\r\n" if "\r\n" in text else "\n"
        if AI_RULES in sections:
            text = re.sub(rf"(?m)^##[ \t]+{AI_RULES}[ \t]*(?=\r?$)",
                          rf"\g<0>{newline}{newline}未設定", text, count=1)
        else:
            text += newline * (1 if text.endswith("\n") else 2)
            text += f"## {AI_RULES}{newline}{newline}未設定{newline}"
        path.write_bytes(text.encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="名前が一意の取り組みを作成する")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("name", nargs="?")
    action.add_argument("--upgrade-existing", action="store_true",
                        help="既存の取り組みにスキル・AI教訓のフォルダと固有の指示欄を補う")
    parser.add_argument("--kind", choices=("project", "goal"), default="project")
    parser.add_argument("--summary", help="新規作成時に必須")
    parser.add_argument("--parent", help="親の登録名またはフォルダ。最上位は projects/ または省略")
    parser.add_argument("--status", choices=STATES, default="進行中")
    parser.add_argument("--depends-on", action="append", default=[])
    parser.add_argument("--related-project", action="append", default=[])
    args = parser.parse_args()
    try:
        check_workspace(PROJECTS)
        registered = project_map(include_archived=True)
        projects = {n: p for n, p in registered.items() if "original" not in p}
        for target in [INDEX, *(p["folder"] / "AGENTS.md" for p in registered.values())]:
            require(not is_link(target) and (not target.exists() or target.is_file()),
                    f"索引の書き込み先を確認してください {target}")
        if args.upgrade_existing:
            require(registered, "登録された取り組みがありません")
            upgrade_existing(registered)
            print(f"取り組み {len(registered)} 件を確認しました。validate.py --write で入口を更新してください。")
            return
        name = args.name
        project_name(name)
        require(name.casefold() not in {n.casefold() for n in registered}, f"登録済み（保管済みを含む） {name}")
        parent = parent_folder(args.parent, projects)
        require(args.summary and args.summary.strip(), "新規作成には --summary で概要を指定してください")
        relations(args.depends_on, "depends_on", name, projects)
        relations(args.related_project, "related_projects", name, projects)
        goal = args.kind == "goal"
        path = parent / (("goal-" if goal else "") + name)
        meta = dict(kind=args.kind, name=name, status=args.status, summary=args.summary,
                    depends_on=args.depends_on, related_projects=args.related_project)
        content = "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
        content += f"---\n\n# {name}\n"
        for heading in HEADINGS + (GOAL_HEADINGS if goal else []):
            value = {"目的と範囲": args.summary, "現状": args.status}.get(heading, "未設定")
            content += f"\n## {heading}\n\n{value}\n"
        path.mkdir(parents=True, exist_ok=False)
        create(path / "project.md", content)
        create(path / "AGENTS.md", f"# {name}\n\n{START}\n{END}\n")
        prepare_folders(path, (*FOLDERS, *SKILL_FOLDERS))
        for label, (_, extra) in TABLES.items():
            create(path / "tasks" / f"{label}.md",
                   f"# {label}\n\n" + table_header(COLUMNS + extra))
        try:
            verify(write=True)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise ValueError(f"{path} は作成済み。次の問題を解消後に validate.py --write を実行してください。{exc}") from exc
        print(path.as_posix())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
