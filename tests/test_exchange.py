from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
import _winapi

from exchange import ExchangeWorker, read_exchange
from portfolio import Project


def request(state="Pending", project="field-notes", written="2026-12-12 14:03 +02:00", body="Review the reconnect fix."):
    return (f"State: {state}\nFrom: Claude\nProject: {project}\nWritten: {written}\n"
            f"Source: field-notes · fix/reconnect · a813f42\n\n{body}\n")


class ExchangeTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.outside = Path(directory.name)
        self.root = self.outside / "exchange"
        self.root.mkdir()
        self.notes = Project.from_url("My label", "https://github.com/example/field-notes")

    def write(self, name, content, folder="field-notes"):
        path = self.root / folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def read(self, *projects):
        return read_exchange(str(self.root), projects or (self.notes,))

    def folder(self):
        return self.read().get(self.notes.key)

    def test_request_fields_come_from_the_header_and_file_name(self):
        self.write("To-Codex.md", request(body="Ședința: check it.\n\nSecond paragraph."))
        found = self.folder()
        self.assertEqual((found.name, len(found.requests), found.problems), ("field-notes", 1, ()))
        item = found.requests[0]
        self.assertEqual((item.recipient, item.state, item.sender), ("Codex", "Pending", "Claude"))
        self.assertEqual(item.written_at, datetime.fromisoformat("2026-12-12T14:03:00+02:00"))
        self.assertEqual(item.source, "field-notes · fix/reconnect · a813f42")
        self.assertEqual(item.body, "Ședința: check it.\n\nSecond paragraph.")
        self.assertNotIn("Second paragraph", repr(item))

    def test_byte_order_mark_and_windows_newlines_do_not_change_the_result(self):
        text = request()
        results = []
        for data in (text.encode(), b"\xef\xbb\xbf" + text.encode(), text.replace("\n", "\r\n").encode()):
            self.write("To-Codex.md", data)
            item = self.folder().requests[0]
            results.append((item.recipient, item.state, item.sender, item.written_at, item.source, item.body))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])

    def test_state_alone_and_unknown_headers_are_enough(self):
        self.write("To-Codex.md", "State: Pending")
        self.write("To-Claude.md", "State: In progress\nPriority: high\nnot a header line\n\nBody")
        first, second = self.folder().requests
        self.assertEqual((first.recipient, first.sender, first.written, first.written_at, first.body), ("Codex", "", "", None, ""))
        self.assertEqual((second.recipient, second.body), ("Claude", "Body"))

    def test_unusual_date_stays_as_text(self):
        self.write("To-Scout.md", request(written="after the walk"))
        item = self.folder().requests[0]
        self.assertEqual((item.written, item.written_at), ("after the walk", None))

    def test_completed_and_withdrawn_requests_are_hidden(self):
        self.write("To-Codex.md", request("Completed"))
        self.write("To-Claude.md", "State: Completed\nWithdrawn: reviewer changed\n\nOld")
        self.assertIsNone(self.folder())

    def test_pending_comes_first_then_recipient(self):
        for name, state in (("To-Zed.md", "Pending"), ("To-Amy.md", "In progress"), ("To-Codex-old.md", "Pending")):
            self.write(name, request(state))
        self.assertEqual([item.recipient for item in self.folder().requests], ["Codex-old", "Zed", "Amy"])

    def test_bad_files_warn_beside_a_valid_request(self):
        self.write("To-Codex.md", request())
        cases = {
            "missing": ("From: Claude\n\nBody", "Invalid state"),
            "unknown": (request("Waiting"), "Invalid state"),
            "conflicting": ("State: Pending\nState: Completed\n\nBody", "Invalid state"),
            "not utf-8": (b"State: Pending\n\n\xff\xfe", "File unreadable"),
            "mismatch": (request(project="private-client-name"), "Project mismatch"),
        }
        for name, (content, title) in cases.items():
            with self.subTest(name):
                self.write("To-Claude.md", content)
                found = self.folder()
                self.assertEqual([item.recipient for item in found.requests], ["Codex"])
                self.assertEqual([problem.title for problem in found.problems], [title])
                self.assertIn("To-Claude.md", found.problems[0].detail)
                self.assertNotIn("private-client-name", repr(found))

    def test_locked_file_is_a_warning(self):
        self.write("To-Codex.md", request())
        with patch("exchange.open", side_effect=PermissionError, create=True):
            self.assertEqual(self.folder().problems[0].title, "File unreadable")

    def test_same_named_saved_repositories_withhold_the_messages(self):
        other = Project.from_url("Other", "https://github.com/another/Field-Notes")
        self.assertEqual(self.read(self.notes, other), {})
        self.write("To-Codex.md", request())
        result = self.read(self.notes, other)
        for project in (self.notes, other):
            self.assertEqual(result[project.key].requests, ())
            self.assertEqual(result[project.key].problems[0].title, "Shared folder name")

    def test_only_saved_folders_and_recipient_files_are_opened(self):
        self.write("To-Codex.md", request())
        for name in ("Roles.md", "To-.md", "To- .md", "notes.txt", "To-Codex.md.bak"):
            self.write(name, request())
        self.write("To-Codex.md", request(), folder="unsaved-project")
        (self.root / "field-notes" / "To-Folder.md").mkdir()
        opened = []

        def spy(path, *args, **kwargs):
            opened.append(Path(path).relative_to(self.root).as_posix())
            return open(path, *args, **kwargs)

        with patch("exchange.open", spy, create=True), patch("exchange.os.scandir", wraps=__import__("os").scandir) as listed:
            self.assertEqual(list(self.read()), [self.notes.key])
        self.assertEqual(opened, ["field-notes/To-Codex.md"])
        self.assertEqual(listed.call_count, 1)

    def test_folder_name_ignores_case_and_the_display_label(self):
        self.write("To-Codex.md", request(project="FIELD-NOTES"), folder="Field-Notes")
        self.assertEqual(len(self.folder().requests), 1)
        self.write("To-Codex.md", request(), folder="My label")
        self.assertEqual(len(self.folder().requests), 1)

    def test_link_outside_the_exchange_is_not_followed(self):
        private = self.outside / "private"
        private.mkdir()
        (private / "To-Codex.md").write_text(request(body="outside"), encoding="utf-8")
        _winapi.CreateJunction(str(private), str(self.root / "field-notes"))
        found = self.folder()
        self.assertEqual(found.requests, ())
        self.assertEqual(found.problems[0].title, "Link not opened")

    def test_missing_folder_is_normal_but_missing_root_is_not(self):
        self.assertEqual(self.read(), {})
        self.root.rmdir()
        self.assertIsNone(self.read())
        self.assertIsNone(read_exchange("relative-folder", (self.notes,)))

    def test_root_lost_during_the_check_is_not_an_empty_queue(self):
        with patch("exchange.os.path.isdir", side_effect=[True, False]):
            self.assertIsNone(self.read())

    def test_reading_changes_nothing(self):
        path = self.write("To-Codex.md", request())
        before = (path.read_bytes(), path.stat().st_mtime_ns, sorted(self.root.rglob("*")))
        self.read()
        self.assertEqual(before, (path.read_bytes(), path.stat().st_mtime_ns, sorted(self.root.rglob("*"))))


class ExchangeWorkerTests(TestCase):
    def test_worker_refuses_overlap_and_reports_the_revision(self):
        release, started = Event(), Event()

        def read(root, projects):
            started.set()
            release.wait(5)
            return {}

        worker = ExchangeWorker("C:\\exchange", read)
        try:
            self.assertTrue(worker.start([], 7))
            self.assertTrue(started.wait(3))
            self.assertFalse(worker.start([], 8))
            self.assertIsNone(worker.take_result())
        finally:
            release.set()
        result = self.wait(worker)
        self.assertEqual((result.revision, result.folders), (7, {}))
        self.assertFalse(worker.running)

    def test_unexpected_failure_counts_as_unavailable(self):
        def broken(root, projects):
            raise RuntimeError("private detail")

        worker = ExchangeWorker("C:\\exchange", broken)
        worker.start([], 1)
        result = self.wait(worker)
        self.assertIsNone(result.folders)
        self.assertNotIn("private detail", repr(result))

    def wait(self, worker):
        deadline = monotonic() + 3
        while monotonic() < deadline:
            result = worker.take_result()
            if result is not None:
                return result
            sleep(0.01)
        self.fail("The check did not finish")
