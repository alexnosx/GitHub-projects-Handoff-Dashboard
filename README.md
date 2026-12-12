# GitHub Projects Handoff Dashboard

Pick up where you left off across GitHub projects. This Windows app shows each project's status, next action, last update and AI assistant in one place.

![Project Dashboard showing the status and next action for five fictional projects](docs/dashboard.png)

Each row comes from a small [HANDOFF.md](HANDOFF.md) file on the repository's default branch. The dashboard reads that file through GitHub CLI without cloning the repository. You can write it yourself or ask a coding assistant to maintain it. The app needs no AI API key or separate server.

## Run on Windows

If you have the MSI, double-click it and open **Project Dashboard** from Start. The installer includes Python and GitHub CLI. It installs for the current Windows user. The MSI built by this repository is unsigned.

Already using Project Dashboard? This package upgrades the existing app and uses the same local project list. Close the app before upgrading.

To run from source, install Python 3.13 x64 with Tk and [GitHub CLI](https://cli.github.com/). Open PowerShell in this folder and run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe dashboard.pyw
```

## Choose your projects

1. Click **Get projects from GitHub**. If prompted, choose **Sign in to GitHub**, copy the one-time code and approve access in your browser. The app uses the active GitHub CLI account for GitHub.com.
2. On an empty dashboard, all available repositories start checked, including shared private projects. Untick any you want to leave out or use **Clear all** and pick a few. Click **Add selected**.
3. Click a project name to open GitHub. Click the status or arrow for the full handoff. **Edit** lets you rename a project locally or remove it from this computer.

Once you have saved projects, the picker offers only new repositories and starts with nothing checked. Search filters the list without changing selections. **Add selected** includes checked items hidden by a search. You can also use **Enter URL manually**.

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
Test editing the same note on two devices.
```

Use `active`, `waiting`, `paused` or `done`. Include a time zone in `last_worked_on`. The dashboard sorts by that timestamp, so a decision can move a project to the top even when no code changed. Any assistant name works. A missing name displays as **AI assistant**.

For ongoing work, add this instruction to your assistant's project rules.

> Update the root HANDOFF.md after meaningful work, verification, an agreed decision or a change to the next action. Skip brainstorming. Keep Status and Next action to one or two sentences each. Record the current system time with its time zone and your assistant name. Keep secrets and personal data out. Ask before committing or pushing to the default branch.

## Access and local data

- The app reads repository names, metadata and handoffs. It does not publish changes or send files to an AI service. The prompt goes to your clipboard.
- [GitHub CLI handles authentication](https://cli.github.com/manual/gh_auth_login). Its browser login can request broader access than the dashboard uses. Review the permissions before approving. Removing the dashboard does not revoke GitHub CLI access.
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

The build produces `dist\Project Dashboard.msi`. For a new release, increment the version in `installer.wxs` and retain the upgrade ID and component registry paths.

## License

[MIT](LICENSE) © 2026 Alexandru Pop. The bundled GitHub CLI has its [own license](github-cli-LICENSE.txt).
