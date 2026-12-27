# MaterialGen for Godot 4 — simple setup tutorial

This guide is for using the Godot workflow in your own Godot 4 project. It is written in plain English — you only edit one JSON file to change where files go and how they are named.

> Using Unreal instead? See [../TUTORIAL.md](../TUTORIAL.md). Using Unity? See [../unity/TUTORIAL.md](../unity/TUTORIAL.md).

---

## 1. Download MaterialGen and copy it into your Godot project

**New to GitHub?** On the GitHub repo page click the green **Code** button, then **Download ZIP**. Unzip it and rename the folder to `MaterialGen` if it is called `MaterialGen-main`. You do not need a GitHub account or Git.

Now copy the **entire** MaterialGen folder (not just the `godot` subfolder — the shared Python files at the top level are needed) into your Godot project, for example:

```
YourGodotProject/
├── project.godot
├── Materials/                 <-- generated materials will go here
└── Tools/
    └── MaterialGen/           <-- put the whole folder here
        ├── texture_forge.py
        ├── materialgen_common.py
        └── godot/
            ├── generate_material.py
            ├── godot_materialgen.py
            └── materialgen_config.json   <-- the file you will edit
```

The folder includes a `.gdignore` file, so Godot ignores the tool folder itself. You need Python 3 with `numpy` and `Pillow` installed (`pip install numpy Pillow`), and Godot 4 (tested with Godot 4.7.2). The Godot editor is optional — it is only used for the automatic headless texture import.

> **How to open a terminal in your project folder (Windows):** open the folder in File Explorer, click the address bar, type `powershell`, and press Enter.

---

## 2. Open `godot/materialgen_config.json`

This file controls every folder path and naming pattern for the Godot workflow:

```json
{
  "materials_path": "res://Materials",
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
  "godot_executable": ""
}
```

### What each setting means

| Setting | What it does | Example |
| --- | --- | --- |
| `materials_path` | Godot `res://` folder where materials and their PNG maps are written. | `res://MyGame/Materials` |
| `material_prefix` | Prefix the workflow expects on material names. Used to work out the per-material subfolder name. | `M_` or `MAT_` |
| `instance_prefix` | Second prefix recognised when working out the subfolder name (`MI_Brick` -> folder `Brick`). | `MI_` or `INST_` |
| `texture_prefix` | Prefix put in front of generated/imported texture files. | `T_` or `TEX_` |
| `texture_suffixes` | Ending added to each texture file. A material called `Brick` with prefix `T_` becomes `T_Brick_BaseColor.png`, `T_Brick_Normal.png`, and so on. | `"basecolor": "Albedo"` |
| `working_folder` | Where temporary PNGs, job files, logs and reports go. Relative to the Godot project folder. | `Saved/MaterialGen` |
| `godot_executable` | Optional path to the Godot executable for automatic `--headless --import`. Leave `""` to use `--godot`, the `GODOT_BIN` environment variable, or `godot`/`godot4` on your PATH. | `D:/Godot/Godot.exe` |

---

## 3. Example: change paths and naming style

Say you want everything under `res://MyGame/Materials`, material names like `MI_Brick`, and texture names starting with `TEX_`:

Change only these lines in `godot/materialgen_config.json`:

```json
{
  "materials_path": "res://MyGame/Materials",
  "material_prefix": "MI_",
  "instance_prefix": "MI_",
  "texture_prefix": "TEX_",
  "texture_suffixes": {
    "basecolor": "Albedo",
    "normal": "Nrm",
    "orm": "ORM",
    "height": "Hgt"
  },
  "working_folder": "Saved/MaterialGen",
  "godot_executable": ""
}
```

Now run the tool from your Godot project folder:

```powershell
python Tools\MaterialGen\godot\generate_material.py --type pbr --name MI_Brick --preset brick
```

What you get inside your project:

* Material: `res://MyGame/Materials/Brick/MI_Brick.tres`
  (folder is `Brick` because the `MI_` prefix is removed from the name)
* Textures in the same folder:
  `TEX_MI_Brick_Albedo.png`, `TEX_MI_Brick_Nrm.png`, `TEX_MI_Brick_ORM.png`, `TEX_MI_Brick_Hgt.png`

---

## 4. All the ways to run it

Run from your Godot project root (the folder with `project.godot`):

