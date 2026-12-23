import contextlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

from test_projects import ROOT, run
from archive_project import archive
import create_article
import create_project
from registry import ARTICLE_FIELDS, read, split_file
from validate import verify


def complete(path, **fields):
    meta, _ = split_file(path, ARTICLE_FIELDS)
    meta.update(title=path.stem, summary="架空の試験記録", tag=["Engram"])
    meta.update(fields)
    header = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    path.write_text("---\n" + header + """---

試験で記録の保存を確認した。

## 出典・根拠

保存した記録を開いて照合した。

## 原本出典

- サービス=試験 / セッション=1 / メッセージ・時刻=1 / 所在=試験 / 発言者=AI / 裏づける内容=保存結果
""", encoding="utf-8")


def search(*args):
    script = ROOT / "skills/dreaming/scripts/search.py"
    output = subprocess.check_output([sys.executable, "-B", "-X", "utf8", script, *args], encoding="utf-8")
    return json.loads(output)["hits"]


class MemoryRoutingTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        for name in ("type-list.md", "tag-list.md"):
            shutil.copy(ROOT / name, name)
        self.person = Path("people/架空の担当者.md")
        self.fact = Path("library/分野/小分類/保存結果.md")
        self.person.parent.mkdir()
        self.fact.parent.mkdir(parents=True)
        run(create_project, "試験", "--summary", "記録を確認する")
        self.base = Path("projects/試験")
        self.note = self.base / "knowledge/記録.md"

    def test_ideas_without_a_project_and_with_links(self):
        idea = Path("ideas/仮の着想.md")
        idea.parent.mkdir()
        run(create_article, idea)
        data, body = split_file(idea, ARTICLE_FIELDS)
        self.assertEqual((data["type"], data["project"], data["related_projects"]), ("idea", None, []))
        self.assertIn("## 発想のきっかけ", body)
        complete(idea)
        self.assertEqual(verify(write=True), (1, 1))
        self.assertEqual([hit["path"] for hit in search("--type", "idea")], [idea.as_posix()])
        self.assertEqual(search("--project", "試験", "--type", "idea"), [])
        run(create_article, self.person)
        complete(self.person)
        complete(idea, related_projects=["試験"], people=[self.person.stem])
        self.assertEqual(verify(write=True), (1, 2))
        self.assertIn("../../ideas/仮の着想.md", read(self.base / "AGENTS.md"))
        self.assertIn(idea.as_posix(), read(Path("people-list.md")))
        hits = search("--project", "試験", "--type", "idea", "--person", self.person.stem)
        self.assertEqual([h["path"] for h in hits], [idea.as_posix()])
        for invalid in (dict(project="試験"), dict(type="fact"), dict(related_projects=["未登録"])):
            complete(idea, project=None, type="idea", related_projects=[])
            complete(idea, **invalid)
            with self.assertRaises(ValueError):
                verify(write=True)

    def test_count_and_json_through_non_utf8_pipe(self):
        other = self.note.with_name("追加.md")
        run(create_article, "--type", "fact", self.note, other)
        complete(self.note)
        complete(other)
        cmd = [sys.executable, "-B", "-X", "utf8", ROOT / "skills/dreaming/scripts/search.py",
               "--project", "試験", "--type", "fact", "--limit", "1"]
        self.assertEqual(subprocess.check_output([*cmd, "--count"]).strip(), b"2")
        self.assertEqual(subprocess.check_output([*cmd, "--count", "--tag", "不一致"]).strip(), b"0")
        raw = subprocess.check_output([*cmd, "--ascii"])
        self.assertTrue(raw.isascii())
        result = json.loads(raw.decode("cp932"))
        self.assertEqual(len(result["hits"]), 1)
        self.assertIn(result["hits"][0]["path"], [self.note.as_posix(), other.as_posix()])

    def test_person_and_library_indexes_and_search(self):
        run(create_article, self.person, self.fact)
        person, body = split_file(self.person, ARTICLE_FIELDS)
        self.assertEqual((person["type"], person["project"], person["people"], person["title"]),
                         ("person", None, [self.person.stem], self.person.stem))
        self.assertIn("## 識別に必要な情報と別名", body)
        fact, _ = split_file(self.fact, ARTICLE_FIELDS)
        self.assertEqual((fact["type"], fact["project"], fact["people"]), ("fact", None, []))
        complete(self.person, related_projects=["試験"])
        complete(self.fact, related_projects=["試験"], people=[self.person.stem], tag=["Markdown"])
        run(create_article, "--type", "fact", self.note)
        complete(self.note, people=[self.person.stem])
        self.assertEqual(verify(write=True), (1, 3))
        self.assertEqual(verify(), (1, 3))
        people = read(Path("people-list.md"))
        for path in (self.person, self.fact, self.note):
            self.assertEqual(people.count(f"({path.as_posix()})"), 1)
        library = read(Path("library-list.md"))
        self.assertIn("## 分野 → 小分類", library)
        self.assertIn(f"({self.fact.as_posix()})", library)
        entry = read(self.base / "AGENTS.md")
        for path in (self.person, self.fact):
            self.assertIn(f"(../../{path.as_posix()})", entry)
        self.assertCountEqual([h["path"] for h in search("--person", self.person.stem)],
                              [self.person.as_posix(), self.fact.as_posix(), self.note.as_posix()])
        hits = search("--project", "試験", "--type", "fact", "--tag", "Markdown", "--person", self.person.stem)
        self.assertEqual([(h["path"], h["project"]) for h in hits], [(self.fact.as_posix(), None)])
        self.assertEqual(search("--project", "未登録", "--type", "fact"), [])
        self.assertEqual(search("--person", "未登録"), [])
        self.assertEqual([h["path"] for h in search("--type", "person")], [self.person.as_posix()])

    def test_archived_article_requires_explicit_search(self):
        run(create_article, self.person)
        complete(self.person)
        run(create_article, "--type", "fact", self.note)
        complete(self.note, people=[self.person.stem])
        verify(write=True)
        self.assertEqual([h["path"] for h in search("--type", "fact")], [self.note.as_posix()])
        archive("試験", ["試験"])
        self.assertEqual(search("--type", "fact"), [])
        hits = search("--archive", "--person", self.person.stem, "--type", "fact")
        archived = "archive/試験/knowledge/記録.md"
        self.assertEqual([(h["path"], h["archived"]) for h in hits], [(archived, True)])
        people = read(Path("people-list.md"))
        self.assertIn(f"({archived})", people)
        self.assertNotIn(self.note.as_posix(), people)

    def test_unregistered_duplicate_and_misplaced_records(self):
        run(create_article, self.person, self.fact)
        complete(self.person)
        complete(self.fact, people=[self.person.stem])
        verify(write=True)
        for path, fields, reason in [
            (self.fact, {"people": ["未登録"]}, "未登録の人物"),
            (self.fact, {"people": [self.person.stem] * 2}, "people.*重複"),
            (self.fact, {"related_projects": ["未登録"]}, "related_projects"),
            (self.fact, {"project": "試験"}, "project と保存先"),
            (self.fact, {"type": "person"}, "人物は people"),
            (self.person, {"project": "試験"}, "project と保存先"),
            (self.person, {"people": []}, "人物の登録名"),
            (self.person, {"type": "fact"}, "人物の登録名"),
        ]:
            with self.subTest(path=path, fields=fields):
                original = path.read_bytes()
                complete(path, **fields)
                with self.assertRaisesRegex(ValueError, reason):
                    verify(write=True)
                path.write_bytes(original)
        with Path("tag-list.md").open("a", encoding="utf-8") as stream:
            stream.write(f"| {self.person.stem} | 人物と同名 |\n")
        with self.assertRaisesRegex(ValueError, "二重登録"):
            verify(write=True)

    def test_project_templates_and_location_checks(self):
        decision = self.base / "decisions/方針.md"
        success = self.base / "successes/成果.md"
        for kind, path in [("person", self.note), ("person", self.fact), ("fact", Path("library/直下.md")),
                           ("success", decision), ("decision", success)]:
            with self.subTest(kind=kind), self.assertRaises(SystemExit):
                run(create_article, "--type", kind, path)
            self.assertFalse(path.exists())
        run(create_article, decision, success)
        run(create_article, "--type", "question", self.note)
        for path, kind, heading in [
            (decision, "decision", "選択肢と採否の理由"),
            (success, "success", "観測した結果と検証方法"),
            (self.note, "question", "問いと未解決の理由"),
        ]:
            meta, body = split_file(path, ARTICLE_FIELDS)
            self.assertEqual((meta["type"], meta["project"]), (kind, "試験"))
            self.assertIn("## " + heading, body)
            complete(path)
        self.assertEqual(verify(write=True), (1, 3))
        entry = read(self.base / "AGENTS.md")
        for path in (decision, success, self.note):
            self.assertIn(f"({path.relative_to(self.base).as_posix()})", entry)
        complete(success, type="decision")
        with self.assertRaisesRegex(ValueError, "successes.*type"):
            verify(write=True)

    def test_upgrade_twelve_fields_preserves_active_and_archived_articles(self):
        run(create_project, "以前", "--summary", "保管用")
        old = Path("projects/以前/knowledge/移行前.md")
        run(create_article, self.note, old)
        complete(self.note)
        complete(old)
        verify(write=True)
        archive("以前", ["以前"])
        expected = {}
        for path in (self.note, Path("archive/以前/knowledge/移行前.md")):
            expected[path] = read(path).replace("\n", "\r\n").encode("utf-8-sig")
            path.write_bytes(expected[path].replace(b"people: []\r\n", b""))
        with self.assertRaisesRegex(ValueError, "people"):
            verify()
        for _ in range(2):
            run(create_project, "--upgrade-existing")
            for path, original in expected.items():
                self.assertEqual(path.read_bytes(), original, path)
            self.assertEqual(verify(write=True), (2, 2))


if __name__ == "__main__":
    unittest.main()
