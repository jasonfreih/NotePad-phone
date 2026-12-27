"""Kanban board with per-card custom fields (text / date / dropdown)."""

from __future__ import annotations

import calendar
import json
import os
import tkinter as tk
import uuid
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from tkinter import messagebox, simpledialog, ttk
from typing import Callable

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kanban_data.json")

FIELD_TYPES = ("text", "date", "dropdown")


# ---------- data model ----------

@dataclass
class CardField:
    id: str
    name: str
    type: str           # 'text' | 'date' | 'dropdown'
    value: str = ""
    options: list[str] = field(default_factory=list)   # used by 'dropdown'

    @staticmethod
    def new(name: str, type_: str, options: list[str] | None = None) -> "CardField":
        return CardField(id=str(uuid.uuid4()), name=name, type=type_, value="",
                         options=list(options or []))


@dataclass
class Card:
    id: str
    title: str
    fields: list[CardField] = field(default_factory=list)

    @staticmethod
    def new(title: str) -> "Card":
        return Card(id=str(uuid.uuid4()), title=title, fields=[])


@dataclass
class Column:
    id: str
    name: str
    cards: list[Card] = field(default_factory=list)

    @staticmethod
    def new(name: str) -> "Column":
        return Column(id=str(uuid.uuid4()), name=name, cards=[])


@dataclass
class Board:
    columns: list[Column] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @staticmethod
    def from_dict(d: dict) -> "Board":
        cols = []
        for c in d.get("columns", []):
            cards = []
            for card in c.get("cards", []):
                fields_ = [CardField(**f) for f in card.get("fields", [])]
                cards.append(Card(id=card["id"], title=card["title"], fields=fields_))
            cols.append(Column(id=c["id"], name=c["name"], cards=cards))
        return Board(columns=cols)

    @staticmethod
    def default() -> "Board":
        return Board(columns=[Column.new("To Do"), Column.new("In Progress"), Column.new("Done")])


def load_board() -> Board:
    if not os.path.exists(DATA_FILE):
        return Board.default()
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return Board.from_dict(json.load(f))
    except (json.JSONDecodeError, KeyError, TypeError):
        return Board.default()


def save_board(board: Board) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        f.write(board.to_json())


# ---------- date picker (dependency-free calendar popup) ----------

