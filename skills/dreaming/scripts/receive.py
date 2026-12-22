"""Copy new material into a project inbox without overwriting anything."""
import argparse
from pathlib import Path
import shutil

from github_target import check_workspace
from guard import digest, inside


def receive(root, project, files):
    if not project.strip() or project in {".", ".."} or any(c in project for c in '/\\:*?"<>|'):
        raise ValueError("案件名は1フォルダ分の名前にしてください")
    check_workspace(root)
    dest = inside(root, project)
    targets = [dest / p.name for p in files]
    if len(set(targets)) != len(files):
        raise ValueError("保存名が重複しています")
    for path, target in zip(files, targets):
        if not path.is_file() or path.is_symlink() or target.exists() or target.is_symlink():
            raise ValueError(f"コピー元または保存先を確認してください {path}")
    dest.mkdir(exist_ok=True)
    for path, target in zip(files, targets):
        with path.open("rb") as inp, target.open("xb") as out:
            shutil.copyfileobj(inp, out)
        if digest(path) != digest(target):
            raise ValueError(f"コピーを確認してください {target}")
        print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        receive(Path(__file__).resolve().parents[3] / "inbox", args.project, args.files)
    except (OSError, ValueError) as error:
        parser.error(str(error))
