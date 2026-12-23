"""Read-only review candidates for the weekly memory audit."""
import argparse
from collections import defaultdict
from datetime import date
import json
import re
import unicodedata

from archive_candidates import INACTIVE_DAYS, archive_candidates
from guard import metadata
from registry import ARTICLE_FOLDERS, IDEAS, LIBRARY, PEOPLE, PROJECTS


def normalize(text):
    return re.sub(r"[\s._\-・]+", "", unicodedata.normalize("NFKC", text).casefold())


def audit(inactive_days=INACTIVE_DAYS):
    matches = defaultdict(list)
    tags = defaultdict(set)
    result = {"old_as_of": [], "few_links": [], "review": []}
    for p in sorted(p for root in (PROJECTS, IDEAS, LIBRARY, PEOPLE) for p in root.rglob("*.[mM][dD]")):
        if "原資料" in p.parts or (PROJECTS in p.parents and not any(f in p.parts for f in ARTICLE_FOLDERS)):
            continue
        name = p.as_posix()
        text = p.read_text(encoding="utf-8-sig")
        try:
            meta = metadata(text)
            matches[normalize(meta["title"])].append(name)
            if meta["as_of"] and (date.today() - date.fromisoformat(str(meta["as_of"]))).days > 180:
                result["old_as_of"].append(name)
            for tag in meta["tag"]:
                tags[normalize(tag)].add(tag)
            if not re.search(r"\]\([^)]*\.md", text):
                result["few_links"].append(name)
        except (ValueError, KeyError, TypeError, IndexError):
            result["review"].append(name)
    result["similar_titles"] = [v for v in matches.values() if len(v) > 1]
    result["similar_tags"] = [sorted(v) for v in tags.values() if len(v) > 1]
    result["archive_candidates"], result["archive_review"] = archive_candidates(inactive_days)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inactive-days", type=int, default=INACTIVE_DAYS,
                        help="アーカイブを提案する無活動日数の目安（既定 %(default)s 日）")
    args = parser.parse_args()
    if args.inactive_days < 1:
        parser.error("--inactive-days は1以上を指定してください")
    print(json.dumps(audit(args.inactive_days), ensure_ascii=False, indent=2))
