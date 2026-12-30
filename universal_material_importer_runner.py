"""Run Universal Material Importer engine generators inside the GUI process.

Running in-process keeps the packaged ``UniversalMaterialImporter.exe`` fully self-contained:
there is no system Python, no script subprocess, and no console window. In a
PyInstaller one-file build the engine scripts, configs, Unity C# helper and
shaders live next to the bundled modules under ``sys._MEIPASS``.
"""
from __future__ import annotations

import importlib.util
import sys
import threading
from pathlib import Path

ENGINE_SCRIPTS = {
    "unreal": ("generate_material.py",),
    "godot": ("godot", "generate_material.py"),
    "unity": ("unity", "generate_material.py"),
}

_LOAD_LOCK = threading.Lock()
_ENGINE_MODULES: dict[str, object] = {}


def resource_root() -> Path:
    """Return the folder holding bundled resources (or the repo in dev)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def engine_script_path(engine: str) -> Path:
    parts = ENGINE_SCRIPTS.get(engine)
    if parts is None:
        raise ValueError(f"Unknown engine: {engine}")
    return resource_root().joinpath(*parts)


def _load_engine_module(engine: str):
    with _LOAD_LOCK:
        cached = _ENGINE_MODULES.get(engine)
        if cached is not None:
            return cached
        script = engine_script_path(engine)
        if not script.is_file():
            raise FileNotFoundError(f"Bundled Universal Material Importer generator is missing: {script}")
        root = resource_root()
        for entry in (str(script.parent), str(root)):
            if entry not in sys.path:
                sys.path.insert(0, entry)
        module_name = f"_universal_material_importer_{engine}_generator"
        spec = importlib.util.spec_from_file_location(module_name, script)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load Universal Material Importer generator: {script}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(module_name, None)
            raise
        _ENGINE_MODULES[engine] = module
        return module


def load_engine_generator(engine: str):
    """Import and return the generator module for *engine*."""
    return _load_engine_module(engine)


def run_engine_generator(engine: str, arguments: list[str]) -> int:
    """Run the engine generator's ``main`` and return its process-style exit code."""
    module = _load_engine_module(engine)
    try:
        result = module.main([str(arg) for arg in arguments])  # type: ignore[attr-defined]
    except SystemExit as ex:
        code = ex.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    if result is None:
        return 0
    return int(result)


def _reset_for_tests() -> None:
    """Forget loaded generator modules (used by unit tests)."""
    with _LOAD_LOCK:
        _ENGINE_MODULES.clear()
