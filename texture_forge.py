"""Offline seamless PBR texture generation and external texture-set discovery.

Pure Python (NumPy + Pillow).  Used by generate_material.py outside Unreal.

Outputs:
    <out_dir>/<name>_BaseColor.png   sRGB albedo
    <out_dir>/<name>_Normal.png      tangent-space normal map (DirectX/UE green)
    <out_dir>/<name>_ORM.png         R=AO  G=Roughness  B=Metallic (linear)
    <out_dir>/<name>_Height.png      linear height (for BumpOffset / parallax)

All procedural patterns are periodic: noise lattices wrap, every 2D pattern is
built from torus-wrapped coordinates, and filters use circular FFT convolution.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
from PIL import Image

from material_sources import IMAGE_EXTS, default_material_name, prepare_texture_source

PRESETS = ("concrete", "brick", "metal", "wood", "asphalt", "plaster")


# ----------------------------------------------------------------------------
# periodic building blocks
# ----------------------------------------------------------------------------
def _fade(t: np.ndarray) -> np.ndarray:
    return t * t * (3.0 - 2.0 * t)


def _smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0 + 1e-12), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _normalize(a: np.ndarray) -> np.ndarray:
    lo = float(a.min())
    hi = float(a.max())
    return (a - lo) / (hi - lo + 1e-9)


def _tile_noise(res: int, cells_x: int, cells_y: int, rng: np.random.Generator) -> np.ndarray:
    """Periodic value noise in [0, 1] with a cells_x x cells_y integer lattice."""
    grid = rng.random((cells_y, cells_x))
    ys = np.arange(res, dtype=np.float64) * (cells_y / res)
    xs = np.arange(res, dtype=np.float64) * (cells_x / res)
    y0 = np.floor(ys).astype(int) % cells_y
    y1 = (y0 + 1) % cells_y
    x0 = np.floor(xs).astype(int) % cells_x
    x1 = (x0 + 1) % cells_x
    fy = _fade(ys - np.floor(ys))[:, None]
    fx = _fade(xs - np.floor(xs))[None, :]
    v00 = grid[np.ix_(y0, x0)]
    v01 = grid[np.ix_(y0, x1)]
    v10 = grid[np.ix_(y1, x0)]
    v11 = grid[np.ix_(y1, x1)]
    top = v00 * (1.0 - fx) + v01 * fx
    bot = v10 * (1.0 - fx) + v11 * fx
    return top * (1.0 - fy) + bot * fy


def _fbm(
    res: int,
    base_x: int,
    base_y: int,
    octaves: int,
    rng: np.random.Generator,
    persistence: float = 0.5,
    lacunarity: int = 2,
) -> np.ndarray:
    """Periodic fractal noise, roughly normalized to [0, 1]."""
    total = np.zeros((res, res), dtype=np.float64)
    amp = 1.0
    norm = 0.0
    cx, cy = max(1, int(base_x)), max(1, int(base_y))
    for _ in range(octaves):
        total += amp * _tile_noise(res, cx, cy, rng)
        norm += amp
        amp *= persistence
        cx *= lacunarity
        cy *= lacunarity
    return total / norm


def _periodic_blur(img: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur with circular wrap-around (FFT)."""
    h, w = img.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    kernel = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (fx ** 2 + fy ** 2))
    return np.real(np.fft.irfft2(np.fft.rfft2(img) * kernel, s=(h, w)))


def _make_normal(height: np.ndarray, strength: float) -> np.ndarray:
    """Tangent-space normal map from a periodic height field."""
    h = _normalize(height)
    # periodic central differences
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * h.shape[1] * 0.01 * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * h.shape[0] * 0.01 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(h)
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / length, ny / length, nz / length
    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(rgb, 0.0, 1.0)


def _make_ao(height: np.ndarray, radius: float, strength: float, floor: float) -> np.ndarray:
    """Cavity-style ambient occlusion from a periodic height field."""
    h = _normalize(height)
    blurred = _periodic_blur(h, radius)
    occ = np.maximum(0.0, blurred - h)
    ao = np.clip(1.0 - occ * strength, floor, 1.0)
    return ao


def _to_u8(arr: np.ndarray) -> np.ndarray:
    return np.clip(arr * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)


def _save_rgb(path: Path, arr: np.ndarray) -> None:
    Image.fromarray(_to_u8(arr), "RGB").save(path)


