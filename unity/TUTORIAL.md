# MaterialGen for Unity — simple setup tutorial

This guide is for using the Unity workflow in your own Unity project. It is written in plain English — you only edit one JSON file to change where files go and how they are named.

> Using Unreal instead? See [../TUTORIAL.md](../TUTORIAL.md). Using Godot? See [../godot/TUTORIAL.md](../godot/TUTORIAL.md).

---

## 1. Download MaterialGen and copy it into your Unity project

**New to GitHub?** On the GitHub repo page click the green **Code** button, then **Download ZIP**. Unzip it and rename the folder to `MaterialGen` if it is called `MaterialGen-main`. You do not need a GitHub account or Git.

Now copy the **entire** MaterialGen folder (not just the `unity` subfolder — the shared Python files at the top level are needed) into your Unity project, **outside `Assets/`** so Unity does not import the tool itself:

```
YourUnityProject/
├── Assets/
├── ProjectSettings/
└── Tools/
    └── MaterialGen/           <-- put the whole folder here
        ├── texture_forge.py
        ├── materialgen_common.py
        └── unity/
            ├── generate_material.py
            ├── materialgen_config.json   <-- the file you will edit
            ├── Editor/
            │   └── MaterialGenUnity.cs   <-- auto-copied into Assets/Editor/MaterialGen/
            └── Shaders/
                ├── MaterialGenEmissive_URP.shader
                ├── MaterialGenEmissive_BuiltIn.shader
                ├── MaterialGenGalaxy_URP.shader
                └── MaterialGenGalaxy_BuiltIn.shader
```

You need:

* Python 3 with `numpy` and `Pillow` (`pip install numpy Pillow`).
* The Unity Editor installed and **activated/licensed** (sign in through Unity Hub if needed). The workflow runs Unity in batch mode to create the `.mat` asset.
* A **URP** (Universal Render Pipeline) or **Built-in** render pipeline project. URP is tested with Unity 6000.3.20f1 (URP 17.3.0); Built-in support is included but has not been run end to end yet. HDRP is not supported yet.
* Close the Unity Editor for that project while running the tool (Unity locks the project folder while it is open).

> **How to open a terminal in your project folder (Windows):** open the folder in File Explorer, click the address bar, type `powershell`, and press Enter.

---

## 2. Open `unity/materialgen_config.json`

This file controls every folder path and naming pattern for the Unity workflow:

```json
{
  "materials_path": "Assets/Materials",
  "shaders_path": "Assets/Materials/MaterialGenShaders",
  "editor_script_path": "Assets/Editor/MaterialGen/MaterialGenUnity.cs",
  "material_prefix": "M_",
  "instance_prefix": "MI_",
  "texture_prefix": "T_",
  "texture_suffixes": {
    "basecolor": "BaseColor",
    "normal": "Normal",
    "metallic_smoothness": "MetallicSmoothness",
    "occlusion": "AO",
    "height": "Height"
  },
  "working_folder": "Saved/MaterialGen",
  "unity_executable": ""
}
```

### What each setting means

| Setting | What it does | Example |
| --- | --- | --- |
| `materials_path` | Folder under `Assets/` where materials and their PNG maps are written. | `Assets/MyGame/Materials` |
| `shaders_path` | Folder where the Unity emissive/galaxy shaders are copied when needed. | `Assets/MyGame/Materials/MaterialGenShaders` |
| `editor_script_path` | Where the editor helper C# script is auto-installed in your project. | `Assets/Editor/MaterialGen/MaterialGenUnity.cs` |
| `material_prefix` | Prefix the workflow expects on material names. Used to work out the per-material subfolder name. | `M_` or `MAT_` |
| `instance_prefix` | Second prefix recognised when working out the subfolder name (`MI_Brick` -> folder `Brick`). | `MI_` or `INST_` |
| `texture_prefix` | Prefix put in front of generated/imported texture files. | `T_` or `TEX_` |
| `texture_suffixes` | Ending added to each texture file. `basecolor`, `normal`, `metallic_smoothness`, `occlusion` and `height` are the five Unity textures. | `"basecolor": "Albedo"` |
| `working_folder` | Where temporary PNGs, job files, logs and reports go. Relative to the Unity project folder. | `Saved/MaterialGen` |
| `unity_executable` | Optional full path to `Unity.exe`. Leave `""` to use `--unity`, the `UNITY_EDITOR` environment variable, or the newest Unity Hub install. | `C:/Program Files/Unity/Hub/Editor/6000.3.20f1/Editor/Unity.exe` |

