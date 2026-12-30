# Universal Material Importer for Unity

One-click material importer. Use the GUI for the easiest setup, or run the Unity command-line generator below.

## Use the GUI (recommended)

1. Close Unity for the project you are importing into.
2. Download **`UniversalMaterialImporter.exe`** from the [v1.0 release](https://github.com/ChristianJ1324/Universal-Material-Importer/releases/download/v1.0/UniversalMaterialImporter.exe) and double-click it. Nothing to install — no Python, no terminal.
3. Choose your Unity project folder when the picker opens (the one containing `Assets` and `ProjectSettings`). The engine is detected automatically.
4. Drag a material folder or ZIP onto the Universal Material Importer window — ambientCG, Poly Haven, FreePBR, Patina exports, generic PBR packs. (Or click **Choose Material Folder…** / **Choose ZIP…**, or try a built-in demo preset.)
5. Type a material name in the popup (a good one is already filled in) and click **Import Material**. Unity starts in the background and creates the material; open Unity again when it finishes.

You can also drag folders or ZIPs onto `UniversalMaterialImporter.exe` (or `UniversalMaterialImporter.bat` when running from source) to open the GUI, ask for the project and material name, then import right away.

Using Unreal or Godot? See [../TUTORIAL.md](../TUTORIAL.md) or [../godot/TUTORIAL.md](../godot/TUTORIAL.md).

## 1. Drop it into your project (command line)

Download this repo as a ZIP (green **Code** button, then **Download ZIP**). Unzip it and rename the folder to `Universal-Material-Importer` if it ends in `-main`.

Copy the **whole** folder into your Unity project but keep it outside `Assets`:

```
YourUnityProject/
├── Assets/
├── ProjectSettings/
└── Tools/
    └── Universal-Material-Importer/
```

You need:

- Python 3 with the packages in `requirements.txt` (`pip install -r requirements.txt`).
- Unity installed and signed in/activated.
- Close Unity for that project while running the tool.
- URP or Built-in render pipeline. Tested on Unity 6000.3.20f1 with URP. HDRP isn't supported.

## 2. Run the command-line generator

Open a terminal in your Unity project folder and run:

```powershell
python Tools\Universal-Material-Importer\unity\generate_material.py --type pbr --textures_dir "D:\Textures\MetalPlates004_4K-PNG.zip"
```

If Universal Material Importer is kept outside the project, add `--project "D:\YourUnityProject"`.

Folders and ambientCG / Poly Haven / FreePBR ZIPs are accepted. For external maps, `--name` is optional (`MetalPlates004_4K-PNG.zip` becomes `M_MetalPlates004`, `marble_01_2k.zip` becomes `M_Marble01`, `guts-ue.zip` becomes `M_GutsUe`, `guts-unity.zip` becomes `M_GutsUnity`); pass `--name M_Brick` to override it. Preview thumbnails and `spec` maps are ignored, FreePBR Unity-style `metallic.psd` maps are unpacked from RGB metallic + alpha smoothness (and converted back to Unity MetallicSmoothness), and the OpenGL normal (`NormalGL` / `nor_gl` / `normal-ogl`) is selected automatically (a lone DirectX normal is converted).

No maps yet? Try a preset:

```powershell
python Tools\Universal-Material-Importer\unity\generate_material.py --type pbr --name M_Concrete --preset concrete
```

Unity opens in the background for a few seconds and makes the material. Then open Unity again and look in `Assets/Materials/Brick/M_Brick`.

The first run also copies a helper script into `Assets/Editor/UniversalMaterialImporter/UniversalMaterialImporterUnity.cs`. That's normal, leave it there.

## 3. Changing folders and names

Open `unity/universal_material_importer_config.json`:

| Setting | What it does |
| --- | --- |
| `materials_path` | Where materials and PNGs go. Must start with `Assets/`. |
| `shaders_path` | Where the emissive and galaxy shaders get copied. |
| `editor_script_path` | Where the helper script gets copied. |
| `material_prefix` | Prefix you use on names, default `M_`. Used for the auto folder name. |
| `instance_prefix` | Second prefix it strips for the folder name, default `MI_`. |
| `texture_prefix` | Prefix on texture files, default `T_`. |
| `texture_suffixes` | End of each texture name: `basecolor`, `normal`, `metallic_smoothness`, `occlusion`, `height`. |
| `working_folder` | Temp files and logs. Default `Saved/UniversalMaterialImporter`. |
| `unity_executable` | Optional path to `Unity.exe` if it isn't found automatically. |

Example: put stuff in `Assets/MyGame/Materials` and call textures `TEX_...`:

```json
{
  "materials_path": "Assets/MyGame/Materials",
  "shaders_path": "Assets/MyGame/Materials/UniversalMaterialImporterShaders",
  "texture_prefix": "TEX_",
  "texture_suffixes": {
    "basecolor": "Albedo",
    "normal": "Nrm",
    "metallic_smoothness": "MetallicSmoothness",
    "occlusion": "AO",
    "height": "Hgt"
  }
}
```

You get `Assets/MyGame/Materials/Brick/M_Brick.mat` and the maps next to it.

## 4. Quick rules

- `materials_path`, `shaders_path` and `editor_script_path` start with `Assets/` and use forward slashes.
- Names, folders and prefixes: letters, numbers and underscores only. No spaces or dashes.
- Already exists? Add `--force`.
- Want a specific subfolder? Add `--asset_folder MyFolder`.
- `--unity "C:\...\Unity.exe"` picks a specific Unity install. If it can't find Unity, set `unity_executable` in the config.
- Normal maps: `NormalGL` is selected for Unity and `NormalDX` is converted automatically. Generic maps retain the legacy DirectX-by-default behavior; use `--normal_format opengl` to describe an untagged OpenGL map.
- Maps: ORM gets split into MetallicSmoothness and AO for Unity. `pbr` and `glass` use URP Lit or Standard. `emissive` and `galaxy` use small custom shaders.

## 5. Different config file (optional)

```powershell
python Tools\Universal-Material-Importer\unity\generate_material.py --config Tools\Universal-Material-Importer\my_config.json --type pbr --name M_Brick --preset brick
```

Or set `$env:UNIVERSAL_MATERIAL_IMPORTER_UNITY_CONFIG` to the file path.

## 6. If something breaks

| Problem | Fix |
| --- | --- |
| Can't find `Assets` or `ProjectSettings` | Run from your Unity project folder or pass `--project "D:\YourUnityProject"`. |
| Unity not found | Pass `--unity "C:\...\Unity.exe"` or set `unity_executable` in the config. |
| No result file, exit code 198 | Unity isn't signed in/activated, or the project is already open in the editor. |
| Config error | Paths must start with `Assets/`. |
| Name or prefix error | Only letters, numbers and underscores. |
| Material already exists | Add `--force` or pick another name. |
| HDRP error | Use a URP or Built-in project. |
