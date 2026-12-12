from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
from tempfile import NamedTemporaryFile
from threading import Thread

from github_reader import GitHubReadError, read_handoff
from handoff import Handoff, InvalidHandoff, parse_handoff


@dataclass(frozen=True)
class Project:
    name: str
    owner: str
    repo: str

    @property
    def key(self) -> str:
        return f"{self.owner}/{self.repo}".casefold()

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}"

    @classmethod
    def from_url(cls, name: str, url: str) -> "Project":
        match = re.fullmatch(r"https://github\.com/([a-z0-9_-]+)/([a-z0-9_.-]+)/?", url.strip(), re.I | re.ASCII)
        if not name.strip():
            raise ValueError("Enter a project name.")
        if match:
            owner, repo = match.groups()
            if repo.lower().endswith(".git"):
                repo = repo[:-4]
            if repo and repo not in (".", ".."):
                return cls(name.strip(), owner, repo)
        raise ValueError("Enter a GitHub repository URL, such as https://github.com/owner/repo.")


@dataclass(frozen=True)
class CacheEntry:
    text: str
    retrieved_at: datetime


@dataclass(frozen=True)
class Row:
    project: Project
    handoff: Handoff | None
    retrieved_at: datetime | None
    error: str | None


@dataclass(frozen=True)
class RefreshResult:
    rows: list[Row]
    cache: dict[str, CacheEntry]
    read_count: int
    finished_at: datetime


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.close()
            os.replace(temporary, path)
        finally:
            file.close()
            temporary.unlink(missing_ok=True)


class Portfolio:
    def __init__(self, directory: Path):
        self.projects_path = directory / "projects.json"
        self.cache_path = directory / "cache.json"
        self.settings_error = None

        try:
            records = json.loads(self.projects_path.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                raise ValueError("Expected a list of projects.")
            self.projects = [Project.from_url(item["name"], item["url"]) for item in records]
            self._check_duplicates(self.projects)
        except FileNotFoundError:
            self.projects = []
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self.projects = []
            self.settings_error = f"Cannot read {self.projects_path}. Correct the file and reopen the dashboard."

        self.cache = self._load_cache()

    @staticmethod
    def _check_duplicates(projects: Iterable[Project]) -> None:
        seen = {}
        for project in projects:
            if project.key in seen:
                raise ValueError(f"This repository is already saved as {seen[project.key]}.")
            seen[project.key] = project.name

    def _load_cache(self) -> dict[str, CacheEntry]:
        try:
            records = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(records, dict):
            return {}

        cache = {}
        for project in self.projects:
            try:
                entry = records[project.key]
                retrieved_at = datetime.fromisoformat(entry["retrieved_at"])
                if retrieved_at.utcoffset() is None:
                    continue
                parse_handoff(entry["text"])
            except (ValueError, KeyError, TypeError):
                continue
            cache[project.key] = CacheEntry(entry["text"], retrieved_at)
        return cache

    @property
    def rows(self) -> list[Row]:
        return _rows(self.projects, self.cache)

    def save_projects(self, projects: list[Project]) -> None:
        if self.settings_error:
            raise ValueError(self.settings_error)
        self._check_duplicates(projects)
        retained = {p.key: self.cache[p.key] for p in projects if p.key in self.cache}
        if retained != self.cache:
            self._write_cache(retained)
        _write_json(self.projects_path, [{"name": p.name, "url": p.url} for p in projects])
        self.projects = projects.copy()
        self.cache = retained

    def save_cache(self, cache: dict[str, CacheEntry]) -> None:
        self.cache = {p.key: cache[p.key] for p in self.projects if p.key in cache}
        self._write_cache(self.cache)

    def _write_cache(self, cache: dict[str, CacheEntry]) -> None:
        records = {
            key: {"text": entry.text, "retrieved_at": entry.retrieved_at.isoformat()}
            for key, entry in cache.items()
        }
        _write_json(self.cache_path, records)


def _rows(projects, cache, errors=None) -> list[Row]:
    rows = []
    for project in projects:
        entry = cache.get(project.key)
        rows.append(Row(
            project,
            parse_handoff(entry.text) if entry else None,
            entry.retrieved_at if entry else None,
            errors.get(project.key) if errors else None,
        ))
    rows.sort(key=lambda row: (row.project.name.casefold(), row.project.key))
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    rows.sort(key=lambda row: row.handoff.last_worked_on if row.handoff else oldest, reverse=True)
    return rows


def refresh(projects, previous_cache, read: Callable[[str, str], str] = read_handoff) -> RefreshResult:
    cache = previous_cache.copy()
    errors = {}

    for project in projects:
        try:
            text = read(project.owner, project.repo)
            parse_handoff(text)
        except InvalidHandoff as error:
            errors[project.key] = f"Invalid content in HANDOFF.md. {error}"
        except GitHubReadError as error:
            errors[project.key] = str(error)
        except Exception:
            # A single unreadable handoff must not stop the rest of the refresh.
            errors[project.key] = "Could not read HANDOFF.md. Check its format."
        else:
            cache[project.key] = CacheEntry(text, datetime.now(timezone.utc))

    return RefreshResult(_rows(projects, cache, errors), cache, len(projects) - len(errors), datetime.now(timezone.utc))


class RefreshWorker:
    def __init__(self, read: Callable[[str, str], str] = read_handoff):
        self.read = read
        self.running = False
        self._completed = SimpleQueue()

    def start(self, projects: list[Project], cache: dict[str, CacheEntry]) -> bool:
        if self.running:
            return False
        self.running = True
        Thread(target=self._run, args=(projects.copy(), cache.copy()), daemon=True).start()
        return True

    def _run(self, projects, cache) -> None:
        try:
            response = refresh(projects, cache, self.read)
        except Exception as error:
            self._completed.put(error)
        else:
            self._completed.put(response)

    def take_result(self) -> RefreshResult | Exception | None:
        try:
            response = self._completed.get_nowait()
        except Empty:
            return None
        self.running = False
        return response
