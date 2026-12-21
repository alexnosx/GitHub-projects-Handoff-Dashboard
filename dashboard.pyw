from datetime import datetime
import os
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import font, messagebox, ttk
from typing import NamedTuple
import webbrowser

from exchange import ExchangeWorker, LocalFolder
from github_reader import begin_login, device_code
from handoff import handoff_prompt
from overview import (
    ASSISTANT_ICONS, BACKGROUND, GREEN, HOVER, INK, LINE, LOCAL_COLORS, MUTED, STATE_COLORS, WARNING,
    local_cue, preview, project_tile, rounded_box, toolbar_button,
)
from portfolio import Portfolio, Project, RefreshWorker, Row
from repository_picker import RepositoryPicker
from windows_ui import enable_dpi_awareness, identify_application, set_caption_colors, show_dialog_below, window_dpi


VERSION = "1.3.0"  # Keep the same as installer.wxs.
README_URL = "https://github.com/alexnosx/GitHub-projects-Handoff-Dashboard#readme"
COLUMNS = ("Project", "Latest status", "Next action", "Last worked  ↓")


class LocalCue(NamedTuple):
    folder: LocalFolder
    frame: tk.Frame
    text: tk.Label
    warning: bool


class RowWidgets(NamedTuple):
    row: Row
    frame: tk.Frame
    tile: tk.Canvas
    name: tk.Button
    state: tk.Label
    status: tk.Label
    action: tk.Label
    when: tk.Label
    assistant: tk.Frame | None
    arrow: tk.Button
    warning: tk.Label | None
    local: LocalCue | None


def local_time(value: datetime) -> str:
    try:
        local = value.astimezone()
    except (OSError, OverflowError, ValueError):
        return value.isoformat(sep=" ", timespec="minutes")
    fmt = "%d %b, %H:%M" if local.year == datetime.now().year else "%d %b %Y, %H:%M"
    return local.strftime(fmt)


