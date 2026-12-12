"""Choose repositories visible to the current GitHub CLI account."""

from collections import Counter
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import font, ttk

import github_reader
from portfolio import Project
from windows_ui import show_dialog_below


def _load_repositories(results):
    try:
        results.put(github_reader.list_repositories())
    except github_reader.GitHubReadError as error:
        results.put(error)


class RepositoryPicker(tk.Toplevel):
    def __init__(self, root, anchor, projects, save, manual, sign_in):
        super().__init__(root)
        self.withdraw()
        self.transient(root)
        self.title("Get projects from GitHub")
        self.projects = projects
        self.save = save
        self.names = []
        self.checked = set()
        self.sign_in = sign_in
        panel = ttk.Frame(self, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Search by owner or repository").pack(anchor="w")
        self.query = tk.StringVar()
        self.query.trace_add("write", self.filter_list)
        self.search = ttk.Entry(panel, textvariable=self.query, width=52, state="disabled")
        self.search.pack(fill="x", pady=(8, 6))
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(0, 6))
        self.select_all = ttk.Button(buttons, text="Select all", command=lambda: self.set_all(True), state="disabled")
        self.select_all.pack(side="left")
        self.clear_all = ttk.Button(buttons, text="Clear all", command=lambda: self.set_all(False), state="disabled")
        self.clear_all.pack(side="left", padx=6)
        self.count = ttk.Label(buttons)
        self.count.pack(side="right")

        actions = ttk.Frame(panel)
        actions.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Button(actions, text="Enter URL manually", command=lambda: self.switch_to(manual)).pack(side="left")
        self.confirm = ttk.Button(actions, text="Add selected", command=self.add, state="disabled")
        self.confirm.pack(side="right")
        ttk.Button(actions, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        self.message = ttk.Label(panel, wraplength=self.search.winfo_reqwidth())
        self.message.pack(side="bottom", anchor="w", pady=(8, 0))
        self.font = font.nametofont("TkDefaultFont", root=self)
        ttk.Style(self).configure("Repositories.Treeview", font=self.font, rowheight=self.font.metrics("linespace") + 8)
        self.tree = ttk.Treeview(panel, show="tree", selectmode="browse", height=10, style="Repositories.Treeview")
        self.tree.column("#0", width=420, stretch=True)
        vertical = ttk.Scrollbar(panel, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(panel, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        vertical.pack(side="right", fill="y")
        horizontal.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Button-1>", lambda event: self.toggle(self.tree.identify_row(event.y)))
        self.tree.bind("<space>", lambda event: self.toggle(self.tree.focus()))
        self.bind("<Escape>", lambda event: self.destroy())
        show_dialog_below(self, anchor)
        self.grab_set()
        self.results = SimpleQueue()
        self.pending = None
        self.retry()

    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
        super().destroy()

    def switch_to(self, command):
        self.destroy()
        command()

    def poll(self):
        self.pending = None
        try:
            response = self.results.get_nowait()
        except Empty:
            self.pending = self.after(80, self.poll)
            return
        if isinstance(response, github_reader.GitHubReadError):
            self.message.configure(text=str(response))
            if str(response).startswith("Sign in to GitHub"):
                self.confirm.configure(text="Sign in to GitHub", state="normal",
                                       command=lambda: self.switch_to(self.sign_in))
            else:
                self.confirm.configure(text="Retry", state="normal", command=self.retry)
            return
        saved = {project.key for project in self.projects}
        self.names = [name for name in response if name.casefold() not in saved]
        if not self.names:
            self.message.configure(text="All repositories are already on this dashboard." if response
                                   else "GitHub returned no repositories for this account.")
            return
        for control in (self.select_all, self.clear_all, self.search):
            control.configure(state="normal")
        self.search.focus_set()
        width = max(self.font.measure("☑  " + name) for name in self.names) + 40
        self.tree.column("#0", minwidth=width)
        self.set_all(not self.projects)

    def retry(self):
        self.confirm.configure(text="Add selected", state="disabled", command=self.add)
        self.message.configure(text="Loading repositories from GitHub…")
        Thread(target=_load_repositories, args=(self.results,), daemon=True).start()
        self.poll()

    def set_all(self, checked):
        self.checked = set(self.names) if checked else set()
        self.filter_list()

    def filter_list(self, *_):
        self.tree.delete(*self.tree.get_children())
        query = self.query.get().strip().casefold()
        for name in self.names:
            if query in name.casefold():
                self.tree.insert("", "end", iid=name, text=self.row_text(name))
        items = self.tree.get_children()
        if items:
            self.tree.focus(items[0])
            if query:
                hint = "Checked repositories will be added even if hidden by search."
            elif self.projects:
                hint = "Tick the repositories you want to add. Existing projects are kept."
            else:
                hint = "Untick any repositories you want to leave out."
            self.message.configure(text=hint)
        else:
            self.message.configure(text="No matches. Search keeps your selections.")
        self.update_count()

    def row_text(self, name):
        return ("☑  " if name in self.checked else "☐  ") + name

    def toggle(self, name):
        if name:
            self.tree.focus_set()
            self.tree.focus(name)
            self.tree.selection_set(name)
            self.checked.symmetric_difference_update([name])
            self.tree.item(name, text=self.row_text(name))
            self.update_count()
        return "break"

    def update_count(self):
        self.count.configure(text=f"{len(self.checked)} of {len(self.names)} selected")
        self.confirm.configure(state="normal" if self.checked else "disabled")

    def add(self):
        projects = list(self.projects)
        labels = Counter(p.name.casefold() for p in projects)
        labels.update(name.split("/")[1].casefold() for name in self.checked)
        try:
            for name in self.names:
                if name in self.checked:
                    repo = name.split("/")[1]
                    label = name if labels[repo.casefold()] > 1 else repo
                    projects.append(Project.from_url(label, f"https://github.com/{name}"))
            self.save(projects)
        except (ValueError, OSError) as error:
            self.message.configure(text=str(error))
            return
        self.destroy()
