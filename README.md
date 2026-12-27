# MaterialGen — procedural material workflows for Unreal, Godot and Unity

One procedural PBR texture generator with three drop-in engine workflows.
Each workflow takes the same material types (`pbr`, `emissive`, `glass`,
`galaxy`) and the same texture sources — a built-in seamless preset or a
drop-in `--textures_dir` folder (ComfyUI / external texture pack hook) — and
creates native materials in your project.

## Never used GitHub? Start here

You do **not** need a GitHub account or Git to use this. Everything can be downloaded as a ZIP.

1. On this GitHub page, click the green **Code** button, then click **Download ZIP**.
2. Unzip the downloaded file (for example `MaterialGen-main.zip`). If the unzipped folder is called `MaterialGen-main`, rename it to **`MaterialGen`** so the commands in the tutorials match exactly.
3. Install **Python 3** from <https://www.python.org/downloads/>. On Windows, tick **"Add python.exe to PATH"** in the installer. Then open a terminal and run:
   ```powershell
   pip install numpy Pillow
   ```
4. Pick your engine in the table below and follow its tutorial. Each tutorial walks you through copying the tool into your project, changing the folder/naming config, and running it.
5. Copy the **whole `MaterialGen` folder** into your project — not just the `godot` or `unity` subfolder — because the shared Python files at the top level are needed.

### How to open a terminal in your project folder (Windows)

In File Explorer, open your project folder (the one with your `.uproject`, `project.godot`, or `Assets/` folder), click the address bar, type `powershell`, and press Enter. Or open PowerShell and run `cd "D:\path\to\YourProject"` (keep the quotes if the path has spaces).

The example commands in the tutorials use Windows backslashes (`Tools\MaterialGen\...`). On macOS or Linux, use forward slashes (`Tools/MaterialGen/...`).

## Choose your engine

| Engine | Workflow folder | Config to edit | Plain-English tutorial |
| --- | --- | --- | --- |
| **Unreal Engine 5.9** | repo root (`generate_material.py`, `ue_materialgen.py`, ...) | [`materialgen_config.json`](materialgen_config.json) | [`TUTORIAL.md`](TUTORIAL.md) |
| **Godot 4** | [`godot/`](godot/) | [`godot/materialgen_config.json`](godot/materialgen_config.json) | [`godot/TUTORIAL.md`](godot/TUTORIAL.md) |
| **Unity** (URP / Built-in) | [`unity/`](unity/) | [`unity/materialgen_config.json`](unity/materialgen_config.json) | [`unity/TUTORIAL.md`](unity/TUTORIAL.md) |

### What is tested and any limits to know

| Engine | Tested with | Things to know |
| --- | --- | --- |
| **Unreal** | UE 5.9 on Windows | Built specifically for UE 5.9 (uses UE 5.9 material nodes). The one-click drag-and-drop importer (`ImportMaterial.bat`) is Windows-only; the main CLI is Python. Requires Unreal Editor installed. |
| **Godot** | Godot 4.7.2 | Works for Godot 4 projects without opening the editor to build materials. Godot is only needed if you want automatic texture import (`--headless --import`); otherwise just open the project in the editor once. |
| **Unity** | Unity 6000.3.20f1, URP 17.3.0 | URP is tested end to end. Built-in pipeline support is included in the same script but has not been run end to end yet. HDRP is not supported. Requires a Unity Editor that is installed and signed in/activated. Close the Unity Editor for the project while running the tool. |

Shared files at the repo root: `texture_forge.py` (procedural textures and
external-map discovery/packing), `materialgen_common.py` (CLI options and
image conversions for Godot/Unity) and `materialgen_config.py` (Unreal config
loader).

License: [MIT](LICENSE) — free to use, modify, and share.

Requirements: Python 3 with `numpy` and `Pillow`, plus the engine you are
targeting (UE 5.9, Godot 4, or Unity with URP or the Built-in pipeline).

---

## Unreal workflow (UE 5.9)

Offline + Unreal Editor Python pipeline that builds four reusable **master
materials** and creates **MaterialInstanceConstant** assets from them, either
from procedurally generated seamless PBR textures or from a drop-in
`--textures_dir` folder.

