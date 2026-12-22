import argparse
import re

import yaml

from github_target import check_workspace
from registry import (AI_RULES, COLUMNS, END, FOLDERS, GOAL_HEADINGS, HEADINGS, LESSONS,
                      PROJECTS, START, STATES, TABLES, create, headings, project_map, project_name,
                      relations, require, table_header)


def upgrade_existing(projects):
    for p in projects.values():
        base = p["folder"]
        folder = base / LESSONS
        require(not (base / "project.md").is_symlink() and not folder.is_symlink()
                and (not folder.exists() or folder.is_dir() and not (folder / "tasks").is_dir()),
                f"既存のファイルまたはリンクを確認してください {base}")
    for p in projects.values():
        folder = p["folder"] / LESSONS
        folder.mkdir(exist_ok=True)
        if not any(folder.iterdir()):
            create(folder / ".gitkeep", "")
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
                        help="既存の取り組みにAI教訓のフォルダと固有の指示欄を補う")
    parser.add_argument("--kind", choices=("project", "goal"), default="project")
    parser.add_argument("--summary", help="新規作成時に必須")
    parser.add_argument("--parent")
    parser.add_argument("--status", choices=STATES, default="進行中")
    parser.add_argument("--depends-on", action="append", default=[])
    parser.add_argument("--related-project", action="append", default=[])
    args = parser.parse_args()
    try:
        check_workspace(PROJECTS)
        projects = project_map()
        if args.upgrade_existing:
            require(projects, "登録された取り組みがありません")
            upgrade_existing(projects)
            print(f"取り組み {len(projects)} 件を確認しました。validate.py --write で入口を更新してください。")
            return
        name = args.name
        project_name(name)
        require(name.casefold() not in {n.casefold() for n in projects}, f"登録済み {name}")
        require(not args.parent or args.parent in projects, f"未登録の親 {args.parent}")
        require(args.summary and args.summary.strip(), "新規作成には --summary で概要を指定してください")
        relations(args.depends_on, "depends_on", name, projects)
        relations(args.related_project, "related_projects", name, projects)
        parent = projects[args.parent]["folder"] if args.parent else PROJECTS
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
        for child in FOLDERS:
            (path / child).mkdir()
            if child != "tasks":
                create(path / child / ".gitkeep", "")
        for label, (_, extra) in TABLES.items():
            create(path / "tasks" / f"{label}.md",
                   f"# {label}\n\n" + table_header(COLUMNS + extra))
        print(path.as_posix())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
