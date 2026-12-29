"""Диспетчерская. Запуск через START.cmd или python desktop.py."""

import sqlite3
import tkinter as tk
from contextlib import closing
from tkinter import messagebox
from uuid import uuid4

from tickets import NEXT, ROOT, assign_next, connect, register, script, transition
from ui_widgets import (
    BG,
    BLUE,
    BORDER,
    GREEN,
    INK,
    LIGHT,
    MUTED,
    NAVY,
    RED,
    WHITE,
    Button,
    Canvas,
    Scroller,
    create_root,
    face,
    logical,
    metrics,
    px,
    shorten,
)

STATES = {
    "NEW": ("Новая", "#194FB9", "#E3EEFF"),
    "ASSIGNED": ("Назначена", "#6E3BA2", "#F0E7FE"),
    "IN_PROGRESS": ("В работе", "#8A4D09", "#FFF1CF"),
    "RESOLVED": ("Выполнена", "#006859", "#D7F6EE"),
    "CLOSED": ("Закрыта", "#41546F", "#E7EDF5"),
}
STEPS = {
    "NEW": "Регистрация",
    "ASSIGNED": "Назначение",
    "IN_PROGRESS": "Начало работ",
    "RESOLVED": "Результат работ",
    "CLOSED": "Закрытие",
}
ROLE = {"dispatcher": "Диспетчер", "engineer": "Инженер"}
ACTIONS = {
    "NEW": ("Назначить исполнителя", "user"),
    "ASSIGNED": ("Начать работу", "play"),
    "IN_PROGRESS": ("Записать результат", "edit"),
    "RESOLVED": ("Закрыть заявку", "check"),
}
FILTERS = ("Все", "Открытые", "Аварийные", "Закрытые")


def eligible(row, mode):
    return (
        mode == 0
        or mode == 1
        and row["status"] != "CLOSED"
        or mode == 2
        and row["urgency"] == "EMERGENCY"
        or mode == 3
        and row["status"] == "CLOSED"
    )


def badge(c, status, x, y):
    label, color, fill = STATES[status]
    width = logical(metrics(13, True).measure(label)) + 23
    c.rect(x, y - 13, width, 26, fill, 13)
    c.label(x + width / 2, y, label, 13, color, True, "center")


def priority(c, urgent, x, y):
    color = RED if urgent else MUTED
    c.icon("alert" if urgent else "normal", x + 9, y, color, 18)
    c.label(x + 25, y, "Аварийный" if urgent else "Обычный", 14, color, True)


def caption(parent, text, size=15, color=INK, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        font=face(size, bold),
        bg=parent["bg"],
        fg=color,
        justify="left",
        anchor="w",
        bd=0,
        padx=0,
        pady=0,
        **kw,
    )


