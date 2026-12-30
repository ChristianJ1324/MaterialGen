#!/usr/bin/env python3
"""Universal Material Importer - Unity material generator.

Generates seamless procedural PBR textures (or imports an external PBR folder),
converts them to Unity-friendly maps (OpenGL-style normal, MetallicSmoothness,
AO) and creates a Unity Material asset through the Unity Editor in batch mode.
Supports URP Lit and Built-in Standard (HDRP is not supported).

Outputs (defaults, configurable in unity/universal_material_importer_config.json):
    Assets/Materials/<Folder>/<Name>.mat
    Assets/Materials/<Folder>/T_<Name>_{BaseColor,Normal,MetallicSmoothness,AO,Height}.png
    Assets/Materials/UniversalMaterialImporterShaders/...  (emissive/galaxy shaders)
    Assets/Editor/UniversalMaterialImporter/UniversalMaterialImporterUnity.cs  (auto-installed editor helper)

See unity/TUTORIAL.md for setup and config details.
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

CONFIG_DEFAULTS = {
    "materials_path": "Assets/Materials",
    "shaders_path": "Assets/Materials/UniversalMaterialImporterShaders",
    "editor_script_path": "Assets/Editor/UniversalMaterialImporter/UniversalMaterialImporterUnity.cs",
    "material_prefix": "M_",
    "instance_prefix": "MI_",
    "texture_prefix": "T_",
    "texture_suffixes": {
        "basecolor": "BaseColor",
        "normal": "Normal",
        "metallic_smoothness": "MetallicSmoothness",
        "occlusion": "AO",
        "height": "Height",
    },
    "working_folder": "Saved/UniversalMaterialImporter",
    "unity_executable": "",
}

TEX_KINDS = ("basecolor", "normal", "metallic_smoothness", "occlusion", "height")


def _check_assets_path(field: str, value) -> str:
    if not isinstance(value, str) or not value.strip().startswith("Assets/"):
        raise common.ConfigError(f"'{field}' must be a project-relative Unity path starting with Assets/ (got {value!r})")
    path = value.strip().replace("\\", "/").rstrip("/")
    if ".." in path.split("/") or "//" in path:
        raise common.ConfigError(f"'{field}' must stay inside Assets/ and use single forward slashes (got {value!r})")
    return path


def validate_config(cfg: dict) -> dict:
    cfg["materials_path"] = _check_assets_path("materials_path", cfg.get("materials_path"))
    cfg["shaders_path"] = _check_assets_path("shaders_path", cfg.get("shaders_path"))
    script = _check_assets_path("editor_script_path", cfg.get("editor_script_path"))
    if not script.lower().endswith(".cs"):
        raise common.ConfigError("'editor_script_path' must end with .cs")
    cfg["editor_script_path"] = script
    for key in ("material_prefix", "instance_prefix", "texture_prefix"):
        cfg[key] = common.check_prefix(key, cfg.get(key))
    for kind in TEX_KINDS:
        cfg["texture_suffixes"][kind] = common.check_asset_name(
            f"texture_suffixes.{kind}", cfg["texture_suffixes"].get(kind)
        )
    work = cfg.get("working_folder")
    if not isinstance(work, str) or not work.strip():
        raise common.ConfigError("'working_folder' must be a non-empty relative path like Saved/UniversalMaterialImporter")
    work_norm = work.strip().replace("\\", "/").strip("/")
    if not work_norm or ".." in work_norm.split("/") or ":" in work_norm:
        raise common.ConfigError(f"'working_folder' must stay inside the project folder (got {work!r})")
    cfg["working_folder"] = work_norm
    exe = cfg.get("unity_executable", "")
    if not isinstance(exe, str):
        raise common.ConfigError("'unity_executable' must be a string")
    cfg["unity_executable"] = exe.strip()
    return cfg


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="unity/generate_material.py",
        description="Generate a Unity Material asset and its PBR textures using the Unity Editor in batch mode.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  python unity/generate_material.py --type pbr --name M_Concrete --preset concrete\n"
            "  python unity/generate_material.py --type pbr --name M_Brick --textures_dir \"D:\\Textures\\Brick\"\n"
            "  python unity/generate_material.py --type glass --name M_FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15\n"
            "  python unity/generate_material.py --type emissive --name M_HazardNeon --color 1.0,0.15,0.05 --intensity 12\n"
            "  python unity/generate_material.py --type galaxy --name M_DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0\n"
        ),
    )
    common.add_common_arguments(p, "Unity")
    p.add_argument("--unity", default=None, help="path to Unity.exe (default: $UNITY_EDITOR, config unity_executable, or newest Unity Hub install)")
    return p


def _log(quiet: bool, msg: str) -> None:
    if not quiet:
        print(msg, flush=True)


def _find_unity(args, cfg) -> str | None:
    # Explicit overrides first, then real Hub editor installs, then PATH.
    # (Unity Hub installs a small PATH shim under %LOCALAPPDATA%\Unity\bin that
    # does not accept Editor batch arguments, so prefer the Hub Editor.exe.)
    candidates = [
        args.unity,
        os.environ.get("UNITY_EDITOR"),
        cfg.get("unity_executable"),
    ]
    for hub in (
        Path(r"C:\Program Files\Unity\Hub\Editor"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Unity" / "Hub" / "Editor",
        Path("/Applications/Unity/Hub/Editor"),
        Path.home() / "Unity" / "Hub" / "Editor",
    ):
        if hub.is_dir():
            for version_dir in sorted(hub.iterdir(), reverse=True):
                for rel in ("Editor/Unity.exe", "Unity.app/Contents/MacOS/Unity", "Editor/Unity"):
                    cand = version_dir / rel
                    if cand.is_file():
                        candidates.append(str(cand))
    candidates.extend([shutil.which("Unity"), shutil.which("unity")])
    for cand in candidates:
        if cand and Path(cand).is_file():
            return str(Path(cand).resolve())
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
            CONFIG_DEFAULTS,
            validate_config,
            TOOL_DIR,
            "universal_material_importer_config.json",
            "UNIVERSAL_MATERIAL_IMPORTER_UNITY_CONFIG",
            args.config,
        )
    except common.ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2

    try:
        project_root = common.find_project_root(
            args.project, [Path.cwd(), TOOL_DIR, REPO_ROOT], ["Assets", "ProjectSettings"]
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
        materials_root = _check_assets_path("output folder", args.destination or cfg["materials_path"])
    except common.ConfigError as ex:
        print(f"ERROR: {ex}")
        return 2

    dest_assets = f"{materials_root}/{folder}"
    dest_fs = project_root.joinpath(*dest_assets.split("/"))
    material_asset_path = f"{dest_assets}/{name}.mat"
    material_fs_path = project_root.joinpath(*material_asset_path.split("/"))

    if material_fs_path.exists() and not args.force:
        print(f"ERROR: material already exists: {material_asset_path} (pass --force to replace)")
        return 1

    unity_exe = _find_unity(args, cfg)
    if not unity_exe:
        print(
            "ERROR: Unity Editor not found. Pass --unity <path to Unity.exe>, set UNITY_EDITOR, "
            "or set unity_executable in unity/universal_material_importer_config.json."
        )
        return 2

    work_root = project_root.joinpath(*cfg["working_folder"].split("/"))
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    work_dir = work_root / "Textures" / name

    _log(args.quiet, f"[1/4] Preparing {args.type} material '{name}' for Unity project: {project_root}")

    warnings: list[str] = []
    texture_info: dict = {}
    textures_job: list[dict] = []
    params: dict = {}
    scalars: list[dict] = []
    colors: list[dict] = []
    vectors: list[dict] = []

    def add_color(param_name, rgb, alpha=1.0):
        colors.append({"name": param_name, "r": float(rgb[0]), "g": float(rgb[1]), "b": float(rgb[2]), "a": float(alpha)})

    def add_scalar(param_name, value):
        scalars.append({"name": param_name, "value": float(value)})

    def add_vector(param_name, x, y):
        vectors.append({"name": param_name, "x": float(x), "y": float(y), "z": 0.0, "w": 0.0})

    if args.type == "pbr":
        found, warnings, texture_info = common.prepare_pbr_sources(args, work_dir, name)
        dest_fs.mkdir(parents=True, exist_ok=True)

        def tex_path(kind: str) -> Path:
            return dest_fs / f"{cfg['texture_prefix']}{name}_{cfg['texture_suffixes'][kind]}.png"

        def tex_asset(kind: str) -> str:
            return f"{dest_assets}/{tex_path(kind).name}"

        if "basecolor" in found:
            common.write_png(found["basecolor"], tex_path("basecolor"))
            textures_job.append({"kind": "basecolor", "asset_path": tex_asset("basecolor")})
        if "normal" in found:
            common.write_normal(found["normal"], tex_path("normal"), args.normal_format)
            textures_job.append({"kind": "normal", "asset_path": tex_asset("normal")})
        if "orm" in found:
            common.write_unity_maps(
                found["orm"],
                tex_path("metallic_smoothness"),
                tex_path("occlusion"),
                roughness_mult=args.roughness_mult,
                metallic_mult=args.metallic_mult,
                ao_strength=args.ao_strength,
            )
            textures_job.append({"kind": "metallic_smoothness", "asset_path": tex_asset("metallic_smoothness")})
            textures_job.append({"kind": "occlusion", "asset_path": tex_asset("occlusion")})
        else:
            warnings.append("No ORM/AO/Roughness/Metallic maps found; metallic and smoothness stay at defaults.")
        if "height" in found:
            common.write_png(found["height"], tex_path("height"))
            textures_job.append({"kind": "height", "asset_path": tex_asset("height")})
        texture_info["outputs"] = [t["asset_path"] for t in textures_job]

        add_color("tint", args.tint, 1.0)
        add_scalar("normal_intensity", args.normal_intensity)
        add_vector("tiling", args.tiling[0], args.tiling[1])
        add_vector("offset", args.offset[0], args.offset[1])
        params = {
            "tint": args.tint,
            "tiling": args.tiling,
            "offset": args.offset,
            "normal_intensity": args.normal_intensity,
            "roughness_mult": args.roughness_mult,
            "metallic_mult": args.metallic_mult,
            "ao_strength": args.ao_strength,
        }
    elif args.type == "glass":
        add_color("tint", args.tint, args.opacity)
        add_scalar("roughness", args.roughness)
        add_scalar("opacity", args.opacity)
        add_scalar("ior", args.ior)
        add_scalar("reflection_strength", args.reflection_strength)
        add_scalar("fresnel_exponent", args.fresnel_exponent)
        params = {
            "tint": args.tint,
            "roughness": args.roughness,
            "opacity": args.opacity,
            "ior": args.ior,
        }
    elif args.type == "emissive":
        add_color("_Color", args.color, 1.0)
        add_color("_RimColor", args.rim_color, 1.0)
        add_scalar("_Intensity", args.intensity)
        add_scalar("_PulseSpeed", args.pulse_speed)
        add_scalar("_PulseMin", args.pulse_min)
        add_scalar("_FlickerSpeed", args.flicker_speed)
        add_scalar("_FlickerAmount", args.flicker_amount)
        add_scalar("_NoiseScale", args.noise_scale)
        add_scalar("_NoiseStrength", args.noise_strength)
        add_scalar("_RimIntensity", args.rim_intensity)
        add_scalar("_FresnelExponent", args.fresnel_exponent)
        add_vector("_PannerSpeed", args.panner_speed[0], args.panner_speed[1])
        params = {
            "color": args.color,
            "intensity": args.intensity,
            "panner_speed": args.panner_speed,
        }
    else:  # galaxy
        add_color("_ColorA", args.color_a, 1.0)
        add_color("_ColorB", args.color_b, 1.0)
        add_scalar("_Intensity", args.intensity)
        add_scalar("_StarIntensity", args.star_intensity)
        add_scalar("_ParallaxDepth", args.parallax_depth)
        add_scalar("_NebulaScale", args.nebula_scale)
        add_scalar("_StarScale", args.star_scale)
        add_scalar("_StarDensity", args.star_density)
        add_scalar("_TwinkleSpeed", args.twinkle_speed)
        add_vector("_PanSpeed", args.pan_speed[0], args.pan_speed[1])
        params = {
            "color_a": args.color_a,
            "color_b": args.color_b,
            "intensity": args.intensity,
            "star_intensity": args.star_intensity,
        }

    # Make sure the editor helper script exists in the Unity project.
    script_src = TOOL_DIR / "Editor" / "UniversalMaterialImporterUnity.cs"
    script_dst = project_root.joinpath(*cfg["editor_script_path"].split("/"))
    if not script_src.is_file():
        print(f"ERROR: missing Unity editor script: {script_src}")
        return 2
    if not script_dst.is_file() or script_dst.read_text(encoding="utf-8") != script_src.read_text(encoding="utf-8"):
        script_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(script_src, script_dst)
        _log(args.quiet, f"      Installed Unity editor helper: {cfg['editor_script_path']}")

    job = {
        "type": args.type,
        "asset_name": name,
        "asset_folder": folder,
        "materials_path": materials_root,
        "material_asset_path": material_asset_path,
        "shaders_path": cfg["shaders_path"],
        "force": bool(args.force),
        "textures": textures_job,
        "scalars": scalars,
        "colors": colors,
        "vectors": vectors,
        "emissive_shader_urp": str((TOOL_DIR / "Shaders" / "UniversalMaterialImporterEmissive_URP.shader").resolve()) if args.type == "emissive" else "",
        "emissive_shader_builtin": str((TOOL_DIR / "Shaders" / "UniversalMaterialImporterEmissive_BuiltIn.shader").resolve()) if args.type == "emissive" else "",
        "galaxy_shader_urp": str((TOOL_DIR / "Shaders" / "UniversalMaterialImporterGalaxy_URP.shader").resolve()) if args.type == "galaxy" else "",
        "galaxy_shader_builtin": str((TOOL_DIR / "Shaders" / "UniversalMaterialImporterGalaxy_BuiltIn.shader").resolve()) if args.type == "galaxy" else "",
    }
    job_path = work_root / f"{name}_unity_job.json"
    result_path = work_root / f"{name}_unity_result.json"
    log_path = work_root / f"{name}_unity.log"
    common.write_json(job_path, job)
    if result_path.exists():
        try:
            result_path.unlink()
        except OSError:
            pass

    env = os.environ.copy()
    env["UNIVERSAL_MATERIAL_IMPORTER_JOB"] = str(job_path)
    env["UNIVERSAL_MATERIAL_IMPORTER_RESULT"] = str(result_path)

    cmd = [
        unity_exe,
        "-batchmode",
        "-nographics",
        "-quit",
        "-projectPath", str(project_root),
        "-executeMethod", "UniversalMaterialImporter.Editor.UniversalMaterialImporterUnity.RunJob",
        "-logFile", str(log_path),
    ]
    _log(args.quiet, f"[2/4] Launching Unity Editor (batchmode) ...")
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
        print(f"ERROR: Unity timed out after {args.timeout}s. Log: {log_path}")
        return 2
    _log(
        args.quiet,
        f"      Unity finished in {time.time() - t0:.1f}s (exit code {rc}); log: {log_path}",
    )

    if not result_path.is_file():
        print("ERROR: Unity produced no result file. Common causes: Unity is not licensed/activated, or the editor script failed to compile.")
        print(f"Job:  {job_path}")
        print(f"Log:  {log_path}")
        print("--- log tail ---")
        print(common.tail_of_file(log_path))
        return 1

    result = json.loads(result_path.read_text(encoding="utf-8"))
    common.write_json(reports_dir / f"{name}_last.json", result)
    for w in (result.get("warnings") or []) + warnings:
        print(f"  WARNING: {w}")

    if not result.get("ok"):
        print("FAILED: Unity material generation did not complete cleanly.")
        if result.get("error"):
            print(result["error"])
        print(f"Result: {result_path}")
        print(f"Log:    {log_path}")
        print("--- log tail ---")
        print(common.tail_of_file(log_path))
        return 1

    print("OK: Unity material created and saved.")
    print(f"  Material : {result.get('asset_path')}")
    print(f"  Shader   : {result.get('shader')}  [{result.get('pipeline')} pipeline]")
    print(f"  Saved    : {result.get('saved')}")
    if textures_job:
        print("  Textures :")
        for t in textures_job:
            print(f"    {t['kind']:20s}: {t['asset_path']}")
    print(f"  Result   : {result_path}")
    print(f"  Log      : {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