---

## 3. Example: change paths and naming style

Say you want everything under `Assets/MyGame/Materials`, material names like `MI_Brick`, and texture names starting with `TEX_`:

Change only these lines in `unity/materialgen_config.json`:

```json
{
  "materials_path": "Assets/MyGame/Materials",
  "shaders_path": "Assets/MyGame/Materials/MaterialGenShaders",
  "editor_script_path": "Assets/Editor/MaterialGen/MaterialGenUnity.cs",
  "material_prefix": "MI_",
  "instance_prefix": "MI_",
  "texture_prefix": "TEX_",
  "texture_suffixes": {
    "basecolor": "Albedo",
    "normal": "Nrm",
    "metallic_smoothness": "MetallicSmoothness",
    "occlusion": "AO",
    "height": "Hgt"
  },
  "working_folder": "Saved/MaterialGen",
  "unity_executable": ""
}
```

Now run the tool from your Unity project folder:

```powershell
python Tools\MaterialGen\unity\generate_material.py --type pbr --name MI_Brick --preset brick
```

What you get inside your project:

* Material: `Assets/MyGame/Materials/Brick/MI_Brick.mat`
  (folder is `Brick` because the `MI_` prefix is removed from the name)
* Textures in the same folder:
  `TEX_MI_Brick_Albedo.png`, `TEX_MI_Brick_Nrm.png`, `TEX_MI_Brick_MetallicSmoothness.png`, `TEX_MI_Brick_AO.png`, `TEX_MI_Brick_Hgt.png`

---

## 4. All the ways to run it

Run from your Unity project root (the folder with `Assets/` and `ProjectSettings/`):

```powershell
# PBR from a built-in procedural preset (concrete, brick, metal, wood, asphalt, plaster)
python Tools\MaterialGen\unity\generate_material.py --type pbr --name M_Concrete --preset concrete

# PBR from your own textures (BaseColor/Normal/ORM, or separate AO/Roughness/Metallic/Height)
python Tools\MaterialGen\unity\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick"

# Glass, emissive and galaxy
python Tools\MaterialGen\unity\generate_material.py --type glass --name M_FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15
python Tools\MaterialGen\unity\generate_material.py --type emissive --name M_HazardNeon --color 1.0,0.15,0.05 --intensity 12
python Tools\MaterialGen\unity\generate_material.py --type galaxy --name M_DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0
```

Useful extra options:

* `--force` overwrites an existing material with the same name.
* `--asset_folder MyFolder` puts the material in a specific subfolder instead of the name-derived one.
* `--destination Assets/MyOtherFolder` overrides `materials_path` for one run.
* `--unity "C:\Program Files\Unity\Hub\Editor\...\Editor\Unity.exe"` uses a specific Unity install.
* `--project "D:\YourUnityProject"` tells the tool where the project is if you are not running from its folder.
* `--timeout 1800` gives a slow first-time Unity import more time (default 900 seconds).
* `--quiet` prints only the final summary. `--help` lists every option.

What the workflow does on each run:

1. Generates/imports the texture maps and **converts them for Unity**:
   * normal map is flipped to Unity's OpenGL-style green channel,
   * ORM is split into `MetallicSmoothness` (metallic in R, smoothness in A) and `AO`,
   * roughness/metallic/AO multipliers are baked into those maps.
