# Project Dashboard | Design 02

**Who acts next, and where?** Reviewed for planning · 21 December 2026 · [Implementation plan](Dashboard-plan-02.md)
Public repository [alexnosx/GitHub-projects-Handoff-Dashboard](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/tree/806e803) · Windows 1.1.5 · main at `806e803`

On GitHub, open [the interactive mockup file](Dashboard-design-02.html), select **Download raw file** and open the saved HTML in a browser. Use the switches above the window to compare five scenarios. They belong to the review, as do the captions and **How it works**. All projects and messages are fictional. The mockup simulates the existing GitHub, edit and clipboard actions. It reads no exchange files and makes no network requests.

**Review question.** Can a user find the next person and the right conversation, see a separate local request, and recover from an unreadable file without losing their place? The design passed independent review for planning. The local reader is still proposed.

## Decisions on 21 December 2026

| Decision | Change from Design 01 |
|---|---|
| Put the person, work and location in the existing **Next action** sentence. | Drop `waiting_for` and `communication`. No new fields, parser, migration, contact line or published details section. Update only the published handoff prompt and README for this part. |
| Only show repositories the user saved. | No scan or footer count for unrelated exchange folders. A per-project count is useful when that saved project has multiple open requests. |
| Use `AGENT_EXCHANGE_DIR` to enable local reading. | Confirm the proposed user-level Windows setting. Restart the app after setting, changing or removing it. No hardcoded personal folder or settings screen. |

These decisions supersede [Design 01](archive/Dashboard-design.md) wherever it differs. The existing four columns, project-name link, project details, default-branch source, cache and sort by published work time remain.

**Why one sentence?** The next action already has space for a reviewer and a reference. Separate fields repeated that information and could go stale. The local request can involve someone else, so it gets its own line.

## Walk through the mockup

| Select | Check |
|---|---|
| **GitHub only** | Field Notes says “Mira to review the reconnect fix in PR #42.” No local labels, setup prompt or empty sections. Existing handoffs still display verbatim. |
| **This PC** | A monitor under Next action identifies a separate pending request for Codex. Click the Field Notes row or arrow and choose **View message**. Closing and reopening keeps the request pending. Recipe Box shows an older request dated 11 Dec. The sample date is 12 Dec. |
| **GitHub offline** | Cached published information keeps its saved time. Local requests and their check time remain independent. |
| **Edge cases** | Field Notes shows a valid Codex request alongside a bad Claude file. Weather Map warns about a mismatched project. Recipe Box lists Pending above In progress. Trail Guide shows a generic recipient and preserves an unusual written date in details. |
| **Folder offline** | Published results remain readable. The footer explains that the local check failed. Click **Refresh** to simulate the folder becoming available again. |

## Public documentation and prompt

### Proposed README copy

**Write a useful next action.** Name who acts next, what they should do and where to follow up, when known. A role or public username is enough. Use a short reference early in the sentence. Keep private details out of the repository.

```markdown
## Next action
Mira to review PR #42 and confirm the reconnect fix.
```

**Optional local handoffs on Windows**

1. If your tools already share local handoff files, open **Edit environment variables for your account**. Create a user variable named `AGENT_EXCHANGE_DIR` with the full path of the existing exchange folder. Do not include quotation marks around the path.
2. Close and reopen Project Dashboard. Use **Refresh** after adding a request. To disable the feature, remove the variable and restart the app.
3. Look under **Next action** for a monitor and the word **Local**. Click the row, then **View message** to read the request. The dashboard never sends it, changes its state or uploads it.

For a saved repository named `field-notes`, the file below sits in `field-notes/To-Codex.md` under the exchange folder. Your local tools can use any recipient name in `To-<name>.md`. Only the State line is required. Separate the header and message with a blank line.

```text
State: Pending
From: Claude
Project: field-notes
Written: 2026-12-12 14:03 +02:00
Source: field-notes · fix/reconnect · a813f42

Review the reconnect fix at a813f42. Check whether a second reconnect can upload an offline draft twice. The 18 sync tests passed locally. Report any remaining failure with its trigger. Review only. Do not edit or push.
```

Use `Pending`, `In progress` or `Completed`. Completed requests disappear on the next local check. The folder name is the repository name from GitHub, independent of your dashboard nickname. Two owners can have repositories with the same name. Keep each folder unambiguous. After renaming a repository, edit its URL in the dashboard. Local requests stay on this computer.

### Proposed change to Copy handoff prompt

> In Next action, write one short sentence naming who acts next, what they should do and where to continue, when known. Put the key reference early. Use a role or public username when appropriate. Keep private names, paths, local messages and secrets out. Do not invent missing details.

