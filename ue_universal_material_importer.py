"""UE 5.9 Editor-Python material pipeline worker.

Runs INSIDE Unreal (UnrealEditor-Cmd.exe -run=pythonscript, or the live editor).
Paths and asset names come from universal_material_importer_config.json (next to this file,
or $UNIVERSAL_MATERIAL_IMPORTER_CONFIG / the job's "config" block). With the default config
this creates:
    <masters_path>/M_Master_PBR
    <masters_path>/M_Master_Emissive
    <masters_path>/M_Master_Glass
    <masters_path>/M_Master_Galaxy
    <masters_path>/<defaults_folder>/T_Default_{BaseColor,Normal,ORM,Height}

and, from a job JSON:
    imports each material's textures into its own subfolder
        <generated_path>/<AssetFolder>/T_<Name>_*
    creates a MaterialInstanceConstant in the same subfolder
        <generated_path>/<AssetFolder>/<Name>
    wires all scalar / vector / texture / static-switch parameters
    saves and verifies every asset.

The public entry points are build_masters() and run_job(job_dict).
"""
from __future__ import annotations

import json
import os
import struct
import traceback
import zlib
from pathlib import Path

import unreal

import universal_material_importer_config as mgconfig

_CFG = mgconfig.load_config()


def set_config(config: dict | None) -> dict:
    """Replace the active configuration (used when a CLI job carries its config)."""
    global _CFG
    _CFG = mgconfig.normalize_config(config)
    return _CFG


def get_config() -> dict:
    return _CFG


mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
CMOT = unreal.CustomMaterialOutputType


# ----------------------------------------------------------------------------
# generic helpers
# ----------------------------------------------------------------------------
def _project_root() -> Path:
    try:
        content = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())
        return Path(os.path.abspath(content)).parent
    except Exception:
        return Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


