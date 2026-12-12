import ctypes
from ctypes import wintypes
from datetime import datetime
import gc
from io import BytesIO
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import tkinter as tk
from unittest import TestCase
from unittest.mock import Mock, patch

from github_reader import GitHubReadError
from overview import preview, project_tile
from portfolio import CacheEntry, Portfolio, Project, RefreshWorker
from test_handoff import fixture


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class DashboardTests(TestCase):
    def setUp(self):
        # Release previous Tk interpreters on their creator thread before starting a refresh worker.
        gc.collect()
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "dashboard.pyw"))
        self.repositories = Mock(return_value=["TeamOne/Shared", "TeamTwo/Shared", "Org/Third"])
        self.enterContext(patch("github_reader.list_repositories", self.repositories))

    def widget(self, text):
        return next(w for w in descendants(self.root) if "text" in w.keys() and w.cget("text") == text)

    def wait_for_refresh(self, app):
        deadline = monotonic() + 3
        while app.worker.running and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertFalse(app.worker.running)

    def test_add_dialog_opens_directly_below_its_button(self):
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        self.root.geometry("950x500+200+100")
        self.root.deiconify()
        self.root.update()
        app.add_button.invoke()
        self.root.update()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        frame = wintypes.RECT()
        self.assertTrue(ctypes.windll.user32.GetWindowRect(
            wintypes.HWND(int(dialog.wm_frame(), 16)), ctypes.byref(frame),
        ))
        button_bottom = app.add_box.winfo_rooty() + app.add_box.winfo_height()
        button_right = app.add_box.winfo_rootx() + app.add_box.winfo_width()
        self.assertAlmostEqual(frame.top, button_bottom, delta=16)
        self.assertAlmostEqual(frame.right, button_right, delta=16)

    def test_existing_fonts_scale_when_window_crosses_monitors(self):
        fake_dpi = [120]
        with patch.dict(self.module["Dashboard"].__init__.__globals__, {"window_dpi": lambda window: fake_dpi[0]}):
            app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
            self.root.deiconify()
            self.root.update()
            self.root.geometry("+160+130")
            self.root.update()
            baseline = app.title_font.metrics("linespace")
            width = self.root.winfo_width()
            fake_dpi[0] = 168
            self.root.geometry("+240+170")
            self.root.update()
            self.assertGreater(app.title_font.metrics("linespace"), baseline * 1.25)
            self.assertAlmostEqual(self.root.winfo_width(), width * 1.4, delta=8)
            fake_dpi[0] = 120
            self.root.geometry("+160+130")
            self.root.update()
            self.assertEqual(app.title_font.metrics("linespace"), baseline)
            self.assertAlmostEqual(self.root.winfo_width(), width, delta=8)

    def test_tiles_use_the_saved_label_for_any_repository(self):
        for label, initial in (("Paper Atlas", "P"), ("river report", "R"), ("8 weeks", "8")):
            project = Project.from_url(label, "https://github.com/sample-team/example")
            tile = project_tile(self.root, project, 42)
            self.assertIn(initial, [tile.itemcget(item, "text") for item in tile.find_all()
                                    if tile.type(item) == "text"])

    def test_dashboard_sets_a_custom_window_icon(self):
        self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        self.root.deiconify()
        self.root.update()
        handle = wintypes.HWND(int(self.root.wm_frame(), 16))
        get_icon = ctypes.windll.user32.SendMessageW
        get_icon.restype = ctypes.c_ssize_t
        get_icon.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.assertTrue(get_icon(handle, 0x007F, 0, 0))
        self.assertTrue(get_icon(handle, 0x007F, 1, 0))

    def test_single_native_green_title_bar(self):
        self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        colors = {}
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute

        def capture_color(handle, attribute, value, size):
            result = set_attribute(handle, attribute, value, size)
            colors[attribute] = (result, ctypes.cast(value, ctypes.POINTER(wintypes.DWORD)).contents.value)
            return result

        with patch.object(ctypes.windll.dwmapi, "DwmSetWindowAttribute", side_effect=capture_color):
            self.root.deiconify()
            self.root.update()
        repeated = [w for w in descendants(self.root) if "text" in w.keys() and w.cget("text") == self.root.title()]
        self.assertEqual(repeated, [])
        self.assertEqual(colors, {35: (0, 0x323C19), 36: (0, 0xFFFFFF)})

    def open_edit_with_changed_url(self):
        self.root.deiconify()
        portfolio = Portfolio(self.directory)
        project = Project.from_url("Example", "https://github.com/example-owner/sample-project")
        portfolio.save_projects([project])
        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(lambda owner, repo: fixture()))
        self.addCleanup(self.wait_for_refresh, app)
        self.root.update()
        self.wait_for_refresh(app)
        self.widget("›").invoke()
        self.root.update()
        self.widget("Edit").invoke()
        self.root.update()
        url_entry = [w for w in descendants(self.root) if w.winfo_class() == "TEntry"][1]
        url_entry.delete(0, "end")
        url_entry.insert(0, "https://github.com/example-owner/changed-repo")
        return app, url_entry

    def press_enter(self, widget):
        widget.focus_force()
        self.root.update()
        self.assertEqual(self.root.focus_get(), widget)
        widget.event_generate("<Return>")
        self.root.update()

    def test_enter_on_cancel_preserves_url_and_cached_handoff(self):
        self.open_edit_with_changed_url()
        before = Portfolio(self.directory)
        self.assertIsNotNone(before.rows[0].handoff)
        self.press_enter(self.widget("Cancel"))
        after = Portfolio(self.directory)
        self.assertEqual(after.projects, before.projects)
        self.assertEqual(after.cache, before.cache)

    def test_enter_on_remove_asks_for_confirmation_without_saving(self):
        self.open_edit_with_changed_url()
        with patch("tkinter.messagebox.askyesno", return_value=False) as confirm:
            self.press_enter(self.widget("Remove"))
        confirm.assert_called_once()
        self.assertEqual(Portfolio(self.directory).projects[0].repo, "sample-project")

    def test_enter_on_save_saves_changed_url(self):
        app, _ = self.open_edit_with_changed_url()
        self.press_enter(self.widget("Save"))
        self.wait_for_refresh(app)
        self.assertEqual(Portfolio(self.directory).projects[0].repo, "changed-repo")

    def test_enter_in_text_field_saves_changed_url(self):
        app, url_entry = self.open_edit_with_changed_url()
        self.press_enter(url_entry)
        self.wait_for_refresh(app)
        self.assertEqual(Portfolio(self.directory).projects[0].repo, "changed-repo")

    def test_same_profile_cannot_open_two_writers(self):
        lock = self.module["lock_profile"]
        with lock(self.directory):
            with self.assertRaises(BlockingIOError):
                lock(self.directory)
        with lock(self.directory):
            pass

    def test_first_launch_offers_browser_login_and_retries_after_failure(self):
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        self.root.deiconify()
        self.root.update()
        self.assertTrue(self.widget("Sign in to GitHub").winfo_ismapped())
        with patch.dict(self.module["Dashboard"].__init__.__globals__, {
            "begin_login": Mock(side_effect=FileNotFoundError)
        }):
            self.widget("Sign in to GitHub").invoke()
        self.assertIn("GitHub CLI", app.footer.get())
        self.assertEqual(str(app.sign_in_button.cget("state")), "normal")

    def test_plaintext_warning_precedes_picker_without_exposing_cli_output(self):
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        self.root.deiconify()
        self.root.update()
        process = Mock(stdout=BytesIO(
            b"! First copy your one-time code: ABCD-1234\r\n"
            b"! Authentication credentials saved in plain text\r\n"
            b"private diagnostic marker\r\n"
        ))
        process.wait.return_value = 0
        warnings = []

        def capture(title, message, **kwargs):
            warnings.append((title, message, self.repositories.called))

        with patch("github_reader.subprocess.Popen", return_value=process), \
                patch("tkinter.messagebox.showwarning", side_effect=capture):
            app.sign_in()
            self.wait_for_picker()
        self.assertEqual(len(warnings), 1)
        title, message, lookup_started = warnings[0]
        self.assertFalse(lookup_started)
        self.assertIn("plain text", message.lower())
        for value in ("ABCD-1234", "private diagnostic marker"):
            self.assertNotIn(value, title + message + app.footer.get())

    def test_device_login_stays_local_until_browser_approval(self):
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker(lambda *_: fixture()))
        self.root.deiconify()
        self.root.update()
        process = Mock(stdout=BytesIO(b"Authentication failed\n"))
        process.wait.return_value = 1
        with patch.dict(self.module["Dashboard"].__init__.__globals__, {"begin_login": lambda: process}):
            self.widget("Sign in to GitHub").invoke()
        deadline = monotonic() + 3
        while app.login_process and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertIn("Sign-in failed", app.footer.get())
        self.assertFalse(app.signed_in)
        self.assertTrue(app.sign_in_button.winfo_ismapped())
        process.stdout = BytesIO(b"! First copy your one-time code: ABCD-1234\n")
        approval = Event()
        warning = self.enterContext(patch("tkinter.messagebox.showwarning"))
        process.wait.side_effect = lambda: 0 if approval.wait(5) else 1
        self.repositories.side_effect = [GitHubReadError("Sign in to GitHub to refresh your projects."),
                                         self.repositories.return_value]
        app.add_button.invoke()
        picker = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        deadline = monotonic() + 3
        while picker.confirm.instate(["disabled"]) and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertEqual(picker.confirm.cget("text"), "Sign in to GitHub")
        with patch.dict(self.module["Dashboard"].__init__.__globals__, {"begin_login": lambda: process}):
            picker.confirm.invoke()
        authorize = self.widget("Copy code and open GitHub")
        deadline = monotonic() + 3
        while str(authorize.cget("state")) == "disabled" and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        try:
            prompts = [w.cget("text") for w in descendants(self.root) if w.winfo_class() == "TLabel"]
            self.assertTrue(any("write access" in line for line in prompts))
            with patch.object(tk.Toplevel, "clipboard_clear"), patch.object(tk.Toplevel, "clipboard_append") as copy, \
                    patch("webbrowser.open", return_value=True) as open_url:
                authorize.invoke()
                copy.assert_called_once_with("ABCD-1234")
                open_url.assert_called_once_with("https://github.com/login/device")
                self.assertFalse(app.signed_in)
        finally:
            approval.set()
        deadline = monotonic() + 3
        while app.login_process and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertTrue(app.signed_in)
        warning.assert_not_called()
        self.assertFalse(app.sign_in_button.winfo_ismapped())
        tree = self.wait_for_picker()
        self.assertEqual(len(tree.get_children()), 3)
        self.assertFalse(app.portfolio.projects)
        self.widget("Select all").invoke()
        self.widget("Add selected").invoke()
        self.wait_for_refresh(app)
        self.assertEqual(len(Portfolio(self.directory).projects), 3)

    def wait_for_picker(self):
        deadline = monotonic() + 3
        while monotonic() < deadline:
            self.root.update()
            for w in descendants(self.root):
                if w.winfo_class() == "Treeview" and w.get_children():
                    return w
            sleep(0.01)
        self.fail("No GitHub repositories displayed")

    def test_empty_dashboard_requires_explicit_selection(self):
        self.repositories.return_value = [f"team/project-{i}" for i in range(300)]
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker(lambda *_: fixture()))
        self.root.deiconify()
        self.root.update()
        app.add_button.invoke()
        tree = self.wait_for_picker()
        add = self.widget("Add selected")
        self.assertTrue(add.instate(["disabled"]))
        self.widget("0 of 300 selected")
        self.assertTrue(all(tree.item(item, "text").startswith("☐") for item in tree.get_children()))
        x, y, _, height = tree.bbox(tree.get_children()[0])
        tree.event_generate("<Button-1>", x=x + 20, y=y + height // 2)
        self.assertTrue(add.instate(["!disabled"]))
        add.invoke()
        self.wait_for_refresh(app)
        self.assertEqual([p.key for p in Portfolio(self.directory).projects], ["team/project-0"])

    def test_reopening_picker_adds_only_the_checked_search_result(self):
        self.repositories.return_value += ["Other/Skip", "TeamTwo/Skip"]
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker(lambda *_: fixture()))
        self.root.deiconify()
        self.root.update()
        app.add_button.invoke()
        tree = self.wait_for_picker()
        self.widget("Clear all").invoke()
        tree.focus_force()
        self.root.update()
        tree.event_generate("<space>")
        self.widget("Add selected").invoke()
        self.wait_for_refresh(app)
        self.assertEqual([p.key for p in app.portfolio.projects], ["teamone/shared"])

        app.add_button.invoke()
        tree = self.wait_for_picker()
        search = next(w for w in descendants(self.root) if w.winfo_class() == "TEntry")
        search.insert(0, "Third")
        self.root.update()
        self.assertEqual(len(tree.get_children()), 1)
        self.assertTrue(self.widget("Add selected").instate(["disabled"]))
        x, y, _, height = tree.bbox(tree.get_children()[0])
        tree.event_generate("<Button-1>", x=x + 20, y=y + height // 2)
        self.widget("Add selected").invoke()
        self.wait_for_refresh(app)
        self.assertEqual([p.key for p in Portfolio(self.directory).projects], ["teamone/shared", "org/third"])

    def test_select_shared_repositories_and_preserve_existing_names(self):
        self.repositories.return_value += ["Other/Skip", "TeamTwo/Skip"]
        portfolio = Portfolio(self.directory)
        saved = Project.from_url("My label", "https://github.com/org/THIRD")
        portfolio.save_projects([saved])
        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(lambda *_: fixture()))
        self.root.deiconify()
        self.root.update()
        self.wait_for_refresh(app)
        app.add_button.invoke()
        tree = self.wait_for_picker()
        self.assertEqual(len(tree.get_children()), 4)
        tree.focus_force()
        self.root.update()
        tree.focus(tree.get_children()[0])
        tree.event_generate("<space>")
        search = next(w for w in descendants(self.root) if w.winfo_class() == "TEntry")
        search.insert(0, "TEAMTWO")
        self.root.update()
        self.assertEqual(len(tree.get_children()), 2)
        x, y, _, height = tree.bbox(tree.get_children()[0])
        tree.event_generate("<Button-1>", x=x + 20, y=y + height // 2)
        self.widget("Add selected").invoke()
        self.wait_for_refresh(app)
        reopened = Portfolio(self.directory)
        self.assertEqual(reopened.projects[0], saved)
        self.assertEqual({p.key for p in reopened.projects}, {"teamone/shared", "teamtwo/shared", "org/third"})
        self.assertEqual([p.name for p in reopened.projects[1:]], ["TeamOne/Shared", "TeamTwo/Shared"])
        self.assertEqual(len(reopened.cache), 3)

    def test_retry_lookup_and_save_without_losing_selection(self):
        self.repositories.side_effect = [GitHubReadError("Offline"), ["Org/First", "Org/Second"]]
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker(lambda *_: fixture()))
        self.root.deiconify()
        self.root.update()
        app.add_button.invoke()
        picker = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        deadline = monotonic() + 3
        while picker.confirm.cget("text") != "Retry" and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.widget("Offline")
        self.assertTrue(picker.search.instate(["disabled"]))
        self.widget("Retry").invoke()
        tree = self.wait_for_picker()
        self.widget("Clear all").invoke()
        self.assertTrue(picker.confirm.instate(["disabled"]))
        self.widget("Select all").invoke()
        tree.focus_force()
        self.root.update()
        tree.event_generate("<space>")
        with patch.object(app.portfolio, "save_projects", side_effect=OSError("Disk full")):
            picker.confirm.invoke()
        self.widget("Disk full")
        self.assertFalse(Portfolio(self.directory).projects)
        picker.confirm.invoke()
        self.wait_for_refresh(app)
        self.assertEqual([p.name for p in Portfolio(self.directory).projects], ["Second"])

    def test_cancel_during_repository_lookup_leaves_the_list_empty(self):
        release = Event()
        self.repositories.side_effect = lambda: release.wait(3) and ["owner/repo"]
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        self.root.deiconify()
        self.root.update()
        app.add_button.invoke()
        self.widget("Cancel").invoke()
        release.set()
        self.root.update()
        self.assertEqual(Portfolio(self.directory).projects, [])
        self.assertFalse(any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children()))

    def test_pre_epoch_work_time_can_be_displayed_on_windows(self):
        display = self.module["local_time"]
        older = datetime.fromisoformat("1969-12-31T12:00:00+02:00")
        self.assertIn("1969", display(older))

    def test_add_refresh_reopen_and_open_private_repository(self):
        offline = False

        def read(owner, repo):
            self.assertEqual((owner, repo), ("example-owner", "sample-project"))
            if offline:
                raise GitHubReadError("Offline")
            return fixture()

        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker(read))
        self.root.deiconify()
        self.root.update()
        self.widget("Get projects from GitHub").invoke()
        self.widget("Enter URL manually").invoke()
        entries = [w for w in descendants(self.root) if w.winfo_class() == "TEntry"]
        for entry, value in zip(entries, ("Example", "https://github.com/example-owner/sample-project")):
            entry.insert(0, value)
        self.widget("Save").invoke()
        self.wait_for_refresh(app)
        self.widget("Maintainer to confirm the mapping.")
        self.assertRegex(app.footer.get(), r"^Refreshed \d{2} \S+(?: \d{4})?, \d{2}:\d{2}, 1 of 1 read$")

        offline = True
        self.widget("Refresh").invoke()
        self.wait_for_refresh(app)
        self.assertRegex(app.footer.get(), r"^Refresh failed at \d{2} \S+(?: \d{4})?, \d{2}:\d{2}\.")
        self.assertIn("showing saved data", app.footer.get())
        self.widget("Maintainer to confirm the mapping.")
        self.assertEqual(Portfolio(self.directory).rows[0].handoff.next_action, "Maintainer to confirm the mapping.")

        with patch("webbrowser.open") as open_url:
            self.widget("Example").invoke()
            open_url.assert_called_once_with("https://github.com/example-owner/sample-project")

    def test_missing_handoff_shows_na_and_the_reason(self):
        project = Project.from_url("Example", "https://github.com/example-owner/example")
        portfolio = Portfolio(self.directory)
        portfolio.save_projects([project])

        def read(owner, repo):
            raise GitHubReadError("No HANDOFF.md on main.")

        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(read))
        self.root.update()
        self.wait_for_refresh(app)
        self.widget("Example")
        self.widget("No HANDOFF.md on main.")
        values = [w.cget("text") for w in descendants(app.table) if "text" in w.keys()]
        self.assertEqual(values.count("N/A"), 3)
        app.row_widgets[0].arrow.invoke()
        with patch.object(tk.Toplevel, "clipboard_clear"), patch.object(tk.Toplevel, "clipboard_append") as copy:
            self.widget("Copy handoff prompt").invoke()
        prompt = copy.call_args.args[0]
        self.assertIn("https://github.com/example-owner/example", prompt)
        for field in ("description:", "state:", "last_worked_on:", "last_assistant:", "## Status", "## Next action"):
            self.assertIn(field, prompt)
        self.assertIn("default branch", prompt)
        self.assertIn("Gemini", prompt)
        self.assertIn("Grok", prompt)
        self.assertIn("AI assistant", prompt)
        self.assertNotIn("No HANDOFF.md on main.", prompt)

    def test_assistant_labels_fit_and_details_retain_the_full_name(self):
        names = ["Codex", "Gemini", "Grok", "GitHub Copilot", "Local model with a very long custom name"]
        portfolio = Portfolio(self.directory)
        portfolio.save_projects([Project.from_url(str(i), f"https://github.com/org/p{i}") for i in range(len(names))])
        def read(owner, repo):
            return fixture().replace("Claude", names[int(repo[1:])])

        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(read))
        self.root.deiconify()
        self.root.update()
        self.wait_for_refresh(app)
        self.root.update()
        icons = []
        for row, name in zip(app.row_widgets, names, strict=True):
            self.assertIsNone(row.row.error)
            icon, label = row.assistant.winfo_children()
            icons.append(icon.cget("text"))
            self.assertLessEqual(row.assistant.winfo_x() + row.assistant.winfo_reqwidth(), row.arrow.winfo_x())
            if name == names[-1]:
                self.assertTrue(label.cget("text").endswith("…"))
                row.arrow.invoke()
                self.assertIn(name, app.detail_text.get("1.0", "end"))
            else:
                self.assertEqual(label.cget("text"), name)
        self.assertNotIn(icons[0], icons[1:])

    def test_overview_keeps_long_handoffs_compact_and_opens_full_details(self):
        project = Project.from_url("Example", "https://github.com/owner/example")
        portfolio = Portfolio(self.directory)
        portfolio.save_projects([project])
        status = "This is a longer update with Romanian text. " * 22 + "Ședința e mâine."
        action = "Maintainer to review the screenshots " * 20 + "and approve."
        text = fixture().replace("Another line.", status).replace("Maintainer to confirm the mapping.", action)
        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(lambda *_: text))
        self.root.deiconify()
        self.root.update()
        self.wait_for_refresh(app)
        self.assertLess(app.table.winfo_reqheight(), 130 * app.dpi / 96)
        self.assertEqual(app.count.get(), "1")
        self.assertFalse(any(w.cget("text") == "Edit" for w in descendants(app.table) if "text" in w.keys()))
        self.press_enter(self.widget("›"))
        detail = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        body = next(w for w in descendants(detail) if isinstance(w, tk.Text))
        copy = body.get("1.0", "end")
        for expected in ("Supplier automation", status, action):
            self.assertIn(expected, copy)
        self.assertEqual(str(body.cget("state")), "disabled")
        with patch("webbrowser.open") as open_url:
            self.widget("GitHub").invoke()
            open_url.assert_called_once_with(project.url)
        detail.event_generate("<Escape>")
        self.root.update()
        self.assertFalse(detail.winfo_exists())

    def test_summary_finishes_at_a_sentence_boundary_when_the_next_sentence_is_cut(self):
        app = self.module["Dashboard"](self.root, Portfolio(self.directory), RefreshWorker())
        text = "Released v2.5.1 today. The next sentence is too long to fit."
        summary = preview(text, app.body_font, app.body_font.measure("Released v2.5.1 today."), 2)
        self.assertEqual(summary, "Released v2.5.1 today.")

    def test_failed_refresh_keeps_the_saved_time_visible_at_minimum_width(self):
        projects = [Project.from_url(str(n), f"https://github.com/owner/p{n}") for n in range(8)]
        portfolio = Portfolio(self.directory)
        portfolio.save_projects(projects)
        old = datetime.fromisoformat("2025-11-18T19:31:00+02:00")
        portfolio.save_cache({projects[0].key: CacheEntry(fixture(), old)})

        def offline(owner, repo):
            raise GitHubReadError("Connection unavailable")

        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(offline))
        self.root.geometry("790x430")
        self.root.deiconify()
        self.root.update()
        self.wait_for_refresh(app)
        first = app.row_widgets[0]
        self.assertIn("Connection unavailable", first.warning.cget("text"))
        self.assertIn(self.module["local_time"](old), first.warning.cget("text"))
        self.assertLessEqual(first.warning.winfo_reqwidth(), first.warning.winfo_width())
        self.assertLessEqual(first.status.winfo_y() + first.status.winfo_height(), first.warning.winfo_y())
        self.assertLessEqual(first.warning.winfo_y() + first.warning.winfo_reqheight(), first.frame.winfo_height())
        first.arrow.invoke()
        self.assertIn("Connection unavailable", app.detail_text.get("1.0", "end"))

    def test_hover_stays_on_text_and_clears_outside_the_row(self):
        portfolio = Portfolio(self.directory)
        portfolio.save_projects([Project.from_url("Example", "https://github.com/owner/example")])
        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(lambda *_: fixture()))
        self.root.deiconify()
        self.root.update()
        self.wait_for_refresh(app)
        first = app.row_widgets[0]
        first.frame.event_generate("<Leave>", x=-1, y=0)
        normal = first.frame.cget("bg")
        first.frame.event_generate("<Enter>", x=2, y=2)
        hover = first.frame.cget("bg")
        self.assertNotEqual(hover, normal)
        first.frame.event_generate("<Leave>", x=first.status.winfo_x() + 2, y=first.status.winfo_y() + 2,
                                   detail="NotifyInferior")
        self.assertEqual(first.status.cget("bg"), hover)
        self.assertEqual(first.action.cget("bg"), hover)
        first.frame.event_generate("<Leave>", x=2, y=first.frame.winfo_height())
        self.assertEqual(first.status.cget("bg"), normal)

    def test_row_selection_opens_the_correct_project(self):
        portfolio = Portfolio(self.directory)
        projects = [Project.from_url(name, f"https://github.com/owner/{name}") for name in ("One", "Two")]
        portfolio.save_projects(projects)
        app = self.module["Dashboard"](self.root, portfolio, RefreshWorker(
            lambda owner, repo: fixture().replace("Another line.", repo)
        ))
        self.root.deiconify()
        self.root.update()
        self.wait_for_refresh(app)
        actions = [w for w in descendants(app.table) if "text" in w.keys() and w.cget("text") == "Maintainer to confirm the mapping."]
        actions[1].event_generate("<Button-1>")
        self.root.update()
        detail = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        body = next(w for w in descendants(detail) if isinstance(w, tk.Text))
        self.assertIn("Two", body.get("1.0", "end"))
