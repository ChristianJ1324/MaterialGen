#!/usr/bin/env python3
"""Command-line material generator for the UE 5.9 material pipeline.

Runs OUTSIDE Unreal with system Python (requires Pillow + NumPy for the
procedural texture generator).  It prepares a job, launches
UnrealEditor-Cmd.exe -run=pythonscript with run_material_job.py, and prints
the resulting asset paths and compile status.

Examples
--------
    python generate_material.py --type pbr --name ConcreteTactical --preset concrete
    python generate_material.py --type pbr --name CustomBrick --textures_dir "D:\\Textures\\Brick"
    python generate_material.py --type glass --name FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15
    python generate_material.py --type emissive --name HazardNeon --color 1.0,0.15,0.05 --intensity 12.0
    python generate_material.py --type galaxy --name DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0

Run `python generate_material.py --help` for the full option list.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from universal_material_importer_config import (  # noqa: E402
    ConfigError,
    load_config,
    normalize_config,
    texture_asset_name,
)
from texture_forge import PRESETS, default_material_name, discover_texture_set, generate_pbr_textures  # noqa: E402

DEFAULT_ENGINE = r"D:\Unreal\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"


# ---------------------------------------------------------------------------
# argument parsing helpers
# ---------------------------------------------------------------------------
def parse_vec(text, components: int = 3, fill: float = 0.0, name: str = "value") -> list[float]:
    """Parse 'r,g,b', '2,2' or a single number into a float list."""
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
    return parse_vec(text, 2, 0.0, "--tiling/--offset")


def color_type(text: str) -> list[float]:
    return parse_vec(text, 3, 0.0, "color")


def speed_type(text: str) -> list[float]:
    return parse_vec(text, 2, 0.0, "--panner_speed/--pan_speed")


def find_uproject(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not p.is_file():
            raise SystemExit(f"ERROR: .uproject not found: {p}")
        return p
    # Tool normally lives in <Project>/Tools/Universal-Material-Importer; also walk upward in
    # case the folder was copied to a different depth inside the project.
    for folder in (TOOL_DIR, *TOOL_DIR.parents):
        candidates = sorted(folder.glob("*.uproject"))
        if candidates:
            return candidates[0]
    raise SystemExit(f"ERROR: no .uproject found in {TOOL_DIR} or its parents (pass --project)")


def _unreal_editor_candidates() -> list[Path]:
    """Auto-discover UnrealEditor-Cmd.exe from the registry and common install folders."""
    candidates: list[Path] = []
    if os.name == "nt":
        try:
            import winreg

            for view in (getattr(winreg, "KEY_WOW64_64KEY", 0), getattr(winreg, "KEY_WOW64_32KEY", 0)):
                try:
                    root = winreg.OpenKey(
                        winreg.HKEY_LOCAL_MACHINE,
                        r"SOFTWARE\EpicGames\Unreal Engine",
                        0,
                        winreg.KEY_READ | view,
                    )
                except OSError:
                    continue
                with root:
                    index = 0
                    versions: list[str] = []
                    while True:
                        try:
                            versions.append(winreg.EnumKey(root, index))
                        except OSError:
                            break
                        index += 1
                    for version in sorted(versions, reverse=True):
                        try:
                            with winreg.OpenKey(root, version) as key:
                                install_dir, _ = winreg.QueryValueEx(key, "InstalledDirectory")
                        except OSError:
                            continue
                        if install_dir:
                            candidates.append(
                                Path(install_dir) / "Engine" / "Binaries" / "Win64" / "UnrealEditor-Cmd.exe"
                            )
        except Exception:
            pass

    bases = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Epic Games",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Epic Games",
        Path(r"D:\Epic Games"),
        Path(r"D:\Unreal"),
        Path(r"C:\Unreal"),
    ]
    for base in bases:
        try:
            if not base.is_dir():
                continue
        except OSError:
            continue
        for folder in sorted(base.iterdir(), key=lambda p: p.name.lower(), reverse=True):
            candidates.append(folder / "Engine" / "Binaries" / "Win64" / "UnrealEditor-Cmd.exe")

    candidates.append(Path(DEFAULT_ENGINE))
    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def find_engine(explicit: str | None, cfg: dict | None = None) -> Path:
    cfg = cfg or {}
    configured = explicit or os.environ.get("UE_EDITOR_CMD") or cfg.get("engine_path")
    if configured:
        p = Path(configured).expanduser()
        if not p.is_file():
            raise SystemExit(
                f"ERROR: UnrealEditor-Cmd.exe not found at {p}. "
                "Pass --engine <path>, set UE_EDITOR_CMD, or set engine_path in universal_material_importer_config.json."
            )
        return p
    for p in _unreal_editor_candidates():
        if p.is_file():
            return p
    raise SystemExit(
        "ERROR: Could not find UnrealEditor-Cmd.exe automatically. "
        "Install Unreal Engine 5.9, pass --engine <path>, set UE_EDITOR_CMD, "
        "or set engine_path in universal_material_importer_config.json."
    )


# ---------------------------------------------------------------------------
# job builders
# ---------------------------------------------------------------------------
def _texture_specs(name: str, found: dict[str, str], cfg: dict) -> tuple[dict, dict[str, dict]]:
    mapping = {
        "basecolor": "BaseColorTex",
        "normal": "NormalTex",
        "orm": "ORMTex",
        "height": "HeightTex",
    }
    params = {}
    textures = {}
    for kind, param in mapping.items():
        if kind in found:
            source = found[kind]
            params[param] = {
                "source": str(Path(source).resolve()),
                "asset_name": texture_asset_name(cfg, name, kind),
                "kind": kind,
            }
            textures[param] = params[param]
    return params, textures


def _build_pbr_job(args, work_dir: Path, cfg: dict) -> tuple[dict, list[str], dict]:
    warnings: list[str] = []
    texture_info: dict = {}
    if args.textures_dir:
        found, w = discover_texture_set(
            args.textures_dir, work_dir, args.name, normal_format="directx"
        )
        warnings.extend(w)
        texture_info["source"] = "external"
        texture_info["textures_dir"] = str(Path(args.textures_dir).resolve())
    else:
        preset = args.preset or "concrete"
        found = generate_pbr_textures(
            preset,
            work_dir,
            args.name,
            resolution=args.texture_res,
            seed=args.seed,
        )
        texture_info["source"] = "procedural"
        texture_info["preset"] = preset
        texture_info["resolution"] = args.texture_res
        texture_info["seed"] = args.seed
    texture_info["png_files"] = found

    tiling = args.tiling or [1.0, 1.0]
    offset = args.offset or [0.0, 0.0]
    tint = args.tint or [1.0, 1.0, 1.0]
    _, textures = _texture_specs(args.name, found, cfg)

    job = {
        "type": "pbr",
        "asset_name": args.name,
        "destination_path": args.destination,
        "force": bool(args.force),
        "textures": textures,
        "vector_parameters": {
            "UVTiling": [tiling[0], tiling[1], 0.0, 0.0],
            "UVOffset": [offset[0], offset[1], 0.0, 0.0],
            "Tint": [tint[0], tint[1], tint[2], 1.0],
        },
        "scalar_parameters": {
            "RoughnessMultiplier": args.roughness_mult,
            "MetallicMultiplier": args.metallic_mult,
            "NormalIntensity": args.normal_intensity,
            "AOStrength": args.ao_strength,
            "HeightRatio": args.height_ratio,
        },
        "static_switch_parameters": {"UseWorldAligned": bool(args.world_aligned)},
    }
    return job, warnings, texture_info


def _build_emissive_job(args) -> tuple[dict, list[str], dict]:
    color = args.color or [1.0, 0.2, 0.05]
    rim_color = args.rim_color or [1.0, 1.0, 1.0]
    panner = args.panner_speed or [0.05, 0.03]
    job = {
        "type": "emissive",
        "asset_name": args.name,
        "destination_path": args.destination,
        "force": bool(args.force),
        "textures": {},
        "vector_parameters": {
            "Color": [color[0], color[1], color[2], 1.0],
            "RimColor": [rim_color[0], rim_color[1], rim_color[2], 1.0],
            "PannerSpeed": [panner[0], panner[1], 0.0, 0.0],
        },
        "scalar_parameters": {
            "Intensity": args.intensity,
            "PulseSpeed": args.pulse_speed,
            "PulseMin": args.pulse_min,
            "FlickerSpeed": args.flicker_speed,
            "FlickerAmount": args.flicker_amount,
            "NoiseScale": args.noise_scale,
            "NoiseStrength": args.noise_strength,
            "RimIntensity": args.rim_intensity,
            "FresnelExponent": args.fresnel_exponent,
        },
        "static_switch_parameters": {},
    }
    return job, [], {}


def _build_glass_job(args) -> tuple[dict, list[str], dict]:
    tint = args.tint or [0.8, 0.9, 1.0]
    job = {
        "type": "glass",
        "asset_name": args.name,
        "destination_path": args.destination,
        "force": bool(args.force),
        "textures": {},
        "vector_parameters": {"Tint": [tint[0], tint[1], tint[2], 1.0]},
        "scalar_parameters": {
            "Roughness": args.roughness,
            "Opacity": args.opacity,
            "IOR": args.ior,
            "SmudgeStrength": args.smudge_strength,
            "SmudgeScale": args.smudge_scale,
            "ReflectionStrength": args.reflection_strength,
            "FresnelExponent": args.fresnel_exponent,
        },
        "static_switch_parameters": {},
    }
    return job, [], {}


def _build_galaxy_job(args) -> tuple[dict, list[str], dict]:
    color_a = args.color_a or [0.1, 0.02, 0.3]
    color_b = args.color_b or [0.0, 0.6, 1.0]
    pan = args.pan_speed or [0.02, 0.01]
    job = {
        "type": "galaxy",
        "asset_name": args.name,
        "destination_path": args.destination,
        "force": bool(args.force),
        "textures": {},
        "vector_parameters": {
            "ColorA": [color_a[0], color_a[1], color_a[2], 1.0],
            "ColorB": [color_b[0], color_b[1], color_b[2], 1.0],
            "PanSpeed": [pan[0], pan[1], 0.0, 0.0],
        },
        "scalar_parameters": {
            "Intensity": args.intensity,
            "StarIntensity": args.star_intensity,
            "ParallaxDepth": args.parallax_depth,
            "NebulaScale": args.nebula_scale,
            "StarScale": args.star_scale,
            "StarDensity": args.star_density,
            "TwinkleSpeed": args.twinkle_speed,
        },
        "static_switch_parameters": {},
    }
    return job, [], {}


# ---------------------------------------------------------------------------
# CLI definition
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="generate_material.py",
        description="Generate a UE 5.9 MaterialInstanceConstant from a master material.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  python generate_material.py --type pbr --name ConcreteTactical --preset concrete\n"
            "  python generate_material.py --type pbr --name CustomBrick --textures_dir \"D:\\Textures\\Brick\"\n"
            "  python generate_material.py --type glass --name FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15\n"
            "  python generate_material.py --type emissive --name HazardNeon --color 1.0,0.15,0.05 --intensity 12.0\n"
            "  python generate_material.py --type galaxy --name DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0\n"
        ),
    )
    p.add_argument("--type", required=True, choices=["pbr", "emissive", "glass", "galaxy"], help="master material type")
    p.add_argument("--name", default=None, help="asset name for the MaterialInstanceConstant (default for external maps: derived from the folder/ZIP name)")
    p.add_argument("--force", action="store_true", help="overwrite an existing instance with the same name")
    p.add_argument("--destination", default=None, help="root content folder for generated materials (default: generated_path from universal_material_importer_config.json, /Game/Sequence/Mats/Generated)")
    p.add_argument("--asset_folder", default=None, help="subfolder under destination for this material and its textures (default: material name without the instance/material prefix)")
    p.add_argument("--config", default=None, help="path to a Universal Material Importer JSON config (default: universal_material_importer_config.json beside the tool, or $UNIVERSAL_MATERIAL_IMPORTER_CONFIG)")
    p.add_argument("--project", default=None, help="path to .uproject (default: auto-detect by walking up from the tool folder)")
    p.add_argument("--engine", default=None, help="path to UnrealEditor-Cmd.exe (default: --engine, $UE_EDITOR_CMD, engine_path in config, or UE 5.9 install)")
    p.add_argument("--timeout", type=int, default=900, help="UnrealEditor-Cmd timeout in seconds (default: 900)")
    p.add_argument("--quiet", action="store_true", help="only print the final summary")

    # PBR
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
    g.add_argument("--height_ratio", type=float, default=0.03, help="BumpOffset height ratio (default: 0.03)")
    g.add_argument("--tint", type=color_type, default=None, help="base color tint r,g,b (default: 1,1,1)")
    g.add_argument("--world_aligned", action="store_true", help="use world-aligned planar projection instead of the default object-local scaled tiling")

    # Emissive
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

    # Glass
    g = p.add_argument_group("Glass options (--type glass)")
    g.add_argument("--roughness", type=float, default=0.1, help="base roughness (default: 0.1)")
    g.add_argument("--opacity", type=float, default=0.25, help="opacity (default: 0.25)")
    g.add_argument("--ior", type=float, default=1.45, help="index of refraction (default: 1.45)")
    g.add_argument("--smudge_strength", type=float, default=0.25, help="procedural smudge roughness add (default: 0.25)")
    g.add_argument("--smudge_scale", type=float, default=6.0, help="smudge noise scale (default: 6.0)")
    g.add_argument("--reflection_strength", type=float, default=1.0, help="fresnel reflection strength (default: 1.0)")

    # Galaxy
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
    return p


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def _log(quiet: bool, msg: str) -> None:
    if not quiet:
        print(msg, flush=True)


def _tail(path: Path, lines: int = 25) -> str:
    try:
        data = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(data[-lines:])
    except Exception as ex:
        return f"(could not read log: {ex})"


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if not args.name:
        if args.type == "pbr" and args.textures_dir:
            args.name = default_material_name(args.textures_dir)
        else:
            print("ERROR: --name is required unless --type pbr uses --textures_dir (then it is derived automatically)")
            return 2

    try:
        cfg = load_config(args.config)
    except ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2
    if args.destination is None:
        args.destination = cfg["generated_path"]

    uproject = find_uproject(args.project)
    try:
        engine = find_engine(args.engine, cfg)
    except SystemExit as ex:
        print(str(ex))
        return 2
    project_root = uproject.parent
    work_root = project_root.joinpath(*cfg["working_folder"].split("/"))
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    work_dir = work_root / "Textures" / args.name

    # --- fill defaults that depend on type
    if args.type == "pbr":
        job, warnings, texture_info = _build_pbr_job(args, work_dir, cfg)
    elif args.type == "emissive":
        if args.intensity is None:
            args.intensity = 10.0
        if args.fresnel_exponent is None:
            args.fresnel_exponent = 3.0
        job, warnings, texture_info = _build_emissive_job(args)
    elif args.type == "glass":
        if args.fresnel_exponent is None:
            args.fresnel_exponent = 5.0
        job, warnings, texture_info = _build_glass_job(args)
    else:  # galaxy
        if args.intensity is None:
            args.intensity = 4.0
        job, warnings, texture_info = _build_galaxy_job(args)

    job["asset_folder"] = args.asset_folder or ""
    job["config"] = normalize_config(cfg)

    _log(args.quiet, f"[1/3] Job prepared: type={args.type} name={args.name} destination={args.destination}")
    if texture_info.get("source") == "procedural":
        _log(args.quiet, f"      Procedural textures ({texture_info['preset']} @ {texture_info['resolution']}px):")
        for k, v in texture_info["png_files"].items():
            _log(args.quiet, f"        {k:9s} -> {v}")
    elif texture_info.get("source") == "external":
        _log(args.quiet, f"      External textures from: {texture_info['textures_dir']}")
        for k, v in texture_info["png_files"].items():
            _log(args.quiet, f"        {k:9s} -> {v}")
    for w in warnings:
        _log(args.quiet, f"      WARNING: {w}")

    job_path = work_root / f"{args.name}_job.json"
    result_path = work_root / f"{args.name}_result.json"
    log_path = work_root / f"{args.name}_ue.log"
    runner = TOOL_DIR / "run_material_job.py"
    for stale in (result_path,):
        try:
            stale.unlink()
        except FileNotFoundError:
            pass
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    env = os.environ.copy()
    env["UNIVERSAL_MATERIAL_IMPORTER_JOB"] = str(job_path)
    env["UNIVERSAL_MATERIAL_IMPORTER_RESULT"] = str(result_path)

    cmd = [
        str(engine),
        str(uproject),
        "-run=pythonscript",
        f"-script={runner.as_posix()}",
        "-unattended",
        "-nosplash",
        "-nop4",
        "-AllowCommandletRendering",
        "-stdout",
        "-FullStdOutLogOutput",
        f"-abslog={log_path}",
    ]
    _log(args.quiet, f"[2/3] Launching UnrealEditor-Cmd ({args.type} -> /Game destination {args.destination}) ...")
    t0 = time.time()
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(project_root),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=args.timeout,
            creationflags=flags,
        )
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        print(f"ERROR: UnrealEditor-Cmd timed out after {args.timeout}s. Log: {log_path}")
        return 2
    elapsed = time.time() - t0
    _log(args.quiet, f"      UnrealEditor-Cmd finished in {elapsed:.1f}s (exit code {rc}); log: {log_path}")

    # --- read result
    if not result_path.is_file():
        print("ERROR: UnrealEditor-Cmd produced no result file.")
        print(f"Job:    {job_path}")
        print(f"Log:    {log_path}")
        print("--- log tail ---")
        print(_tail(log_path))
        return 1
    result = json.loads(result_path.read_text(encoding="utf-8"))
    (reports_dir / f"{args.name}_last.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    _log(args.quiet, "[3/3] Verification result:")
    if not result.get("ok"):
        print("FAILED: material generation did not complete cleanly.")
        if result.get("error"):
            print(result["error"])
        for e in result.get("compile_errors") or []:
            print(f"  compile error: {e}")
        print(f"Result: {result_path}")
        print(f"Log:    {log_path}")
        print("--- log tail ---")
        print(_tail(log_path))
        return 1

    master_path = f"{cfg['masters_path']}/{cfg['master_names'][args.type]}"
    print("OK: material instance created and saved.")
    print(f"  Instance : {result.get('asset_path')}")
    print(f"  Parent   : {result.get('parent', master_path)}")
    print(f"  Saved    : {result.get('saved')}")
    print(f"  Compile  : 0 errors" if not result.get("compile_errors") else f"  Compile  : {result.get('compile_errors')}")
    tex = result.get("textures") or {}
    if tex:
        print("  Textures :")
        for param, info in tex.items():
            print(f"    {param}: {info.get('asset_path')}  [{info.get('kind')}]")
    params = result.get("parameters") or {}
    if params.get("scalar"):
        print("  Scalars  : " + ", ".join(f"{k}={v}" for k, v in params["scalar"].items()))
    if params.get("vector"):
        print("  Vectors  : " + ", ".join(f"{k}={v}" for k, v in params["vector"].items()))
    if params.get("static_switch"):
        print("  Switches : " + ", ".join(f"{k}={v}" for k, v in params["static_switch"].items()))
    for w in result.get("warnings") or []:
        print(f"  WARNING: {w}")
    for w in warnings:
        print(f"  WARNING: {w}")
    print(f"  Result   : {result_path}")
    print(f"  Log      : {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
