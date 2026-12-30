from __future__ import annotations

import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import materialgen_gui_core as core


class GuiCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="materialgen_gui_test_")
        self.root = Path(self.temp.name)
        self.unreal = self.root / "MyUnrealProject"
        (self.unreal / "Content" / "Maps").mkdir(parents=True)
        (self.unreal / "MyUnrealProject.uproject").write_text("{}", encoding="utf-8")

        self.godot = self.root / "MyGodotProject"
        (self.godot / "scenes").mkdir(parents=True)
        (self.godot / "project.godot").write_text("; test project\n", encoding="utf-8")

        self.unity = self.root / "MyUnityProject"
        (self.unity / "Assets" / "Scenes").mkdir(parents=True)
        (self.unity / "ProjectSettings").mkdir()
        (self.unity / "ProjectSettings" / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.3.20f1\n", encoding="utf-8")

        self.source_folder = self.root / "MetalPlates004_4K-PNG"
        self.source_folder.mkdir()
        self.archive = self.root / "MetalPlates004_4K-PNG.zip"
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr("MetalPlates004_4K-PNG_Color.png", "placeholder")
            zf.writestr("MetalPlates004_4K-PNG_NormalGL.png", "placeholder")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_engine_detection_and_project_root_resolution(self) -> None:
        expected = [
            ("unreal", self.unreal, self.unreal / "Content" / "Maps", self.unreal / "MyUnrealProject.uproject"),
            ("godot", self.godot, self.godot / "scenes", self.godot),
            ("unity", self.unity, self.unity / "Assets" / "Scenes", self.unity),
        ]
        for engine, project_root, subfolder, entry in expected:
            with self.subTest(engine=engine):
                self.assertEqual(core.detect_engine(project_root), engine)
                self.assertEqual(core.resolve_project_folder(project_root), (engine, project_root.resolve()))
                self.assertEqual(core.resolve_project_folder(subfolder), (engine, project_root.resolve()))
                self.assertEqual(core.resolve_project_folder(entry), (engine, project_root.resolve()))
                self.assertTrue(core.project_is_valid(engine, subfolder))
                self.assertEqual(core.project_problem(engine, subfolder), "")
        self.assertEqual(core.detect_engine(self.source_folder), "")
        self.assertIn("need a project.godot", core.project_problem("godot", self.unreal))
        self.assertIn("Choose a project folder", core.project_problem("unreal", ""))
        self.assertIn("not found", core.project_problem("unreal", self.root / "Missing"))

    def test_queue_items_names_and_presets(self) -> None:
        zip_item = core.create_source_item(self.archive)
        self.assertEqual((zip_item.source_type, zip_item.material_name), ("zip", "M_MetalPlates004"))
        self.assertEqual(zip_item.type_label, "ZIP")

        duplicate = core.create_source_item(self.archive, {"M_MetalPlates004", "M_MetalPlates004_2"})
        self.assertEqual(duplicate.material_name, "M_MetalPlates004_3")

        folder_item = core.create_source_item(self.source_folder)
        self.assertEqual((folder_item.source_type, folder_item.material_name), ("folder", "M_MetalPlates004"))

        concrete = core.create_preset_item("concrete")
        self.assertEqual((concrete.source_type, concrete.material_name, concrete.preset), ("preset", "M_Concrete", "concrete"))
        self.assertEqual(concrete.type_label, "Preset")
        self.assertEqual(concrete.source_label, "Preset · concrete")
        self.assertEqual(core.create_preset_item("concrete", {"M_Concrete"}).material_name, "M_Concrete_2")

        text_file = self.root / "notes.txt"
        text_file.write_text("not a material", encoding="utf-8")
        with self.assertRaises(ValueError):
            core.create_source_item(text_file)
        with self.assertRaises(FileNotFoundError):
            core.create_source_item(self.root / "missing.zip")
        with self.assertRaises(ValueError):
            core.create_preset_item("lava")

    def test_material_name_sanitizing(self) -> None:
        self.assertEqual(core.sanitize_material_name("brick wall-01"), "M_brick_wall_01")
        self.assertEqual(core.sanitize_material_name("M_Already_Good"), "M_Already_Good")
        self.assertEqual(core.sanitize_material_name("MI_Variant"), "MI_Variant")
        self.assertEqual(core.sanitize_material_name("!!!"), "")

    def test_generator_commands_for_all_engines(self) -> None:
        exe = core.python_executable()
        unreal_cmd, unreal_cwd = core.build_generator_command(
            "unreal",
            str(self.unreal / "Content"),
            "M_MetalPlates004",
            source_path=self.archive,
            force=True,
        )
        self.assertEqual(unreal_cmd[:2], [exe, str(ROOT / "generate_material.py")])
        self.assertIn("--project", unreal_cmd)
        self.assertIn(str(self.unreal / "MyUnrealProject.uproject"), unreal_cmd)
        self.assertIn("--textures_dir", unreal_cmd)
        self.assertIn(str(self.archive.resolve()), unreal_cmd)
        self.assertIn("--force", unreal_cmd)
        self.assertEqual(Path(unreal_cwd), self.unreal.resolve())

        godot_cmd, godot_cwd = core.build_generator_command(
            "godot",
            str(self.godot / "scenes"),
            "M_MetalPlates004",
            source_path=self.archive,
        )
        self.assertEqual(godot_cmd[:2], [exe, str(ROOT / "godot" / "generate_material.py")])
        self.assertIn(str(self.godot.resolve()), godot_cmd)
        self.assertNotIn("--force", godot_cmd)
        self.assertEqual(Path(godot_cwd), self.godot.resolve())

        unity_cmd, unity_cwd = core.build_generator_command(
            "unity",
            str(self.unity),
            "M_Concrete",
            preset="concrete",
        )
        self.assertEqual(unity_cmd[:2], [exe, str(ROOT / "unity" / "generate_material.py")])
        self.assertIn("--preset", unity_cmd)
        self.assertIn("concrete", unity_cmd)
        self.assertNotIn("--textures_dir", unity_cmd)
        self.assertEqual(Path(unity_cwd), self.unity.resolve())

        with self.assertRaises(ValueError):
            core.build_generator_command("godot", str(self.unreal), "M_Test", preset="concrete")
        with self.assertRaises(ValueError):
            core.build_generator_command("unreal", str(self.godot), "M_Test", preset="concrete")
        with self.assertRaises(ValueError):
            core.build_generator_command("unknown", str(self.unity), "M_Test", preset="concrete")

    def test_dropped_sources_keep_existing_folders_and_zips(self) -> None:
        spaced = self.root / "Folder With Spaces"
        spaced.mkdir()
        ignored = self.root / "notes.txt"
        ignored.write_text("x", encoding="utf-8")
        result = core.dropped_material_sources(
            [f'"{spaced}"', str(self.archive), str(ignored), str(self.root / "missing.zip"), ""]
        )
        self.assertEqual(result, [str(spaced.resolve()), str(self.archive.resolve())])


class GuiSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="materialgen_gui_smoke_")
        self.root = Path(self.temp.name)
        try:
            import MaterialGen_GUI as gui
        except Exception as ex:  # pragma: no cover - only when Tk is not installed
            self.skipTest(f"Tkinter is unavailable: {ex}")
        self.gui = gui

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _make_app(self):
        try:
            app = self.gui.MaterialGenApp()
        except Exception as ex:
            self.skipTest(f"Tk display is unavailable: {ex}")
        app.withdraw()
        app.update_idletasks()
        return app

    def test_browse_resolves_subfolder_and_queues_sources(self) -> None:
        project = self.root / "GodotGame"
        scenes = project / "scenes"
        scenes.mkdir(parents=True)
        (project / "project.godot").write_text("; test\n", encoding="utf-8")

        source = self.root / "Patina_Brick"
        source.mkdir()
        (source / "albedo.png").write_bytes(b"placeholder")
        archive = self.root / "marble_01_2k.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("marble_01_diff_2k.png", "placeholder")

        app = self._make_app()
        try:
            with mock.patch.object(self.gui.filedialog, "askdirectory", return_value=str(scenes)):
                app._browse_project()
            self.assertEqual(app.engine_var.get(), "Godot 4")
            self.assertEqual(app.project_var.get(), str(project.resolve()))
            self.assertIn("project detected", app.hint_var.get())

            app._add_source_paths([str(archive), str(source)], quiet=True)
            app._add_preset()
            self.assertEqual([item.material_name for item in app.items], ["M_Marble01", "M_PatinaBrick", "M_Concrete"])
            self.assertEqual(len(app.queue_tree.get_children()), 3)
            self.assertEqual(app.count_var.get(), "3 materials queued")

            app._refresh_tree(select_index=1)
            app._remove_selected()
            self.assertEqual([item.material_name for item in app.items], ["M_Marble01", "M_Concrete"])

            app._set_running(True)
            app._set_running(False)
            self.assertFalse(app.running)
        finally:
            app.destroy()

    def test_gui_batch_import_runs_generator(self) -> None:
        project = self.root / "GodotGame"
        project.mkdir()
        (project / "project.godot").write_text("; test\n", encoding="utf-8")

        pack = self.root / "brick_pack"
        pack.mkdir()
        Image.new("RGB", (2, 2), (120, 60, 40)).save(pack / "brick_albedo.png")
        Image.new("RGB", (2, 2), (200, 200, 200)).save(pack / "brick_ao.png")
        Image.new("RGB", (2, 2), (100, 100, 100)).save(pack / "brick_height.png")
        Image.new("RGB", (2, 2), (200, 200, 200)).save(pack / "brick_metallic.png")
        Image.new("RGB", (2, 2), (80, 80, 80)).save(pack / "brick_roughness.png")
        Image.new("RGB", (2, 2), (128, 240, 255)).save(pack / "brick_normal-ogl.png")
        archive = self.root / "guts-unity.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for path in pack.iterdir():
                zf.write(path, path.name)

        app = self._make_app()
        try:
            app.engine_var.set("Godot 4")
            app.project_var.set(str(project))
            app._add_source_paths([str(archive)], quiet=True)
            self.assertEqual(app.items[0].material_name, "M_GutsUnity")

            with (
                mock.patch.object(self.gui.messagebox, "showinfo") as showinfo,
                mock.patch.object(self.gui.messagebox, "showwarning") as showwarning,
                mock.patch.object(self.gui.messagebox, "showerror") as showerror,
            ):
                app._start_run()
                self.assertTrue(app.running)
                deadline = time.time() + 45
                while app.running and time.time() < deadline:
                    app.update()
                    time.sleep(0.03)
                app.update()

            self.assertFalse(app.running, "GUI import did not finish before timeout")
            showerror.assert_not_called()
            showwarning.assert_not_called()
            showinfo.assert_called_once()
            self.assertEqual(app.items[0].status, "Done")
            material_file = project / "Materials" / "GutsUnity" / "M_GutsUnity.tres"
            self.assertTrue(material_file.is_file())
            self.assertIn("GutsUnity", app.status_var.get() + app.log_text.get("1.0", "end"))
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
