import json
import os
from pathlib import Path
import re
import subprocess
import sys

from handoff import InvalidHandoff


class GitHubReadError(RuntimeError):
    """A GitHub request failed and may succeed after a retry or access change."""


def _cli() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(__file__).with_name("gh.exe"))
    return "gh"


def begin_login() -> subprocess.Popen:
    # With redirected input gh prints a device code and waits for browser approval.
    return subprocess.Popen(
        [_cli(), "auth", "login", "--web", "--hostname", "github.com"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env={**os.environ, "NO_COLOR": "1", "GH_PROMPT_DISABLED": "1"},
    )


def device_code(line: bytes) -> str | None:
    match = re.search(rb"one-time code:\s*([A-Z0-9]{4}-[A-Z0-9]{4})\s*$", line)
    return match[1].decode("ascii") if match else None


def _request(endpoint: str, *options: str, timeout: int = 15) -> subprocess.CompletedProcess:
    command = [_cli(), "api", "--hostname", "github.com", *options, endpoint]
    try:
        return subprocess.run(
            command, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError as error:
        raise GitHubReadError("Install GitHub CLI (gh) and reopen the dashboard.") from error
    except subprocess.TimeoutExpired as error:
        raise GitHubReadError("GitHub request timed out. Check your connection and retry.") from error
    except OSError as error:
        raise GitHubReadError("GitHub CLI could not start.") from error


def _http_status(response: subprocess.CompletedProcess) -> bytes | None:
    match = re.search(rb"\(HTTP (\d{3})\)", response.stderr)
    return match[1] if match else None


def _request_error(response: subprocess.CompletedProcess) -> GitHubReadError:
    status = _http_status(response)
    detail = response.stderr.lower()
    if status == b"401" or response.returncode == 4 or b"gh auth login" in detail:
        return GitHubReadError("Sign in to GitHub to refresh your projects.")
    if status:
        return GitHubReadError(f"GitHub request failed (HTTP {status.decode('ascii')}).")
    return GitHubReadError("Could not reach GitHub. Check your connection and GitHub CLI login.")


def list_repositories() -> list[str]:
    # GitHub includes owned, collaborator and organization repositories by default.
    response = _request(
        "user/repos?per_page=100&sort=full_name&direction=asc",
        "--paginate", "--jq", ".[].full_name", timeout=60,
    )
    if response.returncode:
        raise _request_error(response)
    names = {}
    for line in response.stdout.splitlines():
        if not re.fullmatch(rb"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", line):
            raise GitHubReadError("GitHub returned an invalid repository list. Try again.")
        name = line.decode("ascii")
        names.setdefault(name.casefold(), name)
    return list(names.values())


def read_handoff(owner: str, repo: str) -> str:
    repository = f"repos/{owner}/{repo}"
    response = _request(f"{repository}/contents/HANDOFF.md", "-H", "Accept: application/vnd.github.raw+json")
    if response.returncode == 0:
        try:
            return response.stdout.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise InvalidHandoff("HANDOFF.md must be UTF-8.") from error
    if _http_status(response) != b"404":
        raise _request_error(response)

    metadata = _request(repository)
    if metadata.returncode:
        if _http_status(metadata) == b"404":
            raise GitHubReadError("Repository not found or not accessible with this GitHub login.")
        raise _request_error(metadata)
    try:
        branch = json.loads(metadata.stdout)["default_branch"]
        if not isinstance(branch, str) or not branch:
            raise ValueError("Missing default branch")
    except (ValueError, KeyError, TypeError) as error:
        raise GitHubReadError("GitHub did not return the default branch.") from error
    raise GitHubReadError(f"No HANDOFF.md on {branch}. Ask the project maintainer to create it.")