def _save_gray(path: Path, arr: np.ndarray) -> None:
    Image.fromarray(_to_u8(arr), "L").save(path)


# ----------------------------------------------------------------------------
# presets -> (albedo HxWx3, height HxW, roughness HxW, metallic HxW, opts)
# ----------------------------------------------------------------------------
def _preset_concrete(res: int, rng: np.random.Generator):
    base = _fbm(res, 3, 3, 5, rng)
    mid = _fbm(res, 10, 10, 4, rng)
    fine = _fbm(res, 40, 40, 3, rng)
    pores = _smoothstep(0.62, 0.78, _tile_noise(res, 36, 36, rng))
    pits = _smoothstep(0.66, 0.82, _tile_noise(res, 80, 80, rng))
    height = 0.50 * base + 0.22 * mid + 0.22 * fine + 0.16 * _tile_noise(res, 6, 6, rng) - 0.42 * pits - 0.22 * pores
    g = 0.52 + 0.24 * (base - 0.5) + 0.12 * (mid - 0.5) + 0.07 * (fine - 0.5) - 0.25 * pits - 0.12 * pores
    albedo = np.stack([g * 1.02, g * 1.00, g * 0.96], axis=-1)
    rough = np.clip(0.72 + 0.20 * (fine - 0.5) + 0.22 * (1.0 - base) + 0.12 * pits + 0.10 * pores, 0.45, 0.96)
    metal = np.zeros_like(rough)
    return albedo, height, rough, metal, {"normal_strength": 4.5, "ao_radius": 7.0, "ao_strength": 6.0, "ao_floor": 0.35}


def _preset_brick(res: int, rng: np.random.Generator):
    cols, rows = 6, 12
    yy, xx = np.mgrid[0:res, 0:res]
    u = (xx + 0.5) / res * cols
    v = (yy + 0.5) / res * rows
    row = np.floor(v).astype(int) % rows
    uu = u + 0.5 * (row % 2)
    col = np.floor(uu).astype(int) % cols
    fu = uu - np.floor(uu)
    fv = v - np.floor(v)
    edge_u = np.minimum(fu, 1.0 - fu)
    edge_v = np.minimum(fv, 1.0 - fv)
    mask = _smoothstep(0.0, 0.045, edge_u) * _smoothstep(0.0, 0.09, edge_v)
    tone_table = rng.uniform(0.74, 1.12, size=(rows, cols))
    tone = tone_table[row, col]
    fine = _fbm(res, 56, 56, 3, rng)
    low = _fbm(res, 5, 5, 4, rng)
    mott = _fbm(res, 16, 16, 3, rng)
    brick_rgb = np.stack(
        [
            0.54 * tone * (0.86 + 0.24 * low + 0.08 * (fine - 0.5)),
            0.25 * tone * (0.82 + 0.22 * low + 0.08 * (mott - 0.5)),
            0.17 * tone * (0.78 + 0.20 * low + 0.08 * (fine - 0.5)),
        ],
        axis=-1,
    )
    mortar_gray = 0.55 + 0.22 * (fine - 0.5) + 0.10 * (low - 0.5)
    mortar_rgb = np.stack([mortar_gray * 1.01, mortar_gray * 1.0, mortar_gray * 0.94], axis=-1)
    m3 = mask[..., None]
    albedo = brick_rgb * m3 + mortar_rgb * (1.0 - m3)
    height = mask * (0.74 + 0.14 * low + 0.08 * (fine - 0.5)) + (1.0 - mask) * (0.22 + 0.10 * fine)
    rough = np.clip(mask * (0.68 + 0.18 * (fine - 0.5) + 0.12 * (mott - 0.5)) + (1.0 - mask) * 0.92, 0.42, 0.98)
    metal = np.zeros_like(rough)
    return albedo, height, rough, metal, {"normal_strength": 5.5, "ao_radius": 5.0, "ao_strength": 7.0, "ao_floor": 0.4}


