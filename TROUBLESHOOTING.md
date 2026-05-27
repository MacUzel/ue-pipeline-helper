# Troubleshooting Guide

The Blender → FBX → Unreal Engine pipeline has a handful of well-known
failure modes. This guide describes the symptoms, the cause, and the fix.

---

## "Textures still look empty / gray after I bound them"

**Symptom**: You ran *UE Pipeline: Bind Textures to Selected MIs*, the Output
Log shows successful bindings (`BaseColor <- kroko_BaseColor [BC]`), but the
mesh in the viewport is still gray, or the MI editor still shows the default
texture in the parameter slots.

**Cause**: The MI was parented to UE's auto-generated
`FBXLegacyPhongSurfaceMater` (visible at the bottom-right of the Material
Instance editor next to *Parent*). That parent is a Phong shader, not PBR,
and on SM6 it ships with compilation errors (`[SM6] (Node TextureSampleP…)`
warnings). Even when textures get assigned, the broken graph never samples
them, so the viewport stays gray.

**Fix**: The bind command auto-re-parents Phong MIs to a PBR master, but for
older runs (before this feature shipped) you may have MIs still using the
Phong parent. Run the bulk-fix command:

1. In the Content Browser, right-click on the **folder** that contains the
   stuck Material Instances.
2. Pick **UE Pipeline: Fix All Phong MIs in Folder**.
3. The script walks the folder recursively, identifies every MI whose parent
   is `FBXLegacyPhongSurfaceMater`, re-parents them to
   `/Game/Materials/M_PBR_Standard` (creating it if needed), and binds the
   textures from the same folder.

If the editor still shows empty slots after the run, **close and re-open
the Material Instance editor tab** — UE caches the displayed parameter
values until the asset reloads.

---

## "I want to import an FBX cleanly so this never happens"

The cleanest workflow avoids letting UE auto-create the Phong parent at all.

**Blender side:**

1. Use the **Rename Textures for UE** button in the N-panel so textures
   follow the `T_<Asset>_<Suffix>` convention.
2. Save every texture image to disk (`Image > Save` for each — Blender will
   not include in-memory packed images in the FBX).
3. Use **Export FBX for UE** to write the FBX.

**Unreal Engine import dialog (the most important step):**

When you drag the FBX into the Content Browser, the *FBX Import Options*
dialog appears. Set:

| Option                | Value | Why |
| --------------------- | ----- | --- |
| Import Mesh           | ✅ ON  | You want the mesh |
| Import Materials      | ❌ OFF | Stops UE creating the Phong MIs entirely |
| Import Textures       | ❌ OFF | You will drag textures in separately for clean settings |
| Skeletal Mesh         | as needed | OFF for static meshes |
| Combine Meshes        | as needed | ON if you want one static mesh per FBX |
| Reorder Material Slots| ❌ OFF | Keeps slot order deterministic |
| Convert Scene Unit    | ✅ ON  | Maps Blender's metres to UE's centimetres |

Click **Import All**. Only the mesh comes in; no broken Phong materials.

**Then:**

4. Drag the texture files (`.png`, `.exr`, …) directly into the same
   Content Browser folder. UE imports them with the correct sRGB and
   compression defaults this way (no FBX detour).
5. Once, per project: **Tools > UE Pipeline: Create PBR Master Material**.
   This drops a clean `/Game/Materials/M_PBR_Standard`.
6. Right-click the folder that holds the `T_*_<Suffix>` textures and pick
   **UE Pipeline: Bind Textures to MI (create new)**. A new
   `MI_<AssetName>` lands in a sibling `Materials/` folder, ready to drop
   onto your mesh.

---

## "Mesh comes in rotated 90° or scaled wrong"

**Symptom**: After import, the mesh is lying on its side, oversized, or
tiny.

**Cause**: Blender uses Z-up / -Y forward; Unreal uses Z-up / +X forward.
The FBX exporter needs `bake_space_transform=True` plus `axis_forward='-Z'`
and `axis_up='Y'` for UE to read the orientation correctly. The
**Export FBX for UE** button already sets these.

**Fix**: If you exported via a different button (e.g. `File > Export > FBX`)
the wrong axis settings were used. Re-export through the **Export FBX for UE**
button in the N-panel.

For the scale: in Blender keep Scene Units > **Unit Scale = 1.0** (the
default), and on the UE import side leave **Convert Scene Unit = ON**. If
your Blender scene uses a non-default unit scale, things multiply.

---

## "init_unreal.py messages don't appear in the Output Log"

**Symptom**: You don't see `[UE Pipeline] init_unreal.py: menus registered.`
when the editor starts, and the right-click entries are missing.

**Causes** (check in order):

1. **Python Editor Script Plugin is not enabled.** `Edit > Plugins`, search
   for it, tick the box, restart the editor.
2. **The files are not on the Python path.** Both `texture_binder.py` and
   `init_unreal.py` must be in `<Project>/Content/Python/`. Other locations
   work too if you've added them to `Project Settings > Python > Additional
   Paths`, but `Content/Python/` is the default.
3. **You forgot to restart after copying the files.** `init_unreal.py`
   runs once per editor session, at boot.

To verify the files are loaded without restarting, in the Output Log set
the *Cmd* dropdown to **Python** and run:
```python
import texture_binder
texture_binder.register_menus()
```
If you see `[UE Pipeline] Tools menu entries registered.` the script is
fine and the only issue was that startup didn't pick it up.

---

## "I have a hundred MIs to fix, one folder isn't enough"

Use the Python API from the Output Log:

```python
import texture_binder
# Walks every Phong MI under /Game/Assets/ and fixes them all.
texture_binder.fix_all_phong_mis_in_folder("/Game/Assets")
```

The function uses `_is_phong_legacy_parent` (tight matching — it will
NOT touch your hand-authored materials), re-parents each Phong MI to
`/Game/Materials/M_PBR_Standard`, and binds whatever textures live next
to each MI.

---

## "I have a different master material I want to use"

Pass it explicitly:

```python
import texture_binder
texture_binder.set_menu_defaults(pbr_master="/Game/Materials/M_MyOwnMaster")
```

Put this line in your project's own `Content/Python/init_unreal.py`
(create one if it doesn't exist) AFTER `texture_binder.register_menus()`.
All menu entries will use your master from then on.

For per-call control, every entry point also accepts a `pbr_master_path=`
or `master_material=` argument.
