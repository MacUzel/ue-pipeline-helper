# UE Pipeline Helper

A two-piece tool that automates the tedious texture-handling steps when moving
assets from **Blender** to **Unreal Engine**:

1. **Blender add-on** — renames textures on selected meshes to Unreal's
   standard convention (`T_AssetName_BC`, `T_AssetName_N`, …) in one click.
2. **Unreal Engine script** — scans the imported textures, fixes their sRGB /
   compression / LOD-group settings, creates a Material Instance for each
   asset, and binds every texture to the correct parameter on a Master
   Material.

Together they turn a 5-minute manual chore per asset into a one-click flow on
each side.

> **Why it exists:** On a typical asset, an artist renames ~5–8 textures by
> hand and then re-binds them inside UE one parameter at a time. This pipeline
> does both in one click and reduces the manual prep step by roughly **80%**.

---

## Features

### Blender side (`ue_pipeline_helper.py`)
- One-click renaming of textures to UE convention: `T_<AssetName>_<Suffix>`
- Auto-detects 10 PBR map types: `BC`, `N`, `R`, `M`, `AO`, `ORM`, `E`, `H`, `S`, `O`
- Choose the asset name source: **object name** or **material name**
- Scope: process only **selected** meshes or **the whole scene**
- **Dry-run mode** prints what would change without modifying anything
- **Collision detection** — two textures resolving to the same target name
  (or a name already used by another image) are reported instead of being
  silently mangled by Blender's `.001` fallback
- One-click **FBX export** with UE-friendly defaults (axis, scale, smoothing)
- Lives in the N-panel under a dedicated **"UE Pipeline"** tab
- Full undo support (each run is a single undo step)

### Unreal Engine side (`unreal/texture_binder.py`)
- Scans a content folder for `T_*_<Suffix>` textures and parses them
- Fixes per-map settings automatically:
  - `BC`, `E` → sRGB on
  - `N` → `TC_NORMALMAP` compression + `WorldNormalMap` LOD group
  - `R`, `M`, `AO`, `ORM` → `TC_MASKS`, sRGB off
  - `H`, `O` → `TC_GRAYSCALE`
- Creates `MI_<AssetName>` from a Master Material if one doesn't exist (or
  updates the existing one)
- Binds every texture to the matching parameter on the Master Material,
  warning if a parameter is missing
- **Configurable parameter mapping** — pass `param_map=` at the call site to
  match your master material's parameter names without editing the script
- Uses `EditorAssetSubsystem` on UE 5.1+, falls back to `EditorAssetLibrary`
  on older versions
- **Right-click a folder in the Content Browser** to bind textures — zero
  Python typing required after the one-time install
- Auto-registers on editor startup via `init_unreal.py`; also exposed under
  **Tools > UE Pipeline: Bind Textures to MI**

---

## Installation

### Blender add-on

1. Download `ue_pipeline_helper.py`
2. In Blender: `Edit > Preferences > Add-ons > Install...`
3. Pick the file, then tick the checkbox next to **UE Pipeline Helper**
4. Open the 3D Viewport, press `N`, and look for the **UE Pipeline** tab

Tested on Blender 3.0+ and Blender 4.x.

### Unreal Engine script

**One-time setup (no Python typing afterwards):**

1. In Unreal: `Edit > Plugins`, search for **Python Editor Script Plugin** and
   enable it. Restart the editor.
2. Copy **both** files into `<Project>/Content/Python/`:
   - `unreal/texture_binder.py`
   - `unreal/init_unreal.py`
3. Restart the editor one more time. Done — `init_unreal.py` registers the
   menus automatically on every editor launch.

**Daily use — pick the workflow that fits the asset:**

**A) Asset comes from FAB / Quixel / a purchased pack** — the Material
Instances already exist, you just need to fill their texture slots:

- Select the Material Instances in the Content Browser (you can ctrl-click
  several at once).
- Right-click → **UE Pipeline: Bind Textures to Selected MIs**.
- Textures in the same folder are auto-detected by keyword
  (`*_BaseColor`, `*_Normal`, `*_Metallic`, …) — they do **not** need to
  follow the `T_*_<Suffix>` convention. Each MI's parent material is
  inspected and matching parameters are filled in.

> **Phong / legacy FBX materials.** When you import an FBX that carries
> embedded materials, Unreal silently creates a parent material called
> `FBXLegacyPhongSurfaceMater`. It compiles with errors on modern SM6 shaders
> and its parameter names are Phong-style (`DiffuseColorMap`, `ShininessMap`,
> `SpecularColorMap`), which is why textures appear to "disappear" after
> binding — they are bound, but the broken parent never samples them.
>
> The bind action handles this automatically: when it sees any MI whose
> parent is the legacy Phong shader, it creates `/Game/Materials/M_PBR_Standard`
> (if missing) — a proper PBR master with `BaseColor`, `Normal`, `Roughness`,
> `Metallic`, `AmbientOcclusion`, `Emissive` parameters — re-parents the MI
> to it, and then binds the textures. You can also create the master material
> manually any time via **Tools > UE Pipeline: Create PBR Master Material**.
>
> **Bulk fix.** If you imported a large asset library before this feature
> shipped, right-click on the top-level folder and pick **UE Pipeline: Fix
> All Phong MIs in Folder** — the script walks the folder recursively,
> finds every Phong-shaded MI, and fixes them in one shot.
>
> **Want to avoid the problem entirely?** Re-import with `Import Materials`
> and `Import Textures` UNCHECKED in the FBX dialog, then drag textures
> separately and use the *create new* flow. See `TROUBLESHOOTING.md` for
> the full clean-import recipe.

