#!/usr/bin/env python3
"""MaterialGen — one-click PBR material importer for Unreal, Godot and Unity.

Double-click MaterialGen.bat (Windows) or run ``python MaterialGen_GUI.py``.
Choose an engine project, queue any number of downloaded material folders or
ZIPs (ambientCG, Poly Haven, FreePBR, Patina, etc.), then press Import.
"""
from __future__ import annotations

import importlib.util
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from materialgen_gui_core import (
    ENGINE_LABELS,
    HINTS,
    LABEL_TO_ENGINE,
    PRESETS,
    MaterialSourceItem,
    build_generator_command,
    create_preset_item,
    create_source_item,
    detect_engine,
    dropped_material_sources,
    project_problem,
    resolve_project_folder,
    sanitize_material_name,
)

TOOL_DIR = Path(__file__).resolve().parent

if os.name == "nt":
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

# Palette
BG = "#f3f5f9"
CARD = "#ffffff"
BORDER = "#dde3ec"
INK = "#142033"
MUTED = "#64748b"
SUBTLE = "#f8fafc"
NAVY = "#0f172a"
NAVY_SOFT = "#1e293b"
ACCENT = "#4f46e5"
ACCENT_DARK = "#4338ca"
ACCENT_SOFT = "#eef2ff"
SUCCESS = "#059669"
DANGER = "#dc2626"
DANGER_SOFT = "#fef2f2"


class MaterialGenApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MaterialGen — One-Click Material Importer")
        width = max(900, min(1140, self.winfo_screenwidth() - 80))
        height = max(680, min(900, self.winfo_screenheight() - 110))
        self.geometry(f"{width}x{height}")
        self.minsize(880, 680)
        self.configure(bg=BG)
        self.font_family = "Segoe UI" if os.name == "nt" else "Helvetica"
        self.mono_family = "Cascadia Mono" if os.name == "nt" else "Courier"
        icon_path = TOOL_DIR / "assets" / "materialgen.ico"
        if os.name == "nt" and icon_path.is_file():
            try:
                self.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass

        self.items: list[MaterialSourceItem] = []
        self.running = False
        self.msg_queue: queue.Queue = queue.Queue()
        self.edit_widgets: list[tk.Widget] = []

        self.engine_var = tk.StringVar(value=ENGINE_LABELS["unreal"])
        self.project_var = tk.StringVar()
        self.hint_var = tk.StringVar(value=HINTS["unreal"])
        self.preset_var = tk.StringVar(value=PRESETS[0])
        self.force_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Ready — choose a project and add material sources.")
        self.detail_var = tk.StringVar(
            value="Tip: select a material for details. Double-click to rename. Drag folders or ZIPs onto MaterialGen.bat to queue them."
        )
        self.count_var = tk.StringVar(value="0 materials queued")

        self._configure_style()
        self._build_ui()
        self._bind_events()
        self._on_engine_change()
        self._log("Welcome to MaterialGen.", "heading")
        self._log("1. Choose your project.   2. Add folders, ZIPs or a preset.   3. Press Import Materials.")
        self._log("Tip: you can also drag material folders or ZIPs onto MaterialGen.bat.", "muted")
        self._poll_job: str | None = self.after(80, self._poll_queue)

    # ------------------------------------------------------------------ style
    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        ff = self.font_family
        style.configure(".", font=(ff, 10))
        style.configure("App.TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD, foreground=INK, font=(ff, 10))
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=(ff, 9))
        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#ffffff",
            bordercolor=ACCENT,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            focusthickness=0,
            padding=(18, 10),
            font=(ff, 10, "bold"),
            relief="flat",
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", "#c7d2fe"), ("pressed", ACCENT_DARK), ("active", ACCENT_DARK)],
            foreground=[("disabled", "#ffffff")],
        )
        style.configure(
            "Soft.TButton",
            background=ACCENT_SOFT,
            foreground=ACCENT_DARK,
            bordercolor=ACCENT_SOFT,
            lightcolor=ACCENT_SOFT,
            darkcolor=ACCENT_SOFT,
            focusthickness=0,
            padding=(11, 7),
            font=(ff, 9, "bold"),
            relief="flat",
        )
        style.map(
            "Soft.TButton",
            background=[("disabled", "#f1f5f9"), ("pressed", "#dfe5ff"), ("active", "#e0e7ff")],
            foreground=[("disabled", "#94a3b8")],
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
            background=[("disabled", SUBTLE), ("pressed", "#e2e8f0"), ("active", "#f1f5f9")],
            foreground=[("disabled", "#94a3b8")],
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
            foreground=[("disabled", "#94a3a8")],
        )
        style.configure(
            "App.TEntry",
            fieldbackground="#ffffff",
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
            fieldbackground="#ffffff",
            background="#ffffff",
            foreground=INK,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            arrowcolor=MUTED,
            padding=(7, 6),
        )
        style.map(
            "App.TCombobox",
            fieldbackground=[("readonly", "#ffffff"), ("disabled", SUBTLE)],
            foreground=[("disabled", MUTED)],
            bordercolor=[("focus", ACCENT)],
        )
        style.configure(
            "Card.TCheckbutton",
            background=CARD,
            foreground=INK,
            font=(ff, 10),
            focuscolor=CARD,
        )
        style.map("Card.TCheckbutton", background=[("active", CARD)])
        style.configure(
            "Queue.Treeview",
            background="#ffffff",
            fieldbackground="#ffffff",
            foreground=INK,
            rowheight=31,
            borderwidth=0,
            font=(ff, 10),
        )
        style.configure(
            "Queue.Treeview.Heading",
            background=SUBTLE,
            foreground=MUTED,
            font=(ff, 9, "bold"),
            relief="flat",
            padding=(8, 7),
            borderwidth=0,
        )
        style.map(
            "Queue.Treeview",
            background=[("selected", ACCENT_SOFT)],
            foreground=[("selected", ACCENT_DARK)],
        )
        style.configure(
            "App.Horizontal.TProgressbar",
            troughcolor="#e5eaf2",
            background=ACCENT,
            bordercolor="#e5eaf2",
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=8,
        )

    # --------------------------------------------------------------------- ui
    def _build_ui(self) -> None:
        self._build_header()
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=(16, 14))

        top = tk.Frame(body, bg=BG)
        top.pack(fill="x")
        self._build_project_card(top)
        self._build_options_card(top)
        self._build_sources_card(body)
        self._build_action_bar(body)
        self._build_log_card(body)

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=NAVY, height=98)
        header.pack(fill="x")
        header.pack_propagate(False)

        inner = tk.Frame(header, bg=NAVY)
        inner.pack(fill="both", expand=True, padx=24, pady=16)
        left = tk.Frame(inner, bg=NAVY)
        left.pack(side="left", fill="y")

        logo = tk.Label(
            left,
            text="M",
            bg=ACCENT,
            fg="#ffffff",
            font=(self.font_family, 20, "bold"),
            width=2,
            height=1,
        )
        logo.pack(side="left", padx=(0, 13), pady=2)

        titles = tk.Frame(left, bg=NAVY)
        titles.pack(side="left")
        tk.Label(
            titles,
            text="MaterialGen",
            bg=NAVY,
            fg="#ffffff",
            font=(self.font_family, 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            titles,
            text="One-click material importer for Unreal, Godot & Unity",
            bg=NAVY,
            fg="#a5b4fc",
            font=(self.font_family, 10),
        ).pack(anchor="w", pady=(1, 0))

        tk.Label(
            inner,
            text="UNREAL  ·  GODOT  ·  UNITY",
            bg=NAVY_SOFT,
            fg="#c7d2fe",
            font=(self.font_family, 8, "bold"),
            padx=13,
            pady=7,
        ).pack(side="right", anchor="center")

    @staticmethod
    def _card(parent: tk.Widget, **kwargs) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=CARD,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
            highlightthickness=1,
            **kwargs,
        )

    def _step_heading(self, parent: tk.Widget, number: str, title: str, subtitle: str) -> None:
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x")
        badge = tk.Label(
            row,
            text=number,
            bg=ACCENT_SOFT,
            fg=ACCENT_DARK,
            font=(self.font_family, 9, "bold"),
            width=3,
            pady=4,
        )
        badge.pack(side="left", padx=(0, 9))
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=title, bg=CARD, fg=INK, font=(self.font_family, 12, "bold")).pack(anchor="w")
        tk.Label(text, text=subtitle, bg=CARD, fg=MUTED, font=(self.font_family, 9)).pack(
            anchor="w", pady=(1, 0)
        )

    def _build_project_card(self, parent: tk.Widget) -> None:
        card = self._card(parent)
        card.pack(side="left", fill="both", expand=True, padx=(0, 7))
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=14)

        self._step_heading(inner, "1", "Choose your project", "MaterialGen detects the engine from the project folder.")

        row = tk.Frame(inner, bg=CARD)
        row.pack(fill="x", pady=(13, 0))
        tk.Label(row, text="Engine", bg=CARD, fg=MUTED, font=(self.font_family, 9)).pack(anchor="w")
        controls = tk.Frame(inner, bg=CARD)
        controls.pack(fill="x", pady=(5, 0))

        self.engine_box = ttk.Combobox(
            controls,
            textvariable=self.engine_var,
            values=list(LABEL_TO_ENGINE.keys()),
            state="readonly",
            width=18,
            style="App.TCombobox",
        )
        self.engine_box.pack(side="left", padx=(0, 8))
        self.project_entry = ttk.Entry(controls, textvariable=self.project_var, style="App.TEntry")
        self.project_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.browse_button = ttk.Button(
            controls, text="Browse…", command=self._browse_project, style="Soft.TButton"
        )
        self.browse_button.pack(side="left")
        self.edit_widgets.extend([self.engine_box, self.project_entry, self.browse_button])

        self.hint_label = tk.Label(
            inner,
            textvariable=self.hint_var,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            justify="left",
            anchor="w",
            wraplength=560,
        )
        self.hint_label.pack(fill="x", pady=(8, 0))

    def _build_options_card(self, parent: tk.Widget) -> None:
        card = self._card(parent, width=300)
        card.pack(side="right", fill="y", padx=(7, 0))
        card.pack_propagate(False)
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=14)
        self._step_heading(inner, "2", "Options", "Sensible defaults are already set.")
        self.force_check = ttk.Checkbutton(
            inner,
            text="Replace materials with the same name",
            variable=self.force_var,
            style="Card.TCheckbutton",
        )
        self.force_check.pack(anchor="w", pady=(15, 6))
        tk.Label(
            inner,
            text="Maps are packed, missing AO becomes white, and normals are converted for your engine automatically.",
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            justify="left",
            wraplength=255,
        ).pack(anchor="w", pady=(2, 0))
        self.edit_widgets.append(self.force_check)

    def _build_sources_card(self, parent: tk.Widget) -> None:
        card = self._card(parent)
        card.pack(fill="both", expand=False, pady=(14, 0))
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=14)

        heading_row = tk.Frame(inner, bg=CARD)
        heading_row.pack(fill="x")
        left = tk.Frame(heading_row, bg=CARD)
        left.pack(side="left", fill="x", expand=True)
        self._step_heading(
            left,
            "3",
            "Add material packages",
            "Folder, ZIP, Patina export, or preset — mix as many as you like.",
        )
        tk.Label(
            heading_row,
            textvariable=self.count_var,
            bg=ACCENT_SOFT,
            fg=ACCENT_DARK,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="right", anchor="n")

        toolbar = tk.Frame(inner, bg=CARD)
        toolbar.pack(fill="x", pady=(13, 9))
        self.add_folder_button = ttk.Button(
            toolbar, text="+ Add Folder…", command=self._browse_folder, style="Soft.TButton"
        )
        self.add_folder_button.pack(side="left", padx=(0, 6))
        self.add_zip_button = ttk.Button(
            toolbar, text="+ Add ZIPs…", command=self._browse_zip, style="Soft.TButton"
        )
        self.add_zip_button.pack(side="left", padx=(0, 12))

        tk.Label(toolbar, text="or preset", bg=CARD, fg=MUTED, font=(self.font_family, 9)).pack(
            side="left", padx=(0, 5)
        )
        self.preset_box = ttk.Combobox(
            toolbar,
            textvariable=self.preset_var,
            values=list(PRESETS),
            state="readonly",
            width=11,
            style="App.TCombobox",
        )
        self.preset_box.pack(side="left", padx=(0, 5))
        self.add_preset_button = ttk.Button(
            toolbar, text="+ Add Preset", command=self._add_preset, style="Ghost.TButton"
        )
        self.add_preset_button.pack(side="left")

        self.clear_button = ttk.Button(
            toolbar, text="Clear", command=self._clear_sources, style="Danger.TButton"
        )
        self.clear_button.pack(side="right")
        self.remove_button = ttk.Button(
            toolbar, text="Remove", command=self._remove_selected, style="Ghost.TButton"
        )
        self.remove_button.pack(side="right", padx=(0, 6))
        self.rename_button = ttk.Button(
            toolbar, text="Rename", command=self._rename_selected, style="Ghost.TButton"
        )
        self.rename_button.pack(side="right", padx=(0, 6))
        self.edit_widgets.extend(
            [
                self.add_folder_button,
                self.add_zip_button,
                self.preset_box,
                self.add_preset_button,
                self.rename_button,
                self.remove_button,
                self.clear_button,
            ]
        )

        tree_frame = tk.Frame(inner, bg=CARD)
        tree_frame.pack(fill="both", expand=True)
        columns = ("name", "type", "status", "source")
        self.queue_tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            height=5,
            style="Queue.Treeview",
            selectmode="browse",
        )
        self.queue_tree.heading("name", text="MATERIAL NAME", anchor="w")
        self.queue_tree.heading("type", text="TYPE", anchor="w")
        self.queue_tree.heading("status", text="STATUS", anchor="w")
        self.queue_tree.heading("source", text="SOURCE", anchor="w")
        self.queue_tree.column("name", width=170, minwidth=120, anchor="w")
        self.queue_tree.column("type", width=78, minwidth=65, anchor="w", stretch=False)
        self.queue_tree.column("status", width=112, minwidth=90, anchor="w", stretch=False)
        self.queue_tree.column("source", width=520, minwidth=220, anchor="w")
        self.queue_tree.tag_configure("Done", foreground=SUCCESS)
        self.queue_tree.tag_configure("Failed", foreground=DANGER)
        self.queue_tree.tag_configure("Importing", foreground=ACCENT_DARK)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.queue_tree.yview)
        self.queue_tree.configure(yscrollcommand=scroll.set)
        self.queue_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.edit_widgets.append(self.queue_tree)

        tk.Label(
            inner,
            textvariable=self.detail_var,
            bg=CARD,
            fg=MUTED,
            font=(self.font_family, 9),
            anchor="w",
        ).pack(fill="x", pady=(7, 0))

    def _build_action_bar(self, parent: tk.Widget) -> None:
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(12, 8))
        left = tk.Frame(bar, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            textvariable=self.status_var,
            bg=BG,
            fg=INK,
            font=(self.font_family, 10, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.progress = ttk.Progressbar(
            left, style="App.Horizontal.TProgressbar", mode="determinate", maximum=1, value=0
        )
        self.progress.pack(fill="x", pady=(7, 0), padx=(0, 28))
        self.run_button = ttk.Button(
            bar, text="Import Materials  →", command=self._start_run, style="Primary.TButton"
        )
        self.run_button.pack(side="right", padx=(16, 0))
        self.edit_widgets.append(self.run_button)

    def _build_log_card(self, parent: tk.Widget) -> None:
        card = tk.Frame(
            parent,
            bg=NAVY,
            highlightbackground="#1e293b",
            highlightcolor="#1e293b",
            highlightthickness=1,
        )
        card.pack(fill="both", expand=True)
        top = tk.Frame(card, bg=NAVY)
        top.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(
            top, text="Activity", bg=NAVY, fg="#e2e8f0", font=(self.font_family, 9, "bold")
        ).pack(side="left")
        tk.Button(
            top,
            text="Clear",
            command=self._clear_log,
            bg=NAVY_SOFT,
            fg="#cbd5e1",
            activebackground="#334155",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            font=(self.font_family, 8),
            padx=8,
            pady=2,
            cursor="hand2",
        ).pack(side="right")

        text_frame = tk.Frame(card, bg=NAVY)
        text_frame.pack(fill="both", expand=True, padx=(14, 6), pady=(0, 10))
        self.log_text = tk.Text(
            text_frame,
            bg=NAVY,
            fg="#dbeafe",
            insertbackground="#ffffff",
            relief="flat",
            bd=0,
            wrap="word",
            height=8,
            font=(self.mono_family, 9),
            padx=2,
            pady=2,
            state="disabled",
        )
        scroll = tk.Scrollbar(
            text_frame,
            orient="vertical",
            command=self.log_text.yview,
            bg=NAVY_SOFT,
            troughcolor=NAVY,
            activebackground="#475569",
            relief="flat",
            bd=0,
        )
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.log_text.tag_configure("ok", foreground="#6ee7b7")
        self.log_text.tag_configure("err", foreground="#fca5a5")
        self.log_text.tag_configure("warn", foreground="#fcd34d")
        self.log_text.tag_configure("heading", foreground="#c7d2fe", font=(self.mono_family, 9, "bold"))
        self.log_text.tag_configure("muted", foreground="#94a3b8")

    # ----------------------------------------------------------------- events
    def _bind_events(self) -> None:
        self.engine_box.bind("<<ComboboxSelected>>", lambda _e: self._on_engine_change())
        self.queue_tree.bind("<<TreeviewSelect>>", lambda _e: self._show_selected_detail())
        self.queue_tree.bind("<Double-1>", lambda _e: self._rename_selected())
        self.queue_tree.bind("<Delete>", lambda _e: self._remove_selected())
        self.project_var.trace_add("write", lambda *_args: self._preview_project_detection())
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _preview_project_detection(self) -> None:
        raw = self.project_var.get().strip().strip('"')
        if not raw:
            self.hint_var.set(HINTS[self._current_engine()])
            return
        detected = detect_engine(raw)
        if detected:
            label = ENGINE_LABELS[detected]
            if detected != self._current_engine():
                self.hint_var.set(f"Looks like {label}. Select {label} from the engine menu.")
            else:
                self.hint_var.set(f"{label} project detected. Ready to import.")
        elif Path(raw).expanduser().exists():
            self.hint_var.set(
                "Couldn't detect the engine there. Choose the folder with your .uproject, project.godot or Unity Assets."
            )

    def _current_engine(self) -> str:
        return LABEL_TO_ENGINE.get(self.engine_var.get(), "unreal")

    def _on_engine_change(self) -> None:
        engine = self._current_engine()
        if not self.project_var.get().strip():
            self.hint_var.set(HINTS[engine])
        else:
            self._preview_project_detection()

    def _browse_project(self) -> None:
        folder = filedialog.askdirectory(title="Choose your Unreal, Godot or Unity project folder")
        if not folder:
            return
        selected = Path(folder).resolve()
        detected, root = resolve_project_folder(selected)
        if detected:
            self.project_var.set(str(root))
            self.engine_var.set(ENGINE_LABELS[detected])
            self.hint_var.set(f"{ENGINE_LABELS[detected]} project detected. Ready to import.")
            if root != selected:
                self._log(f"Using {ENGINE_LABELS[detected]} project root: {root}", "ok")
            else:
                self._log(f"Selected {ENGINE_LABELS[detected]} project: {root}", "ok")
        else:
            self.project_var.set(str(selected))
            self.hint_var.set("Couldn't detect the engine. Pick it from the menu, or choose the project root folder.")

    # ----------------------------------------------------------------- queue
    def _existing_names(self, skip_index: int | None = None) -> set[str]:
        return {item.material_name for i, item in enumerate(self.items) if i != skip_index}

    def _add_source_paths(self, paths: list[str], quiet: bool = False) -> None:
        if self.running:
            return
        existing_paths = {str(item.path).lower() for item in self.items if item.path is not None}
        added = 0
        for raw in paths:
            try:
                candidate_path = Path(raw).expanduser().resolve()
                if str(candidate_path).lower() in existing_paths:
                    if not quiet:
                        self.status_var.set(f"Already in the queue: {candidate_path.name}")
                    continue
                item = create_source_item(candidate_path, self._existing_names())
                self.items.append(item)
                existing_paths.add(str(candidate_path).lower())
                added += 1
            except Exception as ex:
                self._log(f"Could not add {raw}: {ex}", "err")
                self.status_var.set(f"Could not add {Path(raw).name}: {ex}")
        if added:
            self._refresh_tree(select_index=len(self.items) - 1)
            self.status_var.set(
                f"Added {added} material source{'s' if added != 1 else ''}. Press Import Materials when ready."
            )
            if not quiet:
                for item in self.items[-added:]:
                    self._log(f"Queued {item.material_name}  ←  {item.source_label}")
        self._update_count()

    def _browse_folder(self) -> None:
        if self.running:
            return
        folder = filedialog.askdirectory(title="Choose a material folder (ZIPs can be added together below)")
        if folder:
            self._add_source_paths([folder])

    def _browse_zip(self) -> None:
        if self.running:
            return
        archives = filedialog.askopenfilenames(
            title="Choose one or more material ZIP files",
            filetypes=[("Material ZIP archives", "*.zip"), ("All files", "*.*")],
        )
        if archives:
            self._add_source_paths(list(archives))

    def _add_preset(self) -> None:
        if self.running:
            return
        preset = self.preset_var.get()
        try:
            item = create_preset_item(preset, self._existing_names())
        except Exception as ex:
            messagebox.showerror("Preset error", str(ex), parent=self)
            return
        self.items.append(item)
        self._refresh_tree(select_index=len(self.items) - 1)
        self.status_var.set(f"Added preset {preset}. Press Import Materials when ready.")
        self._log(f"Queued built-in preset {item.material_name} ({preset}).")
        self._update_count()

    def _selected_index(self) -> int | None:
        selection = self.queue_tree.selection()
        if not selection:
            return None
        try:
            return int(selection[0])
        except ValueError:
            return None

    def _show_selected_detail(self) -> None:
        index = self._selected_index()
        if index is None or index >= len(self.items):
            return
        item = self.items[index]
        suffix = f"   ·   {item.status}" + (f"   ·   {item.detail}" if item.detail else "")
        self.detail_var.set(f"{item.material_name}   ·   {item.source_label}{suffix}")

    def _refresh_tree(self, select_index: int | None = None) -> None:
        self.queue_tree.delete(*self.queue_tree.get_children())
        for index, item in enumerate(self.items):
            self.queue_tree.insert(
                "",
                "end",
                iid=str(index),
                values=(item.material_name, item.type_label, item.status, item.source_label),
                tags=(item.status,) if item.status in ("Done", "Failed", "Importing") else (),
            )
        if select_index is not None and 0 <= select_index < len(self.items):
            iid = str(select_index)
            self.queue_tree.selection_set(iid)
            self.queue_tree.focus(iid)
            self.queue_tree.see(iid)
            self._show_selected_detail()
        elif self.items:
            self.queue_tree.selection_set("0")
            self._show_selected_detail()
        else:
            self.detail_var.set(
                "Tip: select a material for details. Double-click to rename. Drag folders or ZIPs onto MaterialGen.bat to queue them."
            )

    def _update_count(self) -> None:
        count = len(self.items)
        self.count_var.set(f"{count} material{'s' if count != 1 else ''} queued")

    def _remove_selected(self) -> None:
        if self.running:
            return
        index = self._selected_index()
        if index is None:
            return
        removed = self.items.pop(index)
        next_index = min(index, len(self.items) - 1) if self.items else None
        self._refresh_tree(select_index=next_index)
        self._update_count()
        self.status_var.set(f"Removed {removed.material_name}.")
        self._log(f"Removed {removed.display_name} from the queue.", "muted")

    def _clear_sources(self) -> None:
        if self.running or not self.items:
            return
        if not messagebox.askyesno("Clear queue", "Remove all materials from the queue?", parent=self):
            return
        self.items.clear()
        self._refresh_tree()
        self._update_count()
        self.progress.configure(maximum=1, value=0)
        self.status_var.set("Queue cleared. Add a folder, ZIP or preset to begin.")
        self._log("Cleared the material queue.", "muted")

    def _rename_selected(self) -> None:
        if self.running:
            return
        index = self._selected_index()
        if index is None:
            return
        item = self.items[index]
        raw = simpledialog.askstring(
            "Rename material",
            f"Material name for {item.display_name}:",
            initialvalue=item.material_name,
            parent=self,
        )
        if raw is None:
            return
        name = sanitize_material_name(raw)
        if not name or name in ("M_", "MI_"):
            messagebox.showerror(
                "Invalid name", "Use letters, numbers and underscores, for example M_MyMaterial.", parent=self
            )
            return
        if name in self._existing_names(skip_index=index):
            messagebox.showerror(
                "Name already used", f"Another queued material is already named {name}. Pick a unique name.", parent=self
            )
            return
        item.material_name = name
        self._refresh_tree(select_index=index)
        self._log(f"Renamed {item.display_name} to {name}.")

    # ------------------------------------------------------------------- run
    def _dependencies_missing(self) -> list[str]:
        return [
            label
            for module, label in (("numpy", "numpy"), ("PIL", "Pillow"))
            if importlib.util.find_spec(module) is None
        ]

    def _start_run(self) -> None:
        if self.running:
            return
        engine = self._current_engine()
        project = self.project_var.get().strip().strip('"')
        problem = project_problem(engine, project)
        if problem:
            messagebox.showerror("Choose a project", problem, parent=self)
            self.project_entry.focus_set()
            return
        if not self.items:
            messagebox.showerror(
                "Add a material first",
                "Add a material folder or ZIP, or choose a built-in preset from the menu.",
                parent=self,
            )
            return
        names = [item.material_name for item in self.items]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            messagebox.showerror(
                "Duplicate names",
                "Each queued material needs a unique name. Rename the duplicate: " + ", ".join(duplicates),
                parent=self,
            )
            return
        for item in self.items:
            if item.path is not None and not item.path.exists():
                messagebox.showerror(
                    "Source missing",
                    f"This source no longer exists:\n{item.path}\n\nRemove it from the queue or restore the file.",
                    parent=self,
                )
                return

        missing = self._dependencies_missing()
        if missing:
            msg = (
                "Missing Python packages: "
                + ", ".join(missing)
                + "\n\nOpen a terminal and run:\n\npip install numpy Pillow"
            )
            self._log(msg, "err")
            messagebox.showerror("Install Python packages first", msg, parent=self)
            return

        commands: list[tuple[MaterialSourceItem, list[str], str]] = []
        try:
            for item in self.items:
                cmd, cwd = build_generator_command(
                    engine,
                    project,
                    item.material_name,
                    source_path=item.path,
                    preset=item.preset or None,
                    force=bool(self.force_var.get()),
                )
                commands.append((item, cmd, cwd))
        except Exception as ex:
            messagebox.showerror("Could not prepare import", str(ex), parent=self)
            return

        for item in self.items:
            item.status = "Ready"
            item.detail = ""
        self._refresh_tree(select_index=0)
        self._set_running(True)
        self.progress.configure(maximum=len(commands), value=0)
        self.status_var.set(f"Importing 1 of {len(commands)}…")
        self._log("", None)
        self._log(f"Starting {len(commands)} material import(s) for {ENGINE_LABELS[engine]}.", "heading")
        if engine == "unity":
            self._log("Unity runs in the background; the first import can take a little longer.", "muted")

        threading.Thread(target=self._worker, args=(commands,), daemon=True).start()

    def _worker(self, commands: list[tuple[MaterialSourceItem, list[str], str]]) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        completed = 0
        failures = 0
        total = len(commands)
        for index, (item, cmd, cwd) in enumerate(commands):
            self.msg_queue.put(("status", index, "Importing", ""))
            self.msg_queue.put(("line", f"── {item.material_name} ({index + 1}/{total}) ──", "heading"))
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=cwd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    text=True,
                    errors="replace",
                    creationflags=flags,
                )
                try:
                    if proc.stdout is not None:
                        for line in proc.stdout:
                            clean = line.rstrip()
                            if clean:
                                self.msg_queue.put(("line", clean, None))
                    rc = proc.wait()
                finally:
                    if proc.stdout is not None:
                        proc.stdout.close()
            except Exception as ex:
                failures += 1
                self.msg_queue.put(("line", f"ERROR: {ex}", "err"))
                self.msg_queue.put(("job_done", index, 1))
                self.msg_queue.put(("progress", index + 1))
                continue
            completed += 1
            if rc != 0:
                failures += 1
            self.msg_queue.put(("job_done", index, rc))
            self.msg_queue.put(("progress", index + 1))
        self.msg_queue.put(("all_done", total, failures))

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
                        item.detail = detail
                        self._update_tree_row(index)
                        if status == "Importing":
                            self._select_row(index)
                            self.status_var.set(
                                f"Importing {item.material_name} ({index + 1} of {len(self.items)})…"
                            )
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
                            item.detail = f"Import failed (exit code {rc}). Check Activity above."
                            self._log(f"{item.material_name} failed (exit code {rc}).", "err")
                        self._update_tree_row(index)
                elif kind == "progress":
                    self.progress.configure(value=event[1])
                elif kind == "all_done":
                    _, total, failures = event
                    self._set_running(False)
                    successes = total - failures
                    self.progress.configure(value=total)
                    if failures:
                        self.status_var.set(f"Finished with {failures} failed and {successes} created.")
                        self._log(f"Batch finished: {successes} succeeded, {failures} failed.", "err")
                        messagebox.showwarning(
                            "Some imports failed",
                            f"{successes} of {total} materials were created.\n\nSelect a failed row and check the Activity log for details.",
                            parent=self,
                        )
                    else:
                        self.status_var.set(f"Done — {successes} material{'s' if successes != 1 else ''} created.")
                        self._log(f"All {successes} material(s) created successfully.", "ok")
                        messagebox.showinfo(
                            "Materials ready",
                            f"{successes} material{'s were' if successes != 1 else ' was'} created.\n\nOpen or refresh your project in {self.engine_var.get()} to see {'them' if successes != 1 else 'it'}.",
                            parent=self,
                        )
        except queue.Empty:
            pass
        self._poll_job = self.after(80, self._poll_queue)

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
            values=(item.material_name, item.type_label, item.status, item.source_label),
            tags=tags,
        )
        if self.queue_tree.selection() == (iid,):
            self._show_selected_detail()

    def _select_row(self, index: int) -> None:
        iid = str(index)
        if self.queue_tree.exists(iid):
            self.queue_tree.selection_set(iid)
            self.queue_tree.focus(iid)
            self.queue_tree.see(iid)
            self._show_selected_detail()

    def _set_running(self, running: bool) -> None:
        self.running = running
        for widget in self.edit_widgets:
            try:
                if isinstance(widget, ttk.Combobox):
                    widget.configure(state="disabled" if running else "readonly")
                else:
                    widget.configure(state="disabled" if running else "normal")
            except tk.TclError:
                pass
        self.run_button.configure(text="Importing…" if running else "Import Materials  →")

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
            elif message.startswith(("Queued", "Selected", "Renamed", "Removed", "Cleared")):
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
                "An import is still running. Close MaterialGen anyway?",
                parent=self,
            ):
                return
        self.destroy()

    def destroy(self) -> None:
        job = getattr(self, "_poll_job", None)
        if job:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
            self._poll_job = None
        super().destroy()


def main(argv: list[str] | None = None) -> int:
    app = MaterialGenApp()
    sources = dropped_material_sources(list(sys.argv[1:] if argv is None else argv))
    if sources:
        app._add_source_paths(sources, quiet=True)
        app._log(f"Loaded {len(sources)} dropped material source(s). Choose a project to import.", "heading")
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
