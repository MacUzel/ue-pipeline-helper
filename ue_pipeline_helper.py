# SPDX-License-Identifier: MIT
# UE Pipeline Helper - Blender Add-on

bl_info = {
    "name": "UE Pipeline Helper",
    "author": "Orhun",
    "version": (1, 0, 1),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar (N) > UE Pipeline",
    "description": "Texture naming and prep tools for the Blender -> Unreal Engine pipeline",
    "warning": "",
    "doc_url": "https://github.com/orhun/ue-pipeline-helper",
    "category": "Pipeline",
}

import bpy
import re
import os
import shutil
from bpy.types import Panel, Operator, PropertyGroup
from bpy.props import StringProperty, BoolProperty, EnumProperty, PointerProperty

TEXTURE_PATTERNS = [
    ("ORM", ["orm", "rma", "mra", "occlusionroughnessmetallic"], ["orm", "rma", "mra"]),
    ("AO",  ["ao", "ambientocclusion", "occlusion"],             ["ao"]),
    ("BC",  ["basecolor", "albedo", "diffuse", "color", "col"],  ["bc", "col", "color", "diff", "d"]),
    ("N",   ["normal", "nrm", "norm", "nor"],                    ["n", "nrm", "norm", "nor"]),
    ("R",   ["roughness", "rough", "rgh"],                       ["r", "rgh", "rough"]),
    ("M",   ["metallic", "metalness", "metal"],                  ["m", "met"]),
    ("E",   ["emissive", "emission", "emit"],                    ["e", "emi", "emit"]),
    ("H",   ["height", "displacement", "displace", "disp"],      ["h", "disp"]),
    ("S",   ["specular", "spec"],                                ["s", "spec"]),
    ("O",   ["opacity", "alpha"],                                ["o", "op", "alpha"]),
]

_IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|tga|exr|tif?f?|bmp|hdr|webp|psd|dds)$", re.IGNORECASE)
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


def detect_texture_type(name):
    if not name:
        return None
    lower = name.lower()
    base = _IMAGE_EXT_RE.sub("", lower)
    tokens = [t for t in _TOKEN_SPLIT_RE.split(base) if t]
    token_set = set(tokens)
    for suffix, strong, _weak in TEXTURE_PATTERNS:
        for kw in strong:
            if kw in token_set:
                return suffix
    if tokens:
        last = tokens[-1]
        for suffix, _strong, weak in TEXTURE_PATTERNS:
            if last in weak:
                return suffix
    return None


def sanitize_name(name):
    name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name).strip("_")
    return name


class UEP_Properties(PropertyGroup):
    prefix: StringProperty(name="Prefix", description="Texture name prefix (UE standard: T_)", default="T_")
    asset_basis: EnumProperty(
        name="Asset Name",
        description="What to use as the asset name part of the texture name",
        items=[
            ('OBJECT',   "Object Name",   "Texture name is derived from the object name"),
            ('MATERIAL', "Material Name", "Texture name is derived from the material name"),
        ],
        default='MATERIAL',
    )
    scope: EnumProperty(
        name="Scope",
        description="Which objects to process",
        items=[
            ('SELECTED', "Selected Objects", "Only selected meshes are processed"),
            ('SCENE',    "Entire Scene",     "All meshes in the scene are processed"),
        ],
        default='SELECTED',
    )
    rename_datablock: BoolProperty(name="Also rename image datablock", description="Update the name in bpy.data.images, not only the node", default=True)
    dry_run: BoolProperty(name="Dry Run (Preview Only)", description="When enabled, nothing is changed; only what would change is printed", default=False)


def collect_target_objects(context, scope):
    if scope == 'SELECTED':
        return [o for o in context.selected_objects if o.type == 'MESH']
    return [o for o in context.scene.objects if o.type == 'MESH']