**B) Coming from the Blender add-on** with `T_<Asset>_<Suffix>` textures:

- Right-click the folder of textures → **UE Pipeline: Bind Textures to MI
  (create new)**. If a Master Material is also highlighted (ctrl-click both),
  it is used as the parent; otherwise `MENU_DEFAULTS['master_material']`.
- A new `MI_<AssetName>` is created in a sibling `Materials/` folder.

Both actions are also available under **Tools > UE Pipeline**.

For scripting / batch jobs, the Python entry points are:
```python
import texture_binder

# Create new MIs from a master material (workflow B)
texture_binder.run(
    textures_folder="/Game/Assets/Chair/Textures",
    master_material="/Game/Materials/M_Standard",
    output_folder="/Game/Assets/Chair/Materials",
)

# Bind to MIs that already exist (workflow A)
mis = unreal.EditorUtilityLibrary.get_selected_assets()
texture_binder.bind_to_existing_mis(mis, "/Game/Assets/Shoes")
```

The output Material Instance lands in a sibling `Materials/` folder next to
the textures folder (e.g. `/Game/Assets/Chair/Textures/` → MI in
`/Game/Assets/Chair/Materials/`).

To change the fallback master material used when nothing is highlighted, edit
`MENU_DEFAULTS` at the top of `texture_binder.py` or call
`texture_binder.set_menu_defaults(master_material="/Game/Path/To/M_Yours")`
from your own `init_unreal.py`.

Tested on UE 5.2 / 5.3 / 5.4.

---

## Usage

1. Select the mesh(es) you want to prepare
2. Open the **UE Pipeline** tab in the N-panel
3. Set the prefix (default `T_`) and pick whether the asset name comes from
   the object or the material
4. Click **Rename Textures for UE**
5. Use the **Export FBX for UE** button to write out an FBX with UE-correct axes

For a first try, enable **Dry Run** — nothing changes, but the console prints
every rename that *would* happen. Toggle it off when you trust the result.

Naming collisions (two different textures resolving to the same name, or a
target name already used by another image in the file) are detected and
reported instead of being silently mangled by Blender's `.001` fallback.

---

## Naming convention

```
T_<AssetName>_<Suffix>
```

| Suffix | Map                       |
| ------ | ------------------------- |
| `BC`   | Base Color / Albedo       |
| `N`    | Normal                    |
| `R`    | Roughness                 |
| `M`    | Metallic                  |
| `AO`   | Ambient Occlusion         |
| `ORM`  | Packed Occlusion/Rough/Met|
| `E`    | Emissive                  |
| `H`    | Height / Displacement     |
| `S`    | Specular                  |
| `O`    | Opacity                   |

Detection is keyword-based, case-insensitive. Examples that resolve correctly:

```
wood_basecolor.png   ->  T_Chair_BC
WOOD_NRM.exr         ->  T_Chair_N
chair_rough_4k.png   ->  T_Chair_R
```

If the type cannot be inferred, the texture is skipped and a warning is logged
(rather than silently producing a bad name).

Detection uses two passes: strong keywords (`basecolor`, `normal`, `roughness`,
…) match anywhere in the name, while terse single-letter codes (`_n`, `_m`,
`_r`, …) only match the **last** token. That avoids false positives like
`stone_natural_4k.png` being mis-classified as a normal map just because the
name contains `_n`.

---

## Master Material requirements

For the UE script to bind correctly, your Master Material should expose
texture parameters with these names. If your master material uses different
names, pass a `param_map=` override at the call site (no need to edit the
script):

```python
texture_binder.run(
    textures_folder="/Game/Assets/Chair/Textures",
    master_material="/Game/Materials/M_Standard",
    output_folder="/Game/Assets/Chair/Materials",
    param_map={"BC": "Albedo", "N": "NormalMap", "R": "Rough"},
)
```

| Parameter name      | Comes from |
| ------------------- | ---------- |
| `BaseColor`         | `BC`       |
| `Normal`            | `N`        |
| `Roughness`         | `R`        |
| `Metallic`          | `M`        |
| `AmbientOcclusion`  | `AO`       |
| `ORM`               | `ORM`      |
| `Emissive`          | `E`        |
| `Height`            | `H`        |
| `Specular`          | `S`        |
| `Opacity`           | `O`        |

Parameters that don't exist on the Master Material are skipped with a warning;
the script does not require all ten to be present.

---

## Tests

Pure helpers (texture detection, name sanitization, asset-name parsing) can be
unit-tested without Blender or Unreal:

```bash
pip install pytest
pytest tests/
```

The test suite stubs out `bpy` and `unreal` at import time so it runs anywhere
Python 3.10+ is installed.

---

## Roadmap

- Bake and pack `AO/R/M` into a single `ORM` texture automatically on the
  Blender side
- Texture resolution sanity check (warn on non-power-of-two)
- One-shot mode: trigger UE binder right after an FBX import via UE's import
  callbacks

---

## Repo layout

```
ue-pipeline-helper/
├── ue_pipeline_helper.py        # Blender add-on (single file, no deps)
├── unreal/
│   ├── texture_binder.py        # UE companion script
│   └── init_unreal.py           # editor startup hook (auto-registers menus)
├── tests/
│   └── test_pure_functions.py   # pytest suite (no Blender/UE needed)
├── docs/                        # screenshots + demo GIF (see TESTING.md)
├── CHANGELOG.md
├── CONTRIBUTING.md
├── TESTING.md
├── TROUBLESHOOTING.md
├── README.md
├── .gitignore
└── LICENSE                      # MIT
```

---

## License

MIT. See `LICENSE`.