By default everything it creates lives under `/Game/Sequence/Mats/` (`Masters/` for the masters and defaults, `Generated/` for material instances and their maps). Every path and asset-name pattern can be changed in one small file, [`materialgen_config.json`](materialgen_config.json) — see the
**[plain-English setup tutorial](TUTORIAL.md)** for using MaterialGen in your own project.
No existing weapons, characters, enemies, maps, or third-party material packs
are touched.

### Using the Unreal workflow in your own project

Copy the `MaterialGen` folder into your project (for example `YourProject/Tools/MaterialGen`), edit `materialgen_config.json` to set your own Unreal content paths and naming prefix/suffix scheme, then run the commands below from your project root. The tool finds your `.uproject` automatically. Full step-by-step instructions — including what every config field means and a before/after example — are in **[TUTORIAL.md](TUTORIAL.md)**.

Requirements: UE 5.9 (the CLI defaults to `D:\Unreal\UE_5.9`; override with
`--engine`, the `UE_EDITOR_CMD` environment variable, or `engine_path` in
`materialgen_config.json`), Python 3 with `numpy` and `Pillow`.

### Files

| File | Runs in | Purpose |
| --- | --- | --- |
| `generate_material.py` | System Python | CLI entry point. Prepares the job, generates/imports textures, runs `UnrealEditor-Cmd.exe`, prints the summary. |
| `texture_forge.py` | System Python | Pure NumPy + Pillow seamless procedural PBR texture generator and external texture-folder discovery/packing. |
| `build_master_materials.py` | Unreal Editor Python | Builds/rebuilds the 4 masters + default textures and writes a compile report. |
| `run_material_job.py` | Unreal Editor Python | Worker launched by the CLI inside Unreal to import textures and create the instance. |
| `ue_materialgen.py` | Unreal Editor Python | Shared library: material graphs, texture import/compression, instance creation. |
| `materialgen_config.py` | Both | Shared config loader/validator (stdlib only). |
| `materialgen_config.json` | — | **Edit this** to change Unreal output paths and naming patterns. |
| `ImportMaterial.ps1` / `.bat` | Windows PowerShell | One-click/drag-and-drop PBR importer; reads the same config. |
| `TUTORIAL.md` | — | Simple step-by-step guide to changing Unreal paths and naming. |

---

## Unreal CLI quick start

Run from your Unreal project root (the folder containing your `.uproject`):

```powershell
# 1) PBR from built-in procedural preset (concrete)
python Tools\MaterialGen\generate_material.py --type pbr --name ConcreteTactical --preset concrete

# 2) PBR from an external texture folder (BaseColor/Normal/ORM or individual AO/Roughness/Metallic/Height)
python Tools\MaterialGen\generate_material.py --type pbr --name CustomBrick --textures_dir "D:\Textures\Brick"

# 3) Glass
python Tools\MaterialGen\generate_material.py --type glass --name FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15

# 4) Emissive
python Tools\MaterialGen\generate_material.py --type emissive --name HazardNeon --color 1.0,0.15,0.05 --intensity 12.0

# 5) Galaxy
python Tools\MaterialGen\generate_material.py --type galaxy --name DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0
```

Run `python Tools\MaterialGen\generate_material.py --help` for every option.

### One-click importer (no wiring or uploading by hand)

Double-click **`Tools\MaterialGen\ImportMaterial.bat`**, or drag a folder of exported PBR maps onto it. It opens a folder picker (or uses the dropped folder), suggests a `<material_prefix>Name` asset name (default `M_Name`), packs the maps (including ORM from separate AO/Roughness/Metallic), imports the textures, and saves a ready-to-use material instance under `<generated_path>/<Folder>/` parented to `M_Master_PBR` with object-local tiling. Paths, prefixes and suffixes come from `materialgen_config.json`. `<Folder>` is the asset name without its configured `instance_prefix`/`material_prefix` (default: `M_ChromeSilver` -> `ChromeSilver`); the material and its maps are written into that same new subfolder. Pass `-AssetFolder Name` to choose a different folder name, `-Config file.json` to use another config, or `-Destination /Game/...` to override the output root. If a material with that name already exists it asks before overwriting.

