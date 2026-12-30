"""Shared configuration loader for Universal Material Importer.

Pure standard library so it works both in system Python (generate_material.py)
and inside Unreal's Python (ue_universal_material_importer.py / build_master_materials.py).

Settings live in ``universal_material_importer_config.json`` next to this file. You can also
point at a different JSON file with ``--config <file>`` (CLI), ``-Config <file>``
(ImportMaterial.ps1), or the ``UNIVERSAL_MATERIAL_IMPORTER_CONFIG`` environment variable.
"""
from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
CONFIG_FILENAME = "universal_material_importer_config.json"

DEFAULTS = {
    # Unreal content paths (must start with /Game)
    "masters_path": "/Game/Sequence/Mats/Masters",
    "generated_path": "/Game/Sequence/Mats/Generated",
    "defaults_folder": "Defaults",
    # Asset names of the four master materials
    "master_names": {
        "pbr": "M_Master_PBR",
        "emissive": "M_Master_Emissive",
        "glass": "M_Master_Glass",
        "galaxy": "M_Master_Galaxy",
    },
    # Asset names of the fallback textures used by the masters
    "default_texture_names": {
        "basecolor": "T_Default_BaseColor",
        "normal": "T_Default_Normal",
        "orm": "T_Default_ORM",
        "height": "T_Default_Height",
    },
    # Naming schema
    "material_prefix": "M_",
    "instance_prefix": "MI_",
    "texture_prefix": "T_",
    "texture_suffixes": {
        "basecolor": "BaseColor",
        "normal": "Normal",
        "orm": "ORM",
        "height": "Height",
    },
    # Working files (PNGs, job JSON, logs) relative to the .uproject folder
    "working_folder": "Saved/UniversalMaterialImporter",
    # Optional default UnrealEditor-Cmd.exe path ("" = auto: --engine / UE_EDITOR_CMD / built-in)
    "engine_path": "",
}

_ASSET_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
_MASTER_TYPES = ("pbr", "emissive", "glass", "galaxy")
_TEX_KINDS = ("basecolor", "normal", "orm", "height")


class ConfigError(ValueError):
    """Raised when universal_material_importer_config.json contains an invalid value."""


def merge_config(override: dict | None) -> dict:
    """Return DEFAULTS deep-merged with *override*."""
    cfg = deepcopy(DEFAULTS)
    if not override:
        return cfg
    if not isinstance(override, dict):
        raise ConfigError("Config root must be a JSON object")
    for key, value in override.items():
        if key in ("master_names", "default_texture_names", "texture_suffixes"):
            if not isinstance(value, dict):
                raise ConfigError(f"'{key}' must be a JSON object")
            for sub_key, sub_value in value.items():
                if sub_key in cfg[key]:
                    cfg[key][sub_key] = sub_value
        else:
            cfg[key] = value
    return cfg


def _check_content_path(name: str, value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"'{name}' must be a non-empty string like /Game/MyFolder/Mats")
    path = value.strip().rstrip("/")
    if not path.startswith("/Game/") or "//" in path:
        raise ConfigError(f"'{name}' must start with /Game/ and use single slashes (got {value!r})")
    if "\\" in path or " " in path:
        raise ConfigError(f"'{name}' must use forward slashes and no spaces (got {value!r})")
    return path


def _check_asset_name(name: str, value) -> str:
    if not isinstance(value, str) or not _ASSET_NAME_RE.match(value):
        raise ConfigError(
            f"'{name}' must contain only letters, numbers and underscores (got {value!r})"
        )
    return value


def validate_config(cfg: dict) -> dict:
    cfg["masters_path"] = _check_content_path("masters_path", cfg["masters_path"])
    cfg["generated_path"] = _check_content_path("generated_path", cfg["generated_path"])

    folder = cfg.get("defaults_folder")
    if not isinstance(folder, str) or not folder.strip() or "/" in folder or "\\" in folder:
        raise ConfigError(f"'defaults_folder' must be a simple folder name without slashes (got {folder!r})")
    cfg["defaults_folder"] = folder.strip()

    for kind in _MASTER_TYPES:
        cfg["master_names"][kind] = _check_asset_name(
            f"master_names.{kind}", cfg["master_names"].get(kind)
        )
    for kind in _TEX_KINDS:
        cfg["default_texture_names"][kind] = _check_asset_name(
            f"default_texture_names.{kind}", cfg["default_texture_names"].get(kind)
        )
        cfg["texture_suffixes"][kind] = _check_asset_name(
            f"texture_suffixes.{kind}", cfg["texture_suffixes"].get(kind)
        )

    for key in ("material_prefix", "instance_prefix", "texture_prefix"):
        value = cfg.get(key)
        if not isinstance(value, str):
            raise ConfigError(f"'{key}' must be a string (use \"\" for no prefix)")
        if value and not _ASSET_NAME_RE.match(value):
            raise ConfigError(
                f"'{key}' must contain only letters, numbers and underscores (got {value!r})"
            )

    work = cfg.get("working_folder")
    if not isinstance(work, str) or not work.strip():
        raise ConfigError("'working_folder' must be a non-empty relative path like Saved/UniversalMaterialImporter")
    work_norm = work.strip().replace("\\", "/").strip("/")
    parts = work_norm.split("/")
    if not work_norm or ".." in parts or ":" in work_norm:
        raise ConfigError(f"'working_folder' must stay inside the project folder (got {work!r})")
    cfg["working_folder"] = work_norm

    engine = cfg.get("engine_path", "")
    if engine is None:
        engine = ""
    if not isinstance(engine, str):
        raise ConfigError("'engine_path' must be a string")
    cfg["engine_path"] = engine.strip()

    return cfg


def normalize_config(data: dict | None) -> dict:
    return validate_config(merge_config(data))


def resolve_config_path(explicit: str | os.PathLike | None = None) -> Path:
    """Find which config file to use (may not exist; callers fall back to defaults)."""
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get("UNIVERSAL_MATERIAL_IMPORTER_CONFIG")
    if env:
        return Path(env).expanduser().resolve()
    return TOOL_DIR / CONFIG_FILENAME


def load_config(path: str | os.PathLike | None = None) -> dict:
    """Load config from *path* / env var / universal_material_importer_config.json, merged with defaults."""
    cfg_path = resolve_config_path(path)
    data = {}
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as ex:
            raise ConfigError(f"Could not parse {cfg_path}: {ex}") from ex
    elif path:
        raise ConfigError(f"Config file not found: {cfg_path}")
    return normalize_config(data)


def defaults_path(cfg: dict) -> str:
    return f"{cfg['masters_path']}/{cfg['defaults_folder']}"


def strip_asset_prefix(asset_name: str, cfg: dict) -> str:
    """Strip the configured instance/material prefix from an asset name (for the subfolder)."""
    name = str(asset_name).strip()
    prefixes = []
    for key in ("instance_prefix", "material_prefix"):
        prefix = cfg.get(key) or ""
        if prefix and prefix not in prefixes:
            prefixes.append(prefix)
    for prefix in prefixes:
        if name.startswith(prefix) and len(name) > len(prefix):
            return name[len(prefix):]
    return name


def texture_asset_name(cfg: dict, material_name: str, kind: str) -> str:
    return f"{cfg['texture_prefix']}{material_name}_{cfg['texture_suffixes'][kind]}"
