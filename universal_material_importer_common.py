"""Shared helpers for the Godot and Unity Universal Material Importer workflows.

Pure Python (stdlib + NumPy + Pillow). The Unreal workflow does not import
this module; each engine folder imports it from the repository root so the
procedural texture generator (``texture_forge.py``) and CLI conventions stay
identical across engines.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from copy import deepcopy
from pathlib import Path

import numpy as np
from PIL import Image

from texture_forge import PRESETS, default_material_name, discover_texture_set, generate_pbr_textures

ASSET_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


class ConfigError(ValueError):
    pass


# ---------------------------------------------------------------------------
# config helpers
# ---------------------------------------------------------------------------
def merge_config(defaults: dict, override: dict | None) -> dict:
    cfg = deepcopy(defaults)
    if not override:
        return cfg
    if not isinstance(override, dict):
        raise ConfigError("Config root must be a JSON object")
    for key, value in override.items():
        if key in cfg and isinstance(cfg[key], dict) and isinstance(value, dict):
            for sub_key, sub_value in value.items():
                if sub_key in cfg[key]:
                    cfg[key][sub_key] = sub_value
        else:
            cfg[key] = value
    return cfg


def resolve_config_path(explicit, tool_dir: Path, filename: str, env_var: str) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get(env_var)
    if env:
        return Path(env).expanduser().resolve()
    return tool_dir / filename


def load_engine_config(defaults: dict, validate, tool_dir: Path, filename: str, env_var: str, explicit=None) -> dict:
    path = resolve_config_path(explicit, tool_dir, filename, env_var)
    data = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as ex:
            raise ConfigError(f"Could not parse {path}: {ex}") from ex
    elif explicit:
        raise ConfigError(f"Config file not found: {path}")
    return validate(merge_config(defaults, data))


def check_asset_name(field: str, value) -> str:
    if not isinstance(value, str) or not ASSET_NAME_RE.match(value):
        raise ConfigError(f"'{field}' must contain only letters, numbers and underscores (got {value!r})")
    return value


def check_prefix(field: str, value) -> str:
    if not isinstance(value, str):
        raise ConfigError(f"'{field}' must be a string (use \"\" for no prefix)")
    if value and not ASSET_NAME_RE.match(value):
        raise ConfigError(f"'{field}' must contain only letters, numbers and underscores (got {value!r})")
    return value


def strip_asset_prefix(name: str, cfg: dict) -> str:
    name = str(name).strip()
    prefixes = []
    for key in ("instance_prefix", "material_prefix"):
        prefix = cfg.get(key) or ""
        if prefix and prefix not in prefixes:
            prefixes.append(prefix)
    for prefix in prefixes:
        if name.startswith(prefix) and len(name) > len(prefix):
            return name[len(prefix):]
    return name


def find_project_root(explicit, start_dirs, markers) -> Path:
    """Find an engine project root by walking up from *start_dirs* for *markers*."""
    if explicit:
        root = Path(explicit).expanduser().resolve()
        if root.is_file():
            root = root.parent
        missing = [m for m in markers if not (root / m).exists()]
        if missing:
            raise ConfigError(f"{root} does not look like a project (missing {', '.join(missing)})")
        return root
    for start in start_dirs:
        folder = Path(start).resolve()
        for candidate in (folder, *folder.parents):
            if all((candidate / m).exists() for m in markers):
                return candidate
    raise ConfigError(f"Could not find project markers {markers}; pass --project <project folder>")


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------
def parse_vec(text, components: int = 3, fill: float = 0.0, name: str = "value") -> list[float]:
    if isinstance(text, (list, tuple)):
        vals = [float(v) for v in text]
    else:
        raw = str(text).strip().replace(" ", "")
        if not raw:
            raise argparse.ArgumentTypeError(f"{name}: empty value")
        try:
            vals = [float(x) for x in raw.split(",") if x != ""]
        except ValueError:
            raise argparse.ArgumentTypeError(f"{name}: expected comma-separated numbers, got {text!r}")
    if len(vals) > components:
        raise argparse.ArgumentTypeError(f"{name}: expected at most {components} values, got {len(vals)}")
    while len(vals) < components:
        vals.append(fill)
    return vals


def vec2_type(text: str) -> list[float]:
    return parse_vec(text, 2, 0.0, "vector2")


def color_type(text: str) -> list[float]:
    return parse_vec(text, 3, 0.0, "color")


def speed_type(text: str) -> list[float]:
    return parse_vec(text, 2, 0.0, "speed")


def add_common_arguments(p: argparse.ArgumentParser, engine_label: str, default_working_dir: str = "Saved/UniversalMaterialImporter") -> None:
    p.add_argument("--type", required=True, choices=["pbr", "emissive", "glass", "galaxy"], help="material type")
    p.add_argument("--name", default=None, help="material asset/file name (default for external maps: derived from the folder/ZIP name)")
    p.add_argument("--force", action="store_true", help="overwrite an existing material with the same name")
    p.add_argument("--destination", default=None, help="override the output folder from the config")
    p.add_argument("--asset_folder", default=None, help="subfolder for this material and its textures (default: name without configured prefixes)")
    p.add_argument("--config", default=None, help=f"path to a {engine_label} JSON config (default: config file beside the workflow scripts, or its env var)")
    p.add_argument("--project", default=None, help=f"path to the {engine_label} project folder (default: auto-detect by walking up from the tool folder)")
    p.add_argument("--timeout", type=int, default=900, help="engine command timeout in seconds (default: 900)")
    p.add_argument("--quiet", action="store_true", help="only print the final summary")

    g = p.add_argument_group("PBR options (--type pbr)")
    src = g.add_mutually_exclusive_group()
    src.add_argument("--preset", choices=PRESETS, default=None, help="procedural seamless texture preset (default: concrete)")
    src.add_argument("--textures_dir", default=None, help="folder or ZIP with external PBR maps (BaseColor/Color, NormalDX/NormalGL, ORM or individual AO/Roughness/Metallic/Height)")
    g.add_argument("--texture_res", type=int, default=512, help="procedural texture resolution (default: 512)")
    g.add_argument("--seed", type=int, default=0, help="procedural noise seed (default: 0)")
    g.add_argument("--tiling", type=vec2_type, default=None, help="UV tiling, e.g. 2,2")
    g.add_argument("--offset", type=vec2_type, default=None, help="UV offset, e.g. 0.25,0.5")
    g.add_argument("--roughness_mult", type=float, default=1.0, help="roughness multiplier (default: 1.0)")
    g.add_argument("--metallic_mult", type=float, default=1.0, help="metallic multiplier (default: 1.0)")
    g.add_argument("--normal_intensity", type=float, default=1.0, help="normal map strength (default: 1.0)")
    g.add_argument("--ao_strength", type=float, default=1.0, help="AO strength 0..1+ (default: 1.0)")
    g.add_argument("--height_ratio", type=float, default=0.03, help="parallax/height ratio (default: 0.03)")
    g.add_argument("--tint", type=color_type, default=None, help="base color tint r,g,b (default: 1,1,1)")
    g.add_argument(
        "--normal_format",
        choices=["auto", "opengl", "directx"],
        default="auto",
        help="green-channel convention of a generic source normal map (default: auto detects NormalDX/NormalGL and otherwise preserves the legacy DirectX assumption); output is always converted to OpenGL",
    )

    g = p.add_argument_group("Emissive options (--type emissive)")
    g.add_argument("--color", type=color_type, default=None, help="emission color r,g,b (default: 1.0,0.2,0.05)")
    g.add_argument("--intensity", type=float, default=None, help="emission intensity (emissive default: 10.0; galaxy default: 4.0)")
    g.add_argument("--pulse_speed", type=float, default=3.0, help="pulse speed (default: 3.0)")
    g.add_argument("--pulse_min", type=float, default=0.35, help="minimum pulse level (default: 0.35)")
    g.add_argument("--flicker_speed", type=float, default=14.0, help="flicker speed (default: 14.0)")
    g.add_argument("--flicker_amount", type=float, default=0.35, help="flicker amount 0..1 (default: 0.35)")
    g.add_argument("--noise_scale", type=float, default=5.0, help="noise mask scale (default: 5.0)")
    g.add_argument("--noise_strength", type=float, default=0.35, help="noise mask strength 0..1 (default: 0.35)")
    g.add_argument("--panner_speed", type=speed_type, default=None, help="noise panning speed x,y (default: 0.05,0.03)")
    g.add_argument("--rim_color", type=color_type, default=None, help="fresnel rim color r,g,b (default: 1,1,1)")
    g.add_argument("--rim_intensity", type=float, default=2.0, help="fresnel rim intensity (default: 2.0)")
    g.add_argument("--fresnel_exponent", type=float, default=None, help="fresnel exponent (emissive default: 3.0; glass default: 5.0)")

    g = p.add_argument_group("Glass options (--type glass)")
    g.add_argument("--roughness", type=float, default=0.1, help="base roughness (default: 0.1)")
    g.add_argument("--opacity", type=float, default=0.25, help="opacity (default: 0.25)")
    g.add_argument("--ior", type=float, default=1.45, help="index of refraction (default: 1.45)")
    g.add_argument("--smudge_strength", type=float, default=0.25, help="smudge roughness add (default: 0.25)")
    g.add_argument("--smudge_scale", type=float, default=6.0, help="smudge noise scale (default: 6.0)")
    g.add_argument("--reflection_strength", type=float, default=1.0, help="reflection strength (default: 1.0)")

    g = p.add_argument_group("Galaxy options (--type galaxy)")
    g.add_argument("--color_a", type=color_type, default=None, help="deep nebula color r,g,b (default: 0.1,0.02,0.3)")
    g.add_argument("--color_b", type=color_type, default=None, help="bright nebula color r,g,b (default: 0.0,0.6,1.0)")
    g.add_argument("--star_intensity", type=float, default=1.5, help="starfield brightness (default: 1.5)")
    g.add_argument("--parallax_depth", type=float, default=0.06, help="parallax depth (default: 0.06)")
    g.add_argument("--nebula_scale", type=float, default=3.0, help="nebula noise scale (default: 3.0)")
    g.add_argument("--star_scale", type=float, default=24.0, help="starfield cell scale (default: 24.0)")
    g.add_argument("--star_density", type=float, default=0.85, help="star density threshold 0..1 (default: 0.85)")
    g.add_argument("--twinkle_speed", type=float, default=2.0, help="star twinkle speed (default: 2.0)")
    g.add_argument("--pan_speed", type=speed_type, default=None, help="galaxy panning speed x,y (default: 0.02,0.01)")


def resolve_material_name(args) -> None:
    """Use a clean folder/ZIP-derived name when --name is omitted for PBR imports."""
    if args.name and args.name.strip():
        return
    if args.type == "pbr" and args.textures_dir:
        args.name = default_material_name(args.textures_dir)
        return
    raise ConfigError("--name is required unless --type pbr uses --textures_dir (then it is derived automatically)")


def fill_type_defaults(args) -> None:
    """Fill the type-dependent defaults the same way the Unreal CLI does."""
    if args.type == "pbr":
        if args.preset is None and not args.textures_dir:
            args.preset = "concrete"
        if args.tiling is None:
            args.tiling = [1.0, 1.0]
        if args.offset is None:
            args.offset = [0.0, 0.0]
        if args.tint is None:
            args.tint = [1.0, 1.0, 1.0]
    elif args.type == "emissive":
        if args.color is None:
            args.color = [1.0, 0.2, 0.05]
        if args.intensity is None:
            args.intensity = 10.0
        if args.fresnel_exponent is None:
            args.fresnel_exponent = 3.0
        if args.panner_speed is None:
            args.panner_speed = [0.05, 0.03]
        if args.rim_color is None:
            args.rim_color = [1.0, 1.0, 1.0]
    elif args.type == "glass":
        if args.tint is None:
            args.tint = [0.8, 0.9, 1.0]
        if args.fresnel_exponent is None:
            args.fresnel_exponent = 5.0
    else:  # galaxy
        if args.color_a is None:
            args.color_a = [0.1, 0.02, 0.3]
        if args.color_b is None:
            args.color_b = [0.0, 0.6, 1.0]
        if args.intensity is None:
            args.intensity = 4.0
        if args.pan_speed is None:
            args.pan_speed = [0.02, 0.01]


# ---------------------------------------------------------------------------
# texture generation + conversion
# ---------------------------------------------------------------------------
def prepare_pbr_sources(args, work_dir: Path, name: str) -> tuple[dict, list[str], dict]:
    """Generate procedural maps or discover external maps; returns (found, warnings, info)."""
    warnings: list[str] = []
    info: dict = {}
    if args.textures_dir:
        found, warnings = discover_texture_set(
            args.textures_dir,
            work_dir,
            name,
            normal_format="opengl",
            source_normal_format=args.normal_format,
        )
        # Discovery has already converted external normals to OpenGL.
        args.normal_format = "opengl"
        info["source"] = "external"
        info["textures_dir"] = str(Path(args.textures_dir).resolve())
    else:
        args.normal_format = "directx"
        found = generate_pbr_textures(
            args.preset, work_dir, name, resolution=args.texture_res, seed=args.seed
        )
        info["source"] = "procedural"
        info["preset"] = args.preset
        info["resolution"] = args.texture_res
        info["seed"] = args.seed
    info["files"] = {k: str(v) for k, v in found.items()}
    return found, warnings, info


def _load_rgb(path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0


def _save_rgb(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    Image.fromarray(data, "RGB").save(path)


def _save_rgba(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    Image.fromarray(data, "RGBA").save(path)


def write_png(src, dst: Path) -> None:
    path = Path(src)
    if path.suffix.lower() == ".png" and path.resolve() == dst.resolve():
        return
    with Image.open(path) as im:
        im.save(dst, format="PNG")


def write_normal(src, dst: Path, normal_format: str = "directx") -> None:
    """Convert a source normal map to OpenGL-style (Y+) for Godot/Unity."""
    arr = _load_rgb(src)
    if normal_format == "directx":
        arr[..., 1] = 1.0 - arr[..., 1]
    _save_rgb(dst, arr)


def write_orm_adjusted(src, dst: Path, roughness_mult: float = 1.0, metallic_mult: float = 1.0, ao_strength: float = 1.0) -> None:
    """ORM (R=AO, G=Roughness, B=Metallic) with multipliers baked in (Godot)."""
    arr = _load_rgb(src)
    ao = 1.0 - (1.0 - arr[..., 0]) * float(ao_strength)
    arr[..., 0] = ao
    arr[..., 1] = arr[..., 1] * float(roughness_mult)
    arr[..., 2] = arr[..., 2] * float(metallic_mult)
    _save_rgb(dst, arr)


def write_unity_maps(src, metallic_smoothness_dst: Path, occlusion_dst: Path, roughness_mult: float = 1.0, metallic_mult: float = 1.0, ao_strength: float = 1.0) -> None:
    """Convert ORM into Unity's MetallicSmoothness (R=metal, A=smoothness) and AO maps."""
    arr = _load_rgb(src)
    ao = 1.0 - (1.0 - arr[..., 0]) * float(ao_strength)
    rough = np.clip(arr[..., 1] * float(roughness_mult), 0.0, 1.0)
    metal = np.clip(arr[..., 2] * float(metallic_mult), 0.0, 1.0)
    smooth = 1.0 - rough
    ms = np.zeros(arr.shape[:2] + (4,), dtype=np.float32)
    ms[..., 0] = metal
    ms[..., 1] = metal
    ms[..., 3] = smooth
    _save_rgba(metallic_smoothness_dst, ms)
    ao_rgb = np.stack([ao, ao, ao], axis=-1)
    _save_rgb(occlusion_dst, ao_rgb)


def copy_file(src, dst: Path) -> None:
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    if Path(src).resolve() != Path(dst).resolve():
        shutil.copyfile(src, dst)


def tail_of_file(path: Path, lines: int = 25) -> str:
    try:
        data = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(data[-lines:])
    except Exception as ex:
        return f"(could not read log: {ex})"


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
