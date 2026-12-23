# Scheduling Engram in Codex

All six jobs run **on your computer**, where the source files live. Their definitions travel in [jobs.json](jobs.json), the [integration prompt](prompt.md) the [proposal prompt](skill-scout.md) and the [evaluation prompt](recall.md). Each installation binds them to its own private clone. The desktop app holds the actual registrations. A GitHub fork cannot grant access to a computer or turn on a local schedule.

| Job | Japan time | Responsibility |
| --- | --- | --- |
| Dream | Every day at 10:00 and 20:00 | Consolidate unprocessed sessions and inbox files. Update human and agent tasks. |
| Timeline | Every day at 10:00 | Reconstruct yesterday from source conversations and Git. Repair missing dates and late entries independently. |
| Skill Scout | Daily · 11:00 | Consider even one quick adjustment on a first attempt. Suggest new or improved skills when the method can help again. |
| [Curate](../skills/dreaming/references/curate.md) | Daily · 12:00 | Review decisions and demonstrated successes using two agents and one shared input. |
| Weekly | Sundays at 14:00 | Review duplicates, conflicting claims, old information, tags, hierarchy and links. Suggest [projects and goals to archive](../skills/dreaming/references/archive.md). Only a separate, approved change moves them. |
| Recall | Every other Sunday at 13:00 | Give fresh agents questions about integrated records. Check their answers against evidence chosen in advance. |

## Register or update

Use the following procedure in the **Codex desktop app** after [setup](../SETUP.md). Run it again after changing schedules or moving the private clone.

1. In the private clone run `python -X utf8 setup_engram.py check` and `python -X utf8 setup_engram.py jobs`. Use the same `--clients` option used during setup. This validates the destination and renders names, local paths, prompts, schedules and model choices. No registration is performed by the Python command. `preview` is an offline example with a fictional owner.
2. Inspect existing local automations. Match by the first prompt line (`ENGRAM_AUTOMATION` and the mode) **and this private clone**. Reuse matching IDs. Resolve ambiguous duplicates before enabling anything. Use the local project for the private clone or its enclosing workspace. Never schedule in the public fork.
3. Register the six independent local jobs with the app's automation tool. Use the exact rendered prompt and model settings. For Recall set the weekly recurrence interval to two weeks (`interval_weeks` in the rendered output) and verify the interval as well as the weekday. Check the host timezone and preserve the Japan-time instants, including the weekday. If a model, a required capability or the requested timezone is unavailable, describe the gap and agree on a replacement before enabling that job. Each registered job starts a new session. Keep notification choices on updates.
4. Read each registration back. Compare the prompt, active status, target, model, effort and next run time. Report any mismatches. Keep local IDs, credentials and machine paths out of Git. A scheduled run still needs access to local files, GitHub CLI authentication and permission to write and merge.

## What runs

- [Recall](../skills/dreaming/references/recall.md) keeps the test key and outcomes under `.git/engram/recall/`. It reads the local main branch and never changes memory or starts a second automation.
- [Skill Scout](../skills/dreaming/references/skill-scout.md) uses its own local state under `.git/engram/skill-scout/`. Its first window begins at 11:00 Japan time the previous day. It checks all eligible conversations up to the actual start and resumes from the last completed review. It never uses `run.py` or edits skills.
- [Agent roles](../skills/dreaming/references/agents.md) define the independent extraction, linking, checking, integration and task passes. The repository defaults name the preferred models. Check availability in your app.
- [Operations](../skills/dreaming/references/operations.md) describe `begin`, `check`, the review record, `publish` and recovery. Read any existing run before retrying. The two morning jobs have separate working copies.
- GitHub receives reviewed changes in private pull requests. Dream, Timeline, Curate and Weekly can merge those changes automatically. A merge never marks an article as human-approved.
- To pause collection, pause the jobs in Codex. Removing a Markdown file does not disable a scheduled job.
