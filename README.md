# MaterialGen

**One-click PBR material importer for Unreal Engine, Godot and Unity.**

Download a material pack, pick your project, press **Import Materials**, and MaterialGen builds the material and wires every texture for you. No node graphs, no manual slot dragging, no renaming maps by hand.

![MaterialGen GUI](docs/screenshot.png)

## What it does

- **One simple GUI** — pick your project once and the engine is detected automatically.
- **Batch imports** — queue as many folders, ZIPs and presets as you like and import them in one run.
- **Works with the big free libraries** — ambientCG, Poly Haven, FreePBR, Patina exports and generic PBR packs.
- **Fixes maps automatically** — packs AO / Roughness / Metallic into ORM, fills missing AO with white, and selects or converts the right normal map for your engine.
- **FreePBR ready** — supports both Unreal-style and Unity-style FreePBR layouts, including `metallic.psd` files that store metallic in RGB and smoothness in alpha.
- **Built-in presets** — no textures handy? Try `concrete`, `brick`, `metal`, `wood`, `asphalt` or `plaster`.
- **Beginner-friendly, advanced when you want it** — use the file dialogs in the GUI, or drag folders and ZIPs straight onto `MaterialGen.bat`.

## Super quick start

You do not need Git or a GitHub account. Just download the ZIP and double-click the launcher.

1. Click the green **Code** button on GitHub, then **Download ZIP**.
2. Unzip it. If the folder is called `MaterialGen-main`, rename it to `MaterialGen`.
3. Install Python 3 from <https://www.python.org/downloads/>. On Windows, tick **"Add python.exe to PATH"** in the installer.
4. Open a terminal in the MaterialGen folder and install the two dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
   (Or `pip install numpy Pillow`.)
5. Double-click **`MaterialGen.bat`** (or run `python MaterialGen_GUI.py`).

Then, in the window:

1. **Choose your project** — pick the project root folder. MaterialGen detects Unreal, Godot or Unity, even if you pick a subfolder inside the project.
2. **Add material packages** — click **+ Add Folder…**, **+ Add ZIPs…** to select several at once, or add a **preset**.
3. **Press Import Materials** — each queued item shows its status, and the Activity panel logs the details.

Names are generated automatically, for example:

| Source | Default material name |
| --- | --- |
| `MetalPlates004_4K-PNG.zip` | `M_MetalPlates004` |
| `marble_01_2k.zip` | `M_Marble01` |
| `guts-ue.zip` | `M_GutsUe` |
| `guts-unity.zip` | `M_GutsUnity` |

Double-click any queued material to rename it. Duplicate names are avoided automatically by adding `_2`, `_3`, and so on. To overwrite a material that already exists in your project, tick **Replace materials with the same name**.

> Close Unreal or Unity for the target project before importing. Unity must also be signed in and activated.

## Supported material packs

Any folder or ZIP with common PBR texture names works. Tested layouts include:

| Pack | What MaterialGen reads |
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

## Advanced: drag and drop onto the launchers

- **Drag folders or ZIPs onto `MaterialGen.bat`** — the GUI opens with those materials already queued. Handy when you do not want to click through the file dialogs.
- **Drag folders or ZIPs onto `ImportMaterial.bat`** (Unreal only) — the classic terminal-style one-click importer, with multi-file support and prompts for each material name. For example:
  ```powershell
  ImportMaterial.bat -NoPause -DryRun "D:\Textures\guts-ue.zip"
  ```
  Use `-DryRun` to check discovered paths and names without launching Unreal.

Keep the MaterialGen folder anywhere on your computer. It does not need to be copied into your project for the GUI.

## Engine guides

### Unreal Engine 5

The GUI works out of the box. The first import builds the master materials in the background, which takes a minute; later imports are quick.

Want the Unreal-only console launcher instead? Copy the whole folder into `YourProject/Tools/MaterialGen`, then double-click `ImportMaterial.bat`.

Full details and config options: [TUTORIAL.md](TUTORIAL.md)

### Godot 4

The GUI works out of the box. MaterialGen writes a `.tres` material and its PNG maps, and runs Godot's headless import if Godot is available on your PATH (otherwise open the project in the editor once).

Full details and config options: [godot/TUTORIAL.md](godot/TUTORIAL.md)

### Unity

The GUI works out of the box. Close Unity for that project first; it reopens in the background to create the material. URP and Built-in are supported; HDRP is not.

Full details and config options: [unity/TUTORIAL.md](unity/TUTORIAL.md)

## Command line

The GUI calls the same simple generators, so you can also script imports directly:

```powershell
python generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick" --project "D:\Projects\MyGame\MyGame.uproject"
python godot\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\guts-unity.zip" --project "D:\Projects\MyGodotGame"
python unity\generate_material.py --type pbr --name M_Concrete --preset concrete --project "D:\Projects\MyUnityGame"
```

When MaterialGen is copied inside a project, `--project` can be omitted.

For all options, paths and naming settings, see [TUTORIAL.md](TUTORIAL.md), [godot/TUTORIAL.md](godot/TUTORIAL.md) and [unity/TUTORIAL.md](unity/TUTORIAL.md).

## Good to know

- Needs Python 3 with `numpy` and `Pillow` (`pip install -r requirements.txt`).
- Unreal workflow is for UE 5.9. The Unreal `ImportMaterial.bat` one-click importer is Windows only.
- Godot workflow tested on Godot 4.7.2.
- Unity workflow tested on Unity 6 with URP. Built-in support is included but tested less. HDRP is not supported.
- Output folders, prefixes and texture suffixes can be changed in each workflow's config JSON; the engine guides show how.
- The GUI and its `.bat` launchers are designed for Windows. On macOS/Linux, run `python MaterialGen_GUI.py` and use the command-line generators.

License: [MIT](LICENSE)
