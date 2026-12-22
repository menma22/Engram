# Set up Engram

Engram shares one private memory between Codex and Claude Code. The scheduled agents run in Codex. This guide is also the installation procedure for an agent acting on your request.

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

For scheduled operation, use the [Codex registration procedure](automations/README.md) now. If you requested setup including scheduling, the agent should complete registration and verify all three entries. If you requested manual use only, stop after the check. Claude Code can run the same workflow manually.

**Before enabling jobs**, make sure the accessible conversations and documents may be processed by your configured agents and that reviewed summaries and permitted attachments may be stored in your private GitHub repository. The first runs can process older local sessions in batches. Git history persists after a file changes. Keep restricted material out of the collection sources.

## If something interrupts setup

- Confirm the active GitHub account and the private clone's fetch and push destinations. Engram requires a user-owned private repository with `main` as its default branch and no fork relationship.
- If creation succeeded but the first push did not, check the new repository's identity and privacy before finishing the push from the new clone. Resume with `start` inside the private clone.
- For an existing installation, preserve `.git/engram/` and `inbox/` when moving the folder. They hold local state and unprocessed files. Update skill links and re-register the prompts after a move.
- Pause the three jobs before disconnecting. Remove only the marked Engram block and the verified link for each client. Keep your private repository and local files until you have checked your backups.