Command-line version:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File Tools\MaterialGen\ImportMaterial.ps1 `
  -Folder "D:\path\to\maps" -Name M_MyMaterial
```

Common options: `--name` (asset name), `--type {pbr,emissive,glass,galaxy}`,
`--force` (overwrite an existing instance of the same name), `--destination`
(root, default `generated_path` from the config, i.e. `/Game/Sequence/Mats/Generated`), `--asset_folder` (subfolder
under the destination; default is the name without the configured prefixes),
`--config` (use a different JSON config file; default `materialgen_config.json`
beside the tool or `$MATERIALGEN_CONFIG`), `--project`, `--engine`, `--timeout`, `--quiet`.

Rebuild the masters manually (replace the paths with your own):

```powershell
& "D:\Unreal\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" `
  "D:\YourProject\YourProject.uproject" `
  -run=pythonscript `
  -script="D:/YourProject/Tools/MaterialGen/build_master_materials.py" `
  -unattended -nosplash -nop4 -AllowCommandletRendering -stdout -FullStdOutLogOutput
```

(`-AllowCommandletRendering` is required for material compilation outside the
editor GUI; the CLI adds it automatically.)

---

## Generated assets

Paths and asset names below are the defaults from `materialgen_config.json`;
change them there to suit your project (see [TUTORIAL.md](TUTORIAL.md)).

Always created:

| Asset | Path |
| --- | --- |
| Default base color | `/Game/Sequence/Mats/Masters/Defaults/T_Default_BaseColor` |
| Default normal | `/Game/Sequence/Mats/Masters/Defaults/T_Default_Normal` |
| Default ORM | `/Game/Sequence/Mats/Masters/Defaults/T_Default_ORM` |
| Default height | `/Game/Sequence/Mats/Masters/Defaults/T_Default_Height` |
| PBR master | `/Game/Sequence/Mats/Masters/M_Master_PBR` |
| Emissive master | `/Game/Sequence/Mats/Masters/M_Master_Emissive` |
| Glass master | `/Game/Sequence/Mats/Masters/M_Master_Glass` |
| Galaxy master | `/Game/Sequence/Mats/Masters/M_Master_Galaxy` |

Per generated material `<Name>`, with `<Folder>` = the name without the configured `instance_prefix`/`material_prefix` (default `M_`/`MI_`, or `--asset_folder`):

* Instance: `/Game/Sequence/Mats/Generated/<Folder>/<Name>` (or under `--destination` / `generated_path`)
* External/procedural PBR textures, in the same subfolder: `/Game/Sequence/Mats/Generated/<Folder>/<texture_prefix><Name>_<suffix>` (default `T_<Name>_{BaseColor,Normal,ORM,Height}`)

Working files (generated PNGs, job/result JSON, UE logs) are in
`working_folder` from the config (default `Saved/MaterialGen/`). Texture PNGs are kept under
`Saved/MaterialGen/Textures/<Name>/`, so they can be reused or inspected.

---

## Master materials

### `M_Master_PBR` — Default Lit / Opaque

Tileable PBR graph. By default UVs use the same object-local projection as the environment masters (`LocalPosition * NonUniformScale / 250` on the dominant local axis, then `* UVTiling + UVOffset`), so scaled BasicShapes tile at a constant 2.5 m repeat instead of stretching their UVs. `UseWorldAligned` switches to planar world projection (`* UVTiling + UVOffset`, 1 m repeat). Height drives a `BumpOffset` node whose
output feeds all four texture samples.

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `BaseColorTex` | Texture2D (sRGB) | `T_Default_BaseColor` | Albedo |
| `NormalTex` | Texture2D (TC_Normalmap) | `T_Default_Normal` | Tangent normal |
| `ORMTex` | Texture2D (TC_Masks, linear) | `T_Default_ORM` | R=AO, G=Roughness, B=Metallic |
| `HeightTex` | Texture2D (TC_Masks, linear) | `T_Default_Height` | Height for BumpOffset |
| `UVTiling` | Vector | `1,1,0,0` | UV scale (XY) |
| `UVOffset` | Vector | `0,0,0,0` | UV offset (XY) |
| `Tint` | Vector | `1,1,1` | Albedo tint |
| `RoughnessMultiplier` | Scalar | `1.0` | Multiplies ORM.G |
| `MetallicMultiplier` | Scalar | `1.0` | Multiplies ORM.B |
| `NormalIntensity` | Scalar | `1.0` | XY strength of normal map |
| `AOStrength` | Scalar | `1.0` | AO lerp 0..1 into base color |
| `HeightRatio` | Scalar | `0.03` | BumpOffset height ratio |
| `UseWorldAligned` | Static switch | `false` | `false` = object-local scaled projection (2.5 m repeat); `true` = world-aligned planar UVs (auto axis by vertex normal, 1 m repeat) |

