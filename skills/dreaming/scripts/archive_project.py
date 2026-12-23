"""保管する案件・目標と子孫を確認し、承認された一式を移動する。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import yaml

from archive_links import link_updates
from github_target import check_workspace, config
from guard import git
from registry import ARCHIVE, is_link, project_map, require
from validate import INDEX, LIBRARY_INDEX, PEOPLE_INDEX, verify


def move(source, destination, changes, entries):
    record = destination / "archive.json"
    backups = {path: path.read_bytes() for path in set(changes) | entries}
    metadata = {"original_path": source.relative_to(Path.cwd()).as_posix(),
                "archived_at": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")}
    destination.parent.mkdir(exist_ok=True)
    source.rename(destination)
    created = False
    try:
        with record.open("x", encoding="utf-8", newline="\n") as output:
            created = True
            output.write(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
        for path, contents in changes.items():
            target = destination / path.relative_to(source) if path.is_relative_to(source) else path
            target.write_bytes(contents)
        verify(write=True)
        verify()
    except BaseException:
        if created:
            record.unlink()
        destination.rename(source)
        for path, contents in backups.items():
            if path.read_bytes() != contents:
                path.write_bytes(contents)
        raise


def archive(name, approvals=()):
    root = Path.cwd()
    verify()
    projects = project_map(include_archived=True)
    require(name in projects and "original" not in projects[name], f"現役の登録名を指定してください {name}")
    folder = projects[name]["folder"]
    source = root / folder
    destination = root / ARCHIVE / folder.name
    names = [n for n, p in projects.items() if p["folder"].is_relative_to(folder)]
    require(not (destination.exists() or is_link(destination)), f"保管先が既に存在します {destination}")
    require(not (source / "archive.json").exists(), f"保管記録と衝突します {folder}")
    for item in source.rglob("*"):
        require(not is_link(item) and item.name != ".git", f"リンクまたは別のリポジトリがあります {item}")
    changes = link_updates(root, source, destination)
    plan = dict(original_path=folder.as_posix(), destination=destination.relative_to(root).as_posix(),
                projects=names, links=sorted(p.relative_to(root).as_posix() for p in changes),
                moved=False)
    if approvals:
        require(sorted(approvals) == sorted(names), f"本人が承認した対象と子孫全件を照合してください {names}")
        entries = {root / INDEX} | {root / p["folder"] / "AGENTS.md" for p in projects.values()}
        entries.update(root / p for p in (LIBRARY_INDEX, PEOPLE_INDEX) if p.exists())
        require(not any(is_link(path) for path in entries), "索引のリンク先には書き込めません")
        move(source, destination, changes, entries)
        plan["moved"] = True
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="登録名。指定だけならプレビュー")
    parser.add_argument("--approve", action="append", default=[], help="本人承認済みの登録名。子孫の分も繰り返す")
    args = parser.parse_args()
    try:
        if args.approve:
            root = Path.cwd()
            require((root / "setup_engram.py").is_file() and config(root).get("repository"),
                    "設定済みの非公開リポジトリで実行してください")
            check_workspace(root)
            require(git(root, "branch", "--show-current") not in ("", "main")
                    and not git(root, "status", "--porcelain"), "変更のない作業ブランチを使ってください")
            require(not git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--",
                            "projects", "archive"), "Git管理外のファイルを確認してください")
        print(json.dumps(archive(args.name, args.approve), ensure_ascii=False, indent=2))
    except (OSError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