def _preset_metal(res: int, rng: np.random.Generator):
    low = _fbm(res, 4, 4, 4, rng)
    brush = _fbm(res, 160, 2, 3, rng)
    brush2 = _fbm(res, 72, 4, 2, rng)
    fine = _fbm(res, 96, 96, 2, rng)
    tarnish = _smoothstep(0.52, 0.82, _fbm(res, 6, 6, 4, rng))
    height = 0.42 * brush + 0.22 * brush2 + 0.22 * low + 0.14 * fine
    g = 0.56 + 0.13 * (low - 0.5) + 0.12 * (brush - 0.5) + 0.05 * (fine - 0.5)
    albedo = np.stack([g * 0.96, g * 1.0, g * 1.05], axis=-1) * (1.0 - 0.14 * tarnish)[..., None]
    rough = np.clip(0.27 + 0.20 * (1.0 - low) + 0.16 * (brush - 0.5) + 0.05 * (fine - 0.5) + 0.24 * tarnish, 0.16, 0.72)
    metal = np.clip(0.95 - 0.35 * tarnish + 0.05 * (low - 0.5), 0.5, 1.0)
    return albedo, height, rough, metal, {"normal_strength": 2.6, "ao_radius": 5.0, "ao_strength": 2.0, "ao_floor": 0.8}


def _preset_wood(res: int, rng: np.random.Generator):
    cols, rows = 2, 4
    yy, xx = np.mgrid[0:res, 0:res]
    u = (xx + 0.5) / res * cols
    v = (yy + 0.5) / res * rows
    row = np.floor(v).astype(int) % rows
    col = np.floor(u).astype(int) % cols
    fu = u - np.floor(u)
    fv = v - np.floor(v)
    seam_u = _smoothstep(0.0, 0.022, np.minimum(fu, 1.0 - fu))
    seam_v = _smoothstep(0.0, 0.055, np.minimum(fv, 1.0 - fv))
    mask = seam_u * seam_v
    warp = _fbm(res, 3, 6, 3, rng)
    grain = _fbm(res, 4, 48, 4, rng)
    grain2 = _fbm(res, 12, 96, 3, rng)
    rings = 0.5 + 0.5 * np.sin((grain + 0.35 * warp) * 22.0)
    tone_table = rng.uniform(0.74, 1.10, size=(rows, cols))
    tone = tone_table[row, col]
    wood_rgb = np.stack(
        [
            0.40 * tone * (0.74 + 0.34 * grain + 0.10 * rings),
            0.25 * tone * (0.70 + 0.30 * grain + 0.08 * rings),
            0.12 * tone * (0.68 + 0.28 * grain),
        ],
        axis=-1,
    )
    seam_rgb = np.array([0.085, 0.062, 0.040])
    m3 = mask[..., None]
    albedo = wood_rgb * m3 + seam_rgb * (1.0 - m3)
    height = mask * (0.56 + 0.26 * grain + 0.10 * grain2 + 0.05 * rings) + (1.0 - mask) * 0.16
    rough = np.clip(mask * (0.56 + 0.16 * grain + 0.10 * rings) + (1.0 - mask) * 0.86, 0.36, 0.9)
    metal = np.zeros_like(rough)
    return albedo, height, rough, metal, {"normal_strength": 4.0, "ao_radius": 6.0, "ao_strength": 5.0, "ao_floor": 0.5}


def _preset_asphalt(res: int, rng: np.random.Generator):
    low = _fbm(res, 4, 4, 4, rng)
    grit = _fbm(res, 64, 64, 3, rng)
    grit2 = _fbm(res, 128, 128, 2, rng)
    agg = _smoothstep(0.68, 0.82, _tile_noise(res, 96, 96, rng))
    height = 0.40 * grit + 0.20 * grit2 + 0.20 * low + 0.42 * agg - 0.18 * _smoothstep(0.72, 0.86, _tile_noise(res, 40, 40, rng))
    g = 0.115 + 0.11 * grit + 0.05 * low + 0.13 * agg
    albedo = np.stack([g * 1.00, g * 1.00, g * 1.04], axis=-1)
    rough = np.clip(0.89 - 0.22 * agg + 0.08 * (grit - 0.5), 0.62, 0.98)
    metal = np.zeros_like(rough)
    return albedo, height, rough, metal, {"normal_strength": 5.0, "ao_radius": 4.0, "ao_strength": 4.5, "ao_floor": 0.45}


