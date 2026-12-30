# Universal Material Importer for Unreal Engine 5.9

One-click material importer. Use the GUI for the easiest setup, or the Unreal-only console launcher below.

## 1. Use the GUI (recommended)

1. Download **`UniversalMaterialImporter.exe`** from the [v1.0 release](https://github.com/ChristianJ1324/Universal-Material-Importer/releases/download/v1.0/UniversalMaterialImporter.exe) and double-click it. Nothing to install — no Python, no terminal.
2. Choose your Unreal project folder when the picker opens (the one containing the `.uproject`). Close Unreal for that project first.
3. Drag any material folder or ZIP onto the Universal Material Importer window — ambientCG, Poly Haven, FreePBR, Patina exports, generic PBR packs. (Or click **Choose Material Folder…** / **Choose ZIP…**, or try a built-in demo preset.)
4. Type a material name in the popup (a good one is already filled in) and click **Import Material**. Universal Material Importer imports it straight away.
5. The first import builds a few master materials in the background and takes about a minute; later imports are much faster. Drop another pack whenever you're ready.

You can also drag folders or ZIPs onto `UniversalMaterialImporter.exe` (or `UniversalMaterialImporter.bat` when running from source) to open the GUI, ask for the project and material name, then import right away.

Using Godot or Unity? See [godot/TUTORIAL.md](godot/TUTORIAL.md) or [unity/TUTORIAL.md](unity/TUTORIAL.md).

## 2. Unreal-only console importer

If you copy Universal Material Importer into your project, you also get the Windows-only console launcher. Copy the **whole** folder into your Unreal project like this:

```
YourProject/
├── YourProject.uproject
├── Content/
└── Tools/
    └── Universal-Material-Importer/
```

You need UE 5.9 and Python 3 with the packages in `requirements.txt` (`pip install -r requirements.txt`).

Double-click `Tools\Universal-Material-Importer\ImportMaterial.bat`. Pick the folder with your maps, or drag one or more folders / ambientCG, Poly Haven or FreePBR ZIPs onto the bat file. It extracts ZIPs temporarily, ignores preview thumbnails and `spec` maps, chooses/converts DirectX normals (`NormalDX`, `nor_dx`, `normal-dx`) for Unreal, converts FreePBR Unity-style `metallic.psd` smoothness from alpha, and packs missing AO as white. Press Enter to accept each derived name (for example `MetalPlates004_4K-PNG.zip` -> `M_MetalPlates004`, `marble_01_2k.zip` -> `M_Marble01`, `guts-ue.zip` -> `M_GutsUe`, `guts-unity.zip` -> `M_GutsUnity`), then it imports everything and builds the materials.

To verify dropped paths and names without launching Unreal, run `ImportMaterial.bat -NoPause -DryRun "D:\Textures\MetalPlates004_4K-PNG.zip"`.

You can also run the generator from a terminal:

```powershell
python Tools\Universal-Material-Importer\generate_material.py --type pbr --textures_dir "D:\Textures\MetalPlates004_4K-PNG.zip"
```

If Universal Material Importer lives outside your project, add `--project "D:\YourProject\YourProject.uproject"`. `--textures_dir` accepts a folder or ZIP. For external maps, `--name` is optional and defaults from the cleaned source name; add `--name M_Brick` to override it.

Or make a test material with no maps at all:

```powershell
python Tools\Universal-Material-Importer\generate_material.py --type pbr --name M_Concrete --preset concrete
```

The first time it runs, Unreal builds a few master materials in the background. That takes a minute, then later runs are quick.

## 3. Changing folders and names

Open `universal_material_importer_config.json` in Notepad. The main things people change:

| Setting | What it does |
| --- | --- |
| `masters_path` | Where the master materials go. Must start with `/Game/`. |
| `generated_path` | Where your new materials and textures go. Must start with `/Game/`. |
| `material_prefix` | Prefix you like using on material names, default `M_`. Used for the auto folder name. |
| `instance_prefix` | Second prefix it strips for the folder name, default `MI_`. So `MI_Brick` goes in a `Brick` folder. |
| `texture_prefix` | Prefix on texture names, default `T_`. |
| `texture_suffixes` | The bit at the end of each texture name, like `BaseColor` or `Normal`. |
| `working_folder` | Temp files and logs. Default `Saved/UniversalMaterialImporter`. |
| `engine_path` | Optional path to `UnrealEditor-Cmd.exe` if it isn't found automatically. |

Example: put everything under `/Game/MyGame/Materials` and name textures `TEX_...`:

```json
{
  "masters_path": "/Game/MyGame/Materials/Masters",
  "generated_path": "/Game/MyGame/Materials/Generated",
  "material_prefix": "M_",
  "instance_prefix": "MI_",
  "texture_prefix": "TEX_"
}
```

You don't need to copy the whole file. Just edit the lines you care about, the rest use defaults.

Then run:

```powershell
python Tools\Universal-Material-Importer\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick" --force
```

You get `/Game/MyGame/Materials/Generated/Brick/M_Brick` and its textures in the same folder.

## 4. Quick rules

- Unreal paths start with `/Game/` and use forward slashes. No spaces.
- Names and prefixes: letters, numbers and underscores only. No spaces or dashes.
- Already have a material with that name? Add `--force` to overwrite it.
- Want a specific subfolder? Add `--asset_folder MyFolder`.
- Changed `masters_path`? Old materials still point at the old masters, so run again to make new ones.
- `Saved/UniversalMaterialImporter` is just temp stuff, safe to delete.

## 5. Different config file (optional)

```powershell
python Tools\Universal-Material-Importer\generate_material.py --config Tools\Universal-Material-Importer\my_config.json --type pbr --name M_Brick --preset brick
```

Or with the bat file: `ImportMaterial.bat -Config Tools\Universal-Material-Importer\my_config.json`

## 6. If something breaks

| Problem | Fix |
| --- | --- |
| Config file not found | Check the `--config` path, or just remove it and use `universal_material_importer_config.json`. |
| Path error | `masters_path` and `generated_path` must start with `/Game/` and have no spaces. |
| Name or prefix error | Only letters, numbers and underscores. |
| `UnrealEditor-Cmd.exe not found` | Set `engine_path` in the config or pass `--engine "D:\...\UnrealEditor-Cmd.exe"`. |
| `no .uproject found` | Put Universal Material Importer inside your project or pass `--project "D:\YourProject\YourProject.uproject"`. |
| Python not found | Reinstall Python and tick "Add python.exe to PATH". |
| Material shows up in the old spot | You edited a different config, or ran a different copy. |
