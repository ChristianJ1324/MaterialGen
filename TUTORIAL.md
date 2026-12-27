# MaterialGen in your own project — Unreal Engine 5.9 setup tutorial

> This guide covers the **Unreal Engine** workflow (files at the repo root).
> For Godot 4 see [godot/TUTORIAL.md](godot/TUTORIAL.md); for Unity see [unity/TUTORIAL.md](unity/TUTORIAL.md).

This guide is for taking MaterialGen and using it in a different Unreal Engine 5.9 project. It is written in plain English. You do not need to edit any Python or PowerShell code to change where files go or how they are named — just one small settings file.

---

## 1. Download MaterialGen and copy it into your Unreal project

**New to GitHub?** On the GitHub repo page click the green **Code** button, then **Download ZIP**. Unzip it and rename the folder to `MaterialGen` if it is called `MaterialGen-main`. You do not need a GitHub account or Git.

Copy the whole `MaterialGen` folder into your own Unreal project, for example:

```
YourProject/
├── YourProject.uproject
├── Content/
├── Source/
└── Tools/
    └── MaterialGen/     <-- put the folder here
        ├── generate_material.py
        ├── materialgen_config.json   <-- the file you will edit
        └── ...
```

MaterialGen looks for your `.uproject` file by walking up from its own folder, so it also works from another folder name or depth if you prefer.

You need:

* Unreal Engine 5.9 installed and working on Windows (this workflow was built and tested with UE 5.9). The one-click drag-and-drop importer (`ImportMaterial.bat`) is Windows-only.
* Python 3 with `numpy` and `Pillow` installed (`pip install numpy Pillow`).

> **How to open a terminal in your project folder (Windows):** open the folder in File Explorer, click the address bar, type `powershell`, and press Enter.

---

## 2. Open `materialgen_config.json`

This file lives right beside the scripts. It controls every folder path and every naming pattern the tool uses. Open it in Notepad or VS Code.

The default file looks like this:

```json
{
  "masters_path": "/Game/Sequence/Mats/Masters",
  "generated_path": "/Game/Sequence/Mats/Generated",
  "defaults_folder": "Defaults",
  "master_names": {
    "pbr": "M_Master_PBR",
    "emissive": "M_Master_Emissive",
    "glass": "M_Master_Glass",
    "galaxy": "M_Master_Galaxy"
  },
  "default_texture_names": {
    "basecolor": "T_Default_BaseColor",
    "normal": "T_Default_Normal",
    "orm": "T_Default_ORM",
    "height": "T_Default_Height"
  },
  "material_prefix": "M_",
  "instance_prefix": "MI_",
  "texture_prefix": "T_",
  "texture_suffixes": {
    "basecolor": "BaseColor",
    "normal": "Normal",
    "orm": "ORM",
    "height": "Height"
  },
  "working_folder": "Saved/MaterialGen",
  "engine_path": ""
}
```

### What each setting means

| Setting | What it does | Example |
| --- | --- | --- |
| `masters_path` | Unreal folder for the four master materials and their fallback textures. | `/Game/MyGame/Materials/Masters` |
| `generated_path` | Unreal folder where new material instances (and their texture maps) are created. | `/Game/MyGame/Materials/Generated` |
| `defaults_folder` | Subfolder inside `masters_path` that holds the four tiny fallback textures. | `Defaults` |
| `master_names` | Asset names of the four master materials (one for each material type). | `"pbr": "M_Master_PBR"` |
| `default_texture_names` | Asset names of the four fallback textures used when a master is first built. | `"basecolor": "T_Default_BaseColor"` |
| `material_prefix` | Prefix the tool expects on your material/instance names. It is used for naming suggestions in the one-click importer and to work out the per-material subfolder name. | `M_` or `MAT_` |
| `instance_prefix` | Second prefix recognised when working out the subfolder name (for example `MI_Brick` -> folder `Brick`). | `MI_` or `INST_` |
| `texture_prefix` | Prefix put in front of imported texture asset names. | `T_` or `TEX_` |
| `texture_suffixes` | Ending added to each imported texture asset name. A material called `Brick` with prefix `T_` becomes `T_Brick_BaseColor`, `T_Brick_Normal`, and so on. | `"basecolor": "Albedo"` |
| `working_folder` | Where temporary PNGs, job files and logs are saved. This is relative to your `.uproject` folder. | `Saved/MaterialGen` |
| `engine_path` | Optional full path to `UnrealEditor-Cmd.exe`. Leave it as `""` to use `--engine`, the `UE_EDITOR_CMD` environment variable, or the built-in default path. | `D:/Unreal/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe` |

---

## 3. Example: change the folder paths and naming style

Say you want everything inside `/Game/MyGame/Materials`, and you want your instances to start with `MI_` and your textures to start with `TEX_`.