class UEP_OT_RenameTextures(Operator):
    """Rename textures on the target meshes to the UE standard format"""
    bl_idname = "ue_pipeline.rename_textures"
    bl_label = "Rename Textures for UE"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.uep_props
        targets = collect_target_objects(context, props.scope)
        if not targets:
            self.report({'WARNING'}, "No mesh objects to process.")
            return {'CANCELLED'}

        renamed = skipped = unknown = collisions = 0
        seen_images = set()
        planned_names = {}

        for obj in targets:
            if not obj.material_slots:
                continue
            for slot in obj.material_slots:
                mat = slot.material
                if not mat or not mat.use_nodes or mat.node_tree is None:
                    continue
                asset = sanitize_name(obj.name if props.asset_basis == 'OBJECT' else mat.name)
                for node in mat.node_tree.nodes:
                    if node.type != 'TEX_IMAGE':
                        continue
                    if node.image is None:
                        skipped += 1
                        continue
                    image = node.image
                    if image.name in seen_images:
                        continue
                    seen_images.add(image.name)

                    suffix = detect_texture_type(image.name) or detect_texture_type(node.label or node.name)
                    if suffix is None:
                        unknown += 1
                        self.report({'WARNING'}, "Unknown type: " + image.name)
                        continue

                    new_name = props.prefix + asset + "_" + suffix
                    old_name = image.name
                    if old_name == new_name:
                        continue

                    if new_name in planned_names and planned_names[new_name] is not image:
                        collisions += 1
                        continue
                    existing = bpy.data.images.get(new_name)
                    if existing is not None and existing is not image:
                        collisions += 1
                        continue

                    planned_names[new_name] = image
                    if props.dry_run:
                        print("[DRY RUN] " + old_name + " -> " + new_name)
                    else:
                        if props.rename_datablock:
                            image.name = new_name
                        node.label = new_name
                        print("[UE Pipeline] " + old_name + " -> " + new_name)
                    renamed += 1

        if props.dry_run:
            self.report({'INFO'}, "[DRY RUN] " + str(renamed) + " would rename, " + str(unknown) + " unknown, " + str(skipped) + " empty, " + str(collisions) + " collisions.")
        else:
            self.report({'INFO'}, str(renamed) + " textures renamed. Unknown: " + str(unknown) + ", Empty: " + str(skipped) + ", Collisions: " + str(collisions) + ".")
        return {'FINISHED'}



