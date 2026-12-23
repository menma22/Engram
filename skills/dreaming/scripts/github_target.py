"""Check the local Git destination against the signed-in GitHub account."""

import json
from pathlib import Path
import re

from guard import call, git, read


def config(root: Path) -> dict:
    path = root / ".git/engram/config.json"
    if not path.exists():
        return {}
    data = read(path)
    if not isinstance(data, dict):
        raise ValueError(".git/engram/config.json を確認してください")
    return data


def origin(root: Path, repo: str) -> str:
    fetch = git(root, "remote", "get-url", "--all", "origin")
    push = git(root, "remote", "get-url", "--push", "--all", "origin")
    for url in (fetch, push):
        if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:)" + re.escape(repo)
                            + r"(?:\.git)?", url, re.I | re.ASCII):
            raise ValueError("origin の取得先と送信先は指定した GitHub リポジトリ各1件に限ります")
    return fetch


def check_workspace(path: Path):
    for root in (path.resolve(), *path.resolve().parents):
        if not (root / ".git").exists():
            continue
        if not (root / "setup_engram.py").is_file():
            return
        owner = root
        if (root.name == "work" and root.parent.name in ("dream", "weekly", "timeline", "curate")
                and root.parent.parent.name == "engram" and root.parents[2].name == ".git"):
            owner = root.parents[3]
        expected = config(owner).get("repository")
        if not isinstance(expected, str) or not expected:
            raise ValueError("公開フォークには書き込めません。設定済みの非公開フォルダを開いてください")
        origin(root, expected)
        return


def target(root: Path, expected: str | None = None) -> tuple[str, str]:
    configured = config(root).get("repository")
    repo = expected if expected is not None else configured
    if (not isinstance(repo, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo)
            or repo.split("/")[1] in {".", ".."}):
        raise ValueError(".git/engram/config.json の repository に owner/name が必要です")
    if configured is not None and str(configured).lower() != repo.lower():
        raise ValueError("設定済みの repository と一致しません")
    url = origin(root, repo)
    login = call(root, "gh", "api", "--hostname", "github.com", "user", "--jq", ".login")
    if login.lower() != repo.split("/")[0].lower():
        raise ValueError("GitHub CLI のログイン本人が所有するリポジトリを指定してください")
    info = json.loads(call(root, "gh", "api", "--hostname", "github.com", "repos/" + repo))
    owner = info["owner"]
    if (info["private"] is not True or info["fork"] is not False
            or owner["type"] != "User" or owner["login"].lower() != login.lower()
            or info["full_name"].lower() != repo.lower() or info["default_branch"] != "main"):
        raise ValueError("本人所有で fork ではない非公開リポジトリと既定ブランチ main を確認してください")
    return url, repo
