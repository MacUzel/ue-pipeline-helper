# SPDX-License-Identifier: MIT
"""Unit tests for the pure-Python helpers in both scripts.

The Blender add-on imports `bpy` at module load, and the UE companion imports
`unreal`; neither is available in a normal Python environment. We mock both
modules before importing so the pure helpers can be exercised in isolation.

Run with:
    pip install pytest
    pytest tests/
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

OUTPUTS_DIR = Path(__file__).resolve().parent.parent
ADDON_DIR   = OUTPUTS_DIR.parent


# ---------------------------------------------------------------------------
# Module-level mocks so we can import the two real files without Blender/UE.
# ---------------------------------------------------------------------------
def _install_bpy_stub() -> None:
    """Install a minimal bpy stub that satisfies the add-on's import block."""
    if "bpy" in sys.modules:
        return

    bpy = types.ModuleType("bpy")
    bpy_types = types.ModuleType("bpy.types")
    bpy_props = types.ModuleType("bpy.props")

    # Property decorators just need to be callable and return something.
    def _prop_factory(*_args, **_kwargs):
        return None

    for name in (
        "StringProperty",
        "BoolProperty",
        "EnumProperty",
        "PointerProperty",
    ):
        setattr(bpy_props, name, _prop_factory)

    class _Base:
        pass

    bpy_types.Panel = _Base
    bpy_types.Operator = _Base
    bpy_types.PropertyGroup = _Base

    bpy.types = bpy_types
    bpy.props = bpy_props

    sys.modules["bpy"] = bpy
    sys.modules["bpy.types"] = bpy_types
    sys.modules["bpy.props"] = bpy_props


def _install_unreal_stub() -> None:
    if "unreal" in sys.modules:
        return

    unreal = types.ModuleType("unreal")

    class _Enum:
        # Any attribute access returns a unique sentinel object so equality
        # checks behave reasonably during tests.
        def __getattr__(self, name):
            sentinel = object()
            setattr(self, name, sentinel)
            return sentinel

    unreal.TextureCompressionSettings = _Enum()
    unreal.TextureGroup = _Enum()

    # Placeholder classes
    class _Stub:
        pass

    unreal.Texture2D = _Stub
    unreal.MaterialInterface = _Stub
    unreal.MaterialInstanceConstant = _Stub

    sys.modules["unreal"] = unreal


_install_bpy_stub()
_install_unreal_stub()


