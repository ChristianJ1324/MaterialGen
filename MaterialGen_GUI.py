#!/usr/bin/env python3
"""Super simple MaterialGen GUI.

Pick your project folder, pick a maps folder (or a preset), type a name and
hit Create Material. No terminal commands needed.

Run with: python MaterialGen_GUI.py   (or double-click MaterialGen.bat on Windows)
"""
from __future__ import annotations

import importlib.util
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from material_sources import default_material_name

TOOL_DIR = Path(__file__).resolve().parent

ENGINE_LABELS = {
    "unreal": "Unreal Engine 5",
    "godot": "Godot 4",
    "unity": "Unity",
}
LABEL_TO_ENGINE = {v: k for k, v in ENGINE_LABELS.items()}
PRESETS = ("concrete", "brick", "metal", "wood", "asphalt", "plaster")
HINTS = {
    "unreal": "Pick the folder that has your .uproject file. Tip: close your Unreal project first.",
    "godot": "Pick the folder that has your project.godot file.",
    "unity": "Pick the folder that has your Assets folder. Tip: close Unity for that project first.",
}


def detect_engine(folder: Path) -> str:
    if not folder.is_dir():
        return ""
    if any(folder.glob("*.uproject")):
        return "unreal"
    if (folder / "project.godot").is_file():
        return "godot"
    if (folder / "Assets").is_dir() and (folder / "ProjectSettings").is_dir():
        return "unity"
    return ""


def find_uproject(folder: Path) -> Path | None:
    found = sorted(folder.glob("*.uproject"))
    return found[0] if found else None


def make_material_name(folder_text: str) -> str:
    return default_material_name(folder_text)


def _python_exe() -> str:
    # When launched with pythonw.exe on Windows, use nearby python.exe so we
    # can capture console output from the engine workflow scripts.
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def build_command(engine: str, project_dir: str, name: str, maps_dir: str, preset: str, force: bool) -> tuple[list[str], str]:
    project = Path(project_dir).expanduser().resolve()
    if engine == "unreal":
        script = TOOL_DIR / "generate_material.py"
        uproject = find_uproject(project)
        if uproject is None:
            raise ValueError("No .uproject file found in that folder. Pick your Unreal project folder (the one with the .uproject file).")
        args = [str(script), "--type", "pbr", "--name", name, "--project", str(uproject)]
    elif engine == "godot":
        script = TOOL_DIR / "godot" / "generate_material.py"
        args = [str(script), "--type", "pbr", "--name", name, "--project", str(project)]
    elif engine == "unity":
        script = TOOL_DIR / "unity" / "generate_material.py"
        args = [str(script), "--type", "pbr", "--name", name, "--project", str(project)]
    else:
        raise ValueError("Pick an engine first.")

    if not script.is_file():
        raise ValueError(f"Could not find {script}. Keep the whole MaterialGen folder together.")

    if maps_dir:
        args += ["--textures_dir", str(Path(maps_dir).expanduser().resolve())]
    else:
        args += ["--preset", preset]
    if force:
        args += ["--force"]
    return [_python_exe(), *args], str(project)


class MaterialGenApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MaterialGen - easy material import")
        self.geometry("700x640")
        self.minsize(620, 560)
        self.running = False
        self.msg_queue: queue.Queue = queue.Queue()

        self.engine_var = tk.StringVar(value=ENGINE_LABELS["unreal"])
        self.project_var = tk.StringVar()
        self.detect_var = tk.StringVar(value="Pick your project folder and I'll guess the engine.")
        self.name_var = tk.StringVar(value="")
        self.source_var = tk.StringVar(value="maps")
        self.maps_var = tk.StringVar()
        self.preset_var = tk.StringVar(value="concrete")
        self.force_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Ready.")

        self._build_ui()
        self._on_engine_change()
        self.after(100, self._poll_queue)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}

        intro = ttk.Label(
            self,
            text="Turns a folder of material maps into a ready-to-use material in Unreal, Godot or Unity.",
            wraplength=650,
        )
        intro.pack(anchor="w", padx=10, pady=(10, 4))

        box = ttk.LabelFrame(self, text="1. Your project")
        box.pack(fill="x", **pad)

        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=6)
        ttk.Label(row, text="Engine:", width=12).pack(side="left")
        self.engine_box = ttk.Combobox(
            row, textvariable=self.engine_var, values=list(LABEL_TO_ENGINE.keys()), state="readonly", width=20
        )
        self.engine_box.pack(side="left")
        self.engine_box.bind("<<ComboboxSelected>>", lambda _e: self._on_engine_change())

        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=6)
        ttk.Label(row, text="Project folder:", width=12).pack(side="left")
        ttk.Entry(row, textvariable=self.project_var).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(row, text="Browse...", command=self._browse_project).pack(side="left")

        self.hint_label = ttk.Label(box, textvariable=self.detect_var, wraplength=640, foreground="#555555")
        self.hint_label.pack(anchor="w", padx=8, pady=(0, 8))

        box = ttk.LabelFrame(self, text="2. Your maps and name")
        box.pack(fill="x", **pad)

        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=6)
        ttk.Label(row, text="Material name:", width=14).pack(side="left")
        ttk.Entry(row, textvariable=self.name_var).pack(side="left", fill="x", expand=True)
        ttk.Label(row, text="(letters, numbers, underscores)", foreground="#777777").pack(side="left", padx=(6, 0))

        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=4)
        ttk.Radiobutton(row, text="Use my maps folder / ZIP:", variable=self.source_var, value="maps").pack(side="left")
        ttk.Entry(row, textvariable=self.maps_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="Folder...", command=self._browse_maps).pack(side="left")
        ttk.Button(row, text="ZIP...", command=self._browse_zip).pack(side="left", padx=(4, 0))

        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=4)
        ttk.Radiobutton(row, text="Or make a test texture with preset:", variable=self.source_var, value="preset").pack(side="left")
        ttk.Combobox(row, textvariable=self.preset_var, values=list(PRESETS), state="readonly", width=14).pack(side="left", padx=6)

        ttk.Label(
            box,
            text="Drop a folder or ambientCG ZIP onto this script, or browse above. Color, NormalDX/NormalGL, ORM (or separate AO/Roughness/Metallic) and Displacement maps are found automatically.",
            wraplength=640,
            foreground="#555555",
        ).pack(anchor="w", padx=8, pady=(2, 4))
        ttk.Checkbutton(box, text="Overwrite the material if it already exists", variable=self.force_var).pack(anchor="w", padx=8, pady=(0, 8))

        run_row = ttk.Frame(self)
        run_row.pack(fill="x", **pad)
        self.run_button = ttk.Button(run_row, text="Create Material", command=self._start_run)
        self.run_button.pack(side="left")
        ttk.Label(run_row, textvariable=self.status_var).pack(side="left", padx=10)

        log_box = ttk.LabelFrame(self, text="Log")
        log_box.pack(fill="both", expand=True, **pad)
        self.log_text = tk.Text(log_box, height=12, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(log_box, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scroll.pack(side="right", fill="y", padx=(0, 8), pady=8)

    def _on_engine_change(self) -> None:
        engine = LABEL_TO_ENGINE.get(self.engine_var.get(), "unreal")
        self.detect_var.set(HINTS[engine])

    def _browse_project(self) -> None:
        folder = filedialog.askdirectory(title="Pick your Unreal, Godot or Unity project folder")
        if not folder:
            return
        self.project_var.set(folder)
        engine = detect_engine(Path(folder))
        if engine:
            self.engine_var.set(ENGINE_LABELS[engine])
            self._on_engine_change()
            self.detect_var.set(f"Looks like {ENGINE_LABELS[engine]}. {HINTS[engine]}")
        else:
            self.detect_var.set("Couldn't tell which engine that is. Pick it from the dropdown above.")

    def _set_maps_source(self, source: str) -> None:
        self.maps_var.set(source)
        self.source_var.set("maps")
        self.name_var.set(make_material_name(source))

    def _browse_maps(self) -> None:
        folder = filedialog.askdirectory(title="Pick the folder with your material maps")
        if folder:
            self._set_maps_source(folder)

    def _browse_zip(self) -> None:
        archive = filedialog.askopenfilename(
            title="Pick an ambientCG texture ZIP",
            filetypes=[("ZIP archives", "*.zip"), ("All files", "*.*")],
        )
        if archive:
            self._set_maps_source(archive)

    def _log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_running(self, running: bool) -> None:
        self.running = running
        self.run_button.configure(state="disabled" if running else "normal")

    def _start_run(self) -> None:
        if self.running:
            return

        project = self.project_var.get().strip().strip('"')
        name = self.name_var.get().strip()
        engine = LABEL_TO_ENGINE.get(self.engine_var.get(), "unreal")

        if not project or not Path(project).is_dir():
            messagebox.showerror("Pick a project folder", "Pick your Unreal, Godot or Unity project folder first.")
            return
        if not name:
            messagebox.showerror("Need a name", "Type a material name, like M_MyMaterial.")
            return
        if not re.match(r"^[A-Za-z0-9_]+$", name):
            messagebox.showerror("Bad name", "Use only letters, numbers and underscores in the material name.")
            return

        use_maps = self.source_var.get() == "maps"
        maps = self.maps_var.get().strip().strip('"') if use_maps else ""
        if use_maps:
            maps_path = Path(maps) if maps else None
            valid_source = maps_path is not None and (
                maps_path.is_dir() or (maps_path.is_file() and maps_path.suffix.lower() == ".zip")
            )
            if not valid_source:
                messagebox.showerror("Pick maps or a ZIP", "Pick the folder or ambientCG ZIP with your maps, or choose the preset option instead.")
                return

        missing = [
            label
            for module, label in (("numpy", "numpy"), ("PIL", "Pillow"))
            if importlib.util.find_spec(module) is None
        ]
        if missing:
            msg = "Missing Python packages: " + ", ".join(missing) + "\n\nOpen a terminal and run:\n\npip install numpy Pillow"
            self._log(msg)
            messagebox.showerror("Install Python packages first", msg)
            return

        try:
            cmd, cwd = build_command(engine, project, name, maps, self.preset_var.get(), bool(self.force_var.get()))
        except Exception as ex:
            messagebox.showerror("Oops", str(ex))
            return

        self._log("")
        self._log(f"Creating {name} for {ENGINE_LABELS[engine]}...")
        if engine == "unity":
            self._log("Unity is running in the background. This can take 10-30 seconds the first time.")
        self.status_var.set("Working...")
        self._set_running(True)
        threading.Thread(target=self._worker, args=(cmd, cwd), daemon=True).start()

    def _worker(self, cmd: list[str], cwd: str) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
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
            if proc.stdout is not None:
                for line in proc.stdout:
                    self.msg_queue.put(("line", line.rstrip()))
            rc = proc.wait()
            self.msg_queue.put(("done", rc))
        except Exception as ex:
            self.msg_queue.put(("line", f"ERROR: {ex}"))
            self.msg_queue.put(("done", 1))

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, value = self.msg_queue.get_nowait()
                if kind == "line":
                    self._log(str(value))
                elif kind == "done":
                    self._set_running(False)
                    if value == 0:
                        self.status_var.set("Done!")
                        messagebox.showinfo("Done", "Material created! Check your project in the engine.")
                    else:
                        self.status_var.set("Something went wrong.")
                        messagebox.showerror("Failed", "Something went wrong. Check the log box for details.")
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)


def main() -> int:
    app = MaterialGenApp()
    # Dragging a folder/ZIP onto MaterialGen_GUI.py (or MaterialGen.bat) passes
    # it as the first argument. The Folder/ZIP browse buttons support the same
    # sources without adding an in-window drag-and-drop dependency.
    if len(sys.argv) > 1:
        dropped = Path(sys.argv[1].strip('"')).expanduser()
        if dropped.is_dir() or (dropped.is_file() and dropped.suffix.lower() == ".zip"):
            app._set_maps_source(str(dropped.resolve()))
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
