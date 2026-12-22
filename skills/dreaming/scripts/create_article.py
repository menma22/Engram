import argparse
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

import yaml

from github_target import check_workspace
from registry import (ARTICLE_FOLDERS, ARTICLE_TEMPLATE, LESSONS, LESSON_TEMPLATE,
                      create, project_map, read, require, safe_name)


def main():
    parser = argparse.ArgumentParser(
        description="固定 ID、初回作成日時、所属を付けて記憶記事の下書きを作成する",
        epilog="本文は結論を先に書き、論点に見出しと小見出し、並列の条件に箇条書き、"
               "順序のある手順に番号付きリストを使います。不要な構成例は省いてください。",
    )
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--draft", action="store_true", help="所属を保留し、既存の記憶を読まずに下書きを作る")
    parser.add_argument("--lesson", action="store_true", help="AI教訓のひな形を使う。登録済みなら保存先から自動判別")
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
            if args.draft:
                owner = "<PROJECT>"
                lesson = args.lesson or resolved.parent.name == LESSONS
            else:
                root = next((p for p in resolved.parents if p in owners), None)
                require(root, f"登録済みの knowledge または {LESSONS} 内を指定してください {target}")
                owner, folder = owners[root]
                lesson = folder == LESSONS
                require(not args.lesson or lesson, f"AI教訓の保存先は {LESSONS} です {target}")
                require(not lesson or resolved.parent == root, f"AI教訓は {LESSONS} 直下に置きます {target}")
            if lesson:
                safe_name(target.stem)
            if lesson not in templates:
                template = read(LESSON_TEMPLATE if lesson else ARTICLE_TEMPLATE)
                keys = ['"<PROJECT>"', "<UUID>", "<ISO_DATETIME>"]
                if lesson:
                    keys.append('"<このMarkdown自体の具体的な目的>"')
                require(all(template.count(key) == 1 for key in keys), "ひな形の先頭の項目を確認してください")
                templates[lesson] = template
            pending[key] = (target, owner, lesson)
        for target, owner, lesson in pending.values():
            created_at = datetime.now().astimezone().isoformat(timespec="seconds")
            draft = templates[lesson].replace("<UUID>", str(uuid4())).replace("<ISO_DATETIME>", created_at)
            draft = draft.replace('"<PROJECT>"', json.dumps(owner, ensure_ascii=False))
            if lesson:
                draft = draft.replace('"<このMarkdown自体の具体的な目的>"', json.dumps(target.stem, ensure_ascii=False))
            create(target, draft)
            print(target.as_posix())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