Change only these lines in `materialgen_config.json`:

```json
{
  "masters_path": "/Game/MyGame/Materials/Masters",
  "generated_path": "/Game/MyGame/Materials/Generated",
  "defaults_folder": "Defaults",
  "master_names": {
    "pbr": "M_Master_PBR",
    "emissive": "M_Master_Emissive",
    "glass": "M_Master_Glass",
    "galaxy": "M_Master_Galaxy"
  },
  "default_texture_names": {
    "basecolor": "T_Default_BaseColor",
    "normal": "T_Default_Normal",
    "orm": "T_Default_ORM",
    "height": "T_Default_Height"
  },
  "material_prefix": "MI_",
  "instance_prefix": "MI_",
  "texture_prefix": "TEX_",
  "texture_suffixes": {
    "basecolor": "BaseColor",
    "normal": "Normal",
    "orm": "ORM",
    "height": "Height"
  },
  "working_folder": "Saved/MaterialGen",
  "engine_path": ""
}
```

Now run the tool from your project folder with an instance called `MI_Brick`:

```powershell
python Tools\MaterialGen\generate_material.py --type pbr --name MI_Brick --preset brick
```

What you get:

* Master material: `/Game/MyGame/Materials/Masters/M_Master_PBR`
* Fallback textures: `/Game/MyGame/Materials/Masters/Defaults/T_Default_*`
* Instance: `/Game/MyGame/Materials/Generated/Brick/MI_Brick`
  (the folder is `Brick` because the `MI_` prefix is removed from the name)
* Textures: `/Game/MyGame/Materials/Generated/Brick/TEX_MI_Brick_BaseColor`, `..._Normal`, `..._ORM`, `..._Height`

---

## 4. Rules to avoid mistakes

* Unreal content paths must start with `/Game/` and use forward slashes `/`. No spaces.
  Good: `/Game/MyGame/Materials/Masters`
  Bad: `Game/MyGame/Materials`, `D:\Textures`, `/Game/My Game/Mats`
* Asset names and prefixes can only use letters, numbers and underscores (`A-Z`, `a-z`, `0-9`, `_`). No spaces, dashes or dots.
* You can use an empty prefix if you want no prefix at all: `"texture_prefix": ""`.
  If you do that, make sure the suffixes still keep texture names unique.
* The per-material subfolder is the instance name minus `instance_prefix` or `material_prefix`. You can always choose a folder yourself with `--asset_folder MyFolder` (or `-AssetFolder MyFolder` with the one-click importer).
* After changing `masters_path` or `master_names`, old instances still point at the old masters. Re-run the pipeline to build the masters at the new path and create new instances.
* You do not need to delete `Saved/MaterialGen`; it is only temporary work data and can be deleted at any time.

---

## 5. Rebuilding the masters by hand

The first normal run builds the masters automatically. To rebuild them on their own, run this from your project folder (replace the paths with your own):

```powershell
& "D:\Unreal\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" `
  "D:\YourProject\YourProject.uproject" `
  -run=pythonscript `
  -script="D:/YourProject/Tools/MaterialGen/build_master_materials.py" `
  -unattended -nosplash -nop4 -AllowCommandletRendering -stdout -FullStdOutLogOutput
```

This reads the same `materialgen_config.json`.

---

## 6. Using a different config file (optional)

Instead of editing the main config, you can keep several config files and pick one:

* CLI: `python Tools\MaterialGen\generate_material.py --config Tools\MaterialGen\my_config.json --type pbr --name M_Brick --preset brick`
* One-click importer: `ImportMaterial.bat -Config Tools\MaterialGen\my_config.json`
* Environment variable (read by everything, including the in-editor scripts):
  ```powershell
  $env:MATERIALGEN_CONFIG = "D:\YourProject\Tools\MaterialGen\my_config.json"
  ```

If no config file is found, the tool falls back to the default values shown in section 2.

---

## 7. Quick troubleshooting

| Problem | Fix |
| --- | --- |
| `Config file not found` | Check the path passed to `--config` / `-Config`, or remove it to use `materialgen_config.json`. |
| Error mentioning `masters_path` or `generated_path` | The path must start with `/Game/` and use single forward slashes with no spaces. |
| Error mentioning asset name or prefix | Use only letters, numbers and underscores. |
| `UnrealEditor-Cmd.exe not found` | Set `engine_path` in the config, pass `--engine <path>`, or set the `UE_EDITOR_CMD` environment variable. |
| `no .uproject found` | Put the `MaterialGen` folder inside your project, or pass `--project <path to your .uproject>`. |
| `Python 3 was not found` (one-click importer) | Install Python 3 and make sure `python` is on your PATH. |
| Material appears at the old path | You edited a different config file, or ran an older copy of the tool. Check `--config` and `MATERIALGEN_CONFIG`. |
