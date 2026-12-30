from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from material_sources import default_material_name
from texture_forge import discover_texture_set


class AmbientCGDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="materialgen_test_")
        self.root = Path(self.temp.name)
        self.folder = self.root / "MetalPlates004_4K-PNG"
        self.folder.mkdir()
        self._write_mock_pack(self.folder)

    def tearDown(self) -> None:
        self.temp.cleanup()

    @staticmethod
    def _rgb(path: Path, color: tuple[int, int, int]) -> None:
        Image.new("RGB", (2, 2), color).save(path)

    @classmethod
    def _write_mock_pack(cls, folder: Path) -> None:
        prefix = "MetalPlates004_4K-PNG"
        # Exact ambientCG sample layout, including the thumbnail and scene files.
        cls._rgb(folder / "MetalPlates004.png", (255, 0, 0))
        cls._rgb(folder / f"{prefix}_Color.png", (10, 20, 30))
        Image.new("L", (2, 2), 100).save(folder / f"{prefix}_Displacement.png")
        Image.new("L", (2, 2), 192).save(folder / f"{prefix}_Metalness.png")
        cls._rgb(folder / f"{prefix}_NormalDX.png", (128, 10, 255))
        cls._rgb(folder / f"{prefix}_NormalGL.png", (128, 240, 255))
        Image.new("L", (2, 2), 64).save(folder / f"{prefix}_Roughness.png")
        for extension in (".blend", ".mtlx", ".tres", ".usdc"):
            (folder / f"{prefix}{extension}").write_text("not a texture", encoding="utf-8")

    def _discover(self, convention: str, name: str = "unreal"):
        return discover_texture_set(
            self.folder,
            self.root / name,
            "M_MetalPlates004",
            normal_format=convention,
        )

    def test_exact_pack_ignores_preview_and_packs_white_ao(self) -> None:
        found, warnings = self._discover("directx")
        self.assertEqual(Path(found["basecolor"]).name, "MetalPlates004_4K-PNG_Color.png")
        self.assertEqual(Path(found["height"]).name, "MetalPlates004_4K-PNG_Displacement.png")
        self.assertNotIn("MetalPlates004.png", [Path(p).name for p in found.values()])
        self.assertTrue(any("white (255)" in warning for warning in warnings))
        with Image.open(found["orm"]) as orm:
            self.assertEqual(orm.mode, "RGB")
            self.assertEqual(orm.getpixel((0, 0)), (255, 64, 192))

    def test_engine_aware_normal_selection(self) -> None:
        unreal, _ = self._discover("directx", "unreal_normal")
        godot_unity, _ = self._discover("opengl", "opengl_normal")
        self.assertEqual(Path(unreal["normal"]).name, "MetalPlates004_4K-PNG_NormalDX.png")
        self.assertEqual(Path(godot_unity["normal"]).name, "MetalPlates004_4K-PNG_NormalGL.png")

    def test_lone_opposite_normal_is_converted(self) -> None:
        (self.folder / "MetalPlates004_4K-PNG_NormalDX.png").unlink()
        found, warnings = self._discover("directx", "converted_normal")
        self.assertEqual(Path(found["normal"]).name, "M_MetalPlates004_Normal.png")
        with Image.open(found["normal"]) as normal:
            self.assertEqual(normal.getpixel((0, 0)), (128, 15, 255))
        self.assertTrue(any("opengl to directx" in warning for warning in warnings))

    def test_zip_and_nested_zip_inputs(self) -> None:
        for nested in (False, True):
            with self.subTest(nested=nested):
                archive = self.root / f"MetalPlates004_{'nested' if nested else 'root'}.zip"
                with zipfile.ZipFile(archive, "w") as zf:
                    for path in self.folder.iterdir():
                        arcname = f"inner/{path.name}" if nested else path.name
                        zf.write(path, arcname)
                found, _ = discover_texture_set(
                    archive,
                    self.root / f"zip_{nested}",
                    "M_MetalPlates004",
                    normal_format="opengl",
                )
                self.assertEqual(Path(found["basecolor"]).name, "MetalPlates004_4K-PNG_Color.png")
                self.assertEqual(Path(found["normal"]).name, "MetalPlates004_4K-PNG_NormalGL.png")

    def test_godot_cli_zip_round_trip_does_not_double_flip_normal(self) -> None:
        archive = self.root / "MetalPlates004_4K-PNG.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for path in self.folder.iterdir():
                zf.write(path, path.name)
        project = self.root / "GodotProject"
        project.mkdir()
        (project / "project.godot").write_text("; test project\n", encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable, str(ROOT / "godot" / "generate_material.py"),
                "--type", "pbr", "--textures_dir", str(archive),
                "--project", str(project), "--no_import", "--quiet",
            ],
            capture_output=True, text=True, errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = project / "Materials" / "MetalPlates004"
        self.assertTrue((output / "M_MetalPlates004.tres").is_file())
        with Image.open(output / "T_M_MetalPlates004_Normal.png") as normal:
            self.assertEqual(normal.getpixel((0, 0)), (128, 240, 255))
        with Image.open(output / "T_M_MetalPlates004_ORM.png") as orm:
            self.assertEqual(orm.getpixel((0, 0)), (255, 64, 192))

    def test_ambientcg_default_names(self) -> None:
        cases = {
            "MetalPlates004_4K-PNG": "M_MetalPlates004",
            "MetalPlates004_4K-PNG.zip": "M_MetalPlates004",
            "WoodFloor051_2K-JPG.zip": "M_WoodFloor051",
            "Brick_8K": "M_Brick",
            "MyMaterial_Maps": "M_MyMaterial",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(default_material_name(source), expected)


class PolyHavenDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="materialgen_polyhaven_test_")
        self.root = Path(self.temp.name)
        self.source = self.root / "marble_01_2k"
        self._write_mock_pack(self.source)

    def tearDown(self) -> None:
        self.temp.cleanup()

    @staticmethod
    def _write_mock_pack(root: Path) -> None:
        folder = root / "textures"
        folder.mkdir(parents=True, exist_ok=True)
        Image.new("L", (2, 2), 100).save(folder / "marble_01_disp_2k.png")
        Image.new("L", (2, 2), 200).save(folder / "marble_01_ao_2k.png")
        Image.new("RGB", (2, 2), (200, 80, 240)).save(folder / "marble_01_arm_2k.png")
        Image.new("RGB", (2, 2), (128, 10, 255)).save(folder / "marble_01_nor_dx_2k.png")
        Image.new("RGB", (2, 2), (128, 240, 255)).save(folder / "marble_01_nor_gl_2k.png")
        Image.new("L", (2, 2), 64).save(folder / "marble_01_rough_2k.png")
        Image.new("RGB", (2, 2), (100, 100, 100)).save(folder / "marble_01_spec_2k.png")
        Image.new("RGB", (2, 2), (30, 40, 50)).save(folder / "marble_01_diff_2k.png")
        # Poly Haven previews are bare asset-name images and must not win.
        Image.new("RGB", (2, 2), (255, 0, 0)).save(root / "marble_01.png")

    def _archive(self) -> Path:
        archive = self.root / "marble_01_2k.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for path in self.source.rglob("*"):
                if path.is_file():
                    zf.write(path, path.relative_to(self.source).as_posix())
        return archive

    def test_polyhaven_maps_and_engine_normals_from_zip(self) -> None:
        archive = self._archive()
        for convention, expected_normal in (
            ("directx", "marble_01_nor_dx_2k.png"),
            ("opengl", "marble_01_nor_gl_2k.png"),
        ):
            with self.subTest(convention=convention):
                found, warnings = discover_texture_set(
                    archive,
                    self.root / f"work_{convention}",
                    "M_Marble01",
                    normal_format=convention,
                )
                self.assertEqual(Path(found["basecolor"]).name, "marble_01_diff_2k.png")
                self.assertEqual(Path(found["normal"]).name, expected_normal)
                self.assertEqual(Path(found["orm"]).name, "marble_01_arm_2k.png")
                self.assertEqual(Path(found["height"]).name, "marble_01_disp_2k.png")
                self.assertFalse(any("converted" in warning.lower() for warning in warnings))
                self.assertNotIn("marble_01_spec_2k.png", [Path(p).name for p in found.values()])
                self.assertNotIn("marble_01.png", [Path(p).name for p in found.values()])

    def test_polyhaven_default_name(self) -> None:
        self.assertEqual(default_material_name("marble_01_2k.zip"), "M_Marble01")
        self.assertEqual(default_material_name("marble_01_2k"), "M_Marble01")


@unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell is required")
class ImportLauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="materialgen_launcher_test_")
        self.root = Path(self.temp.name)
        source = self.root / "MetalPlates004_4K-PNG"
        source.mkdir()
        AmbientCGDiscoveryTests._write_mock_pack(source)
        self.archive = self.root / "MetalPlates004_4K-PNG.zip"
        with zipfile.ZipFile(self.archive, "w") as zf:
            for path in source.iterdir():
                zf.write(path, path.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_powershell_and_batch_dry_run_names(self) -> None:
        ps_command = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "ImportMaterial.ps1"),
            "-NoPause", "-DryRun", "-Folder", str(self.archive),
        ]
        ps = subprocess.run(ps_command, capture_output=True, text=True, errors="replace")
        self.assertEqual(ps.returncode, 0, ps.stdout + ps.stderr)
        self.assertIn("Asset name : M_MetalPlates004", ps.stdout)
        self.assertIn("Generated/MetalPlates004/M_MetalPlates004", ps.stdout)

        bat = subprocess.run(
            ["cmd", "/c", str(ROOT / "ImportMaterial.bat"), "-NoPause", "-DryRun", str(self.archive)],
            capture_output=True, text=True, errors="replace",
        )
        self.assertEqual(bat.returncode, 0, bat.stdout + bat.stderr)
        self.assertIn("Asset name : M_MetalPlates004", bat.stdout)

    def test_polyhaven_zip_dry_run_name(self) -> None:
        source = self.root / "marble_01_2k"
        PolyHavenDiscoveryTests._write_mock_pack(source)
        archive = self.root / "marble_01_2k.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for path in source.rglob("*"):
                if path.is_file():
                    zf.write(path, path.relative_to(source).as_posix())
        result = subprocess.run(
            [
                "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(ROOT / "ImportMaterial.ps1"),
                "-NoPause", "-DryRun", "-Folder", str(archive),
            ],
            capture_output=True, text=True, errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Asset name : M_Marble01", result.stdout)
        self.assertIn("Generated/Marble01/M_Marble01", result.stdout)

    def test_multiple_positional_zip_imports(self) -> None:
        second = self.root / "MetalPlates005_2K-JPG.zip"
        shutil.copyfile(self.archive, second)
        command = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "ImportMaterial.ps1"),
            "-NoPause", "-DryRun", str(self.archive), str(second),
        ]
        result = subprocess.run(command, capture_output=True, text=True, errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Asset name : M_MetalPlates004", result.stdout)
        self.assertIn("Asset name : M_MetalPlates005", result.stdout)


if __name__ == "__main__":
    unittest.main()
