"""Godot 4 material writer helpers for Universal Material Importer.

Writes plain-text Godot ``.tres`` resources (ORMMaterial3D, StandardMaterial3D,
or ShaderMaterial with an embedded Shader) next to their PNG maps.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import universal_material_importer_common as common

CONFIG_DEFAULTS = {
    "materials_path": "res://Materials",
    "material_prefix": "M_",
    "instance_prefix": "MI_",
    "texture_prefix": "T_",
    "texture_suffixes": {
        "basecolor": "BaseColor",
        "normal": "Normal",
        "orm": "ORM",
        "height": "Height",
    },
    "working_folder": "Saved/UniversalMaterialImporter",
    "godot_executable": "",
}


def validate_config(cfg: dict) -> dict:
    path = cfg.get("materials_path")
    if not isinstance(path, str) or not path.strip().startswith("res://") or len(path.strip()) <= 6:
        raise common.ConfigError("'materials_path' must be a Godot res:// path like res://Materials")
    path = path.strip().rstrip("/")
    if "\\" in path or "//" in path[6:]:
        raise common.ConfigError(f"'materials_path' must use forward slashes and single slashes (got {cfg.get('materials_path')!r})")
    cfg["materials_path"] = path
    for key in ("material_prefix", "instance_prefix", "texture_prefix"):
        cfg[key] = common.check_prefix(key, cfg.get(key))
    for kind in ("basecolor", "normal", "orm", "height"):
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
    exe = cfg.get("godot_executable", "")
    if not isinstance(exe, str):
        raise common.ConfigError("'godot_executable' must be a string")
    cfg["godot_executable"] = exe.strip()
    return cfg


def texture_file_name(cfg: dict, material_name: str, kind: str) -> str:
    return f"{cfg['texture_prefix']}{material_name}_{cfg['texture_suffixes'][kind]}.png"


def res_to_fs(project_root: Path, res_path: str) -> Path:
    if not res_path.startswith("res://"):
        raise ValueError(f"Not a res:// path: {res_path}")
    return project_root.joinpath(*res_path[6:].split("/"))


def _num(v) -> str:
    return f"{float(v):.6g}"


def _color(rgb, alpha: float = 1.0) -> str:
    r, g, b = (list(rgb) + [0.0, 0.0, 0.0])[:3]
    return f"Color({_num(r)}, {_num(g)}, {_num(b)}, {_num(alpha)})"


def _vec2(xy) -> str:
    return f"Vector2({_num(xy[0])}, {_num(xy[1])})"


def _tres_header(rtype: str, ext_resources: list[tuple[str, str]]) -> list[str]:
    lines = []
    if ext_resources:
        lines.append(f'[gd_resource type="{rtype}" load_steps={len(ext_resources) + 1} format=3]')
    else:
        lines.append(f'[gd_resource type="{rtype}" format=3]')
    lines.append("")
    for res_path, res_id in ext_resources:
        lines.append(f'[ext_resource type="Texture2D" path="{res_path}" id="{res_id}"]')
    if ext_resources:
        lines.append("")
    return lines


def write_pbr_tres(material_path: str, textures: dict[str, str], params: dict) -> str:
    ext = []
    ids = {}
    for kind, res_path in textures.items():
        res_id = f"1_{kind}"
        ids[kind] = res_id
        ext.append((res_path, res_id))
    lines = _tres_header("ORMMaterial3D", ext)
    tiling = params.get("tiling") or [1.0, 1.0]
    offset = params.get("offset") or [0.0, 0.0]
    lines.append("[resource]")
    lines.append(f"albedo_color = {_color(params.get('tint') or [1, 1, 1], 1.0)}")
    if "basecolor" in ids:
        lines.append(f'albedo_texture = ExtResource("{ids["basecolor"]}")')
    if "orm" in ids:
        lines.append(f'orm_texture = ExtResource("{ids["orm"]}")')
    if "normal" in ids:
        lines.append("normal_enabled = true")
        lines.append(f"normal_scale = {_num(params.get('normal_intensity', 1.0))}")
        lines.append(f'normal_texture = ExtResource("{ids["normal"]}")')
    if "height" in ids:
        lines.append("heightmap_enabled = true")
        # UE uses a 0.03 bump ratio; Godot's heightmap_scale is in texture-space units.
        lines.append(f"heightmap_scale = {_num(max(0.05, float(params.get('height_ratio', 0.03)) * 100.0))}")
        lines.append(f'heightmap_texture = ExtResource("{ids["height"]}")')
    lines.append(f"uv1_scale = Vector3({_num(tiling[0])}, {_num(tiling[1])}, 1)")
    lines.append(f"uv1_offset = Vector3({_num(offset[0])}, {_num(offset[1])}, 0)")
    lines.append("")
    return "\n".join(lines)


def write_glass_tres(params: dict) -> str:
    tint = params.get("tint") or [0.8, 0.9, 1.0]
    opacity = float(params.get("opacity", 0.25))
    roughness = float(params.get("roughness", 0.1))
    ior = float(params.get("ior", 1.45))
    lines = _tres_header("StandardMaterial3D", [])
    lines.append("[resource]")
    lines.append("transparency = 1")
    lines.append("cull_mode = 2")
    lines.append(f"albedo_color = {_color(tint, opacity)}")
    lines.append("metallic = 0.0")
    lines.append(f"roughness = {_num(roughness)}")
    lines.append("refraction_enabled = true")
    lines.append(f"refraction_scale = {_num(max(0.0, (ior - 1.0) * 0.1))}")
    lines.append("")
    return "\n".join(lines)


EMISSIVE_SHADER = """shader_type spatial;
render_mode unshaded;

