# Project Dashboard | Who’s next, and where?

**Archived on 21 December 2026.** [Design 02](../Dashboard-design-02.md) supersedes this draft. The two extra header fields below were dropped after review. This page preserves the original proposal and its trade-offs.

**Recommendation.** Keep the four existing columns. Show the person and conversation from GitHub under the project name. Show a separate line under Next action for an outstanding request on this PC. Both can be true at once.

Open [the interactive design](Dashboard-design.html) in a browser. It runs offline with fictional projects. The scenario switch, captions and How it works are review aids outside the proposed application window. The existing GitHub, editing and clipboard actions are simulated. No live connections or file reads are needed to review this design.

## Walk through the change

1. Select **GitHub only**. Field Notes is active. Mira is reviewing PR #42. The last assistant was Claude. Those are three distinct facts. Trail Guide has only a location. Studio Calendar has neither new field.
2. Select **This PC**. The first row still shows Mira and PR #42. A blue monitor under Next action shows a separate pending request to Codex. The order and published work times stay put.
3. Click the Field Notes row or its arrow, then **View message**. Check the recipient, written time, source and exact message. Close and reopen it. The request remains pending. Only the recipient agent handles Engage.
4. Select **GitHub offline**. Check the saved time for each published handoff. The local check has its own time. It can succeed while GitHub is down.
5. Select **Edge cases**. Open Recipe Box to inspect two outstanding requests. Field Notes has a bad local file. Weather Map has only the next person. Each project remains independently usable.

## Decisions for review

| Question | Proposed answer |
|---|---|
| Where should both items appear? | Keep the published contact under Project and put a local request under Next action. An inbox, a new column and a second project list would add another navigation path. |
| How does a stranger use it? | Add one or two optional lines to a normal handoff. No extra software, private directory or AI account is needed for the published information. |
| How do local users opt in? | Set one user-level folder path once, proposed as the Windows environment variable `AGENT_EXCHANGE_DIR`. The app then detects matching files automatically. A personal installation can have its assistant set this with permission. The public app ships without a personal path or mandatory setup. |
| Which local projects appear? | Only repositories already selected in the dashboard. Untracked folders and standalone local experiments stay out of the public portfolio. Supporting those would require a separate project model. |
| What does the app control? | Display only. No sending, editing, approving, claiming, waking agents or changing their state. The dashboard never acts on instructions in a file. |

**Direction accepted for design on 21 December 2026.** The project kept the existing overview and project details over a separate inbox for the first version. Published information should be useful to anyone using the repository. Local handoffs are optional. Exact placement and one-time folder selection remain proposals for review.

## Published information

The root `HANDOFF.md` on the default branch stays authoritative for the published project. Example with both optional fields:

```markdown
---
description: "A field journal for research teams."
state: active
last_worked_on: "2026-12-12T13:47:00+02:00"
last_assistant: "Claude"
waiting_for: "Mira"
communication: "GitHub PR #42"
---

## Status
Offline drafts now sync when the connection returns. All 18 sync tests pass.

## Next action
Review the reconnect fix before merging.
```

| Optional field | Meaning | Example |
|---|---|---|
| `waiting_for` | Person, role, team or assistant expected to respond. Independent of project state. | `"Design team"` |
| `communication` | Where to continue the discussion. Prefer a recognizable location or reference. | `"Issue #18"`, `"Weekly design meeting"` |

Both fields are plain text. Display both as “Mira · GitHub PR #42”, the person alone as “Waiting for Mira”, or the location alone as written. Trim whitespace. Omit blank fields. If a valid YAML header contains a non-text optional value, ignore that field and explain it in details. Keep other valid content. Broken YAML and missing required fields retain the current error and cache behavior. Avoid automatically turning references into links.

No inferred owner from Next action, no inferred project state from a name, and no inferred next actor from the last assistant. Remove obsolete fields when the conversation ends. The existing handoff prompt should mention the optional fields and public visibility. Never populate them from the local exchange.

## Local information

Read only the two expected recipient files for each selected repository under the configured folder. Match the repository name from its GitHub URL, never the editable display name. Example:

```text
<exchange folder>/field-notes/To-Codex.md

State: Pending
From: Claude
Project: field-notes
Written: 2026-12-12 14:03 +02:00
Source: field-notes · fix/reconnect · a813f42

Review the reconnect fix at a813f42. Check whether a second reconnect can upload an offline draft twice. The 18 sync tests passed locally. Report any remaining failure with its trigger. Review only. Do not edit or push.
```