CLI options: `--preset {concrete,brick,metal,wood,asphalt,plaster}`,
`--textures_dir`, `--texture_res` (default 512), `--seed`, `--tiling x,y`,
`--offset x,y`, `--roughness_mult`, `--metallic_mult`, `--normal_intensity`,
`--ao_strength`, `--height_ratio`, `--tint r,g,b`, `--world_aligned`.

Procedural output per run: `<Name>_BaseColor.png` (sRGB),
`<Name>_Normal.png`, `<Name>_ORM.png`, `<Name>_Height.png`. All patterns are
periodic (torus-wrapped FFT noise / integer-period patterns), so they tile.

`--textures_dir` conventions: file names containing `BaseColor`/`Albedo`/
`Diffuse`, `Normal`/`NRM`/`Nor`, `ORM`/`ARM`/`RMA`, `Height`/`Disp` are
recognized (case-insensitive, separators optional). If individual `AO`,
`Roughness`, and `Metallic` maps are supplied instead of ORM, they are packed
into an ORM PNG automatically (missing channels use defaults and emit
warnings). BaseColor imports with `TC_Default`/sRGB, Normal with
`TC_Normalmap`/linear, ORM and Height with `TC_Masks`/linear.

### `M_Master_Emissive` — Unlit

Pulsing/flickering emissive with a panned procedural noise mask and a Fresnel
rim glow.

| Parameter | Type | Default |
| --- | --- | --- |
| `Color` | Vector | `1.0,0.2,0.05` |
| `Intensity` | Scalar | `10.0` |
| `PulseSpeed` / `PulseMin` | Scalar | `3.0` / `0.35` |
| `FlickerSpeed` / `FlickerAmount` | Scalar | `14.0` / `0.35` |
| `NoiseScale` / `NoiseStrength` | Scalar | `5.0` / `0.35` |
| `PannerSpeed` | Vector | `0.05,0.03` |
| `RimColor` / `RimIntensity` | Vector / Scalar | `1,1,1` / `2.0` |
| `FresnelExponent` | Scalar | `3.0` |

CLI options: `--color`, `--intensity`, `--pulse_speed`, `--pulse_min`,
`--flicker_speed`, `--flicker_amount`, `--noise_scale`, `--noise_strength`,
`--panner_speed x,y`, `--rim_color`, `--rim_intensity`, `--fresnel_exponent`.

### `M_Master_Glass` — Thin Translucent (Blend Mode: Translucent, Two Sided)

Uses `MSM_ThinTranslucent` with `RM_Index_Of_Refraction` on the `Refraction`
pin, a `ThinTranslucentMaterialOutput` node (transmittance color = tint, the
UE 5.9 requirement for Thin Translucent), Fresnel-driven specular reflection,
and a procedural smudge noise added to roughness.

| Parameter | Type | Default |
| --- | --- | --- |
| `Tint` | Vector | `0.8,0.9,1.0` |
| `Roughness` | Scalar | `0.1` |
| `Opacity` | Scalar | `0.25` |
| `IOR` | Scalar | `1.45` |
| `SmudgeStrength` / `SmudgeScale` | Scalar | `0.25` / `6.0` |
| `ReflectionStrength` / `FresnelExponent` | Scalar | `1.0` / `5.0` |

CLI options: `--tint`, `--roughness`, `--opacity`, `--ior`, `--smudge_strength`,
`--smudge_scale`, `--reflection_strength`, `--fresnel_exponent`.

### `M_Master_Galaxy` — Unlit, fully procedural (no textures)

Animated UV panning (`Panner`) feeds two chained `BumpOffset` layers (far
nebula height and near detail height) for multi-layer parallax; procedural
nebula color and procedural starfield/twinkle are created with HLSL Custom
nodes and summed into Emissive Color.

