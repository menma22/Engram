"""週次整理で本人に確認する案件と目標を、現役の登録だけから抽出する。"""
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

from guard import git
from registry import PROJECTS, STATES, project_map, require, strings
from validate import LINK, check_tasks

INACTIVE_DAYS = 90


def activity(projects, review):
    owners = {p["folder"]: name for name, p in projects.items()}

    def affected(path):
        if path.name == ".gitkeep" or (path.name == "AGENTS.md" and path.parent in owners):
            return
        for parent in path.parents:
            if parent in owners:
                yield owners[parent]

    try:
        if not Path(".git").exists() or git(".", "rev-parse", "--is-shallow-repository") != "false":
            raise ValueError
        log = git(".", "log", "--first-parent", "--format=@%cs", "-z", "--name-only",
                  "--no-renames", "--", str(PROJECTS))
        changes = git(".", "--no-optional-locks", "status", "--porcelain", "-z",
                      "--untracked-files=all", "--no-renames", "--", str(PROJECTS))
    except (OSError, ValueError):
        review.append("Git の履歴を十分に取得できず、長期無活動の判定を省略")
        return {}

    latest = {}
    for item in log.split("\0"):
        if item.startswith("@"):
            day = date.fromisoformat(item[1:])
        elif item:
            for owner in affected(Path(item.lstrip("\n"))):
                latest.setdefault(owner, day)
    dirty = {name for change in changes.split("\0") if change
             for name in affected(Path(change.split(" ", 1)[1].lstrip()))}
    for name in projects:
        if name in dirty:
            review.append(f"{name} は未コミットの変更があり、最終活動日は未確認")
            latest.pop(name, None)
        elif name not in latest:
            review.append(f"{name} の実質的な更新履歴がなく、最終活動日は不明")
    return latest


def archive_candidates(inactive_days=INACTIVE_DAYS, *, today=None):
    require(inactive_days >= 1, "無活動日数は1以上を指定してください")
    today = today or date.today()
    try:
        projects = project_map()
        for name, project in projects.items():
            require(project["status"] in STATES, f"{name} の status")
            strings(project["depends_on"], f"{name} の depends_on")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        return [], [f"現役の登録を確認できず、候補の抽出を省略。{exc}"]
    if not projects:
        return [], []
    review = []
    latest = activity(projects, review)
    descendants = defaultdict(list)
    dependents = defaultdict(set)
    reasons = defaultdict(list)
    concerns = defaultdict(list)
    task_dirs = {(p["folder"] / "tasks").resolve(): name for name, p in projects.items()}
    for name, project in projects.items():
        parent = project["parent"]
        while parent:
            descendants[parent].append(name)
            parent = projects[parent]["parent"]
        for target in project["depends_on"]:
            dependents[target].add(name)
        status = project["status"]
        if status in ("完了", "中止"):
            reasons[name].append(f"project.md の状態が{status}")
        elif status == "保留":
            concerns[name].append("保留中。再開条件を確認")
        try:
            tasks = check_tasks(project["folder"])
        except (ValueError, OSError) as exc:
            review.append(f"{name} のタスクを確認できません。{exc}")
            concerns[name].append("タスク表を要確認")
            continue
        pending, done, stopped = tasks["未完了"], tasks["完了"], tasks["中止"]
        if pending:
            held = sum(task["状態"] == "保留" for task in pending)
            concerns[name].append(f"未完了タスク {len(pending)} 件（うち保留 {held} 件）")
        elif done or stopped:
            end = max(t.get("完了日") or t["中止日"] for t in done + stopped)
            reasons[name].append(f"登録タスクが全件終了（完了 {len(done)} 件、中止 {len(stopped)} 件、最終 {end}）")
            if status not in ("完了", "中止") and latest.get(name, date.min) > date.fromisoformat(end):
                concerns[name].append("全件終了後にも更新あり。活動が続いていれば提案から除外")
        for task in pending:
            for link in LINK.findall(task["依存"]):
                ref = urlsplit(link.strip("<>"))
                if ref.scheme or ref.netloc or not ref.path:
                    continue
                target = task_dirs.get((project["folder"] / "tasks" / unquote(ref.path)).resolve().parent)
                if target and target != name:
                    dependents[target].add(name)

    candidates = []
    for name, project in projects.items():
        last = latest.get(name)
        if last and (today - last).days >= inactive_days:
            reasons[name].append(f"Git の最終更新から {(today - last).days} 日経過（子孫を含み、案件の AGENTS.md と .gitkeep を除く）")
        if not reasons[name]:
            continue
        issues = list(concerns[name])
        if descendants[name]:
            issues.append("現役の子孫は" + "、".join(descendants[name]))
        for member in [name, *descendants[name]]:
            if member != name:
                issues.extend(f"「{member}」は{note}" for note in concerns[member])
            if dependents[member]:
                issues.append(f"「{member}」への依存元は" + "、".join(sorted(dependents[member])))
        candidates.append(dict(name=name, kind=project["kind"], status=project["status"],
                               path=(project["folder"] / "project.md").as_posix(),
                               last_activity=last.isoformat() if last else None,
                               reasons=reasons[name], concerns=issues))
    return candidates, review
