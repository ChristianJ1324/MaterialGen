#!/usr/bin/env python3
"""Universal Material Importer - Godot 4 material generator.

Generates seamless procedural PBR textures (or imports an external PBR folder)
and writes a ready-to-use Godot ``.tres`` material next to its PNG maps:

    res://Materials/<Folder>/<Name>.tres
    res://Materials/<Folder>/T_<Name>_{BaseColor,Normal,ORM,Height}.png

Supported material types: pbr (ORMMaterial3D), glass (StandardMaterial3D),
emissive and galaxy (ShaderMaterial with an embedded Godot shader).

Paths, prefixes and texture suffixes come from ``godot/universal_material_importer_config.json``
(or --config / $UNIVERSAL_MATERIAL_IMPORTER_GODOT_CONFIG). See godot/TUTORIAL.md.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parent
for p in (str(REPO_ROOT), str(TOOL_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import universal_material_importer_common as common  # noqa: E402
import godot_universal_material_importer as gm  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="godot/generate_material.py",
        description="Generate a Godot 4 material (.tres) and its PBR textures from a preset or external folder.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  python godot/generate_material.py --type pbr --name M_Concrete --preset concrete\n"
            "  python godot/generate_material.py --type pbr --name M_Brick --textures_dir \"D:\\Textures\\Brick\"\n"
            "  python godot/generate_material.py --type glass --name M_FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15\n"
            "  python godot/generate_material.py --type emissive --name M_HazardNeon --color 1.0,0.15,0.05 --intensity 12\n"
            "  python godot/generate_material.py --type galaxy --name M_DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0\n"
        ),
    )
    common.add_common_arguments(p, "Godot")
    p.add_argument("--godot", default=None, help="path to the Godot executable (default: $GODOT_BIN, config godot_executable, or PATH)")
    p.add_argument("--no_import", action="store_true", help="skip running Godot --headless --import after writing the material")
    return p


def _log(quiet: bool, msg: str) -> None:
    if not quiet:
        print(msg, flush=True)


def _godot_candidates(cfg) -> list[str]:
    found: list[str] = []
    for base in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Godot",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Godot",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Godot",
        Path.home() / "Downloads",
    ):
        try:
            if base.is_dir():
                for exe in sorted(base.glob("Godot*.exe"), reverse=True):
                    found.append(str(exe))
        except OSError:
            pass
    return found


def _find_godot(args, cfg) -> str | None:
    for cand in (
        args.godot,
        os.environ.get("GODOT_BIN"),
        cfg.get("godot_executable"),
        shutil.which("godot"),
        shutil.which("godot4"),
        *_godot_candidates(cfg),
    ):
        if cand:
            p = Path(cand)
            if p.is_file():
                return str(p.resolve())
    return None


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        common.resolve_material_name(args)
    except common.ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2
    common.fill_type_defaults(args)

    try:
        cfg = common.load_engine_config(
            gm.CONFIG_DEFAULTS,
            gm.validate_config,
            TOOL_DIR,
            "universal_material_importer_config.json",
            "UNIVERSAL_MATERIAL_IMPORTER_GODOT_CONFIG",
            args.config,
        )
    except common.ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2

    try:
        project_root = common.find_project_root(
            args.project, [Path.cwd(), TOOL_DIR, REPO_ROOT], ["project.godot"]
        )
    except common.ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2

    name = args.name.strip()
    try:
        common.check_asset_name("--name", name)
        if args.asset_folder:
            folder = args.asset_folder.strip().strip("/")
            common.check_asset_name("--asset_folder", folder)
        else:
            folder = common.strip_asset_prefix(name, cfg)
            common.check_asset_name("derived asset folder (use --asset_folder to set one)", folder)
        materials_root = (args.destination or cfg["materials_path"]).strip().rstrip("/")
        if not materials_root.startswith("res://") or len(materials_root) <= 6:
            raise common.ConfigError("output folder must be a Godot res:// path like res://Materials")
        if "\\" in materials_root or "//" in materials_root[6:]:
            raise common.ConfigError(f"output folder must use forward slashes and single slashes (got {materials_root!r})")
    except common.ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2

    material_res_path = f"{materials_root}/{folder}/{name}.tres"
    material_fs_path = gm.res_to_fs(project_root, material_res_path)
    out_dir_fs = material_fs_path.parent
    out_dir_res = f"{materials_root}/{folder}"

    if material_fs_path.exists() and not args.force:
        print(f"ERROR: material already exists: {material_res_path} (pass --force to replace)")
        return 1

    work_root = project_root.joinpath(*cfg["working_folder"].split("/"))
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    work_dir = work_root / "Textures" / name

    _log(args.quiet, f"[1/3] Preparing {args.type} material '{name}' for Godot project: {project_root}")

    warnings: list[str] = []
    texture_info: dict = {}
    textures_res: dict[str, str] = {}
    params: dict = {}

    if args.type == "pbr":
        found, warnings, texture_info = common.prepare_pbr_sources(args, work_dir, name)
        out_dir_fs.mkdir(parents=True, exist_ok=True)
        # Convert and write into the Godot project.
        writers = {
            "basecolor": lambda src, dst: common.write_png(src, dst),
            "normal": lambda src, dst: common.write_normal(src, dst, args.normal_format),
            "orm": lambda src, dst: common.write_orm_adjusted(
                src, dst, args.roughness_mult, args.metallic_mult, args.ao_strength
            ),
            "height": lambda src, dst: common.write_png(src, dst),
        }
        for kind in ("basecolor", "normal", "orm", "height"):
            if kind not in found:
                continue
            fname = gm.texture_file_name(cfg, name, kind)
            writers[kind](found[kind], out_dir_fs / fname)
            textures_res[kind] = f"{out_dir_res}/{fname}"
        texture_info["outputs"] = textures_res
        params = {
            "tint": args.tint,
            "tiling": args.tiling,
            "offset": args.offset,
            "normal_intensity": args.normal_intensity,
            "height_ratio": args.height_ratio,
        }
        text = gm.write_pbr_tres(material_res_path, textures_res, params)
    elif args.type == "glass":
        params = {
            "tint": args.tint,
            "opacity": args.opacity,
            "roughness": args.roughness,
            "ior": args.ior,
            "fresnel_exponent": args.fresnel_exponent,
        }
        text = gm.write_glass_tres(params)
    elif args.type == "emissive":
        params = {
            "color": args.color,
            "intensity": args.intensity,
            "pulse_speed": args.pulse_speed,
            "pulse_min": args.pulse_min,
            "flicker_speed": args.flicker_speed,
            "flicker_amount": args.flicker_amount,
            "noise_scale": args.noise_scale,
            "noise_strength": args.noise_strength,
            "panner_speed": args.panner_speed,
            "rim_color": args.rim_color,
            "rim_intensity": args.rim_intensity,
            "fresnel_exponent": args.fresnel_exponent,
        }
        text = gm.write_emissive_tres(params)
    else:  # galaxy
        params = {
            "color_a": args.color_a,
            "color_b": args.color_b,
            "intensity": args.intensity,
            "star_intensity": args.star_intensity,
            "parallax_depth": args.parallax_depth,
            "nebula_scale": args.nebula_scale,
            "star_scale": args.star_scale,
            "star_density": args.star_density,
            "twinkle_speed": args.twinkle_speed,
            "pan_speed": args.pan_speed,
        }
        text = gm.write_galaxy_tres(params)

    out_dir_fs.mkdir(parents=True, exist_ok=True)
    material_fs_path.write_text(text, encoding="utf-8")
    _log(args.quiet, f"[2/3] Wrote {material_res_path}")
    for kind, res_path in textures_res.items():
        _log(args.quiet, f"      {kind:9s} -> {res_path}")

    # Optional headless import so Godot generates .import files and checks the resource.
    import_status = "skipped"
    import_log = work_root / f"{name}_godot_import.log"
    godot_exe = _find_godot(args, cfg)
    if not args.no_import and godot_exe:
        _log(args.quiet, f"[3/3] Running Godot headless import: {godot_exe}")
        cmd = [godot_exe, "--headless", "--path", str(project_root), "--import"]
        t0 = time.time()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(project_root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=args.timeout,
                text=True,
                errors="replace",
            )
            import_log.write_text(proc.stdout or "", encoding="utf-8")
            import_status = "ok" if proc.returncode == 0 else f"exit {proc.returncode}"
            _log(args.quiet, f"      Godot import finished in {time.time() - t0:.1f}s ({import_status}); log: {import_log}")
        except subprocess.TimeoutExpired:
            import_log.write_text("Godot import timed out\n", encoding="utf-8")
            import_status = "timeout"
            warnings.append(f"Godot headless import timed out after {args.timeout}s")
        except Exception as ex:
            import_status = f"failed: {ex}"
            warnings.append(f"Godot headless import failed: {ex}")
    else:
        _log(args.quiet, "[3/3] Skipping Godot headless import (no Godot executable found or --no_import). Open the project in the Godot editor once to import the PNG textures.")

    result = {
        "ok": material_fs_path.is_file(),
        "engine": "godot",
        "type": args.type,
        "asset_path": material_res_path,
        "material_file": str(material_fs_path),
        "asset_folder": out_dir_res,
        "textures": textures_res,
        "texture_source": texture_info,
        "parameters": params,
        "import_status": import_status,
        "import_log": str(import_log) if import_log.is_file() else "",
        "warnings": warnings,
    }
    result_path = work_root / f"{name}_result.json"
    common.write_json(result_path, result)
    common.write_json(reports_dir / f"{name}_last.json", result)

    for w in warnings:
        print(f"  WARNING: {w}")
    print("OK: Godot material created and saved.")
    print(f"  Material : {material_res_path}")
    print(f"  File     : {material_fs_path}")
    if textures_res:
        print("  Textures :")
        for kind, res_path in textures_res.items():
            print(f"    {kind:9s}: {res_path}")
    print(f"  Import   : {import_status}")
    print(f"  Result   : {result_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