def _preset_plaster(res: int, rng: np.random.Generator):
    low = _fbm(res, 3, 3, 4, rng)
    mid = _fbm(res, 12, 12, 4, rng)
    trowel = _fbm(res, 64, 8, 3, rng)
    height = 0.50 * low + 0.30 * mid + 0.20 * trowel
    g = 0.71 + 0.15 * (low - 0.5) + 0.08 * (mid - 0.5) + 0.04 * (trowel - 0.5)
    albedo = np.stack([g * 1.02, g * 1.00, g * 0.96], axis=-1)
    rough = np.clip(0.58 + 0.18 * (mid - 0.5) + 0.16 * (low - 0.5) + 0.06 * (trowel - 0.5), 0.36, 0.86)
    metal = np.zeros_like(rough)
    return albedo, height, rough, metal, {"normal_strength": 2.4, "ao_radius": 6.0, "ao_strength": 3.0, "ao_floor": 0.65}


_PRESET_FUNCS = {
    "concrete": _preset_concrete,
    "brick": _preset_brick,
    "metal": _preset_metal,
    "wood": _preset_wood,
    "asphalt": _preset_asphalt,
    "plaster": _preset_plaster,
}


# ----------------------------------------------------------------------------
# public: procedural generation
# ----------------------------------------------------------------------------
def generate_pbr_textures(
    preset: str,
    out_dir: str | os.PathLike,
    name: str,
    resolution: int = 512,
    seed: int = 0,
) -> dict:
    """Generate a seamless PBR set and return {'basecolor': path, ...}."""
    if preset not in _PRESET_FUNCS:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: {', '.join(PRESETS)}")
    res = int(resolution)
    if res < 64 or res > 4096:
        raise ValueError("resolution must be between 64 and 4096")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng((int(seed) * 1000003) ^ (abs(hash(preset)) & 0xFFFF))

    albedo, height, rough, metal, opts = _PRESET_FUNCS[preset](res, rng)
    normal = _make_normal(height, opts["normal_strength"])
    ao = _make_ao(height, opts["ao_radius"], opts["ao_strength"], opts["ao_floor"])
    orm = np.stack([ao, np.clip(rough, 0.0, 1.0), np.clip(metal, 0.0, 1.0)], axis=-1)

    paths = {
        "basecolor": out / f"{name}_BaseColor.png",
        "normal": out / f"{name}_Normal.png",
        "orm": out / f"{name}_ORM.png",
        "height": out / f"{name}_Height.png",
    }
    _save_rgb(paths["basecolor"], np.clip(albedo, 0.0, 1.0))
    _save_rgb(paths["normal"], normal)
    _save_rgb(paths["orm"], orm)
    _save_gray(paths["height"], _normalize(height))
    return {k: str(v) for k, v in paths.items()}


# ----------------------------------------------------------------------------
# public: external texture folder discovery / packing
# ----------------------------------------------------------------------------
_TOKENS = {
    "orm": ("orm", "arm", "rma", "mra", "occlusionroughnessmetallic", "occlusion_roughness_metallic"),
    "height": ("height", "heightmap", "disp", "displacement", "hgt", "h", "parallax"),
    "normal": ("normaldx", "normalgl", "normal", "normalmap", "nrm", "nor", "norm", "n"),
    "basecolor": ("basecolor", "base_color", "basecolour", "albedo", "diffuse", "diff", "color", "colour", "col", "bc", "d"),
    "ao": ("ao", "ambientocclusion", "ambient_occlusion", "occlusion", "occ"),
    "roughness": ("roughness", "rough", "rgh", "r"),
    "metallic": ("metallic", "metalness", "metal", "mtl", "m"),
}
_BASECOLOR_SUFFIX_RE = re.compile(
    r"(?i)(?:[_\-\s.](?:basecolor|base_color|basecolour|base_colour|albedo|diffuse|diff|color|colour|col|bc|d))$"
)


def _stem_tokens(stem: str) -> list[str]:
    # Split on separators and camelCase boundaries.
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", stem).lower()
    return [p for p in re.split(r"[^a-z0-9]+", s) if p]


def _classify(stem: str):
    """Return a texture kind for a filename stem, or None."""
    parts = _stem_tokens(stem)
    joined = "_".join(parts)
    # Check multiword / explicit kinds first. Matching is case-insensitive and
    # includes ambientCG's Color, Metalness, NormalDX and NormalGL suffixes.
    for kind in ("orm", "height", "normal", "basecolor", "ao", "roughness", "metallic"):
        for tok in _TOKENS[kind]:
            if "_" in tok:
                if joined.endswith(tok) or joined.startswith(tok) or ("_" + tok + "_") in ("_" + joined + "_"):
                    return kind
            elif tok in parts:
                return kind
    last = parts[-1] if parts else ""
    if last == "n":
        return "normal"
    if last == "r" and "rough" not in joined:
        if any(x in parts for x in ("roughness", "rough")):
            return "roughness"
    return None