def _saved_dir() -> Path:
    p = _project_root().joinpath(*_CFG["working_folder"].split("/"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _write_solid_png(path: Path, rgb: tuple[int, int, int], size: int = 16) -> None:
    """Minimal pure-Python RGB PNG writer (no Pillow inside UE Python)."""
    r, g, b = rgb
    row = b"\x00" + bytes([r, g, b]) * size
    raw = row * size

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _delete_asset_if_exists(asset_path: str) -> None:
    if eal.does_asset_exist(asset_path):
        ok = eal.delete_asset(asset_path)
        unreal.log(f"UNIVERSAL_MATERIAL_IMPORTER delete {asset_path} -> {ok}")
        if eal.does_asset_exist(asset_path):
            raise RuntimeError(f"Could not delete existing asset {asset_path}")


def _ensure_dirs() -> None:
    for d in (_CFG["masters_path"], mgconfig.defaults_path(_CFG), _CFG["generated_path"]):
        eal.make_directory(d)


def _asset_folder_name(asset_name: str) -> str:
    """Subfolder for one material: asset name without the configured prefixes."""
    return mgconfig.strip_asset_prefix(asset_name, _CFG)


# ----------------------------------------------------------------------------
# textures
# ----------------------------------------------------------------------------
def configure_texture(tex, kind: str) -> None:
    cs = unreal.TextureCompressionSettings
    if kind == "basecolor":
        tex.set_editor_property("compression_settings", cs.TC_DEFAULT)
        tex.set_editor_property("srgb", True)
    elif kind == "normal":
        tex.set_editor_property("compression_settings", cs.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
        try:
            tex.set_editor_property("flip_green_channel", False)
        except Exception:
            pass
    elif kind in ("orm", "height"):
        tex.set_editor_property("compression_settings", cs.TC_MASKS)
        tex.set_editor_property("srgb", False)
    elif kind == "grayscale":
        tex.set_editor_property("compression_settings", cs.TC_GRAYSCALE)
        tex.set_editor_property("srgb", False)
    else:
        raise ValueError(f"Unknown texture kind '{kind}'")
    try:
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
    except Exception:
        pass


def import_texture(source_path: str, dest_path: str, asset_name: str, kind: str) -> str:
    """Import one image as a Texture2D, configure compression/sRGB and save."""
    src = Path(source_path)
    if not src.is_file():
        raise FileNotFoundError(f"Texture source not found: {source_path}")
    eal.make_directory(dest_path)
    full_path = f"{dest_path}/{asset_name}"

    task = unreal.AssetImportTask()
    task.set_editor_property("filename", str(src))
    task.set_editor_property("destination_path", dest_path)
    task.set_editor_property("destination_name", asset_name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("replace_existing_settings", True)
    task.set_editor_property("save", False)
    asset_tools.import_asset_tasks([task])

    tex = eal.load_asset(full_path)
    if tex is None:
        try:
            paths = task.get_editor_property("imported_object_paths")
        except Exception:
            paths = "?"
        raise RuntimeError(f"Texture import failed for {src} -> {full_path} (imported paths: {paths})")
    configure_texture(tex, kind)
    try:
        tex.post_edit_change()
    except Exception:
        pass
    saved = bool(eal.save_loaded_asset(tex, False))
    if not saved:
        raise RuntimeError(f"Failed to save imported texture {full_path}")
    unreal.log(f"UNIVERSAL_MATERIAL_IMPORTER texture imported {full_path} kind={kind} compression={tex.get_editor_property('compression_settings')} srgb={tex.get_editor_property('srgb')}")
    return full_path


def ensure_default_textures() -> dict:
    """Create/load tiny neutral default maps used as master material defaults."""
    _ensure_dirs()
    default_dir = mgconfig.defaults_path(_CFG)
    default_names = _CFG["default_texture_names"]
    specs = [
        ("basecolor", default_names["basecolor"], (180, 180, 180)),
        ("normal", default_names["normal"], (128, 128, 255)),
        ("orm", default_names["orm"], (255, 128, 0)),
        ("height", default_names["height"], (128, 128, 128)),
    ]
    tmp_dir = _saved_dir() / "defaults"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for kind, asset_name, rgb in specs:
        full_path = f"{default_dir}/{asset_name}"
        if not eal.does_asset_exist(full_path):
            src = tmp_dir / f"{asset_name}.png"
            _write_solid_png(src, rgb)
            import_texture(str(src), default_dir, asset_name, kind)
        tex = eal.load_asset(full_path)
        if tex is None:
            raise RuntimeError(f"Default texture missing: {full_path}")
        out[kind] = tex
    return out


# ----------------------------------------------------------------------------
# graph builder
# ----------------------------------------------------------------------------
class Graph:
    def __init__(self, material):
        self.mat = material
        self._x = -2200
        self._y = -900

    def _pos(self):
        x, y = self._x, self._y
        self._y += 190
        if self._y > 950:
            self._y = -900
            self._x += 300
        return x, y

    def add(self, cls, x=None, y=None):
        if x is None:
            x, y = self._pos()
        node = mel.create_material_expression(self.mat, cls, int(x), int(y))
        if node is None:
            raise RuntimeError(f"create_material_expression failed for {cls}")
        return node

    def constant(self, value: float):
        n = self.add(unreal.MaterialExpressionConstant)
        n.set_editor_property("r", float(value))
        return n

    def scalar(self, name: str, default: float, group: str, sort: int = 0):
        n = self.add(unreal.MaterialExpressionScalarParameter)
        n.set_editor_property("parameter_name", name)
        n.set_editor_property("default_value", float(default))
        n.set_editor_property("group", group)
        n.set_editor_property("sort_priority", int(sort))
        return n

    def vector(self, name: str, rgba, group: str, sort: int = 0):
        r, g, b, a = (list(rgba) + [1.0])[:4]
        n = self.add(unreal.MaterialExpressionVectorParameter)
        n.set_editor_property("parameter_name", name)
        n.set_editor_property("default_value", unreal.LinearColor(float(r), float(g), float(b), float(a)))
        n.set_editor_property("group", group)
        n.set_editor_property("sort_priority", int(sort))
        return n

    def switch(self, name: str, default: bool, group: str, sort: int = 0):
        n = self.add(unreal.MaterialExpressionStaticSwitchParameter)
        n.set_editor_property("parameter_name", name)
        n.set_editor_property("default_value", bool(default))
        n.set_editor_property("group", group)
        n.set_editor_property("sort_priority", int(sort))
        return n

    def texture_param(self, name: str, texture, sampler, group: str = "Maps", sort: int = 0):
        n = self.add(unreal.MaterialExpressionTextureSampleParameter2D)
        n.set_editor_property("parameter_name", name)
        n.set_editor_property("texture", texture)
        n.set_editor_property("sampler_type", sampler)
        n.set_editor_property("group", group)
        n.set_editor_property("sort_priority", int(sort))
        return n

    def mask(self, src, src_out: str, r: bool, g: bool, b: bool = False, a: bool = False):
        n = self.add(unreal.MaterialExpressionComponentMask)
        n.set_editor_property("r", bool(r))
        n.set_editor_property("g", bool(g))
        n.set_editor_property("b", bool(b))
        n.set_editor_property("a", bool(a))
        self.connect(src, src_out, n, "Input")
        return n

    def custom(self, description: str, code: str, inputs, output_type, x=None, y=None):
        """inputs: list of (pin_name, source_expr, source_output_name)."""
        c = self.add(unreal.MaterialExpressionCustom, x, y)
        c.set_editor_property("description", description)
        c.set_editor_property("code", code)
        c.set_editor_property("output_type", output_type)
        for pin_name, _, _ in inputs:
            mel.add_custom_input(c, pin_name)
        for pin_name, src, src_out in inputs:
            self.connect(src, src_out, c, pin_name)
        return c

    def connect(self, src, src_out: str, dst, dst_in: str):
        ok = mel.connect_material_expressions(src, src_out, dst, dst_in)
        if not ok:
            raise RuntimeError(
                f"connect_material_expressions failed: {src.get_name()}.{src_out!r} -> {dst.get_name()}.{dst_in!r}"
            )
        return ok

    def output(self, src, src_out: str, material_property):
        ok = mel.connect_material_property(src, src_out, material_property)
        if not ok:
            raise RuntimeError(f"connect_material_property failed: {src.get_name()}.{src_out!r} -> {material_property}")
        return ok


def _new_or_existing_material(asset_name: str, folder: str):
    eal.make_directory(folder)
    path = f"{folder}/{asset_name}"
    if eal.does_asset_exist(path):
        mat = eal.load_asset(path)
    else:
        mat = asset_tools.create_asset(asset_name, folder, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError(f"Could not create/load material {path}")
    return mat


def _reset_material(
    mat,
    shading_model,
    blend_mode=unreal.BlendMode.BLEND_OPAQUE,
    two_sided: bool = False,
    refraction_method=None,
    translucency_lighting_mode=None,
):
    mel.delete_all_material_expressions(mat)
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_SURFACE)
    mat.set_editor_property("blend_mode", blend_mode)
    mat.set_editor_property("shading_model", shading_model)
    mat.set_editor_property("two_sided", bool(two_sided))
    mat.set_editor_property("opacity_mask_clip_value", 0.3333)
    if refraction_method is not None:
        mat.set_editor_property("refraction_method", refraction_method)
    if translucency_lighting_mode is not None:
        mat.set_editor_property("translucency_lighting_mode", translucency_lighting_mode)


# ----------------------------------------------------------------------------
# M_Master_PBR
# ----------------------------------------------------------------------------
def _build_pbr(mat, defaults) -> None:
    _reset_material(mat, unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    g = Graph(mat)
    MP = unreal.MaterialProperty
    ST = unreal.MaterialSamplerType

    # --- UV mapping: same object-local tiling as the environment masters, or world-aligned planar.
    #     Default: project LocalPosition * NonUniformScale (cm) / 250 on the dominant local axis,
    #     so any scaled BasicShape tiles at a constant 2.5 m repeat instead of stretching its UVs.
    #     UseWorldAligned switches to world-space planar projection (1 m repeat).
    uv_tiling = g.vector("UVTiling", (1.0, 1.0, 0.0, 0.0), "UV", 0)
    uv_offset = g.vector("UVOffset", (0.0, 0.0, 0.0, 0.0), "UV", 1)
    tiling_rg = g.mask(uv_tiling, "RGB", True, True)
    offset_rg = g.mask(uv_offset, "RGB", True, True)

    lp = g.add(unreal.MaterialExpressionLocalPosition)
    vn = g.add(unreal.MaterialExpressionVertexNormalWS)
    local_n = g.add(unreal.MaterialExpressionTransform)
    local_n.set_editor_property("transform_source_type", unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD)
    local_n.set_editor_property("transform_type", unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
    local_n_pins = mel.get_material_expression_input_names(local_n)
    local_n_pin = str(local_n_pins[0]) if local_n_pins else "Input"
    g.connect(vn, "", local_n, local_n_pin)
    local_uv = g.custom(
        "LocalScaledUV",
        "float3 scale = GetPrimitiveData(Parameters).NonUniformScale.xyz;\n"
        "float3 p = (LocalPos * scale) / 250.0;\n"
        "float3 an = abs(LocalN);\n"
        "if (an.z >= an.x && an.z >= an.y) return p.xy;\n"
        "if (an.x >= an.y) return float2(p.y, -p.z);\n"
        "return float2(p.x, -p.z);",
        [("LocalPos", lp, ""), ("LocalN", local_n, "")],
        CMOT.CMOT_FLOAT2,
    )
    local_mul = g.add(unreal.MaterialExpressionMultiply)
    g.connect(local_uv, "", local_mul, "A")
    g.connect(tiling_rg, "", local_mul, "B")
    local_add = g.add(unreal.MaterialExpressionAdd)
    g.connect(local_mul, "", local_add, "A")
    g.connect(offset_rg, "", local_add, "B")

    wp = g.add(unreal.MaterialExpressionWorldPosition)
    wa_uv = g.custom(
        "WorldAlignedUV",
        "float3 an = abs(N);\n"
        "float2 uv = (an.z >= an.x && an.z >= an.y) ? WP.xy : ((an.x >= an.y) ? WP.yz : WP.xz);\n"
        "return uv * 0.01;",
        [("WP", wp, "XYZ"), ("N", vn, "")],
        CMOT.CMOT_FLOAT2,
    )
    wa_mul = g.add(unreal.MaterialExpressionMultiply)
    g.connect(wa_uv, "", wa_mul, "A")
    g.connect(tiling_rg, "", wa_mul, "B")
    wa_add = g.add(unreal.MaterialExpressionAdd)
    g.connect(wa_mul, "", wa_add, "A")
    g.connect(offset_rg, "", wa_add, "B")

    use_wa = g.switch("UseWorldAligned", False, "UV", 2)
    g.connect(local_add, "", use_wa, "False")
    g.connect(wa_add, "", use_wa, "True")

    # --- textures (height sampled first, drives BumpOffset)
    height_tex = g.texture_param("HeightTex", defaults["height"], ST.SAMPLERTYPE_MASKS, "Maps", 3)
    g.connect(use_wa, "", height_tex, "UVs")

    height_ratio = g.scalar("HeightRatio", 0.03, "Surface", 5)
    bump = g.add(unreal.MaterialExpressionBumpOffset)
    bump.set_editor_property("reference_plane", 0.5)
    g.connect(use_wa, "", bump, "Coordinate")
    g.connect(height_tex, "R", bump, "Height")
    g.connect(height_ratio, "", bump, "HeightRatioInput")

    base_tex = g.texture_param("BaseColorTex", defaults["basecolor"], ST.SAMPLERTYPE_COLOR, "Maps", 0)
    g.connect(bump, "", base_tex, "UVs")
    norm_tex = g.texture_param("NormalTex", defaults["normal"], ST.SAMPLERTYPE_NORMAL, "Maps", 1)
    g.connect(bump, "", norm_tex, "UVs")
    orm_tex = g.texture_param("ORMTex", defaults["orm"], ST.SAMPLERTYPE_MASKS, "Maps", 2)
    g.connect(bump, "", orm_tex, "UVs")

    # --- parameters
    rough_mul = g.scalar("RoughnessMultiplier", 1.0, "Surface", 0)
    metal_mul = g.scalar("MetallicMultiplier", 1.0, "Surface", 1)
    normal_int = g.scalar("NormalIntensity", 1.0, "Surface", 2)
    ao_strength = g.scalar("AOStrength", 1.0, "Surface", 3)
    tint = g.vector("Tint", (1.0, 1.0, 1.0, 1.0), "Surface", 4)

    # --- base color = BaseColor.RGB * lerp(1, AO, AOStrength) * Tint
    one = g.constant(1.0)
    ao_factor = g.add(unreal.MaterialExpressionLinearInterpolate)
    g.connect(one, "", ao_factor, "A")
    g.connect(orm_tex, "R", ao_factor, "B")
    g.connect(ao_strength, "", ao_factor, "Alpha")
    base_ao = g.add(unreal.MaterialExpressionMultiply)
    g.connect(base_tex, "RGB", base_ao, "A")
    g.connect(ao_factor, "", base_ao, "B")
    base_final = g.add(unreal.MaterialExpressionMultiply)
    g.connect(base_ao, "", base_final, "A")
    g.connect(tint, "RGB", base_final, "B")
    g.output(base_final, "", MP.MP_BASE_COLOR)

    # --- normal with adjustable intensity
    normal_adj = g.custom(
        "NormalIntensity",
        "float3 n = Normal * 2.0 - 1.0;\nn.xy *= Strength;\nreturn normalize(n) * 0.5 + 0.5;",
        [("Normal", norm_tex, "RGB"), ("Strength", normal_int, "")],
        CMOT.CMOT_FLOAT3,
    )
    g.output(normal_adj, "", MP.MP_NORMAL)

    # --- roughness / metallic / AO
    rough_out = g.add(unreal.MaterialExpressionMultiply)
    g.connect(orm_tex, "G", rough_out, "A")
    g.connect(rough_mul, "", rough_out, "B")
    g.output(rough_out, "", MP.MP_ROUGHNESS)

    metal_out = g.add(unreal.MaterialExpressionMultiply)
    g.connect(orm_tex, "B", metal_out, "A")
    g.connect(metal_mul, "", metal_out, "B")
    g.output(metal_out, "", MP.MP_METALLIC)

    g.output(orm_tex, "R", MP.MP_AMBIENT_OCCLUSION)


# ----------------------------------------------------------------------------
# M_Master_Emissive
# ----------------------------------------------------------------------------
def _build_emissive(mat) -> None:
    _reset_material(mat, unreal.MaterialShadingModel.MSM_UNLIT)
    g = Graph(mat)
    MP = unreal.MaterialProperty

    color = g.vector("Color", (1.0, 0.2, 0.05, 1.0), "Emission", 0)
    intensity = g.scalar("Intensity", 10.0, "Emission", 1)
    pulse_speed = g.scalar("PulseSpeed", 3.0, "Pulse", 0)
    pulse_min = g.scalar("PulseMin", 0.35, "Pulse", 1)
    flicker_speed = g.scalar("FlickerSpeed", 14.0, "Pulse", 2)
    flicker_amt = g.scalar("FlickerAmount", 0.35, "Pulse", 3)

    time = g.add(unreal.MaterialExpressionTime)
    pulse = g.custom(
        "PulseFlicker",
        "float wave = 0.5 + 0.5 * sin(T * PSpeed);\n"
        "float fl = 0.5 + 0.5 * sin(T * FSpeed + sin(T * FSpeed * 0.37) * 2.3);\n"
        "float flick = lerp(1.0, fl, saturate(FAmt));\n"
        "return saturate(lerp(PMin, 1.0, wave) * flick);",
        [
            ("T", time, ""),
            ("PSpeed", pulse_speed, ""),
            ("PMin", pulse_min, ""),
            ("FSpeed", flicker_speed, ""),
            ("FAmt", flicker_amt, ""),
        ],
        CMOT.CMOT_FLOAT1,
    )

    # panned procedural noise mask
    noise_scale = g.scalar("NoiseScale", 5.0, "Noise Mask", 0)
    noise_strength = g.scalar("NoiseStrength", 0.35, "Noise Mask", 1)
    panner_speed = g.vector("PannerSpeed", (0.05, 0.03, 0.0, 0.0), "Noise Mask", 2)
    panner_rg = g.mask(panner_speed, "RGB", True, True)
    texcoord = g.add(unreal.MaterialExpressionTextureCoordinate)
    texcoord.set_editor_property("coordinate_index", 0)
    panner = g.add(unreal.MaterialExpressionPanner)
    panner.set_editor_property("fractional_part", False)
    g.connect(texcoord, "", panner, "Coordinate")
    g.connect(time, "", panner, "Time")
    g.connect(panner_rg, "", panner, "Speed")

    noise = g.custom(
        "NoiseMask",
        "float2 p = UV * Scale;\n"
        "float v = 0.5 + 0.5 * sin(p.x * 2.1 + sin(p.y * 1.3) * 1.6) * sin(p.y * 2.3 + sin(p.x * 1.7) * 1.4);\n"
        "float2 q = p * 2.03 + 7.1;\n"
        "float v2 = 0.5 + 0.5 * sin(q.x * 1.31 + cos(q.y * 1.7) * 1.2) * sin(q.y * 1.93 + cos(q.x * 1.1) * 1.1);\n"
        "return saturate(0.65 * v + 0.35 * v2);",
        [("UV", panner, ""), ("Scale", noise_scale, "")],
        CMOT.CMOT_FLOAT1,
    )
    one = g.constant(1.0)
    mask = g.add(unreal.MaterialExpressionLinearInterpolate)
    g.connect(one, "", mask, "A")
    g.connect(noise, "", mask, "B")
    g.connect(noise_strength, "", mask, "Alpha")

    # emissive core = Color * Intensity * Pulse * Mask
    inten = g.add(unreal.MaterialExpressionMultiply)
    g.connect(color, "RGB", inten, "A")
    g.connect(intensity, "", inten, "B")
    em1 = g.add(unreal.MaterialExpressionMultiply)
    g.connect(inten, "", em1, "A")
    g.connect(pulse, "", em1, "B")
    core = g.add(unreal.MaterialExpressionMultiply)
    g.connect(em1, "", core, "A")
    g.connect(mask, "", core, "B")

    # fresnel rim = RimColor * RimIntensity * Fresnel(Exponent)
    rim_color = g.vector("RimColor", (1.0, 1.0, 1.0, 1.0), "Rim", 0)
    rim_intensity = g.scalar("RimIntensity", 2.0, "Rim", 1)
    fresnel_exp = g.scalar("FresnelExponent", 3.0, "Rim", 2)
    fresnel = g.add(unreal.MaterialExpressionFresnel)
    fresnel.set_editor_property("base_reflect_fraction", 0.04)
    g.connect(fresnel_exp, "", fresnel, "ExponentIn")
    rim1 = g.add(unreal.MaterialExpressionMultiply)
    g.connect(fresnel, "", rim1, "A")
    g.connect(rim_intensity, "", rim1, "B")
    rim2 = g.add(unreal.MaterialExpressionMultiply)
    g.connect(rim1, "", rim2, "A")
    g.connect(rim_color, "RGB", rim2, "B")

    final = g.add(unreal.MaterialExpressionAdd)
    g.connect(core, "", final, "A")
    g.connect(rim2, "", final, "B")
    g.output(final, "", MP.MP_EMISSIVE_COLOR)


# ----------------------------------------------------------------------------
# M_Master_Glass
# ----------------------------------------------------------------------------
def _build_glass(mat) -> None:
    _reset_material(
        mat,
        unreal.MaterialShadingModel.MSM_THIN_TRANSLUCENT,
        blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT,
        two_sided=True,
        refraction_method=unreal.RefractionMode.RM_INDEX_OF_REFRACTION,
        translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING,
    )
    g = Graph(mat)
    MP = unreal.MaterialProperty

    tint = g.vector("Tint", (0.8, 0.9, 1.0, 1.0), "Glass", 0)
    roughness = g.scalar("Roughness", 0.1, "Glass", 1)
    opacity = g.scalar("Opacity", 0.25, "Glass", 2)
    ior = g.scalar("IOR", 1.45, "Refraction", 0)
    smudge_strength = g.scalar("SmudgeStrength", 0.25, "Smudge", 0)
    smudge_scale = g.scalar("SmudgeScale", 6.0, "Smudge", 1)
    reflection_strength = g.scalar("ReflectionStrength", 1.0, "Reflection", 0)
    fresnel_exp = g.scalar("FresnelExponent", 5.0, "Reflection", 1)

    texcoord = g.add(unreal.MaterialExpressionTextureCoordinate)
    texcoord.set_editor_property("coordinate_index", 0)
    smudge = g.custom(
        "SmudgeMask",
        "float2 p = UV * Scale;\n"
        "float v = 0.5 + 0.5 * sin(p.x * 1.9 + sin(p.y * 1.4) * 1.7) * sin(p.y * 2.3 + sin(p.x * 1.6) * 1.5);\n"
        "float v2 = 0.5 + 0.5 * sin(p.x * 4.7 + p.y * 3.1 + sin(p.y * 2.2) * 2.0);\n"
        "return saturate(0.6 * v + 0.4 * v2);",
        [("UV", texcoord, ""), ("Scale", smudge_scale, "")],
        CMOT.CMOT_FLOAT1,
    )
    smudge_rough = g.add(unreal.MaterialExpressionMultiply)
    g.connect(smudge, "", smudge_rough, "A")
    g.connect(smudge_strength, "", smudge_rough, "B")
    rough_final = g.add(unreal.MaterialExpressionAdd)
    g.connect(roughness, "", rough_final, "A")
    g.connect(smudge_rough, "", rough_final, "B")

    fresnel = g.add(unreal.MaterialExpressionFresnel)
    fresnel.set_editor_property("base_reflect_fraction", 0.04)
    g.connect(fresnel_exp, "", fresnel, "ExponentIn")
    spec = g.add(unreal.MaterialExpressionMultiply)
    g.connect(fresnel, "", spec, "A")
    g.connect(reflection_strength, "", spec, "B")

    g.output(tint, "RGB", MP.MP_BASE_COLOR)
    g.output(rough_final, "", MP.MP_ROUGHNESS)
    g.output(opacity, "", MP.MP_OPACITY)
    g.output(ior, "", MP.MP_REFRACTION)
    g.output(spec, "", MP.MP_SPECULAR)

    # ThinTranslucent shading model (UE 5.9) requires a ThinTranslucentMaterialOutput
    # node supplying the view-perpendicular transmittance color (tint).
    try:
        tt_out = g.add(unreal.MaterialExpressionThinTranslucentMaterialOutput)
        g.connect(tint, "RGB", tt_out, "TransmittanceColor")
    except Exception as ex:
        unreal.log_warning(f"UNIVERSAL_MATERIAL_IMPORTER ThinTranslucentMaterialOutput setup failed: {ex}")


# ----------------------------------------------------------------------------
# M_Master_Galaxy
# ----------------------------------------------------------------------------
def _build_galaxy(mat) -> None:
    _reset_material(
        mat,
        unreal.MaterialShadingModel.MSM_UNLIT,
        blend_mode=unreal.BlendMode.BLEND_OPAQUE,
        two_sided=True,
    )
    g = Graph(mat)
    MP = unreal.MaterialProperty

    color_a = g.vector("ColorA", (0.1, 0.02, 0.3, 1.0), "Colors", 0)
    color_b = g.vector("ColorB", (0.0, 0.6, 1.0, 1.0), "Colors", 1)
    intensity = g.scalar("Intensity", 4.0, "Emission", 0)
    star_intensity = g.scalar("StarIntensity", 1.5, "Emission", 1)
    parallax_depth = g.scalar("ParallaxDepth", 0.06, "Parallax", 0)
    nebula_scale = g.scalar("NebulaScale", 3.0, "Parallax", 1)
    star_scale = g.scalar("StarScale", 24.0, "Parallax", 2)
    star_density = g.scalar("StarDensity", 0.85, "Stars", 0)
    twinkle_speed = g.scalar("TwinkleSpeed", 2.0, "Stars", 1)
    pan_speed = g.vector("PanSpeed", (0.02, 0.01, 0.0, 0.0), "Motion", 0)

    texcoord = g.add(unreal.MaterialExpressionTextureCoordinate)
    texcoord.set_editor_property("coordinate_index", 0)
    time = g.add(unreal.MaterialExpressionTime)

    pan_rg = g.mask(pan_speed, "RGB", True, True)
    panner = g.add(unreal.MaterialExpressionPanner)
    panner.set_editor_property("fractional_part", False)
    g.connect(texcoord, "", panner, "Coordinate")
    g.connect(time, "", panner, "Time")
    g.connect(pan_rg, "", panner, "Speed")

    # multi-layer parallax: two chained BumpOffset nodes driven by procedural height fields
    neb_height = g.custom(
        "NebulaHeight",
        "float2 p = UV * Scale;\n"
        "float n1 = 0.5 + 0.5 * sin(p.x * 1.7 + sin(p.y * 1.3) * 1.6 + 0.7);\n"
        "float n2 = 0.5 + 0.5 * sin(p.y * 2.1 + sin(p.x * 1.9) * 1.5 + 2.1);\n"
        "return saturate(n1 * n2 * 1.5);",
        [("UV", panner, ""), ("Scale", nebula_scale, "")],
        CMOT.CMOT_FLOAT1,
    )
    bump_far = g.add(unreal.MaterialExpressionBumpOffset)
    bump_far.set_editor_property("reference_plane", 0.5)
    g.connect(panner, "", bump_far, "Coordinate")
    g.connect(neb_height, "", bump_far, "Height")
    g.connect(parallax_depth, "", bump_far, "HeightRatioInput")

    detail_height = g.custom(
        "DetailHeight",
        "float2 p = UV * Scale * 2.3 + 4.7;\n"
        "float n = 0.5 + 0.5 * sin(p.x * 2.1 + sin(p.y * 1.6) * 1.8) * sin(p.y * 2.6 + sin(p.x * 1.4) * 1.7);\n"
        "return saturate(n);",
        [("UV", bump_far, ""), ("Scale", nebula_scale, "")],
        CMOT.CMOT_FLOAT1,
    )
    near_ratio = g.add(unreal.MaterialExpressionMultiply)
    near_ratio_c = g.constant(0.65)
    g.connect(parallax_depth, "", near_ratio, "A")
    g.connect(near_ratio_c, "", near_ratio, "B")
    bump_near = g.add(unreal.MaterialExpressionBumpOffset)
    bump_near.set_editor_property("reference_plane", 0.5)
    g.connect(bump_far, "", bump_near, "Coordinate")
    g.connect(detail_height, "", bump_near, "Height")
    g.connect(near_ratio, "", bump_near, "HeightRatioInput")

    nebula = g.custom(
        "NebulaColor",
        "float2 p = UV * Scale;\n"
        "float n1 = 0.5 + 0.5 * sin(p.x * 1.7 + sin(p.y * 1.3 + T * 0.15) * 1.6);\n"
        "float n2 = 0.5 + 0.5 * sin(p.y * 2.3 + sin(p.x * 1.9 - T * 0.11) * 1.5 + 2.0);\n"
        "float mask = pow(saturate(n1 * n2 * 1.6), 1.4);\n"
        "float mixv = saturate(0.5 + 0.5 * sin(p.x * 0.9 + p.y * 1.1 + n1 * 3.2));\n"
        "float3 col = lerp(ColA, ColB, mixv);\n"
        "return col * mask;",
        [
            ("UV", bump_far, ""),
            ("T", time, ""),
            ("ColA", color_a, "RGB"),
            ("ColB", color_b, "RGB"),
            ("Scale", nebula_scale, ""),
        ],
        CMOT.CMOT_FLOAT3,
    )

    stars = g.custom(
        "Starfield",
        "float3 result = float3(0.0, 0.0, 0.0);\n"
        "float2 p = UV * Scale;\n"
        "float2 ip = floor(p);\n"
        "float2 fp = frac(p) - 0.5;\n"
        "float h = frac(sin(dot(ip, float2(127.1, 311.7))) * 43758.5453);\n"
        "float2 off = float2(frac(h * 17.13), frac(h * 29.71)) - 0.5;\n"
        "float d = length(fp - off * 0.6);\n"
        "float star = (1.0 - smoothstep(0.0, 0.17, d)) * step(Density, h);\n"
        "float tw = 0.65 + 0.35 * sin(T * TwSpeed * (0.6 + h * 2.4) + h * 43.0);\n"
        "float3 st = lerp(float3(0.55, 0.75, 1.0), float3(1.0, 0.82, 0.6), frac(h * 7.31));\n"
        "result += st * star * tw;\n"
        "float2 p2 = UV * Scale * 1.83 + float2(17.0, 9.0);\n"
        "float2 ip2 = floor(p2);\n"
        "float2 fp2 = frac(p2) - 0.5;\n"
        "float h2 = frac(sin(dot(ip2, float2(269.5, 183.3))) * 43758.5453);\n"
        "float d2 = length(fp2);\n"
        "float star2 = (1.0 - smoothstep(0.0, 0.11, d2)) * step(Density * 0.97, h2);\n"
        "result += float3(0.8, 0.9, 1.0) * star2 * (0.5 + 0.5 * sin(T * TwSpeed * 1.7 + h2 * 31.0));\n"
        "return result;",
        [
            ("UV", bump_near, ""),
            ("T", time, ""),
            ("Scale", star_scale, ""),
            ("Density", star_density, ""),
            ("TwSpeed", twinkle_speed, ""),
        ],
        CMOT.CMOT_FLOAT3,
    )

    neb_out = g.add(unreal.MaterialExpressionMultiply)
    g.connect(nebula, "", neb_out, "A")
    g.connect(intensity, "", neb_out, "B")
    star_out = g.add(unreal.MaterialExpressionMultiply)
    g.connect(stars, "", star_out, "A")
    g.connect(star_intensity, "", star_out, "B")
    final = g.add(unreal.MaterialExpressionAdd)
    g.connect(neb_out, "", final, "A")
    g.connect(star_out, "", final, "B")
    g.output(final, "", MP.MP_EMISSIVE_COLOR)


# ----------------------------------------------------------------------------
# master build entry
# ----------------------------------------------------------------------------
def build_master(master_type: str, defaults=None) -> dict:
    _ensure_dirs()
    if defaults is None:
        defaults = ensure_default_textures()
    master_dir = _CFG["masters_path"]
    asset_name = _CFG["master_names"][master_type]
    path = f"{master_dir}/{asset_name}"
    mat = _new_or_existing_material(asset_name, master_dir)
    if master_type == "pbr":
        _build_pbr(mat, defaults)
    elif master_type == "emissive":
        _build_emissive(mat)
    elif master_type == "glass":
        _build_glass(mat)
    elif master_type == "galaxy":
        _build_galaxy(mat)
    else:
        raise ValueError(f"Unknown master type '{master_type}'")

    mel.recompile_material(mat)
    errors = []
    try:
        for e in (mel.get_material_error_expressions(mat) or []):
            if e is None:
                errors.append("null error expression (see UE log 'Failed to compile Material')")
            else:
                errors.append(str(e.get_name()))
    except Exception as ex:
        errors = [f"error-query-failed: {ex}"]
    saved = bool(eal.save_loaded_asset(mat, False))
    try:
        info_stats = str(mel.get_statistics(mat))
    except Exception:
        info_stats = ""
    try:
        n_expr = len(mel.get_material_expressions(mat))
    except Exception:
        n_expr = -1
    props = {}
    for pname in ("shading_model", "blend_mode", "two_sided", "refraction_method", "translucency_lighting_mode"):
        try:
            props[pname] = str(mat.get_editor_property(pname))
        except Exception as ex:
            props[pname] = f"ERR {ex}"
    result = {
        "type": master_type,
        "asset_path": path,
        "saved": saved,
        "compile_errors": errors,
        "expression_count": n_expr,
        "shading_model": str(mat.get_editor_property("shading_model")),
        "blend_mode": str(mat.get_editor_property("blend_mode")),
        "properties": props,
        "stats": info_stats,
        "ok": bool(saved and not errors),
    }
    unreal.log(
        f"UNIVERSAL_MATERIAL_IMPORTER master {path} saved={saved} errors={len(errors)} expressions={n_expr}"
    )
    return result


def build_masters() -> dict:
    report = {"ok": True, "masters": {}, "defaults": {}}
    try:
        _ensure_dirs()
        defaults = ensure_default_textures()
        report["defaults"] = {k: str(v.get_path_name()) for k, v in defaults.items()}
        for t in ("pbr", "emissive", "glass", "galaxy"):
            info = build_master(t, defaults)
            report["masters"][t] = info
            report["ok"] = report["ok"] and info["ok"]
    except Exception:
        report["ok"] = False
        report["error"] = traceback.format_exc()
        unreal.log_error(report["error"])
    return report


# ----------------------------------------------------------------------------
# instance job entry
# ----------------------------------------------------------------------------
def _vec4(value) -> unreal.LinearColor:
    if isinstance(value, str):
        value = [float(x) for x in value.split(",")]
    vals = [float(x) for x in value]
    while len(vals) < 3:
        vals.append(0.0)
    if len(vals) == 3:
        vals.append(1.0)
    return unreal.LinearColor(vals[0], vals[1], vals[2], vals[3])


def run_job(job: dict) -> dict:
    result = {"ok": False, "warnings": []}
    try:
        if job.get("config"):
            set_config(job["config"])
        _ensure_dirs()
        mtype = str(job["type"])
        if mtype not in _CFG["master_names"]:
            raise ValueError(f"Unknown material type {mtype}")
        asset_name = str(job["asset_name"])
        dest_root = str(job.get("destination_path") or _CFG["generated_path"]).rstrip("/")
        folder_name = str(job.get("asset_folder") or "").strip().strip("/") or _asset_folder_name(asset_name)
        dest_dir = f"{dest_root}/{folder_name}"           # one subfolder per material, maps live beside the instance
        eal.make_directory(dest_dir)
        mi_path = f"{dest_dir}/{asset_name}"
        force = bool(job.get("force", False))
        result["asset_path"] = mi_path
        result["asset_folder"] = dest_dir

        # fail before touching textures if the instance exists and we cannot overwrite
        if eal.does_asset_exist(mi_path):
            if not force:
                raise RuntimeError(f"Asset already exists: {mi_path} (pass --force to replace)")
            _delete_asset_if_exists(mi_path)

        # ensure master exists (build all on first use)
        master_path = f"{_CFG['masters_path']}/{_CFG['master_names'][mtype]}"
        if not eal.does_asset_exist(master_path):
            brep = build_masters()
            if not brep.get("ok"):
                raise RuntimeError(f"Master build failed before creating {mi_path}: {brep}")
        master = eal.load_asset(master_path)
        if master is None:
            raise RuntimeError(f"Master material not found: {master_path}")

        # import textures
        tex_map = {}
        tex_report = {}
        for param_name, spec in (job.get("textures") or {}).items():
            source = str(spec["source"])
            tex_asset_name = str(spec["asset_name"])
            kind = str(spec["kind"])
            tex_path = import_texture(source, dest_dir, tex_asset_name, kind)
            tex_report[param_name] = {"asset_path": tex_path, "kind": kind, "source": source}
            tex = eal.load_asset(tex_path)
            if tex is None:
                raise RuntimeError(f"Imported texture not loadable: {tex_path}")
            tex_map[param_name] = tex
        result["textures"] = tex_report

        # create MIC
        factory = unreal.MaterialInstanceConstantFactoryNew()
        mi = asset_tools.create_asset(asset_name, dest_dir, unreal.MaterialInstanceConstant, factory)
        if mi is None:
            raise RuntimeError(f"Failed to create MaterialInstanceConstant {mi_path}")
        mel.set_material_instance_parent(mi, master)

        for key, val in (job.get("scalar_parameters") or {}).items():
            mel.set_material_instance_scalar_parameter_value(mi, str(key), float(val))
        for key, val in (job.get("vector_parameters") or {}).items():
            mel.set_material_instance_vector_parameter_value(mi, str(key), _vec4(val))
        for key, tex in tex_map.items():
            mel.set_material_instance_texture_parameter_value(mi, str(key), tex)
        for key, val in (job.get("static_switch_parameters") or {}).items():
            mel.set_material_instance_static_switch_parameter_value(mi, str(key), bool(val))

        mel.update_material_instance(mi)
        errors = []
        try:
            errors = [str(e.get_name()) for e in mel.get_material_error_expressions(master)]
        except Exception as ex:
            result["warnings"].append(f"master error query failed: {ex}")
        saved = bool(eal.save_loaded_asset(mi, False))
        result["compile_errors"] = errors
        result["saved"] = saved
        result["parent"] = master_path
        result["parameters"] = {
            "scalar": job.get("scalar_parameters") or {},
            "vector": job.get("vector_parameters") or {},
            "static_switch": job.get("static_switch_parameters") or {},
            "textures": sorted(tex_map.keys()),
        }
        result["ok"] = bool(saved and not errors)
        unreal.log(
            f"UNIVERSAL_MATERIAL_IMPORTER instance {mi_path} parent={master_path} saved={saved} errors={len(errors)}"
        )
    except Exception:
        result["ok"] = False
        result["error"] = traceback.format_exc()
        unreal.log_error(result["error"])
    return result
