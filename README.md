# Universal Material Importer

**Download one `.exe`. Drop a material pack on the window. Get a ready-to-use material.**

Universal Material Importer is a one-click PBR material importer for **Unreal Engine**, **Godot** and **Unity**, made for people who have never used a game engine before. No Python, no terminal, no node graphs, no dragging textures into slots.

### [Download UniversalMaterialImporter.exe (v1.0 for Windows)](https://github.com/ChristianJ1324/Universal-Material-Importer/releases/download/v1.0/UniversalMaterialImporter.exe)

[All releases](https://github.com/ChristianJ1324/Universal-Material-Importer/releases) · [Screenshot](docs/screenshot-dark.png)

![Universal Material Importer GUI](docs/screenshot-dark.png)

## How to use it

1. **Download `UniversalMaterialImporter.exe`** from the release link above and double-click it. Nothing to install.
   - If Windows shows "Windows protected your PC", click **More info → Run anyway** (the app is new and not code-signed yet).
2. **Choose your game project** when the folder picker opens. Pick the folder that contains your `.uproject` (Unreal), `project.godot` (Godot), or `Assets` + `ProjectSettings` (Unity). Universal Material Importer detects the engine automatically. Picking a subfolder inside a project works too.
3. **Drag a material folder or ZIP anywhere onto the Universal Material Importer window.**
   - You can also click **Choose Material Folder…** or **Choose ZIP…**.
   - Universal Material Importer asks for a **material name** (a good name is filled in already — press Enter to accept it or type your own).
4. Press **Import Material**. Universal Material Importer builds the material, wires every texture and saves it into your project. The result appears in the **Imports** list, with details in **Activity**.
5. That's it. Drop another folder or ZIP whenever you want; the window stays open for the next pack.

> **Before importing:** close Unreal or Unity for the target project. Unity must also be signed in and activated. Godot can stay open, and its headless import runs automatically if Godot is found.

If material names are reused, **Replace if a material with this name already exists** is ticked by default. Untick it if you'd rather keep the existing material and use a new name.

No texture pack handy? Pick a built-in demo from the dropdown (`concrete`, `brick`, `metal`, `wood`, `asphalt`, `plaster`) and click **Add**.

## What it does

- **Drag, name, import** — the whole workflow. No editing config files or typing commands.
- **Finds your engine automatically** — Unreal, Godot and Unity projects are detected from the project folder.
- **Works with the big free libraries** — ambientCG, Poly Haven, FreePBR, Patina exports and generic PBR packs.
- **Fixes maps automatically** — packs AO / Roughness / Metallic into ORM, fills missing AO with white, and selects or converts the right normal map for your engine.
- **FreePBR ready** — supports both Unreal-style and Unity-style FreePBR layouts, including `metallic.psd` files that store metallic in RGB and smoothness in alpha.
- **Batch friendly** — drop several folders or ZIPs at once and name each one; they import one after another.
- **Built-in presets** — try a procedural material even with no textures.
- **Advanced when you want it** — the source tree still includes the command-line generators and the Unreal drag/drop launcher.

## Supported material packs

Any folder or ZIP with common PBR texture names works. Tested layouts include:

| Pack | What Universal Material Importer reads |
| --- | --- |
| **ambientCG** ZIP / folder | `Color`, `NormalDX` / `NormalGL`, `Roughness`, `Metalness`, `Displacement` |
| **Poly Haven** ZIP / folder | `diff`, `nor_dx` / `nor_gl`, `arm`, `disp` |
| **FreePBR Unreal** ZIP | albedo, AO, height, metallic PNG, roughness PNG, `normal-dx` |
| **FreePBR Unity** ZIP | albedo, AO, height, `metallic.psd` (RGB metallic + alpha smoothness), `normal-ogl` |
| **Patina exports** | Patina map folders |
| **Generic PBR packs** | BaseColor / Albedo / Diffuse / Color, Normal / NRM / DX / GL, ORM / ARM / RMA, separate AO / Roughness / Metallic, Height / Displacement |

How maps are handled:

- Separate AO, Roughness and Metallic maps are packed into ORM automatically. If there is no AO map, AO is filled with white.
- Unreal uses DirectX normals (`NormalDX`, `nor_dx`, `normal-dx`). Godot and Unity use OpenGL normals (`NormalGL`, `nor_gl`, `normal-ogl`). If a pack only has the opposite format, it is converted for you, so any supported pack works in any engine.
- Thumbnails, `preview` images, `spec` maps and scene files are ignored.
- FreePBR `metallic.psd` is unpacked into metallic + roughness for the ORM pipeline, and converted back to Unity's MetallicSmoothness map for Unity.

Example automatic names (you can change any of them in the name prompt):

| Source | Suggested name |
| --- | --- |
| `MetalPlates004_4K-PNG.zip` | `M_MetalPlates004` |
| `marble_01_2k.zip` | `M_Marble01` |
| `guts-ue.zip` | `M_GutsUe` |
| `guts-unity.zip` | `M_GutsUnity` |

## Engine guides

### Unreal Engine 5

- Close Unreal for that project before importing.
- The first import builds a few master materials in the background and takes about a minute; later imports are quick.
- Everything is saved under `Content/Sequence/Mats/Generated/` by default.
- Universal Material Importer finds Unreal automatically from the registry or common install folders. If yours is somewhere unusual, set `UE_EDITOR_CMD` or `engine_path` in `universal_material_importer_config.json` when running from source.

Full details and config options: [TUTORIAL.md](TUTORIAL.md)

### Godot 4

- Universal Material Importer writes a `.tres` material and its PNG maps into `res://Materials/<Name>/`.
- If `godot` is on your PATH or found in a common install folder, Universal Material Importer runs Godot's headless import for you. Otherwise, open the project in the editor once to import the PNG textures.

Full details and config options: [godot/TUTORIAL.md](godot/TUTORIAL.md)

### Unity

- Close Unity for that project first. Universal Material Importer starts Unity in the background to create the material, then you can open Unity again.
- Unity must be installed through Unity Hub (auto-detected) and signed in/activated.
- URP and Built-in render pipelines are supported. HDRP is not.
- Universal Material Importer installs its small editor helper into `Assets/Editor/UniversalMaterialImporter/UniversalMaterialImporterUnity.cs` automatically.

Full details and config options: [unity/TUTORIAL.md](unity/TUTORIAL.md)

## Run from source (optional)

You only need this if you want to modify Universal Material Importer or run the command-line tools. The released `.exe` already includes everything.

1. Download or clone this repo.
2. Install Python 3, then run `pip install -r requirements.txt`.
3. Double-click **`UniversalMaterialImporter.bat`** (or run `python UniversalMaterialImporter_GUI.py`).

Folders or ZIPs dropped onto `UniversalMaterialImporter.exe` or `UniversalMaterialImporter.bat` open the GUI, ask for the project and material name, then import right away.

### Command line

The GUI uses the same generators, so advanced users can script imports:

```powershell
python generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick" --project "D:\Projects\MyGame\MyGame.uproject"
python godot\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\guts-unity.zip" --project "D:\Projects\MyGodotGame"
python unity\generate_material.py --type pbr --name M_Concrete --preset concrete --project "D:\Projects\MyUnityGame"
```

When Universal Material Importer is copied inside a project, `--project` can be omitted.

Unreal-only legacy launcher: copy the whole folder into `YourProject/Tools/Universal-Material-Importer` and double-click `ImportMaterial.bat`. It accepts dragged folders/ZIPs and supports dry runs:

```powershell
ImportMaterial.bat -NoPause -DryRun "D:\Textures\guts-ue.zip"
```

For all options, paths and naming settings, see [TUTORIAL.md](TUTORIAL.md), [godot/TUTORIAL.md](godot/TUTORIAL.md) and [unity/TUTORIAL.md](unity/TUTORIAL.md).

## Building the Windows release

The release exe is built by `.github/workflows/release.yml` on Windows with PyInstaller. To build it locally:

```powershell
pip install -r requirements.txt pyinstaller
python -m unittest discover -s tests -v
python -m PyInstaller --noconfirm --clean UniversalMaterialImporter.spec
.\dist\UniversalMaterialImporter.exe --self-test "$env:TEMP\universal_material_importer_selftest.json"
```

The self-test checks the bundled drag-and-drop library, generator modules and a real Godot material import without needing a Godot install. Pushing a tag like `v1.0` builds `dist/UniversalMaterialImporter.exe`, verifies it and attaches it to the GitHub release.

## Good to know

- The release exe is for **Windows 10/11 (64-bit)**. It bundles Python, NumPy, Pillow and native drag-and-drop support.
- Building from source and the Unreal `ImportMaterial.bat` launcher are also Windows-focused.
- Unreal workflow is for UE 5.9. Godot workflow tested on Godot 4.7.2. Unity workflow tested on Unity 6000.3.20f1 with URP; Built-in is included but tested less.
- Output folders, prefixes and texture suffixes can be changed in each workflow's config JSON when running from source; the engine guides show how.

License: [MIT](LICENSE)
