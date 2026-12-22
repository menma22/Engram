"""Read-only review candidates for the weekly memory audit."""
from collections import defaultdict
from datetime import date
import json
import re
import unicodedata

from guard import metadata
from registry import ARTICLE_FOLDERS, PROJECTS


def normalize(text):
    return re.sub(r"[\s._\-・]+", "", unicodedata.normalize("NFKC", text).casefold())


def audit():
    matches = defaultdict(list)
    tags = defaultdict(set)
    result = {"old_as_of": [], "few_links": [], "review": []}
    for p in sorted(PROJECTS.rglob("*.[mM][dD]")):
        if not any(folder in p.parts for folder in ARTICLE_FOLDERS):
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
    return result


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
