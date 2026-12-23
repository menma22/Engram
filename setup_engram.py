"""Prepare a private Engram checkout and bind the selected local agent clients."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
SCRIPTS = Path("skills/dreaming/scripts")
sys.path.insert(0, str(ROOT / SCRIPTS))

from github_target import target
from guard import call, git, read, write

BEGIN = "<!-- engram:begin -->"
END = "<!-- engram:end -->"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def config_file(root):
    return root / ".git/engram/config.json"


def ensure_main(root):
    check((root / ".git").is_dir(), "Use a regular Git clone.")
    check(git(root, "branch", "--show-current") == "main", "Switch to main first.")
    check(not git(root, "status", "--porcelain"), "Save local changes before setup.")
    call(root, sys.executable, "-X", "utf8", str(SCRIPTS / "validate.py"))


def bootstrap(source, destination, name):
    """Seed only the public main branch into a new private, independent repository."""
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) and not name.endswith(".git"),
          "Choose a repository name without an owner or .git suffix.")
    check(not os.path.lexists(destination) and destination.parent.is_dir()
          and not destination.is_relative_to(source), "Choose a new folder outside the public clone.")
    owner = call(source, "gh", "api", "--hostname", "github.com", "user", "--jq", ".login")
    repository = f"{owner}/{name}"
    created = call(source, "gh", "api", "--hostname", "github.com", "user/repos", "--method", "POST",
                   "-f", f"name={name}", "-F", "private=true", "--jq", ".full_name")
    check(created == repository, "Inspect the new repository before continuing.")
    git(source, "clone", "--no-hardlinks", "--no-tags", "--single-branch", "--branch", "main",
        str(source), str(destination))
    git(destination, "remote", "set-url", "origin", f"https://github.com/{repository}.git")
    target(destination, expected=repository)
    git(destination, "push", "--set-upstream", "origin", "main")
    check(git(destination, "ls-remote", "origin", "refs/heads/main").split()[0]
          == git(destination, "rev-parse", "HEAD"), "Private main has not synced.")
    return destination, repository


def instruction_text(text, block):
    if BEGIN not in text and END not in text:
        return text + ("\n\n" if text else "") + block + "\n"
    check(text.count(BEGIN) == text.count(END) == 1 and text.index(BEGIN) < text.index(END),
          "Check the Engram markers in the global instructions.")
    return text.partition(BEGIN)[0] + block + text.partition(END)[2]


def skill_link(folder, source):
    if os.path.lexists(folder):
        check(folder.exists() and folder.samefile(source), f"Skill already exists at {folder}")
        return
    folder.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                        "$ErrorActionPreference='Stop'\n"
                        "New-Item -ItemType Junction -Path $env:ENGRAM_LINK "
                        "-Target $env:ENGRAM_SKILL | Out-Null"],
                       env={**os.environ, "ENGRAM_LINK": str(folder), "ENGRAM_SKILL": str(source)},
                       check=True)
    else:
        folder.symlink_to(source, target_is_directory=True)
    check(folder.samefile(source), f"Could not verify {folder}")


def profiles(clients):
    if clients in ("both", "codex"):
        yield Path(os.getenv("CODEX_HOME") or Path.home() / ".codex").expanduser(), "AGENTS.md"
    if clients in ("both", "claude"):
        yield Path(os.getenv("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser(), "CLAUDE.md"


def bind(root, repository, clients):
    template = (root / "install/global.md").read_text("utf-8").strip()
    content = template.format(repository=repository, root=root.as_posix(),
                              path=quote(root.as_posix(), safe="/:"))
    block = f"{BEGIN}\n{content}\n{END}"
    skill = root / "skills/dreaming"
    check((skill / "SKILL.md").is_file() and skill.resolve().is_relative_to(root), "Missing skill.")
    changes = []
    for profile, filename in profiles(clients):
        check(not profile.resolve().is_relative_to(root), "Keep the agent profile outside the repository.")
        link = profile / "skills/dreaming"
        check(not os.path.lexists(link) or (link.exists() and link.samefile(skill)),
              f"Existing skill left untouched at {link}")
        dest = profile / filename
        check(not dest.is_symlink(), f"Check linked instructions at {dest}")
        old = dest.read_bytes() if dest.exists() else b""
        text = old.decode("utf-8")
        newline = "\r\n" if "\r\n" in text else "\n"
        new = instruction_text(text, block.replace("\n", newline)).encode("utf-8")
        changes.append((link, dest, old, new))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    for link, dest, old, new in changes:
        skill_link(link, skill)
        if old != new:
            check((dest.read_bytes() if dest.exists() else b"") == old, f"Changed during setup: {dest}")
            if old:
                backup = config_file(root).parent / "backups" / stamp / dest.name
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest, backup)
            temp = dest.with_name(f".{dest.name}.{stamp}.tmp")
            with temp.open("xb") as out:
                out.write(new)
            if dest.exists():
                shutil.copymode(dest, temp)
            temp.replace(dest)
        check(dest.read_bytes() == new, f"Check {dest}")


def install(root, repository, clients, chatgpt_root):
    path = config_file(root)
    settings = read(path) if path.exists() else {}
    check(settings.get("repository", repository).casefold() == repository.casefold(),
          "Local repository binding differs. Inspect the configuration before continuing.")
    target(root, expected=repository)
    if chatgpt_root:
        folder = chatgpt_root.expanduser().resolve()
        check(folder.is_dir() and not folder.is_relative_to(root),
              "ChatGPT transcripts must be in a local folder outside the repository.")
        settings["chatgpt_root"] = str(folder)
    settings["repository"] = repository
    settings["profiles"] = {("codex" if doc == "AGENTS.md" else "claude"): str(folder.resolve())
                            for folder, doc in profiles(clients)}
    path.parent.mkdir(exist_ok=True)
    bind(root, repository, clients)
    if not path.exists() or read(path) != settings:
        write(path, settings)


def plan(clients):
    """Show the local settings in scope before choosing a private clone."""
    result = []
    for profile, filename in profiles(clients):
        path = profile / filename
        link = profile / "skills/dreaming"
        if path.is_symlink():
            action = "inspect symlink first"
        elif path.exists():
            text = path.read_text("utf-8-sig")
            instruction_text(text, "")
            action = "replace Engram block" if BEGIN in text else "append Engram block"
        else:
            action = "create file"
        result.append(dict(instructions=str(path), action=action, skill_link=str(link),
                           link_exists=os.path.lexists(link)))
    return result


def jobs(root, repository):
    spec = read(root / "automations/jobs.json")
    check([j["mode"] for j in spec["jobs"]] == ["dream", "timeline", "weekly", "skill-scout", "recall"],
          "Expected one definition per job.")
    result = []
    for job in spec["jobs"]:
        filename = {"skill-scout": "skill-scout.md", "recall": "recall.md"}.get(job["mode"], "prompt.md")
        prompt = (root / "automations" / filename).read_text("utf-8").strip()
        task = job["task"].format(**spec)
        result.append(dict(name=job["name"], days=job["days"], at=job["at"], timezone=spec["timezone"],
                           model=spec["model"], reasoningEffort=spec["reasoningEffort"],
                           prompt=prompt.format(mode=job["mode"], root=root, repository=repository,
                                                model=spec["model"], task=task)))
        if "interval_weeks" in job:
            result[-1]["interval_weeks"] = job["interval_weeks"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "start", "jobs", "check", "preview"))
    parser.add_argument("--clients", choices=("both", "codex", "claude"), default="both")
    parser.add_argument("--name", default="Engram-private", help="New private repository for a public fork")
    parser.add_argument("--destination", type=Path, help="New local folder for a public fork")
    parser.add_argument("--chatgpt-root", type=Path, help="Optional local archive with thread/turns JSON")
    args = parser.parse_args()
    root = ROOT
    if args.command == "plan":
        print(json.dumps(plan(args.clients), ensure_ascii=False, indent=2))
        return
    if args.command == "preview":
        print(json.dumps(jobs(root, "example/Engram-private"), ensure_ascii=False, indent=2))
        return
    if args.command == "jobs":
        _, repository = target(root)
        print(json.dumps(jobs(root, repository), ensure_ascii=False, indent=2))
        return
    ensure_main(root)
    if args.command == "start":
        info = json.loads(call(root, "gh", "repo", "view", "--json", "nameWithOwner,visibility"))
        if info["visibility"] == "PUBLIC":
            dest = (args.destination or Path.home() / args.name).expanduser().resolve()
            root, repository = bootstrap(root, dest, args.name)
        else:
            repository = info["nameWithOwner"]
        install(root, repository, args.clients, args.chatgpt_root)
    _, repository = target(root)
    installed = read(config_file(root)).get("profiles", {})
    for profile, filename in profiles(args.clients):
        client = "codex" if filename == "AGENTS.md" else "claude"
        check(installed.get(client) == str(profile.resolve()), f"Check profile {profile}")
        check((profile / "skills/dreaming").samefile(root / "skills/dreaming"),
              f"Check the skill in {profile}")
        text = (profile / filename).read_text("utf-8-sig")
        check(text.count(BEGIN) == text.count(END) == 1 and repository in text and
              quote(root.as_posix(), safe="/:") in text, f"Check {profile / filename}")
    print(json.dumps({"root": str(root), "repository": repository, "clients": args.clients,
                      "jobs_available": len(jobs(root, repository)),
                      "schedule_setup": str(root / "automations/README.md")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, IndexError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