def _find_files(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    )


def _load_gray(path: Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path) as src:
        img = src.convert("L")
        if img.size != size:
            img = img.resize(size, Image.Resampling.LANCZOS)
        return np.asarray(img, dtype=np.float32) / 255.0


def _load_metallic(path: Path, size: tuple[int, int]):
    """Load metallic and optional roughness extracted from a Unity metallic PSD.

    Unity's Standard metallic map stores metallic in RGB and smoothness in the
    alpha channel. FreePBR's Unity downloads ship this map as ``*_metallic.psd``
    with no separate roughness image, so its alpha is converted to roughness.
    """
    with Image.open(path) as src:
        has_alpha = "A" in src.getbands() or "transparency" in src.info
        if path.suffix.lower() == ".psd" and has_alpha:
            rgba = src.convert("RGBA")
            if rgba.size != size:
                rgba = rgba.resize(size, Image.Resampling.LANCZOS)
            arr = np.asarray(rgba, dtype=np.float32) / 255.0
            return arr[..., 0], 1.0 - arr[..., 3], True
    return _load_gray(path, size), None, False


def normal_map_format(path: str | os.PathLike) -> str | None:
    """Return DirectX/OpenGL when the filename explicitly states a convention.

    Supports ambientCG's ``NormalDX``/``NormalGL`` and Poly Haven's
    ``nor_dx_2k``/``nor_gl_2k`` (including other resolution tags).
    """
    parts = _stem_tokens(Path(path).stem)
    while parts and re.fullmatch(r"(?:\d+k|png|jpe?g|tga|tiff?|bmp)", parts[-1]):
        parts.pop()
    if not parts:
        return None
    suffix = "".join(parts[-2:]) if len(parts) >= 2 else parts[-1]
    if parts[-1] == "normaldx" or suffix in ("normaldx", "normaldirectx", "nordx"):
        return "directx"
    if parts[-1] == "normalgl" or suffix in ("normalgl", "normalogl", "normalopengl", "norgl"):
        return "opengl"
    return None


def _strip_trailing_resolution(stem: str) -> str:
    return re.sub(r"(?i)[-_\s]+\d+k$", "", stem)


def _asset_key(stem: str) -> str:
    stem = re.sub(r"(?i)[-_\s]*maps?$", "", stem)
    stem = re.sub(r"(?i)[-_\s]+\d+k(?:[-_\s]+(?:png|jpe?g|tga|tiff?|bmp))?$", "", stem)
    return re.sub(r"[^a-z0-9]", "", stem.lower())


def _preview_paths(files: list[Path], folder: Path, basecolor_files: list[Path]) -> set[Path]:
    """Identify bare ambientCG thumbnails, including <AssetID>.png previews."""
    keys = {_asset_key(folder.name)}
    for base in basecolor_files:
        base_stem = _strip_trailing_resolution(base.stem)
        prefix = _BASECOLOR_SUFFIX_RE.sub("", base_stem)
        if prefix != base_stem:
            keys.add(_asset_key(prefix))
    return {
        f for f in files
        if f not in basecolor_files and _asset_key(f.stem) in keys
    }


def _select_normal(candidates: list[Path], target_format: str) -> Path | None:
    if not candidates:
        return None
    def rank(path: Path) -> tuple[int, str]:
        convention = normal_map_format(path)
        # Explicit target convention wins; generic Normal/NRM is next; the
        # opposite explicit convention is converted only when nothing better exists.
        priority = 0 if convention == target_format else 2 if convention else 1
        return priority, path.name.lower()
    return sorted(candidates, key=rank)[0]


def _write_normal_convention(src: Path, dst: Path, source_format: str, target_format: str) -> Path:
    if source_format == target_format:
        return src
    with Image.open(src) as im:
        arr = np.asarray(im.convert("RGB"), dtype=np.uint8).copy()
    arr[..., 1] = 255 - arr[..., 1]
    Image.fromarray(arr, "RGB").save(dst)
    return dst