uniform vec4 Color : source_color = vec4(1.0, 0.2, 0.05, 1.0);
uniform float Intensity = 10.0;
uniform float PulseSpeed = 3.0;
uniform float PulseMin = 0.35;
uniform float FlickerSpeed = 14.0;
uniform float FlickerAmount = 0.35;
uniform float NoiseScale = 5.0;
uniform float NoiseStrength = 0.35;
uniform vec2 PannerSpeed = vec2(0.05, 0.03);
uniform vec4 RimColor : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float RimIntensity = 2.0;
uniform float FresnelExponent = 3.0;

float hash21(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float amp = 0.5;
	for (int i = 0; i < 4; i++) {
		v += amp * value_noise(p);
		p *= 2.03;
		amp *= 0.5;
	}
	return v;
}

void fragment() {
	float t = TIME;
	float wave = 0.5 + 0.5 * sin(t * PulseSpeed);
	float fl = 0.5 + 0.5 * sin(t * FlickerSpeed + sin(t * FlickerSpeed * 0.37) * 2.3);
	float flick = mix(1.0, fl, clamp(FlickerAmount, 0.0, 1.0));
	float pulse = clamp(mix(PulseMin, 1.0, wave) * flick, 0.0, 1.0);
	vec2 uv = UV + PannerSpeed * t;
	float n = fbm(uv * NoiseScale);
	float mask = mix(1.0, n, clamp(NoiseStrength, 0.0, 1.0));
	float fres = pow(1.0 - clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0), max(FresnelExponent, 0.001));
	vec3 core = Color.rgb * Intensity * pulse * mask;
	vec3 rim = RimColor.rgb * RimIntensity * fres;
	ALBEDO = core + rim;
}
"""

GALAXY_SHADER = """shader_type spatial;
render_mode unshaded, cull_disabled;

uniform vec4 ColorA : source_color = vec4(0.1, 0.02, 0.3, 1.0);
uniform vec4 ColorB : source_color = vec4(0.0, 0.6, 1.0, 1.0);
uniform float Intensity = 4.0;
uniform float StarIntensity = 1.5;
uniform float ParallaxDepth = 0.06;
uniform float NebulaScale = 3.0;
uniform float StarScale = 24.0;
uniform float StarDensity = 0.85;
uniform float TwinkleSpeed = 2.0;
uniform vec2 PanSpeed = vec2(0.02, 0.01);

float hash21(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float amp = 0.5;
	for (int i = 0; i < 4; i++) {
		v += amp * value_noise(p);
		p *= 2.03;
		amp *= 0.5;
	}
	return v;
}

