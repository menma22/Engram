<p align="center">
  <img src="docs/engram.png" width="100%" alt="Engram — a neural trace dissolving into a digital signal">
</p>

<h3 align="center">Long-term memory for Codex and Claude Code</h3>
<p align="center">Pick up a decision in another session. Follow it back to the words that shaped it.</p>

<p align="center">
  <a href="#quickstart"><b>Quickstart</b></a> &nbsp; · &nbsp;
  <a href="#how-it-remembers">How it works</a> &nbsp; · &nbsp;
  <a href="automations/README.md">Automations</a> &nbsp; · &nbsp;
  <a href="#why-engram">Philosophy</a> &nbsp; · &nbsp;
  <a href="README.ja.md">日本語</a>
</p>

---

> **“Why did we give invitation links a 24-hour lifetime?”**
>
> “The pilot team shares a front desk. We wanted each link to expire before the next shift took over. That decision applied to the pilot. We left the production policy open.”

This is an example of the answer Engram is designed to support. A good memory tells the next agent **who decided, why, where the evidence lives, and what is still open**. You can inspect the note in a text editor, trace the original message and change your mind in a pull request.

Engram turns selected conversations and files into linked Markdown in a private Git repository. Codex and Claude Code share the same notes. A fresh session can look up the relevant project when it needs context.

## Quickstart