def form(root, title, prompt, fields, submit, priority_choice=False):
    """Collect and validate a ticket, assignment or repair in a single dialog."""
    pop = tk.Toplevel(root, bg=WHITE)
    pop.withdraw()
    pop.title(title)
    pop.resizable(False, False)
    pop.transient(root)
    body = tk.Frame(pop, bg=WHITE, padx=px(26), pady=px(24))
    body.pack(fill="both", expand=True)
    caption(body, title, 23, INK, True).pack(fill="x")
    caption(body, prompt, 15, MUTED, wraplength=px(420)).pack(fill="x", pady=(px(7), px(6)))
    edits = []
    for label, initial in fields:
        caption(body, label, 14, INK, True).pack(fill="x", pady=(px(13), px(6)))
        edge = tk.Frame(body, bg="#B7C7DA", padx=1, pady=1)
        edge.pack(fill="x")
        inner = tk.Frame(edge, bg=WHITE, padx=px(11), pady=px(9))
        inner.pack(fill="x")
        entry = tk.Entry(
            inner,
            font=face(16),
            bg=WHITE,
            fg=INK,
            insertbackground=INK,
            bd=0,
            highlightthickness=0,
            width=35,
            selectbackground=BLUE,
        )
        entry.pack(fill="x")
        entry.insert(0, initial)
        entry.bind("<FocusIn>", lambda e, box=edge: box.config(bg=BLUE))
        entry.bind("<FocusOut>", lambda e, box=edge: box.config(bg="#B7C7DA"))
        edits.append(entry)
    urgent = tk.BooleanVar(pop)
    if priority_choice:
        tk.Checkbutton(
            body,
            text="Аварийная заявка",
            variable=urgent,
            fg=RED,
            bg=WHITE,
            activebackground=WHITE,
            selectcolor=WHITE,
            activeforeground=RED,
            cursor="hand2",
            font=face(15, True),
            padx=px(7),
        ).pack(anchor="w", pady=(px(15), 0))
    reason = caption(body, "", 14, RED, wraplength=px(410))
    reason.pack(fill="x", pady=px(5))
    answer = []

    def accept(_=None):
        values = [entry.get().strip() for entry in edits]
        for j, value in enumerate(values):
            if not value:
                reason.config(text=f"Заполните поле «{fields[j][0]}».")
                edits[j].focus_set()
                return
        answer.extend(values)
        if priority_choice:
            answer.append("EMERGENCY" if urgent.get() else "NORMAL")
        pop.destroy()

    controls = tk.Frame(body, bg=WHITE)
    controls.pack(fill="x")
    Button(controls, submit, accept).pack(side="right")
    Button(controls, "Отмена", pop.destroy, kind="white").pack(side="right", padx=px(10))
    pop.bind("<Escape>", lambda e: pop.destroy())
    pop.bind("<Return>", accept)
    pop.update_idletasks()
    w = max(px(478), pop.winfo_reqwidth())
    h = pop.winfo_reqheight()
    x = root.winfo_rootx() + (root.winfo_width() - w) // 2
    y = root.winfo_rooty() + (root.winfo_height() - h) // 2
    pop.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
    pop.deiconify()
    pop.grab_set()
    edits[0].select_range(0, "end")
    edits[0].focus_set()
    root.wait_window(pop)
    return answer


