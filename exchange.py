"""Read open local requests for saved projects from an optional exchange folder. Never write to it."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import os
from queue import Empty, SimpleQueue
import re
from threading import Thread

STATES = {state.casefold(): state for state in ("Pending", "In progress", "Completed")}


@dataclass(frozen=True)
class LocalRequest:
    file: str
    recipient: str
    state: str
    sender: str
    written: str
    written_at: datetime | None
    source: str
    body: str = field(repr=False)
    fingerprint: str = field(repr=False)


@dataclass(frozen=True)
class LocalProblem:
    title: str
    detail: str


@dataclass(frozen=True)
class LocalFolder:
    name: str
    requests: tuple[LocalRequest, ...] = ()
    problems: tuple[LocalProblem, ...] = ()


@dataclass(frozen=True)
class LocalResult:
    revision: int
    folders: dict[str, LocalFolder] | None  # None means the exchange folder was unavailable.
    finished_at: datetime


def _written_at(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text).astimezone()
    except (ValueError, OSError, OverflowError):
        return None


def _parse(file: str, recipient: str, data: bytes, repo: str) -> LocalRequest | LocalProblem | None:
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return LocalProblem("File unreadable", f"{file} must be UTF-8 text. Save it again and refresh.")
    header, *rest = re.split(r"\n[ \t]*\n", text, maxsplit=1)
    fields = {}
    for line in header.split("\n"):
        name, separator, value = line.partition(":")
        if separator:
            fields.setdefault(name.strip().casefold(), []).append(value.strip())

    def first(name):
        return next(iter(fields.get(name, ())), "")

    states = {STATES.get(value.casefold()) for value in fields.get("state", ())}
    state = states.pop() if len(states) == 1 else None
    if not state:
        return LocalProblem("Invalid state", f"{file} needs one State line with Pending, In progress or Completed. "
                            "Check that file and refresh.")
    if state == "Completed":
        return None
    if any(project and project.casefold() != repo.casefold() for project in fields.get("project", ())):
        return LocalProblem("Project mismatch", f"The Project line in {file} does not match {repo}. "
                            "Check the folder and project name. The message has been withheld.")
    written = first("written")
    return LocalRequest(file, recipient, state, first("from"), written, _written_at(written), first("source"),
                        rest[0].strip() if rest else "", hashlib.sha256(data).hexdigest())


def _is_link(parent: str, name: str) -> bool:
    expected = os.path.join(os.path.realpath(parent), name)
    return os.path.normcase(os.path.realpath(os.path.join(parent, name))) != os.path.normcase(expected)


def _read_folder(root: str, repo: str) -> LocalFolder:
    path = os.path.join(root, repo)
    requests, problems = [], []
    try:
        if _is_link(root, repo):
            return LocalFolder(repo, problems=(LocalProblem("Link not opened", f"The {repo} folder is a link. Use a real folder."),))
        with os.scandir(path) as entries:
            files = sorted(entry.name for entry in entries if not entry.is_dir())
    except (FileNotFoundError, NotADirectoryError):
        return LocalFolder(repo)
    except OSError:
        return LocalFolder(repo, problems=(LocalProblem("Folder unreadable", f"Could not open the {repo} folder. "
                                                        "Check its permissions and refresh."),))
    for file in files:
        match = re.fullmatch(r"To-(.+)\.md", file, re.IGNORECASE)
        if not match or not match[1].strip():
            continue
        if _is_link(path, file):
            problems.append(LocalProblem("Link not opened", f"{file} is a link. Use a real file."))
            continue
        try:
            with open(os.path.join(path, file), "rb") as stream:
                item = _parse(file, match[1].strip(), stream.read(), repo)
        except FileNotFoundError:
            continue
        except OSError:
            item = LocalProblem("File unreadable", f"Could not open {file}. Close other apps that use it and refresh.")
        if isinstance(item, LocalRequest):
            requests.append(item)
        elif item:
            problems.append(item)
    requests.sort(key=lambda item: (item.state != "Pending", item.recipient.casefold(), item.file))
    return LocalFolder(repo, tuple(requests), tuple(problems))


def read_exchange(root: str, projects) -> dict[str, LocalFolder] | None:
    """Return folders with something to show, or None when the exchange folder is unavailable."""
    if not os.path.isabs(root) or not os.path.isdir(root):
        return None
    shared = Counter(project.repo.casefold() for project in projects)
    found = {}
    for project in projects:
        folder = _read_folder(root, project.repo)
        if not folder.requests and not folder.problems:
            # A lost network share also reports each project folder as missing.
            if not os.path.isdir(root):
                return None
            continue
        if shared[project.repo.casefold()] > 1:
            folder = LocalFolder(project.repo, problems=(LocalProblem(
                "Shared folder name", f"More than one saved repository is named {project.repo}, so its local messages "
                "have been withheld. Keep one of them on this dashboard to read them."),))
        found[project.key] = folder
    return found


class ExchangeWorker:
    """Run one check at a time away from the window, because a lost network folder can block for many seconds."""

    def __init__(self, root: str, read: Callable = read_exchange):
        self.root = root
        self.read = read
        self.running = False
        self._completed = SimpleQueue()

    def start(self, projects: list, revision: int) -> bool:
        if self.running:
            return False
        self.running = True
        Thread(target=self._run, args=(projects.copy(), revision), daemon=True).start()
        return True

    def _run(self, projects, revision) -> None:
        try:
            folders = self.read(self.root, projects)
        except Exception:
            # Show a fixed message. The error could contain a private path.
            folders = None
        self._completed.put(LocalResult(revision, folders, datetime.now(timezone.utc)))

    def take_result(self) -> LocalResult | None:
        try:
            result = self._completed.get_nowait()
        except Empty:
            return None
        self.running = False
        return result
