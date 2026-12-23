"""Engram のプロジェクトと記憶記事で共有する読み書き。"""
from datetime import datetime
import json
from pathlib import Path
import re
import yaml

PROJECTS = Path("projects")
ARCHIVE = Path("archive")
LESSONS = "lessons-for-AI"
IDEAS = Path("ideas")
LIBRARY = Path("library")
PEOPLE = Path("people")
ARTICLE_FOLDERS = ("knowledge", LESSONS, "decisions", "successes")
KINDS = {"ideas": "idea", "decisions": "decision", "successes": "success", LESSONS: "lesson", "people": "person"}
SKILLS = "skills"
SKILL_FOLDERS = (f"{SKILLS}/work", f"{SKILLS}/tools")
FOLDERS = (*ARTICLE_FOLDERS, "原資料", "tasks", SKILLS)
AI_RULES = "このプロジェクト固有のAIへの指示とルール"
HEADINGS = ["目的と範囲", "現状", "決定", "未決事項", AI_RULES]
REFERENCES = Path(__file__).resolve().parents[1] / "references"
ARTICLE_TEMPLATE = REFERENCES / "記憶記事のひな形.md"
LESSON_TEMPLATE = REFERENCES / "AI教訓のひな形.md"
GOAL_HEADINGS = ["成功指標", "目標値", "進捗", "達成条件"]
COLUMNS = ["ID", "タスク", "担当", "重要度", "状態", "期限", "依存", "出典"]
TABLES = {
    "未完了": (["未着手", "進行中", "保留"], []),
    "完了": (["完了"], ["完了日", "結果"]),
    "中止": (["中止"], ["中止日", "中止理由"]),
}
STATES = [state for choices, _ in TABLES.values() for state in choices]
PROJECT_FIELDS = "kind name status summary depends_on related_projects".split()
ARTICLE_FIELDS = ("id title summary type tag people project related_projects created_at as_of "
                  "version human_approved must_read_when").split()
START = "<!-- engram:links -->"
END = "<!-- /engram:links -->"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def create(path, content):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


def safe_name(value):
    require(isinstance(value, str) and value.strip() and value == value.strip()
            and not value.endswith(".") and not re.search(r'[<>:"/\\|?*\x00-\x1f]', value)
            and not re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", value),
            f"使えない名前 {value!r}")


def project_name(name):
    safe_name(name)
    require(name.casefold() not in {f.casefold() for f in FOLDERS}
            and not name.casefold().startswith("goal-"), f"予約名 {name}")


def is_link(path):
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def check_skill_folders(base):
    for child in (SKILLS, *SKILL_FOLDERS):
        folder = base / child
        require(not is_link(folder) and (not folder.exists() or folder.is_dir())
                and not (folder / "project.md").exists()
                and (child != SKILLS or not (folder / "tasks").is_dir()),
                f"スキルの予約場所と既存の取り組み・ファイル・リンクが衝突しています {folder}")


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        require(len(result) == len(node.value), "YAML のキー重複")
        return result


def split_file(path, fields):
    parts = re.split(r"(?m)^---[ \t]*$", read(path), maxsplit=2)
    require(len(parts) == 3 and not parts[0], f"{path} の YAML 区切り")
    data = yaml.load(parts[1], Loader=UniqueLoader)
    require(isinstance(data, dict) and set(data) == set(fields),
            f"{path} の項目は {' / '.join(fields)}")
    return data, parts[2].strip()


def headings(body):
    parts = re.split(r"(?m)^##[ \t]+(.+?)\s*$", body)
    return {key.strip(): value.strip() for key, value in zip(parts[1::2], parts[2::2])}


def archive_info(folder, content=None):
    record = folder / "archive.json"
    if content is None:
        require(not is_link(record), f"保管記録のリンク {record}")
        content = read(record)
    data = json.loads(content)
    require(isinstance(data, dict) and isinstance(data.get("original_path"), str)
            and isinstance(data.get("archived_at"), str), f"保管記録を確認 {record}")
    parts = data["original_path"].split("/")
    require(len(parts) >= 2 and parts[0] == "projects" and parts[-1] == folder.name
            and datetime.fromisoformat(data["archived_at"]).utcoffset() is not None,
            f"元のパスと日時を確認 {record}")
    for part in parts[1:]:
        project_name(part.removeprefix("goal-"))
    return data


def project_map(include_archived=False):
    result = {}
    used = set()

    def visit(base, parent, record=None):
        if parent:
            check_skill_folders(base)
            for name in ("decisions", "successes"):
                folder = base / name
                require(not is_link(folder) and not (folder / "project.md").exists()
                        and (not folder.exists() or folder.is_dir()), f"予約フォルダの衝突 {folder}")
        for folder in sorted(base.iterdir()):
            if folder.name in FOLDERS and parent:
                continue
            require(not is_link(folder), f"リンク先を走査できません {folder}")
            if not folder.is_dir():
                continue
            data, body = split_file(folder / "project.md", PROJECT_FIELDS)
            name, kind = data["name"], data["kind"]
            project_name(name)
            require(kind in ("project", "goal") and
                    folder.name == ("goal-" if kind == "goal" else "") + name,
                    f"{folder} の kind または name")
            require(name.casefold() not in used, f"登録名の重複 {name}")
            used.add(name.casefold())
            entry = dict(data, folder=folder, parent=parent, body=body)
            info = archive_info(folder) if base == ARCHIVE else record
            if info:
                entry["original"] = Path(info["original_path"], *folder.parts[2:])
                entry["archived_at"] = info["archived_at"]
            result[name] = entry
            visit(folder, name, info)

    require(not is_link(PROJECTS), "projects のリンクは使えません")
    if PROJECTS.exists():
        visit(PROJECTS, None)
    if include_archived:
        require(not is_link(ARCHIVE), "archive のリンクは使えません")
        if ARCHIVE.exists():
            visit(ARCHIVE, None)
    return result


def strings(values, field):
    require(isinstance(values, list) and
            all(isinstance(v, str) and v.strip() for v in values) and
            len(set(values)) == len(values), f"{field} は重複のない文字列のリスト")
    return values


def relations(values, field, owner, projects):
    for value in strings(values, field):
        require(value in projects and value != owner, f"{field} の自己参照または未登録名 {value}")


def row(columns):
    return "| " + " | ".join(columns) + " |\n"


def table_header(columns):
    return row(columns) + row(["---"] * len(columns))