**[Fork Engram](https://github.com/menma22/Engram/fork)** and open a local clone of your fork in Codex. Or [create a private copy from the template](https://github.com/menma22/Engram/generate) for a fresh history. You need Python 3.11+, Git and a signed-in [GitHub CLI](https://cli.github.com/).

Review [which AI settings will change](SETUP.md#before-installation) or run `python -B -X utf8 setup_engram.py plan`. Paste this into the Codex desktop app to set up both clients and the local schedule.

```text
Follow SETUP.md to install Engram for Codex and Claude Code. Use a private
repository for my memory. Register and verify the six local Codex jobs
from automations/README.md. Report the private path and the next run times.
```

Prefer to start manually? Run these commands from the clone.

```sh
python -m pip install -r requirements.txt
python -X utf8 setup_engram.py start
```

From a public fork, the installer creates a separate private repository and a local copy at `~/Engram-private`. From a private template copy it connects that directory in place. It links the shared skill and updates only the Engram section in each client's global instructions. You can also [install a single client](SETUP.md).

**Open the printed private folder in a new session**, run `python -X utf8 setup_engram.py check` and ask your agent to show you the project index. When installing just one client, use the same `--clients` flag for the check.

> [!IMPORTANT]
> [Public forks stay public](https://docs.github.com/en/pull-requests/reference/forks). Keep personal files in the verified **private** clone. The two commands above do not read conversations or schedule jobs. [Register the jobs in Codex](automations/README.md) when you are ready to process local history and allow private PR merges.

## How it remembers

| When | What the agent does | What you can open |
| --- | --- | --- |
| You ask about earlier work | Follows the project tree, related notes and source references | [Project index](project-list.md) |
| You hand over a document | Copies it into an ignored, local folder for its project | [Inbox](inbox/README.md) |
| A conversation ends | The next Dream run extracts decisions, research, mistakes and tasks | [Article template](skills/dreaming/references/記憶記事のひな形.md) |
| You return days later | The timeline connects events, decisions and files that changed | [Daily journal](timeline/README.md) |

### One question, one note

Each note has a stable ID, a specific purpose, a summary of up to 200 characters, a type, tags and one primary project. Related projects and annotated links tell you how a decision affects other work. Headings separate claims from their evidence. A list records alternatives. A numbered list makes a procedure reproducible.

**A merged PR records an edit. Human approval is a separate field.** `human_approved` stays `null` until the person explicitly accepts or rejects the claim. Revisions keep the same file and ID. Git preserves what changed.

[Writing rules](skills/dreaming/references/article.md) · [Project and goal structure](skills/dreaming/references/projects.md) · [Types](type-list.md) · [Tags](tag-list.md)

### What the next agent needs

A decision records what the team chose. An [AI lesson](skills/dreaming/references/AI教訓のひな形.md) records how to handle the next similar situation. Each project keeps its rules in `project.md` and one lesson per file in `lessons-for-AI/`. [Profiles](profiles/README.md) distinguish your preferences from an agent’s role. Each project stores [skills](skills/README.md) for complete jobs in `skills/work/` and supporting techniques in `skills/tools/`. Share a single copy at the nearest applicable parent or at the root. The shared `dreaming` skill keeps its original path.

Create a project in your private working copy. The command also builds its index and updates the parent. Replace the example names with your own. For a top-level project, use `--parent projects/`. Add `--kind goal` to track an outcome.

```sh
python -X utf8 skills/dreaming/scripts/create_project.py "Print edition" --parent "Publishing" --summary "Deliver the first print run"
```

The [entry point](AGENTS.md) tells a new agent where to look. Start with the timeline for recent work, narrow the search to the project, then follow the evidence. [Design notes](docs/agent-memory.md) · [Related work (Japanese)](docs/memory-systems.ja.md)

### Six local jobs

| Job | Japan time | What changes |
| --- | --- | --- |
| **Dream** | Daily · 10:00 and 20:00 | Drafts from unprocessed sessions, checks evidence, links notes, reviews lessons and project rules, checks profiles and updates tasks. |
| **Timeline** | Daily · 10:00 | Reconstructs the previous day independently and fills in later evidence. |
| **Skill Scout** | Daily · 11:00 | Considers every purposeful request, including first attempts. Proposes workflows and supporting tools for your approval. |
| **Weekly** | Sunday · 14:00 | Flags conflicting decisions, duplicate notes, stale information and broken links. Suggests finished or inactive projects and goals for [archiving](skills/dreaming/references/archive.md). |
| **[Recall](skills/dreaming/references/recall.md)** | Every other Sunday · 13:00 | Tests whether another agent can find decisions, handle revisions, take over work, apply lessons and acknowledge missing evidence. |

The [agent workflow](skills/dreaming/references/agents.md) separates drafting, linking, checking and integration. Dream, Timeline, Curate and Weekly use separate working copies and merge reviewed changes through private PRs. Skill Scout reports its findings to you without changing the repository. Dream advances its processing position only after confirming the result locally. [Recovery guide](skills/dreaming/references/operations.md)

Weekly asks before archiving. Once you approve the project and its descendants, a separate change moves the whole folder to [archive/](archive/). The [project index](project-list.md) and each archived project preserve the original path back to its parents.

### What leaves your machine

- The [collector](skills/dreaming/references/collection.md) reads available local Codex and Claude Code sessions. Saved ChatGPT thread JSON is optional. Agents process selected context through your configured model providers.
- Raw conversation archives, drafts, processing records and the inbox stay out of Git. Reviewed notes, lessons, project rules, profile entries, source references, permitted attachments and journals go to your private GitHub repository.
- The first runs can process older conversations. Check source permissions before enabling them. The weekly review can flag a mistake. It cannot decide what you meant.

## Why Engram

In [*Cyberpunk 2077*](https://cdn-s-cyberpunk.cdprojektred.com/cosplay-guides/ALT_CUNNINGHAM_COSPLAY_GUIDE_EN.pdf#page=2), an engram carries a digital imprint of a person's memories and personality. In [neuroscience](https://picower.mit.edu/discoveries/engrams-mapping-and-manipulating-memories), an engram is the physical trace left by an experience.

**What should survive when the chat window closes?** The reason behind a choice. The condition that would change it. The exact words you would want to check before acting on it again.

That is why the memory is made of files you can open, links you can follow and a history you control. You should be able to change tools and take the reasoning with you.

---

<p align="center">
  <a href="AGENTS.md">Agent entry point</a> &nbsp; · &nbsp;
  <a href="skills/dreaming/SKILL.md">Dreaming skill</a> &nbsp; · &nbsp;
  <a href="SETUP.md">Installation</a> &nbsp; · &nbsp;
  <a href="docs/banner-prompt.md">Artwork</a>
</p>

## Find a memory

Keep one idea per file in [ideas/](ideas/). You can link it to projects later without committing to the work.

Use the [search agent and command list](AGENTS.md) to follow a [person](people-list.md) across projects, look up [subject knowledge](library-list.md), or trace a decision to its source. The local search supports exact metadata filters and text matching.