class Dashboard:
    def __init__(self, root: tk.Tk, portfolio: Portfolio, worker: RefreshWorker,
                 exchange: ExchangeWorker | None = None):
        self.root = root
        self.portfolio = portfolio
        self.worker = worker
        self.rows = portfolio.rows
        self.showing_saved_rows = True
        self.footer = tk.StringVar(value="Ready to refresh")
        self.count = tk.StringVar()
        self.dpi = round(float(root.tk.call("tk", "scaling")) * 72)
        self.details = None
        self.detail_key = None
        self.detail_edit = None
        self.row_widgets = []
        self.login_process = None
        self.signed_in = False
        self.exchange = exchange
        self.local = {}
        self.shown_cues = {}
        self.local_note = ""
        self.local_available = True
        self.local_revision = 0
        self.check_again = False
        self.reveal = self.reveal_checked = None
        self.open_messages = set()
        self.detail_notice = ""
        self.shown_details = None
        self.message_buttons = {}
        self.return_focus = self.quiet_focus = None
        self.away = False

        root.title(f"Project dashboard {VERSION}")
        icon = str(Path(__file__).with_name("dashboard.ico"))
        root.iconbitmap(default=icon)
        root.iconbitmap(icon)
        root.configure(background=BACKGROUND)
        root.minsize(self.px(790), self.px(400))
        width = min(self.px(1120), root.winfo_screenwidth() - self.px(50))
        height = min(self.px(680), root.winfo_screenheight() - self.px(100))
        root.geometry(f"{width}x{height}")
        self.body_font = font.Font(family="Segoe UI", size=10)
        self.title_font = font.Font(family="Segoe UI", size=21, weight="bold")
        self.bold_font = font.Font(family="Segoe UI Semibold", size=10)
        self.small_font = font.Font(family="Segoe UI", size=9)
        self.small_bold = font.Font(family="Segoe UI Semibold", size=9)
        self.arrow_font = font.Font(family="Segoe UI", size=17)
        self.symbol_font = font.Font(family="Segoe MDL2 Assets", size=10)

        root.bind("<Map>", self.color_title_bar)
        root.bind("<Configure>", self.update_window_dpi)
        self.content = tk.Frame(root, bg=BACKGROUND)
        self.content.pack(fill="both", expand=True)
        self.toolbar = tk.Frame(self.content, bg=BACKGROUND)
        self.toolbar.pack(fill="x")
        tk.Label(self.toolbar, text="Projects", bg=BACKGROUND, fg=INK,
                 font=self.title_font).pack(side="left")
        self.badge = tk.Canvas(self.toolbar, bg=BACKGROUND, highlightthickness=0)
        self.badge.pack(side="left", padx=8)
        self.add_box, self.add_button = toolbar_button(
            self.toolbar, "Get projects from GitHub", "\ue710", self.choose_projects, self.bold_font, primary=True,
        )
        self.add_box.pack(side="right")
        self.refresh_box, self.refresh_button = toolbar_button(
            self.toolbar, "Refresh", "\ue72c", self.start_refresh, self.bold_font,
        )
        self.refresh_box.pack(side="right")
        self.sign_in_box, self.sign_in_button = toolbar_button(
            self.toolbar, "Sign in to GitHub", "\ue8d7", self.sign_in, self.bold_font,
        )

        self.bottom = tk.Frame(self.content, bg=BACKGROUND)
        self.bottom.pack(side="bottom", fill="x")
        self.about_button = tk.Button(self.bottom, text="About", command=self.show_about, font=self.small_font,
                                      bg=BACKGROUND, fg=MUTED, activebackground=HOVER, relief="flat", borderwidth=0,
                                      padx=4, pady=0, cursor="hand2")
        self.about_button.bind("<Return>", lambda event: self.about_button.invoke())
        self.about_button.pack(side="right", padx=(12, 0))
        self.sort_hint = tk.Label(self.bottom, text="↓  Latest work first", font=self.small_font,
                                  bg=BACKGROUND, fg=MUTED)
        self.sort_hint.pack(side="right")
        tk.Label(self.bottom, text="\ue823", font=self.symbol_font, bg=BACKGROUND, fg=MUTED).pack(side="left")
        self.message = tk.Label(self.bottom, text=self.footer.get(), bg=BACKGROUND, fg=MUTED,
                                font=self.small_font, anchor="w", justify="left")
        self.message.pack(side="left", fill="x", expand=True, padx=6)
        self.footer.trace_add("write", self.update_footer)

        self.sheet = tk.Canvas(self.content, bg=BACKGROUND, highlightthickness=0)
        self.sheet.pack(fill="x")
        self.header = tk.Frame(self.sheet, bg="#f8faf9")
        self.header_labels = []
        for title in COLUMNS:
            label = tk.Label(self.header, text=title, bg="#f8faf9", fg=MUTED, anchor="w",
                             font=self.small_bold, padx=0, pady=0)
            self.header_labels.append(label)
        self.canvas = tk.Canvas(self.sheet, bg="white", highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.sheet, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.table = tk.Frame(self.canvas, bg="white")
        self.table_window = self.canvas.create_window(0, 0, window=self.table, anchor="nw")
        self.bottom.lift()  # Tab reaches About after the projects.
        self.content.bind("<Configure>", self.resize_table)
        root.bind("<MouseWheel>", self.scroll)
        self.render()
        if portfolio.settings_error:
            self.footer.set(portfolio.settings_error)
        elif self.rows:
            self.footer.set("Showing saved data where available")
            root.after_idle(self.start_refresh)
        else:
            self.footer.set("Choose Get projects from GitHub. Sign in if prompted.")
            self.sign_in_button.focus_set()
        root.protocol("WM_DELETE_WINDOW", self.quit_dashboard)
        if exchange:
            root.bind_all("<FocusOut>", lambda event: self.focus_left(), add="+")
            root.bind_all("<FocusIn>", lambda event: self.focus_returned(), add="+")

    def quit_dashboard(self):
        if self.login_process is not None and self.login_process.poll() is None:
            self.login_process.terminate()
        self.root.destroy()

    def sign_in(self):
        try:
            process = begin_login()
        except OSError:
            self.footer.set("Could not start GitHub CLI. Check your installation and try again.")
            return
        self.login_process = process
        self.update_buttons()
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title("Sign in to GitHub")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=self.px(20))
        panel.pack()
        message = tk.StringVar(value="Requesting a one-time code from GitHub…")
        code = tk.StringVar()
        ttk.Label(panel, text="The dashboard only reads from GitHub.\n"
                  "GitHub CLI also requests repository write access.\n"
                  "Review permissions before approving.",
                  justify="left").pack(anchor="w", pady=(0, self.px(12)))
        ttk.Label(panel, textvariable=message, wraplength=self.px(370), justify="left").pack()
        ttk.Label(panel, textvariable=code, font=self.title_font).pack(pady=self.px(12))
        events = SimpleQueue()

        def listen():
            plaintext = False
            with process.stdout:
                for line in process.stdout:
                    if b"authentication credentials saved in plain text" in line.lower():
                        plaintext = True
                    value = device_code(line)
                    if value:
                        events.put(value)
            events.put((process.wait(), plaintext))

        def open_github():
            try:
                dialog.clipboard_clear()
                dialog.clipboard_append(code.get())
            except tk.TclError:
                message.set("Enter the code shown here at https://github.com/login/device.")
                return
            if webbrowser.open("https://github.com/login/device"):
                message.set("Paste the code in GitHub and approve access with your own account. "
                            "This window closes after sign-in.")
            else:
                message.set("Open https://github.com/login/device and paste the copied code.")

        def cancel():
            if process.poll() is None:
                process.terminate()
            self.login_process = None
            dialog.destroy()
            self.update_buttons()

        def check_login():
            if self.login_process is not process:
                return
            while not events.empty():
                event = events.get()
                if isinstance(event, str):
                    code.set(event)
                    message.set("Open GitHub, paste this code and sign in with your own account.")
                    authorize.configure(state="normal")
                    authorize.focus_set()
                else:
                    exit_code, plaintext = event
                    self.login_process = None
                    dialog.destroy()
                    self.signed_in = exit_code == 0
                    if plaintext:
                        messagebox.showwarning(
                            "GitHub token stored in plain text",
                            "GitHub CLI saved your token in plain text on this computer. Anyone who "
                            "can read that file can use the token.\n\n"
                            "Check Windows Credential Manager before signing in again. If the file "
                            "may have been exposed, revoke GitHub CLI access in GitHub Settings > Applications.",
                            parent=self.root,
                        )
                    self.update_buttons()
                    if self.signed_in:
                        if self.rows:
                            self.start_refresh()
                        else:
                            self.footer.set("Signed in to GitHub. Choose the repositories to add.")
                            self.choose_projects()
                    else:
                        self.footer.set("Sign-in failed or expired. Check your connection and try again.")
                    return
            self.root.after(150, check_login)

        authorize = ttk.Button(panel, text="Copy code and open GitHub", command=open_github, state="disabled")
        authorize.pack(side="right", padx=(8, 0))
        ttk.Button(panel, text="Cancel", command=cancel).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.bind("<Escape>", lambda event: cancel())
        show_dialog_below(dialog, self.sign_in_box if self.sign_in_box.winfo_ismapped() else self.add_box)
        dialog.grab_set()
        Thread(target=listen, daemon=True).start()
        check_login()

    def show_about(self):
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title("About")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg="white")
        body = tk.Frame(dialog, bg="white")
        body.pack(fill="both", padx=self.px(16), pady=(self.px(17), self.px(14)))

        def line(text, face, color, space=0):
            # The label margin absorbs the few pixels Windows takes from fixed-size dialogs on scaled monitors.
            tk.Label(body, text=text, font=face, fg=color, bg="white", anchor="w", justify="left",
                     padx=self.px(6), wraplength=self.px(360)).pack(fill="x", pady=(0, self.px(space)))

        if not self.exchange:
            local = ("To see open requests from your assistants on this PC, set AGENT_EXCHANGE_DIR "
                     "and restart the app. The README has the steps.")
        elif self.local_available:
            local = "Open requests from your assistants on this PC appear under Next action."
        else:
            local = "The folder in AGENT_EXCHANGE_DIR is not available. Check the folder and refresh."
        line("Project dashboard", self.title_font, INK)
        line(f"Version {VERSION}", self.body_font, MUTED, 12)
        line("Shows the status, next action and last assistant for your GitHub projects.", self.body_font, INK, 14)
        line(f"Local handoffs: {'On' if self.exchange else 'Off'}", self.bold_font, INK)
        line(local, self.small_font, MUTED if self.local_available else WARNING, 14)
        line("Independent project, not affiliated with GitHub.\nMIT license. © 2026 Alexandru Pop",
             self.small_font, MUTED)

        def close():
            dialog.destroy()
            self.about_button.focus_set()

        actions = tk.Frame(dialog, bg=BACKGROUND, padx=self.px(20), pady=self.px(14))
        actions.pack(fill="x")
        ttk.Button(actions, text="Open README on GitHub", command=lambda: webbrowser.open(README_URL)).pack(side="left")
        done = ttk.Button(actions, text="Close", command=close)
        done.pack(side="right")
        dialog.bind("<Escape>", lambda event: close())
        dialog.protocol("WM_DELETE_WINDOW", close)
        show_dialog_below(dialog, self.about_button, above=True)
        dialog.grab_set()
        done.focus_set()

    def px(self, value):
        return round(value * self.dpi / 96)

    def color_title_bar(self, event):
        if event.widget is self.root:
            set_caption_colors(self.root, GREEN, "#ffffff")
            self.update_window_dpi(event)

    def update_window_dpi(self, event):
        if event.widget is not self.root:
            return
        dpi = window_dpi(self.root)
        if not dpi or dpi == self.dpi:
            return

        ratio = dpi / self.dpi
        self.dpi = dpi
        self.root.tk.call("tk", "scaling", dpi / 72)
        # Existing Tk font instances retain their old metrics until reconfigured.
        for name in font.names(self.root):
            current = font.nametofont(name, root=self.root)
            current.configure(size=current.cget("size"))
        self.render()
        min_width, min_height = self.root.minsize()
        self.root.minsize(round(min_width * ratio), round(min_height * ratio))
        if self.root.state() == "normal" and self.root.winfo_width() > 1:
            width = round(self.root.winfo_width() * ratio)
            height = round(self.root.winfo_height() * ratio)
            self.root.geometry(f"{width}x{height}")

    def scroll(self, event):
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        if widget and (widget == self.canvas or str(widget).startswith(f"{self.table}.")):
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def resize_table(self, event=None):
        if event is not None and event.widget is not self.content:
            return
        px = self.px
        margin = px(24)
        self.width = max(px(650), self.content.winfo_width() - 2 * margin)
        self.message.configure(wraplength=max(200, self.width - px(250)))
        available = self.content.winfo_height() - self.toolbar.winfo_reqheight() - self.bottom.winfo_reqheight()
        available -= px(38) + px(26)
        header_height = px(38)
        row_height = max(px(70), self.body_font.metrics("linespace") * 3 + px(10))
        total = max(1, len(self.rows)) * row_height
        height = min(total, max(row_height, available - header_height - px(12)))
        scrolling = height < total
        gutter = self.scrollbar.winfo_reqwidth() if scrolling else 0
        width = self.width - 2 - gutter
        sheet_height = header_height + height + px(10)
        self.sheet.configure(height=sheet_height)
        self.sheet.delete("shape")
        rounded_box(self.sheet, self.width - 1, sheet_height - 1, px(15), "#f8faf9", LINE)
        self.sheet.create_rectangle(1, header_height, self.width - 2, sheet_height - px(8),
                                    fill="white", outline="", tags="shape")
        self.sheet.create_line(1, header_height, self.width - 1, header_height, fill=LINE, tags="shape")
        self.header.place(x=1, y=px(6), width=self.width - 2, height=header_height - px(6))
        self.canvas.place(x=1, y=header_height + 1, width=width, height=height)
        if scrolling:
            self.scrollbar.place(x=width + 1, y=header_height + 1, width=gutter, height=height)
        else:
            self.scrollbar.place_forget()
        self.canvas.itemconfigure(self.table_window, width=width)
        self.canvas.configure(scrollregion=(0, 0, width, total), yscrollincrement=px(20))
        margin = px(17)
        right = width - px(39)
        worked = right - px(119)
        usable = worked - margin
        edges = (margin, margin + round(usable * .29), margin + round(usable * .665), worked, right)
        widths = [b - a - px(13) for a, b in zip(edges, edges[1:])]
        for label, x, cell_width in zip(self.header_labels, edges, widths):
            label.place(x=x, y=px(13), width=cell_width, anchor="w")
        for widgets in self.row_widgets:
            self.layout_row(widgets, edges, widths, row_height)

    def layout_row(self, widgets, edges, widths, height):
        row, frame, tile, name, state, status, action, when, assistant, arrow, warning, local = widgets
        px = self.px
        frame.configure(height=height)
        tile.place(x=edges[0], rely=.5, anchor="w")
        name_x = edges[0] + px(45)
        name_width = widths[0] - px(45)
        name.configure(text=preview(row.project.name, self.bold_font, name_width - px(8), 1))
        name.place(x=name_x, rely=.5, y=-px(1), anchor="sw", width=name_width)
        state.place(x=name_x + px(2), rely=.5, y=px(1), anchor="nw")
        note = row.handoff
        summary = note.status if note else row.error or "Awaiting first refresh"
        status_lines = 3
        if warning:
            cached = f"Cached · {local_time(row.retrieved_at)}"
            status_lines = 2
            if row.error:
                reason = preview(row.error.split(". ", 1)[0], self.small_font, widths[1], 1)
                cached = f"{reason}\n{cached}"
                status_lines = 1
            warning.configure(text=cached)
        status.configure(text=preview(summary, self.body_font, widths[1], status_lines))
        warning_height = warning.winfo_reqheight() if warning else 0
        status.place(x=edges[1], rely=.5, y=-(warning_height // 2), anchor="w", width=widths[1])
        if warning:
            warning.place(x=edges[1], rely=.5, y=(status.winfo_reqheight() + 1) // 2,
                          anchor="w", width=widths[1])
        action.configure(text=preview(note.next_action if note else "N/A", self.body_font, widths[2], 2 if local else 3))
        cue_height = max(widget.winfo_reqheight() for widget in local.frame.winfo_children()) if local else 0
        action.place(x=edges[2], rely=.5, y=-(cue_height // 2), anchor="w", width=widths[2])
        if local:
            icons = sum(widget.winfo_reqwidth() for widget in local.frame.winfo_children() if widget is not local.text)
            room = widths[2] - icons - 2 * px(5)
            local.text.configure(text=local_cue(local.folder, self.small_font, room, datetime.now().date()))
            local.frame.place(x=edges[2], rely=.5, y=(action.winfo_reqheight() + 1) // 2, anchor="w")
        when.place(x=edges[3], rely=.5, anchor="sw" if note else "w", width=widths[3])
        if note:
            assistant.place(x=edges[3], rely=.5, y=px(2), anchor="nw")
        arrow.place(x=edges[4], rely=.5, width=px(32), height=px(36), anchor="w")

    def reveal_control(self, event):
        if event.widget is self.quiet_focus:
            self.quiet_focus = None
        elif not self.in_view(event.widget):
            self.scroll_to(event.widget)

    def in_view(self, widget):
        top = widget.winfo_rooty() - self.canvas.winfo_rooty()
        return top >= 0 and top + widget.winfo_height() <= self.canvas.winfo_height()

    def scroll_to(self, widget):
        region = self.canvas.bbox("all")
        if region:
            y = widget.winfo_rooty() - self.table.winfo_rooty()
            self.canvas.yview_moveto(max(0, y - 25) / max(region[3], 1))

    def row_control(self, focused):
        return next((getattr(widgets, focused[1]) for widgets in self.row_widgets
                     if focused and widgets.row.project.key == focused[0]), None)

    def row_focus(self):
        focused = self.root.focus_lastfor()
        for widgets in self.row_widgets:
            for control in ("name", "arrow"):
                if getattr(widgets, control) is focused:
                    return widgets.row.project.key, control
        return None

    def restore_row_focus(self, focused):
        widget = self.row_control(focused)
        if widget:
            self.quiet_focus = widget
            widget.focus_set()

    def render(self):
        focused = self.row_focus()
        top = self.canvas.yview()[0]
        was_in_view = focused and self.in_view(self.row_control(focused))
        self.shown_cues = self.cues()
        for widget in self.table.winfo_children():
            widget.destroy()
        self.row_widgets.clear()
        px = self.px
        self.content.configure(padx=px(24))
        self.toolbar.pack_configure(pady=(px(20), px(18)))
        self.bottom.pack_configure(pady=px(13))
        self.refresh_box.pack_configure(padx=(0, px(9)))
        self.count.set(str(len(self.rows)))
        width = max(px(25), self.small_bold.measure(self.count.get()) + px(12))
        self.badge.configure(width=width, height=px(23))
        self.badge.delete("all")
        rounded_box(self.badge, width - 1, px(22), px(7), "#e5ebe8", "#e5ebe8")
        self.badge.create_text(width / 2, px(11), text=self.count.get(), font=self.small_bold, fill=MUTED)
        for row in self.rows:
            self.render_row(row)
        if not self.rows:
            tk.Label(self.table, text="Choose Get projects from GitHub to build your list.", bg="white", fg=MUTED,
                     font=self.body_font).pack(pady=px(18))
        self.resize_table()
        self.canvas.yview_moveto(top)
        moved = self.row_control(focused)
        if was_in_view and moved:
            # A refresh can reorder the list. Follow a row the user could see.
            self.root.update_idletasks()
            if not self.in_view(moved):
                self.scroll_to(moved)
        if self.root.grab_current():
            # Leave the open dialog focused and return to the row when details close.
            self.return_focus = focused or self.return_focus
        else:
            self.restore_row_focus(focused)
        self.update_buttons()

    def render_row(self, row):
        frame = tk.Frame(self.table, bg="white", cursor="hand2")
        frame.pack(fill="x")
        tile = project_tile(frame, row.project, self.px(35))
        link = tk.Button(frame, command=lambda: webbrowser.open(row.project.url),
                         font=self.bold_font, fg=INK, bg="white", activebackground=HOVER,
                         anchor="w", relief="flat", borderwidth=0, padx=0, pady=0, cursor="hand2")
        arrow = tk.Button(frame, text="›", command=lambda: self.show_details(row),
                          font=self.arrow_font, fg=MUTED, bg="white", activebackground=HOVER,
                          relief="flat", borderwidth=0, cursor="hand2")
        for control in (link, arrow):
            control.bind("<FocusIn>", self.reveal_control)
            control.bind("<Return>", lambda event: event.widget.invoke())

        def label(text="", face=self.body_font, color=INK):
            return tk.Label(frame, text=text, anchor="w", justify="left", font=face,
                            bg="white", fg=color, padx=0, pady=0, borderwidth=0)

        note = row.handoff
        state = label("●  " + note.state.capitalize() if note else "N/A", self.small_font,
                      STATE_COLORS[note.state] if note else MUTED)
        status = label(color=INK if note else MUTED)
        action = label(color=INK if note else MUTED)
        when = label(local_time(note.last_worked_on) if note else "N/A", self.small_font)
        assistant = None
        warning = None
        if note:
            assistant = tk.Frame(frame, bg="white")
            symbol, color = ASSISTANT_ICONS.get(note.last_assistant.casefold(), ("◇", MUTED))
            tk.Label(assistant, text=symbol, fg=color, bg="white", font=self.small_bold,
                     width=2, padx=0, pady=0).pack(side="left")
            assistant_name = preview(note.last_assistant, self.small_font, self.px(90), 1)
            tk.Label(assistant, text=assistant_name, fg=MUTED, bg="white", font=self.small_font,
                     padx=self.px(5), pady=0).pack(side="left")
            if row.error or self.showing_saved_rows:
                warning = label(face=self.small_font, color=WARNING)
        folder = self.local.get(row.project.key)
        local = self.render_cue(frame, folder) if folder else None

        surfaces = [frame, *frame.winfo_children()]
        if assistant:
            surfaces.extend(assistant.winfo_children())
        if local:
            surfaces.extend(local.frame.winfo_children())

        def highlight(color):
            for widget in surfaces:
                widget.configure(bg=color)

        def leave_row(event):
            # Tk also sends Leave when the pointer enters a child of the frame.
            if not (0 <= event.x < frame.winfo_width() and 0 <= event.y < frame.winfo_height()):
                highlight("white")

        for widget in surfaces:
            if widget not in (link, arrow):
                widget.bind("<Button-1>", lambda event: self.show_details(row))
        frame.bind("<Enter>", lambda event: highlight(HOVER))
        frame.bind("<Leave>", leave_row)
        tk.Frame(frame, bg=LINE, height=1).place(relwidth=1, rely=1, anchor="sw")
        self.row_widgets.append(RowWidgets(
            row, frame, tile, link, state, status, action, when, assistant, arrow, warning, local,
        ))

    def render_cue(self, parent, folder):
        frame = tk.Frame(parent, bg="white")
        color = LOCAL_COLORS[folder.requests[0].state] if folder.requests else WARNING

        def label(text, face, color):
            widget = tk.Label(frame, text=text, font=face, fg=color, bg="white", padx=0, pady=0, borderwidth=0)
            widget.pack(side="left", padx=(0, self.px(5)))
            return widget

        label("\ue7f4" if folder.requests else "\ue7ba", self.symbol_font, color)
        text = label("", self.small_font, color)
        warning = bool(folder.requests and folder.problems)
        if warning:
            label("\ue7ba", self.symbol_font, WARNING)
        return LocalCue(folder, frame, text, warning)

    def show_details(self, row):
        if self.details:
            self.details.lift()
            return
        dialog = self.details = tk.Toplevel(self.root)
        self.detail_key = row.project.key
        self.return_focus = None
        dialog.withdraw()
        dialog.transient(self.root)
        dialog.title("Project details")
        dialog.configure(bg="white")
        title = tk.Label(dialog, text=preview(row.project.name, self.title_font, self.px(460), 2),
                         font=self.title_font, bg="white", fg=INK, justify="left", anchor="w")
        title.pack(fill="x", padx=self.px(22), pady=(self.px(17), self.px(8)))
        actions = tk.Frame(dialog, bg=BACKGROUND, padx=self.px(20), pady=self.px(14))
        actions.pack(side="bottom", fill="x")
        ttk.Button(actions, text="GitHub", command=lambda: webbrowser.open(row.project.url)).pack(side="left")
        self.detail_edit = ttk.Button(actions, text="Edit", command=lambda: self.edit_from_details(row.project))
        self.detail_edit.pack(side="left", padx=8)

        def copy_prompt():
            try:
                dialog.clipboard_clear()
                dialog.clipboard_append(handoff_prompt(row.project.url))
            except tk.TclError:
                messagebox.showerror("Clipboard", "Could not copy the prompt. Try again.", parent=dialog)
                return
            copy.configure(text="Prompt copied")
            reset = copy.after(2500, lambda: copy.configure(text="Copy handoff prompt", state="normal"))
            copy.configure(state="disabled")
            copy.bind("<Destroy>", lambda event: copy.after_cancel(reset))

        copy = ttk.Button(actions, text="Copy handoff prompt", command=copy_prompt)
        copy.pack(side="left")
        close = self.detail_close = ttk.Button(actions, text="Close", command=self.close_details)
        close.pack(side="right")
        body = tk.Frame(dialog, bg="white")
        body.pack(fill="both", expand=True, padx=self.px(21), pady=(0, self.px(14)))
        self.detail_text = tk.Text(body, wrap="word", borderwidth=0, highlightthickness=0, font=self.body_font,
                                   bg="white", fg=INK, width=60, height=18, padx=2, pady=2, spacing2=3)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.detail_text.yview)
        def update_scrollbar(first, last):
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.pack_forget()
            elif not scroll.winfo_manager():
                scroll.pack(side="right", fill="y", before=self.detail_text)

        self.detail_text.configure(yscrollcommand=update_scrollbar)
        self.detail_text.pack(fill="both", expand=True)
        self.detail_text.tag_configure("section", font=self.bold_font, foreground=GREEN, spacing1=self.px(14))
        self.detail_text.tag_configure("muted", foreground=MUTED)
        self.detail_text.tag_configure("warning", foreground=WARNING)
        for state, color in LOCAL_COLORS.items():
            self.detail_text.tag_configure(state, font=self.bold_font, foreground=color, spacing1=self.px(14))
        self.detail_text.tag_configure("message", background="#f1f6fc", lmargin1=self.px(10), lmargin2=self.px(10),
                                       rmargin=self.px(10), spacing1=self.px(3))
        self.fill_details(row)
        dialog.bind("<Escape>", lambda event: self.close_details())
        dialog.protocol("WM_DELETE_WINDOW", self.close_details)
        self.update_buttons()
        dialog.update_idletasks()
        dialog.minsize(max(self.px(400), actions.winfo_reqwidth() + self.px(8)), self.px(305))
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dialog.winfo_reqheight()) // 2)
        dialog.geometry(f"+{x}+{y}")
        dialog.deiconify()
        dialog.grab_set()
        close.focus_set()

    def fill_details(self, row):
        text = self.detail_text
        focused = next((file for file, button in self.message_buttons.items() if button is self.root.focus_get()), None)
        top = text.yview()[0]
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("end", row.project.url, "muted")
        note = row.handoff
        if row.error:
            text.insert("end", f"\n\n{row.error}", "warning")
        if not note:
            text.insert("end", "\n\nTo prepare HANDOFF.md, copy the handoff prompt and paste it into "
                        "your AI assistant in this repository. Refresh after the file is published.", "muted")
        if note:
            if row.error or self.showing_saved_rows:
                text.insert("end", f"\nSaved from {local_time(row.retrieved_at)}", "warning")
            text.insert("end", f"\n\n{note.description}\n")
            text.insert("end", f"{note.state.capitalize()}   ·   {local_time(note.last_worked_on)}   ·   {note.last_assistant}", "muted")
            for title, value in (("Latest status", note.status), ("Next action", note.next_action)):
                text.insert("end", "\n")
                text.insert("end", title + "\n", "section")
                text.insert("end", value)
        elif not row.error:
            text.insert("end", "\n\nAwaiting first refresh", "muted")
        self.fill_local(text)
        text.configure(state="disabled")
        text.yview_moveto(top)
        if focused:
            button = self.message_buttons.get(focused, self.detail_close)
            if button is not self.detail_close:
                # Tk can only focus an embedded button after it is on screen.
                text.see(button)
                text.update_idletasks()
            button.focus_set()

    def fill_local(self, text):
        self.message_buttons.clear()
        self.shown_details = self.local_details()
        folder = self.local.get(self.detail_key)
        if self.detail_notice:
            text.insert("end", f"\n\n{self.detail_notice}", "warning")
        if not folder:
            return
        for item in folder.requests:
            text.insert("end", "\n")
            text.insert("end", f"Local handoff · {item.state}\n", item.state)
            text.insert("end", f"{item.sender} → {item.recipient}" if item.sender else f"To {item.recipient}")
            if item.written:
                # A date without a time stays as written instead of gaining a midnight.
                exact = item.written_at and ":" in item.written
                text.insert("end", f"\nWritten {local_time(item.written_at) if exact else item.written}", "muted")
            if item.source:
                text.insert("end", f"\n{item.source}", "muted")
            if not item.body:
                continue
            message = (item.file, item.fingerprint)
            shown = message in self.open_messages
            waiting = self.reveal and self.reveal[2] == message
            button = ttk.Button(text, text="Hide message" if shown else "Checking…" if waiting else "View message",
                                cursor="arrow", command=lambda message=message: self.toggle_message(message))
            button.bind("<FocusIn>", lambda event: text.see(event.widget))
            self.message_buttons[item.file] = button
            text.insert("end", "\n")
            text.window_create("end", window=button, pady=self.px(6))
            if shown:
                text.insert("end", "\n")
                text.insert("end", item.body, "message")
        for problem in folder.problems:
            text.insert("end", f"\n\n{problem.title}. {problem.detail}", "warning")
        text.insert("end", f"\n\nMatched by folder name · {folder.name}", "muted")

    def close_details(self):
        self.details.destroy()
        self.details = self.detail_key = self.detail_edit = None
        self.reveal = None
        self.detail_notice = ""
        self.open_messages.clear()
        self.message_buttons.clear()
        self.restore_row_focus(self.return_focus)
        self.return_focus = None

    def refresh_details(self):
        self.fill_details(next(row for row in self.rows if row.project.key == self.detail_key))

    def toggle_message(self, message):
        self.detail_notice = ""
        if message in self.open_messages:
            self.open_messages.remove(message)
        else:
            self.reveal = (self.details, self.detail_key, message)
            self.check_local()
        self.refresh_details()

    def cues(self):
        """Describe what the overview shows, so an unchanged check can skip the redraw."""
        today = datetime.now().date()
        return {key: (local_cue(folder, self.small_font, 10**6, today), bool(folder.problems),
                      folder.requests[0].state if folder.requests else None)
                for key, folder in self.local.items()}

    def local_details(self):
        return self.local.get(self.detail_key), frozenset(self.open_messages), self.detail_notice, self.reveal

    def check_local(self):
        if not self.exchange:
            return
        if not self.portfolio.projects:
            self.local, self.local_note, self.local_available = {}, "", True
            self.update_footer()
        elif self.exchange.start(self.portfolio.projects, self.local_revision):
            self.check_again = False
            self.reveal_checked = self.reveal
            self.root.after(70, self.finish_local)
        else:
            self.check_again = True

    def finish_local(self):
        result = self.exchange.take_result()
        if result is None:
            self.root.after(70, self.finish_local)
            return
        if result.revision != self.local_revision:
            self.check_local()
            return
        self.local_available = result.folders is not None
        self.local = result.folders or {}
        self.local_note = (f"Local checked {local_time(result.finished_at)}" if self.local_available
                           else "Exchange folder unavailable. Check the folder and refresh.")
        self.update_footer()
        if self.cues() != self.shown_cues:
            self.render()
        if self.details:
            self.update_messages()
        if self.check_again:
            self.check_local()

    def update_messages(self):
        folder = self.local.get(self.detail_key)
        current = {(item.file, item.fingerprint) for item in folder.requests} if folder else set()
        if self.open_messages - current:
            self.open_messages &= current
            self.detail_notice = ("The open message changed or is no longer active, so it was closed." if self.local_available
                                  else "The exchange folder is unavailable, so the open message was closed.")
        opened = False
        # Only the latest check, started after the click, can open the message.
        if self.reveal and self.reveal is self.reveal_checked and not self.check_again:
            dialog, key, message = self.reveal
            self.reveal = None
            if dialog is self.details and key == self.detail_key and message in current:
                self.open_messages.add(message)
                opened = True
            elif self.local_available:
                self.detail_notice = "This message changed or is no longer active. Check the details before opening it."
            else:
                self.detail_notice = "The exchange folder is unavailable, so the message was not opened."
        if self.local_details() != self.shown_details:
            self.refresh_details()
        if opened:
            # Show as much of the message as fits, starting at its button.
            self.detail_text.see(self.detail_text.tag_nextrange("message", self.message_buttons[message[0]])[1])
            self.detail_text.see(self.message_buttons[message[0]])

    def has_focus(self):
        return bool(self.root.tk.call("focus"))

    def focus_left(self):
        def check():
            self.away = self.away or not self.has_focus()

        self.root.after_idle(check)

    def focus_returned(self):
        if self.away:
            self.away = False
            self.check_local()

    def update_footer(self, *_):
        self.message.configure(text=" · ".join(filter(None, (self.footer.get(), self.local_note))),
                               fg=MUTED if self.local_available else WARNING)

    def edit_from_details(self, project):
        self.close_details()
        anchor = next(widgets.arrow for widgets in self.row_widgets if widgets.row.project.key == project.key)
        self.edit_project(project, anchor)

    def update_buttons(self):
        disabled = bool(self.portfolio.settings_error or self.worker.running or self.login_process)
        need_login = any(row.error and row.error.startswith("Sign in to GitHub") for row in self.rows)
        if need_login or (not self.rows and not self.signed_in):
            self.sign_in_box.pack(side="right", padx=(0, self.px(4)))
        else:
            self.sign_in_box.pack_forget()
        self.sign_in_button.configure(state="disabled" if disabled else "normal")
        self.add_button.configure(state="disabled" if disabled else "normal")
        if self.detail_edit:
            self.detail_edit.configure(state="disabled" if disabled else "normal")
        self.refresh_button.configure(state="disabled" if disabled or not self.rows else "normal")

    def start_refresh(self):
        self.check_local()
        if not self.portfolio.projects or not self.worker.start(self.portfolio.projects, self.portfolio.cache):
            return
        self.footer.set("Refreshing from GitHub…")
        self.update_buttons()
        self.root.after(70, self.finish_refresh)

    def finish_refresh(self):
        result = self.worker.take_result()
        if result is None:
            self.root.after(70, self.finish_refresh)
            return
        if isinstance(result, Exception):
            self.footer.set(f"Refresh failed ({type(result).__name__}). Try again.")
            self.update_buttons()
            return

        self.rows = result.rows
        self.showing_saved_rows = False
        clock = local_time(result.finished_at)
        saved = any(row.error and row.handoff for row in self.rows)
        if result.read_count:
            footer = f"Refreshed {clock}, {result.read_count} of {len(self.rows)} read"
        else:
            footer = f"Refresh failed at {clock}. See the project rows for details."
        if saved:
            footer += " · showing saved data"
        if result.cache != self.portfolio.cache:
            try:
                self.portfolio.save_cache(result.cache)
            except OSError:
                footer += " · could not save the cache on disk"
        self.footer.set(footer)
        refresh_had_focus = self.root.focus_get() == self.refresh_button
        self.render()
        if self.details:
            self.refresh_details()
        if refresh_had_focus:
            self.refresh_button.focus_set()

    def choose_projects(self):
        RepositoryPicker(self.root, self.add_box, self.portfolio.projects, self.save_projects,
                         self.edit_project, self.sign_in)

    def save_projects(self, projects, refresh_needed=True):
        self.portfolio.save_projects(projects)
        self.local_revision += 1
        self.footer.set("Showing saved data where available" if projects else "Choose Get projects from GitHub.")
        self.rows = self.portfolio.rows
        self.showing_saved_rows = True
        self.render()
        if refresh_needed:
            self.start_refresh()
        else:
            self.check_local()

    def edit_project(self, project: Project | None = None, anchor: tk.Button | None = None):
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title("Edit project" if project else "Add project")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        name = tk.StringVar(value=project.name if project else "")
        url = tk.StringVar(value=project.url if project else "")
        error = tk.StringVar()
        entries = []
        for label, variable in (("Project name", name), ("GitHub repository URL", url)):
            ttk.Label(panel, text=label).pack(anchor="w")
            entry = ttk.Entry(panel, textvariable=variable, width=48)
            entry.pack(fill="x", pady=(2, 9))
            entries.append(entry)
        ttk.Label(panel, textvariable=error, foreground="#8a3c26", wraplength=350).pack(anchor="w")
        actions = ttk.Frame(panel)
        actions.pack(fill="x", pady=(8, 0))

        def apply(projects, refresh_needed):
            try:
                self.save_projects(projects, refresh_needed)
            except (OSError, ValueError) as problem:
                error.set(str(problem))
                return
            dialog.destroy()

        def save():
            try:
                updated = Project.from_url(name.get(), url.get())
            except ValueError as problem:
                error.set(str(problem))
                return
            projects = list(self.portfolio.projects)
            if project:
                projects[projects.index(project)] = updated
            else:
                projects.append(updated)
            apply(projects, True)

        def remove():
            if messagebox.askyesno("Remove project", f"Remove {project.name} from this dashboard?", parent=dialog):
                apply([item for item in self.portfolio.projects if item != project], False)

        if project:
            ttk.Button(actions, text="Remove", command=remove).pack(side="left")
        ttk.Button(actions, text="Save", command=save).pack(side="right")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=6)
        dialog.bind("<Return>", lambda event: event.widget.invoke() if isinstance(event.widget, ttk.Button) else save())
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        show_dialog_below(dialog, anchor if anchor is not None else self.add_box)
        dialog.grab_set()
        entries[0].focus_set()


def lock_profile(directory: Path):
    import msvcrt

    directory.mkdir(parents=True, exist_ok=True)
    lock = (directory / "dashboard.lock").open("a+b")
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        lock.close()
        raise BlockingIOError("The dashboard is already open for this Windows profile.") from error
    return lock


def main():
    enable_dpi_awareness()
    identify_application()
    root = tk.Tk()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        root.withdraw()
        messagebox.showerror("Project dashboard", "Windows did not provide the Local AppData folder.")
        root.destroy()
        return
    directory = Path(local_app_data) / "ProjectsDashboard"
    try:
        lock = lock_profile(directory)
    except OSError as error:
        root.withdraw()
        messagebox.showerror("Project dashboard", str(error))
        root.destroy()
        return
    with lock:
        exchange = os.environ.get("AGENT_EXCHANGE_DIR", "").strip()
        Dashboard(root, Portfolio(directory), RefreshWorker(), ExchangeWorker(exchange) if exchange else None)
        root.mainloop()


if __name__ == "__main__":
    main()