2. Copies the editor helper `MaterialGenUnity.cs` into `Assets/Editor/MaterialGen/` if it is missing or outdated.
3. Launches Unity in batch mode (`-batchmode -nographics -quit -executeMethod ...`). Unity configures the texture import settings, picks the right shader for your pipeline (**URP Lit** or **Built-in Standard**, detected automatically), creates the material, saves it, and reports back.
4. For `emissive` and `galaxy`, Unity also gets a small custom shader (`MaterialGen/Emissive` or `MaterialGen/Galaxy`) copied into `shaders_path`.

What gets created for each material type:

| Type | Unity material |
| --- | --- |
| `pbr` | URP Lit or Standard with BaseColor, Normal, MetallicSmoothness, AO, tiling/offset, tint, normal intensity |
| `glass` | URP Lit / Standard transparent two-sided material (tint, opacity, roughness) |
| `emissive` | Custom unlit shader with pulsing, flicker, noise mask and fresnel rim |
| `galaxy` | Custom unlit two-sided shader with animated nebula and twinkling starfield |

**Normal maps:** the procedural generator makes DirectX-style normals and Unity expects OpenGL-style normals, so the tool flips the green channel automatically. If you bring your own normal map that is already OpenGL-style, add `--normal_format opengl` so it is copied without flipping.

**Engine notes:** glass in Unity approximates the Unreal glass master — it is a transparent Lit/Standard material and does not include refraction or the smudge noise. The height map is copied and imported but URP Lit/Standard do not use parallax height directly. HDRP is not supported yet (the tool stops with a clear message).

---

## 5. Rules to avoid mistakes

* `materials_path`, `shaders_path` and `editor_script_path` must start with `Assets/` and use forward slashes. No `..`, no backslashes.
* Material names, folders and prefixes can only use letters, numbers and underscores (`A-Z`, `a-z`, `0-9`, `_`). No spaces, dashes or dots.
* You can use an empty prefix if you want none: `"texture_prefix": ""`.
* If the material already exists, the tool stops unless you pass `--force`.
* Close the Unity Editor for that project before running the tool.
* `Saved/MaterialGen` is only temporary work data and can be deleted.

---

## 6. Unity executable and license

The tool looks for Unity in this order:

1. `--unity <path>`
2. the `UNITY_EDITOR` environment variable
3. `unity_executable` in `unity/materialgen_config.json`
4. `Unity` on your PATH
5. the newest install under the Unity Hub editor folder

If Unity is not activated/licensed, the batch process exits with code 198 and no result file is written; the tool prints the Unity log tail so you can see the license message. Sign in through Unity Hub / activate your license, then run the command again.

---

## 7. Using a different config file (optional)

* CLI: `python Tools\MaterialGen\unity\generate_material.py --config Tools\MaterialGen\my_unity_config.json --type pbr --name M_Brick --preset brick`
* Environment variable: `$env:MATERIALGEN_UNITY_CONFIG = "D:\YourUnityProject\Tools\MaterialGen\my_unity_config.json"`

If no config file is found, the defaults above are used.

---

## 8. Quick troubleshooting

| Problem | Fix |
| --- | --- |
| `Config file not found` | Check the path passed to `--config`, or omit it to use `unity/materialgen_config.json`. |
| Error about a path | `materials_path`, `shaders_path` and `editor_script_path` must start with `Assets/`. |
| Error about a name, folder or prefix | Use only letters, numbers and underscores. |
| `Could not find project markers ['Assets', 'ProjectSettings']` | Run the command from your Unity project folder, or pass `--project <folder containing Assets and ProjectSettings>`. |
| `Unity Editor not found` | Pass `--unity <path to Unity.exe>`, set `UNITY_EDITOR`, or set `unity_executable` in the config. |
| `Unity produced no result file` / exit code 198 | Unity is not licensed/activated, or another Unity Editor has the project open. Check the log tail printed by the tool. |
| Unity fails to compile `MaterialGenUnity.cs` | Your Unity version may be newer/older than expected; check the Unity log for the exact compiler error. |
| Material already exists | Add `--force`, or choose another `--name`. |
| `HDRP projects are not supported yet` | Use a URP or Built-in render pipeline project. |