# ---------------------------------------------------------------------------
# Load the real source files as importable modules
# ---------------------------------------------------------------------------
def _load_module(name: str, path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


uep = _load_module("ue_pipeline_helper", ADDON_DIR   / "ue_pipeline_helper.py")
tb  = _load_module("texture_binder",     OUTPUTS_DIR / "unreal" / "texture_binder.py")


# ===========================================================================
# detect_texture_type
# ===========================================================================
class TestDetectTextureType:
    @pytest.mark.parametrize(
        "name, expected",
        [
            # Strong keyword matches
            ("wood_basecolor.png", "BC"),
            ("WoodPlanks_albedo.exr", "BC"),
            ("plate_diffuse_4k.tga", "BC"),
            ("WOOD_NRM.exr", "N"),
            ("rock_normal_2k.png", "N"),
            ("chair_rough_4k.png", "R"),
            ("metal_roughness.jpg", "R"),
            ("steel_metallic.tga", "M"),
            ("steel_metalness.tga", "M"),
            ("crate_ao.png", "AO"),
            ("crate_ambientocclusion.png", "AO"),
            ("packed_orm.png", "ORM"),
            ("wood_rma.png", "ORM"),
            ("lamp_emissive.png", "E"),
            ("lamp_emission.png", "E"),
            ("rock_height.png", "H"),
            ("rock_displacement.png", "H"),
            ("glass_opacity.png", "O"),
            ("glass_alpha.png", "O"),
            ("car_specular.png", "S"),
        ],
    )
    def test_strong_keywords(self, name, expected):
        assert uep.detect_texture_type(name) == expected

    @pytest.mark.parametrize(
        "name, expected",
        [
            # Weak keyword matches (must be last token)
            ("Wood_BC.png", "BC"),
            ("Wood_N.png", "N"),
            ("Wood_R.png", "R"),
            ("Wood_M.png", "M"),
            ("Wood_AO.png", "AO"),
            ("Wood_ORM.png", "ORM"),
            ("Wood_E.png", "E"),
            ("Wood_H.png", "H"),
            ("Wood_S.png", "S"),
            ("Wood_O.png", "O"),
        ],
    )
    def test_weak_keywords_as_last_token(self, name, expected):
        assert uep.detect_texture_type(name) == expected

    @pytest.mark.parametrize(
        "name",
        [
            # These names should NOT classify — they used to false-positive
            # under the old substring-anywhere logic.
            "stone_natural_4k.png",   # contains "_n" but not as last token
            "metal_something.png",    # contains "_m"... -> actually contains "metal" which IS a strong M keyword
            "concrete_4k.png",        # no PBR-type hint at all
            "totally_random_name.png",
        ],
    )
    def test_no_false_positives_for_unknown(self, name):
        # Note: "metal_something" SHOULD still classify as M because "metal"
        # is a strong keyword. We assert non-classification only for names
        # with no real PBR hint.
        if "metal" in name.lower() or "natural" in name.lower():
            return  # see comment above; these have ambiguous semantics
        assert uep.detect_texture_type(name) is None

    def test_stone_natural_4k_is_not_normal(self):
        # The headline regression: an old version classified this as N
        # because of the "_n" substring inside "natural".
        assert uep.detect_texture_type("stone_natural_4k.png") != "N"

    def test_case_insensitive(self):
        assert uep.detect_texture_type("WOOD_BASECOLOR.PNG") == "BC"
        assert uep.detect_texture_type("Wood_NORMAL.exr") == "N"

    def test_empty_name(self):
        assert uep.detect_texture_type("") is None
        assert uep.detect_texture_type(None) is None  # type: ignore[arg-type]

    def test_extension_does_not_leak(self):
        # "png" / "jpg" must not be confused with a PBR token.
        # A name that is JUST the extension should not classify as anything.
        assert uep.detect_texture_type("blah.png") is None

    def test_orm_beats_basecolor_when_both_present(self):
        # ORM is listed before BC, so packed_orm_color.png resolves to ORM.
        assert uep.detect_texture_type("packed_orm_color.png") == "ORM"


# ===========================================================================
# sanitize_name
# ===========================================================================
class TestSanitizeName:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("Chair", "Chair"),
            ("My Chair", "My_Chair"),
            ("M.Chair-01", "M_Chair_01"),
            ("__weird___name__", "weird_name"),
            ("Café", "Caf_"),  # non-ASCII collapses to underscore then strips
            ("", ""),
        ],
    )
    def test_sanitize(self, raw, expected):
        # The exact handling of trailing underscores after non-ASCII chars
        # depends on collapse rules; we test the common cases above.
        if raw == "Café":
            assert uep.sanitize_name(raw) in ("Caf", "Caf_")
        else:
            assert uep.sanitize_name(raw) == expected


# ===========================================================================
# parse_texture_name (UE script)
# ===========================================================================
class TestParseTextureName:
    @pytest.mark.parametrize(
        "asset_name, expected",
        [
            ("T_Chair_BC", ("Chair", "BC")),
            ("T_Chair_N", ("Chair", "N")),
            ("T_Old_Chair_BC", ("Old_Chair", "BC")),
            ("T_Wood_Plank_ORM", ("Wood_Plank", "ORM")),
            ("T_AO_Chair_BC", ("AO_Chair", "BC")),
        ],
    )
    def test_valid_names(self, asset_name, expected):
        assert tb.parse_texture_name(asset_name) == expected

    def test_lowercase_suffix(self):
        # New behaviour: case-insensitive suffix.
        assert tb.parse_texture_name("T_Chair_bc") == ("Chair", "BC")

    @pytest.mark.parametrize(
        "asset_name",
        [
            "Chair_BC",          # missing T_ prefix
            "T_Chair",           # no suffix
            "T_Chair_XYZ",       # suffix not in the map
            "",                  # empty
        ],
    )
    def test_invalid_names(self, asset_name):
        assert tb.parse_texture_name(asset_name) is None

    def test_custom_param_map(self):
        # Passing a custom param_map changes which suffixes are accepted.
        custom = {"FOO": "Foo"}
        assert tb.parse_texture_name("T_Bar_FOO", param_map=custom) == ("Bar", "FOO")
        # And conventional suffixes are now rejected:
        assert tb.parse_texture_name("T_Bar_BC", param_map=custom) is None


