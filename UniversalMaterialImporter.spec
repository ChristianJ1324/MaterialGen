# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for the standalone UniversalMaterialImporter.exe release."""

from pathlib import Path

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "assets" / "universal_material_importer.ico"), "assets"),
    (str(ROOT / "assets" / "universal_material_importer.png"), "assets"),
    (str(ROOT / "assets" / "fonts"), "assets/fonts"),
    (str(ROOT / "universal_material_importer_config.json"), "."),
    (str(ROOT / "generate_material.py"), "."),
    (str(ROOT / "run_material_job.py"), "."),
    (str(ROOT / "ue_universal_material_importer.py"), "."),
    (str(ROOT / "build_master_materials.py"), "."),
    (str(ROOT / "texture_forge.py"), "."),
    (str(ROOT / "material_sources.py"), "."),
    (str(ROOT / "universal_material_importer_common.py"), "."),
    (str(ROOT / "universal_material_importer_config.py"), "."),
    (str(ROOT / "godot" / "generate_material.py"), "godot"),
    (str(ROOT / "godot" / "godot_universal_material_importer.py"), "godot"),
    (str(ROOT / "godot" / "universal_material_importer_config.json"), "godot"),
    (str(ROOT / "unity" / "generate_material.py"), "unity"),
    (str(ROOT / "unity" / "universal_material_importer_config.json"), "unity"),
    (str(ROOT / "unity" / "Editor" / "UniversalMaterialImporterUnity.cs"), "unity/Editor"),
    (str(ROOT / "unity" / "Shaders"), "unity/Shaders"),
]

hiddenimports = [
    "universal_material_importer_runner",
    "universal_material_importer_gui_core",
    "universal_material_importer_dnd",
    "material_sources",
    "universal_material_importer_common",
    "universal_material_importer_config",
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
    ["UniversalMaterialImporter_GUI.py"],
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
    name="UniversalMaterialImporter",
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
    icon=str(ROOT / "assets" / "universal_material_importer.ico"),
    version=str(ROOT / "version_info.txt"),
)
