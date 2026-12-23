from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "dreaming" / "scripts"))
from archive_links import link_updates, markdown_links


class ArchiveLinksTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "projects/親/子 #1"
        self.destination = self.root / "archive/子 #1"

    def put(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def test_preview_and_round_trip(self):
        parent = self.put("projects/親/project.md", "[子](子%20%231/)\n")
        entry = self.put(self.source / "AGENTS.md", "[親](../project.md#目的)\n[内部](./孫/project.md)")
        child = self.put(self.source / "孫/project.md", "[前回](../../../../archive/別件/project.md)")
        article = self.put(self.source / "knowledge/記事.md", "[親](../../project.md)\n")
        self.put(self.source / "原資料/図 (案).png", "画像")
        other = self.put("archive/別件/project.md",
                         '\ufeff![図](<../../projects/親/子%20%231/原資料/図 (案).png?x=1#図> "案")\r\n')
        timeline = self.put("timeline/2026-12-23.md", r"[資料\[1\]](../" +
                            quote("projects/親/子 #1/knowledge/記事.md") + "#原資料)")
        original = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        updates = link_updates(self.root, self.source, self.destination)
        self.assertEqual(updates, {
            parent: "[子](../../archive/子%20%231/)\n".encode(),
            entry: "[親](../../projects/親/project.md#目的)\n[内部](./孫/project.md)".encode(),
            child: "[前回](../../別件/project.md)".encode(),
            article: "[親](../../../projects/親/project.md)\n".encode(),
            other: '\ufeff![図](<../子%20%231/原資料/図 (案).png?x=1#図> "案")\r\n'.encode(),
            timeline: (r"[資料\[1\]](../" + quote("archive/子 #1/knowledge/記事.md") + "#原資料)").encode(),
        })
        self.assertEqual({p: p.read_bytes() for p in original}, original)
        self.assertFalse(self.destination.exists())
        for path, data in updates.items():
            path.write_bytes(data)
        self.source.rename(self.destination)
        reverse = link_updates(self.root, self.destination, self.source)
        for path, data in reverse.items():
            path.write_bytes(data)
        self.destination.rename(self.source)
        self.assertEqual({p: p.read_bytes() for p in original}, original)

    def test_skip_examples_and_unrelated_content(self):
        link = "[子](projects/親/子%20%231/project.md)"
        examples = (f"---\ntitle: '{link}'\n---\n"
                    f"```md\n{link}\n```\n~~~\n{link}\n~~~~\n"
                    f"    {link}\n`{link}` ``例 `{link}` ``\n")
        self.assertEqual(list(markdown_links(examples)), [])
        self.put("README.md", examples + "[親](projects/親/)\n")
        for name in (".git", ".local", "inbox/受領"):
            prefix = "../" * len(Path(name).parts)
            self.put(f"{name}/test.md", f"[子]({prefix}projects/親/子%20%231/project.md)")
        self.put(self.source / "原資料/原文.md", "[親](../../project.md)")
        self.put(self.source / "skills/work/script.py", "[親](../../../project.md)")
        self.put(self.source / "project.md",
                 "[同一](#目的)\n[内部](./資料%20a.md)\n"
                 "[URL](https://example.org/projects/親/子%20%231/) [外](//example.org/a)\n"
                 "[外](../../../../資料.md) [外](C:/外.md) [外](/外.md)\n"
                 "[非公開](../../../.local/a.md) [受領](../../../inbox/a.md)")
        self.assertEqual(link_updates(self.root, self.source, self.destination), {})

    def test_skill_references_and_project_named_inbox(self):
        self.put("projects/親/project.md", "# 目的")
        self.put(self.source / "project.md", "# 目的")
        local = self.put(self.source / "skills/work/SKILL.md", "[親](../../../project.md)")
        shared = self.put("skills/dreaming/references/projects.md",
                          "[子](../../../projects/親/子%20%231/project.md)")
        nested = self.put("projects/inbox/project.md", "[子](../親/子%20%231/project.md)")
        self.assertEqual(link_updates(self.root, self.source, self.destination), {
            local: "[親](../../../../projects/親/project.md)".encode(),
            shared: "[子](../../../archive/子%20%231/project.md)".encode(),
            nested: "[子](../../archive/子%20%231/project.md)".encode(),
        })

    def test_multiple_links_keep_inline_code_and_fragments(self):
        old = "[親](../project.md?open=1#概要)"
        new = "[親](../../projects/親/project.md?open=1#概要)"
        text = f"{old} `{old}` [`親`](../project.md) [URL](https://example.org)"
        changed = f"{new} `{old}` [`親`](../../projects/親/project.md) [URL](https://example.org)"
        self.put("projects/親/project.md", "# 概要")
        path = self.put(self.source / "project.md", text)
        self.assertEqual(link_updates(self.root, self.source, self.destination), {path: changed.encode()})

    def test_symlinks_are_not_followed(self):
        link = "[子](../projects/親/子%20%231/project.md)"
        folder = self.put("other/out.md", link).parent
        file = self.put("timeline/t.md", link)
        self.put(self.source / "project.md", "[外部](../../../other/out.md)")
        self.assertEqual(len(link_updates(self.root, self.source, self.destination)), 3)
        with patch("archive_links.is_link", side_effect={file, folder}.__contains__):
            self.assertEqual(link_updates(self.root, self.source, self.destination), {})
