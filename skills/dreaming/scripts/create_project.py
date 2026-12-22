import argparse

import yaml

from github_target import check_workspace
from registry import (COLUMNS, END, FOLDERS, GOAL_HEADINGS, HEADINGS, PROJECTS,
                      START, STATES, TABLES, create, project_map, project_name,
                      relations, require, table_header)


def main():
    parser = argparse.ArgumentParser(description="名前が一意の取り組みを作成する")
    parser.add_argument("name")
    parser.add_argument("--kind", choices=("project", "goal"), default="project")
    parser.add_argument("--summary", required=True)
    parser.add_argument("--parent")
    parser.add_argument("--status", choices=STATES, default="進行中")
    parser.add_argument("--depends-on", action="append", default=[])
    parser.add_argument("--related-project", action="append", default=[])
    args = parser.parse_args()
    try:
        check_workspace(PROJECTS)
        projects = project_map()
        name = args.name
        project_name(name)
        require(name.casefold() not in {n.casefold() for n in projects}, f"登録済み {name}")
        require(not args.parent or args.parent in projects, f"未登録の親 {args.parent}")
        require(args.summary.strip(), "概要が空です")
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
