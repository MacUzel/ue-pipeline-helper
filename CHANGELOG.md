# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.1] - 2026-05-27

### Added
- **Bulk Phong-fixer**: new `fix_all_phong_mis_in_folder(folder)` function
  walks a content folder recursively, finds every Material Instance whose
  parent is the legacy `FBXLegacyPhongSurfaceMater`, re-parents them all
  to the PBR master, and binds matching textures from the same folder.
  Reachable via right-click on a folder → **UE Pipeline: Fix All Phong MIs
  in Folder** (and the same entry under the Tools menu).
- **`TROUBLESHOOTING.md`** with the full Blender → FBX → UE recipe,
  including the recommended UE FBX import dialog settings (Import
  Materials/Textures UNCHECKED) to avoid the Phong issue entirely.

### Fixed
- **MI overrides sometimes wiped after re-parent**: bind-to-existing now
  saves the MI immediately after re-parenting so UE commits the new parent
  before parameter overrides are written. Previously, when an MI's parent
  was switched in the same tick that we wrote a texture parameter, UE
  would occasionally discard the override because it still believed the
  parent had no such parameter.
- **Editor preview not refreshing** after binding: each MI is now also
  passed through `MaterialEditingLibrary.update_material_instance()` so
  the MI editor reflects the new parameter values without a manual reload.
- **Phong detection false-positives**: tightened `_is_phong_legacy_parent`
  to require either the exact `FBXLegacyPhongSurfaceMater` name fragment or
  the literal engine default-material path. User-authored materials with
  names like `M_DefaultMaterial_Stone` are no longer mis-classified as
  legacy Phong and will not be silently re-parented.

### Added
- 33 new pytest cases for the UE-side pure helpers
  (`detect_texture_type_loose`, `_split_param_name`, `_score_param_match`,
  `_best_matching_suffix`). Total test count is now 89, all passing
  without Blender or Unreal installed.

### Added
- **PBR Master Material auto-creator**: new `create_pbr_master_material()`
  function builds `/Game/Materials/M_PBR_Standard` (path configurable) with
  BaseColor, Normal, Roughness, Metallic, AmbientOcclusion, and Emissive
  texture parameters wired into the corresponding material outputs.
  Reachable via **Tools > UE Pipeline: Create PBR Master Material**.
- **Phong auto-reparent**: the bind-to-existing flow detects MIs parented to
  UE's legacy `FBXLegacyPhongSurfaceMater` (the broken shader UE generates
  for FBX-embedded materials) and automatically re-parents them to the PBR
  master before binding. Fixes the "I bound the texture but it doesn't
  render" failure mode.
- **camelCase-aware parameter matching**: parameter names like
  `DiffuseColorMap`, `ShininessMap`, `SpecularColorMap` are now tokenized
  on camelCase / PascalCase boundaries before matching. Single-letter
  keywords (`m`, `n`, `r`, `s`) were removed from the matcher because they
  produced false positives against tokens like `shininessmap`.
- **Scoring-based parameter matching**: when two suffixes could match the
  same parameter (e.g. `SpecularColorMap` could match S via "specular" or
  BC via "color"), the longer keyword wins, so the more specific match is
  preferred.

### Added
- **"Bind to existing MIs" workflow** for assets that already ship with
  Material Instances (FAB / Quixel / purchased packs). Select one or more
  MIs in the Content Browser, right-click → **UE Pipeline: Bind Textures
  to Selected MIs**. The script:
  - Detects every texture in the same folder by keyword (no `T_*_<Suffix>`
    convention required — names like `kroko_blau_schwarz0815_BaseColor`
    are picked up automatically).
  - For each selected MI, queries the parent material's texture parameter
    list and matches each parameter to a detected texture by name
    similarity / keyword.
  - Reports every binding written and warns when a parameter could not be
    matched.
- New Python entry point: `texture_binder.bind_to_existing_mis(mis, folder)`.
- New helper `texture_binder.detect_texture_type_loose(name)` exposed for
  use from other scripts.
- Tools and Content Browser menus now expose BOTH flows:
  - "Bind Textures to MI (create new)" — the original create-new flow.
  - "Bind Textures to Selected MIs" — the new bind-existing flow.

- **One-click "no Python typing" workflow on the UE side**:
  - New `unreal/init_unreal.py` auto-registers every menu entry when the
    editor starts. The user just drops it next to `texture_binder.py` once.
  - New right-click entry on Content Browser folders:
    **UE Pipeline: Bind Textures to MI**.
  - New `register_menus()` umbrella that wires up both the Tools menu and
    the Content Browser folder context menu. The old `register_menu()`
    still works as an alias.
  - The menu entries pick the texture folder from the current selection and
    use a highlighted Material as the master if one is selected; otherwise
    they fall back to `MENU_DEFAULTS`. Output MI lands in a sibling
    `Materials/` folder.
- Token-based texture detection: terse single-letter codes (`_n`, `_m`, `_r`,
  …) now only match the last token of the name, eliminating false positives
  like `stone_natural_4k.png` being classified as a normal map.
- Naming-collision detection on the Blender side. When two textures resolve
  to the same target name (or the target name is already held by another
  image), the rename is skipped and a warning is reported instead of being
  silently mangled by Blender's `.001` fallback.
- File-extension stripping before tokenization so names like `wood_n.png`
  classify correctly without the extension leaking into detection.
- `param_map` runtime argument on `texture_binder.run()` — override the
  suffix → master-material-parameter mapping per call without editing the
  script.
- `MENU_DEFAULTS` dict and `set_menu_defaults()` helper so the menu entry
  registered by `register_menu()` can be retargeted to a project's actual
  paths instead of the hard-coded chair example.
- Compatibility shim that prefers `unreal.EditorAssetSubsystem` on UE 5.1+
  while falling back to the legacy `EditorAssetLibrary` API.
- `tests/test_pure_functions.py` — pytest suite covering `detect_texture_type`,
  `sanitize_name`, and `parse_texture_name`. Runs without Blender or UE.
- `.gitignore`, `CHANGELOG.md`, and `CONTRIBUTING.md`.

### Changed
- `parse_texture_name` is now case-insensitive for the suffix portion. The
  matched suffix is uppercased before lookup, so `T_Chair_bc` resolves to
  the same suffix as `T_Chair_BC`.
- Pattern detection order in the Blender add-on reorganised so more specific
  entries (ORM, AO) match before generic ones (BC's `color`, M's `_m`).
- All Turkish comments and log strings in `unreal/texture_binder.py`
  translated to English to match the rest of the project.
- `TESTING.md` translated from Turkish to English.
- README now references the actual English button labels ("Rename Textures
  for UE", "Export FBX for UE") instead of the obsolete Turkish placeholders.

### Fixed
- README/code mismatch: usage section referenced Turkish button labels that
  do not exist in the source.
- `register_menu` no longer hard-codes example paths inside the menu
  command string; it now reads from `MENU_DEFAULTS`.

## [1.0.0] - 2026-05-14

### Added
- Initial release: Blender add-on for one-click texture renaming to the
  Unreal Engine `T_<AssetName>_<Suffix>` convention.
- Unreal Engine companion script that scans a content folder, fixes per-map
  texture settings (sRGB, compression, LOD group), creates Material
  Instances from a Master Material, and binds textures to the matching
  parameters.
- README, TESTING guide, MIT license.
