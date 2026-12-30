# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for the standalone MaterialGen.exe release."""

from pathlib import Path

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "assets" / "materialgen.ico"), "assets"),
    (str(ROOT / "assets" / "materialgen.png"), "assets"),
    (str(ROOT / "materialgen_config.json"), "."),
    (str(ROOT / "generate_material.py"), "."),
    (str(ROOT / "run_material_job.py"), "."),
    (str(ROOT / "ue_materialgen.py"), "."),
    (str(ROOT / "build_master_materials.py"), "."),
    (str(ROOT / "texture_forge.py"), "."),
    (str(ROOT / "material_sources.py"), "."),
    (str(ROOT / "materialgen_common.py"), "."),
    (str(ROOT / "materialgen_config.py"), "."),
    (str(ROOT / "godot" / "generate_material.py"), "godot"),
    (str(ROOT / "godot" / "godot_materialgen.py"), "godot"),
    (str(ROOT / "godot" / "materialgen_config.json"), "godot"),
    (str(ROOT / "unity" / "generate_material.py"), "unity"),
    (str(ROOT / "unity" / "materialgen_config.json"), "unity"),
    (str(ROOT / "unity" / "Editor" / "MaterialGenUnity.cs"), "unity/Editor"),
    (str(ROOT / "unity" / "Shaders"), "unity/Shaders"),
]

hiddenimports = [
    "materialgen_runner",
    "materialgen_gui_core",
    "materialgen_dnd",
    "material_sources",
    "materialgen_common",
    "materialgen_config",
    "texture_forge",
    "numpy",
    "PIL",
    "PIL.Image",
    "PIL.BmpImagePlugin",
    "PIL.JpegImagePlugin",
    "PIL.PngImagePlugin",
    "PIL.PsdImagePlugin",
    "PIL.TgaImagePlugin",
    "PIL.TiffImagePlugin",
    "tkinterdnd2",
    "tkinterdnd2.TkinterDnD",
]

a = Analysis(
    ["MaterialGen_GUI.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "unittest"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MaterialGen",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "materialgen.ico"),
    version=str(ROOT / "version_info.txt"),
)
