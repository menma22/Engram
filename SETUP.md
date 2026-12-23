# Set up Engram

Engram shares one private memory between Codex and Claude Code. The scheduled agents run in Codex. This guide is also the installation procedure for an agent acting on your request.

[日本語の導入・設定・復旧手順](SETUP.ja.md)

## Before installation

Review the [agent instructions](install/global.md) and [five job definitions](automations/jobs.json). Once the Python dependencies below are installed, you can inspect the local paths without writing to either client, opening conversation logs, contacting GitHub or starting jobs.

```sh
python -B -X utf8 setup_engram.py plan
python -B -X utf8 setup_engram.py preview
```

`plan` reports the instruction files, which edit would be made, and whether a skill link or directory already exists. Use `--clients codex` or `--clients claude` to narrow it. The installer checks the actual link destination when you run `start`. `preview` renders example prompts only. Never register those example prompts.

| Scope | Change made by `start` | What stays under your control |
| --- | --- | --- |
| Codex | Updates the marked Engram section of `$CODEX_HOME/AGENTS.md` and links `skills/dreaming` | Other instructions, models, permissions, hooks and existing unrelated skills |
| Claude Code | Updates the same section in `$CLAUDE_CONFIG_DIR/CLAUDE.md` and links `skills/dreaming` | Other settings and the decision to install this client |
| Private clone | Binds your GitHub destination and permitted local profiles in `.git/engram/config.json` | Personal [profile notes](profiles/README.md) start empty. They are distinct from client configuration |
| Codex desktop | No scheduled job is registered by `start` | Register each desired job after reviewing its input, model, permissions and outputs |

Existing client files are backed up locally before editing. Never share these backups. Do not replace a different person's linked skill, change the global model or relax permissions to make setup pass. On a shared machine verify the OS account, agent profile directories and GitHub identity first.

## 1. Choose a source

- **Public fork** — Clone your [fork](https://github.com/menma22/Engram/fork) and open its clean `main` branch. The installer creates a separate **private** repository called `Engram-private` on your own GitHub account and a clone at `~/Engram-private`. It seeds that repository with the fork's main branch. Keep the public fork for code changes only.
- **Private template** — Choose [Use this template](https://github.com/menma22/Engram/generate), select your personal account and **Private**, then clone the new repository and open its root. The installer binds it in place. This starts with a fresh history.

[GitHub keeps public forks public](https://docs.github.com/en/pull-requests/reference/forks). Neither workflow stores your memories there. Review the installer and agent instructions before running code from someone else's fork.

## 2. Connect your agents

Use Python 3.11 or newer with pip, Git, and [GitHub CLI](https://cli.github.com/) authenticated for GitHub.com. You need a Git identity, access to private personal repositories, and permission to push, create pull requests and squash-merge them. Use a persistent Python environment available to the scheduled app. Check `gh auth status` locally and sign in with `gh auth login` only if needed. Never paste credentials in a prompt.

```sh
python -m pip install -r requirements.txt
python -X utf8 setup_engram.py start
```

- By default both clients receive a link to `skills/dreaming` and a bounded [instruction block](install/global.md) in their global instructions. Use `--clients codex` or `--clients claude` for one client. Only the selected local profiles are used for session collection. Setup records their resolved locations, respecting CODEX_HOME and CLAUDE_CONFIG_DIR. The default profiles are `~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md`. Existing unrelated text is retained and the previous file is backed up under the private clone's `.git/engram/backups/`. An unrelated skill of the same name stops installation.
- On a public clone you can set `--name MyMemory --destination "/path/to/MyMemory"` to choose an unused name and location. If the folder or repository exists, inspect it. Re-run setup **inside** the resulting private clone, never overwrite a prior memory.
- The installer stores the expected repository in local `.git/engram/config.json`. To include saved ChatGPT thread JSON, add `--chatgpt-root "/path/to/archive"`. See [supported input formats](skills/dreaming/references/collection.md). Online ChatGPT history is not fetched.
- `start` does not process conversations or launch jobs. To use memory manually, open a new session in either client. Ask it to use `dreaming` to inspect the project index and cite the files it finds.

## 3. Verify and schedule

Switch to the private directory printed by the installer. When only one client was installed, pass the same `--clients` value to the check.

```sh
python -X utf8 setup_engram.py check
python -X utf8 setup_engram.py jobs
```

For scheduled operation, use the [Codex registration procedure](automations/README.md) now. If you requested setup including scheduling, the agent should complete registration and verify all five entries, including Recall every other Sunday at 13:00 in Japan. Dream, Timeline and Weekly can publish reviewed changes to your private repository. Recall reports handoff quality and keeps its test records local. Skill Scout only reports candidates to you. It reviews local conversations from the previous day at 11:00 Japan time on its first run, then from the previous successful review. If you requested manual use only, stop after the check. Claude Code can run the same workflow manually.

**Before enabling jobs**, make sure the accessible conversations and documents may be processed by your configured agents and that reviewed summaries and permitted attachments may be stored in your private GitHub repository. The first runs can process older local sessions in batches. Git history persists after a file changes. Keep restricted material out of the collection sources.

## Updating or disconnecting

Before upgrading, pause scheduled runs. Complete pending work on the current version and check that no `.git/engram/{dream,timeline,weekly}/active.json` remains. Preserve private articles, profiles and `.git/engram/`. Bring in the reviewed code and instructions on a branch. From that private clone, use `python -X utf8 skills/dreaming/scripts/create_project.py --upgrade-existing` to add missing project fields, lesson folders and project skills/work and skills/tools, then run `python -X utf8 skills/dreaming/scripts/validate.py --write` and `python -X utf8 skills/dreaming/scripts/validate.py`. Review the changes in a private PR. After merging, sync the clean local `main`, repeat `start` with the same clients and update existing job IDs before adding any missing jobs.

To disconnect, pause the five local jobs. In each enabled client remove only the section from `<!-- engram:begin -->` through `<!-- engram:end -->` and detach only the `skills/dreaming` link after verifying its target. Keep the source directory intact. Compare with the backup before restoring any file that may contain newer unrelated edits. Restart the clients to check the result. The private repository and its history remain yours.

## If something interrupts setup

- Confirm the active GitHub account and the private clone's fetch and push destinations. Engram requires a user-owned private repository with `main` as its default branch and no fork relationship.
- If creation succeeded but the first push did not, check the new repository's identity and privacy before finishing the push from the new clone. Resume with `start` inside the private clone.
- For an existing installation, preserve `.git/engram/` and `inbox/` when moving the folder. They hold local state and unprocessed files. Update skill links and re-register the prompts after a move.
- Pause the five jobs before disconnecting. Remove only the marked Engram block and the verified link for each client. Keep your private repository and local files until you have checked your backups.
