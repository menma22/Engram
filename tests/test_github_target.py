import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "skills/dreaming/scripts"), *sys.path]):
    import github_target as gt


REPO = "example/private.notes_v2"
HTTPS = f"https://github.com/{REPO}.git"
SSH = f"git@github.com:{REPO}"


class TargetTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / ".git/engram/config.json"
        self.path.parent.mkdir(parents=True)
        self.info = dict(owner=dict(type="User", login="Example"), full_name=REPO,
                         private=True, fork=False, default_branch="main")
        self.login = "example"
        self.fetch, self.push = HTTPS, SSH
        self.gh = self.enterContext(patch.object(gt, "call", side_effect=self.api))
        self.git = self.enterContext(patch.object(gt, "git", side_effect=self.remote))

    def remote(self, cwd, *args):
        self.assertEqual(cwd, self.root)
        if args == ("remote", "get-url", "--all", "origin"):
            return self.fetch
        self.assertEqual(args, ("remote", "get-url", "--push", "--all", "origin"))
        return self.push

    def api(self, cwd, *args):
        self.assertEqual(cwd, self.root)
        self.assertEqual(args[:4], ("gh", "api", "--hostname", "github.com"))
        if args[4:] == ("user", "--jq", ".login"):
            return self.login
        self.assertEqual(args[4:], ("repos/" + REPO,))
        return json.dumps(self.info)

    def test_setup_and_subsequent_runs(self):
        with self.assertRaisesRegex(ValueError, "repository"):
            gt.target(self.root)
        self.git.assert_not_called()
        self.gh.assert_not_called()
        self.assertEqual(gt.target(self.root, REPO), (HTTPS, REPO))
        self.assertFalse(self.path.exists())
        self.path.write_text(json.dumps({"repository": REPO}), encoding="utf-8-sig")
        self.fetch, self.push = SSH + ".git", HTTPS.removesuffix(".git")
        self.assertEqual(gt.target(self.root), (self.fetch, REPO))
        with self.assertRaisesRegex(ValueError, "設定済み"):
            gt.target(self.root, "example/another")

    def test_curate_work_uses_owner_config_with_its_own_origin(self):
        self.path.write_text(json.dumps({"repository": REPO}), encoding="utf-8")
        work = self.root / ".git/engram/curate/work"
        (work / ".git").mkdir(parents=True)
        (work / "setup_engram.py").touch()
        with patch.object(gt, "origin") as origin:
            gt.check_workspace(work / "projects/例/decisions")
            origin.assert_called_once_with(work.resolve(), REPO)

    def test_bad_names_and_malformed_config_stop_before_github(self):
        for value in [None, {}, {"repository": ""}, {"repository": "example/.."},
                      {"repository": "example/notes/issues"}, {"repository": "example/n?x"}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.path.write_text(json.dumps(value), encoding="utf-8")
                gt.target(self.root)
        self.git.assert_not_called()
        self.gh.assert_not_called()

    def test_wrong_or_multiple_effective_urls_stop_before_github(self):
        for bad in ["", HTTPS + "\n" + HTTPS, SSH + "\n" + "git@github.com:other/notes",
                    "https://github.com/other/notes.git", f"https://token@github.com/{REPO}",
                    f"https://github.com.example.org/{REPO}", f"git@example.org:{REPO}"]:
            for self.fetch, self.push in [(bad, SSH), (HTTPS, bad)]:
                with self.subTest(fetch=self.fetch, push=self.push), self.assertRaisesRegex(ValueError, "origin"):
                    gt.target(self.root, REPO)
        self.gh.assert_not_called()

    def test_requires_the_authenticated_private_owner_and_main(self):
        self.login = "other"
        with self.assertRaisesRegex(ValueError, "ログイン"):
            gt.target(self.root, REPO)
        self.login = "example"
        for change in [dict(private=False), dict(fork=True), dict(default_branch="dev"),
                       dict(full_name="example/renamed"), dict(owner=dict(type="User", login="other")),
                       dict(owner=dict(type="Organization", login="example"))]:
            with self.subTest(change=change), patch.dict(self.info, change), self.assertRaises(ValueError):
                gt.target(self.root, REPO)


if __name__ == "__main__":
    unittest.main()
