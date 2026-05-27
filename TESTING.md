# Testing & Screenshot Guide

This walkthrough captures the screenshots and a short GIF that prove the
pipeline works end to end — exactly the kind of "10-second sell" material a
README needs at the top. The end result is 5–6 screenshots plus one GIF.

---

## 0. Prep (~15 minutes)

### Test asset
You don't need a fancy model — this is showing a workflow, not art.

- In Blender: `Add > Mesh > Cube`, add some bevel, rename it **Chair**.
  (If you already have a real chair model, use it — looks better in screenshots.)
- With the mesh selected, create a new material called **M_Chair**.

### Free PBR texture sources
One set is enough; both sites are CC0 and free:

- **Poly Haven** — https://polyhaven.com/textures
- **ambientCG** — https://ambientcg.com

Grab something like "Wood Planks" or "Painted Metal". Make sure the set
includes at least Base Color, Normal, and Roughness.

In Blender's Shader Editor, wire the maps into the Principled BSDF (Color
→ Base Color, Roughness → Roughness, Normal → Normal Map node → Normal).
**Leave the file names deliberately messy:** `wood_albedo.png`,
`WoodPlanks_nrm.exr`, `wood_ROUGH_4k.jpg`. The whole point of the demo is
showing that the tool cleans them up.

### Master Material (UE side)
- In Unreal, create a new material at `/Game/Materials/M_Standard`.
- Add three Texture Parameters: **BaseColor**, **Normal**, **Roughness**.
  (Each parameter's "Parameter Name" must match exactly; the default texture
  value doesn't matter.)
- Wire them up: BaseColor → Base Color, Normal → Normal, Roughness → Roughness.
- Save.

---

## 1. Walkthrough: Blender side (~5 minutes)

Take a screenshot at each step — the order doubles as your "before / after"
sequence for the README.

1. Open Blender and load your test scene.
2. `Edit > Preferences > Add-ons > Install...` → pick `ue_pipeline_helper.py`.
3. Enable the **UE Pipeline Helper** checkbox.
4. **Press N** in the 3D Viewport → find the **UE Pipeline** tab on the right.
5. Select the Chair.
6. In the UE Pipeline panel:
   - Prefix: `T_`
   - Asset Name: **Material Name**
   - Scope: **Selected Objects**
   - **Tick Dry Run first.**
7. Click **Rename Textures for UE**.
8. Open the system console (`Window > Toggle System Console` on Windows) —
   you should see lines like `[DRY RUN] wood_albedo.png → T_M_Chair_BC`.
9. Untick Dry Run and click the button again — this time it actually renames.
10. In the Outliner, expand **Blender File > Images** to see the new names.
11. Use **Export FBX for UE** to write `Chair.fbx` to disk.

**Screenshots you should have at this point:**

| # | Screenshot                                                | Why |
| - | --------------------------------------------------------- | --- |
| 1 | N-panel open, UE Pipeline tab visible                     | Proves the UI exists |
| 2 | Outliner with the old messy texture names                 | "Before" |
| 3 | Console output of the dry run                             | Shows the work is visible / auditable |
| 4 | Outliner with the clean `T_M_Chair_*` names               | "After" |

---

## 2. Walkthrough: Unreal Engine side (~10 minutes)

1. Open a new or existing UE project.
2. `Edit > Plugins` → enable **Python Editor Script Plugin**, then restart
   the editor.
3. Copy **both** `texture_binder.py` and `init_unreal.py` into
   `<Project>/Content/Python/`. Restart the editor once more — at boot you
   should see a log line like
   `[UE Pipeline] init_unreal.py: menus registered.`
4. In the Content Browser, create the folder `/Game/Assets/Chair/Textures/`.
5. Drag the FBX you exported from Blender onto the folder one level above —
   the textures land in `Textures/`, the mesh as `Chair`.
6. Confirm the Master Material exists at `/Game/Materials/M_Standard`
   (created during prep).
7. In the Content Browser, **ctrl-click** the `Textures` folder AND the
   `M_Standard` material so both are highlighted.
8. **Right-click** the `Textures` folder → **UE Pipeline: Bind Textures
   to MI**. Watch the Output Log stream by.
9. Content Browser → `/Game/Assets/Chair/Materials/` → double-click
   **MI_Chair** and confirm the parameter slots are populated.
10. Drag a static mesh into the level, drop **MI_Chair** onto Material
    Slot 0, and verify the viewport renders correctly.

> Prefer the old Python flow? It still works — set the **Output Log > Cmd**
> dropdown to **Python** and paste:
> ```python
> import texture_binder
> texture_binder.run(
>     textures_folder="/Game/Assets/Chair/Textures",
>     master_material="/Game/Materials/M_Standard",
>     output_folder="/Game/Assets/Chair/Materials",
> )
> ```

**Screenshots you should have at this point:**

| # | Screenshot                                                  | Why |
| - | ----------------------------------------------------------- | --- |
| 5 | Output Log showing the Python command running               | Automation is observable |
| 6 | Content Browser with MI_Chair and the Textures folder       | Structure |
| 7 | MI_Chair editor window with parameter slots filled          | Proves the "binding" claim |
| 8 | Viewport showing the textured Chair                         | Final result |

---

## 3. GIF: the "hero" image (~10 minutes)

A single GIF at the top of the README dramatically boosts star-rate.
Aim for **8–12 seconds**, split in half:

- First half (Blender): click the button in the N-panel → watch the
  Outliner names change.
- Second half (UE): run the Python command → MI_Chair appears in the
  Content Browser → its parameter slots populate.

Free recording tools:
- **ScreenToGif** (Windows) — https://www.screentogif.com
- **Peek** (Linux) — https://github.com/phw/peek
- **Kap** (macOS) — https://getkap.co

Tips: 12–15 FPS is plenty, set the capture window to 1280×720, double-check
the cursor is visible before exporting, and keep the file **under 5 MB**
(GitHub READMEs that load slowly lose viewers fast).

---

## 4. Drop the assets into the README

Add this near the top of `README.md`, just under the title:

```markdown
![demo](docs/demo.gif)
```

Then add a **Screenshots** section between `Features` and `Installation`:

```markdown
## Screenshots

| Blender side | Unreal side |
| ------------ | ----------- |
| ![n-panel](docs/blender_panel.png) | ![mi](docs/ue_mi.png) |
| ![before-after](docs/rename_before_after.png) | ![viewport](docs/ue_viewport.png) |
```

Collect all images under `docs/`. Compress PNGs with TinyPNG
(https://tinypng.com) so the repo doesn't bloat.

---

## 5. Finishing the repo

1. Create the `docs/` folder and drop the GIF + PNGs in.
2. `git init && git add . && git commit -m "Initial release"`
3. Create a new GitHub repo: **ue-pipeline-helper**.
4. Push.
5. Set the repo description to:
   > "Blender add-on + Unreal Engine Python script that automates texture
   > naming and material instance binding. Cuts manual prep by ~80%."
6. Topics: `blender`, `blender-addon`, `unreal-engine`, `python`, `pipeline`,
   `gamedev`, `technical-art`, `automation`.

---

## Quick checklist

- [ ] Blender add-on installed, N-panel visible
- [ ] Test asset (Chair) ready, textures intentionally mis-named
- [ ] Dry run output visible in the console
- [ ] Real rename run, names match `T_M_Chair_*`
- [ ] FBX export succeeded
- [ ] UE import is clean, textures landed in the right folder
- [ ] Master Material parameter names match (`BaseColor`, `Normal`, `Roughness`)
- [ ] Python script ran, MI_Chair created
- [ ] MI_Chair opens with populated parameter slots
- [ ] Viewport shows the textured chair
- [ ] 8 screenshots + 1 GIF captured
- [ ] README updated with the visuals
- [ ] Repo pushed to GitHub
