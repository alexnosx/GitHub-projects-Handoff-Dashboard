# GitHub Projects Handoff Dashboard

Independent project, not affiliated with GitHub. It doesn't use GitHub Projects boards.

Pick up where you left off across GitHub repositories. This Windows app shows each project's status, next action, last update and AI assistant in one place.

![Project Dashboard showing the status and next action for five fictional projects](docs/dashboard.png)

Each row comes from a small [HANDOFF.md](HANDOFF.md) file on the repository's default branch. The dashboard reads that file through GitHub CLI without cloning the repository. You can write it yourself or ask a coding assistant to maintain it. The app needs no AI API key or separate server.

## Run on Windows

Download the installer from [Releases](https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard/releases) and open it. Windows may warn about an unknown publisher because the installer is not signed. Version 1.3.0 is a pre-release and has not been tested on a second PC yet.

To run from source, install Python 3.13 x64 with Tk and [GitHub CLI](https://cli.github.com/). Open PowerShell in this folder and run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe dashboard.pyw
```

## Choose your projects

1. Click **Get projects from GitHub**. The app uses the active GitHub CLI account for GitHub.com. If prompted, choose **Sign in to GitHub**, copy the one-time code and [review the permissions](#github-permissions) before approving access in your browser.
2. The picker starts with nothing checked. Tick the repositories you want to add, including any shared private projects, then click **Add selected**. Use **Select all** only if you want every repository in the list.
3. Click a project name to open GitHub. Click the status or arrow for the full handoff. **Edit** lets you rename a project locally or remove it from this computer.

The picker skips projects you already saved. Search filters the list without changing selections. **Add selected** includes checked items hidden by a search. You can also use **Enter URL manually**.

## Give a project its first handoff

A project without a handoff still appears in the list. Open its details, click **Copy handoff prompt** and paste it into your coding assistant in that project's workspace. Review the draft, publish it as `HANDOFF.md` in the repository root on the default branch and click **Refresh**.

You can also create the file by hand. Here is a complete example.

```markdown
---
description: "A notebook that syncs field observations between devices."
state: active
last_worked_on: "2026-12-10T14:30:00+02:00"
last_assistant: "Claude"
---

## Status
Offline drafts now sync when the connection returns. All 18 sync tests pass.

## Next action
Mira to review PR #42 and confirm the reconnect fix.
```

After renaming a repository, edit its URL in the dashboard.

Use `active`, `waiting`, `paused` or `done`. Include a time zone in `last_worked_on`. The dashboard sorts by that timestamp, so a decision can move a project to the top even when no code changed. Any assistant name works. A missing name displays as **AI assistant**.

For ongoing work, add this instruction to your assistant's project rules.

> Update the root HANDOFF.md after meaningful work, verification, an agreed decision or a change to the next action. Skip brainstorming. Keep Status and Next action to one or two sentences each. In Next action, put the key reference early and name who acts next, what to do and where to continue when known. Record the current system time with its time zone and your assistant name. Keep secrets and personal data out. Ask before committing or pushing to the default branch.

## See local handoffs on Windows

Use the existing Next action sentence for who, what and where. No extra fields are required. If your tools also share handoff files on this PC, the dashboard can show open requests on a separate line under **Next action**. The dashboard checks only saved repositories and never counts unrelated folders.

1. Open **Edit environment variables for your account**. Create a user variable named `AGENT_EXCHANGE_DIR` with the full path of the existing exchange folder. Do not include quotation marks around the path.
2. Close and reopen Project Dashboard. Restart the app after setting, changing or removing the variable. Use **Refresh** after adding a request.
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

Use `Pending`, `In progress` or `Completed`. Completed requests disappear on the next local check. The folder name is the repository name from GitHub, independent of your dashboard nickname. Two owners can have repositories with the same name. Keep each folder unambiguous. Links are not followed. Local requests stay on this computer.

## GitHub permissions

The dashboard only reads from GitHub. It needs read access to [repository metadata](https://docs.github.com/en/rest/repos/repos#list-repositories-for-the-authenticated-user) and [repository contents](https://docs.github.com/en/rest/repos/contents#get-repository-content) to list projects and fetch `HANDOFF.md`. It does not publish changes or send files to an AI service.

**GitHub CLI sign-in grants broader access.** The [bundled CLI's browser flow](https://github.com/cli/cli/blob/v2.96.0/internal/authflow/flow.go#L34-L35) requests `repo`, `read:org` and `gist`. The [repo scope](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps) includes write access to public and private repositories within your account's permissions. Choosing projects in the dashboard only changes your local list. It does not narrow the token's permissions.

## Credentials and local data

- [GitHub CLI](https://cli.github.com/manual/gh_auth_login) normally stores your token in the system credential store. If that fails, it can save the token in a plain text file. The dashboard warns you when the CLI reports this during sign-in. An existing login may already use file storage.
- To check where the token is stored, run `gh auth status --hostname github.com --active` if GitHub CLI is on your PATH. Keep the output private. If you installed the app with the MSI, use its bundled CLI in PowerShell instead.

  ```powershell
  & "$env:LOCALAPPDATA\Programs\Project Dashboard\_internal\gh.exe" auth status --hostname github.com --active
  ```

- If you see the warning, check Windows Credential Manager before signing in again. If the file may have been exposed, [revoke GitHub CLI access](https://docs.github.com/en/apps/oauth-apps/using-oauth-apps/reviewing-your-authorized-oauth-apps) in **GitHub Settings > Applications > Authorized OAuth Apps**. This can affect other uses of GitHub CLI. Uninstalling the dashboard does not revoke access.
- The sign-in button copies a one-time device code. **Copy handoff prompt** copies the repository URL and instructions. Only paste the code into GitHub and only share the prompt with an assistant you trust.
- Each Windows user has a separate list and cache in `%LOCALAPPDATA%\ProjectsDashboard`. The files `projects.json` and `cache.json` are plain text. A cached handoff can remain readable after access changes or after uninstall. Keep these files private.
- A failed refresh shows the error and the saved time if an earlier handoff is available. The app cannot detect unpublished work. Everyone who can read a repository can read its published handoff.

## Test and build

Run the tests from the source environment above on Windows with a desktop session. Tests use sample data and temporary profiles.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

To build the MSI, install the x64 .NET 8 runtime and [GitHub CLI 2.96.0 x64](https://github.com/cli/cli/releases/tag/v2.96.0). The script checks the GitHub CLI binary hash and downloads WiX 5.0.2 and its UI extension from NuGet on the first build.

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe build_windows.py
```

The build produces an unsigned, per-user installer at `dist\Project Dashboard.msi` with Python and GitHub CLI included. Close the app before upgrading. The installer keeps your local project list. For a new release, increment the version in `installer.wxs` and `dashboard.pyw` and retain the upgrade ID and component registry paths.

## License

[MIT](LICENSE) © 2026 Alexandru Pop. The bundled GitHub CLI has its [own license](github-cli-LICENSE.txt).
