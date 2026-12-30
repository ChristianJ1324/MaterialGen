# MaterialGen

Tiny addon that takes your material maps (like the folder Patina gives you) and drops a ready-to-use material into Unreal, Godot or Unity. All the maps get wired up for you. No node mess, no dragging textures into slots.

Made for people who are new to game engines and just want their material to work.

## Super quick start

You don't need a GitHub account or Git, just download the ZIP.

1. Click the green **Code** button on GitHub, then **Download ZIP**.
2. Unzip it. If the folder is called `MaterialGen-main`, rename it to `MaterialGen` so the commands below match.
3. Install Python 3 from <https://www.python.org/downloads/>. On Windows tick **"Add python.exe to PATH"** in the installer. Then open a terminal and run:
   ```powershell
   pip install numpy Pillow
   ```
4. Double-click `MaterialGen.bat` (Windows) or run `python MaterialGen_GUI.py`. Pick your project folder, pick your maps folder or ambientCG ZIP (or a preset), then hit **Create Material**. Names default from the source, such as `MetalPlates004_4K-PNG.zip` -> `M_MetalPlates004`. You can also drag a folder/ZIP onto `MaterialGen.bat`, and keep MaterialGen anywhere; it does not need to be copied into your project for the GUI.
5. Want terminal commands or to change output folders and names? See the short guides below.

On Windows you can open a terminal in a folder by clicking the address bar in File Explorer, typing `powershell` and pressing Enter.

## Got your own maps instead of Patina?

Any folder or ZIP of PBR maps works too. Just point `--textures_dir` at it; `--name` is optional for external maps. It finds common names like BaseColor/Albedo/Diffuse/Color, Normal/NRM/NormalDX/NormalGL, ORM/ARM/RMA and Height/Displacement, including ambientCG and Poly Haven naming such as `MetalPlates004_4K-PNG_Color.png` and `marble_01_diff_2k.png`. Thumbnails, `spec` maps and scene files are ignored. If you have separate AO, Roughness and Metalness maps instead of a packed ORM, it packs them into ORM for you (white AO when no AO map exists). Unreal selects the DirectX normal (`NormalDX` or `nor_dx`); Godot and Unity select the OpenGL normal (`NormalGL` or `nor_gl`), converting a lone opposite-format normal when needed.

```powershell
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_MyMaterial --textures_dir "D:\Textures\MyMaterial"
```

Same thing for Unity, just change `godot` to `unity`. For Unreal you can drag one or more map folders or ambientCG / Poly Haven ZIPs straight onto `ImportMaterial.bat`; press Enter to accept each derived material name.

## Unreal Engine 5.9

The GUI above works out of the box. Want the Unreal one-click importer instead? Copy the whole folder into `YourProject/Tools/MaterialGen`, then double-click `ImportMaterial.bat`. Drop map folders or ambientCG / Poly Haven ZIPs on it (multiple at once works), or double-click it and pick a folder. Press Enter to accept each default name and it builds the materials in your project for you.

Command line version and how to change paths/names: [TUTORIAL.md](TUTORIAL.md)

## Godot 4

The GUI above works out of the box. Prefer the terminal? Copy the whole folder into `YourGodotProject/Tools/MaterialGen` and run this from your Godot project folder:

```powershell
python Tools\MaterialGen\godot\generate_material.py --type pbr --name M_MyMaterial --textures_dir "D:\path\to\your\maps"
```

How to change paths/names and all the options: [godot/TUTORIAL.md](godot/TUTORIAL.md)

## Unity

The GUI above works out of the box. Prefer the terminal? Copy the whole folder into `YourUnityProject/Tools/MaterialGen` (keep it outside `Assets`), close Unity for that project, then run this from your Unity project folder:

```powershell
python Tools\MaterialGen\unity\generate_material.py --type pbr --name M_MyMaterial --textures_dir "D:\path\to\your\maps"
```

Open Unity again when it finishes and your material will be in `Assets/Materials`.

How to change paths/names and all the options: [unity/TUTORIAL.md](unity/TUTORIAL.md)

## Good to know

- Needs Python 3 with `numpy` and `Pillow`.
- Unreal workflow is for UE 5.9. The one-click importer is Windows only.
- Godot workflow tested on Godot 4.7.2.
- Unity workflow tested on Unity 6 with URP. Built-in support is there too but hasn't been tested as much. HDRP isn't supported. Unity needs to be signed in and activated.
- You can change all output folders and naming in each workflow's config json. The tutorials show how.
- No maps handy? You can use the built-in presets instead: `concrete`, `brick`, `metal`, `wood`, `asphalt`, `plaster`.

License: [MIT](LICENSE)