```powershell
# PBR from a built-in procedural preset (concrete, brick, metal, wood, asphalt, plaster)
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_Concrete --preset concrete

# PBR from your own textures (BaseColor/Normal/ORM, or separate AO/Roughness/Metallic/Height)
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick"

# Glass, emissive and galaxy
python Tools\MaterialGen\godot\generate_material.py --type glass --name M_FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15
python Tools\MaterialGen\godot\generate_material.py --type emissive --name M_HazardNeon --color 1.0,0.15,0.05 --intensity 12
python Tools\MaterialGen\godot\generate_material.py --type galaxy --name M_DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0
```

Useful extra options:

* `--force` overwrites an existing material with the same name.
* `--asset_folder MyFolder` puts the material in a specific subfolder instead of the name-derived one.
* `--destination res://MyOtherFolder` overrides `materials_path` for one run.
* `--godot "C:\path\to\Godot.exe"` uses a specific Godot executable for the optional headless import.
* `--no_import` skips running Godot; you can just open the project in the editor and it will import the PNGs.
* `--project "D:\YourGodotProject"` tells the tool where the project is if you are not running from its folder.
* `--quiet` prints only the final summary. `--help` lists every option.

What gets created for each material type:

| Type | Godot resource | Notes |
| --- | --- | --- |
| `pbr` | `ORMMaterial3D` | Albedo, normal, ORM, heightmap/parallax, tint, tiling/offset, normal intensity |
| `glass` | `StandardMaterial3D` | Transparent, two-sided, tint, opacity, roughness, refraction from IOR |
| `emissive` | `ShaderMaterial` | Embedded shader with pulsing, flicker, noise mask and fresnel rim |
| `galaxy` | `ShaderMaterial` | Embedded shader with animated nebula and twinkling starfield |

**Normal maps:** the procedural generator makes DirectX-style normals, and Godot expects OpenGL-style normals, so the tool flips the green channel automatically. If you bring your own normal map that is already OpenGL-style, add `--normal_format opengl` so it is copied without flipping.

**Engine notes:** `--roughness_mult`, `--metallic_mult` and `--ao_strength` are baked into the generated ORM texture. `--height_ratio` is converted to a Godot `heightmap_scale` (0.03 becomes 3.0). Glass options like smudge/reflection/fresnel are accepted for consistency with the Unreal workflow but the Godot glass material only uses tint, opacity, roughness and IOR.

---

## 5. Rules to avoid mistakes

* `materials_path` must start with `res://`. No backslashes.
* Material names, folders and prefixes can only use letters, numbers and underscores (`A-Z`, `a-z`, `0-9`, `_`). No spaces, dashes or dots.
* You can use an empty prefix if you want none: `"texture_prefix": ""`.
* If the material already exists, the tool stops unless you pass `--force`.
* If no Godot executable is found, the material is still written — just open your project in the Godot editor once so the PNGs get imported.
* Generated `.import` files and `.godot/` cache belong to Godot; `Saved/MaterialGen` is only temporary work data and can be deleted.

---

## 6. Using a different config file (optional)

* CLI: `python Tools\MaterialGen\godot\generate_material.py --config Tools\MaterialGen\my_godot_config.json --type pbr --name M_Brick --preset brick`
* Environment variable: `$env:MATERIALGEN_GODOT_CONFIG = "D:\YourGodotProject\Tools\MaterialGen\my_godot_config.json"`

If no config file is found, the defaults above are used.

---

## 7. Quick troubleshooting

| Problem | Fix |
| --- | --- |
| `Config file not found` | Check the path passed to `--config`, or omit it to use `godot/materialgen_config.json`. |
| Error about `materials_path` | It must be a `res://...` path with forward slashes. |
| Error about a name, folder or prefix | Use only letters, numbers and underscores. |
| `Could not find project markers ['project.godot']` | Run the command from your Godot project folder, or pass `--project <folder containing project.godot>`. |
| Material is created but textures look missing in Godot | Open the project in the editor once (or pass `--godot <path>` / set `GODOT_BIN`) so Godot imports the PNGs. |
| Normal map looks inverted | For external maps use `--normal_format opengl` if your map is OpenGL-style, or leave the default for DirectX-style maps. |
| Material already exists | Add `--force`, or choose another `--name`. |