class UEP_OT_ExportFBX(Operator):
    """Export selected objects to FBX with UE-friendly settings and save all textures as PNG"""
    bl_idname = "ue_pipeline.export_fbx"
    bl_label = "Export FBX for UE"
    bl_options = {'REGISTER'}

    filepath: StringProperty(name="File Path", subtype='FILE_PATH')

    def invoke(self, context, event):
        if not [o for o in context.selected_objects if o.type == 'MESH']:
            self.report({'ERROR'}, "Select at least one mesh to export.")
            return {'CANCELLED'}
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        raw_path = self.filepath
        if not raw_path.lower().endswith(".fbx"):
            raw_path += ".fbx"

        # Create a named subfolder next to the chosen path: <name>/<name>.fbx
        fbx_name = os.path.splitext(os.path.basename(raw_path))[0]
        asset_dir = os.path.join(os.path.dirname(raw_path), fbx_name)
        os.makedirs(asset_dir, exist_ok=True)
        path = os.path.join(asset_dir, fbx_name + ".fbx")

        try:
            bpy.ops.export_scene.fbx(
                filepath=path,
                use_selection=True,
                apply_unit_scale=True,
                apply_scale_options='FBX_SCALE_NONE',
                global_scale=1.0,
                axis_forward='-Z',
                axis_up='Y',
                bake_space_transform=True,
                object_types={'MESH', 'ARMATURE', 'EMPTY'},
                use_mesh_modifiers=True,
                mesh_smooth_type='FACE',
                add_leaf_bones=False,
                primary_bone_axis='Y',
                secondary_bone_axis='X',
                bake_anim=False,
            )
        except Exception as e:
            self.report({'ERROR'}, "FBX export failed: " + str(e))
            return {'CANCELLED'}

        # Export all textures as PNG (handles both packed images and files on disk)
        tex_dir = os.path.join(os.path.dirname(path), "Textures")
        os.makedirs(tex_dir, exist_ok=True)

        copied = skipped = 0
        errors = []
        targets = [o for o in context.selected_objects if o.type == 'MESH']
        seen = set()

        scene = context.scene
        orig_format     = scene.render.image_settings.file_format
        orig_color_mode = scene.render.image_settings.color_mode
        orig_depth      = scene.render.image_settings.color_depth

        for obj in targets:
            for slot in obj.material_slots:
                mat = slot.material
                if not mat or not mat.use_nodes or mat.node_tree is None:
                    continue
                for node in mat.node_tree.nodes:
                    if node.type != 'TEX_IMAGE' or node.image is None:
                        continue
                    img = node.image
                    if img.name in seen:
                        continue
                    seen.add(img.name)

                    raw_fp = bpy.path.abspath(img.filepath) if img.filepath else ""
                    if raw_fp:
                        base = os.path.splitext(os.path.basename(raw_fp))[0]
                    else:
                        base = re.sub(r"[^A-Za-z0-9_]", "_", img.name.rsplit(".", 1)[0])
                    dst = os.path.join(tex_dir, base + ".png")

                    # Prefer the file on disk if it exists and is not packed
                    if raw_fp and os.path.isfile(raw_fp) and not img.packed_file:
                        try:
                            shutil.copy2(raw_fp, dst)
                            copied += 1
                            continue
                        except Exception:
                            pass

                    # Packed or missing on disk — export via save_render
                    try:
                        scene.render.image_settings.file_format = 'PNG'
                        scene.render.image_settings.color_mode  = 'RGBA' if img.channels == 4 else 'RGB'
                        scene.render.image_settings.color_depth = '8'
                        img.save_render(dst, scene=scene)
                        copied += 1
                    except Exception as exc:
                        skipped += 1
                        errors.append(img.name + ": " + str(exc))

        scene.render.image_settings.file_format  = orig_format
        scene.render.image_settings.color_mode   = orig_color_mode
        scene.render.image_settings.color_depth  = orig_depth

        for e in errors:
            self.report({'WARNING'}, "[UE Pipeline] Texture failed: " + e)

        self.report({'INFO'}, "FBX: " + path + " | Textures: " + str(copied) + " exported, " + str(skipped) + " failed -> " + tex_dir)
        return {'FINISHED'}


class UEP_PT_MainPanel(Panel):
    bl_label = "UE Pipeline Helper"
    bl_idname = "UEP_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "UE Pipeline"

    def draw(self, context):
        layout = self.layout
        props = context.scene.uep_props

        box = layout.box()
        box.label(text="Naming Settings", icon='SETTINGS')
        box.prop(props, "prefix")
        box.prop(props, "asset_basis")
        box.prop(props, "scope")
        box.prop(props, "rename_datablock")
        box.prop(props, "dry_run")

        layout.separator()
        col = layout.column(align=True)
        col.scale_y = 1.4
        op_icon = 'HIDE_OFF' if props.dry_run else 'FILE_REFRESH'
        col.operator(UEP_OT_RenameTextures.bl_idname, text="Rename Textures for UE", icon=op_icon)

        layout.separator()
        layout.label(text="Export", icon='EXPORT')
        layout.operator(UEP_OT_ExportFBX.bl_idname, icon='EXPORT')

        layout.separator()
        help_box = layout.box()
        help_box.label(text="Output format:", icon='INFO')
        help_box.label(text="  T_<AssetName>_<Suffix>")
        help_box.label(text="  e.g. T_Chair_BC, T_Chair_N")


classes = (
    UEP_Properties,
    UEP_OT_RenameTextures,
    UEP_OT_ExportFBX,
    UEP_PT_MainPanel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.uep_props = PointerProperty(type=UEP_Properties)


def unregister():
    del bpy.types.Scene.uep_props
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
