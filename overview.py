"""Small display helpers for the Windows project overview."""

import re
import tkinter as tk
from tkinter import font
from zlib import crc32


BACKGROUND = "#f5f7f6"
GREEN = "#193c32"
INK = "#172c29"
MUTED = "#586c67"
LINE = "#dfe7e3"
HOVER = "#eef6f2"
WARNING = "#94580d"
LOCAL_COLORS = {"Pending": "#245f9e", "In progress": "#6941a0"}
STATE_COLORS = {"active": "#167552", "waiting": "#94580d", "paused": "#616970", "done": "#335875"}
ASSISTANT_ICONS = {
    "codex": ("›_", "#386fa9"),
    "claude": ("✳", "#b65732"),
    "gemini": ("✦", "#535bc0"),
    "grok": ("◉", INK),
    "github copilot": ("◎", "#785bae"),
    "cursor": ("◩", INK),
    "chatgpt": ("✧", "#167552"),
}

PROJECT_COLORS = (
    ("#247962", "#e7f2ed"), ("#416cae", "#ebf0fa"), ("#97602c", "#f7efe6"),
    ("#785bae", "#f1ecf8"), ("#337c90", "#e7f1f3"), ("#9d5076", "#f7edf2"),
)


def rounded_box(canvas, width, height, radius, fill, border):
    canvas.create_polygon(
        radius, 0, width - radius, 0, width, 0, width, radius,
        width, height - radius, width, height, width - radius, height,
        radius, height, 0, height, 0, height - radius, 0, radius, 0, 0,
        smooth=True, splinesteps=15, fill=fill, outline=border, tags="shape",
    )


def project_tile(parent, project, size):
    # Keep the color stable when the display name changes or the app restarts.
    color, fill = PROJECT_COLORS[crc32(project.key.encode()) % len(PROJECT_COLORS)]
    tile = tk.Canvas(parent, width=size, height=size, bg="white", highlightthickness=0)
    rounded_box(tile, size - 1, size - 1, size // 3, fill, fill)
    tile.create_text(size / 2, size / 2, text=project.name[0].upper()[:1], fill=color,
                     font=("Segoe UI", -round(size * 0.47), "bold"))
    return tile


def preview(text: str, face: font.Font, width: int, lines: int) -> str:
    """Fit whole words into the available lines, preserving the original in details."""
    remaining = " ".join(text.split())
    result = []
    for line in range(lines):
        if face.measure(remaining) <= width:
            result.append(remaining)
            break
        last = line == lines - 1
        limit = width - face.measure("…") if last else width
        low, high = 1, len(remaining)
        while low < high:
            middle = (low + high + 1) // 2
            if face.measure(remaining[:middle]) <= limit:
                low = middle
            else:
                high = middle - 1
        end = remaining.rfind(" ", 0, low + 1)
        if end <= 0:
            end = low
        result.append(remaining[:end] + ("…" if last else ""))
        remaining = remaining[end:].lstrip()
    excerpt = "\n".join(result)
    if lines > 1 and excerpt.endswith("…"):
        endings = list(re.finditer(r"[.!?](?=\s)", excerpt))
        if endings:
            return excerpt[:endings[-1].end()]
    return excerpt


def local_cue(folder, face: font.Font, width: int, today) -> str:
    """Fit the local request label, shortening the recipient before losing the state or date."""
    if not folder.requests:
        title = folder.problems[0].title if len(folder.problems) == 1 else f"{len(folder.problems)} files need checking"
        options = [f"Local · {title}", title]
    else:
        days = [item.written_at.date() for item in folder.requests if item.written_at]
        older = min((day for day in days if day != today), default=None)
        date = older.strftime(" · %d %b" if older.year == today.year else " · %d %b %Y") if older else ""
        if len(folder.requests) == 1:
            name, state = folder.requests[0].recipient, folder.requests[0].state
            names = [name, *(name[:end].rstrip() + "…" for end in range(len(name) - 1, 2, -1))]
            options = [*(f"Local · {short} · {state}{date}" for short in names), f"{state}{date}"]
        else:
            count = len(folder.requests)
            options = [f"Local · {count} open handoffs{date}", f"Local · {count} open{date}", f"{count} open{date}"]
    return next((option for option in options if face.measure(option) <= width), preview(options[-1], face, width, 1))


def toolbar_button(parent, text, glyph, command, face, primary=False):
    """Use a native button for keyboard and focus behavior inside a rounded surround."""
    fill = GREEN if primary else "white"
    ink = "white" if primary else INK
    border = fill if primary else LINE
    box = tk.Canvas(parent, bg=BACKGROUND, highlightthickness=0)
    button = tk.Button(box, text=text, command=command, font=face, bg=fill, fg=ink,
                       activebackground=fill, activeforeground=ink, disabledforeground="#92a29c",
                       relief="flat", borderwidth=0, padx=0, pady=0, cursor="hand2")
    button.bind("<Return>", lambda event: button.invoke())
    box.bind("<Button-1>", lambda event: button.invoke())
    box.configure(cursor="hand2")
    box.create_window(0, 0, window=button, anchor="center", tags="control")

    def layout(event):
        unit = face.metrics("linespace")
        height = round(unit * 1.85)
        width = button.winfo_reqwidth() + round(unit * 2.45)
        box.configure(width=width, height=height)
        box.delete("shape")
        rounded_box(box, width - 1, height - 1, round(unit * .47), fill, border)
        box.create_text(unit, height / 2, text=glyph, fill=ink, tags="shape",
                        font=("Segoe MDL2 Assets", -round(unit * .73)))
        box.coords("control", (width + unit) / 2, height / 2)

    button.bind("<Configure>", layout)
    layout(None)
    return box, button
