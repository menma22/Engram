from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dreaming/scripts"))
import recall


class RecallTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ref = "projects/例/project.md"
        path = self.root / self.ref
        path.parent.mkdir(parents=True)
        path.write_text("会議は来週", "utf-8")
        self.rev = self.enterContext(patch.object(recall, "revision", return_value="abc"))
        self.enterContext(patch.object(recall, "git", return_value=self.ref + "\0"))
        info = recall.execute("begin", root=self.root)
        self.folder = Path(info["folder"])
        self.assertTrue(self.folder.is_relative_to(self.root / ".git/engram/recall"))
        self.run_id = info["run"]
        self.cases = {k: {"skip": "対象がない"} for k in recall.KINDS}
        self.cases["decision"] = {"question": "会議はいつ？", "expected": "来週", "sources": [self.ref]}
        recall.write(self.folder / "cases.json", self.cases)

    def call(self, action):
        return recall.execute(action, self.run_id, self.root)

    def test_question_only_and_skip_not_counted(self):
        self.assertEqual(self.call("seal"), ["会議はいつ？"])
        with self.assertRaises(ValueError):
            self.call("finish")
        path = self.folder / "results.json"
        answers = recall.read(path)
        answers["decision"] = {"status": "pass", "reason": "一致", "answer": "来週"}
        recall.write(path, answers)
        with self.assertRaisesRegex(ValueError, "根拠"):
            self.call("finish")
        answers["decision"]["sources"] = [self.ref]
        recall.write(path, answers)
        result = self.call("finish")
        self.assertEqual((result["passed"], result["evaluated"], result["skipped"]), (1, 1, 4))
        with self.assertRaisesRegex(ValueError, "集計済み"):
            self.call("finish")

    def test_key_change_or_new_revision_rejected(self):
        self.call("seal")
        self.cases["decision"]["expected"] = "今週"
        recall.write(self.folder / "cases.json", self.cases)
        with self.assertRaisesRegex(ValueError, "正解"):
            self.call("finish")
        self.rev.return_value = "def"
        with self.assertRaisesRegex(ValueError, "main"):
            self.call("finish")

    def test_non_memory_sources_and_run_paths_rejected(self):
        self.cases["decision"]["sources"] = ["README.md"]
        recall.write(self.folder / "cases.json", self.cases)
        with self.assertRaisesRegex(ValueError, "出典"):
            self.call("seal")
        with self.assertRaisesRegex(ValueError, "ID"):
            recall.execute("seal", "../other", self.root)

    def test_missing_case_and_no_data(self):
        skipped = {k: {"skip": "該当なし"} for k in recall.KINDS}
        results = {k: {"status": "skip"} for k in recall.KINDS}
        self.assertEqual(recall.score(skipped, results, set())["evaluated"], 0)
        del results["lesson"]
        with self.assertRaisesRegex(ValueError, "採点対象"):
            recall.score(skipped, results, set())
