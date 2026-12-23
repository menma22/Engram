# Set up Engram

Engram shares one private memory between Codex and Claude Code. The scheduled agents run in Codex. This guide is also the installation procedure for an agent acting on your request.

[日本語の導入・設定・復旧手順](SETUP.ja.md)

## Before installation

Review the [global instructions](install/global.md), [search agent](install/engram-search.md) and [six job definitions](automations/jobs.json). Once the Python dependencies below are installed, you can inspect the local paths without writing to either client, opening conversation logs, contacting GitHub or starting jobs.

```sh
python -B -X utf8 setup_engram.py plan
python -B -X utf8 setup_engram.py preview
```

`plan` reports the instruction files, which edit would be made, and whether the skill path and search agent already exist. Use `--clients codex` or `--clients claude` to narrow it. The installer checks the actual link destination and agent contents when you run `start`. `preview` renders example prompts only. Never register those example prompts.

| Scope | Change made by `start` | What stays under your control |
| --- | --- | --- |
| Codex | Updates the Engram section of `$CODEX_HOME/AGENTS.md`, links `skills/dreaming` and installs `agents/engram-search.toml` | Other instructions, models, permissions, hooks, skills and agents |
| Claude Code | Updates the same section in `$CLAUDE_CONFIG_DIR/CLAUDE.md`, links `skills/dreaming` and installs `agents/engram-search.md` | Other settings and the decision to install this client |
| Private clone | Records your GitHub destination, permitted local profiles and hashes of installed search agents in `.git/engram/config.json` | Personal [profile notes](profiles/README.md) start empty. They are distinct from client configuration |
| Codex desktop | No scheduled job is registered by `start` | Register each desired job after reviewing its input, model, permissions and outputs |

Existing client files are backed up locally before editing. Never share these backups. Do not replace a different person's linked skill, change the global model or relax permissions to make setup pass. On a shared machine verify the OS account, agent profile directories and GitHub identity first.

Keep personal instructions outside the marked Engram section. `start` replaces that section on each upgrade. It leaves an identical search agent in place and updates an older one only if its contents match the last installed hash for that path. A different agent at the same path or a linked agent file stops setup. Inspect any conflict before retrying.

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
- `start` does not process conversations or launch jobs. To try retrieval, open a new session in either client and ask it to have `engram-search` read the project index and cite its source.

When the agent needs long-term memory, it normally gives `engram-search` just the purpose and the relevant part of the request in a fresh context (Codex uses `fork_turns="none"`). The [search instructions](skills/dreaming/references/search.md) tell the agent to read local records, cite the original evidence, and flag doubts and possible corrections for review. The role is instructed to leave records unchanged. It can run shell commands for local search, subject to the client's permissions. If delegation is unavailable, the main agent follows the same procedure.

## 3. Verify and schedule

Switch to the private directory printed by the installer. When only one client was installed, pass the same `--clients` value to the check.

```sh
python -X utf8 setup_engram.py check
python -X utf8 setup_engram.py jobs
```

`check` verifies the private destination, client settings, skill links and installed search definitions. For manual use, stop here. Claude Code can run the same workflow manually.

For scheduled operation, use the [Codex registration procedure](automations/README.md). Verify all six entries, including [Curate](skills/dreaming/references/curate.md) every day at 12:00 and Recall every other Sunday at 13:00, Japan time. Curate checks decisions and successful outcomes against their sources and organizes them by project. Dream, Timeline, Curate and Weekly can publish reviewed changes to your private repository. Recall reports handoff quality and keeps its test records local. Skill Scout only reports candidates to you. It reviews local conversations from the previous day at 11:00 Japan time on its first run, then from the previous successful review.

**Before enabling jobs**, make sure the accessible conversations and documents may be processed by your configured agents and that reviewed summaries and permitted attachments may be stored in your private GitHub repository. The first runs can process older local sessions in batches. Git history persists after a file changes. Keep restricted material out of the collection sources.

## Updating or disconnecting

Before upgrading, pause scheduled runs. Complete pending work on the current version and check that no `.git/engram/{dream,timeline,weekly,curate}/active.json` remains. Preserve private articles, profiles and `.git/engram/`. Bring in the reviewed code and instructions on a branch. From that private clone, use `python -X utf8 skills/dreaming/scripts/create_project.py --upgrade-existing` to add missing project fields and folders, then run `python -X utf8 skills/dreaming/scripts/validate.py --write` and `python -X utf8 skills/dreaming/scripts/validate.py`. Review the changes in a private PR. After merging, sync the clean local `main`, repeat `start` and `check` with the same clients and update existing job IDs before adding any missing jobs.

To disconnect, pause all six local jobs. In each enabled client remove only the section from `<!-- engram:begin -->` through `<!-- engram:end -->`. Detach the `skills/dreaming` link after verifying its target. Remove the installed `engram-search` definition only after confirming it belongs to this clone and has no local edits. Keep the source directory intact. Compare with the backup before restoring any file that may contain newer unrelated edits. Restart the clients to check the result. The private repository and its history remain yours.

## If something interrupts setup

- Confirm the active GitHub account and the private clone's fetch and push destinations. Engram requires a user-owned private repository with `main` as its default branch and no fork relationship.
- If creation succeeded but the first push did not, check the new repository's identity and privacy before finishing the push from the new clone. Resume with `start` inside the private clone.
- For an existing installation, preserve `.git/engram/` and `inbox/` when moving the folder. They hold local state and unprocessed files. Update skill links, rerun `start` and `check` for the new path, and re-register the prompts after a move.
