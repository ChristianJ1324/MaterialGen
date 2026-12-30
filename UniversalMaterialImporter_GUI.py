#!/usr/bin/env python3
"""Universal Material Importer — one-click PBR material importer for Unreal, Godot and Unity.

Download ``UniversalMaterialImporter.exe`` from the GitHub release and double-click it, or
run ``python UniversalMaterialImporter_GUI.py`` from a checkout. Choose your game project,
then drop a material folder or ZIP anywhere on the window. Universal Material Importer asks
for a material name and imports it straight away.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import queue
import struct
import sys
import tempfile
import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from universal_material_importer_gui_core import (
    APP_VERSION,
    ENGINE_LABELS,
    HINTS,
    LABEL_TO_ENGINE,
    PRESETS,
    MaterialSourceItem,
    build_generator_arguments,
    create_preset_item,
    create_source_item,
    detect_engine,
    dropped_material_sources,
    project_problem,
    resolve_project_folder,
    sanitize_material_name,
)
from universal_material_importer_runner import load_engine_generator, resource_root, run_engine_generator

try:  # Native Tk drag-and-drop (bundled into UniversalMaterialImporter.exe).
    from tkinterdnd2 import DND_FILES, TkinterDnD

    _DND_BACKEND = "tkdnd"
    _BaseWindow = TkinterDnD.Tk
except Exception:  # pragma: no cover - fallback when running from source
    DND_FILES = None
    _DND_BACKEND = ""
    _BaseWindow = tk.Tk

try:  # Fallback accept-files hook when tkinterdnd2 is unavailable.
    from universal_material_importer_dnd import dropped_paths_hook
except Exception:  # pragma: no cover
    dropped_paths_hook = None

TOOL_DIR = Path(__file__).resolve().parent

if os.name == "nt":
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

# Smoky grey palette
BG = "#13161a"
CARD = "#20252b"
BORDER = "#343c45"
INK = "#eef2f6"
MUTED = "#98a4b1"
SUBTLE = "#282f37"
NAVY = "#1a1e23"
NAVY_SOFT = "#272e36"
ACCENT = "#cfd8e2"
ACCENT_DARK = "#b6c2cf"
ACCENT_TEXT = "#d6dfe9"
ACCENT_SOFT = "#2a323b"
SUCCESS = "#7ed3a3"
DANGER = "#f08f8f"
DANGER_SOFT = "#3a2628"
INPUT_BG = "#171b20"
LOG_CARD = "#1a1f24"
LOG_BG = "#14181c"
FONT_FAMILY = "Didact Gothic"
FONT_FALLBACK = "Segoe UI" if os.name == "nt" else "Helvetica"


def _load_bundled_font() -> bool:
    """Register the bundled Didact Gothic font privately for this process."""
    if os.name != "nt":
        return False
    font_path = resource_root() / "assets" / "fonts" / "DidactGothic-Regular.ttf"
    if not font_path.is_file():
        return False
    try:
        import ctypes

        added = ctypes.windll.gdi32.AddFontResourceExW(str(font_path), 0x10, 0)
        return bool(added)
    except Exception:
        return False


_load_bundled_font()


def _rounded_rect_points(x1: float, y1: float, x2: float, y2: float, radius: float) -> list[float]:
    r = max(0.0, min(radius, abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs,
):
    return canvas.create_polygon(
        _rounded_rect_points(x1, y1, x2, y2, radius),
        smooth=True,
        splinesteps=24,
        **kwargs,
    )


class RoundedPanel(tk.Canvas):
    """A canvas-backed panel with rounded corners and an inset content frame."""

    def __init__(
        self,
        parent: tk.Widget,
        *,
        fill: str = CARD,
        outline: str = BORDER,
        radius: int = 18,
        padx: int = 16,
        pady: int = 12,
        auto_height: bool = True,
        **kwargs,
    ) -> None:
        try:
            bg = kwargs.pop("bg", parent.cget("bg"))
        except Exception:
            bg = BG
        if auto_height and "height" not in kwargs:
            kwargs["height"] = 1
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self.fill = fill
        self.outline = outline
        self.radius = radius
        self.padx = padx
        self.pady = pady
        self.auto_height = auto_height
        self._req_height = 0
        self.content = tk.Frame(self, bg=fill)
        self._content_window = self.create_window(padx, pady, anchor="nw", window=self.content)
        self.bind("<Configure>", self._on_canvas_configure)
        self.content.bind("<Configure>", self._on_content_configure)
        self.after_idle(self._sync_auto_height)

    def _sync_auto_height(self) -> None:
        if not self.auto_height:
            return
        wanted = max(1, self.content.winfo_reqheight() + self.pady * 2)
        if wanted != self._req_height:
            self._req_height = wanted
            self.configure(height=wanted)

    def _on_content_configure(self, _event=None) -> None:
        if self.auto_height:
            self.after_idle(self._sync_auto_height)

    def _on_canvas_configure(self, _event=None) -> None:
        self._draw()

    def refresh_layout(self) -> None:
        self.update_idletasks()
        self._sync_auto_height()
        self.update_idletasks()
        self._draw()

    def _draw(self) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width < 4 or height < 4:
            return
        self.delete("panel_bg")
        _draw_rounded_rect(
            self,
            1,
            1,
            width - 1,
            height - 1,
            self.radius,
            fill=self.fill,
            outline=self.outline,
            width=1,
            tags="panel_bg",
        )
        self.tag_lower("panel_bg")
        inner_w = max(1, width - 2 * self.padx)
        self.coords(self._content_window, self.padx, self.pady)
        if self.auto_height:
            self.itemconfigure(self._content_window, width=inner_w)
        else:
            inner_h = max(1, height - 2 * self.pady)
            self.itemconfigure(self._content_window, width=inner_w, height=inner_h)


class RoundedCheckbutton(tk.Canvas):
    """Canvas-drawn check button styled to match the dark rounded theme."""

    def __init__(
        self,
        parent: tk.Widget,
        *,
        text: str,
        variable: tk.BooleanVar,
        font_family: str,
        bg: str = CARD,
        command=None,
        **kwargs,
    ) -> None:
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            **kwargs,
        )
        self.text = text
        self.variable = variable
        self.command = command
        self.font_family = font_family
        self._font = tkfont.Font(family=font_family, size=9)
        self._bg = bg
        self._enabled = True
        self._hover = False
        self.configure(
            width=22 + self._font.measure(text) + 4,
            height=24,
        )
        self.bind("<Button-1>", self._toggle)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self._trace = variable.trace_add("write", lambda *_args: self._redraw())
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._redraw()

    def _on_destroy(self, _event=None) -> None:
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:
            pass

    def _on_enter(self, _event=None) -> None:
        self._hover = True
        self._redraw()

    def _on_leave(self, _event=None) -> None:
        self._hover = False
        self._redraw()

    def _toggle(self, _event=None) -> None:
        if not self._enabled:
            return
        self.variable.set(not self.variable.get())
        if self.command is not None:
            self.command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        checked = bool(self.variable.get())
        ink = INK if self._enabled else MUTED
        if not self._enabled:
            box_fill = SUBTLE
            border = "#46505b"
        elif checked:
            box_fill = ACCENT if not self._hover else ACCENT_DARK
            border = box_fill
        else:
            box_fill = "#2a323b" if self._hover else INPUT_BG
            border = "#647180" if self._hover else "#4c5865"
        _draw_rounded_rect(self, 3, 4, 19, 20, 4, fill=box_fill, outline=border, width=1)
        if checked:
            self.create_line(
                7,
                12,
                10,
                15,
                15,
                8,
                fill="#151a1f",
                width=2,
                capstyle="round",
                joinstyle="round",
            )
        self.create_text(
            26,
            12,
            text=self.text,
            anchor="w",
            fill=ink,
            font=(self.font_family, 9),
        )


class _QueueStream(io.TextIOBase):
    """File-like stream that turns generator output into GUI log lines."""

    def __init__(self, msg_queue: queue.Queue) -> None:
        self.msg_queue = msg_queue
        self._buffer = ""

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, text) -> int:
        if not isinstance(text, str):
            text = str(text)
        self._buffer += text
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.rstrip("\r")
            if line:
                self.msg_queue.put(("line", line, None))
        return len(text)

    def flush(self) -> None:
        if self._buffer.strip():
            self.msg_queue.put(("line", self._buffer.strip(), None))
        self._buffer = ""


class MaterialNameDialog(tk.Toplevel):
    """Small modal dialog asking for (and validating) one material name."""

    def __init__(
        self,
        parent: tk.Misc,
        source_name: str,
        initial: str,
        existing_names: set[str],
        engine_label: str,
    ) -> None:
        super().__init__(parent)
        self.result: str | None = None
        self._existing = {name.lower() for name in existing_names}
        self.title("Name this material")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _e: self._cancel())
        self.bind("<Return>", lambda _e: self._submit())

        icon_path = getattr(parent, "_icon_path", None)
        if icon_path is not None and icon_path.is_file():
            try:
                self.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass

        font_family = getattr(parent, "font_family", FONT_FAMILY)
        card = RoundedPanel(self, fill=CARD, outline=BORDER, radius=18, padx=24, pady=20, width=480)
        card.pack(fill="both", expand=True, padx=12, pady=12)
        body = card.content

        tk.Label(
            body,
            text="Name this material",
            bg=CARD,
            fg=INK,
            font=(font_family, 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            body,
            text=f"{source_name}  ·  importing into {engine_label}",
            bg=CARD,
            fg=MUTED,
            font=(font_family, 10),
            wraplength=440,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        tk.Label(
            body,
            text="Material name",
            bg=CARD,
            fg=INK,
            font=(font_family, 10, "bold"),
        ).pack(anchor="w", pady=(17, 4))
        self.name_var = tk.StringVar(value=initial or "M_")
        self.name_entry = ttk.Entry(
            body,
            textvariable=self.name_var,
            style="App.TEntry",
            width=46,
            font=(font_family, 12),
        )
        self.name_entry.pack(fill="x")
        self.name_entry.bind("<KeyRelease>", lambda _e: self.error_var.set(""))

        self.error_var = tk.StringVar()
        tk.Label(
            body,
            textvariable=self.error_var,
            bg=CARD,
            fg=DANGER,
            font=(font_family, 9),
            wraplength=440,
            justify="left",
        ).pack(anchor="w", pady=(5, 0))
        tk.Label(
            body,
            text="Letters, numbers and underscores only. The M_ prefix is added for you if you leave it off.",
            bg=CARD,
            fg=MUTED,
            font=(font_family, 8),
            wraplength=440,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))

        buttons = tk.Frame(body, bg=CARD)
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(buttons, text="Import Material  →", command=self._submit, style="Primary.TButton").pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self._cancel, style="Ghost.TButton").pack(side="right", padx=(0, 8))

        self.update_idletasks()
        card.refresh_layout()
        self.update_idletasks()
        width = max(520, self.winfo_reqwidth())
        height = max(300, self.winfo_reqheight())
        try:
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
        except tk.TclError:
            x = y = 120
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.after_idle(self._focus_entry)
        self.wait_window(self)

    def _focus_entry(self) -> None:
        try:
            self.name_entry.focus_set()
            self.name_entry.selection_range(0, "end")
            self.name_entry.icursor("end")
        except tk.TclError:
            pass

    def _submit(self) -> None:
        name = sanitize_material_name(self.name_var.get())
        if not name or name in ("M_", "MI_"):
            self.error_var.set("Enter a name, for example M_BrickWall.")
            return
        if name.lower() in self._existing:
            self.error_var.set(f"{name} is already waiting to be imported. Choose a different name.")
            return
        self.result = name
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class UniversalMaterialImporterApp(_BaseWindow):
    def __init__(self, auto_prompt: bool = True, initial_sources: list[str] | None = None) -> None:
        super().__init__()
        self.title(f"Universal Material Importer v{APP_VERSION} — One-Click Material Importer")
        width = max(920, min(1120, self.winfo_screenwidth() - 80))
        height = max(680, min(860, self.winfo_screenheight() - 80))
        self.geometry(f"{width}x{height}")
        self.minsize(880, 660)
        self.configure(bg=BG)
        try:
            available_fonts = set(tkfont.families(self))
            self.font_family = FONT_FAMILY if FONT_FAMILY in available_fonts else FONT_FALLBACK
        except Exception:
            self.font_family = FONT_FAMILY if os.name == "nt" else FONT_FALLBACK
        self.mono_family = self.font_family
        self._icon_path = resource_root() / "assets" / "universal_material_importer.ico"
        if os.name == "nt" and self._icon_path.is_file():
            try:
                self.iconbitmap(default=str(self._icon_path))
            except tk.TclError:
                pass

        self.items: list[MaterialSourceItem] = []
        self.running = False
        self.msg_queue: queue.Queue = queue.Queue()
        self.edit_widgets: list[tk.Widget] = []
        self._native_drop = None
        self._drop_hover = False
        self._startup_job: str | None = None
        self._initial_sources = list(initial_sources or [])
        self._auto_prompt = auto_prompt

        self.engine_var = tk.StringVar(value=ENGINE_LABELS["unreal"])
        self.project_var = tk.StringVar()
        self.hint_var = tk.StringVar(value=HINTS["unreal"])
        self.preset_var = tk.StringVar(value=PRESETS[0])
        self.force_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Choose your project folder to get started.")
        self.count_var = tk.StringVar(value="0 imports")

        self._configure_style()
        self._build_ui()
        self._bind_events()
        self._install_drop_targets()
        self._on_engine_change()
        self._log("Welcome to Universal Material Importer.", "heading")
        self._log("1. Choose your game project.   2. Drop a material folder or ZIP on the window.   3. Type a name — it imports right away.")
        self._log("You can drop another pack any time. Drag and drop works anywhere on this window.", "muted")
        self._poll_job: str | None = self.after(80, self._poll_queue)
        if auto_prompt:
            delay = 350 if self._initial_sources else 550
            self._startup_job = self.after(delay, self._run_startup)

    # ------------------------------------------------------------------ style
    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        ff = self.font_family
        self.option_add("*TCombobox*Listbox.background", INPUT_BG)
        self.option_add("*TCombobox*Listbox.foreground", INK)
        self.option_add("*TCombobox*Listbox.selectBackground", "#3a4551")
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        style.configure(".", font=(ff, 10), foreground=INK)
        style.configure("App.TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD, foreground=INK, font=(ff, 10))
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=(ff, 9))
        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#161a1f",
            bordercolor=ACCENT,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            focusthickness=0,
            padding=(16, 9),
            font=(ff, 10, "bold"),
            relief="flat",
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", "#414a54"), ("pressed", ACCENT_DARK), ("active", ACCENT_DARK)],
            foreground=[("disabled", "#7d8792")],
        )
        style.configure(
            "Soft.TButton",
            background="#343d47",
            foreground="#edf1f5",
            bordercolor="#343d47",
            lightcolor="#343d47",
            darkcolor="#343d47",
            focusthickness=0,
            padding=(11, 7),
            font=(ff, 9, "bold"),
            relief="flat",
        )
        style.map(
            "Soft.TButton",
            background=[("disabled", "#252b32"), ("pressed", "#3f4954"), ("active", "#3f4954")],
            foreground=[("disabled", "#68727e")],
        )
        style.configure(
            "Ghost.TButton",
            background=CARD,
            foreground=INK,
            bordercolor=BORDER,
            lightcolor=CARD,
            darkcolor=CARD,
            focusthickness=0,
            padding=(10, 7),
            font=(ff, 9),
            relief="flat",
        )
        style.map(
            "Ghost.TButton",
            background=[("disabled", SUBTLE), ("pressed", "#2b323a"), ("active", "#2b323a")],
            foreground=[("disabled", "#6e7884")],
        )
        style.configure(
            "Danger.TButton",
            background=CARD,
            foreground=DANGER,
            bordercolor=BORDER,
            lightcolor=CARD,
            darkcolor=CARD,
            focusthickness=0,
            padding=(10, 7),
            font=(ff, 9),
            relief="flat",
        )
        style.map(
            "Danger.TButton",
            background=[("disabled", SUBTLE), ("pressed", DANGER_SOFT), ("active", DANGER_SOFT)],
            foreground=[("disabled", "#7d6666")],
        )
        style.configure(
            "App.TEntry",
            fieldbackground=INPUT_BG,
            foreground=INK,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=(8, 7),
            insertcolor=INK,
        )
        style.map("App.TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
        style.configure(
            "App.TCombobox",
            fieldbackground=INPUT_BG,
            background=INPUT_BG,
            foreground=INK,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            arrowcolor=MUTED,
            padding=(7, 6),
        )
        style.map(
            "App.TCombobox",
            fieldbackground=[("readonly", INPUT_BG), ("disabled", SUBTLE)],
            foreground=[("disabled", MUTED)],
            background=[("active", INPUT_BG), ("disabled", SUBTLE)],
            arrowcolor=[("disabled", "#5a646f")],
            bordercolor=[("focus", ACCENT)],
        )
        style.configure(
            "Card.TCheckbutton",
            background=CARD,
            foreground=INK,
            font=(ff, 9),
            focuscolor=CARD,
            indicatorcolor=INPUT_BG,
        )
        style.map(
            "Card.TCheckbutton",
            background=[("active", CARD)],
            foreground=[("disabled", MUTED)],
            indicatorcolor=[("selected", ACCENT), ("pressed", ACCENT_DARK)],
        )
        style.configure(
            "Queue.Treeview",
            background=LOG_BG,
            fieldbackground=LOG_BG,
            foreground=INK,
            rowheight=28,
            borderwidth=0,
            font=(ff, 9),
            bordercolor=CARD,
            lightcolor=CARD,
            darkcolor=CARD,
        )
        style.configure(
            "Queue.Treeview.Heading",
            background=SUBTLE,
            foreground=MUTED,
            font=(ff, 8, "bold"),
            relief="flat",
            padding=(8, 6),
            borderwidth=0,
        )
        style.map(
            "Queue.Treeview",
            background=[("selected", "#36414d")],
            foreground=[("selected", "#f4f7fa")],
        )
        style.configure(
            "Vertical.TScrollbar",
            background=SUBTLE,
            troughcolor=CARD,
            bordercolor=CARD,
            lightcolor=SUBTLE,
            darkcolor=SUBTLE,
            arrowcolor=MUTED,
        )
        style.map("Vertical.TScrollbar", background=[("active", "#3c4651")])
        style.configure(
            "App.Horizontal.TProgressbar",
            troughcolor="#293038",
            background="#72808f",
            bordercolor="#293038",
            lightcolor="#72808f",
            darkcolor="#72808f",
            thickness=7,
        )

    # --------------------------------------------------------------------- ui
    def _build_ui(self) -> None:
        self._build_header()
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=22, pady=(12, 12))
        self._build_project_card(self.body)
        self._build_drop_card(self.body)
        self._build_status_bar(self.body)
        self._build_bottom_cards(self.body)

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=NAVY, height=98)
        header.pack(fill="x")
        header.pack_propagate(False)

        inner = tk.Frame(header, bg=NAVY)
        inner.pack(fill="both", expand=True, padx=24, pady=(12, 10))
        left = tk.Frame(inner, bg=NAVY)
        left.pack(side="left", fill="y")

        tk.Label(
            left,
            text="Universal Material Importer",
            bg=NAVY,
            fg="#f3f6f9",
            font=(self.font_family, 22, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left,
            text="Drop a texture pack. Get a ready-to-use material.",
            bg=NAVY,
            fg="#a2aebb",
            font=(self.font_family, 10),
        ).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(inner, bg=NAVY)
        right.pack(side="right", anchor="center")
        tk.Label(
            right,
            text=f"v{APP_VERSION}",
            bg="#2d343d",
            fg="#e7edf3",
            font=(self.font_family, 9, "bold"),
            padx=11,
            pady=5,
            highlightthickness=1,
            highlightbackground=BORDER,
        ).pack(side="left", padx=(0, 8))
        tk.Label(
            right,
            text="UNREAL  ·  GODOT  ·  UNITY",
            bg=NAVY_SOFT,
            fg="#b9c4d0",
            font=(self.font_family, 8, "bold"),
            padx=12,
            pady=5,
        ).pack(side="left")

    @staticmethod
    def _card(parent: tk.Widget, **kwargs) -> RoundedPanel:
        padx = kwargs.pop("padx", 16)
        pady = kwargs.pop("pady", 12)
        auto_height = kwargs.pop("auto_height", True)
        return RoundedPanel(
            parent,
            fill=CARD,
            outline=BORDER,
            radius=18,
            padx=padx,
            pady=pady,
            auto_height=auto_height,
            **kwargs,
        )

    def _step_heading(self, parent: tk.Widget, number: str, title: str, subtitle: str) -> tk.Frame:
        row = tk.Frame(parent, bg=CARD)
        badge = tk.Label(
            row,
            text=number,
            bg="#2f3740",
            fg=ACCENT_TEXT,
            font=(self.font_family, 10, "bold"),
            width=3,
            pady=4,
        )
        badge.pack(side="left", padx=(0, 10))
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=title, bg=CARD, fg=INK, font=(self.font_family, 13, "bold")).pack(anchor="w")
        tk.Label(text, text=subtitle, bg=CARD, fg=MUTED, font=(self.font_family, 9)).pack(
            anchor="w", pady=(1, 0)
        )
        return row

    def _build_project_card(self, parent: tk.Widget) -> None:
        card = self._card(parent)
        card.pack(fill="x")
        inner = card.content

        self._step_heading(
            inner,
            "1",
            "Choose your game project",
            "Pick your Unreal, Godot or Unity project folder. Universal Material Importer detects the engine for you.",
        ).pack(fill="x")

        controls = tk.Frame(inner, bg=CARD)
        controls.pack(fill="x", pady=(10, 0))
        self.project_entry = ttk.Entry(controls, textvariable=self.project_var, style="App.TEntry")
        self.project_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.browse_button = ttk.Button(
            controls, text="Choose Project Folder…", command=self._browse_project, style="Soft.TButton"
        )
        self.browse_button.pack(side="left")

        hint_row = tk.Frame(inner, bg=CARD)
        hint_row.pack(fill="x", pady=(7, 0))
        self.hint_label = tk.Label(
            hint_row,
            textvariable=self.hint_var,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            justify="left",
            anchor="w",
        )
        self.hint_label.pack(side="left", fill="x", expand=True)
        self.engine_box = ttk.Combobox(
            hint_row,
            textvariable=self.engine_var,
            values=list(LABEL_TO_ENGINE.keys()),
            state="readonly",
            width=18,
            style="App.TCombobox",
        )
        self.engine_box.pack(side="right", padx=(12, 0))
        tk.Label(
            hint_row,
            text="Engine:",
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
        ).pack(side="right")
        self.edit_widgets.extend([self.engine_box, self.project_entry, self.browse_button])

    def _build_drop_card(self, parent: tk.Widget) -> None:
        card = self._card(parent)
        card.pack(fill="x", pady=(12, 0))
        inner = card.content

        heading = self._step_heading(
            inner,
            "2",
            "Drop your material",
            "Any folder of PBR maps or material ZIP works. We'll ask for a name, then import it straight away.",
        )
        heading.pack(fill="x")
        self.count_badge = tk.Label(
            heading,
            textvariable=self.count_var,
            bg="#2f3740",
            fg=ACCENT_TEXT,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=5,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.count_badge.pack(side="right", anchor="n")

        self.drop_zone = tk.Canvas(
            inner,
            height=104,
            bg=CARD,
            highlightthickness=0,
            cursor="hand2",
        )
        self.drop_zone.pack(fill="x", pady=(10, 0))
        self.drop_zone.bind("<Configure>", lambda _e: self._draw_drop_zone())
        self.drop_zone.bind("<Button-1>", lambda _e: self._browse_folder())
        self.drop_zone.bind("<Enter>", lambda _e: self._set_drop_hover(True))
        self.drop_zone.bind("<Leave>", lambda _e: self._set_drop_hover(False))

        toolbar = tk.Frame(inner, bg=CARD)
        toolbar.pack(fill="x", pady=(10, 0))
        tk.Label(
            toolbar,
            text="No dragging?",
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
        ).pack(side="left", padx=(0, 7))
        self.add_folder_button = ttk.Button(
            toolbar, text="Choose Material Folder…", command=self._browse_folder, style="Soft.TButton"
        )
        self.add_folder_button.pack(side="left", padx=(0, 6))
        self.add_zip_button = ttk.Button(
            toolbar, text="Choose ZIP…", command=self._browse_zip, style="Ghost.TButton"
        )
        self.add_zip_button.pack(side="left", padx=(0, 14))
        tk.Label(toolbar, text="Demo:", bg=CARD, fg=MUTED, font=(self.font_family, 9)).pack(
            side="left", padx=(0, 4)
        )
        self.preset_box = ttk.Combobox(
            toolbar,
            textvariable=self.preset_var,
            values=list(PRESETS),
            state="readonly",
            width=9,
            style="App.TCombobox",
        )
        self.preset_box.pack(side="left", padx=(0, 4))
        self.add_preset_button = ttk.Button(
            toolbar, text="Add", command=self._add_preset, style="Ghost.TButton"
        )
        self.add_preset_button.pack(side="left")
        self.force_check = RoundedCheckbutton(
            toolbar,
            text="Replace if a material with this name already exists",
            variable=self.force_var,
            font_family=self.font_family,
            bg=CARD,
        )
        self.force_check.pack(side="right")
        self.edit_widgets.extend(
            [
                self.add_folder_button,
                self.add_zip_button,
                self.preset_box,
                self.add_preset_button,
                self.force_check,
            ]
        )

    def _draw_drop_zone(self) -> None:
        canvas = self.drop_zone
        width = max(canvas.winfo_width(), 400)
        height = max(canvas.winfo_height(), 104)
        fill = "#2e3741" if self._drop_hover else "#252c33"
        border = ACCENT if self._drop_hover else "#465361"
        canvas.delete("zone")
        options = {} if self._drop_hover else {"dash": (7, 4)}
        _draw_rounded_rect(
            canvas,
            2,
            2,
            width - 2,
            height - 2,
            14,
            fill=fill,
            outline=border,
            width=2,
            tags="zone",
            **options,
        )
        canvas.create_text(
            width / 2,
            27,
            text="Drop a material folder or ZIP anywhere on this window",
            fill=INK,
            font=(self.font_family, 14, "bold"),
            tags="zone",
        )
        canvas.create_text(
            width / 2,
            52,
            text="or click here to choose a folder  ·  Universal Material Importer asks for a name, then imports it for you",
            fill=MUTED,
            font=(self.font_family, 9),
            tags="zone",
        )
        canvas.create_text(
            width / 2,
            77,
            text="ambientCG  ·  Poly Haven  ·  FreePBR  ·  Patina  ·  any PBR texture pack",
            fill=ACCENT_TEXT,
            font=(self.font_family, 8, "bold"),
            tags="zone",
        )

    def _set_drop_hover(self, hover: bool) -> None:
        if self._drop_hover != hover:
            self._drop_hover = hover
            self._draw_drop_zone()

    def _build_status_bar(self, parent: tk.Widget) -> None:
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(10, 8))
        tk.Label(
            bar,
            textvariable=self.status_var,
            bg=BG,
            fg=INK,
            font=(self.font_family, 10, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.progress = ttk.Progressbar(
            bar, style="App.Horizontal.TProgressbar", mode="determinate", maximum=1, value=0
        )
        self.progress.pack(fill="x", pady=(5, 0))

    def _build_bottom_cards(self, parent: tk.Widget) -> None:
        bottom = tk.Frame(parent, bg=BG)
        bottom.pack(fill="both", expand=True)

        log_panel = RoundedPanel(
            bottom,
            fill=LOG_CARD,
            outline=BORDER,
            radius=18,
            padx=12,
            pady=10,
            width=390,
            auto_height=False,
        )
        log_panel.pack(side="right", fill="both", padx=(6, 0))
        self._build_log_card(log_panel.content)

        queue_card = self._card(bottom, auto_height=False, padx=14, pady=11)
        queue_card.pack(side="left", fill="both", expand=True, padx=(0, 6))
        inner = queue_card.content

        top = tk.Frame(inner, bg=CARD)
        top.pack(fill="x")
        tk.Label(
            top, text="Imports", bg=CARD, fg=INK, font=(self.font_family, 10, "bold")
        ).pack(side="left")
        self.clear_button = ttk.Button(
            top, text="Clear List", command=self._clear_sources, style="Danger.TButton"
        )
        self.clear_button.pack(side="right")
        self.remove_button = ttk.Button(
            top, text="Remove", command=self._remove_selected, style="Ghost.TButton"
        )
        self.remove_button.pack(side="right", padx=(0, 6))

        tree_frame = tk.Frame(inner, bg=CARD)
        tree_frame.pack(fill="both", expand=True, pady=(7, 0))
        columns = ("name", "status", "source")
        self.queue_tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            height=4,
            style="Queue.Treeview",
            selectmode="browse",
        )
        self.queue_tree.heading("name", text="MATERIAL NAME", anchor="w")
        self.queue_tree.heading("status", text="STATUS", anchor="w")
        self.queue_tree.heading("source", text="SOURCE", anchor="w")
        self.queue_tree.column("name", width=150, minwidth=110, anchor="w")
        self.queue_tree.column("status", width=92, minwidth=75, anchor="w", stretch=False)
        self.queue_tree.column("source", width=260, minwidth=140, anchor="w")
        self.queue_tree.tag_configure("Done", foreground=SUCCESS)
        self.queue_tree.tag_configure("Failed", foreground=DANGER)
        self.queue_tree.tag_configure("Importing", foreground=ACCENT_TEXT)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.queue_tree.yview)
        self.queue_tree.configure(yscrollcommand=scroll.set)
        self.queue_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.edit_widgets.extend([self.remove_button, self.clear_button])

    def _build_log_card(self, card: tk.Frame) -> None:
        top = tk.Frame(card, bg=LOG_CARD)
        top.pack(fill="x", padx=2, pady=(0, 4))
        tk.Label(
            top, text="Activity", bg=LOG_CARD, fg="#dce4ec", font=(self.font_family, 10, "bold")
        ).pack(side="left")
        tk.Button(
            top,
            text="Clear",
            command=self._clear_log,
            bg=NAVY_SOFT,
            fg="#d1dae4",
            activebackground="#3a4450",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            font=(self.font_family, 8),
            padx=8,
            pady=2,
            cursor="hand2",
        ).pack(side="right")

        text_frame = tk.Frame(card, bg=LOG_CARD)
        text_frame.pack(fill="both", expand=True, padx=(0, 2), pady=(0, 0))
        self.log_text = tk.Text(
            text_frame,
            bg=LOG_BG,
            fg="#d6dfe8",
            insertbackground="#ffffff",
            relief="flat",
            bd=0,
            wrap="word",
            height=5,
            font=(self.font_family, 9),
            padx=8,
            pady=7,
            state="disabled",
        )
        scroll = tk.Scrollbar(
            text_frame,
            orient="vertical",
            command=self.log_text.yview,
            bg=NAVY_SOFT,
            troughcolor=LOG_BG,
            activebackground="#3d4753",
            relief="flat",
            bd=0,
        )
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.log_text.tag_configure("ok", foreground="#8fd6ad")
        self.log_text.tag_configure("err", foreground="#f4a1a1")
        self.log_text.tag_configure("warn", foreground="#e9c780")
        self.log_text.tag_configure("heading", foreground="#dbe4ee", font=(self.font_family, 9, "bold"))
        self.log_text.tag_configure("muted", foreground="#8f9aa6")
        self.log_text.tag_configure("hint", foreground="#b9c5d2")

    # ------------------------------------------------------------- drag/drop
    def _all_widgets(self, widget: tk.Widget | None = None):
        widget = widget or self
        for child in widget.winfo_children():
            yield child
            yield from self._all_widgets(child)

    def _install_drop_targets(self) -> None:
        if _DND_BACKEND == "tkdnd":
            for widget in (self, *self._all_widgets()):
                try:
                    widget.drop_target_register(DND_FILES)  # type: ignore[attr-defined]
                    widget.dnd_bind("<<Drop>>", self._on_dnd_drop)  # type: ignore[attr-defined]
                    widget.dnd_bind("<<DropEnter>>", self._on_dnd_enter)  # type: ignore[attr-defined]
                    widget.dnd_bind("<<DropLeave>>", self._on_dnd_leave)  # type: ignore[attr-defined]
                except Exception:
                    continue
        elif dropped_paths_hook is not None:
            self._native_drop = dropped_paths_hook(self, self._on_native_drop)

    def _on_native_drop(self, paths: list[str]) -> None:
        self._handle_drop_paths(paths)

    def _on_dnd_enter(self, _event):
        self._set_drop_hover(True)
        return "copy"

    def _on_dnd_leave(self, _event):
        self._set_drop_hover(False)
        return "copy"

    def _on_dnd_drop(self, event):
        self._set_drop_hover(False)
        try:
            paths = list(self.tk.splitlist(event.data))
        except Exception:
            paths = [str(event.data)]
        self.after_idle(lambda found=paths: self._handle_drop_paths(found))
        return getattr(event, "action", None) or "copy"

    # ----------------------------------------------------------------- events
    def _bind_events(self) -> None:
        self.engine_box.bind("<<ComboboxSelected>>", lambda _e: self._on_engine_change())
        self.queue_tree.bind("<Delete>", lambda _e: self._remove_selected())
        self.project_var.trace_add("write", lambda *_args: self._preview_project_detection())
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _run_startup(self) -> None:
        self._startup_job = None
        if self._initial_sources:
            paths = list(self._initial_sources)
            self._initial_sources.clear()
            self._handle_drop_paths(paths)
        elif not self.project_var.get().strip():
            self._browse_project()

    def _preview_project_detection(self) -> None:
        raw = self.project_var.get().strip().strip('"')
        if not raw:
            self.hint_var.set(HINTS[self._current_engine()])
            return
        detected = detect_engine(raw)
        if detected:
            label = ENGINE_LABELS[detected]
            if detected != self._current_engine():
                self.hint_var.set(f"Looks like {label}. Universal Material Importer will switch to it automatically — or pick it from the menu.")
            else:
                self.hint_var.set(f"{label} project detected. Ready for a material.")
        elif Path(raw).expanduser().exists():
            self.hint_var.set(
                "Couldn't detect a game project there. Choose the folder with your .uproject, project.godot or Unity Assets."
            )

    def _current_engine(self) -> str:
        return LABEL_TO_ENGINE.get(self.engine_var.get(), "unreal")

    def _on_engine_change(self) -> None:
        engine = self._current_engine()
        if not self.project_var.get().strip():
            self.hint_var.set(HINTS[engine])
        else:
            self._preview_project_detection()

    def _browse_project(self) -> bool:
        if self.running:
            return False
        current = self.project_var.get().strip().strip('"')
        while True:
            initial = None
            if current:
                candidate = Path(current).expanduser()
                if candidate.is_dir():
                    initial = str(candidate)
                elif candidate.parent.is_dir():
                    initial = str(candidate.parent)
            folder = filedialog.askdirectory(
                title="Choose your Unreal, Godot or Unity project folder",
                initialdir=initial,
                parent=self,
            )
            if not folder:
                if not self.project_var.get().strip():
                    self.hint_var.set(
                        "No project selected yet. Click “Choose Project Folder…” whenever you're ready."
                    )
                return False
            selected = Path(folder).resolve()
            detected, root = resolve_project_folder(selected)
            if detected:
                self.project_var.set(str(root))
                self.engine_var.set(ENGINE_LABELS[detected])
                self.hint_var.set(
                    f"{ENGINE_LABELS[detected]} project detected. Ready — drop a material folder or ZIP anywhere."
                )
                if root != selected:
                    self._log(f"Using {ENGINE_LABELS[detected]} project root: {root}", "ok")
                else:
                    self._log(f"Selected {ENGINE_LABELS[detected]} project: {root}", "ok")
                self.status_var.set("Project ready. Drop a material folder or ZIP on the window.")
                return True
            current = str(selected)
            messagebox.showwarning(
                "Project not found there",
                "That folder doesn't look like a game project yet.\n\n"
                "Pick the folder that contains one of these:\n"
                "  •  your .uproject file (Unreal Engine)\n"
                "  •  project.godot (Godot)\n"
                "  •  the Assets and ProjectSettings folders (Unity)",
                parent=self,
            )

    def _ensure_project(self) -> bool:
        raw = self.project_var.get().strip().strip('"')
        if raw:
            detected, root = resolve_project_folder(raw)
            if detected:
                label = ENGINE_LABELS[detected]
                if self.project_var.get() != str(root):
                    self.project_var.set(str(root))
                if self.engine_var.get() != label:
                    self.engine_var.set(label)
                    self._log(f"Detected {label} project — switched automatically.", "ok")
                self.hint_var.set(f"{label} project detected. Ready for a material.")
                return True
            if Path(raw).expanduser().exists():
                messagebox.showwarning(
                    "Project not found there",
                    "That folder doesn't look like a game project yet. Choose the folder with your "
                    ".uproject file, project.godot, or Assets and ProjectSettings folders.",
                    parent=self,
                )
        return self._browse_project()

    # ----------------------------------------------------------------- queue
    def _existing_names(self) -> set[str]:
        """Names that are still pending (finished history rows don't block reuse)."""
        return {
            item.material_name
            for item in self.items
            if item.status in ("Ready", "Waiting", "Importing")
        }

    def _ask_material_name(self, item: MaterialSourceItem) -> str | None:
        dialog = MaterialNameDialog(
            self,
            item.display_name,
            item.material_name,
            self._existing_names(),
            ENGINE_LABELS[self._current_engine()],
        )
        return dialog.result

    def _handle_drop_paths(self, raw_paths: list[str]) -> None:
        if self.running:
            self.bell()
            messagebox.showinfo(
                "Import in progress",
                "Universal Material Importer is still importing a material. Drop this one again as soon as it finishes.",
                parent=self,
            )
            return
        paths = dropped_material_sources([str(p) for p in raw_paths])
        if not paths:
            sample = ", ".join(Path(str(p)).name for p in raw_paths[:3]) or "that"
            self._log(f"Ignored {sample}: not a material folder or ZIP.", "warn")
            messagebox.showerror(
                "That's not a material pack",
                "Drop a folder containing texture maps (PNG, JPG or PSD) or a material .zip download.\n\n"
                "Good examples: ambientCG ZIPs, Poly Haven ZIPs, FreePBR ZIPs, or a Patina export folder.",
                parent=self,
            )
            return
        if not self._ensure_project():
            self.status_var.set("Choose a project folder, then drop your material again.")
            return

        added = 0
        cancelled = 0
        for raw in paths:
            try:
                item = create_source_item(raw, self._existing_names())
            except Exception as ex:
                self._log(f"Could not add {raw}: {ex}", "err")
                self.status_var.set(f"Could not add {Path(raw).name}: {ex}")
                continue
            name = self._ask_material_name(item)
            if not name:
                cancelled += 1
                self._log(f"Skipped {item.display_name}.", "muted")
                continue
            item.material_name = name
            item.status = "Ready"
            item.detail = ""
            self.items.append(item)
            added += 1
            self._refresh_tree(select_index=len(self.items) - 1)
            self._log(f"Added {name}  ←  {item.display_name}")
            self._update_count()

        if added:
            self.status_var.set(
                f"Starting import of {added} material{'s' if added != 1 else ''}…"
            )
            self._start_pending()
        elif cancelled:
            self.status_var.set("No material imported. Drop it again whenever you're ready.")

    def _browse_folder(self) -> None:
        if self.running:
            return
        if not self._ensure_project():
            return
        folder = filedialog.askdirectory(
            title="Choose a material folder with your texture maps",
            parent=self,
        )
        if folder:
            self._handle_drop_paths([folder])

    def _browse_zip(self) -> None:
        if self.running:
            return
        if not self._ensure_project():
            return
        archives = filedialog.askopenfilenames(
            title="Choose one or more material ZIP files",
            filetypes=[("Material ZIP archives", "*.zip"), ("All files", "*.*")],
            parent=self,
        )
        if archives:
            self._handle_drop_paths(list(archives))

    def _add_preset(self) -> None:
        if self.running:
            return
        if not self._ensure_project():
            self.status_var.set("Choose a project folder, then try a demo material.")
            return
        preset = self.preset_var.get()
        try:
            item = create_preset_item(preset, self._existing_names())
        except Exception as ex:
            messagebox.showerror("Preset error", str(ex), parent=self)
            return
        name = self._ask_material_name(item)
        if not name:
            self._log(f"Skipped demo preset {preset}.", "muted")
            self.status_var.set("No material imported.")
            return
        item.material_name = name
        self.items.append(item)
        self._refresh_tree(select_index=len(self.items) - 1)
        self._log(f"Added demo material {name} (preset: {preset}).")
        self._update_count()
        self.status_var.set("Starting import…")
        self._start_pending()

    def _selected_index(self) -> int | None:
        selection = self.queue_tree.selection()
        if not selection:
            return None
        try:
            return int(selection[0])
        except ValueError:
            return None

    def _refresh_tree(self, select_index: int | None = None) -> None:
        self.queue_tree.delete(*self.queue_tree.get_children())
        for index, item in enumerate(self.items):
            tag = (item.status,) if item.status in ("Done", "Failed", "Importing") else ()
            self.queue_tree.insert(
                "",
                "end",
                iid=str(index),
                values=(item.material_name, item.status, item.source_label),
                tags=tag,
            )
        if select_index is not None and 0 <= select_index < len(self.items):
            iid = str(select_index)
            self.queue_tree.selection_set(iid)
            self.queue_tree.focus(iid)
            self.queue_tree.see(iid)
        elif self.items:
            self.queue_tree.selection_set("0")

    def _update_count(self) -> None:
        count = len(self.items)
        self.count_var.set(f"{count} import{'s' if count != 1 else ''}")

    def _remove_selected(self) -> None:
        if self.running:
            return
        index = self._selected_index()
        if index is None or index >= len(self.items):
            return
        removed = self.items.pop(index)
        next_index = min(index, len(self.items) - 1) if self.items else None
        self._refresh_tree(select_index=next_index)
        self._update_count()
        self.status_var.set(f"Removed {removed.material_name} from the list.")
        self._log(f"Removed {removed.display_name} from the list.", "muted")

    def _clear_sources(self) -> None:
        if self.running or not self.items:
            return
        if not messagebox.askyesno("Clear import list", "Remove all materials from the import list?", parent=self):
            return
        self.items.clear()
        self._refresh_tree()
        self._update_count()
        self.progress.configure(maximum=1, value=0)
        self.status_var.set("List cleared. Drop another material folder or ZIP whenever you're ready.")
        self._log("Cleared the import list.", "muted")

    # ------------------------------------------------------------------- run
    def _dependencies_missing(self) -> list[str]:
        if getattr(sys, "frozen", False):
            return []
        return [
            label
            for module, label in (("numpy", "numpy"), ("PIL", "Pillow"))
            if importlib.util.find_spec(module) is None
        ]

    def _start_pending(self) -> None:
        if self.running:
            return
        engine = self._current_engine()
        project = self.project_var.get().strip().strip('"')
        problem = project_problem(engine, project)
        if problem:
            messagebox.showerror("Choose a project", problem, parent=self)
            self.project_entry.focus_set()
            return
        pending = [i for i, item in enumerate(self.items) if item.status == "Ready"]
        if not pending:
            return
        for index in pending:
            item = self.items[index]
            if item.path is not None and not item.path.exists():
                item.status = "Failed"
                self._log(f"Source no longer exists: {item.path}", "err")
                messagebox.showerror(
                    "Source missing",
                    f"This source no longer exists:\n{item.path}\n\nDrop it again or remove it from the list.",
                    parent=self,
                )
                self._refresh_tree(select_index=index)
                return
        missing = self._dependencies_missing()
        if missing:
            msg = (
                "Missing Python packages: "
                + ", ".join(missing)
                + "\n\nDownload UniversalMaterialImporter.exe from the GitHub release instead, or run:\n\npip install -r requirements.txt"
            )
            self._log(msg, "err")
            messagebox.showerror("Install Python packages first", msg, parent=self)
            return

        jobs: list[tuple[int, MaterialSourceItem, list[str], str]] = []
        try:
            for index in pending:
                item = self.items[index]
                args, cwd = build_generator_arguments(
                    engine,
                    project,
                    item.material_name,
                    source_path=item.path,
                    preset=item.preset or None,
                    force=bool(self.force_var.get()),
                )
                jobs.append((index, item, args, cwd))
        except Exception as ex:
            messagebox.showerror("Could not prepare import", str(ex), parent=self)
            return

        for index in pending:
            self.items[index].status = "Waiting"
            self.items[index].detail = ""
        self._refresh_tree(select_index=jobs[0][0])
        self._set_running(True)
        self.progress.configure(maximum=len(jobs), value=0)
        self.status_var.set(f"Importing 1 of {len(jobs)}…")
        self._log("", None)
        self._log(f"Starting {len(jobs)} material import(s) for {ENGINE_LABELS[engine]}.", "heading")
        if engine == "unity":
            self._log("Unity runs in the background; keep it closed for this project. The first import can take a little longer.", "muted")
        threading.Thread(target=self._worker, args=(engine, jobs), daemon=True).start()

    def _worker(self, engine: str, jobs: list[tuple[int, MaterialSourceItem, list[str], str]]) -> None:
        total = len(jobs)
        failures = 0
        for position, (index, item, args, _cwd) in enumerate(jobs):
            self.msg_queue.put(("status", index, "Importing", f"{position + 1}/{total}"))
            self.msg_queue.put(("line", f"── {item.material_name} ({position + 1}/{total}) ──", "heading"))
            stream = _QueueStream(self.msg_queue)
            rc = 1
            try:
                with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
                    rc = run_engine_generator(engine, args)
            except BaseException:
                stream.write(traceback.format_exc())
                stream.flush()
                rc = 1
            finally:
                stream.flush()
            if rc != 0:
                failures += 1
            self.msg_queue.put(("job_done", index, rc))
            self.msg_queue.put(("progress", position + 1))
        self.msg_queue.put(("all_done", total, failures))

    def _success_tip(self, engine: str) -> str:
        if engine == "unreal":
            return "Open or refresh your Unreal project to see it in the Content Browser."
        if engine == "godot":
            return "Open or refresh your Godot project to see it in the FileSystem dock."
        return "Open Unity again to see it in the Project window."

    def _poll_queue(self) -> None:
        try:
            while True:
                event = self.msg_queue.get_nowait()
                kind = event[0]
                if kind == "line":
                    self._log(event[1], event[2])
                elif kind == "status":
                    _, index, status, detail = event
                    if index < len(self.items):
                        item = self.items[index]
                        item.status = status
                        self._update_tree_row(index)
                        if status == "Importing":
                            self._select_row(index)
                            if detail:
                                done, _sep, total_jobs = detail.partition("/")
                                self.status_var.set(
                                    f"Importing {item.material_name} ({done} of {total_jobs})…"
                                )
                            else:
                                self.status_var.set(f"Importing {item.material_name}…")
                elif kind == "job_done":
                    _, index, rc = event
                    if index < len(self.items):
                        item = self.items[index]
                        if rc == 0:
                            item.status = "Done"
                            item.detail = "Material created successfully."
                            self._log(f"Finished {item.material_name}.", "ok")
                        else:
                            item.status = "Failed"
                            item.detail = f"Import failed (exit code {rc}). Check Activity."
                            self._log(f"{item.material_name} failed (exit code {rc}).", "err")
                        self._update_tree_row(index)
                elif kind == "progress":
                    self.progress.configure(value=event[1])
                elif kind == "all_done":
                    _, total, failures = event
                    self._set_running(False)
                    successes = total - failures
                    self.progress.configure(value=total)
                    engine = self._current_engine()
                    if failures:
                        self.status_var.set(f"Finished with {failures} failed and {successes} created.")
                        self._log(f"Import finished: {successes} succeeded, {failures} failed.", "err")
                        first_failed = next(
                            (i for i, it in enumerate(self.items) if it.status == "Failed"), None
                        )
                        if first_failed is not None:
                            self._select_row(first_failed)
                        messagebox.showwarning(
                            "Some imports failed",
                            f"{successes} of {total} material{'s were' if total != 1 else ' was'} created.\n\n"
                            "Select the red row and check the Activity panel for the reason. "
                            "Common fixes: close Unreal/Unity, or make sure the engine is installed.",
                            parent=self,
                        )
                    else:
                        self.status_var.set(
                            f"Done — {successes} material{'s' if successes != 1 else ''} created. Drop another pack any time."
                        )
                        self._log(f"All {successes} material(s) created successfully.", "ok")
                        messagebox.showinfo(
                            "Material ready",
                            f"{successes} material{'s were' if successes != 1 else ' was'} created.\n\n"
                            + self._success_tip(engine),
                            parent=self,
                        )
        except queue.Empty:
            pass
        try:
            self._poll_job = self.after(80, self._poll_queue)
        except tk.TclError:
            self._poll_job = None

    def _update_tree_row(self, index: int) -> None:
        if not 0 <= index < len(self.items):
            return
        iid = str(index)
        if not self.queue_tree.exists(iid):
            return
        item = self.items[index]
        tags = (item.status,) if item.status in ("Done", "Failed", "Importing") else ()
        self.queue_tree.item(
            iid,
            values=(item.material_name, item.status, item.source_label),
            tags=tags,
        )

    def _select_row(self, index: int) -> None:
        iid = str(index)
        if self.queue_tree.exists(iid):
            self.queue_tree.selection_set(iid)
            self.queue_tree.focus(iid)
            self.queue_tree.see(iid)

    def _set_running(self, running: bool) -> None:
        self.running = running
        for widget in self.edit_widgets:
            try:
                if isinstance(widget, ttk.Combobox):
                    widget.configure(state="disabled" if running else "readonly")
                elif isinstance(widget, RoundedCheckbutton):
                    widget.set_enabled(not running)
                else:
                    widget.configure(state="disabled" if running else "normal")
            except tk.TclError:
                pass

    # -------------------------------------------------------------------- log
    def _log(self, message: str, tag: str | None = None) -> None:
        if not hasattr(self, "log_text"):
            return
        if tag is None:
            lowered = message.lower()
            if "traceback" in lowered or "error" in lowered or "failed" in lowered:
                tag = "err"
            elif "warning" in lowered:
                tag = "warn"
            elif message.startswith("OK:") or "success" in lowered:
                tag = "ok"
            elif message.startswith(("Queued", "Selected", "Renamed", "Removed", "Cleared", "Skipped", "Ignored")):
                tag = "muted"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n", tag or ())
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _on_close(self) -> None:
        if self.running:
            if not messagebox.askyesno(
                "Import in progress",
                "An import is still running. Close Universal Material Importer anyway?",
                parent=self,
            ):
                return
        self.destroy()

    def destroy(self) -> None:
        for attr in ("_poll_job", "_startup_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        if self._native_drop is not None:
            try:
                self._native_drop.uninstall()
            except Exception:
                pass
            self._native_drop = None
        try:
            super().destroy()
        except tk.TclError:
            pass


def run_self_test(report_path: str) -> int:
    """Headless-ish packaging self-test (used by release CI to verify the exe)."""
    report: dict = {
        "ok": False,
        "version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
    }
    try:
        try:
            import tkinterdnd2 as _dnd

            probe = _dnd.TkinterDnD.Tk()
            probe.withdraw()
            probe.update_idletasks()
            report["drag_drop"] = str(probe.TkdndVersion)
            try:
                report["font_loaded"] = FONT_FAMILY in set(tkfont.families(probe))
            except Exception as ex:
                report["font_loaded"] = f"unavailable: {ex}"
            probe.destroy()
        except Exception as ex:
            report["drag_drop"] = f"unavailable: {ex}"

        root = resource_root()
        required_files = [
            root / "assets" / "fonts" / "DidactGothic-Regular.ttf",
            root / "generate_material.py",
            root / "run_material_job.py",
            root / "ue_universal_material_importer.py",
            root / "universal_material_importer_config.json",
            root / "godot" / "generate_material.py",
            root / "godot" / "universal_material_importer_config.json",
            root / "unity" / "generate_material.py",
            root / "unity" / "universal_material_importer_config.json",
            root / "unity" / "Editor" / "UniversalMaterialImporterUnity.cs",
            root / "unity" / "Shaders" / "UniversalMaterialImporterEmissive_URP.shader",
            root / "unity" / "Shaders" / "UniversalMaterialImporterGalaxy_URP.shader",
        ]
        missing_files = [str(path) for path in required_files if not path.is_file()]
        report["missing_files"] = missing_files

        generators: dict[str, object] = {}
        for engine in ("unreal", "godot", "unity"):
            try:
                load_engine_generator(engine)
                generators[engine] = True
            except Exception as ex:
                generators[engine] = f"failed: {ex}"
        report["generators_loaded"] = generators

        with tempfile.TemporaryDirectory(prefix="universal_material_importer_selftest_") as temp:
            project = Path(temp) / "SmokeProject"
            project.mkdir()
            (project / "project.godot").write_text("; Universal Material Importer self-test\n", encoding="utf-8")
            log = io.StringIO()
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                rc = run_engine_generator(
                    "godot",
                    [
                        "--type", "pbr",
                        "--name", "M_UniversalMaterialImporterSmoke",
                        "--preset", "metal",
                        "--texture_res", "64",
                        "--project", str(project),
                        "--no_import",
                        "--quiet",
                    ],
                )
            material = project / "Materials" / "UniversalMaterialImporterSmoke" / "M_UniversalMaterialImporterSmoke.tres"
            report["generator_exit_code"] = rc
            report["material_created"] = material.is_file()
            report["log_tail"] = log.getvalue()[-1200:]

            # Also exercise the external FreePBR Unity PSD path in the packaged build.
            from PIL import Image

            pack = Path(temp) / "GutsUnityPack"
            pack.mkdir()
            Image.new("RGB", (2, 2), (10, 20, 30)).save(pack / "guts_albedo.png")
            Image.new("RGB", (2, 2), (200, 200, 200)).save(pack / "guts_ao.png")
            Image.new("RGB", (2, 2), (100, 100, 100)).save(pack / "guts_height.png")
            Image.new("RGB", (2, 2), (128, 240, 255)).save(pack / "guts_normal-ogl.png")
            header = b"8BPS" + struct.pack(">H6sHIIHH", 1, b"\x00" * 6, 4, 2, 2, 8, 3)
            planes = b"".join(
                bytes(channel)
                for channel in ([0, 64, 128, 192], [0, 0, 0, 0], [0, 0, 0, 0], [255, 191, 128, 0])
            )
            (pack / "guts_metallic.psd").write_bytes(header + struct.pack(">I", 0) * 3 + struct.pack(">H", 0) + planes)
            psd_log = io.StringIO()
            with contextlib.redirect_stdout(psd_log), contextlib.redirect_stderr(psd_log):
                psd_rc = run_engine_generator(
                    "godot",
                    [
                        "--type", "pbr",
                        "--name", "M_GutsPsd",
                        "--textures_dir", str(pack),
                        "--project", str(project),
                        "--no_import",
                        "--quiet",
                    ],
                )
            psd_material = project / "Materials" / "GutsPsd" / "M_GutsPsd.tres"
            psd_orm = project / "Materials" / "GutsPsd" / "T_M_GutsPsd_ORM.png"
            psd_ok = False
            if psd_rc == 0 and psd_material.is_file() and psd_orm.is_file():
                with Image.open(psd_orm) as orm_image:
                    psd_ok = orm_image.convert("RGB").getpixel((0, 0)) == (200, 0, 0)
            report["freepbr_psd_exit_code"] = psd_rc
            report["freepbr_psd_ok"] = psd_ok
            report["ok"] = bool(
                rc == 0
                and material.is_file()
                and psd_ok
                and not missing_files
                and (report.get("font_loaded") is True or os.name != "nt")
                and all(value is True for value in generators.values())
            )
    except Exception:
        report["error"] = traceback.format_exc()

    out = Path(report_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in args:
        index = args.index("--self-test")
        report_path = args[index + 1] if index + 1 < len(args) else str(Path(tempfile.gettempdir()) / "universal_material_importer_selftest.json")
        return run_self_test(report_path)
    sources = dropped_material_sources(args)
    app = UniversalMaterialImporterApp(auto_prompt=not sources, initial_sources=sources)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