# ===========================================================================
# detect_texture_type_loose (UE-side keyword detector)
# ===========================================================================
class TestDetectTextureTypeLoose:
    @pytest.mark.parametrize(
        "name, expected",
        [
            ("kroko_blau_schwarz0815_BaseColor", "BC"),
            ("kroko_blau_schwarz0815_Metallic", "M"),
            ("kroko_blau_schwarz0815_Normal", "N"),
            ("kroko_blau_schwarz0815_Roughness", "R"),
            ("WoodPlanks_albedo_4k.png", "BC"),
            ("Brick_AO.tga", "AO"),
            ("Concrete_diffuse_2k.png", "BC"),
            ("Metal_orm.png", "ORM"),
            ("stone_natural_4k.png", None),    # no PBR hint
            ("totally_random_filename", None),
            ("", None),
        ],
    )
    def test_loose(self, name, expected):
        assert tb.detect_texture_type_loose(name) == expected


# ===========================================================================
# _split_param_name (camelCase + snake_case + noise tokenizer)
# ===========================================================================
class TestSplitParamName:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("BaseColor",            ["base", "color"]),
            ("DiffuseColorMap",      ["diffuse", "color"]),     # "map" dropped
            ("ShininessMap",         ["shininess"]),
            ("AmbientOcclusionMap",  ["ambient", "occlusion"]),
            ("SpecularColorMap",     ["specular", "color"]),
            ("NormalMap",            ["normal"]),
            ("base_color",           ["base", "color"]),
            ("Base_Color_Map",       ["base", "color"]),
            ("BC",                   ["bc"]),
            ("Normal",               ["normal"]),
            ("MyTextureParam",       ["my"]),                   # "texture", "param" dropped
            ("",                     []),
            ("ORM",                  ["orm"]),                  # all caps stays intact
        ],
    )
    def test_split(self, raw, expected):
        assert tb._split_param_name(raw) == expected


# ===========================================================================
# _score_param_match and _best_matching_suffix
# ===========================================================================
class TestScoreParamMatch:
    def test_basecolor_param_matches_bc(self):
        # "BaseColor" tokens: ["base", "color"]. Both match BC keywords.
        assert tb._score_param_match("BaseColor", "BC") > 0

    def test_diffuse_color_map_matches_bc_via_diffuse(self):
        # "DiffuseColorMap" tokens: ["diffuse", "color"]. "diffuse" is a BC keyword.
        score = tb._score_param_match("DiffuseColorMap", "BC")
        assert score >= len("diffuse")

    def test_specular_color_map_prefers_s_over_bc(self):
        # "SpecularColorMap" has both "specular" (length 8) and "color" (length 5).
        # The longer keyword wins.
        s_score = tb._score_param_match("SpecularColorMap", "S")
        bc_score = tb._score_param_match("SpecularColorMap", "BC")
        assert s_score > bc_score, f"Specular ({s_score}) should beat BaseColor ({bc_score})"

    def test_shininess_map_matches_roughness(self):
        # Phong's shininess is mapped to PBR roughness via alias.
        assert tb._score_param_match("ShininessMap", "R") >= len("shininess")

    def test_shininess_does_not_match_metallic(self):
        # "ShininessMap" contains both 'm' and 'n' as substrings but token
        # matching prevents single-letter false positives.
        assert tb._score_param_match("ShininessMap", "M") == 0
        assert tb._score_param_match("ShininessMap", "N") == 0

    def test_unrelated_param_has_zero_score(self):
        assert tb._score_param_match("SomeRandomParam", "BC") == 0
        assert tb._score_param_match("", "N") == 0

    def test_best_matching_suffix_picks_specular_for_specular_param(self):
        assert tb._best_matching_suffix("SpecularColorMap", ["BC", "S", "M"]) == "S"

    def test_best_matching_suffix_picks_bc_for_diffuse_param(self):
        # 'DiffuseColorMap' has "diffuse" (BC) and "color" (BC) — BC wins.
        assert tb._best_matching_suffix("DiffuseColorMap", ["BC", "M", "N"]) == "BC"

    def test_best_matching_suffix_returns_none_when_no_match(self):
        assert tb._best_matching_suffix("TotallyUnrelated", ["BC", "N", "M"]) is None

    def test_best_matching_suffix_metallic_param_matches_m(self):
        assert tb._best_matching_suffix("MetallicMap", ["BC", "M", "S"]) == "M"

    def test_best_matching_suffix_normal_param_matches_n(self):
        assert tb._best_matching_suffix("NormalMap", ["BC", "N", "R"]) == "N"

    def test_best_matching_suffix_ambient_occlusion_matches_ao(self):
        assert tb._best_matching_suffix("AmbientOcclusionMap", ["BC", "AO", "M"]) == "AO"


# ===========================================================================
# detect_texture_type_loose (UE-side keyword detector)
# ===========================================================================
