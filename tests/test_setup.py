import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup_engram as setup


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / "記憶 with spaces"
        (self.root / ".git").mkdir(parents=True)
        (self.root / "skills/dreaming").mkdir(parents=True)
        (self.root / "skills/dreaming/SKILL.md").write_text("test", "utf-8")
        for name in ("install", "automations"):
            shutil.copytree(ROOT / name, self.root / name)
        self.repo = "example/notes"
        self.enterContext(patch.dict(os.environ, {
            "CODEX_HOME": str(self.base / ".codex"), "CLAUDE_CONFIG_DIR": str(self.base / ".claude"),
        }))

    def test_install_twice_preserves_both_profiles(self):
        originals = {}
        for profile, filename in setup.profiles("both"):
            profile.mkdir()
            doc = profile / filename
            originals[doc] = b"\xef\xbb\xbf# Personal settings\r\n"
            doc.write_bytes(originals[doc])
        with patch.object(setup, "target", return_value=("url", self.repo)):
            setup.install(self.root, self.repo, "both", self.base)
            first = {p: p.read_bytes() for p in originals}
            codex = self.base / ".codex/agents/engram-search.toml"
            claude = self.base / ".claude/agents/engram-search.md"
            definitions = {p: p.read_bytes() for p in (codex, claude)}
            role = tomllib.loads(definitions[codex].decode())
            _, header, instructions = definitions[claude].decode().split("---", 2)
            fields = yaml.safe_load(header)
            self.assertEqual(role["name"], "engram-search")
            self.assertEqual(role["name"], fields["name"])
            self.assertEqual(role["description"], fields["description"])
            self.assertEqual(role["developer_instructions"], instructions.strip())
            self.assertIn(self.root.as_posix(), instructions)
            self.assertIn("skills/dreaming/references/search.md", instructions)
            self.assertIn("skills/dreaming/scripts/search.py", instructions)
            setup.install(self.root, self.repo, "both", None)
            self.assertEqual(definitions, {p: p.read_bytes() for p in definitions})
            for doc, data in originals.items():
                self.assertTrue(first[doc].startswith(data))
                self.assertEqual(doc.read_bytes(), first[doc])
                self.assertEqual(doc.read_text("utf-8").count(setup.BEGIN), 1)
                self.assertIn('fork_turns="none"', doc.read_text("utf-8"))
                self.assertIn("engram-search", doc.read_text("utf-8"))
                self.assertTrue((doc.parent / "skills/dreaming").samefile(self.root / "skills/dreaming"))
            self.assertEqual(setup.read(setup.config_file(self.root))["chatgpt_root"], str(self.base))
            self.assertEqual(setup.read(setup.config_file(self.root))["profiles"],
                             {"codex": str(self.base / ".codex"), "claude": str(self.base / ".claude")})
            self.assertEqual(len(list((self.root / ".git/engram/backups").rglob("*.md"))), 2)

    def test_unrelated_agent_stops_before_installing_either_profile(self):
        agent = self.base / ".claude/agents/engram-search.md"
        agent.parent.mkdir(parents=True)
        agent.write_bytes(b"personal agent")
        with patch.object(setup, "target", return_value=("url", self.repo)):
            with self.assertRaisesRegex(ValueError, "Existing agent"):
                setup.install(self.root, self.repo, "both", None)
        self.assertEqual(agent.read_bytes(), b"personal agent")
        self.assertFalse((self.base / ".codex").exists())
        self.assertFalse(setup.config_file(self.root).exists())

    def test_only_unedited_installed_agents_are_updated(self):
        agent = self.base / ".codex/agents/engram-search.toml"
        with patch.object(setup, "target", return_value=("url", self.repo)):
            setup.install(self.root, self.repo, "codex", None)
            original = agent.read_bytes()
            with (self.root / "install/engram-search.md").open("a", encoding="utf-8") as source:
                source.write("\nNew instructions.\n")
            setup.install(self.root, self.repo, "codex", None)
            self.assertIn("New instructions.", agent.read_text("utf-8"))
            backup, = (self.root / ".git/engram/backups").rglob(agent.name)
            self.assertEqual(backup.read_bytes(), original)
            agent.write_bytes(b"personal changes")
            with self.assertRaisesRegex(ValueError, "Existing agent"):
                setup.install(self.root, self.repo, "codex", None)
            self.assertEqual(agent.read_bytes(), b"personal changes")
        self.assertFalse((self.base / ".claude").exists())

    def test_check_verifies_the_installed_agent_and_instructions(self):
        with patch.object(setup, "target", return_value=("url", self.repo)), \
                patch.object(setup, "ensure_main"), patch.object(setup, "ROOT", self.root), \
                patch.object(sys, "argv", ["setup_engram.py", "check", "--clients", "claude"]):
            setup.install(self.root, self.repo, "claude", None)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                setup.main()
            self.assertEqual(json.loads(output.getvalue())["jobs_available"], 6)
            self.assertFalse((self.base / ".codex").exists())
            path = self.base / ".claude/CLAUDE.md"
            saved = path.read_bytes()
            path.write_bytes(saved.replace(b"engram-search", b"example"))
            with self.assertRaisesRegex(ValueError, "CLAUDE.md"):
                setup.main()
            path.write_bytes(saved)
            (self.base / ".claude/agents/engram-search.md").write_bytes(b"personal changes")
            with self.assertRaisesRegex(ValueError, "engram-search.md"):
                setup.main()

    def test_existing_skill_cannot_be_replaced(self):
        conflict = self.base / ".claude/skills/dreaming"
        conflict.mkdir(parents=True)
        with self.assertRaises(ValueError):
            setup.bind(self.root, self.repo, "both")
        self.assertFalse((self.base / ".codex/AGENTS.md").exists())
        self.assertTrue(conflict.is_dir())

    def test_failed_link_does_not_expand_collection(self):
        config = setup.config_file(self.root)
        with patch.object(setup, "target", return_value=("url", self.repo)):
            setup.install(self.root, self.repo, "codex", None)
            before = config.read_bytes()
            (self.base / ".claude/skills/dreaming").mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "Existing skill"):
                setup.install(self.root, self.repo, "both", self.base)
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual(list(setup.read(config)["profiles"]), ["codex"])

    def test_unverified_target_writes_nothing(self):
        with patch.object(setup, "target", side_effect=ValueError("public")):
            with self.assertRaisesRegex(ValueError, "public"):
                setup.install(self.root, self.repo, "both", None)
        self.assertFalse(setup.config_file(self.root).exists())
        self.assertFalse((self.base / ".codex").exists())

    def test_plan_does_not_install_or_print_personal_instructions(self):
        folder, filename = next(iter(setup.profiles("codex")))
        folder.mkdir()
        path = folder / filename
        path.write_text("personal instructions", "utf-8")
        plan = setup.plan("both")
        self.assertEqual([item["action"] for item in plan], ["append Engram block", "create file"])
        self.assertEqual([Path(item["search_agent"]).name for item in plan],
                         ["engram-search.toml", "engram-search.md"])
        self.assertFalse(any(item["agent_exists"] for item in plan))
        self.assertNotIn("personal instructions", str(plan))
        self.assertEqual(path.read_text("utf-8"), "personal instructions")
        self.assertFalse((folder / "skills").exists())
        self.assertFalse((self.base / ".claude").exists())

    def test_rendered_jobs_bind_the_actual_private_clone(self):
        jobs = setup.jobs(self.root, self.repo)
        self.assertEqual([j["at"] for j in jobs],
                         [["10:00", "20:00"], ["10:00"], ["14:00"], ["11:00"], ["13:00"], ["12:00"]])
        self.assertEqual([j["days"] for j in jobs], ["daily", "daily", "sunday", "daily", "sunday", "daily"])
        self.assertEqual([j.get("interval_weeks", 1) for j in jobs], [1, 1, 1, 1, 2, 1])
        self.assertIn("アーカイブしますか？", jobs[2]["prompt"])
        self.assertIn("移動も終了扱いもしない", jobs[2]["prompt"])
        self.assertIn("run.py begin curate", jobs[-1]["prompt"])
        for mode, job in zip(("dream", "timeline", "weekly", "skill-scout", "recall", "curate"), jobs):
            self.assertEqual(job["timezone"], "Asia/Tokyo")
            self.assertIn(str(self.root), job["prompt"])
            self.assertIn(self.repo, job["prompt"])
            self.assertTrue(job["prompt"].startswith("ENGRAM_AUTOMATION " + mode + "\n"))
            if mode == "skill-scout":
                self.assertIn("skill_scout.py begin", job["prompt"])
                self.assertIn("finish RUN --reviewed", job["prompt"])
                self.assertNotIn("publish", job["prompt"])
                self.assertNotIn("run.py", job["prompt"])
            elif mode == "recall":
                self.assertIn("recall.py begin", job["prompt"])
                self.assertIn("finish RUN", job["prompt"])
                self.assertNotIn("run.py", job["prompt"])
            else:
                self.assertIn("begin " + mode, job["prompt"])
            self.assertNotRegex(job["prompt"], r"\{(?:worker|model|task|root|repository|mode)\}")

    def test_fork_does_not_push_before_verification(self):
        dest = self.base / "private-copy"
        with patch.object(setup, "git") as git, patch.object(setup, "call") as gh, \
                patch.object(setup, "target", side_effect=ValueError("public")):
            gh.side_effect = ["example", self.repo]
            with self.assertRaisesRegex(ValueError, "public"):
                setup.bootstrap(self.root, dest, "notes")
        self.assertTrue(any("private=true" in call.args for call in gh.call_args_list))
        self.assertFalse(any("push" in call.args for call in git.call_args_list))

    def test_public_to_private_uses_only_main(self):
        dest = self.base / "private-copy"
        with patch.object(setup, "git") as git, patch.object(setup, "call") as gh, \
                patch.object(setup, "target", return_value=("url", self.repo)) as verify:
            gh.side_effect = ["example", self.repo]
            git.side_effect = ["", "", "", "123\trefs/heads/main", "123"]
            self.assertEqual(setup.bootstrap(self.root, dest, "notes"), (dest, self.repo))
            verify.assert_called_once_with(dest, expected=self.repo)
            self.assertIn("--single-branch", git.call_args_list[0].args)
            self.assertIn("--no-tags", git.call_args_list[0].args)
            self.assertEqual(git.call_args_list[2].args, (dest, "push", "--set-upstream", "origin", "main"))


if __name__ == "__main__":
    unittest.main()
