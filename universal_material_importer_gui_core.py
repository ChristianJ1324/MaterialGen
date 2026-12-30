"""Pure, UI-independent logic for the Universal Material Importer one-click GUI."""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from material_sources import default_material_name

TOOL_DIR = Path(__file__).resolve().parent
APP_VERSION = "1.0"

ENGINE_LABELS = {
    "unreal": "Unreal Engine 5",
    "godot": "Godot 4",
    "unity": "Unity",
}
LABEL_TO_ENGINE = {v: k for k, v in ENGINE_LABELS.items()}
PRESETS = ("concrete", "brick", "metal", "wood", "asphalt", "plaster")
HINTS = {
    "unreal": "Choose the folder containing your .uproject file.",
    "godot": "Choose the folder containing project.godot.",
    "unity": "Choose the folder containing Assets and ProjectSettings.",
}


@dataclass
class MaterialSourceItem:
    source_type: str  # folder, zip, or preset
    path: Path | None
    preset: str
    display_name: str
    material_name: str
    status: str = "Ready"
    detail: str = ""

    @property
    def source_label(self) -> str:
        return str(self.path) if self.path is not None else f"Preset · {self.preset}"

    @property
    def type_label(self) -> str:
        return {"folder": "Folder", "zip": "ZIP", "preset": "Preset"}.get(self.source_type, self.source_type)


def resolve_project_folder(folder: str | Path) -> tuple[str, Path]:
    """Return ``(engine, project_root)`` for a project folder or any folder inside it."""
    raw = str(folder).strip().strip('"')
    if not raw:
        return "", Path(raw)
    path = Path(raw).expanduser()
    if path.is_file():
        if path.suffix.lower() == ".uproject":
            return "unreal", path.parent.resolve()
        path = path.parent
    if not path.exists():
        return "", path
    path = path.resolve()
    for candidate in (path, *path.parents):
        try:
            if any(candidate.glob("*.uproject")):
                return "unreal", candidate
        except OSError:
            pass
        if (candidate / "project.godot").is_file():
            return "godot", candidate
        if (candidate / "Assets").is_dir() and (candidate / "ProjectSettings").is_dir():
            return "unity", candidate
    return "", path


def detect_engine(folder: str | Path) -> str:
    """Guess the engine from a project folder, a `.uproject` file, or a subfolder inside a project."""
    return resolve_project_folder(folder)[0]


def find_uproject(folder: str | Path) -> Path | None:
    engine, root = resolve_project_folder(folder)
    if engine != "unreal":
        return None
    found = sorted(root.glob("*.uproject"))
    return found[0] if found else None


def project_is_valid(engine: str, project_dir: str | Path) -> bool:
    detected, _ = resolve_project_folder(project_dir)
    return detected == engine


def project_problem(engine: str, project_dir: str | Path) -> str:
    path = Path(str(project_dir).strip().strip('"')).expanduser()
    if not str(project_dir).strip():
        return "Choose a project folder first."
    if not path.exists():
        return f"Project folder not found: {path}"
    if not project_is_valid(engine, path):
        label = ENGINE_LABELS.get(engine, engine)
        if engine == "unreal":
            return f"{label} projects need a .uproject file in the selected folder or a parent folder."
        if engine == "godot":
            return f"{label} projects need a project.godot file in the selected folder or a parent folder."
        if engine == "unity":
            return f"{label} projects need Assets and ProjectSettings folders in the selected folder or a parent folder."
    return ""


def python_executable() -> str:
    # pythonw has no console streams to capture, so prefer its sibling python.exe.
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def make_material_name(folder_text: str) -> str:
    return default_material_name(folder_text)


def sanitize_material_name(raw: str) -> str:
    """Normalize a user-entered name into a valid Unreal/Godot/Unity-safe name."""
    clean = str(raw).strip()
    clean = re.sub(r"[^A-Za-z0-9_]", "_", clean)
    clean = re.sub(r"_+", "_", clean).strip("_")
    if not clean:
        return ""
    if not (clean.startswith("M_") or clean.startswith("MI_")):
        clean = "M_" + clean
    return clean


def unique_material_name(base_name: str, existing: set[str]) -> str:
    if base_name not in existing:
        return base_name
    index = 2
    while f"{base_name}_{index}" in existing:
        index += 1
    return f"{base_name}_{index}"