class Desk:
    def __init__(self, root, db, folder=ROOT):
        self.root, self.db, self.folder = root, db, folder
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ticket'").fetchone():
            script(db, "schema.sql")
            script(db, "seed.sql")
        self.rows, self.visible, self.waiting, self.events = {}, [], [], []
        self.selected = None
        self.mode = 0
        self.hover = None
        self.queue_boxes = []
        self.search = tk.StringVar()
        root.title("Диспетчерская  •  Заявки жильцов")
        root.configure(bg=BG)
        root.minsize(px(860), px(512))
        w = min(px(1230), root.winfo_screenwidth() - px(46))
        h = min(px(788), root.winfo_screenheight() - px(106))
        root.geometry(
            f"{w}x{h}+{max(0, (root.winfo_screenwidth() - w) // 2)}+"
            f"{max(0, (root.winfo_screenheight() - h) // 2 - px(24))}"
        )
        self.topbar()
        self.workspace()
        self.search.trace_add("write", self.filter_rows)
        root.bind("<Control-f>", self.focus_search)
        root.bind("<Control-n>", lambda e: self.add())
        root.bind("<F5>", lambda e: self.reload(self.selected))
        root.bind("<Escape>", self.clear_search)
        self.reload()

    def topbar(self):
        top = tk.Frame(self.root, bg=NAVY, padx=px(24), pady=px(12))
        top.pack(fill="x")
        logo = Canvas(top, NAVY, 40)
        logo.config(width=px(42))
        logo.pack(side="left")
        logo.rect(1, 1, 38, 38, "#326EEB", 10)
        logo.icon("building", 20, 20, WHITE, 26)
        caption(top, "Диспетчерская", 21, WHITE, True).pack(side="left", padx=(px(10), px(20)))
        site = Canvas(top, NAVY, 34)
        site.pack(side="left", fill="x", expand=True)
        site.line(1, 5, 1, 29, color="#4B617D")
        site.icon("pin", 29, 17, "#BDCEE6", 19)
        site.label(47, 17, "ул. Садовая, 12", 15, "#E6EEFA")
        Button(top, "Новый показ", self.repeat, "refresh", "dark", 38).pack(side="right")
        caption(top, "Учебная база", 14, "#DBE6F7").pack(side="right", padx=(px(4), px(20)))
        dot = Canvas(top, NAVY, 20)
        dot.config(width=px(16))
        dot.pack(side="right")
        dot.disk(8, 10, 4, "#50D5AB")

        tools = tk.Frame(self.root, bg=BG, padx=px(24), pady=px(18))
        tools.pack(fill="x")
        caption(tools, "Заявки жильцов", 28, INK, True).pack(side="left")
        self.new_button = Button(tools, "Новая заявка", self.add, "plus", height=46)
        self.new_button.pack(side="right")
        searchbox = tk.Frame(tools, bg=BG, width=px(312), height=px(46))
        searchbox.pack(side="right", padx=px(13))
        shell = self.search_shell = Canvas(searchbox, BG, 46)
        shell.place(relwidth=1, relheight=1)
        shell.bind("<Configure>", self.search_style)
        self.entry = tk.Entry(
            searchbox,
            textvariable=self.search,
            font=face(15),
            fg=INK,
            bg=WHITE,
            bd=0,
            highlightthickness=0,
            insertbackground=INK,
        )
        self.entry.place(x=px(42), rely=0.5, anchor="w", width=px(227), height=px(33))
        self.entry.bind("<FocusIn>", self.search_style)
        self.entry.bind("<FocusOut>", self.search_style)
        self.entry.bind("<Down>", lambda e: self.table.canvas.focus_set())
        self.hint = tk.Label(
            searchbox,
            text="Номер, заявка или исполнитель",
            bg=WHITE,
            fg=MUTED,
            font=face(14),
            cursor="xterm",
            bd=0,
        )
        self.hint.bind("<Button-1>", self.focus_search)
        shell.bind(
            "<Button-1>",
            lambda e: self.clear_search() if logical(e.x) > 270 else self.focus_search(),
        )

    def focus_search(self, _=None):
        self.entry.focus_set()
        self.entry.selection_range(0, "end")
        return "break"

    def clear_search(self, _=None):
        self.search.set("")
        self.table.canvas.focus_set()

    def search_style(self, _=None):
        c = self.search_shell
        focused = self.root.focus_get() == self.entry
        c.delete("all")
        c.rect(1, 1, 310, 44, WHITE, 10, BLUE if focused else "#C7D3E4")
        c.icon("search", 22, 23, MUTED, 20)
        if self.search.get():
            c.icon("close", 291, 23, MUTED, 18)
        if focused or self.search.get():
            self.hint.place_forget()
        else:
            self.hint.place(x=px(42), rely=0.5, anchor="w")

    def workspace(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=px(24), pady=(0, px(22)))
        outer.grid_propagate(False)
        outer.columnconfigure(0, weight=64, minsize=px(456))
        outer.columnconfigure(1, weight=36, minsize=px(330))
        outer.rowconfigure(0, weight=1)
        self.left = tk.Frame(
            outer, bg=WHITE, highlightbackground=BORDER, highlightcolor=BORDER, highlightthickness=1
        )
        self.left.grid(row=0, column=0, sticky="nsew", padx=(0, px(16)))
        self.left.grid_propagate(False)
        self.left.columnconfigure(0, weight=1)
        self.left.rowconfigure(2, weight=1)
        tabs = tk.Frame(self.left, bg=WHITE, padx=px(8))
        tabs.grid(row=0, column=0, sticky="ew")
        self.filters = []
        for j, name in enumerate(FILTERS):
            f = tk.Frame(tabs, bg=WHITE)
            f.pack(side="left", expand=True, fill="x")
            btn = tk.Button(
                f,
                text=name,
                font=face(14, True),
                fg=MUTED,
                bg=WHITE,
                activebackground=LIGHT,
                activeforeground=BLUE,
                relief="flat",
                bd=0,
                padx=0,
                pady=px(13),
                cursor="hand2",
                command=lambda i=j: self.switch(i),
            )
            btn.pack(fill="x")
            btn.bind("<Return>", lambda e, b=btn: b.invoke())
            rule = tk.Frame(f, height=px(3), bg=WHITE)
            rule.pack(fill="x")
            self.filters.append((btn, rule))
        self.columns = Canvas(self.left, "#F5F8FC", 39)
        self.columns.grid(row=1, column=0, sticky="ew")
        self.columns.bind("<Configure>", self.draw_columns)
        self.table = Scroller(self.left, self.draw_table)
        self.table.grid(row=2, column=0, sticky="nsew")
        c = self.table.canvas
        c.bind("<Button-1>", self.click_row)
        c.bind("<Motion>", self.hover_row)
        c.bind("<Leave>", self.hover_row)
        c.bind("<Up>", lambda e: self.move(-1))
        c.bind("<Down>", lambda e: self.move(1))
        c.bind("<Home>", lambda e: self.move(-len(self.visible)))
        c.bind("<End>", lambda e: self.move(len(self.visible)))
        c.bind("<Return>", lambda e: self.action.focus_set())
        self.queue = Canvas(self.left, WHITE, 110)
        self.queue.grid(row=3, column=0, sticky="ew")
        self.queue.bind("<Configure>", self.draw_queue)
        self.queue.bind("<Button-1>", self.open_waiting)
        self.queue.bind(
            "<Motion>", lambda e: self.queue.config(cursor="hand2" if self.at_queue(e) else "")
        )

        self.right = tk.Frame(
            outer, bg=WHITE, highlightbackground=BORDER, highlightcolor=BORDER, highlightthickness=1
        )
        self.right.grid(row=0, column=1, sticky="nsew")
        self.right.grid_propagate(False)
        self.right.columnconfigure(0, weight=1)
        self.right.rowconfigure(0, weight=1)
        self.detail = Scroller(self.right, self.draw_detail)
        self.detail.grid(row=0, column=0, sticky="nsew")
        self.foot = tk.Frame(self.right, bg=WHITE)
        self.foot.grid(row=1, column=0, sticky="ew")
        tk.Frame(self.foot, height=1, bg=BORDER).pack(fill="x")
        self.context = caption(self.foot, "", 14, MUTED, wraplength=px(270))
        self.action = Button(self.foot, "Назначить исполнителя", self.act, "user", height=49)
        self.action.pack(fill="x", padx=px(18), pady=px(16))
        outer.bind("<Configure>", self.resize)

    def resize(self, e):
        # Give the table the extra space, keeping the detail pane readable.
        width = logical(e.width)
        detail = max(340, min(470, round((width - 16) * 0.365)))
        e.widget.columnconfigure(1, minsize=px(detail), weight=0)
        self.context.configure(wraplength=px(detail - 46))
        small = logical(e.height) < 470
        self.queue.config(height=px(78 if small else 110))
        self.root.after_idle(self.ensure_visible)

    def reload(self, preferred=None, reveal=False):
        items = self.db.execute("SELECT * FROM ticket WHERE building_id=1 ORDER BY id").fetchall()
        self.rows = {r["id"]: r for r in items}
        self.waiting = [
            r[0]
            for r in self.db.execute("""
            SELECT id FROM ticket WHERE building_id=1 AND status='NEW'
            ORDER BY (urgency='EMERGENCY') DESC, id""")
        ]
        if not preferred:
            preferred = next(
                (r["id"] for r in items if r["status"] in ("IN_PROGRESS", "ASSIGNED", "RESOLVED")),
                None,
            )
        self.selected = preferred or (self.waiting[0] if self.waiting else None)
        if reveal and self.selected in self.rows and not self.matches(self.rows[self.selected]):
            self.mode = 0
            self.search.set("")
        self.filter_rows()
        self.root.after_idle(self.ensure_visible)

    def matches(self, r):
        term = self.search.get().strip().casefold().lstrip("№#").strip()
        target = " ".join(str(r[k] or "") for k in ("id", "description", "location", "assignee"))
        return eligible(r, self.mode) and term in target.casefold()

    def switch(self, i):
        self.mode = i
        self.filter_rows()
        self.ensure_visible()

    def filter_rows(self, *_):
        self.search_style()
        for i, (b, rule) in enumerate(self.filters):
            count = sum(eligible(r, i) for r in self.rows.values())
            b.configure(text=f"{FILTERS[i]}  {count}", fg=BLUE if i == self.mode else MUTED)
            rule.config(bg=BLUE if i == self.mode else WHITE)
        self.visible = [n for n, r in self.rows.items() if self.matches(r)]
        self.hover = None
        self.table.canvas.yview_moveto(0)
        self.choose(
            self.selected
            if self.selected in self.visible
            else self.visible[0]
            if self.visible
            else None
        )

    def choose(self, n):
        self.selected = n
        self.events = (
            self.db.execute(
                """
            SELECT status, actor, strftime('%d.%m  %H:%M',created_at,'localtime') stamp
            FROM ticket_event WHERE ticket_id=? ORDER BY id""",
                (n,),
            ).fetchall()
            if n
            else []
        )
        self.table.refresh()
        self.detail.refresh(reset=True)
        self.draw_queue()
        self.update_action()

    def ensure_visible(self):
        if self.selected not in self.visible:
            return
        c = self.table.canvas
        y = self.visible.index(self.selected) * self.row_height
        top = logical(c.canvasy(0))
        if y < top:
            self.table.shift(px(y - top))
        elif y + self.row_height > top + c.h:
            self.table.shift(px(y + self.row_height - top - c.h))

    def move(self, delta):
        if self.visible:
            i = self.visible.index(self.selected)
            self.choose(self.visible[min(len(self.visible) - 1, max(0, i + delta))])
            self.ensure_visible()
        return "break"

    @property
    def row_height(self):
        return min(88, max(54, int(self.table.canvas.h / 3)))

    def row_at(self, e):
        if e.type == tk.EventType.Leave:
            return None
        j = int(logical(self.table.canvas.canvasy(e.y)) // self.row_height)
        return self.visible[j] if 0 <= j < len(self.visible) else None

    def click_row(self, e):
        self.table.canvas.focus_set()
        n = self.row_at(e)
        if n:
            self.choose(n)

    def hover_row(self, e):
        n = self.row_at(e)
        if self.hover != n:
            self.hover = n
            self.table.canvas.config(cursor="hand2" if n else "")
            self.table.refresh()

    def offsets(self):
        w = self.columns.w
        return (16, 60, w - 306, w - 152) if w >= 600 else (11, 49, w - 262, w - 129)

    def draw_columns(self, _=None):
        c = self.columns
        c.delete("all")
        c.line(0, 0, c.w, 0)
        c.line(0, c.h - 1, c.w, c.h - 1)
        for x, label in zip(self.offsets(), ("№", "Обращение", "Приоритет", "Статус")):
            c.label(x, 19, label, 13, MUTED, True)
        self.table.refresh()

    def draw_table(self, c):
        if not self.visible:
            c.label(c.w / 2, c.h / 2 - 13, "Заявок не найдено", 18, INK, True, "center")
            c.label(
                c.w / 2,
                c.h / 2 + 17,
                "Измените запрос или выберите другой фильтр.",
                14,
                MUTED,
                False,
                "center",
            )
            return 0
        a, b, d, f = self.offsets()
        h = self.row_height
        for j, n in enumerate(self.visible):
            r = self.rows[n]
            top, y = j * h, j * h + h / 2
            active = n == self.selected
            if active or n == self.hover:
                c.rect(0, top, c.w, h, LIGHT if active else "#F6F9FE")
            if active:
                c.rect(0, top, 4, h, BLUE)
            c.line(0, top + h - 1, c.w, top + h - 1, color="#E6EBF3")
            c.label(a, y, str(n), 14, BLUE if active else MUTED, True)
            c.label(b, y - 12, shorten(r["description"], d - b - 13, 16, True), 16, INK, True)
            c.label(
                b,
                y + 13,
                shorten(r["location"] or "Без уточнения места", d - b - 13, 14),
                14,
                MUTED,
            )
            priority(c, r["urgency"] == "EMERGENCY", d, y)
            badge(c, r["status"], f, y)
            if c.w >= 590:
                c.icon("next", c.w - 18, y, BLUE if active else "#788DA6", 17)
        return len(self.visible) * h

    def draw_queue(self, _=None):
        c = self.queue
        c.delete("all")
        self.queue_boxes = []
        c.line(0, 0, c.w, 0)
        small = c.h < 95
        y = 18 if small else 29
        c.icon("queue", 27, y, BLUE, 20)
        c.label(46, y, "Очередь назначения", 15, INK, True)
        if c.w > 519:
            c.label(c.w - 18, y, "Аварийные идут первыми", 13, MUTED, False, "e")
        if not self.waiting:
            c.label(19, y + 36, "Все заявки уже распределены", 15, GREEN, True)
            return
        x = 18
        y += 34 if small else 43
        for i, n in enumerate(self.waiting):
            width = max(67, logical(metrics(14, True).measure(f"№ {n}")) + 39)
            if x + width + 40 > c.w:
                c.label(x, y, "+" + str(len(self.waiting) - i), 14, MUTED, True)
                break
            c.rect(x, y - 16, width, 32, INK if i == 0 else "#EFF3F9", 8)
            urgent = self.rows[n]["urgency"] == "EMERGENCY"
            c.disk(x + 15, y, 4, ("#FF967C" if i == 0 else RED) if urgent else "#81A7E6")
            c.label(x + 27, y, f"№ {n}", 14, WHITE if i == 0 else INK, True)
            self.queue_boxes.append((x, y, width, n))
            x += width + 27
            if i + 1 < len(self.waiting):
                c.icon("arrow", x - 14, y, MUTED, 15)

    def at_queue(self, e):
        return next(
            (
                n
                for x, y, w, n in self.queue_boxes
                if x <= logical(e.x) <= x + w and abs(logical(e.y) - y) <= 17
            ),
            None,
        )

    def open_waiting(self, e):
        n = self.at_queue(e)
        if n:
            self.reload(n, True)

    def draw_detail(self, c):
        if not self.selected:
            c.label(c.w / 2, c.h / 2, "Выберите заявку из списка", 16, MUTED, False, "center")
            return 0
        n = self.selected
        r = self.rows[n]
        pad = 22
        end = c.w - pad
        width = end - pad
        c.label(pad, 31, f"Заявка № {n}", 15, BLUE, True)
        badge(c, r["status"], end - 104, 31)
        y = c.label(pad, 59, r["description"], 22, INK, True, "nw", width) + 13
        c.icon("pin", pad + 8, y + 10, MUTED, 18)
        y = (
            c.label(
                pad + 26, y, r["location"] or "Место не указано", 15, MUTED, False, "nw", width - 26
            )
            + 18
        )
        c.line(pad, y, end, y)
        c.label(pad, y + 25, "Приоритет", 15, MUTED)
        priority(c, r["urgency"] == "EMERGENCY", pad + 133, y + 25)
        c.label(pad, y + 60, "Исполнитель", 15, MUTED)
        y = (
            c.label(
                pad + 133, y + 49, r["assignee"] or "Не назначен", 15, INK, True, "nw", width - 133
            )
            + 18
        )
        if r["repair_result"]:
            c.label(pad, y + 9, "Результат работы", 14, GREEN, True)
            y = c.label(pad, y + 26, r["repair_result"], 16, INK, False, "nw", width) + 19
        c.line(pad, y, end, y)
        c.label(pad, y + 30, "История заявки", 17, INK, True)
        y += 69
        for j, event in enumerate(self.events):
            current = j == len(self.events) - 1
            color = GREEN if event["status"] == "CLOSED" else BLUE
            actor = ROLE.get(event["actor"], event["actor"])
            c.label(pad + 28, y, STEPS[event["status"]], 14, INK, True)
            c.label(end, y, event["stamp"] or "", 13, MUTED, False, "e")
            compact = (
                len(self.events) >= 4
                and c.h < 630
                and metrics(13, False).measure(actor) <= px(width - 255)
            )
            if compact:
                c.label(pad + 148, y, actor, 13, MUTED)
                next_y = y + 36
            else:
                bottom = c.label(pad + 28, y + 12, actor, 13, MUTED, False, "nw", width - 30)
                next_y = max(y + 56, bottom + 23)
            if not current:
                c.line(pad + 8, y, pad + 8, next_y, color="#BFCCDE", width=2)
            c.disk(pad + 8, y, 8, color)
            c.icon("check", pad + 8, y, WHITE, 11)
            y = next_y
        return y - 11

    def update_action(self):
        n = self.selected
        self.context.pack_forget()
        self.action.pack_forget()
        help_text = ""
        self.action.kind = "blue"
        if not n:
            text, icon = "Показать все заявки", "queue"
        else:
            status = self.rows[n]["status"]
            if status == "CLOSED":
                help_text = "Работа завершена. Заявка закрыта."
                if not self.waiting:
                    self.context.configure(text=help_text, fg=GREEN)
                    self.context.pack(padx=px(18), pady=px(19))
                    return
                text, icon = f"Перейти к заявке № {self.waiting[0]}", "arrow"
                self.action.kind = "white"
            elif status == "NEW" and n != self.waiting[0]:
                first = self.waiting[0]
                text, icon = f"Перейти к заявке № {first}", "arrow"
                help_text = f"Заявка № {n} занимает место {self.waiting.index(n) + 1} в очереди."
            else:
                text, icon = ACTIONS[status]
        if help_text:
            self.context.configure(
                text=help_text, fg=GREEN if self.rows[n]["status"] == "CLOSED" else MUTED
            )
            self.context.pack(anchor="w", padx=px(18), pady=(px(12), 0))
        self.action.text, self.action.icon_name = text, icon
        self.action.pack(fill="x", padx=px(18), pady=px(14))
        self.action.redraw()

    def save(self, command):
        try:
            n = command()
        except (sqlite3.Error, ValueError, OSError) as exc:
            self.db.rollback()
            self.reload(self.selected)
            messagebox.showerror(
                "Не удалось сохранить",
                f"Проверьте состояние заявки и повторите действие.\n\n{exc}",
                parent=self.root,
            )
            return
        self.reload(n, True)

    def add(self):
        data = form(
            self.root,
            "Новая заявка",
            "ул. Садовая, 12",
            [("Что произошло?", ""), ("Место неисправности", "")],
            "Создать заявку",
            True,
        )
        if data:
            text, place, urgency = data
            self.save(lambda: register(self.db, urgency, text, place))

    def assign(self, n):
        data = form(
            self.root,
            f"Назначить заявку № {n}",
            shorten(self.rows[n]["description"], 392, 15),
            [("Исполнитель", "worker-07")],
            "Назначить",
        )
        if not data:
            return

        def commit():
            # Check under a write lock so a concurrent change cannot assign a different ticket.
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                first = self.db.execute("""SELECT id FROM ticket WHERE building_id=1
                    AND status='NEW' ORDER BY (urgency='EMERGENCY') DESC,id LIMIT 1""").fetchone()
                if not first or first[0] != n:
                    raise ValueError("Очередь изменилась. Выберите первую заявку.")
                return assign_next(self.db, data[0])

        self.save(commit)

    def act(self):
        n = self.selected
        if not n:
            self.mode = 0
            self.search.set("")
            self.ensure_visible()
            return
        r = self.rows[n]
        status = r["status"]
        if status in ("NEW", "CLOSED"):
            if not self.waiting:
                return
            if n != self.waiting[0]:
                self.reload(self.waiting[0], True)
            else:
                self.assign(n)
            return
        result = None
        if status == "IN_PROGRESS":
            values = form(
                self.root,
                "Результат работы",
                f"Заявка № {n}",
                [("Что сделано?", "")],
                "Сохранить результат",
            )
            if not values:
                return
            result = values[0]
        if status == "RESOLVED" and not messagebox.askyesno(
            "Проверка результата",
            f"Заявка № {n}\n{r['repair_result'] or 'Результат не указан'}\n\n"
            "Подтвердить выполнение и закрыть заявку?",
            parent=self.root,
        ):
            return
        actor = "engineer" if status == "RESOLVED" else r["assignee"]

        def commit():
            transition(self.db, n, status, NEXT[status], actor, result)
            return n

        self.save(commit)

    def repeat(self):
        if not messagebox.askyesno(
            "Новый показ",
            "Сохранить резервную копию текущей базы и загрузить три учебные заявки?",
            parent=self.root,
        ):
            return

        def reset():
            with closing(connect(self.folder / f"backup-{uuid4().hex[:8]}.db")) as backup:
                self.db.backup(backup)
            seed = (ROOT / "seed.sql").read_text(encoding="utf8")
            # Keep reset and reload of all examples in one transaction.
            if not seed.lstrip().startswith("BEGIN;"):
                raise ValueError("Проверьте начало файла seed.sql.")
            self.db.executescript(
                seed.replace(
                    "BEGIN;", "BEGIN IMMEDIATE; DELETE FROM ticket_event; DELETE FROM ticket;", 1
                )
            )
            self.mode = 0
            self.search.set("")

        self.save(reset)


if __name__ == "__main__":
    window = create_root()
    with closing(connect(ROOT / "desk.db")) as database:
        app = Desk(window, database)
        window.mainloop()
