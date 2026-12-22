import argparse
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

import yaml

from github_target import check_workspace
from registry import create, project_map, read, require, safe_name


def main():
    parser = argparse.ArgumentParser(
        description="固定 ID、初回作成日時、所属を付けて記憶記事の下書きを作成する",
        epilog="本文は結論を先に書き、論点に見出しと小見出し、並列の条件に箇条書き、"
               "順序のある手順に番号付きリストを使います。不要な構成例は省いてください。",
    )
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--draft", action="store_true", help="所属を保留し、既存の記憶を読まずに下書きを作る")
    args = parser.parse_args()
    paths = args.paths
    try:
        template = read(Path(__file__).resolve().parents[1] / "references" / "記憶記事のひな形.md")
        require(all(template.count(key) == 1 for key in ('"<PROJECT>"', "<UUID>", "<ISO_DATETIME>")),
                "ひな形の ID、所属、作成日時を確認してください")
        owners = {} if args.draft else {p["folder"].resolve() / "knowledge": name for name, p in project_map().items()}
        pending = {}
        for target in paths:
            safe_name(target.name)
            require(target.suffix.lower() == ".md" and target.parent.is_dir(),
                    f"既存のフォルダと .md のファイル名が必要です {target}")
            require(not target.exists() and not target.is_symlink(), f"既存ファイルです {target}")
            resolved = target.resolve()
            check_workspace(resolved.parent)
            key = resolved.as_posix().casefold()
            require(key not in pending, f"保存先の重複 {target}")
            owner = "<PROJECT>" if args.draft else next((owners[p] for p in resolved.parents if p in owners), None)
            require(owner, f"登録済みの knowledge 内を指定してください {target}")
            pending[key] = (target, owner)
        for target, owner in pending.values():
            created_at = datetime.now().astimezone().isoformat(timespec="seconds")
            draft = template.replace("<UUID>", str(uuid4())).replace("<ISO_DATETIME>", created_at)
            create(target, draft.replace('"<PROJECT>"', json.dumps(owner, ensure_ascii=False)))
            print(target.as_posix())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
