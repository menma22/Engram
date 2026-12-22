from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID

import yaml

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "dreaming" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from guard import SECRET
from receive import receive


class Intake(unittest.TestCase):
    def test_unassigned_draft_without_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = [f"記事 {i}.md" for i in range(10)]
            cmd = [sys.executable, "-X", "utf8", str(SCRIPTS / "create_article.py"), "--draft", *names]
            subprocess.run(cmd, cwd=tmp, check=True, capture_output=True)
            ids = set()
            for name in names:
                meta = yaml.safe_load((Path(tmp) / name).read_text("utf8").split("---", 2)[1])
                self.assertEqual(len(meta), 12)
                self.assertEqual(meta["project"], "<PROJECT>")
                ids.add(UUID(meta["id"]))
            self.assertEqual(len(ids), 10)

    def test_unbound_public_clone_cannot_receive_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / ".git").mkdir()
            (base / "setup_engram.py").touch()
            (base / "inbox").mkdir()
            with self.assertRaisesRegex(ValueError, "非公開"):
                receive(base / "inbox", "case", [base / "setup_engram.py"])
            for tool, args in [("create_project", ["test", "--summary", "test"]),
                               ("create_article", ["--draft", "note.md"])]:
                result = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / (tool + ".py")), *args],
                                        cwd=base, capture_output=True, encoding="utf-8")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("非公開", result.stderr)
            self.assertFalse((base / "projects").exists())
            self.assertFalse((base / "note.md").exists())

    def test_inbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / "inbox"
            inbox.mkdir()
            source = Path(tmp) / "資料.pdf"
            source.write_bytes(b"example document")
            receive(inbox, "記憶", [source])
            self.assertEqual((inbox / "記憶" / source.name).read_bytes(), source.read_bytes())
            with self.assertRaises(ValueError):
                receive(inbox, "記憶", [source])
            with self.assertRaises(ValueError):
                receive(inbox, "..", [source])

    def test_sensitive_data(self):
        self.assertTrue(SECRET.search("github_pat_" + "x" * 30))
        self.assertTrue(SECRET.search("https://example.org/file?signature=not-real"))
        self.assertFalse(SECRET.search("トークンは記載しない。"))
