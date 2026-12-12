from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase

from github_reader import GitHubReadError
from portfolio import CacheEntry, Portfolio, Project, RefreshWorker, refresh
from test_handoff import fixture
from handoff import parse_handoff


class PortfolioTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def test_persistence_restart_and_duplicate_url(self):
        portfolio = Portfolio(self.directory)
        first = Project.from_url("Ședință", "https://github.com/TeamOne/Repo.git/")
        portfolio.save_projects([first])
        restart = Portfolio(self.directory)
        self.assertEqual(restart.projects, [first])
        duplicate = Project.from_url("Other", "https://GITHUB.COM/teamone/repo")
        with self.assertRaisesRegex(ValueError, "Ședință"):
            restart.save_projects([first, duplicate])
        self.assertEqual(Portfolio(self.directory).projects, [first])

    def test_manual_url_accepts_owner_with_underscore(self):
        project = Project.from_url("Notes", "https://github.com/mona_acme/notes")
        self.assertEqual((project.owner, project.repo), ("mona_acme", "notes"))

    def test_does_not_accept_urls_with_other_hosts_or_extra_paths(self):
        for url in (
            "https://github.com.evil.test/a/b", "https://github.com/a/b/blob/main",
            "https://github.com/a/%2e%2e", "https://github.com/a/b?ref=main",
            "https://github.com/a/b#main", "https://foo@github.com/a/b",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                Project.from_url("Project", url)

    def test_broken_settings_are_preserved(self):
        path = self.directory / "projects.json"
        path.write_text("{", encoding="utf-8")
        portfolio = Portfolio(self.directory)
        self.assertIsNotNone(portfolio.settings_error)
        with self.assertRaises(ValueError):
            portfolio.save_projects([Project.from_url("One", "https://github.com/o/r")])
        self.assertEqual(path.read_text(encoding="utf-8"), "{")

    def test_broken_cache_can_be_rebuilt(self):
        path = self.directory / "cache.json"
        path.write_text(json.dumps({"a/r": {"retrieved_at": []}}), encoding="utf-8")
        portfolio = Portfolio(self.directory)
        self.assertEqual(portfolio.cache, {})
        entry = CacheEntry(fixture(), datetime.fromisoformat("2026-12-10T12:30:00+02:00"))
        portfolio.save_cache({"a/r": entry})
        self.assertEqual(Portfolio(self.directory).cache, {})

    def test_saved_data_visible_offline_and_updated_only_on_success(self):
        portfolio = Portfolio(self.directory)
        a = Project.from_url("A", "https://github.com/owner/alpha")
        b = Project.from_url("B", "https://github.com/owner/beta")
        c = Project.from_url("C", "https://github.com/owner/gamma")
        portfolio.save_projects([b, a, c])
        cached = CacheEntry(fixture(), datetime.fromisoformat("2026-12-10T14:00:00+02:00"))
        portfolio.save_cache({a.key: cached, b.key: cached})
        restart = Portfolio(self.directory)
        self.assertEqual([row.project.name for row in restart.rows], ["A", "B", "C"])

        def mixed_read(owner, repo):
            if repo == "alpha":
                return fixture('"2026-12-10T10:30:00Z"')
            if repo == "beta":
                return fixture("2026-12-10T25:00:00+02:00")
            raise GitHubReadError("Offline")

        first = refresh(restart.projects, restart.cache, mixed_read)
        self.assertEqual(first.read_count, 1)
        self.assertEqual([r.project.name for r in first.rows], ["A", "B", "C"])
        self.assertEqual(first.cache[b.key], cached)
        self.assertIn("Invalid content", first.rows[1].error)
        self.assertEqual(first.rows[2].error, "Offline")
        self.assertIsNone(first.rows[2].handoff)
        restart.save_cache(first.cache)

        def changed_read(owner, repo):
            if repo == "beta":
                return fixture('"2026-12-10T13:00:00+02:00"').replace("confirm the mapping", "choose a sample")
            raise GitHubReadError("Offline")

        changed = refresh(restart.projects, restart.cache, changed_read)
        self.assertEqual(changed.rows[0].project, b)
        self.assertEqual(changed.rows[0].handoff.next_action, "Maintainer to choose a sample.")
        self.assertEqual(changed.rows[1].handoff, parse_handoff(first.cache[a.key].text))
        self.assertEqual(changed.rows[1].retrieved_at, first.cache[a.key].retrieved_at)

    def test_deeply_nested_yaml_keeps_cached_handoff_and_refreshes_next_project(self):
        damaged = Project.from_url("Damaged", "https://github.com/example/damaged")
        healthy = Project.from_url("Healthy", "https://github.com/example/healthy")
        saved = CacheEntry(fixture(), datetime.fromisoformat("2026-12-10T14:00:00+02:00"))
        nested = "---\ndescription: " + "[" * 3000 + "x" + "]" * 3000 + "\n---\n"

        def read(owner, repo):
            return nested if repo == "damaged" else fixture()

        result = refresh([damaged, healthy], {damaged.key: saved}, read)
        rows = {row.project.key: row for row in result.rows}
        self.assertEqual(result.read_count, 1)
        self.assertEqual(rows[damaged.key].error, "Could not read HANDOFF.md. Check its format.")
        self.assertEqual(rows[damaged.key].handoff, parse_handoff(saved.text))
        self.assertEqual(result.cache[damaged.key], saved)
        self.assertIsNone(rows[healthy.key].error)
        self.assertEqual(rows[healthy.key].handoff, parse_handoff(fixture()))

        retry = refresh([damaged, healthy], result.cache, lambda *_: fixture())
        self.assertEqual(retry.read_count, 2)
        self.assertTrue(all(row.error is None for row in retry.rows))

    def test_changing_url_drops_previous_handoff(self):
        portfolio = Portfolio(self.directory)
        a = Project.from_url("Original", "https://github.com/o/first")
        b = Project.from_url("Original", "https://github.com/o/second")
        portfolio.save_projects([a])
        portfolio.save_cache({a.key: CacheEntry(fixture(), datetime.now().astimezone())})
        portfolio.save_projects([b])
        row = Portfolio(self.directory).rows[0]
        self.assertEqual(row.project, b)
        self.assertIsNone(row.handoff)

    def test_removing_and_readding_offline_does_not_restore_old_cache(self):
        portfolio = Portfolio(self.directory)
        project = Project.from_url("One", "https://github.com/o/r")
        portfolio.save_projects([project])
        portfolio.save_cache({project.key: CacheEntry(fixture(), datetime.now().astimezone())})
        portfolio.save_projects([])
        portfolio.save_projects([project])
        self.assertIsNone(Portfolio(self.directory).rows[0].handoff)

    def test_worker_refuses_overlapping_refresh(self):
        release = Event()
        started = Event()

        def read(owner, repo):
            started.set()
            release.wait(5)
            return fixture()

        worker = RefreshWorker(read)
        project = Project.from_url("One", "https://github.com/o/r")
        try:
            self.assertTrue(worker.start([project], {}))
            self.assertTrue(started.wait(3))
            self.assertFalse(worker.start([project], {}))
            self.assertIsNone(worker.take_result())
        finally:
            release.set()
        deadline = monotonic() + 3
        while monotonic() < deadline:
            response = worker.take_result()
            if response is not None:
                break
            sleep(0.01)
        self.assertIsNotNone(response)
        self.assertEqual(response.rows[0].project, project)
        self.assertFalse(worker.running)
