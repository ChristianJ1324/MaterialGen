# MaterialGen for Godot 4

One-click material importer. Use the GUI for the easiest setup, or run the Godot command-line generator below.

## Use the GUI (recommended)

1. Download **`MaterialGen.exe`** from the [v1.0 release](https://github.com/ChristianJ1324/MaterialGen/releases/download/v1.0/MaterialGen.exe) and double-click it. Nothing to install — no Python, no terminal.
2. Choose your Godot project folder when the picker opens (the one containing `project.godot`).
3. Drag a material folder or ZIP onto the MaterialGen window — ambientCG, Poly Haven, FreePBR, Patina exports, generic PBR packs. (Or click **Choose Material Folder…** / **Choose ZIP…**, or try a built-in demo preset.)
4. Type a material name in the popup (a good one is already filled in) and click **Import Material**. MaterialGen writes the material straight away.

If Godot is on your PATH, in `godot_executable`, or in a common install folder, MaterialGen also runs a headless Godot import. Otherwise, open the project in the editor once to import the PNG textures. You can also drag folders or ZIPs onto `MaterialGen.exe` (or `MaterialGen.bat` when running from source) to open the GUI, ask for the project and material name, then import right away.

Using Unreal or Unity? See [../TUTORIAL.md](../TUTORIAL.md) or [../unity/TUTORIAL.md](../unity/TUTORIAL.md).

## 1. Drop it into your project (command line)

Download this repo as a ZIP (green **Code** button, then **Download ZIP**). Unzip it and rename the folder to `MaterialGen` if it ends in `-main`.

Copy the **whole** folder into your Godot project, not just the `godot` subfolder:

```
YourGodotProject/
├── project.godot
├── Materials/
└── Tools/
    └── MaterialGen/
```

You need Python 3 with the packages in `requirements.txt` (`pip install -r requirements.txt`) and Godot 4 (tested on 4.7.2). The Godot editor is optional.

## 2. Run the command-line generator

Open a terminal in your Godot project folder and run:

```powershell
python Tools\MaterialGen\godot\generate_material.py --type pbr --textures_dir "D:\Textures\MetalPlates004_4K-PNG.zip"
```

If MaterialGen is kept outside the project, add `--project "D:\YourGodotProject"`.

Folders and ambientCG / Poly Haven / FreePBR ZIPs are accepted. For external maps, `--name` is optional (`MetalPlates004_4K-PNG.zip` becomes `M_MetalPlates004`, `marble_01_2k.zip` becomes `M_Marble01`, `guts-ue.zip` becomes `M_GutsUe`, `guts-unity.zip` becomes `M_GutsUnity`); pass `--name M_Brick` to override it. Preview thumbnails and `spec` maps are ignored, FreePBR Unity-style `metallic.psd` maps are unpacked from RGB metallic + alpha smoothness, and the OpenGL normal (`NormalGL` / `nor_gl` / `normal-ogl`) is selected automatically (a lone DirectX normal is converted).

No maps yet? Try a built-in preset:

```powershell
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_Concrete --preset concrete
```

It writes `res://Materials/Brick/M_Brick.tres` and puts the PNG maps next to it. Open the project in Godot and use the material. If Godot is in your PATH or you set `godot_executable`, it also runs a headless import for you.

## 3. Changing folders and names

Open `godot/materialgen_config.json`:

| Setting | What it does |
| --- | --- |
| `materials_path` | Where materials and PNGs go. Must start with `res://`. |
| `material_prefix` | Prefix you use on names, default `M_`. Used for the auto folder name. |
| `instance_prefix` | Second prefix it strips for the folder name, default `MI_`. |
| `texture_prefix` | Prefix on texture files, default `T_`. |
| `texture_suffixes` | The end of each texture name, like `BaseColor`, `Normal`, `ORM`, `Height`. |
| `working_folder` | Temp files and logs. Default `Saved/MaterialGen`. |
| `godot_executable` | Optional path to Godot if it isn't found automatically. |

Example: put stuff in `res://MyGame/Materials` and call textures `TEX_...`:

```json
{
  "materials_path": "res://MyGame/Materials",
  "texture_prefix": "TEX_",
  "texture_suffixes": {
    "basecolor": "Albedo",
    "normal": "Nrm",
    "orm": "ORM",
    "height": "Hgt"
  }
}
```

Then run with `--force` if you're replacing one:

```powershell
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick" --force
```

You get `res://MyGame/Materials/Brick/M_Brick.tres` and maps like `TEX_M_Brick_Albedo.png` in the same folder.

## 4. Quick rules

- `materials_path` starts with `res://` and uses forward slashes.
- Names, folders and prefixes: letters, numbers and underscores only. No spaces or dashes.
- Already exists? Add `--force`.
- Want a specific subfolder? Add `--asset_folder MyFolder`.
- `--godot "C:\path\to\Godot.exe"` tells it which Godot to use. `--no_import` skips the auto import.
- Normal maps: `NormalGL` is selected for Godot and `NormalDX` is converted automatically. Generic maps retain the legacy DirectX-by-default behavior; use `--normal_format opengl` to describe an untagged OpenGL map.
- Materials made: `pbr` gives an ORMMaterial3D, `glass` a StandardMaterial3D, `emissive` and `galaxy` a ShaderMaterial.

## 5. Different config file (optional)

```powershell
python Tools\MaterialGen\godot\generate_material.py --config Tools\MaterialGen\my_config.json --type pbr --name M_Brick --preset brick
```

Or set `$env:MATERIALGEN_GODOT_CONFIG` to the file path.

## 6. If something breaks

| Problem | Fix |
| --- | --- |
| Can't find `project.godot` | Run from your Godot project folder or pass `--project "D:\YourGodotProject"`. |
| Config error | `materials_path` must start with `res://`. |
| Name or prefix error | Only letters, numbers and underscores. |
| Material made but textures missing in Godot | Open the project in the editor once so Godot imports the PNGs. |
| Texture looks upside down | Use `--normal_format opengl` for OpenGL-style normal maps. |
| Material already exists | Add `--force` or pick another name. |