| Parameter | Type | Default |
| --- | --- | --- |
| `ColorA` / `ColorB` | Vector | `0.1,0.02,0.3` / `0.0,0.6,1.0` |
| `Intensity` / `StarIntensity` | Scalar | `4.0` / `1.5` |
| `ParallaxDepth` | Scalar | `0.06` |
| `NebulaScale` / `StarScale` | Scalar | `3.0` / `24.0` |
| `StarDensity` | Scalar | `0.85` |
| `TwinkleSpeed` | Scalar | `2.0` |
| `PanSpeed` | Vector | `0.02,0.01` |

CLI options: `--color_a`, `--color_b`, `--intensity`, `--star_intensity`,
`--parallax_depth`, `--nebula_scale`, `--star_scale`, `--star_density`,
`--twinkle_speed`, `--pan_speed x,y`.

---

## Unreal: how the CLI executes

1. Generates procedural PNGs (or discovers/packs external maps) under
   `Saved/MaterialGen/`.
2. Writes `Saved/MaterialGen/<Name>_job.json`.
3. Runs:
   `UnrealEditor-Cmd.exe "<project>.uproject" -run=pythonscript -script="<Tools>/MaterialGen/run_material_job.py" -unattended -nosplash -nop4 -AllowCommandletRendering -stdout -FullStdOutLogOutput -abslog="Saved/MaterialGen/<Name>_ue.log"`
   with `MATERIALGEN_JOB` / `MATERIALGEN_RESULT` environment variables.
4. Inside Unreal: imports textures (configuring compression + sRGB and saving),
   creates the `MaterialInstanceConstant`, sets parent, applies all
   scalar/vector/texture/static-switch parameters, calls
   `update_material_instance`, reads `get_material_error_expressions` on the
   master, saves the instance, and writes `Saved/MaterialGen/<Name>_result.json`.
5. The CLI prints the asset path, parent, save status and compile errors, and
   exits `0` only when the result JSON reports `ok: true`.
   (The UE commandlet's own process exit code can be `1` on this project even
   on success because the engine emits a startup ensure for a deprecated
   engine-config cvar; the pipeline treats the JSON compile/save result and
   the absence of `Failed to compile` warnings as authoritative.)

Editor GUI alternative: if the main editor is open and its Python/MCP endpoint
is running, the same `ue_materialgen.py` functions can be called in-editor
(`build_masters()`, `run_job(job_dict)`); the CLI always uses
`UnrealEditor-Cmd.exe` so it works without the GUI.

---

## Verification pass (current state)

Generated and verified with a fresh editor process loading the saved assets:

| Asset | Shading / Blend | Expressions | Compile errors |
| --- | --- | --- | --- |
| `M_Master_PBR` | Default Lit / Opaque | 33 | 0 |
| `M_Master_Emissive` | Unlit / Opaque | 27 | 0 |
| `M_Master_Glass` | Thin Translucent / Translucent | 15 | 0 |
| `M_Master_Galaxy` | Unlit / Opaque | 25 | 0 |
| `MI_Test_Concrete` → `M_Master_PBR` | — | — | 0 |
| `MI_Test_Glass` → `M_Master_Glass` | — | — | 0 |
| `MI_Test_Emissive` → `M_Master_Emissive` | — | — | 0 |
| `MI_Test_Galaxy` → `M_Master_Galaxy` | — | — | 0 |

Test instances created with:

```powershell
python Tools\MaterialGen\generate_material.py --type pbr --name MI_Test_Concrete --preset concrete
python Tools\MaterialGen\generate_material.py --type glass --name MI_Test_Glass --tint 0.8,0.9,1.0 --roughness 0.15
python Tools\MaterialGen\generate_material.py --type emissive --name MI_Test_Emissive --color 1.0,0.15,0.05 --intensity 12.0
python Tools\MaterialGen\generate_material.py --type galaxy --name MI_Test_Galaxy --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0
```

Reports/logs: `Saved/MaterialGen/<Name>_result.json`, `<Name>_ue.log`,
`Saved/MaterialGen/reports/<Name>_last.json`, `build_masters_report.json`.