Use the existing Engage header, with the recipient taken from the filename. A local message body is plain text. The GitHub fields are separate from this format. No change to either agent's exchange protocol is needed.

| Local observation | Overview | Details |
|---|---|---|
| No opt-in, no matching file, or Completed | No local line | No local section. A withdrawn request marked Completed stays hidden. |
| Pending | Local · Codex · Pending | Sender, recipient, time written, source and View message |
| In progress | Local · Claude · In progress | Same fields. The state records a claim, never proof that the agent is currently running. |
| Two open files | Local · 2 open handoffs | Show both separately, pending first. Each has its own message toggle. |
| Unreadable file or invalid header | Local file unreadable | Explain how to retry. Keep any valid second request visible. |
| Configured root unavailable | One footer warning | Keep GitHub available. Do not treat an unavailable folder as an empty queue. |

**Avoid false external status.** A persistent reviewer in `Roles.md` says who would review. It does not prove a review was requested. A one-task assignment may exist only in chat. Display an external review only when explicitly described in published fields. Do not infer it from missing local files.

**Avoid misrouting.** The app identifies a repository by owner and name. Engage uses only its name. If two selected owners share that name, do not attach the same local message to both. Show an ambiguity warning and withhold the message. Suppress mismatched project headers. A repository rename must never silently reassign an old local message.

## Refresh, privacy and layout

- Read local headers at startup, on Refresh and when the main window regains focus after using another application. Recheck the relevant file before revealing its body. If it changed or disappeared, refresh the details and keep the new body collapsed. Reading never changes a file.
- GitHub fetch and local lookup can succeed or fail independently. Preserve the existing GitHub cache warning and sort by published `last_worked_on`. Never use the local written time to redate a project. No continuous polling.
- Read only expected regular files within the configured directory. Avoid following links or directory redirects outside it. Do not use any path found inside a message to open a file. Keep local metadata and bodies out of the GitHub cache, repository, logs and network requests. Reveal bodies only on explicit selection.
- Preserve the current project-name link, row selection, keyboard operation and scroll position. Keep the four columns. Use the existing third text line for the published contact. With a local indicator, reserve the third line of Next action and preview the action in two. Truncate long previews with an ellipsis. Details show full values. Pair every cue with text.
- No migration of saved projects. No new service, API key, database, dependency, installer identity or agent-specific setup for a GitHub-only user.

## Review checks before implementation approval

1. Can someone identify who is expected to respond and where, without reading the whole status? Can they distinguish that person from the last assistant?
2. With both sources visible, can someone tell whether the review in GitHub and the request on this PC are separate? Is the monitor line clear enough at the existing minimum window width?
3. Does the proposed one-time folder setting meet the public installation requirement? Should anything beyond saved GitHub repositories be in this release?
4. Does opening a pending message leave both files and timestamps untouched? Does a replaced message stay collapsed until explicitly opened?
5. Confirm an old-format file, an invalid optional field, duplicate names, offline GitHub, missing folder, two active recipients, malformed file and retry. A failure in one source must leave the other usable.
6. During implementation, verify the real Windows app at minimum width and while moving between 125% and 175% displays. Verify native keyboard focus, large text, cached warnings and long names. These are native acceptance checks, not claims about the prototype.

## Suggested README text

### Who is expected to respond?

Add `waiting_for: "Design team"` and `communication: "GitHub PR #42"` to the header of your root HANDOFF.md. Use either field on its own or omit both. The dashboard shows this information below the project name. Keep names and references appropriate for everyone who can read the repository.

If you use local agent handoffs, you can optionally point the dashboard at your exchange folder. A small monitor beside Next action identifies a request on this PC. Open project details to read it. The dashboard never sends the message or marks it taken.

## Source baseline

Public [1.1.5 source at 806e803](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/tree/806e803). The relevant files are [handoff.py](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/blob/806e803/handoff.py) for published fields and the prompt, [portfolio.py](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/blob/806e803/portfolio.py) for identity and sort order, and [dashboard.pyw](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/blob/806e803/dashboard.pyw) for the overview, details and refresh. This is a design for review. It does not change the application.