Keep the current approval language, state format and timestamp rules. No automatic rewriting of existing handoffs. No changes to global agent instructions.

## Local display contract

**Discovery.** With the variable unset or blank, perform no local lookup. With it set, look only in the directory for each saved repository. Match its GitHub repository name case-insensitively. Inspect direct regular files named `To-<nonempty recipient>.md`. Ignore `Roles.md`, backups, subfolders and other files. Do not follow links outside the configured folder or use a message field to choose a file. No recipient allowlist.

**Identity.** Show “Matched by folder name” and the folder name in local details. This is a name match, not proof of GitHub ownership. If two saved owners share a name, warn and withhold the ambiguous messages. When a nonempty Project header disagrees with the matched name, show **Project mismatch** and withhold that file's contents. Keep valid sibling requests available. Never infer pending work from a role assignment.

**Reading.** Read the header up to the blank line. Split each line at its first colon. Require one recognized State. Unknown lines, including `Withdrawn:`, are harmless. Ignore completed files, including withdrawn reviews. Show a short warning for unreadable files, invalid text or missing, conflicting or unknown state. Never treat a bad file as an empty queue. From, Project, Written, Source and message body are optional. If the body is absent, keep the request visible and omit View message. Never render content as executable instructions or links.

**Ordering and dates.** Show Pending first, then In progress. Within each group, sort by recipient name. In progress records a claim and can include interrupted work. For a known date other than today on the user's PC, show the date in the overview, including the year when different. With multiple requests, show the oldest known non-today date beside the count. Preserve an unparseable Written value as plain text in details. Never invent a date from the file modification time.

**Overview.** Keep the project state and last assistant intact. Under Next action, reserve one of the three text lines only if local information exists. Show a monitor, Local, recipient and state, or an open count for multiple requests. Reserve room for an older date and a warning icon. At narrow widths shorten the recipient before losing state or date. Give the full wording in details. If one file is bad and another is valid, retain the valid cue with a warning icon. A warning alone uses the same slot. Do not change project order or published timestamps.

**Details.** Show each active request separately with the available sender, recipient, state, written time and source. Collapse each message initially. Before revealing one, recheck the selected file. If it changed, reload its details and keep the replacement collapsed. If it disappeared or completed, clear the old body. On refresh or refocus apply the same rule to an open message. Do not write to the exchange, GitHub, logs or the published cache with local data.

**Refresh and recovery.** Check local results on startup, Refresh, changes to the saved list and return to the app from another window. Ignore focus changes between child controls. Skip row redraws when the displayed results are unchanged. When a change requires a redraw, preserve scroll position and restore the focused control by repository and control type. Never take focus from an open dialog. Refresh local information even if GitHub fails. A missing project subfolder is normal. An unreachable configured root produces one footer warning and clears stale local indicators. Retry when focus returns or the user refreshes. No polling.

## Independent review and acceptance

| Review concern | Design 02 check |
|---|---|
| Mismatch and partial failure | Warning is visible, the wrong body stays hidden, valid requests still open. Fix the file and refresh to clear the warning. |
| Compatibility | Old handoffs remain valid. A file with just State works. Unknown metadata is ignored. A malformed date stays readable. A third recipient works. |
| Privacy | No unsaved folder scan, no unmatched count, no local content in GitHub or cache. Two saved owners with the same name cannot display each other's requests. |
| Keyboard and refresh | Tab to a row arrow. Switch out and back with unchanged content, then with a changed request. Verify focus, scroll, the correct row and open dialog. Check both success and failure. |
| Native layout | Verify the actual Windows app at 790 px minimum width, at 125% and 175%, including movement between monitors. Test long recipient names, dates, cached warnings and two-line actions. The browser preview cannot prove native text fit. |

## Review record

The first review identified three problems in the local view. A bad file could hide another request, old requests could look current, and a redraw could reset keyboard focus. Design 02 keeps good requests visible, dates older ones and preserves focus. The re-review closed the Design 01 findings and identified two implementation checks. A slow folder must never block the window, and a file with a UTF-8 byte order mark must still be readable.

**Review boundary.** The mockup demonstrates examples with simulated state. No native code, environment variable, installer, live integration or exchange reader has been changed. Remaining checks require an authorized implementation. Reviewers should report a concrete failure, its effect and the smallest correction. Defer unrelated requests.

Relevant 1.1.5 source: [handoff prompt and parser](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/blob/806e803/handoff.py), [saved identity and sorting](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/blob/806e803/portfolio.py), [window, refresh and details](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/blob/806e803/dashboard.pyw).
