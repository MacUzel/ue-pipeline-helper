# SPDX-License-Identifier: MIT
# UE Pipeline Helper - Unreal Engine companion script
#
# Three workflows:
#
# A) "Bind to existing MIs"  (best for assets imported from FAB / Quixel /
#    purchased packs where Material Instances already exist):
#       Select the MIs in the Content Browser, right-click, pick:
#           UE Pipeline: Bind Textures to Selected MIs
#       The script:
#         - detects every texture in the same folder by keyword (BaseColor,
#           Normal, Roughness, Metallic, ...)
#         - if any selected MI is parented to UE's legacy FBX Phong material
#           (FBXLegacyPhongSurfaceMater), automatically re-parents it to a
#           proper PBR master material (creating one at
#           /Game/Materials/M_PBR_Standard if it doesn't exist)
#         - matches each texture to the right parameter by camelCase-aware
#           name tokenization (DiffuseColorMap, ShininessMap, etc. handled).
#
# B) "Create new MIs from a Master Material"  (Blender -> UE workflow):
#       Right-click on a folder of T_<Asset>_<Suffix> textures, pick:
#           UE Pipeline: Bind Textures to MI (create new)
#
# C) "Create a PBR Master Material":
#       Tools > UE Pipeline: Create PBR Master Material
#       Creates /Game/Materials/M_PBR_Standard with BaseColor, Normal,
#       Roughness, Metallic, AO, Emissive parameters wired into the proper
#       material outputs.
#
# Version: 1.0.1
# Tested on: Unreal Engine 5.2 / 5.3 / 5.4

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

import unreal  # type: ignore


# =============================================================================
# Configuration
# =============================================================================
DEFAULT_SUFFIX_TO_PARAM: Dict[str, str] = {
    "BC":  "BaseColor",
    "N":   "Normal",
    "R":   "Roughness",
    "M":   "Metallic",
    "AO":  "AmbientOcclusion",
    "ORM": "ORM",
    "E":   "Emissive",
    "H":   "Height",
    "S":   "Specular",
    "O":   "Opacity",
}

PARAM_NAME_KEYWORDS: Dict[str, List[str]] = {
    "BaseColor":        ["basecolor", "base", "albedo", "diffuse", "color", "col", "bc"],
    "Normal":           ["normal", "normalmap", "nrm", "norm", "nor"],
    "Roughness":        ["roughness", "rough", "rgh", "shininess", "smoothness"],
    "Metallic":         ["metallic", "metalness", "metal", "met"],
    "AmbientOcclusion": ["ao", "ambientocclusion", "ambient", "occlusion"],
    "ORM":              ["orm", "rma", "mra"],
    "Emissive":         ["emissive", "emission", "emit"],
    "Height":           ["height", "displacement", "displace", "disp"],
    "Specular":         ["specular", "spec"],
    "Opacity":          ["opacity", "alpha"],
}

SRGB_SUFFIXES = {"BC", "E"}

COMPRESSION_BY_SUFFIX = {
    "N":   unreal.TextureCompressionSettings.TC_NORMALMAP,
    "R":   unreal.TextureCompressionSettings.TC_MASKS,
    "M":   unreal.TextureCompressionSettings.TC_MASKS,
    "AO":  unreal.TextureCompressionSettings.TC_MASKS,
    "ORM": unreal.TextureCompressionSettings.TC_MASKS,
    "H":   unreal.TextureCompressionSettings.TC_GRAYSCALE,
    "O":   unreal.TextureCompressionSettings.TC_GRAYSCALE,
}

LOD_GROUP_NORMAL = unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP
MI_PREFIX = "MI_"
NAME_RE = re.compile(r"^T_(?P<asset>.+)_(?P<suffix>[A-Za-z]+)$")

_IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|tga|exr|tif?f?|bmp|hdr|webp|psd|dds)$", re.IGNORECASE)
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")