float star_field(vec2 uv, float scale, float density) {
	vec2 p = uv * scale;
	vec2 ip = floor(p);
	vec2 fp = fract(p) - 0.5;
	float h = hash21(ip);
	vec2 off = vec2(fract(h * 17.13), fract(h * 29.71)) - 0.5;
	float d = length(fp - off * 0.6);
	float star = (1.0 - smoothstep(0.0, 0.17, d)) * step(density, h);
	float tw = 0.65 + 0.35 * sin(TIME * TwinkleSpeed * (0.6 + h * 2.4) + h * 43.0);
	return star * tw;
}

void fragment() {
	vec2 uv = UV + PanSpeed * TIME;
	vec2 view_shift = normalize(VIEW).xy * ParallaxDepth * 0.25;
	float n1 = fbm((uv + view_shift) * NebulaScale);
	float n2 = fbm((uv * 2.3 + 4.7 - view_shift * 0.6) * NebulaScale);
	float mask = pow(clamp(n1 * n2 * 1.6, 0.0, 1.0), 1.4);
	float mixv = clamp(0.5 + 0.5 * sin(uv.x * 2.7 + uv.y * 3.3 + n1 * 3.2), 0.0, 1.0);
	vec3 neb = mix(ColorA.rgb, ColorB.rgb, mixv) * mask * Intensity;
	vec3 st = star_field(uv + view_shift * 0.5, StarScale, StarDensity) * vec3(0.85, 0.92, 1.0);
	st += star_field(uv * 1.83 + vec2(17.0, 9.0), StarScale, StarDensity * 0.97) * vec3(1.0, 0.9, 0.8) * 0.6;
	ALBEDO = neb + st * StarIntensity;
}
"""


def _shader_material_tres(shader_code: str, param_lines: list[str]) -> str:
    code = shader_code.replace('"', '\\"')
    lines = [
        '[gd_resource type="ShaderMaterial" format=3]',
        "",
        '[sub_resource type="Shader" id="Shader_universal_material_importer"]',
        f'code = "{code}"',
        "",
        "[resource]",
        "render_priority = 0",
        'shader = SubResource("Shader_universal_material_importer")',
    ]
    lines.extend(param_lines)
    lines.append("")
    return "\n".join(lines)


def write_emissive_tres(params: dict) -> str:
    p = [
        ("Color", _color(params["color"], 1.0)),
        ("Intensity", _num(params["intensity"])),
        ("PulseSpeed", _num(params["pulse_speed"])),
        ("PulseMin", _num(params["pulse_min"])),
        ("FlickerSpeed", _num(params["flicker_speed"])),
        ("FlickerAmount", _num(params["flicker_amount"])),
        ("NoiseScale", _num(params["noise_scale"])),
        ("NoiseStrength", _num(params["noise_strength"])),
        ("PannerSpeed", _vec2(params["panner_speed"])),
        ("RimColor", _color(params["rim_color"], 1.0)),
        ("RimIntensity", _num(params["rim_intensity"])),
        ("FresnelExponent", _num(params["fresnel_exponent"])),
    ]
    return _shader_material_tres(
        EMISSIVE_SHADER, [f"shader_parameter/{name} = {value}" for name, value in p]
    )


def write_galaxy_tres(params: dict) -> str:
    p = [
        ("ColorA", _color(params["color_a"], 1.0)),
        ("ColorB", _color(params["color_b"], 1.0)),
        ("Intensity", _num(params["intensity"])),
        ("StarIntensity", _num(params["star_intensity"])),
        ("ParallaxDepth", _num(params["parallax_depth"])),
        ("NebulaScale", _num(params["nebula_scale"])),
        ("StarScale", _num(params["star_scale"])),
        ("StarDensity", _num(params["star_density"])),
        ("TwinkleSpeed", _num(params["twinkle_speed"])),
        ("PanSpeed", _vec2(params["pan_speed"])),
    ]
    return _shader_material_tres(
        GALAXY_SHADER, [f"shader_parameter/{name} = {value}" for name, value in p]
    )
