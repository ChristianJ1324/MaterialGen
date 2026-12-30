"""Shared material-source naming, ZIP extraction, and folder discovery helpers.

This module intentionally uses only the Python standard library so launchers and
GUI naming remain available even before NumPy/Pillow are installed.
"""
from __future__ import annotations

import os
import re
import shutil
import zipfile
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".bmp", ".psd"}
_FORMAT_TAG = r"(?:png|jpe?g|tga|tiff?|bmp|psd)"
_BASECOLOR_SUFFIX_RE = re.compile(
    r"(?i)(?:^|[_\-\s.])(?:base[_\-\s]?colou?r|albedo|diffuse|diff|colou?r|col|bc|d)$"
)
_MAP_SUFFIX_RE = re.compile(
    r"(?i)(?:^|[_\-\s.])(?:base[_\-\s]?colou?r|albedo|diffuse|diff|colou?r|col|bc|"
    r"normal(?:[_\-\s]?(?:dx|gl|map|directx|opengl|ogl))?|nor(?:[_\-\s]?(?:dx|gl))?|nrm|norm|orm|arm|rma|ao|ambient[_\-\s]?occlusion|"
    r"occlusion|roughness|rough|rgh|metallic|metalness|metal|height|heightmap|disp|displacement)$"
)
_TRAILING_RESOLUTION_RE = re.compile(r"(?i)[-_\s]+\d+k$")


def default_material_name(source: str | os.PathLike, material_prefix: str = "M_") -> str:
    """Derive a clean material name from a texture folder or ZIP/archive name.

    ambientCG source tags such as ``_4K-PNG`` and trailing ``Maps`` are removed.
    Separators are Pascal-cased and the configured material prefix is added.
    """
    raw = Path(source).name.strip().strip('"')
    if Path(raw).suffix.lower() == ".zip":
        raw = Path(raw).stem
    base = re.sub(r"(?i)[-_\s]*maps?$", "", raw)
    base = re.sub(rf"(?i)[-_\s]+\d+k(?:[-_\s]+{_FORMAT_TAG})?$", "", base)
    base = re.sub(rf"(?i)[-_\s]+{_FORMAT_TAG}$", "", base)
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", base) if p]
    name = "".join(p[:1].upper() + p[1:] for p in parts) or "MyMaterial"
    if material_prefix and not name.startswith(material_prefix):
        name = material_prefix + name
    return name


def _validate_archive_member(destination: Path, member_name: str) -> None:
    # ZIP paths always use '/', but reject backslashes as separators too so the
    # check is safe on Windows archives created by non-standard tools.
    normalized = member_name.replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized) or ".." in parts:
        raise ValueError(f"Unsafe path in texture ZIP: {member_name!r}")
    target = (destination.joinpath(*parts)).resolve()
    try:
        target.relative_to(destination.resolve())
    except ValueError as ex:
        raise ValueError(f"Unsafe path in texture ZIP: {member_name!r}") from ex


def extract_texture_archive(archive: str | os.PathLike, destination: str | os.PathLike) -> Path:
    """Safely extract a texture ZIP into a clean, caller-owned work folder."""
    source = Path(archive).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Texture ZIP not found: {source}")
    out = Path(destination).expanduser().resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(source) as zf:
            for info in zf.infolist():
                _validate_archive_member(out, info.filename)
            zf.extractall(out)
    except Exception:
        shutil.rmtree(out, ignore_errors=True)
        raise
    return out


def _folder_score(folder: Path) -> tuple[int, int]:
    try:
        images = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    except OSError:
        return (0, 0)
    if not images:
        return (0, 0)
    map_stems = [_TRAILING_RESOLUTION_RE.sub("", p.stem) for p in images]
    has_basecolor = any(_BASECOLOR_SUFFIX_RE.search(stem) for stem in map_stems)
    has_maps = any(_MAP_SUFFIX_RE.search(stem) for stem in map_stems)
    return (3 if has_basecolor else 2 if has_maps else 1, len(images))


def find_texture_folder(source: str | os.PathLike) -> Path:
    """Find the most likely map folder, including one nested in an extracted ZIP."""
    root = Path(source).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Texture folder not found: {root}")
    candidates = [root]
    candidates.extend(p for p in root.rglob("*") if p.is_dir())
    scored = [(folder, _folder_score(folder)) for folder in candidates]
    scored = [(folder, score) for folder, score in scored if score[0]]
    if not scored:
        return root
    # Prefer BaseColor-bearing folders, then more maps, then the shallowest path.
    best = max(scored, key=lambda item: (item[1], -len(item[0].parts)))
    return best[0]


def prepare_texture_source(
    source: str | os.PathLike,
    extraction_dir: str | os.PathLike,
) -> Path:
    """Return a map folder for a directory or ZIP input.

    ZIPs are extracted under ``extraction_dir`` so their files remain available
    for the entire engine import job.
    """
    path = Path(source).expanduser()
    if path.is_dir():
        return find_texture_folder(path)
    if path.is_file() and path.suffix.lower() == ".zip":
        return find_texture_folder(extract_texture_archive(path, extraction_dir))
    if path.is_file():
        raise ValueError(f"Texture source must be a folder or .zip file: {path}")
    raise FileNotFoundError(f"Texture source not found: {path}")