_LOOSE_PATTERNS: List[Tuple[str, List[str], List[str]]] = [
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

DEFAULT_PBR_MASTER_PATH = "/Game/Materials/M_PBR_Standard"

# TIGHT detection - false positives surprise users.
PHONG_LEGACY_NAME_FRAGMENTS = (
    "FBXLegacyPhongSurfaceMater",
)
PHONG_LEGACY_EXACT_PATHS = (
    "/Engine/EngineMaterials/DefaultMaterial",
    "/Engine/EngineMaterials/WorldGridMaterial",
)


def _get_asset_lib():
    get_subsystem = getattr(unreal, "get_editor_subsystem", None)
    if get_subsystem is not None:
        try:
            sub = get_subsystem(unreal.EditorAssetSubsystem)
            if sub is not None:
                return sub
        except Exception:
            pass
    return unreal.EditorAssetLibrary


@dataclass
class TextureRef:
    asset_path: str
    asset_name: str
    suffix: str
    texture: "unreal.Texture2D"


def _log(msg): unreal.log(f"[UE Pipeline] {msg}")
def _warn(msg): unreal.log_warning(f"[UE Pipeline] {msg}")
def _err(msg): unreal.log_error(f"[UE Pipeline] {msg}")


# =============================================================================
# Loose detector (works on arbitrary names)
# =============================================================================
def detect_texture_type_loose(name: str) -> Optional[str]:
    if not name:
        return None
    lower = name.lower()
    base = _IMAGE_EXT_RE.sub("", lower)
    tokens = [t for t in _TOKEN_SPLIT_RE.split(base) if t]
    token_set = set(tokens)
    for suffix, strong, _w in _LOOSE_PATTERNS:
        for kw in strong:
            if kw in token_set:
                return suffix
    if tokens:
        last = tokens[-1]
        for suffix, _s, weak in _LOOSE_PATTERNS:
            if last in weak:
                return suffix
    return None


# =============================================================================
# Parameter-name tokenizer (camelCase + snake_case aware)
# =============================================================================
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_NON_ALNUM = re.compile(r"[^a-zA-Z0-9]+")
_PARAM_NOISE_TOKENS = {"map", "tex", "texture", "param", "value", "sampler"}


def _split_param_name(name: str) -> List[str]:
    """camelCase/snake_case tokenizer, drops noise tokens like 'Map'."""
    if not name:
        return []
    parts = _NON_ALNUM.split(name)
    out: List[str] = []
    for part in parts:
        if not part:
            continue
        for tok in _CAMEL_BOUNDARY.split(part):
            tl = tok.lower()
            if tl and tl not in _PARAM_NOISE_TOKENS:
                out.append(tl)
    return out


def _score_param_match(param_name: str, texture_suffix: str) -> int:
    """Length of the longest keyword that matches a token. 0 = no match."""
    tokens = set(_split_param_name(param_name))
    if not tokens:
        return 0
    best = 0
    for canonical_name, keywords in PARAM_NAME_KEYWORDS.items():
        if detect_texture_type_loose(canonical_name) != texture_suffix:
            continue
        for kw in keywords:
            if len(kw) >= 2 and kw in tokens:
                if len(kw) > best:
                    best = len(kw)
    return best


def _best_matching_suffix(param_name: str, available: Iterable[str]) -> Optional[str]:
    best_score = 0
    best: Optional[str] = None
    for s in available:
        score = _score_param_match(param_name, s)
        if score > best_score:
            best_score = score
            best = s
    return best


# =============================================================================
# Strict parser + finders
# =============================================================================
def parse_texture_name(asset_name: str, param_map: Optional[Dict[str, str]] = None) -> Optional[Tuple[str, str]]:
    m = NAME_RE.match(asset_name)
    if not m:
        return None
    suffix = m.group("suffix").upper()
    valid = param_map if param_map is not None else DEFAULT_SUFFIX_TO_PARAM
    if suffix not in valid:
        return None
    return m.group("asset"), suffix


def find_textures(folder: str, param_map: Optional[Dict[str, str]] = None) -> List[TextureRef]:
    refs: List[TextureRef] = []
    al = _get_asset_lib()
    for path in al.list_assets(folder, recursive=True, include_folder=False):
        short = path.split(".")[-1]
        parsed = parse_texture_name(short, param_map=param_map)
        if parsed is None:
            continue
        loaded = al.load_asset(path)
        if not isinstance(loaded, unreal.Texture2D):
            continue
        an, sfx = parsed
        refs.append(TextureRef(asset_path=path, asset_name=an, suffix=sfx, texture=loaded))
    return refs


def find_textures_loose(folder: str) -> List[Tuple[str, "unreal.Texture2D"]]:
    out = []
    al = _get_asset_lib()
    for path in al.list_assets(folder, recursive=True, include_folder=False):
        short = path.split(".")[-1]
        sfx = detect_texture_type_loose(short)
        if sfx is None:
            continue
        loaded = al.load_asset(path)
        if isinstance(loaded, unreal.Texture2D):
            out.append((sfx, loaded))
    return out


def configure_texture_settings(ref: TextureRef) -> None:
    tex = ref.texture
    al = _get_asset_lib()
    changed = False
    desired_srgb = ref.suffix in SRGB_SUFFIXES
    if tex.srgb != desired_srgb:
        tex.set_editor_property("srgb", desired_srgb)
        changed = True
    desired_compression = COMPRESSION_BY_SUFFIX.get(ref.suffix)
    if desired_compression is not None and tex.compression_settings != desired_compression:
        tex.set_editor_property("compression_settings", desired_compression)
        changed = True
    if ref.suffix == "N" and tex.lod_group != LOD_GROUP_NORMAL:
        tex.set_editor_property("lod_group", LOD_GROUP_NORMAL)
        changed = True
    if changed:
        al.save_loaded_asset(tex)
        _log(f"  Texture settings updated: {ref.texture.get_name()}")


# =============================================================================
# PBR master + Phong detection
# =============================================================================
def create_pbr_master_material(asset_path: str = DEFAULT_PBR_MASTER_PATH) -> Optional["unreal.Material"]:
    """Create a basic PBR master material at `asset_path`."""
    al = _get_asset_lib()
    if al.does_asset_exist(asset_path):
        existing = al.load_asset(asset_path)
        if isinstance(existing, unreal.Material):
            _log(f"PBR master material already exists at {asset_path}")
            return existing
        _err(f"'{asset_path}' exists but is not a Material.")
        return None

    folder, name = asset_path.rsplit("/", 1)
    if not al.does_directory_exist(folder):
        al.make_directory(folder)

    factory = unreal.MaterialFactoryNew()
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = asset_tools.create_asset(name, folder, unreal.Material, factory)
    if mat is None:
        _err(f"Failed to create master material at {asset_path}")
        return None

    mel = unreal.MaterialEditingLibrary
    TexSample = unreal.MaterialExpressionTextureSampleParameter2D
    SamplerType = unreal.MaterialSamplerType
    MP = unreal.MaterialProperty

    def add_param(pname, prop, pin, y, sampler=None):
        node = mel.create_material_expression(mat, TexSample, -400, y)
        node.set_editor_property("parameter_name", pname)
        if sampler is not None:
            try:
                node.set_editor_property("sampler_type", sampler)
            except Exception:
                pass
        mel.connect_material_property(node, pin, prop)
        return node

    add_param("BaseColor",        MP.MP_BASE_COLOR,        "RGB", -600, SamplerType.SAMPLERTYPE_COLOR)
    add_param("Normal",           MP.MP_NORMAL,            "RGB", -300, SamplerType.SAMPLERTYPE_NORMAL)
    add_param("Roughness",        MP.MP_ROUGHNESS,         "R",      0, SamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    add_param("Metallic",         MP.MP_METALLIC,          "R",    300, SamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    add_param("AmbientOcclusion", MP.MP_AMBIENT_OCCLUSION, "R",    600, SamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    add_param("Emissive",         MP.MP_EMISSIVE_COLOR,    "RGB",  900, SamplerType.SAMPLERTYPE_COLOR)

    mel.recompile_material(mat)
    al.save_loaded_asset(mat)
    _log(f"PBR master material created: {asset_path}")
    return mat


def _is_phong_legacy_parent(parent: "unreal.MaterialInterface") -> bool:
    """Tight check - only matches UE's auto-assigned defaults, not user materials."""
    if parent is None:
        return False
    try:
        name = parent.get_name()
        path = parent.get_path_name().split(".")[0]
    except Exception:
        return False
    for frag in PHONG_LEGACY_NAME_FRAGMENTS:
        if frag in name:
            return True
    for exact in PHONG_LEGACY_EXACT_PATHS:
        if path == exact:
            return True
    return False


def _reparent_to_pbr_master(mi, pbr_master) -> bool:
    current = mi.get_editor_property("parent")
    if current == pbr_master:
        return False
    try:
        mi.set_editor_property("parent", pbr_master)
        _log(f"  Reparented '{mi.get_name()}' -> {pbr_master.get_path_name().split('.')[0]}")
        return True
    except Exception as e:
        _err(f"  Failed to reparent '{mi.get_name()}': {e}")
        return False


# =============================================================================
# MI helpers
# =============================================================================
def get_or_create_material_instance(asset_name, master_material, output_folder):
    mi_name = f"{MI_PREFIX}{asset_name}"
    mi_path = f"{output_folder.rstrip('/')}/{mi_name}"
    al = _get_asset_lib()
    if al.does_asset_exist(mi_path):
        existing = al.load_asset(mi_path)
        if isinstance(existing, unreal.MaterialInstanceConstant):
            _log(f"  Reusing existing MI: {mi_path}")
            if existing.get_editor_property("parent") != master_material:
                existing.set_editor_property("parent", master_material)
                _log("    Parent realigned with the requested master material")
            return existing
        _err(f"  '{mi_path}' exists but is not a MaterialInstanceConstant, skipped.")
        return None
    factory = unreal.MaterialInstanceConstantFactoryNew()
    factory.set_editor_property("initial_parent", master_material)
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    new_mi = asset_tools.create_asset(asset_name=mi_name, package_path=output_folder,
                                       asset_class=unreal.MaterialInstanceConstant, factory=factory)
    if new_mi is None:
        _err(f"  Failed to create MI: {mi_path}")
        return None
    _log(f"  MI created: {mi_path}")
    return new_mi


def bind_texture(mi, param_name, texture) -> bool:
    parent = mi.get_editor_property("parent")
    if parent is None:
        _err("  MI has no parent, cannot bind parameter.")
        return False
    pnames = unreal.MaterialEditingLibrary.get_texture_parameter_names(parent)
    if param_name not in pnames:
        return False
    ok = unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
        instance=mi, parameter_name=param_name, value=texture)
    if ok:
        _log(f"    {param_name} <- {texture.get_name()}")
    else:
        _err(f"    Failed to set parameter '{param_name}'.")
    return ok


# =============================================================================
# CREATE-NEW flow
# =============================================================================
def run(textures_folder, master_material, output_folder, fix_texture_settings=True, param_map=None):
    if param_map is None:
        param_map = DEFAULT_SUFFIX_TO_PARAM
    _log("=" * 60)
    _log("Texture Binder - CREATE NEW MIs")
    _log(f"  Textures folder : {textures_folder}")
    _log(f"  Master material : {master_material}")
    _log(f"  MI output folder: {output_folder}")
    _log("=" * 60)
    al = _get_asset_lib()
    if not al.does_asset_exist(master_material):
        _err(f"Master material not found: {master_material}")
        return {}
    master_obj = al.load_asset(master_material)
    if not isinstance(master_obj, unreal.MaterialInterface):
        _err(f"'{master_material}' is not a Material.")
        return {}
    if not al.does_directory_exist(output_folder):
        al.make_directory(output_folder)
        _log(f"Folder created: {output_folder}")
    textures = find_textures(textures_folder, param_map=param_map)
    if not textures:
        _warn(
            "No textures matching T_*_<Suffix> were found. If your textures "
            "use other names, use the 'Bind Textures to Selected MIs' menu "
            "entry instead."
        )
        return {}
    grouped: Dict[str, List[TextureRef]] = {}
    for ref in textures:
        grouped.setdefault(ref.asset_name, []).append(ref)
    _log(f"{len(textures)} texture(s) found across {len(grouped)} asset(s).\n")
    created = {}
    for asset_name, refs in grouped.items():
        _log(f"Asset: {asset_name}  ({len(refs)} texture(s))")
        if fix_texture_settings:
            for ref in refs:
                configure_texture_settings(ref)
        mi = get_or_create_material_instance(asset_name, master_obj, output_folder)
        if mi is None:
            continue
        bound_count = 0
        for ref in refs:
            param = param_map[ref.suffix]
            if bind_texture(mi, param, ref.texture):
                bound_count += 1
        if bound_count > 0:
            al.save_loaded_asset(mi)
        created[asset_name] = mi
        _log("")
    _log("=" * 60)
    _log(f"Done. {len(created)} Material Instance(s) ready.")
    _log("=" * 60)
    return created


# =============================================================================
# BIND-TO-EXISTING flow (Phong auto-reparent + smart matching)
# =============================================================================
def bind_to_existing_mis(mis, textures_folder, fix_texture_settings=True,
                         auto_reparent_phong=True, pbr_master_path=DEFAULT_PBR_MASTER_PATH):
    mis = [m for m in mis if isinstance(m, unreal.MaterialInstanceConstant)]
    if not mis:
        _err("No MaterialInstanceConstant inputs given.")
        return 0
    _log("=" * 60)
    _log("Texture Binder - BIND TO EXISTING MIs")
    _log(f"  Textures folder : {textures_folder}")
    _log(f"  Target MIs      : {len(mis)}")
    _log(f"  Auto-reparent   : {auto_reparent_phong} ({pbr_master_path})")
    _log("=" * 60)

    found = find_textures_loose(textures_folder)
    if not found:
        _err(f"No recognisable textures found in {textures_folder}.")
        return 0

    _log(f"Classified {len(found)} texture(s):")
    for sfx, tex in found:
        _log(f"  [{sfx:>3}] {tex.get_name()}")
    _log("")

    by_suffix: Dict[str, "unreal.Texture2D"] = {}
    for sfx, tex in found:
        if sfx in by_suffix:
            _warn(f"  Multiple textures classified as {sfx}; keeping '{by_suffix[sfx].get_name()}', ignoring '{tex.get_name()}'.")
        else:
            by_suffix[sfx] = tex

    if fix_texture_settings:
        for sfx, tex in found:
            ref = TextureRef(asset_path=tex.get_path_name(), asset_name=tex.get_name(), suffix=sfx, texture=tex)
            configure_texture_settings(ref)

    pbr_master = None
    if auto_reparent_phong and any(_is_phong_legacy_parent(m.get_editor_property("parent")) for m in mis):
        _log(f"At least one MI uses legacy Phong; preparing PBR master at {pbr_master_path}")
        pbr_master = create_pbr_master_material(pbr_master_path)

    al = _get_asset_lib()
    total = 0
    reparented = 0
    for mi in mis:
        parent = mi.get_editor_property("parent")
        if auto_reparent_phong and pbr_master is not None and _is_phong_legacy_parent(parent):
            if _reparent_to_pbr_master(mi, pbr_master):
                reparented += 1
                parent = pbr_master
                # Save immediately so the new parent is committed before we
                # start writing parameter overrides; otherwise UE sometimes
                # discards the overrides because the MI still thinks its
                # parent has no such parameters.
                al.save_loaded_asset(mi)
        if parent is None:
            _warn(f"  '{mi.get_name()}' has no parent, skipped.")
            continue
        pnames = list(unreal.MaterialEditingLibrary.get_texture_parameter_names(parent))
        if not pnames:
            _warn(f"  '{mi.get_name()}' parent exposes no texture parameters, skipped.")
            continue
        _log(f"MI: {mi.get_name()}  (parent: {parent.get_name()}, params: {pnames})")
        mi_bind = 0
        for param in pnames:
            bs = _best_matching_suffix(param, by_suffix.keys())
            if bs is None:
                continue
            tex = by_suffix[bs]
            if unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
                instance=mi, parameter_name=param, value=tex):
                _log(f"    {param} <- {tex.get_name()}  [{bs}]")
                mi_bind += 1
        if mi_bind > 0:
            al.save_loaded_asset(mi)
            # Force the editor to refresh the MI preview / cached overrides.
            # update_material_instance is a 5.x API; older versions ignore it.
            updater = getattr(unreal.MaterialEditingLibrary, "update_material_instance", None)
            if updater is not None:
                try:
                    updater(mi)
                except Exception:
                    pass
            total += mi_bind
        else:
            _warn(f"    No textures bound on '{mi.get_name()}'.")
        _log("")
    _log("=" * 60)
    _log(f"Done. {total} binding(s) across {len(mis)} MI(s). {reparented} re-parented.")
    _log("=" * 60)
    return total


# =============================================================================
# Bulk Phong fix - scan a folder, find every Phong-parented MI, fix them all
# =============================================================================
def fix_all_phong_mis_in_folder(
    folder: str,
    textures_folder: Optional[str] = None,
    pbr_master_path: str = DEFAULT_PBR_MASTER_PATH,
) -> int:
    """Scan `folder` recursively and re-parent + bind every Phong-shaded MI.

    If `textures_folder` is None it falls back to `folder` itself. Useful for
    cleaning up a whole asset library that came in through the FBX importer
    with the legacy Phong parent.

    Returns the total number of parameter bindings made.
    """
    if textures_folder is None:
        textures_folder = folder
    al = _get_asset_lib()
    paths = al.list_assets(folder, recursive=True, include_folder=False)
    phong_mis: List["unreal.MaterialInstanceConstant"] = []
    for p in paths:
        loaded = al.load_asset(p)
        if not isinstance(loaded, unreal.MaterialInstanceConstant):
            continue
        parent = loaded.get_editor_property("parent")
        if _is_phong_legacy_parent(parent):
            phong_mis.append(loaded)
    if not phong_mis:
        _warn(f"No Phong-parented Material Instances found under {folder}.")
        return 0
    _log(f"Found {len(phong_mis)} Phong-parented MI(s) under {folder}; fixing in bulk.")
    return bind_to_existing_mis(phong_mis, textures_folder, pbr_master_path=pbr_master_path)


def _on_fix_all_phong_clicked():
    folders = _get_selected_folder_paths()
    folder = folders[0] if folders else MENU_DEFAULTS["textures_folder"]
    if not folders:
        _warn(f"No folder selected. Using default: {folder}")
    fix_all_phong_mis_in_folder(
        folder,
        textures_folder=folder,
        pbr_master_path=MENU_DEFAULTS["pbr_master"],
    )


# =============================================================================
# Menu defaults & helpers
# =============================================================================
MENU_DEFAULTS: Dict[str, str] = {
    "textures_folder": "/Game/Assets/Chair/Textures",
    "master_material": "/Game/Materials/M_Standard",
    "output_folder":   "/Game/Assets/Chair/Materials",
    "pbr_master":      DEFAULT_PBR_MASTER_PATH,
}


def set_menu_defaults(textures_folder=None, master_material=None, output_folder=None, pbr_master=None):
    if textures_folder is not None: MENU_DEFAULTS["textures_folder"] = textures_folder
    if master_material is not None: MENU_DEFAULTS["master_material"] = master_material
    if output_folder is not None:   MENU_DEFAULTS["output_folder"] = output_folder
    if pbr_master is not None:      MENU_DEFAULTS["pbr_master"] = pbr_master


def _normalize_game_path(p: str) -> str:
    if p.startswith("/All"):
        p = p[len("/All"):]
    return p


def _get_selected_folder_paths() -> List[str]:
    util = getattr(unreal, "EditorUtilityLibrary", None)
    if util is None: return []
    getter = getattr(util, "get_selected_folder_paths", None)
    if getter is None: return []
    try:
        return [_normalize_game_path(p) for p in getter()]
    except Exception:
        return []


def _get_selected_assets() -> list:
    util = getattr(unreal, "EditorUtilityLibrary", None)
    if util is None: return []
    try:
        return list(util.get_selected_assets())
    except Exception:
        return []


def _get_selected_master_material():
    sel = _get_selected_assets()
    for a in sel:
        if isinstance(a, unreal.Material):
            return a
    for a in sel:
        if isinstance(a, unreal.MaterialInterface) and not isinstance(a, unreal.MaterialInstanceConstant):
            return a
    return None


def _get_selected_mis():
    return [a for a in _get_selected_assets() if isinstance(a, unreal.MaterialInstanceConstant)]


def _folder_of_asset(asset):
    return asset.get_path_name().split(".")[0].rsplit("/", 1)[0]


def _on_bind_create_clicked():
    folders = _get_selected_folder_paths()
    tf = folders[0] if folders else MENU_DEFAULTS["textures_folder"]
    if not folders: _warn(f"No folder selected. Using default: {tf}")
    master = _get_selected_master_material()
    mp = master.get_path_name().split(".")[0] if master is not None else MENU_DEFAULTS["master_material"]
    if master is None: _warn(f"No Master Material selected. Using default: {mp}")
    parent = tf.rsplit("/", 1)[0] if "/" in tf else tf
    run(textures_folder=tf, master_material=mp, output_folder=f"{parent}/Materials")


def _on_bind_existing_clicked():
    mis = _get_selected_mis()
    if not mis:
        _err("No Material Instance selected. Select one or more MIs in the Content Browser, then right-click.")
        return
    folders = _get_selected_folder_paths()
    tf = folders[0] if folders else _folder_of_asset(mis[0])
    if not folders: _log(f"No folder selected; using the MI's folder: {tf}")
    bind_to_existing_mis(mis, tf, pbr_master_path=MENU_DEFAULTS["pbr_master"])


def _on_create_pbr_master_clicked():
    create_pbr_master_material(MENU_DEFAULTS["pbr_master"])


# =============================================================================
# Menu registration
# =============================================================================
def register_menus():
    _register_tools_menu()
    _register_content_browser_menus()


def _add_entry(menu, name, label, tooltip, command):
    entry = unreal.ToolMenuEntry(name=name, type=unreal.MultiBlockType.MENU_ENTRY)
    entry.set_label(label)
    entry.set_tool_tip(tooltip)
    entry.set_string_command(type=unreal.ToolMenuStringCommandType.PYTHON,
                              custom_type=unreal.Name(""), string=command)
    menu.add_menu_entry("UE Pipeline", entry)


def _register_tools_menu():
    menus = unreal.ToolMenus.get()
    mm = menus.find_menu("LevelEditor.MainMenu.Tools")
    if mm is None:
        _warn("Tools menu not found, entries skipped.")
        return
    _add_entry(mm, "UEPipeline_BindNew_Tools",
               "UE Pipeline: Bind Textures to MI (create new)",
               "Create MI_<AssetName> from T_*_<Suffix> textures in the selected folder.",
               "import texture_binder; texture_binder._on_bind_create_clicked()")
    _add_entry(mm, "UEPipeline_BindExisting_Tools",
               "UE Pipeline: Bind Textures to Selected MIs",
               "Bind textures to currently selected MIs. Auto-reparents Phong to PBR.",
               "import texture_binder; texture_binder._on_bind_existing_clicked()")
    _add_entry(mm, "UEPipeline_CreatePBR_Tools",
               "UE Pipeline: Create PBR Master Material",
               "Create a basic PBR master material at MENU_DEFAULTS pbr_master path.",
               "import texture_binder; texture_binder._on_create_pbr_master_clicked()")
    _add_entry(mm, "UEPipeline_FixAllPhong_Tools",
               "UE Pipeline: Fix All Phong MIs in Folder",
               "Scan the selected folder, find every Material Instance parented "
               "to the FBX legacy Phong shader, re-parent them all to a PBR "
               "master, and bind the textures from the same folder.",
               "import texture_binder; texture_binder._on_fix_all_phong_clicked()")
    _log("Tools menu entries registered.")


def _register_content_browser_menus():
    menus = unreal.ToolMenus.get()
    fm = menus.find_menu("ContentBrowser.FolderContextMenu")
    am = menus.find_menu("ContentBrowser.AssetContextMenu")
    if fm is not None:
        _add_entry(fm, "UEPipeline_BindNew_Folder",
                   "UE Pipeline: Bind Textures to MI (create new)",
                   "Create MI_<AssetName> from T_*_<Suffix> textures in this folder.",
                   "import texture_binder; texture_binder._on_bind_create_clicked()")
        _add_entry(fm, "UEPipeline_BindExisting_Folder",
                   "UE Pipeline: Bind Textures to Selected MIs",
                   "Bind textures in this folder to selected MIs. Auto-reparents Phong to PBR.",
                   "import texture_binder; texture_binder._on_bind_existing_clicked()")
        _add_entry(fm, "UEPipeline_FixAllPhong_Folder",
                   "UE Pipeline: Fix All Phong MIs in Folder",
                   "Find every Phong MI under this folder, re-parent them to a PBR "
                   "master, and bind the textures from this folder.",
                   "import texture_binder; texture_binder._on_fix_all_phong_clicked()")
    if am is not None:
        _add_entry(am, "UEPipeline_BindExisting_Asset",
                   "UE Pipeline: Bind Textures to Selected MIs",
                   "Bind textures from same folder to selected MIs. Auto-reparents Phong to PBR.",
                   "import texture_binder; texture_binder._on_bind_existing_clicked()")
    menus.refresh_all_widgets()
    _log("Content Browser entries registered.")


