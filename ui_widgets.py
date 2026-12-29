"""Small Tk widgets shared by the ticket desk and its dialogs."""

import sys
import tkinter as tk
from functools import lru_cache
from tkinter import font, ttk
from typing import ClassVar

NAVY = "#142844"
INK = "#172D49"
MUTED = "#506581"
BORDER = "#DAE2ED"
BG = "#F2F5FA"
BLUE = "#1755D8"
LIGHT = "#EAF1FF"
WHITE = "#FFFFFF"
RED = "#B33222"
GREEN = "#087558"
SCALE = 1.0


def create_root():
    global SCALE
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    SCALE = max(1, root.winfo_fpixels("1i") / 96)
    # Ensure layout fits the available screen, including small projectors.
    SCALE = min(SCALE, root.winfo_screenwidth() / 908, root.winfo_screenheight() / 656)
    root.option_add("*Font", face(15))
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        "Vertical.TScrollbar",
        arrowsize=px(12),
        background="#BECDDF",
        troughcolor=WHITE,
        bordercolor=WHITE,
        arrowcolor=MUTED,
    )
    return root


def px(n):
    return round(n * SCALE)


def logical(n):
    return n / SCALE


@lru_cache(maxsize=60)
def face(size=15, bold=False):
    return ("Segoe UI", -px(size), "bold" if bold else "normal")


@lru_cache(maxsize=60)
def metrics(size, bold=False):
    return font.Font(font=face(size, bold))


def shorten(text, width, size=15, bold=False):
    text = " ".join(text.split())
    measure = metrics(size, bold).measure
    if measure(text) <= px(width):
        return text
    low, high = 0, len(text)
    while low < high:
        m = (low + high + 1) // 2
        if measure(text[:m] + "…") <= px(width):
            low = m
        else:
            high = m - 1
    return text[:low] + "…"


class Canvas(tk.Canvas):
    """Draw in device-independent units and measure text with the actual Tk font."""

    def __init__(self, parent, bg=WHITE, height=1, **kw):
        super().__init__(
            parent, bg=bg, borderwidth=0, highlightthickness=0, width=1, height=px(height), **kw
        )

    @property
    def w(self):
        return logical(self.winfo_width())

    @property
    def h(self):
        return logical(self.winfo_height())

    def line(self, *points, color=BORDER, width=1):
        self.create_line(
            *[px(p) for p in points],
            fill=color,
            width=max(1, px(width)),
            capstyle="round",
            joinstyle="round",
        )

    def disk(self, x, y, r, color, outline="", width=1):
        self.create_oval(
            px(x - r), px(y - r), px(x + r), px(y + r), fill=color, outline=outline, width=px(width)
        )

    def rect(self, x, y, w, h, color, radius=0, border=""):
        if not radius:
            return self.create_rectangle(
                px(x), px(y), px(x + w), px(y + h), fill=color, outline=border
            )
        r = min(radius, h / 2, w / 2)
        pts = (
            x + r,
            y,
            x + w - r,
            y,
            x + w,
            y,
            x + w,
            y + r,
            x + w,
            y + h - r,
            x + w,
            y + h,
            x + w - r,
            y + h,
            x + r,
            y + h,
            x,
            y + h,
            x,
            y + h - r,
            x,
            y + r,
            x,
            y,
        )
        return self.create_polygon(
            *[px(p) for p in pts], fill=color, outline=border, smooth=True, splinesteps=16
        )

    def label(self, x, y, text, size=15, color=INK, bold=False, anchor="w", wrap=None):
        item = self.create_text(
            px(x),
            px(y),
            text=text,
            fill=color,
            anchor=anchor,
            font=face(size, bold),
            width=px(wrap) if wrap else 0,
        )
        return logical(self.bbox(item)[3])

    def icon(self, name, x, y, color=INK, size=20):
        # Paths use a 24 x 24 view box centered at x, y.
        k = size / 24

        def pos(a, b):
            return x + (a - 12) * k, y + (b - 12) * k

        def stroke(*args):
            coords = [c for a, b in zip(args[::2], args[1::2]) for c in pos(a, b)]
            self.line(*coords, color=color, width=max(1.4, 2 * k))

        def circle(a, b, r, solid=False):
            self.disk(*pos(a, b), r * k, color if solid else "", color, max(1.3, 1.8 * k))

        if name == "plus":
            stroke(12, 4, 12, 20)
            stroke(4, 12, 20, 12)
        elif name == "search":
            circle(10, 10, 7)
            stroke(15, 15, 21, 21)
        elif name == "building":
            stroke(2, 21, 22, 21)
            stroke(4, 21, 4, 4, 14, 4, 14, 21)
            stroke(14, 10, 20, 10, 20, 21)
            for a in (7, 11):
                for b in (8, 12, 16):
                    stroke(a, b, a, b + 0.2)
        elif name == "pin":
            circle(12, 10, 2.4)
            stroke(12, 22, 6, 15, 4, 10, 5, 6, 8, 3, 12, 2, 16, 3, 19, 6, 20, 10, 18, 15, 12, 22)
        elif name == "user":
            circle(12, 7.5, 4)
            stroke(4, 21, 4, 19, 5, 17, 8, 15, 16, 15, 19, 17, 20, 19, 20, 21)
        elif name == "refresh":
            stroke(3, 4, 3, 10, 9, 10)
            stroke(3, 10, 5, 6, 9, 3, 14, 3, 18, 5, 21, 9, 21, 14, 19, 18, 15, 21, 9, 21, 5, 18)
        elif name == "alert":
            stroke(12, 3, 2, 21, 22, 21, 12, 3)
            stroke(12, 10, 12, 14)
            circle(12, 17.5, 0.55, True)
        elif name == "normal":
            stroke(4, 8, 20, 8)
            stroke(4, 15, 20, 15)
        elif name == "queue":
            for b in (6, 12, 18):
                stroke(3, b, 4, b)
                stroke(9, b, 21, b)
        elif name == "play":
            stroke(6, 3, 20, 12, 6, 21, 6, 3)
        elif name == "check":
            stroke(4, 12, 10, 18, 21, 6)
        elif name == "arrow":
            stroke(3, 12, 21, 12)
            stroke(14, 5, 21, 12, 14, 19)
        elif name == "next":
            stroke(9, 6, 15, 12, 9, 18)
        elif name == "edit":
            stroke(4, 20, 9, 19, 21, 7, 17, 3, 5, 15, 4, 20)
            stroke(14, 6, 18, 10)
        elif name == "close":
            stroke(6, 6, 18, 18)
            stroke(18, 6, 6, 18)