---

## Godot workflow (Godot 4)

A separate workflow in [`godot/`](godot/) that writes native Godot text
resources (`.tres`) next to their PNG maps — no Godot Editor session is needed
to create the material (the editor is only used optionally for headless import).

| Material type | Godot resource |
| --- | --- |
| `pbr` | `ORMMaterial3D` (albedo, normal, ORM, heightmap/parallax, tiling/offset, tint) |
| `glass` | `StandardMaterial3D` (alpha transparency, two-sided, roughness, IOR-based refraction) |
| `emissive` | `ShaderMaterial` with an embedded Godot shader (pulse, flicker, noise mask, fresnel rim) |
| `galaxy` | `ShaderMaterial` with an embedded Godot shader (animated nebula + starfield) |

Outputs (defaults, configurable in [`godot/materialgen_config.json`](godot/materialgen_config.json)):

* Material: `res://Materials/<Folder>/<Name>.tres`
* PBR textures in the same folder: `T_<Name>_{BaseColor,Normal,ORM,Height}.png`
* Working files: `Saved/MaterialGen/` relative to the Godot project folder

```powershell
# Run from your Godot project root (folder containing project.godot)
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_Concrete --preset concrete
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick"
python Tools\MaterialGen\godot\generate_material.py --type glass --name M_FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15
python Tools\MaterialGen\godot\generate_material.py --type emissive --name M_HazardNeon --color 1.0,0.15,0.05 --intensity 12
python Tools\MaterialGen\godot\generate_material.py --type galaxy --name M_DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0
```

PNG maps from the procedural generator are DirectX-style; the Godot workflow
flips the normal green channel to OpenGL automatically. For external
OpenGL-style normal packs add `--normal_format opengl`.

Full setup, config fields, before/after naming example and troubleshooting:
**[godot/TUTORIAL.md](godot/TUTORIAL.md)**.

---

## Unity workflow (URP / Built-in)

A separate workflow in [`unity/`](unity/) that converts PBR maps to Unity's
layouts and creates a native `.mat` asset by running the Unity Editor in batch
mode. The first run auto-installs its editor helper into
`Assets/Editor/MaterialGen/MaterialGenUnity.cs`.

* PBR: URP Lit or Built-in Standard material (BaseColor, OpenGL normal,
  MetallicSmoothness, AO, height map, tiling/offset, tint, normal intensity)
* Glass: URP Lit / Built-in Standard transparent two-sided material
* Emissive and Galaxy: custom animated unlit shaders (`MaterialGen/Emissive`,
  `MaterialGen/Galaxy`) written into the project automatically
* HDRP is not supported yet (URP and Built-in are)

Outputs (defaults, configurable in [`unity/materialgen_config.json`](unity/materialgen_config.json)):

* Material: `Assets/Materials/<Folder>/<Name>.mat`
* PBR textures in the same folder:
  `T_<Name>_{BaseColor,Normal,MetallicSmoothness,AO,Height}.png`
* Working files: `Saved/MaterialGen/` relative to the Unity project folder

```powershell
# Run from your Unity project root (folder containing Assets/ and ProjectSettings/)
python Tools\MaterialGen\unity\generate_material.py --type pbr --name M_Concrete --preset concrete
python Tools\MaterialGen\unity\generate_material.py --type pbr --name M_Brick --textures_dir "D:\Textures\Brick"
python Tools\MaterialGen\unity\generate_material.py --type glass --name M_FrostedGlass --tint 0.8,0.9,1.0 --roughness 0.15
python Tools\MaterialGen\unity\generate_material.py --type emissive --name M_HazardNeon --color 1.0,0.15,0.05 --intensity 12
python Tools\MaterialGen\unity\generate_material.py --type galaxy --name M_DeepNebula --color_a 0.1,0.02,0.3 --color_b 0.0,0.6,1.0
```

The Unity Editor must be installed, activated/licensed, and closed while the
batch job runs (or at least not blocking the project). Pass `--unity <path to
Unity.exe>` or set `unity_executable` in the config if it is not auto-detected.

Full setup, config fields, before/after naming example and troubleshooting:
**[unity/TUTORIAL.md](unity/TUTORIAL.md)**.
