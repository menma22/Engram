import argparse
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

import yaml

from github_target import check_workspace
from registry import (ARTICLE_FOLDERS, ARTICLE_TEMPLATE, LESSONS, LESSON_TEMPLATE,
                      IDEAS, KINDS, LIBRARY, PEOPLE, REFERENCES, create, project_map, read, require, safe_name)


def main():
    parser = argparse.ArgumentParser(
        description="固定 ID、初回作成日時、所属を付けて記憶記事の下書きを作成する",
        epilog="本文は結論を先に書き、論点に見出しと小見出し、並列の条件に箇条書き、"
               "順序のある手順に番号付きリストを使います。不要な構成例は省いてください。",
    )
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--draft", action="store_true", help="所属を保留し、既存の記憶を読まずに下書きを作る")
    parser.add_argument("--lesson", action="store_true", help="AI教訓のひな形を使う。登録済みなら保存先から自動判別")
    parser.add_argument("--type", choices=["decision", "success", "question", "person", "plan", "fact", "idea"])
    args = parser.parse_args()
    paths = args.paths
    try:
        owners = {} if args.draft else {
            p["folder"].resolve() / folder: (name, folder)
            for name, p in project_map().items() for folder in ARTICLE_FOLDERS
        }
        pending = {}
        templates = {}
        for target in paths:
            safe_name(target.name)
            require(target.suffix.lower() == ".md" and target.parent.is_dir(),
                    f"既存のフォルダと .md のファイル名が必要です {target}")
            require(not target.exists() and not target.is_symlink(), f"既存ファイルです {target}")
            resolved = target.resolve()
            check_workspace(resolved.parent)
            key = resolved.as_posix().casefold()
            require(key not in pending, f"保存先の重複 {target}")
            require(not resolved.is_relative_to(Path("archive").resolve()), "保管済みです")
            if args.draft:
                owner = "<PROJECT>"
                folder = LESSONS if args.lesson else resolved.parent.name
            elif resolved.parent == IDEAS.absolute():
                owner, folder = None, "ideas"
            elif resolved.parent == PEOPLE.absolute():
                owner, folder = None, "people"
            elif resolved.is_relative_to(LIBRARY.absolute()):
                parts = resolved.relative_to(LIBRARY.absolute()).parts
                require(len(parts) >= 2 and "原資料" not in parts, "library の分野フォルダを指定してください")
                owner, folder = None, "library"
            else:
                root = next((p for p in resolved.parents if p in owners), None)
                require(root, f"登録済みの記事フォルダを指定してください {target}")
                owner, folder = owners[root]
                require(folder not in KINDS or resolved.parent == root, f"{folder} 直下に置きます {target}")
            kind = KINDS.get(folder, args.type or ("fact" if folder == "library" else None))
            require(not args.lesson or kind == "lesson", f"AI教訓の保存先は {LESSONS} です {target}")
            require(not args.type or kind == args.type, f"種類と保存先が一致しません {target}")
            require(args.draft or kind != "person" or folder == "people", "人物は people 直下です")
            require(args.draft or kind != "idea" or folder == "ideas", "アイデアは ideas 直下です")
            if kind == "lesson":
                safe_name(target.stem)
            if kind not in templates:
                files = {"idea": REFERENCES / "アイデアのひな形.md", "lesson": LESSON_TEMPLATE, "decision": REFERENCES / "意思決定のひな形.md",
                         "success": REFERENCES / "成功経験のひな形.md", "person": REFERENCES / "人物のひな形.md",
                         "question": REFERENCES / "問いのひな形.md"}
                template = read(files.get(kind, ARTICLE_TEMPLATE))
                if kind in ("plan", "fact"):
                    template = template.replace("type: decision", "type: " + kind)
                keys = ['"<PROJECT>"', "<UUID>", "<ISO_DATETIME>"]
                if kind in ("person", "lesson"):
                    keys.append('"<このMarkdown自体の具体的な目的>"')
                require(all(template.count(key) == 1 for key in keys), "ひな形の先頭の項目を確認してください")
                templates[kind] = template
            pending[key] = (target, owner, kind)
        for target, owner, kind in pending.values():
            created_at = datetime.now().astimezone().isoformat(timespec="seconds")
            draft = templates[kind].replace("<UUID>", str(uuid4())).replace("<ISO_DATETIME>", created_at)
            draft = draft.replace('"<PROJECT>"', json.dumps(owner, ensure_ascii=False))
            if kind in ("person", "lesson"):
                draft = draft.replace('"<このMarkdown自体の具体的な目的>"', json.dumps(target.stem, ensure_ascii=False))
            if kind == "person":
                draft = draft.replace("people: []", "people: " + json.dumps([target.stem], ensure_ascii=False))
            create(target, draft)
            print(target.as_posix())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
