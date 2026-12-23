"""Keep the evaluation key separate from questions and score a fixed revision."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from uuid import uuid4

from github_target import check_workspace
from guard import SECRET, digest, git, inside, read, write
from registry import require

ROOT = Path(__file__).resolve().parents[3]
KINDS = ("decision", "update", "handoff", "lesson", "unknown")
JST = timezone(timedelta(hours=9))


def revision(root):
    check_workspace(root)
    require(git(root, "branch", "--show-current") == "main" and not git(root, "status", "--porcelain"),
            "統合済みの変更のない main を使ってください")
    return git(root, "rev-parse", "HEAD")


def score(cases, results, files):
    require(isinstance(cases, dict) and set(cases) == set(KINDS), "5項目をすべて指定してください")
    require(isinstance(results, dict) and results.keys() == cases.keys(), "採点対象が一致しません")
    counts = Counter()
    for kind, case in cases.items():
        answer = results[kind]
        require(isinstance(case, dict) and isinstance(answer, dict), kind)
        if "skip" in case:
            require(set(case) == {"skip"} and isinstance(case["skip"], str) and case["skip"].strip()
                    and answer == {"status": "skip"}, f"未評価の理由が必要です {kind}")
            counts["skip"] += 1
            continue
        require(all(isinstance(case.get(k), str) and case[k].strip() for k in ("question", "expected")),
                f"設問・期待結果を確認 {kind}")
        refs = case.get("sources")
        require(isinstance(refs, list) and refs and all(p in files for p in refs), f"出典を確認 {kind}")
        state = answer.get("status")
        require(state in ("pass", "miss", "skip") and isinstance(answer.get("reason"), str)
                and answer["reason"].strip(), f"判定と理由を確認 {kind}")
        if state != "skip":
            require(isinstance(answer.get("answer"), str) and answer["answer"].strip(), f"回答がありません {kind}")
        if state == "pass":
            evidence = answer.get("sources")
            require(isinstance(evidence, list) and evidence and all(p in files for p in evidence),
                    f"回答の根拠がありません {kind}")
        counts[state] += 1
    return {"passed": counts["pass"], "missed": counts["miss"], "skipped": counts["skip"],
            "evaluated": counts["pass"] + counts["miss"], "total": len(KINDS)}


def execute(action, run=None, root=ROOT):
    commit = revision(root)
    home = inside(root / ".git", "engram/recall")
    if action == "begin":
        require(run is None, "begin にIDは不要です")
        run = datetime.now(JST).strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
        folder = home / run
        folder.mkdir(parents=True)
        write(folder / "revision.json", {"commit": commit})
        write(folder / "cases.json", {k: {"question": "", "expected": "", "sources": []} for k in KINDS})
        return {"run": run, "commit": commit, "folder": str(folder)}
    require(run and re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{8}", run), "実行IDを確認してください")
    folder = inside(home, run)
    require(read(folder / "revision.json")["commit"] == commit, "実行中に main が更新されました。新しく評価してください")
    path = folder / "cases.json"
    key = folder / "key.json"
    report = folder / "report.json"
    cases = read(path)
    require(not SECRET.search(json.dumps(cases, ensure_ascii=False)), "設問に秘密情報の疑いがあります")
    files = {p for p in git(root, "ls-files", "-z", "--", "projects", "ideas", "library", "people", "archive", "timeline", "profiles").split("\0")
             if p.endswith(".md") and not (root / p).is_symlink() and (root / p).is_file()}
    if action == "seal":
        require(not key.exists(), "設問は確定済みです")
        template = {k: {"status": "skip"} if "skip" in v else {"status": "skip", "reason": "未採点"}
                    for k, v in cases.items()}
        score(cases, template, files)
        questions = [v["question"] for v in cases.values() if "question" in v]
        require(len(set(questions)) == len(questions), "同じ設問を複数の項目に使わないでください")
        write(folder / "results.json", {k: {"status": ""} if "reason" in v else v for k, v in template.items()})
        write(key, {"digest": digest(path)})
        return questions
    require(not report.exists(), "この評価は集計済みです")
    require(read(key)["digest"] == digest(path), "確定後に設問・正解が変わりました")
    results = read(folder / "results.json")
    require(not SECRET.search(json.dumps(results, ensure_ascii=False)), "回答に秘密情報の疑いがあります")
    record = {"commit": commit, "run": run, **score(cases, results, files),
              "outcomes": {k: v["status"] for k, v in results.items()}}
    write(report, record)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("begin", "seal", "finish"))
    parser.add_argument("run", nargs="?")
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args.action, args.run), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
