# Project Dashboard | Design 02 implementation plan

**Awaiting implementation approval · 21 December 2026**

[Public main at 806e803](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/tree/806e803) · [Design](Dashboard-design-02.md) · [Five scenarios](Dashboard-design-02.html)

**What the user sees.** Next action names who acts, what to do and where. When enabled, a separate local line shows open requests. Opening a message leaves it untouched. GitHub-only users keep the same four columns and workflow.

**Roles and scope.** Claude Opus implements after maintainer approval. Codex plans and independently reviews. The public repository is the source of truth for the design, plan, decisions and subsequent changes. Check the current branch and published baseline before starting. Keep private exchanges local. No new dependencies, installer changes or release are part of this plan.

## Order of work

Use temporary profiles, fictional data and simulated GitHub responses. Start each behavior change with a failing test, then verify the correction.

**1. Published guidance · `handoff.py`, `README.md`, `tests/test_dashboard.py`**

Update the copied prompt and README example to put the key reference early. Use “Mira to review PR #42 and confirm the reconnect fix.” Keep the existing fields, parser, privacy and approval language. Test the copied prompt and an old handoff. Document the exchange example from Design 02 and include “After renaming a repository, edit its URL in the dashboard.”

The [three decisions](Dashboard-design-02.md#decisions-on-21-december-2026) are recorded in the design. When the feature ships, replace the README preview with usage instructions:

> Use the existing Next action sentence for who, what and where. No extra fields are required. The dashboard checks only saved repositories and never counts unrelated folders. To enable local handoffs, set the Windows user variable `AGENT_EXCHANGE_DIR` to the exchange folder’s full path. Restart the app after setting, changing or removing it.

**2. Local reader · new `exchange.py` and `tests/test_exchange.py`**

Read only direct `To-<name>.md` files in saved repository folders. Skip links outside the root. Unset means no reads. Missing subfolders are normal. Decode with `utf-8-sig` so a byte order mark before State works. Apply Design 02’s header, ordering, date and warning rules. Keep local data out of GitHub, cache and logs.

Test identical results with and without that mark, State alone, unknown headers, malformed dates, empty bodies, withdrawn and completed requests, duplicate repository names, mismatches and invalid files beside valid ones. Verify Pending comes first. Accept `To-Codex-old.md` as recipient `Codex-old`.

**3. Background checks · `exchange.py`, `dashboard.pyw`, both test files above**

Use the thread and queue pattern in `portfolio.RefreshWorker`, independent of GitHub. All filesystem checks, including folder availability and message rechecks, run off the Tk interface thread. Tk alone updates widgets. Run one local check at a time on startup, Refresh, saved-list changes, return from another app and before revealing a message. Ignore internal focus moves. Combine repeated triggers into one follow-up, retaining a still-valid reveal request.

Tag work with the saved-list revision. Discard outdated results and recheck the newest list. Reveal only after a fresh read confirms the same file contents, project and open dialog. Clear or collapse changed, completed or missing requests. Never reveal a replacement automatically.

Hold a simulated read open to reproduce the reported 21-second share delay. Verify responsive navigation and close, no overlapping checks, no stale result after an edit, no late reveal in another dialog, and recovery after either source fails independently.

**4. Overview and details · `dashboard.pyw`, `overview.py` if needed, `tests/test_dashboard.py`**

Use two action lines plus one local line only when needed. Measure rendered text at the active scale. Reserve warning and older date first. Shorten the recipient, then use the monitor icon with “In progress · 11 Dec” or “2 open · 11 Dec” if needed. Keep full labels, “Matched by folder name” and separate collapsed messages in details.

Skip unchanged redraws. Preserve scroll and keyboard focus by project key and control when redrawing. Keep dialog focus intact. Test unchanged and changed results, retries and message replacement.

## Verification and handback

Run `python -B -m unittest discover -s tests -v` on Windows. In the actual app, repeat all five scenarios at the 790 px minimum, at 125% and 175%, moving the window both ways. Check the roughly 176 px action cell at 125%, long recipients, both compact labels, warnings, keyboard focus and scrolling. Capture fictional examples only.

These are future checks. The browser design cannot prove Windows layout, real file access or responsiveness. When authorized, Opus hands off the published branch and exact commit, changes, results and gaps to Codex for independent review. The maintainer decides whether to start implementation and verification.
