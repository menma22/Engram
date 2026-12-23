"""正午の整理用に、前回以降の発言と統合済みの記憶を同じ範囲で両担当へ渡す。"""

from datetime import timedelta
from pathlib import Path

import collect_sessions as sessions
from github_target import config
from guard import git, inside, read, snapshot, write

ROLES = ("decisions", "successes")


def position(job, repo, now):
    last = job / "last.json"
    if not last.exists():
        initial = (now - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
        write(last, dict(repo=repo.lower(), initial=initial.isoformat(), since=initial.isoformat()))
    state = read(last)
    if state["repo"] != repo.lower():
        raise ValueError("正午の整理を開始したリポジトリと異なります")
    return state


def memories(work, state, base):
    paths = ("--", "projects", "timeline", "profiles", "ideas", "library", "people")
    previous = state.get("base")
    if previous:
        git(work, "merge-base", "--is-ancestor", previous, base)
    else:
        cutoff = sessions.instant(state["initial"]) - timedelta(seconds=1)
        previous = git(work, "rev-list", "--first-parent", "-1", "--before=" + cutoff.isoformat(), base)

    def changed(start, end):
        if start:
            names = git(work, "diff", "--name-only", "--no-renames", "-z", start, end, *paths)
        else:
            names = git(work, "ls-tree", "-r", "--name-only", "-z", end, *paths)
        return set(names.split("\0"))

    merged = state.get("merged")
    if merged and merged != previous:
        # 前回の整理自体は除き、その作業中に別の処理が main に入れた記憶を拾う。
        git(work, "merge-base", "--is-ancestor", merged, base)
        names = changed(previous, merged + "^1") | changed(merged, base)
    else:
        names = changed(previous, base)
    return sorted(name for name in names if name.lower().endswith(".md")
                  and not (name.startswith("projects/") and ("skills" in Path(name).parts[2:]
                           or (Path(name).name == "AGENTS.md" and (work / name).with_name("project.md").is_file())))
                  and name not in {"timeline/README.md", "profiles/README.md"}
                  and inside(work, name).is_file())


def collect(job, work, inputs, state, now, info, review):
    window = sessions.Window(sessions.instant(state["initial"]), sessions.instant(state["since"]), now)
    if now < window.since:
        raise ValueError("前回の整理より現在時刻が前です")
    roots = list(sessions.roots(None))
    if not roots:
        raise ValueError("正午の整理に使う会話の収集元を確認してください")
    for source, profile in config(sessions.ROOT).get("profiles", {}).items():
        folder = Path(profile) / ("sessions" if source == "codex" else "projects")
        if not folder.is_dir():
            raise ValueError(f"会話の収集元が見つかりません {folder}")
    args = sessions.parse(["collect", "--state", str(job / "state"), "--out", str(inputs)])
    args.root = [f"{source}={folder}" for source, folder in roots]
    sessions.collect(args, window=window)
    manifest = read(inputs / "manifest.json")
    if manifest["errors"] or manifest["has_more"]:
        raise ValueError(f"会話の取得が未完了です。収集元を確認して再開してください {inputs / 'manifest.json'}")
    files = memories(work, state, info["base"])
    manifest.update(memories=files, from_jst=state["since"], until_jst=now.isoformat())
    write(inputs / "manifest.json", manifest)
    info.update(from_jst=state["since"], until_jst=now.isoformat(), memory_count=len(files),
                truncated=manifest["truncated"], checksum=sessions.digest(snapshot(inputs)))
    for role in ROLES:
        review[role] = dict(agent="", result="", sessions={s["file"]: "" for s in manifest["sessions"]},
                            memories={name: "" for name in files})


def check_inputs(info, inputs):
    if sessions.digest(snapshot(inputs)) != info["checksum"]:
        raise ValueError("整理対象の入力に変更または欠落があります")


def verify(info, inputs, review):
    check_inputs(info, inputs)
    manifest = read(inputs / "manifest.json")
    agents = {review["reviewer"].strip()}
    required = dict(sessions={s["file"] for s in manifest["sessions"]}, memories=set(manifest["memories"]))
    for role in ROLES:
        record = review.get(role)
        if not isinstance(record, dict) or any(not isinstance(record.get(key), dict)
                                               or set(record[key]) != names for key, names in required.items()):
            raise ValueError(f"{role} の全入力の確認記録が必要です")
        values = [record.get("agent"), record.get("result"), *record["sessions"].values(),
                  *record["memories"].values()]
        if not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f"{role} の担当と全入力の確認記録が必要です")
        agents.add(record["agent"].strip())
    if len(agents) != 3:
        raise ValueError("意思決定・成功経験・検証は別の担当が必要です")


def acknowledge(job, inputs, info):
    check_inputs(info, inputs)
    state = read(job / "last.json")
    args = sessions.parse(["commit", "--state", str(job / "state"), "--out", str(inputs)])
    sessions.commit(args)
    state.update(since=info["until_jst"], base=info["base"], merged=info["merged"])
    write(job / "last.json", state)
