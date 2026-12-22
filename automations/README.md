# Scheduling Engram in Codex

All three jobs run **on your computer**, where the source files live. Their definitions travel in [jobs.json](jobs.json) and [prompt.md](prompt.md). Each installation binds them to its own private clone. The desktop app holds the actual registrations. A GitHub fork cannot grant access to a computer or turn on a local schedule.

| Job | Japan time | Responsibility |
| --- | --- | --- |
| Dream | Every day at 10:00 and 20:00 | Consolidate unprocessed sessions and inbox files. Update human and agent tasks. |
| Timeline | Every day at 10:00 | Reconstruct yesterday from source conversations and Git. Repair missing dates and late entries independently. |
| Weekly | Sundays at 14:00 | Review duplicates, conflicting claims, old information, tags, hierarchy and links. |

## Register or update

Use the following procedure in the **Codex desktop app** after [setup](../SETUP.md). Run it again after changing schedules or moving the private clone.

1. In the private clone run `python -X utf8 setup_engram.py check` and `python -X utf8 setup_engram.py jobs`. Use the same `--clients` option used during setup. This validates the destination and renders names, local paths, prompts, schedules and model choices. No registration is performed by the Python command. `preview` is an offline example with a fictional owner.
2. Inspect existing local automations. Match by the first prompt line (`ENGRAM_AUTOMATION` and the mode) **and this private clone**. Reuse matching IDs. Resolve ambiguous duplicates before enabling anything. Use the local project for the private clone or its enclosing workspace. Never schedule in the public fork.
3. Register the three independent local jobs with the app's automation tool. Use the exact rendered prompt and model settings. Check the host timezone and preserve the Japan-time instants, including the weekday. If a model, a required capability or the requested timezone is unavailable, describe the gap and agree on a replacement before enabling that job. Each registered job starts a new session. Keep notification choices on updates.
4. Read each registration back. Compare the prompt, active status, target, model, effort and next run time. Report any mismatches. Keep local IDs, credentials and machine paths out of Git. A scheduled run still needs access to local files, GitHub CLI authentication and permission to write and merge.

## What runs

- [Agent roles](../skills/dreaming/references/agents.md) define the independent extraction, linking, checking, integration and task passes. The repository defaults name the preferred models. Check availability in your app.
- [Operations](../skills/dreaming/references/operations.md) describe `begin`, `check`, the review record, `publish` and recovery. Read any existing run before retrying. The two morning jobs have separate working copies.
- GitHub receives reviewed changes in private pull requests. The jobs can merge those changes automatically. A merge never marks an article as human-approved.
- To pause collection, pause the jobs in Codex. Removing a Markdown file does not disable a scheduled job.