class DatePicker(tk.Toplevel):
    """Pop-up month calendar. Calls `on_pick(iso_date_str)` when a day is clicked."""

    def __init__(self, parent: tk.Misc, initial: str | None, on_pick: Callable[[str], None]):
        super().__init__(parent)
        self.title("Pick a date")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.on_pick = on_pick

        today = date.today()
        if initial:
            try:
                start = datetime.strptime(initial, "%Y-%m-%d").date()
            except ValueError:
                start = today
        else:
            start = today
        self.year = start.year
        self.month = start.month
        self.selected = start

        header = ttk.Frame(self, padding=(8, 6))
        header.pack(fill="x")
        ttk.Button(header, text="<", width=3, command=self.prev_month).pack(side="left")
        self.title_lbl = ttk.Label(header, text="", font=("Segoe UI", 10, "bold"))
        self.title_lbl.pack(side="left", expand=True)
        ttk.Button(header, text=">", width=3, command=self.next_month).pack(side="right")

        self.grid_frame = ttk.Frame(self, padding=(8, 0, 8, 8))
        self.grid_frame.pack()
        self.render()

        footer = ttk.Frame(self, padding=(8, 0, 8, 8))
        footer.pack(fill="x")
        ttk.Button(footer, text="Today", command=self.pick_today).pack(side="left")
        ttk.Button(footer, text="Clear", command=lambda: self._return("")).pack(side="left", padx=6)
        ttk.Button(footer, text="Cancel", command=self.destroy).pack(side="right")

    def render(self) -> None:
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.title_lbl.config(text=f"{calendar.month_name[self.month]} {self.year}")
        for i, name in enumerate(["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]):
            ttk.Label(self.grid_frame, text=name, width=4, anchor="center",
                      font=("Segoe UI", 9, "bold")).grid(row=0, column=i, padx=1, pady=1)
        cal = calendar.Calendar(firstweekday=0)
        today = date.today()
        for r, week in enumerate(cal.monthdayscalendar(self.year, self.month), start=1):
            for c, day in enumerate(week):
                if day == 0:
                    ttk.Label(self.grid_frame, text="", width=4).grid(row=r, column=c, padx=1, pady=1)
                    continue
                d = date(self.year, self.month, day)
                style = "Accent.TButton" if d == today else "TButton"
                btn = ttk.Button(self.grid_frame, text=str(day), width=4,
                                 command=lambda dd=d: self._return(dd.isoformat()))
                try:
                    btn.configure(style=style)
                except tk.TclError:
                    pass
                btn.grid(row=r, column=c, padx=1, pady=1)

    def prev_month(self) -> None:
        self.month -= 1
        if self.month < 1:
            self.month = 12
            self.year -= 1
        self.render()

    def next_month(self) -> None:
        self.month += 1
        if self.month > 12:
            self.month = 1
            self.year += 1
        self.render()

    def pick_today(self) -> None:
        self._return(date.today().isoformat())

    def _return(self, value: str) -> None:
        self.on_pick(value)
        self.destroy()


# ---------- field-config dialog (name, type, options) ----------

class FieldConfigDialog(tk.Toplevel):
    """Configure a field's metadata. Returns (name, type, options) via `result` or None."""

    def __init__(self, parent: tk.Misc, existing: CardField | None = None):
        super().__init__(parent)
        self.title("Edit field" if existing else "Add field")
        self.transient(parent)
        self.resizable(False, False)
        self.grab_set()
        self.result: tuple[str, str, list[str]] | None = None

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)

        ttk.Label(body, text="Field name:").grid(row=0, column=0, sticky="w")
        self.name_var = tk.StringVar(value=existing.name if existing else "")
        ttk.Entry(body, textvariable=self.name_var, width=30).grid(row=0, column=1, sticky="ew", pady=2)

        ttk.Label(body, text="Field type:").grid(row=1, column=0, sticky="w")
        self.type_var = tk.StringVar(value=existing.type if existing else "text")
        type_combo = ttk.Combobox(body, textvariable=self.type_var, values=FIELD_TYPES,
                                  state="readonly", width=28)
        type_combo.grid(row=1, column=1, sticky="ew", pady=2)
        type_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_options_visibility())

        self.options_lbl = ttk.Label(body, text="Dropdown options (one per line):")
        self.options_lbl.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 2))
        self.options_text = tk.Text(body, width=32, height=6)
        self.options_text.grid(row=3, column=0, columnspan=2, sticky="ew")
        if existing and existing.options:
            self.options_text.insert("1.0", "\n".join(existing.options))

        self._refresh_options_visibility()

        btns = ttk.Frame(self, padding=(12, 0, 12, 12))
        btns.pack(fill="x")
        ttk.Button(btns, text="OK", command=self._ok).pack(side="right")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=6)

    def _refresh_options_visibility(self) -> None:
        if self.type_var.get() == "dropdown":
            self.options_lbl.grid()
            self.options_text.grid()
        else:
            self.options_lbl.grid_remove()
            self.options_text.grid_remove()

    def _ok(self) -> None:
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Missing name", "Field name is required.", parent=self)
            return
        type_ = self.type_var.get()
        if type_ not in FIELD_TYPES:
            messagebox.showerror("Bad type", "Pick a field type.", parent=self)
            return
        options: list[str] = []
        if type_ == "dropdown":
            raw = self.options_text.get("1.0", "end").strip()
            options = [line.strip() for line in raw.splitlines() if line.strip()]
            if not options:
                messagebox.showerror("Missing options",
                                     "Dropdown fields need at least one option.", parent=self)
                return
        self.result = (name, type_, options)
        self.destroy()


# ---------- card edit dialog ----------