class Button(Canvas):
    """Focusable button. The label and glyph use the same contrast in every state."""

    COLORS: ClassVar[dict] = {
        "blue": (BLUE, "#1046B7", WHITE, ""),
        "white": (WHITE, LIGHT, INK, "#B5C4D8"),
        "dark": ("#243F60", "#355477", WHITE, "#607691"),
    }

    def __init__(self, parent, text, command, icon="", kind="blue", height=44, width=0):
        super().__init__(parent, bg=parent.cget("bg"), height=height, takefocus=1, cursor="hand2")
        self.text, self.icon_name, self.kind, self.command = text, icon, kind, command
        self.hot = False
        self.configure(
            width=px(width) if width else metrics(15, True).measure(text) + px(60 if icon else 36)
        )
        self.bind("<Button-1>", self.press)
        self.bind("<ButtonRelease-1>", self.release)
        self.pressed = False
        for seq in ("<space>", "<Return>"):
            self.bind(seq, self.invoke)
        for seq in ("<Configure>", "<Enter>", "<Leave>", "<FocusIn>", "<FocusOut>"):
            self.bind(seq, self.redraw)

    def press(self, _):
        self.pressed = True
        self.focus_set()

    def release(self, e):
        if self.pressed and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.invoke()
        self.pressed = False

    def invoke(self, _=None):
        self.command()
        return "break"

    def redraw(self, e=None):
        if e and e.type in (tk.EventType.Enter, tk.EventType.Leave):
            self.hot = e.type == tk.EventType.Enter
        self.delete("all")
        bg, hover, fg, edge = self.COLORS[self.kind]
        w, h = self.w, self.h
        if w < 8:
            return
        self.rect(1, 1, w - 2, h - 2, hover if self.hot else bg, 9, edge)
        if self.focus_get() == self:
            self.rect(4, 4, w - 8, h - 8, "", 6, fg)
        offset = 14 if self.icon_name else 0
        if offset:
            self.icon(
                self.icon_name,
                w / 2 - logical(metrics(15, True).measure(self.text)) / 2 - 5,
                h / 2,
                fg,
                19,
            )
        self.label(w / 2 + offset, h / 2, self.text, 15, fg, True, "center")


class Scroller(tk.Frame):
    """Only the content scrolls. Parent actions stay outside the viewport."""

    def __init__(self, parent, draw):
        super().__init__(parent, bg=WHITE, width=1, height=1)
        self.canvas = Canvas(self, takefocus=1)
        self.canvas.pack(fill="both", expand=True, side="left")
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set, yscrollincrement=1)
        self.draw = draw
        self.canvas.bind("<Configure>", self.refresh)
        self.canvas.bind("<MouseWheel>", lambda e: self.shift(-int(e.delta / 120) * px(49)))
        for key, delta in [("Up", -40), ("Down", 40), ("Prior", -180), ("Next", 180)]:
            self.canvas.bind("<" + key + ">", lambda e, d=delta: self.shift(px(d)))

    def shift(self, amount):
        self.canvas.yview_scroll(amount, "units")

    def refresh(self, event=None, reset=False):
        c = self.canvas
        if c.w < 50 or c.h < 10:
            return
        c.delete("all")
        height = px(self.draw(c))
        c.configure(scrollregion=(0, 0, c.winfo_width(), max(height, c.winfo_height())))
        if reset:
            c.yview_moveto(0)
        if height > c.winfo_height() and not self.scroll.winfo_manager():
            self.scroll.pack(side="right", fill="y")
        elif height <= c.winfo_height() and self.scroll.winfo_manager():
            self.scroll.pack_forget()