def discover_texture_set(
    textures_dir: str | os.PathLike,
    work_dir: str | os.PathLike,
    name: str,
    normal_format: str = "directx",
    source_normal_format: str = "auto",
) -> tuple[dict, list[str]]:
    """Locate PBR maps in a folder or ambientCG / Poly Haven / FreePBR ZIP and pack channels when needed.

    Returns ({'basecolor': path, 'normal': path?, 'orm': path?, 'height': path?}, warnings).
    The selected normal is guaranteed to use ``normal_format``; an explicitly
    tagged opposite convention is green-channel flipped into the work folder.
    Missing AO is packed as white (255), and bare preview thumbnails are ignored.
    """
    if normal_format not in ("directx", "opengl"):
        raise ValueError("normal_format must be 'directx' or 'opengl'")
    if source_normal_format not in ("auto", "directx", "opengl"):
        raise ValueError("source_normal_format must be 'auto', 'directx' or 'opengl'")

    out = Path(work_dir)
    out.mkdir(parents=True, exist_ok=True)
    folder = prepare_texture_source(textures_dir, out / "_source")
    files = _find_files(folder)
    if not files:
        raise FileNotFoundError(f"No supported image files in {folder}")

    candidates: dict[str, list[Path]] = {}
    for f in files:
        kind = _classify(f.stem)
        if kind:
            candidates.setdefault(kind, []).append(f)
    previews = _preview_paths(files, folder, candidates.get("basecolor", []))
    if previews:
        for kind in list(candidates):
            candidates[kind] = [f for f in candidates[kind] if f not in previews]
            if not candidates[kind]:
                del candidates[kind]

    found = {kind: sorted(paths, key=lambda p: p.name.lower())[0] for kind, paths in candidates.items()}
    warnings: list[str] = []
    if "basecolor" not in found:
        listing = ", ".join(f.name for f in files[:12])
        raise ValueError(
            f"Could not find a BaseColor/Albedo/Color map in {folder}. "
            f"Expected a suffix-tagged map such as *_BaseColor.png or *_Color.png. Files: {listing}"
        )

    result = {"basecolor": str(found["basecolor"])}
    normal = _select_normal(candidates.get("normal", []), normal_format)
    if normal:
        detected = normal_map_format(normal)
        source_format = detected or (source_normal_format if source_normal_format != "auto" else "directx")
        # An explicit CLI override describes a generic map; filename-tagged
        # NormalDX/NormalGL maps remain unambiguous and take precedence.
        if source_normal_format != "auto" and detected is None:
            source_format = source_normal_format
        converted = _write_normal_convention(normal, out / f"{name}_Normal.png", source_format, normal_format)
        result["normal"] = str(converted)
        if converted != normal:
            warnings.append(f"Converted {normal.name} from {source_format} to {normal_format} normal convention.")
    else:
        warnings.append("No normal map found; master default normal will be used.")
    if "height" in found:
        result["height"] = str(found["height"])
    else:
        warnings.append("No height/displacement map found; BumpOffset will use default height.")

    if "orm" in found:
        result["orm"] = str(found["orm"])
    elif any(k in found for k in ("ao", "roughness", "metallic")):
        with Image.open(found["basecolor"]) as base_image:
            base_size = base_image.size
        if "ao" in found:
            ao = _load_gray(found["ao"], base_size)
        else:
            ao = np.ones((base_size[1], base_size[0]), np.float32)
            warnings.append("No AO map found; white (255) packed into the ORM AO channel.")
        psd_rough = None
        if "metallic" in found:
            metal, psd_rough, from_unity_psd = _load_metallic(found["metallic"], base_size)
            if from_unity_psd:
                warnings.append(
                    f"Extracted metallic and smoothness from {found['metallic'].name}; smoothness converted to ORM roughness."
                )
        else:
            metal = np.zeros_like(ao)
            warnings.append("No metallic map found; metallic 0 packed into ORM.")
        if "roughness" in found:
            rough = _load_gray(found["roughness"], base_size)
        elif psd_rough is not None:
            rough = psd_rough
        else:
            rough = np.full_like(ao, 0.5)
            warnings.append("No roughness map found; default roughness 0.5 packed into ORM.")
        orm = np.stack([ao, rough, metal], axis=-1)
        orm_path = out / f"{name}_ORM.png"
        Image.fromarray(_to_u8(orm), "RGB").save(orm_path)
        result["orm"] = str(orm_path)
    else:
        warnings.append("No ORM/ARM or AO/Roughness/Metallic maps found; master default ORM will be used.")
    return result, warnings