def create_source_item(source: str | Path, existing_names: set[str] | None = None) -> MaterialSourceItem:
    existing_names = existing_names or set()
    path = Path(source).expanduser().resolve()
    if path.is_dir():
        source_type = "folder"
    elif path.is_file() and path.suffix.lower() == ".zip":
        source_type = "zip"
    elif not path.exists():
        raise FileNotFoundError(f"Source not found: {path}")
    else:
        raise ValueError(f"Choose a material folder or .zip file, not: {path.name}")

    base_name = make_material_name(str(path))
    name = unique_material_name(sanitize_material_name(base_name), existing_names)
    return MaterialSourceItem(
        source_type=source_type,
        path=path,
        preset="",
        display_name=path.name,
        material_name=name,
        detail=str(path),
    )


def create_preset_item(preset: str, existing_names: set[str] | None = None) -> MaterialSourceItem:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset: {preset}")
    existing_names = existing_names or set()
    base_name = default_material_name(preset)
    base_name = unique_material_name(sanitize_material_name(base_name), existing_names)
    return MaterialSourceItem(
        source_type="preset",
        path=None,
        preset=preset,
        display_name=preset,
        material_name=base_name,
        detail=f"Built-in procedural preset: {preset}",
    )


def engine_script_path(engine: str) -> Path:
    """Return the Python generator script for *engine*."""
    if engine == "unreal":
        return TOOL_DIR / "generate_material.py"
    if engine == "godot":
        return TOOL_DIR / "godot" / "generate_material.py"
    if engine == "unity":
        return TOOL_DIR / "unity" / "generate_material.py"
    raise ValueError("Pick an engine first.")


def build_generator_arguments(
    engine: str,
    project_dir: str,
    name: str,
    source_path: str | Path | None = None,
    preset: str | None = None,
    force: bool = False,
) -> tuple[list[str], str]:
    """Build generator arguments (without the script path) and the working folder."""
    requested = Path(project_dir).expanduser().resolve()
    detected, project = resolve_project_folder(requested)
    if engine == "unreal":
        uproject = find_uproject(requested)
        if detected != "unreal" or uproject is None:
            raise ValueError(
                "No .uproject file found in that folder or a parent folder. Pick your Unreal project folder."
            )
        args = ["--type", "pbr", "--name", name, "--project", str(uproject)]
    elif engine == "godot":
        if detected != "godot":
            raise ValueError("No project.godot found in that folder or a parent folder. Pick your Godot project folder.")
        args = ["--type", "pbr", "--name", name, "--project", str(project)]
    elif engine == "unity":
        if detected != "unity":
            raise ValueError(
                "That folder does not look like a Unity project (Assets and ProjectSettings are required)."
            )
        args = ["--type", "pbr", "--name", name, "--project", str(project)]
    else:
        raise ValueError("Pick an engine first.")

    script = engine_script_path(engine)
    if not script.is_file():
        raise ValueError(f"Could not find {script}. Keep the whole Universal Material Importer folder together.")

    if source_path:
        args += ["--textures_dir", str(Path(source_path).expanduser().resolve())]
    else:
        if not preset:
            raise ValueError("Choose a material folder/ZIP or a built-in preset.")
        args += ["--preset", preset]
    if force:
        args += ["--force"]
    return args, str(project)


def build_generator_command(
    engine: str,
    project_dir: str,
    name: str,
    source_path: str | Path | None = None,
    preset: str | None = None,
    force: bool = False,
) -> tuple[list[str], str]:
    """Build one standalone generator command (used by tests and tooling)."""
    args, cwd = build_generator_arguments(engine, project_dir, name, source_path, preset, force)
    return [python_executable(), str(engine_script_path(engine)), *args], cwd


def build_command(
    engine: str,
    project_dir: str,
    name: str,
    maps_dir: str,
    preset: str,
    force: bool,
) -> tuple[list[str], str]:
    """Backward-compatible single-material command builder."""
    return build_generator_command(
        engine,
        project_dir,
        name,
        source_path=maps_dir or None,
        preset=None if maps_dir else preset,
        force=force,
    )


def dropped_material_sources(arguments: list[str]) -> list[str]:
    """Return existing folder/ZIP arguments passed by dragging onto a launcher."""
    result: list[str] = []
    for raw in arguments:
        cleaned = str(raw).strip().strip('"')
        if not cleaned:
            continue
        candidate = Path(cleaned).expanduser()
        if candidate.is_dir() or (candidate.is_file() and candidate.suffix.lower() == ".zip"):
            result.append(str(candidate.resolve()))
    return result