class CardEditor(tk.Toplevel):
    def __init__(self, parent: tk.Misc, card: Card, on_save: Callable[[], None]):
        super().__init__(parent)
        self.title("Edit card")
        self.transient(parent)
        self.grab_set()
        self.minsize(420, 360)
        self.card = card
        self.on_save = on_save
        self._field_widgets: dict[str, tk.Widget] = {}

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Title:").grid(row=0, column=0, sticky="w")
        self.title_var = tk.StringVar(value=card.title)
        ttk.Entry(outer, textvariable=self.title_var, width=44).grid(row=0, column=1, sticky="ew", pady=2)
        outer.columnconfigure(1, weight=1)

        sep = ttk.Separator(outer)
        sep.grid(row=1, column=0, columnspan=2, sticky="ew", pady=8)

        ttk.Label(outer, text="Fields", font=("Segoe UI", 10, "bold")).grid(
            row=2, column=0, columnspan=2, sticky="w")

        self.fields_frame = ttk.Frame(outer)
        self.fields_frame.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(4, 8))
        outer.rowconfigure(3, weight=1)

        add_btn_row = ttk.Frame(outer)
        add_btn_row.grid(row=4, column=0, columnspan=2, sticky="ew")
        ttk.Button(add_btn_row, text="+ Add field", command=self._add_field).pack(side="left")

        btns = ttk.Frame(outer)
        btns.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="Save", command=self._save).pack(side="right")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=6)

        self._render_fields()

    def _render_fields(self) -> None:
        for w in self.fields_frame.winfo_children():
            w.destroy()
        self._field_widgets.clear()

        if not self.card.fields:
            ttk.Label(self.fields_frame, text="(no fields yet — click '+ Add field')",
                      foreground="#888").pack(anchor="w")
            return

        for idx, f in enumerate(self.card.fields):
            row = ttk.Frame(self.fields_frame)
            row.pack(fill="x", pady=3)

            label = ttk.Label(row, text=f"{f.name} ({f.type}):", width=22, anchor="w")
            label.pack(side="left")

            if f.type == "text":
                var = tk.StringVar(value=f.value)
                entry = ttk.Entry(row, textvariable=var)
                entry.pack(side="left", fill="x", expand=True)
                self._field_widgets[f.id] = entry
                entry.var = var  # type: ignore[attr-defined]

            elif f.type == "date":
                var = tk.StringVar(value=f.value)
                entry = ttk.Entry(row, textvariable=var, state="readonly")
                entry.pack(side="left", fill="x", expand=True)
                entry.var = var  # type: ignore[attr-defined]
                ttk.Button(row, text="Pick…", width=6,
                           command=lambda v=var: self._pick_date(v)).pack(side="left", padx=4)
                self._field_widgets[f.id] = entry

            elif f.type == "dropdown":
                var = tk.StringVar(value=f.value)
                combo = ttk.Combobox(row, textvariable=var, values=f.options,
                                     state="readonly")
                combo.pack(side="left", fill="x", expand=True)
                combo.var = var  # type: ignore[attr-defined]
                self._field_widgets[f.id] = combo

            ttk.Button(row, text="Edit", width=5,
                       command=lambda fid=f.id: self._edit_field(fid)).pack(side="left", padx=2)
            ttk.Button(row, text="✕", width=2,
                       command=lambda fid=f.id: self._delete_field(fid)).pack(side="left")

    def _pick_date(self, var: tk.StringVar) -> None:
        DatePicker(self, initial=var.get() or None, on_pick=lambda v: var.set(v))

    def _add_field(self) -> None:
        self._collect_values()
        dlg = FieldConfigDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            name, type_, options = dlg.result
            self.card.fields.append(CardField.new(name, type_, options))
            self._render_fields()

    def _edit_field(self, field_id: str) -> None:
        self._collect_values()
        target = next((f for f in self.card.fields if f.id == field_id), None)
        if target is None:
            return
        dlg = FieldConfigDialog(self, existing=target)
        self.wait_window(dlg)
        if dlg.result:
            name, type_, options = dlg.result
            target.name = name
            if target.type != type_:
                target.value = ""   # value no longer makes sense across types
            target.type = type_
            target.options = options
            if type_ == "dropdown" and target.value not in options:
                target.value = ""
            self._render_fields()

    def _delete_field(self, field_id: str) -> None:
        target = next((f for f in self.card.fields if f.id == field_id), None)
        if target is None:
            return
        if not messagebox.askyesno("Delete field",
                                   f"Delete field '{target.name}'?", parent=self):
            return
        self._collect_values()
        self.card.fields = [f for f in self.card.fields if f.id != field_id]
        self._render_fields()

    def _collect_values(self) -> None:
        for f in self.card.fields:
            w = self._field_widgets.get(f.id)
            if w is None:
                continue
            var = getattr(w, "var", None)
            if var is not None:
                f.value = var.get()

    def _save(self) -> None:
        title = self.title_var.get().strip()
        if not title:
            messagebox.showerror("Missing title", "Card title is required.", parent=self)
            return
        self.card.title = title
        self._collect_values()
        self.on_save()
        self.destroy()


# ---------- main app ----------

CARD_BG = "#ffffff"
CARD_BORDER = "#d0d7de"
COLUMN_BG = "#eef1f4"
APP_BG = "#f6f8fa"


class KanbanApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Kanban Board")
        self.geometry("1100x680")
        self.configure(bg=APP_BG)
        self.board = load_board()

        try:
            style = ttk.Style(self)
            if "vista" in style.theme_names():
                style.theme_use("vista")
        except tk.TclError:
            pass

        self._drag_card: Card | None = None
        self._drag_from_col: Column | None = None
        self._drag_label: tk.Toplevel | None = None

        self._build_toolbar()
        self._build_board_area()
        self._render()

    # ----- top toolbar -----
    def _build_toolbar(self) -> None:
        bar = tk.Frame(self, bg=APP_BG)
        bar.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(bar, text="Kanban Board", bg=APP_BG,
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Button(bar, text="+ Add column", command=self._add_column).pack(side="right")

    # ----- board area (horizontal scroll) -----
    def _build_board_area(self) -> None:
        wrap = tk.Frame(self, bg=APP_BG)
        wrap.pack(fill="both", expand=True, padx=10, pady=10)

        self.canvas = tk.Canvas(wrap, bg=APP_BG, highlightthickness=0)
        self.canvas.pack(side="top", fill="both", expand=True)

        hbar = ttk.Scrollbar(wrap, orient="horizontal", command=self.canvas.xview)
        hbar.pack(side="bottom", fill="x")
        self.canvas.configure(xscrollcommand=hbar.set)

        self.inner = tk.Frame(self.canvas, bg=APP_BG)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>",
                        lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

    # ----- rendering -----
    def _render(self) -> None:
        for w in self.inner.winfo_children():
            w.destroy()
        self._column_frames: dict[str, tk.Widget] = {}
        for col in self.board.columns:
            self._render_column(col)
        save_board(self.board)

    def _render_column(self, col: Column) -> None:
        frame = tk.Frame(self.inner, bg=COLUMN_BG, width=270, bd=0,
                         highlightbackground=CARD_BORDER, highlightthickness=1)
        frame.pack(side="left", fill="y", padx=6, pady=2)
        frame.pack_propagate(False)
        frame.configure(height=600)

        header = tk.Frame(frame, bg=COLUMN_BG)
        header.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(header, text=col.name, bg=COLUMN_BG,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Label(header, text=f"({len(col.cards)})", bg=COLUMN_BG,
                 fg="#666", font=("Segoe UI", 9)).pack(side="left", padx=4)

        menu_btn = tk.Menubutton(header, text="⋯", bg=COLUMN_BG, relief="flat",
                                 font=("Segoe UI", 10, "bold"), cursor="hand2")
        menu = tk.Menu(menu_btn, tearoff=0)
        menu.add_command(label="Rename column", command=lambda c=col: self._rename_column(c))
        menu.add_command(label="Delete column", command=lambda c=col: self._delete_column(c))
        menu_btn.config(menu=menu)
        menu_btn.pack(side="right")

        cards_area = tk.Frame(frame, bg=COLUMN_BG)
        cards_area.pack(fill="both", expand=True, padx=6, pady=2)
        self._column_frames[col.id] = cards_area

        # Allow dropping onto empty column area
        cards_area.bind("<ButtonRelease-1>", lambda e, c=col: self._on_drop(e, c))

        for card in col.cards:
            self._render_card(cards_area, col, card)

        add = tk.Frame(frame, bg=COLUMN_BG)
        add.pack(fill="x", padx=8, pady=(2, 8))
        ttk.Button(add, text="+ Add card",
                   command=lambda c=col: self._add_card(c)).pack(fill="x")

    def _render_card(self, parent: tk.Widget, col: Column, card: Card) -> None:
        card_frame = tk.Frame(parent, bg=CARD_BG, bd=0,
                              highlightbackground=CARD_BORDER, highlightthickness=1,
                              cursor="hand2")
        card_frame.pack(fill="x", pady=4)

        title = tk.Label(card_frame, text=card.title, bg=CARD_BG, anchor="w",
                         justify="left", wraplength=240, font=("Segoe UI", 10, "bold"))
        title.pack(fill="x", padx=8, pady=(6, 2))

        # field summary
        if card.fields:
            for f in card.fields:
                shown = f.value if f.value else "—"
                tk.Label(card_frame, text=f"{f.name}: {shown}", bg=CARD_BG,
                         fg="#555", anchor="w", justify="left", wraplength=240,
                         font=("Segoe UI", 8)).pack(fill="x", padx=8)
            tk.Frame(card_frame, bg=CARD_BG, height=4).pack()
        else:
            tk.Frame(card_frame, bg=CARD_BG, height=6).pack()

        # bind interactions on all child widgets so any click area works
        widgets = [card_frame, title] + list(card_frame.winfo_children())
        for w in widgets:
            w.bind("<Double-Button-1>", lambda _e, c=card: self._edit_card(c))
            w.bind("<Button-3>", lambda e, c=col, cc=card: self._card_context(e, c, cc))
            w.bind("<ButtonPress-1>", lambda e, c=col, cc=card: self._begin_drag(e, c, cc))
            w.bind("<B1-Motion>", self._drag_motion)
            w.bind("<ButtonRelease-1>", lambda e, c=col: self._on_drop(e, c))

    # ----- column ops -----
    def _add_column(self) -> None:
        name = simpledialog.askstring("New column", "Column name:", parent=self)
        if not name:
            return
        self.board.columns.append(Column.new(name.strip()))
        self._render()

    def _rename_column(self, col: Column) -> None:
        name = simpledialog.askstring("Rename column", "New name:",
                                      initialvalue=col.name, parent=self)
        if not name:
            return
        col.name = name.strip()
        self._render()

    def _delete_column(self, col: Column) -> None:
        if col.cards and not messagebox.askyesno(
                "Delete column",
                f"'{col.name}' has {len(col.cards)} card(s). Delete anyway?",
                parent=self):
            return
        self.board.columns = [c for c in self.board.columns if c.id != col.id]
        self._render()

    # ----- card ops -----
    def _add_card(self, col: Column) -> None:
        title = simpledialog.askstring("New card", "Card title:", parent=self)
        if not title or not title.strip():
            return
        card = Card.new(title.strip())
        col.cards.append(card)
        self._render()
        self._edit_card(card)

    def _edit_card(self, card: Card) -> None:
        CardEditor(self, card, on_save=self._render)

    def _card_context(self, event, col: Column, card: Card) -> None:
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Edit…", command=lambda: self._edit_card(card))
        if len(self.board.columns) > 1:
            move_menu = tk.Menu(menu, tearoff=0)
            for target in self.board.columns:
                if target.id == col.id:
                    continue
                move_menu.add_command(label=target.name,
                                      command=lambda t=target: self._move_card(card, col, t))
            menu.add_cascade(label="Move to", menu=move_menu)
        menu.add_separator()
        menu.add_command(label="Delete card",
                         command=lambda: self._delete_card(col, card))
        menu.tk_popup(event.x_root, event.y_root)

    def _move_card(self, card: Card, src: Column, dst: Column) -> None:
        if src.id == dst.id:
            return
        src.cards = [c for c in src.cards if c.id != card.id]
        dst.cards.append(card)
        self._render()

    def _delete_card(self, col: Column, card: Card) -> None:
        if not messagebox.askyesno("Delete card", f"Delete '{card.title}'?", parent=self):
            return
        col.cards = [c for c in col.cards if c.id != card.id]
        self._render()

    # ----- drag-and-drop between columns -----
    def _begin_drag(self, event, col: Column, card: Card) -> None:
        self._drag_card = card
        self._drag_from_col = col
        self._drag_start = (event.x_root, event.y_root)
        self._drag_active = False

    def _drag_motion(self, event) -> None:
        if self._drag_card is None:
            return
        dx = event.x_root - self._drag_start[0]
        dy = event.y_root - self._drag_start[1]
        if not self._drag_active and (abs(dx) > 6 or abs(dy) > 6):
            self._drag_active = True
            self._drag_label = tk.Toplevel(self)
            self._drag_label.overrideredirect(True)
            self._drag_label.attributes("-topmost", True)
            try:
                self._drag_label.attributes("-alpha", 0.85)
            except tk.TclError:
                pass
            tk.Label(self._drag_label, text=self._drag_card.title, bg="#fffbe6",
                     fg="#222", padx=8, pady=4, bd=1, relief="solid",
                     font=("Segoe UI", 10, "bold")).pack()
        if self._drag_label is not None:
            self._drag_label.geometry(f"+{event.x_root + 12}+{event.y_root + 12}")

    def _on_drop(self, event, fallback_col: Column) -> None:
        if self._drag_card is None:
            return
        try:
            target_widget = self.winfo_containing(event.x_root, event.y_root)
        except tk.TclError:
            target_widget = None

        target_col: Column | None = None
        if self._drag_active and target_widget is not None:
            w = target_widget
            while w is not None:
                for col_id, frame in self._column_frames.items():
                    if w is frame:
                        target_col = next((c for c in self.board.columns if c.id == col_id), None)
                        break
                if target_col is not None:
                    break
                w = w.master

        if self._drag_label is not None:
            self._drag_label.destroy()
            self._drag_label = None

        if (self._drag_active and target_col is not None and self._drag_from_col is not None
                and target_col.id != self._drag_from_col.id):
            self._move_card(self._drag_card, self._drag_from_col, target_col)

        self._drag_card = None
        self._drag_from_col = None
        self._drag_active = False


if __name__ == "__main__":
    app = KanbanApp()
    app.mainloop()
