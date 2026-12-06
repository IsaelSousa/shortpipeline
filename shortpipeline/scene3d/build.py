"""Script Blender 5.3 FIXO para montar e renderizar cenas do motor Cena 3D.

Uso (invocado pelo CLI shortpipeline.scene3d):
    /usr/bin/blender -b --factory-startup --python shortpipeline/scene3d/build.py -- --job job.json
"""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shortpipeline.scene3d.camera import compute_shot_dof, eval_character_world_pos, evaluate_shot_pose  # noqa: E402
from shortpipeline.scene3d.lighting import (  # noqa: E402
    eval_light_animation,
    hex_to_linear_rgba,
    resolve_character_lighting_for_char,
)
from shortpipeline.scene3d.props import build_prop  # noqa: E402
from shortpipeline.scene3d.sets import CameraLimits  # noqa: E402

INK_HEX = "#271f33"


def hex_to_linear(hex_color: str) -> tuple[float, float, float, float]:
    """Converte cor hex sRGB (#RRGGBB) para RGBA linear do Blender."""
    return hex_to_linear_rgba(hex_color)


class SetHelpers:
    """API auxiliar passada para scripts procedurais de sets e construtores de props."""

    def __init__(self, ink_hex: str = INK_HEX, shading_cfg: dict[str, Any] | None = None) -> None:
        self.bpy = bpy
        self.bmesh = bmesh
        self.math = math
        self.Vector = Vector
        self.Euler = Euler
        self.ink_hex = ink_hex
        self.shading_cfg = dict(shading_cfg or {})
        self._ink_material: bpy.types.Material | None = None

    def hex_to_linear(self, hex_color: str) -> tuple[float, float, float, float]:
        return hex_to_linear(hex_color)

    def get_ink_material(self) -> bpy.types.Material:
        if self._ink_material is not None:
            return self._ink_material
        mat = bpy.data.materials.new(name="TintaContorno_Ink")
        mat.use_backface_culling = True
        mat.use_backface_culling_shadow = True
        nt = mat.node_tree
        nt.nodes.clear()

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (420, 0)
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.location = (0, 80)
        emit.inputs["Color"].default_value = hex_to_linear(self.ink_hex)
        emit.inputs["Strength"].default_value = 1.0

        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.location = (0, -80)
        lp = nt.nodes.new("ShaderNodeLightPath")
        lp.location = (0, -240)

        mix_shad = nt.nodes.new("ShaderNodeMixShader")
        mix_shad.location = (220, 0)
        nt.links.new(lp.outputs["Is Shadow Ray"], mix_shad.inputs["Fac"])
        nt.links.new(emit.outputs["Emission"], mix_shad.inputs[1])
        nt.links.new(transp.outputs["BSDF"], mix_shad.inputs[2])
        nt.links.new(mix_shad.outputs["Shader"], out.inputs["Surface"])

        self._ink_material = mat
        return mat

    def add_bevel(self, obj: bpy.types.Object, width: float = 0.012, segments: int = 2) -> None:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = width
        mod.segments = segments
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(30)

    def apply_outline(self, obj: bpy.types.Object, thickness: float = 0.010) -> None:
        if obj.type != "MESH" or thickness <= 0:
            return
        ink_mat = self.get_ink_material()
        if ink_mat.name not in [m.name for m in obj.data.materials if m is not None]:
            obj.data.materials.append(ink_mat)
        mat_idx = len(obj.data.materials) - 1
        mod = obj.modifiers.new(name="ContornoInk", type="SOLIDIFY")
        mod.thickness = thickness
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.use_even_offset = True
        mod.material_offset = mat_idx

    def make_toon_material(
        self,
        name: str,
        shadow_hex: str,
        mid_hex: str,
        high_hex: str,
        stops: tuple[float, float, float, float] = (0.16, 0.19, 0.54, 0.58),
    ) -> bpy.types.Material:
        mode = str(self.shading_cfg.get("mode", "toon")).lower()
        if mode in ("lit", "cinematic_toon"):
            mat = bpy.data.materials.new(name=name)
            nt = mat.node_tree
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            out.location = (320, 0)
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf.location = (0, 0)
            bsdf.inputs["Base Color"].default_value = hex_to_linear(mid_hex)
            bsdf.inputs["Roughness"].default_value = float(self.shading_cfg.get("roughness", 0.80))
            if "Specular IOR Level" in bsdf.inputs:
                bsdf.inputs["Specular IOR Level"].default_value = float(self.shading_cfg.get("specular", 0.22))
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
            return mat

        mat = bpy.data.materials.new(name=name)
        nt = mat.node_tree
        nt.nodes.clear()

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (520, 0)

        diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
        diffuse.location = (-260, 0)
        diffuse.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        diffuse.inputs["Roughness"].default_value = 0.8

        s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
        s2rgb.location = (-40, 0)

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (180, 0)
        ramp.color_ramp.interpolation = "LINEAR"

        e0 = ramp.color_ramp.elements[0]
        e0.position = stops[0]
        e0.color = hex_to_linear(shadow_hex)

        e1 = ramp.color_ramp.elements[1]
        e1.position = stops[1]
        e1.color = hex_to_linear(mid_hex)

        e2 = ramp.color_ramp.elements.new(stops[2])
        e2.color = hex_to_linear(mid_hex)

        e3 = ramp.color_ramp.elements.new(stops[3])
        e3.color = hex_to_linear(high_hex)

        emit = nt.nodes.new("ShaderNodeEmission")
        emit.location = (380, 0)
        emit.inputs["Strength"].default_value = 1.0

        nt.links.new(diffuse.outputs["BSDF"], s2rgb.inputs["Shader"])
        nt.links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
        return mat

    def make_emissive_material(
        self, name: str, color_hex: str, strength: float = 1.5
    ) -> bpy.types.Material:
        mat = bpy.data.materials.new(name=name)
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Color"].default_value = hex_to_linear(color_hex)
        emit.inputs["Strength"].default_value = strength
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
        return mat

    def make_box(
        self,
        name: str,
        size: tuple[float, float, float],
        location: tuple[float, float, float],
        material: bpy.types.Material,
        *,
        bevel: float = 0.012,
        rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
        outline: bool = True,
        outline_thickness: float = 0.010,
        cast_shadow: bool = True,
    ) -> bpy.types.Object:
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(name, mesh)
        obj.location = location
        obj.rotation_euler = Euler(rotation, "XYZ")
        obj.data.materials.append(material)
        obj.visible_shadow = cast_shadow
        bpy.context.collection.objects.link(obj)
        if bevel > 0:
            self.add_bevel(obj, width=bevel, segments=2)
        if outline:
            self.apply_outline(obj, thickness=outline_thickness)
        return obj

    def make_cylinder(
        self,
        name: str,
        radius1: float,
        radius2: float,
        depth: float,
        location: tuple[float, float, float],
        material: bpy.types.Material,
        *,
        segments: int = 24,
        rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
        cap_ends: bool = True,
        outline: bool = True,
        outline_thickness: float = 0.010,
        cast_shadow: bool = True,
    ) -> bpy.types.Object:
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm,
            cap_ends=cap_ends,
            cap_tris=False,
            segments=segments,
            radius1=radius1,
            radius2=radius2,
            depth=depth,
        )
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(name, mesh)
        obj.location = location
        obj.rotation_euler = Euler(rotation, "XYZ")
        obj.data.materials.append(material)
        obj.visible_shadow = cast_shadow
        bpy.context.collection.objects.link(obj)
        if outline:
            self.apply_outline(obj, thickness=outline_thickness)
        return obj

    def make_sphere(
        self,
        name: str,
        radius: float,
        location: tuple[float, float, float],
        material: bpy.types.Material,
        *,
        segments: int = 20,
        rings: int = 12,
        outline: bool = True,
        outline_thickness: float = 0.008,
        cast_shadow: bool = True,
    ) -> bpy.types.Object:
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(name, mesh)
        obj.location = location
        obj.data.materials.append(material)
        obj.visible_shadow = cast_shadow
        bpy.context.collection.objects.link(obj)
        if outline:
            self.apply_outline(obj, thickness=outline_thickness)
        return obj


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load_set_geometry(helpers: SetHelpers, set_cfg: dict[str, Any], preset_cfg: dict[str, Any]) -> None:
    kind = set_cfg["builder_kind"]
    path = Path(set_cfg["builder_path"])
    paleta = set_cfg["paleta"]
    optional_props = tuple(set_cfg.get("props_opcionais") or ())
    if kind == "script":
        spec = importlib.util.spec_from_file_location("scene3d_set_builder", str(path))
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Não foi possível carregar construtor do set: {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        params = inspect.signature(module.build_set).parameters
        kwargs: dict[str, Any] = {"preset_cfg": preset_cfg, "paleta": paleta}
        if "optional_props" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            kwargs["optional_props"] = optional_props
        module.build_set(helpers, **kwargs)
    elif kind == "blend":
        bpy.ops.wm.open_mainfile(filepath=str(path))
        for obj in bpy.context.scene.objects:
            if obj.type == "MESH" and obj.get("scene3d_outline", True):
                helpers.apply_outline(obj, thickness=float(obj.get("scene3d_outline_thickness", 0.010)))
    else:
        raise RuntimeError(f"builder_kind desconhecido: {kind}")


def _orient_light_object(lobj: bpy.types.Object, lcfg: dict[str, Any], ltype: str) -> None:
    if ltype not in ("AREA", "SPOT", "SUN"):
        return
    if "target_location" in lcfg and lcfg["target_location"] is not None:
        vec = Vector(lcfg["target_location"]) - Vector(lobj.location)
        if vec.length > 1e-6:
            lobj.rotation_euler = vec.normalized().to_track_quat("-Z", "Y").to_euler()
    elif "direction" in lcfg and lcfg["direction"] is not None:
        ldir = Vector(lcfg["direction"]).normalized()
        lobj.rotation_euler = ldir.to_track_quat("-Z", "Y").to_euler()


def _create_light_object(lname: str, lcfg: dict[str, Any]) -> bpy.types.Object:
    ltype = lcfg.get("type", "POINT").upper()
    ldata = bpy.data.lights.new(name=lname, type=ltype)
    ldata.energy = float(lcfg.get("energy", 20.0))
    ldata.color = hex_to_linear(lcfg.get("color", "#FFFFFF"))[:3]
    ldata.use_shadow = bool(lcfg.get("use_shadow", True))
    if hasattr(ldata, "volume_factor") and "volume_factor" in lcfg:
        ldata.volume_factor = float(lcfg["volume_factor"])
    if hasattr(ldata, "diffuse_factor") and "diffuse_factor" in lcfg:
        ldata.diffuse_factor = float(lcfg["diffuse_factor"])
    if hasattr(ldata, "specular_factor") and "specular_factor" in lcfg:
        ldata.specular_factor = float(lcfg["specular_factor"])
    if ltype == "AREA":
        ldata.shape = "RECTANGLE"
        ldata.size = float(lcfg.get("size", 1.0))
        ldata.size_y = float(lcfg.get("size_y", 1.0))
    elif ltype == "POINT":
        ldata.shadow_soft_size = float(lcfg.get("shadow_soft_size", 0.20))
    elif ltype == "SPOT":
        ldata.spot_size = math.radians(float(lcfg.get("spot_size_deg", 70.0)))
        ldata.spot_blend = float(lcfg.get("spot_blend", 0.4))
        ldata.shadow_soft_size = float(lcfg.get("shadow_soft_size", 0.15))
    elif ltype == "SUN":
        ldata.angle = math.radians(float(lcfg.get("angle_deg", 1.0)))

    lobj = bpy.data.objects.new(lname, ldata)
    lobj.location = tuple(lcfg.get("location", [0.0, 0.0, 2.0]))
    _orient_light_object(lobj, lcfg, ltype)
    bpy.context.collection.objects.link(lobj)
    return lobj


def setup_lighting(
    preset_cfg: dict[str, Any],
    extra_presets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Cria mundo, sol e luzes da cena (incluindo luzes exclusivas de planos)."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Cena3DWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = hex_to_linear(preset_cfg.get("world_color", "#DCE6F0"))
        bg.inputs["Strength"].default_value = float(preset_cfg.get("world_strength", 0.35))

    sun_obj: bpy.types.Object | None = None
    all_presets = [preset_cfg, *(extra_presets or [])]
    sun_cfg = preset_cfg.get("sun", {})
    any_sun = sun_cfg.get("enabled", True) or any(
        p.get("sun", {}).get("enabled", False) for p in (extra_presets or [])
    )
    if any_sun:
        sun_data = bpy.data.lights.new(name="Sol_Principal", type="SUN")
        sun_data.energy = float(sun_cfg.get("energy", 3.0)) if sun_cfg.get("enabled", True) else 0.0
        sun_data.color = hex_to_linear(sun_cfg.get("color", "#FFF0D8"))[:3]
        sun_data.angle = math.radians(float(sun_cfg.get("angle_deg", 1.0)))
        sun_data.use_shadow = bool(sun_cfg.get("use_shadow", True))
        if hasattr(sun_data, "volume_factor") and "volume_factor" in sun_cfg:
            sun_data.volume_factor = float(sun_cfg["volume_factor"])
        sun_obj = bpy.data.objects.new("Sol_Principal", sun_data)
        sun_obj.location = (0.0, 0.0, 5.0)
        direction = Vector(sun_cfg.get("direction", [0.76, -0.32, -0.68])).normalized()
        sun_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(sun_obj)

    lights_by_name: dict[str, bpy.types.Object] = {}
    for pcfg in all_presets:
        for idx, lcfg in enumerate(pcfg.get("lights", [])):
            lname = lcfg.get("name", f"Luz_{idx}")
            if lname in lights_by_name:
                continue
            lobj = _create_light_object(lname, lcfg)
            if pcfg is not preset_cfg:
                lobj.data.energy = 0.0
            lights_by_name[lname] = lobj

    return {"world_bg": bg, "sun_obj": sun_obj, "lights_by_name": lights_by_name}


def setup_volumetrics(preset_cfg: dict[str, Any], *, preview: bool = False) -> bpy.types.Object | None:
    """Configura névoa volumétrica limitada a um volume no cenário para raios de luz no Eevee."""
    vol = preset_cfg.get("volumetrics")
    if not isinstance(vol, dict) or not vol.get("enabled", False):
        return None
    scene = bpy.context.scene
    scene.eevee.use_volumetric_shadows = bool(vol.get("shadows", True))
    scene.eevee.volumetric_start = float(vol.get("start", 0.2))
    scene.eevee.volumetric_end = float(vol.get("end", 16.0))
    scene.eevee.volumetric_samples = int(
        vol.get("preview_samples", 20) if preview else vol.get("samples", 32)
    )
    scene.eevee.volumetric_shadow_samples = int(vol.get("shadow_samples", 8))
    scene.eevee.volumetric_tile_size = str(vol.get("tile_size", "4"))

    bmin = tuple(float(v) for v in vol.get("bounds_min", [-3.2, -5.0, -0.1]))
    bmax = tuple(float(v) for v in vol.get("bounds_max", [3.2, 4.0, 3.6]))
    mesh = bpy.data.meshes.new("Cena3D_FogDomain_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(
        bm,
        vec=(max(0.2, bmax[0] - bmin[0]), max(0.2, bmax[1] - bmin[1]), max(0.2, bmax[2] - bmin[2])),
        verts=bm.verts,
    )
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Cena3D_FogDomain", mesh)
    obj.location = ((bmin[0] + bmax[0]) * 0.5, (bmin[1] + bmax[1]) * 0.5, (bmin[2] + bmax[2]) * 0.5)
    obj.visible_shadow = False

    mat = bpy.data.materials.new("Cena3D_FogVolume")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    scatter = nt.nodes.new("ShaderNodeVolumeScatter")
    scatter.inputs["Color"].default_value = hex_to_linear(vol.get("color", "#9BB6DE"))
    scatter.inputs["Density"].default_value = float(vol.get("density", 0.05))
    scatter.inputs["Anisotropy"].default_value = float(vol.get("anisotropy", 0.66))
    nt.links.new(scatter.outputs["Volume"], out.inputs["Volume"])
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def setup_compositor(preset_cfg: dict[str, Any]) -> dict[str, Any]:
    """Configura Color Management e pós-processamento (Bloom + Color Balance) no Blender 5.3."""
    scene = bpy.context.scene
    cm = preset_cfg.get("color_management") or {}
    view_transform = cm.get("view_transform", preset_cfg.get("view_transform", "Standard"))
    look = cm.get("look", preset_cfg.get("look", "None"))
    try:
        scene.view_settings.view_transform = str(view_transform)
    except (TypeError, ValueError):
        scene.view_settings.view_transform = "Standard"
    try:
        scene.view_settings.look = str(look)
    except (TypeError, ValueError):
        scene.view_settings.look = "None"
    scene.view_settings.exposure = float(cm.get("exposure", preset_cfg.get("exposure", 0.0)))
    scene.view_settings.gamma = float(cm.get("gamma", preset_cfg.get("gamma", 1.0)))

    comp = preset_cfg.get("compositor")
    if not isinstance(comp, dict) or not comp.get("enabled", False):
        return {}

    eff = scene.compositor_effects.new("Cena3DGrade")
    ng = bpy.data.node_groups.new("Cena3DGradeTree", "CompositorNodeTree")
    eff.node_group = ng
    ng.interface.new_socket(name="Image", in_out="INPUT", socket_type="NodeSocketColor")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    prev_out = gi.outputs["Image"]

    handles: dict[str, Any] = {}
    glare_cfg = comp.get("glare")
    if isinstance(glare_cfg, dict) and glare_cfg.get("enabled", True):
        glare = ng.nodes.new("CompositorNodeGlare")
        glare.inputs["Type"].default_value = str(glare_cfg.get("type", "Fog Glow"))
        glare.inputs["Threshold"].default_value = float(glare_cfg.get("threshold", 0.9))
        glare.inputs["Strength"].default_value = float(glare_cfg.get("strength", 0.35))
        glare.inputs["Size"].default_value = float(glare_cfg.get("size", 0.7))
        if "saturation" in glare_cfg:
            glare.inputs["Saturation"].default_value = float(glare_cfg["saturation"])
        if "tint" in glare_cfg:
            glare.inputs["Tint"].default_value = hex_to_linear(glare_cfg["tint"])
        ng.links.new(prev_out, glare.inputs["Image"])
        prev_out = glare.outputs["Image"]
        handles["glare"] = glare

    cb_cfg = comp.get("color_balance")
    if isinstance(cb_cfg, dict) and cb_cfg.get("enabled", True):
        cb = ng.nodes.new("CompositorNodeColorBalance")
        cb.inputs["Type"].default_value = "Lift/Gamma/Gain"
        for slot in ("Lift", "Gamma", "Gain"):
            val = cb_cfg.get(slot.lower())
            if isinstance(val, (list, tuple)) and len(val) >= 3:
                rgba = [i for i in cb.inputs if i.name == slot and i.type == "RGBA"][0]
                rgba.default_value = (float(val[0]), float(val[1]), float(val[2]), 1.0)
        if "factor" in cb_cfg:
            cb.inputs["Factor"].default_value = float(cb_cfg["factor"])
        ng.links.new(prev_out, cb.inputs["Image"])
        prev_out = cb.outputs["Image"]
        handles["color_balance"] = cb

    ng.links.new(prev_out, go.inputs["Image"])
    return handles


def apply_frame_lighting(
    *,
    t: float,
    shot_cfg: dict[str, Any],
    rig: dict[str, Any],
    char_materials: dict[str, bpy.types.Material],
    comp_handles: dict[str, Any],
) -> None:
    """Atualiza luzes animadas, iluminação por plano e materiais 2.5D no instante `t`."""
    bg = rig.get("world_bg")
    if bg is not None:
        bg.inputs["Color"].default_value = hex_to_linear(shot_cfg.get("world_color", "#DCE6F0"))
        bg.inputs["Strength"].default_value = float(shot_cfg.get("world_strength", 0.35))

    sun_obj = rig.get("sun_obj")
    if sun_obj is not None:
        sun_cfg = shot_cfg.get("sun", {})
        if sun_cfg.get("enabled", True):
            e, col = eval_light_animation(
                sun_cfg.get("animacao") or sun_cfg.get("animation"),
                t,
                float(sun_cfg.get("energy", 3.0)),
                sun_cfg.get("color", "#FFF0D8"),
            )
            sun_obj.data.energy = e
            sun_obj.data.color = col
            sun_obj.data.angle = math.radians(float(sun_cfg.get("angle_deg", 1.0)))
            direction = Vector(sun_cfg.get("direction", [0.76, -0.32, -0.68])).normalized()
            sun_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        else:
            sun_obj.data.energy = 0.0

    active_lights = {
        lcfg.get("name", f"Luz_{idx}"): lcfg
        for idx, lcfg in enumerate(shot_cfg.get("lights", []))
    }
    for lname, lobj in rig.get("lights_by_name", {}).items():
        lcfg = active_lights.get(lname)
        if lcfg is None:
            lobj.data.energy = 0.0
            continue
        win_start = lcfg.get("inicio")
        win_end = lcfg.get("fim")
        if (win_start is not None and t < float(win_start)) or (win_end is not None and t > float(win_end)):
            lobj.data.energy = 0.0
            continue
        e, col = eval_light_animation(
            lcfg.get("animacao") or lcfg.get("animation"),
            t,
            float(lcfg.get("energy", 20.0)),
            lcfg.get("color", "#FFFFFF"),
        )
        lobj.data.energy = e
        lobj.data.color = col
        if "location" in lcfg:
            lobj.location = tuple(lcfg["location"])
        ltype = lobj.data.type
        _orient_light_object(lobj, lcfg, ltype)
        if ltype == "SPOT":
            if "spot_size_deg" in lcfg:
                lobj.data.spot_size = math.radians(float(lcfg["spot_size_deg"]))
            if "spot_blend" in lcfg:
                lobj.data.spot_blend = float(lcfg["spot_blend"])
            if "shadow_soft_size" in lcfg:
                lobj.data.shadow_soft_size = float(lcfg["shadow_soft_size"])
        elif ltype == "POINT" and "shadow_soft_size" in lcfg:
            lobj.data.shadow_soft_size = float(lcfg["shadow_soft_size"])

    char_lighting = shot_cfg.get(
        "character_lighting",
        {"tint_color": "#FFF2DE", "tint_factor": 0.18, "base_brightness": 0.92, "diffuse_mix": 0.14},
    )
    for cid, mat in char_materials.items():
        eff = resolve_character_lighting_for_char(char_lighting, cid)
        nt = mat.node_tree
        if "CharTintColor" in nt.nodes:
            nt.nodes["CharTintColor"].outputs[0].default_value = hex_to_linear(eff.get("tint_color", "#8EA9D6"))
        if "CharTintFactor" in nt.nodes:
            nt.nodes["CharTintFactor"].outputs[0].default_value = float(eff.get("tint_factor", 0.22))
        if "CharAmbientFloor" in nt.nodes:
            nt.nodes["CharAmbientFloor"].outputs[0].default_value = float(eff.get("ambient_floor", 0.18))
        if "CharLightGain" in nt.nodes:
            nt.nodes["CharLightGain"].outputs[0].default_value = float(eff.get("light_gain", 1.15))
        if "CharBackMix" in nt.nodes:
            nt.nodes["CharBackMix"].outputs[0].default_value = float(eff.get("back_mix", 0.35))

    cb = comp_handles.get("color_balance")
    cb_cfg = (shot_cfg.get("compositor") or {}).get("color_balance") if isinstance(shot_cfg.get("compositor"), dict) else None
    if cb is not None and isinstance(cb_cfg, dict):
        for slot in ("Lift", "Gamma", "Gain"):
            val = cb_cfg.get(slot.lower())
            if isinstance(val, (list, tuple)) and len(val) >= 3:
                rgba = [i for i in cb.inputs if i.name == slot and i.type == "RGBA"][0]
                rgba.default_value = (float(val[0]), float(val[1]), float(val[2]), 1.0)


def make_character_material(
    char_id: str,
    first_frame: Path,
    frame_count: int,
    char_lighting: dict[str, Any],
) -> bpy.types.Material:
    """Material 2.5D: legado (unlit+probe sutil) ou cinematográfico (normal cilíndrica + backlight + rolloff)."""
    eff_cfg = resolve_character_lighting_for_char(char_lighting, char_id)
    mat = bpy.data.materials.new(name=f"Personagem25D_{char_id}")
    mat.surface_render_method = "BLENDED"
    mat.use_transparent_shadow = True

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (980, 0)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-460, 140)
    img = bpy.data.images.load(str(first_frame), check_existing=False)
    img.source = "SEQUENCE"
    img.alpha_mode = "STRAIGHT"
    tex.image = img
    tex.extension = "CLIP"
    tex.image_user.frame_duration = frame_count
    tex.image_user.frame_start = 1
    tex.image_user.frame_offset = 0
    tex.image_user.use_auto_refresh = True

    tint_color = eff_cfg.get("tint_color", "#FFF2DE")
    tint_factor = float(eff_cfg.get("tint_factor", 0.18))
    mode = str(eff_cfg.get("mode", "legacy")).lower()

    if mode == "cinematic" or "ambient_floor" in eff_cfg or "light_gain" in eff_cfg:
        ambient_floor = float(eff_cfg.get("ambient_floor", 0.18))
        light_gain = float(eff_cfg.get("light_gain", 1.15))
        back_mix = float(eff_cfg.get("back_mix", 0.35))
        normal_curve = float(eff_cfg.get("normal_curve", 4.5))
        rolloff = float(eff_cfg.get("rolloff", 0.25))

        tc_node = nt.nodes.new("ShaderNodeRGB")
        tc_node.name = "CharTintColor"
        tc_node.outputs[0].default_value = hex_to_linear(tint_color)

        tf_node = nt.nodes.new("ShaderNodeValue")
        tf_node.name = "CharTintFactor"
        tf_node.outputs[0].default_value = tint_factor

        af_node = nt.nodes.new("ShaderNodeValue")
        af_node.name = "CharAmbientFloor"
        af_node.outputs[0].default_value = ambient_floor

        lg_node = nt.nodes.new("ShaderNodeValue")
        lg_node.name = "CharLightGain"
        lg_node.outputs[0].default_value = light_gain

        bm_node = nt.nodes.new("ShaderNodeValue")
        bm_node.name = "CharBackMix"
        bm_node.outputs[0].default_value = back_mix

        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.location = (-160, 180)
        nt.links.new(tf_node.outputs[0], tint.inputs["Factor"])
        nt.links.new(tex.outputs["Color"], tint.inputs["A"])
        nt.links.new(tc_node.outputs[0], tint.inputs["B"])

        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

        sub_x = nt.nodes.new("ShaderNodeMath")
        sub_x.operation = "SUBTRACT"
        sub_x.inputs[1].default_value = 0.5
        nt.links.new(sep.outputs["X"], sub_x.inputs[0])

        mul_x = nt.nodes.new("ShaderNodeMath")
        mul_x.operation = "MULTIPLY"
        mul_x.inputs[1].default_value = normal_curve
        nt.links.new(sub_x.outputs["Value"], mul_x.inputs[0])

        clamp_x = nt.nodes.new("ShaderNodeClamp")
        clamp_x.inputs["Min"].default_value = -0.85
        clamp_x.inputs["Max"].default_value = 0.85
        nt.links.new(mul_x.outputs["Value"], clamp_x.inputs["Value"])

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        cross_r = nt.nodes.new("ShaderNodeVectorMath")
        cross_r.operation = "CROSS_PRODUCT"
        cross_r.inputs[0].default_value = (0.0, 0.0, 1.0)
        nt.links.new(geom.outputs["Normal"], cross_r.inputs[1])

        scale_r = nt.nodes.new("ShaderNodeVectorMath")
        scale_r.operation = "SCALE"
        nt.links.new(cross_r.outputs["Vector"], scale_r.inputs[0])
        nt.links.new(clamp_x.outputs["Result"], scale_r.inputs["Scale"])

        sub_y = nt.nodes.new("ShaderNodeMath")
        sub_y.operation = "SUBTRACT"
        sub_y.inputs[1].default_value = 0.5
        nt.links.new(sep.outputs["Y"], sub_y.inputs[0])

        mul_y = nt.nodes.new("ShaderNodeMath")
        mul_y.operation = "MULTIPLY"
        mul_y.inputs[1].default_value = 0.45
        nt.links.new(sub_y.outputs["Value"], mul_y.inputs[0])

        comb_z = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(mul_y.outputs["Value"], comb_z.inputs["Z"])

        add_n1 = nt.nodes.new("ShaderNodeVectorMath")
        add_n1.operation = "ADD"
        nt.links.new(geom.outputs["Normal"], add_n1.inputs[0])
        nt.links.new(scale_r.outputs["Vector"], add_n1.inputs[1])

        add_n2 = nt.nodes.new("ShaderNodeVectorMath")
        add_n2.operation = "ADD"
        nt.links.new(add_n1.outputs["Vector"], add_n2.inputs[0])
        nt.links.new(comb_z.outputs["Vector"], add_n2.inputs[1])

        norm_n = nt.nodes.new("ShaderNodeVectorMath")
        norm_n.operation = "NORMALIZE"
        nt.links.new(add_n2.outputs["Vector"], norm_n.inputs[0])

        diff_probe = nt.nodes.new("ShaderNodeBsdfDiffuse")
        diff_probe.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        diff_probe.inputs["Roughness"].default_value = 0.85
        nt.links.new(norm_n.outputs["Vector"], diff_probe.inputs["Normal"])

        trans_probe = nt.nodes.new("ShaderNodeBsdfTranslucent")
        trans_probe.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(geom.outputs["Normal"], trans_probe.inputs["Normal"])

        mix_probe = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(bm_node.outputs[0], mix_probe.inputs["Fac"])
        nt.links.new(diff_probe.outputs["BSDF"], mix_probe.inputs[1])
        nt.links.new(trans_probe.outputs["BSDF"], mix_probe.inputs[2])

        s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
        nt.links.new(mix_probe.outputs["Shader"], s2rgb.inputs["Shader"])

        v_gain = nt.nodes.new("ShaderNodeVectorMath")
        v_gain.operation = "SCALE"
        nt.links.new(s2rgb.outputs["Color"], v_gain.inputs[0])
        nt.links.new(lg_node.outputs[0], v_gain.inputs["Scale"])

        v_denom_s = nt.nodes.new("ShaderNodeVectorMath")
        v_denom_s.operation = "SCALE"
        v_denom_s.inputs["Scale"].default_value = rolloff
        nt.links.new(v_gain.outputs["Vector"], v_denom_s.inputs[0])

        v_denom = nt.nodes.new("ShaderNodeVectorMath")
        v_denom.operation = "ADD"
        v_denom.inputs[1].default_value = (1.0, 1.0, 1.0)
        nt.links.new(v_denom_s.outputs["Vector"], v_denom.inputs[0])

        v_comp = nt.nodes.new("ShaderNodeVectorMath")
        v_comp.operation = "DIVIDE"
        nt.links.new(v_gain.outputs["Vector"], v_comp.inputs[0])
        nt.links.new(v_denom.outputs["Vector"], v_comp.inputs[1])

        floor_vec = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(af_node.outputs[0], floor_vec.inputs["X"])
        nt.links.new(af_node.outputs[0], floor_vec.inputs["Y"])
        nt.links.new(af_node.outputs[0], floor_vec.inputs["Z"])

        v_floor = nt.nodes.new("ShaderNodeVectorMath")
        v_floor.operation = "ADD"
        nt.links.new(v_comp.outputs["Vector"], v_floor.inputs[0])
        nt.links.new(floor_vec.outputs["Vector"], v_floor.inputs[1])

        lit_mult = nt.nodes.new("ShaderNodeMix")
        lit_mult.data_type = "RGBA"
        lit_mult.blend_type = "MULTIPLY"
        lit_mult.location = (180, 140)
        lit_mult.inputs["Factor"].default_value = 1.0
        nt.links.new(tint.outputs["Result"], lit_mult.inputs["A"])
        nt.links.new(v_floor.outputs["Vector"], lit_mult.inputs["B"])
    else:
        base_brightness = float(eff_cfg.get("base_brightness", 0.92))
        diffuse_mix = float(eff_cfg.get("diffuse_mix", 0.14))

        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.location = (-160, 180)
        tint.inputs["Factor"].default_value = tint_factor
        tint.inputs["B"].default_value = hex_to_linear(tint_color)

        # Amostra sutil da iluminação 3D real da cena (Sol, poste, luminária, lanterna, sombras)
        diff_probe = nt.nodes.new("ShaderNodeBsdfDiffuse")
        diff_probe.location = (-460, -140)
        diff_probe.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        diff_probe.inputs["Roughness"].default_value = 0.85

        s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
        s2rgb.location = (-240, -140)

        light_blend = nt.nodes.new("ShaderNodeMix")
        light_blend.data_type = "RGBA"
        light_blend.blend_type = "MIX"
        light_blend.location = (-20, -80)
        light_blend.inputs["Factor"].default_value = diffuse_mix
        light_blend.inputs["A"].default_value = (base_brightness, base_brightness, base_brightness, 1.0)

        lit_mult = nt.nodes.new("ShaderNodeMix")
        lit_mult.data_type = "RGBA"
        lit_mult.blend_type = "MULTIPLY"
        lit_mult.location = (180, 140)
        lit_mult.inputs["Factor"].default_value = 1.0

        nt.links.new(tex.outputs["Color"], tint.inputs["A"])
        nt.links.new(diff_probe.outputs["BSDF"], s2rgb.inputs["Shader"])
        nt.links.new(s2rgb.outputs["Color"], light_blend.inputs["B"])
        nt.links.new(tint.outputs["Result"], lit_mult.inputs["A"])
        nt.links.new(light_blend.outputs["Result"], lit_mult.inputs["B"])

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (380, 140)
    emit.inputs["Strength"].default_value = 1.0

    shadow_thresh = nt.nodes.new("ShaderNodeMath")
    shadow_thresh.operation = "GREATER_THAN"
    shadow_thresh.location = (140, -200)
    shadow_thresh.inputs[1].default_value = 0.35

    shadow_bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    shadow_bsdf.location = (380, -200)
    shadow_bsdf.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (380, 0)

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (380, -360)

    mix_cam = nt.nodes.new("ShaderNodeMixShader")
    mix_cam.location = (600, 100)

    mix_shad = nt.nodes.new("ShaderNodeMixShader")
    mix_shad.location = (600, -140)

    mix_final = nt.nodes.new("ShaderNodeMixShader")
    mix_final.location = (800, 0)

    nt.links.new(lit_mult.outputs["Result"], emit.inputs["Color"])

    nt.links.new(tex.outputs["Alpha"], mix_cam.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_cam.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix_cam.inputs[2])

    nt.links.new(tex.outputs["Alpha"], shadow_thresh.inputs[0])
    nt.links.new(shadow_thresh.outputs["Value"], mix_shad.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_shad.inputs[1])
    nt.links.new(shadow_bsdf.outputs["BSDF"], mix_shad.inputs[2])

    nt.links.new(lp.outputs["Is Shadow Ray"], mix_final.inputs["Fac"])
    nt.links.new(mix_cam.outputs["Shader"], mix_final.inputs[1])
    nt.links.new(mix_shad.outputs["Shader"], mix_final.inputs[2])
    nt.links.new(mix_final.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_contact_shadow_material(char_id: str) -> bpy.types.Material:
    """Material procedural suave de sombra de contato sob os pés."""
    mat = bpy.data.materials.new(name=f"SombraContato_{char_id}")
    mat.surface_render_method = "BLENDED"
    mat.use_transparent_shadow = False

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-480, 0)

    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    sub.location = (-280, 0)
    sub.inputs[1].default_value = (0.5, 0.5, 0.0)

    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    mul.location = (-100, 0)
    mul.inputs[1].default_value = (2.0, 2.0, 0.0)

    length = nt.nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    length.location = (80, 0)

    mrange = nt.nodes.new("ShaderNodeMapRange")
    mrange.interpolation_type = "SMOOTHSTEP"
    mrange.clamp = True
    mrange.location = (260, 0)
    mrange.inputs["From Min"].default_value = 0.12
    mrange.inputs["From Max"].default_value = 0.96
    mrange.inputs["To Min"].default_value = 0.52
    mrange.inputs["To Max"].default_value = 0.0

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (260, -200)

    ink = nt.nodes.new("ShaderNodeEmission")
    ink.location = (260, -340)
    ink.inputs["Color"].default_value = hex_to_linear("#161021")
    ink.inputs["Strength"].default_value = 1.0

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (540, -100)

    nt.links.new(tc.outputs["Generated"], sub.inputs[0])
    nt.links.new(sub.outputs["Vector"], mul.inputs[0])
    nt.links.new(mul.outputs["Vector"], length.inputs[0])
    nt.links.new(length.outputs["Value"], mrange.inputs["Value"])
    nt.links.new(mrange.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(ink.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def create_contact_shadow(
    char_id: str,
    char_cfg: dict[str, Any],
    frames_dir: Path,
    frame_count: int,
    fps: int,
) -> bpy.types.Object:
    """Cria disco elíptico suave de contato sob os pés do personagem."""
    mesh = bpy.data.meshes.new(f"SombraContato_{char_id}_Mesh")
    bm = bmesh.new()
    hw, hd = 0.38, 0.17
    v0 = bm.verts.new((-hw, -hd, 0.0))
    v1 = bm.verts.new((hw, -hd, 0.0))
    v2 = bm.verts.new((hw, hd, 0.0))
    v3 = bm.verts.new((-hw, hd, 0.0))
    bm.faces.new((v0, v1, v2, v3))
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(f"SombraContato_{char_id}", mesh)
    obj.data.materials.append(make_contact_shadow_material(char_id))
    obj.visible_shadow = False
    bpy.context.collection.objects.link(obj)

    start_pos = tuple(char_cfg["posicao"])
    moves = [(m["inicio"], m["fim"], tuple(m["destino"])) for m in char_cfg.get("movimentos", [])]

    for f in range(1, frame_count + 1):
        t = (f - 1) / fps
        wx, wy, wz = eval_character_world_pos(start_pos, moves, t)
        anchor_file = frames_dir / f"frame_{f:04d}.json"
        foot_lift = 0.0
        if anchor_file.is_file():
            adata = json.loads(anchor_file.read_text(encoding="utf-8"))["anchors"]
            lf_z = adata["left_foot"]["local_m"][2]
            rf_z = adata["right_foot"]["local_m"][2]
            foot_lift = max(0.0, min(lf_z, rf_z))
        s = max(0.45, 1.0 - foot_lift * 1.4)
        obj.location = (wx, wy, wz + 0.006)
        obj.scale = (s, s, 1.0)
        obj.keyframe_insert(data_path="location", frame=f)
        obj.keyframe_insert(data_path="scale", frame=f)
    return obj


def create_character_billboard(
    char_cfg: dict[str, Any],
    char_lighting: dict[str, Any],
    fps: int,
    initial_camera: bpy.types.Object,
) -> tuple[bpy.types.Object, bpy.types.Constraint]:
    """Cria o plano vertical do personagem com TRACK em Z e movimento no chão."""
    cid = char_cfg["id"]
    frames_dir = Path(char_cfg["frames_dir"])
    meta = json.loads((frames_dir / "meta.json").read_text(encoding="utf-8"))

    plane_w = float(meta["plane_w"])
    plane_h = float(meta["plane_h"])
    z_bottom = float(meta["z_bottom"])
    z_top = z_bottom + plane_h
    frame_count = int(meta["frame_count"])

    mesh = bpy.data.meshes.new(f"Personagem25D_{cid}_Mesh")
    bm = bmesh.new()
    v0 = bm.verts.new((-plane_w / 2.0, 0.0, z_bottom))
    v1 = bm.verts.new((plane_w / 2.0, 0.0, z_bottom))
    v2 = bm.verts.new((plane_w / 2.0, 0.0, z_top))
    v3 = bm.verts.new((-plane_w / 2.0, 0.0, z_top))
    face = bm.faces.new((v0, v1, v2, v3))

    uv_layer = bm.loops.layers.uv.new("UVMap")
    for loop, uv in zip(face.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_layer].uv = uv
    bm.to_mesh(mesh)
    bm.free()

    rig_obj = bpy.data.objects.new(f"Personagem25D_{cid}_Rig", None)
    rig_obj.empty_display_type = "PLAIN_AXES"
    rig_obj.empty_display_size = 0.1
    bpy.context.collection.objects.link(rig_obj)

    obj = bpy.data.objects.new(f"Personagem25D_{cid}", mesh)
    obj.data.materials.append(
        make_character_material(cid, frames_dir / "frame_0001.png", frame_count, char_lighting)
    )
    obj.parent = rig_obj
    bpy.context.collection.objects.link(obj)

    start_pos = tuple(char_cfg["posicao"])
    moves = [(m["inicio"], m["fim"], tuple(m["destino"])) for m in char_cfg.get("movimentos", [])]
    for f in range(1, frame_count + 1):
        t = (f - 1) / fps
        rig_obj.location = eval_character_world_pos(start_pos, moves, t)
        rig_obj.keyframe_insert(data_path="location", frame=f)

        frame_file = frames_dir / f"frame_{f:04d}.json"
        if frame_file.is_file():
            turn_scale = json.loads(frame_file.read_text(encoding="utf-8")).get("turn_scale", [1.0, 1.0, 1.0])
        else:
            turn_scale = [1.0, 1.0, 1.0]
        obj.scale = tuple(float(v) for v in turn_scale)
        obj.keyframe_insert(data_path="scale", frame=f)

    cns = rig_obj.constraints.new(type="LOCKED_TRACK")
    cns.name = "Billboard_Z"
    cns.target = initial_camera
    cns.track_axis = "TRACK_NEGATIVE_Y"
    cns.lock_axis = "LOCK_Z"

    if char_cfg.get("pose") != "deitado":
        shadow_obj = create_contact_shadow(cid, char_cfg, frames_dir, frame_count, fps)
        apply_prop_window(shadow_obj, char_cfg.get("inicio"), char_cfg.get("fim"), fps, frame_count)
    apply_prop_window(rig_obj, char_cfg.get("inicio"), char_cfg.get("fim"), fps, frame_count)
    return rig_obj, cns


def prop_visible_frames(inicio: float | None, fim: float | None, fps: int, frame_count: int) -> tuple[int, int]:
    """First and last frame (1-based, inclusive) where a prop with a time window is visible."""
    first = 1 if inicio is None else max(1, int(math.floor(float(inicio) * fps)) + 1)
    last = frame_count if fim is None else min(frame_count, int(math.floor(float(fim) * fps)))
    return first, last


def apply_prop_window(obj: bpy.types.Object, inicio: Any, fim: Any, fps: int, frame_count: int) -> None:
    """Hide a prop outside its [inicio, fim] window, so a cup in the hand and the same cup on the
    floor never show up at the same time."""
    if inicio is None and fim is None:
        return
    first, last = prop_visible_frames(inicio, fim, fps, frame_count)
    nodes = [obj, *obj.children_recursive]
    for node in nodes:
        for frame, hidden in ((1, first > 1), (first, False), (last + 1, True)):
            if frame < 1 or frame > frame_count + 1:
                continue
            if frame == 1 and first == 1:
                hidden = False
            node.hide_render = hidden
            node.hide_viewport = hidden
            node.keyframe_insert(data_path="hide_render", frame=frame)
            node.keyframe_insert(data_path="hide_viewport", frame=frame)
        if last < first:
            node.hide_render = node.hide_viewport = True
            node.keyframe_insert(data_path="hide_render", frame=1)


def attach_prop_to_scene(
    helpers: SetHelpers,
    prop_cfg: dict[str, Any],
    char_objects: dict[str, bpy.types.Object],
    char_frames_dirs: dict[str, Path],
    frame_count: int,
) -> bpy.types.Object:
    """Instancia um prop e posiciona em uma marca ou na mão via anchors por quadro."""
    prop_obj = build_prop(helpers, prop_cfg)
    anexo = prop_cfg["anexo"]
    rot_base = [math.radians(a) for a in anexo.get("rotacao_graus", [0.0, 0.0, 0.0])]
    offset = tuple(anexo.get("offset", [0.0, 0.0, 0.0]))

    if anexo["tipo"] == "marca":
        prop_obj.location = tuple(anexo["posicao"])
        prop_obj.rotation_euler = Euler(rot_base, "XYZ")
        return prop_obj

    cid = anexo["personagem"]
    hand_key = anexo["mao"]
    char_obj = char_objects[cid]
    frames_dir = char_frames_dirs[cid]
    prop_obj.parent = char_obj

    # Para caneca/garrafa/vaso, amortece a inclinação do pulso para manter aparência natural.
    modelo = prop_cfg.get("modelo") or ""
    rot_damp = 0.25 if modelo in ("caneca", "garrafa", "vaso") else 0.75
    prop_scale = float(prop_cfg.get("escala", 1.0))

    # Garante profundidade Y suficiente para o prop não atravessar o plano y=0 quando está atrás ou à frente.
    half_depth_y = 0.0
    for child in prop_obj.children:
        if child.type == "MESH":
            for corner in child.bound_box:
                local_pt = child.matrix_local @ Vector(corner)
                half_depth_y = max(half_depth_y, abs(local_pt.y) * prop_scale)
    depth_mult = max(1.0, (half_depth_y + 0.008) / 0.06) if half_depth_y > 0.0 else max(1.0, prop_scale)

    frame_jsons = [
        json.loads((frames_dir / f"frame_{f:04d}.json").read_text(encoding="utf-8"))
        for f in range(1, frame_count + 1)
    ]
    has_anchor_depth = any(
        abs(float(fj["anchors"][hand_key]["local_m"][1])) > 1e-6 for fj in frame_jsons
    )

    for f, frame_json in enumerate(frame_jsons, start=1):
        anchor = frame_json["anchors"][hand_key]
        lx, ly, lz = (float(v) for v in anchor["local_m"])
        if not has_anchor_depth:
            ly = 0.06 if frame_json.get("view") == "back" else -0.032
        turn_scale = frame_json.get("turn_scale", [1.0, 1.0, 1.0])
        sx, sz = float(turn_scale[0]), float(turn_scale[2])
        rot_deg = float(anchor["rotation_deg"])
        # Segue o squash de giro no plano X/Z e posiciona em frente (-Y) ou atrás (+Y) conforme vista/mão.
        prop_obj.location = (lx * sx + offset[0], ly * depth_mult + offset[1], lz * sz + offset[2])
        prop_obj.rotation_euler = Euler(
            (rot_base[0], rot_base[1] + math.radians(rot_deg * rot_damp), rot_base[2]), "XYZ"
        )
        prop_obj.keyframe_insert(data_path="location", frame=f)
        prop_obj.keyframe_insert(data_path="rotation_euler", frame=f)
    return prop_obj


def _is_speaking_at(char_cfg: dict[str, Any], t: float) -> bool:
    for a in char_cfg.get("acoes", ()):
        if a.get("acao") != "falar":
            continue
        tempo = float(a.get("tempo", 0.0))
        dur = float(a["duracao"]) if a.get("duracao") is not None else 1.6
        if tempo - 1e-6 <= t <= tempo + dur + 1e-6:
            return True
    return False


def build_shot_cameras(
    cameras_cfg: list[dict[str, Any]],
    limits_cfg: dict[str, Any],
    char_configs: dict[str, dict[str, Any]],
    frame_count: int,
    fps: int,
    prop_configs: list[dict[str, Any]] | None = None,
) -> list[tuple[int, int, bpy.types.Object]]:
    """Cria uma câmera animada por plano (shot) com DOF keyframed e retorna intervalos de quadros."""
    limits = CameraLimits(
        x=tuple(limits_cfg["x"]),
        y=tuple(limits_cfg["y"]),
        z=tuple(limits_cfg["z"]),
        lens=tuple(limits_cfg["lens"]),
    )

    def char_pos_at(cid: str, t: float) -> tuple[float, float, float]:
        cfg = char_configs[cid]
        moves = [(m["inicio"], m["fim"], tuple(m["destino"])) for m in cfg.get("movimentos", [])]
        return eval_character_world_pos(tuple(cfg["posicao"]), moves, t)

    prop_positions = {
        p["id"]: tuple(float(v) for v in p["anexo"]["posicao"])
        for p in (prop_configs or [])
        if isinstance(p.get("anexo"), dict) and p["anexo"].get("tipo") == "marca"
    }

    shots_out: list[tuple[int, int, bpy.types.Object]] = []
    for idx, shot in enumerate(cameras_cfg):
        cam_data = bpy.data.cameras.new(name=f"Camera_Shot_{idx}")
        cam_data.clip_start = 0.08
        cam_data.clip_end = 80.0
        cam = bpy.data.objects.new(f"Camera_Shot_{idx}", cam_data)
        bpy.context.collection.objects.link(cam)

        target = bpy.data.objects.new(f"CameraTarget_Shot_{idx}", None)
        bpy.context.collection.objects.link(target)
        track = cam.constraints.new(type="TRACK_TO")
        track.target = target
        track.track_axis = "TRACK_NEGATIVE_Z"
        track.up_axis = "UP_Y"

        inicio = float(shot["inicio"])
        fim = float(shot["fim"])
        f_start = max(1, int(math.floor(inicio * fps)) + 1)
        f_end = min(frame_count, int(math.ceil(fim * fps)))
        if idx == len(cameras_cfg) - 1:
            f_end = frame_count
        if f_end < f_start:
            f_end = f_start

        span = max(1e-6, fim - inicio)
        alvo_cid = shot.get("alvo_personagem")
        target_start = char_pos_at(alvo_cid, inicio) if (alvo_cid and alvo_cid in char_configs) else None
        dof_enabled = bool(shot.get("dof", True))
        fstop_override = float(shot["fstop"]) if shot.get("fstop") is not None else None
        shot_fstop_set = False

        for f in range(f_start, f_end + 1):
            t = min(fim, max(inicio, (f - 1) / fps))
            progress = max(0.0, min(1.0, (t - inicio) / span))
            target_now = char_pos_at(alvo_cid, t) if (alvo_cid and alvo_cid in char_configs) else None
            pos, tgt, lens = evaluate_shot_pose(
                movimento=shot["movimento"],
                posicao=tuple(shot["posicao"]),
                alvo=tuple(shot["alvo"]),
                lens=float(shot["lens"]),
                progress=progress,
                limits=limits,
                intensidade=float(shot.get("intensidade", 0.35)),
                angulo_graus=float(shot.get("angulo_graus", 18.0)),
                deslocamento=tuple(shot["deslocamento"]) if shot.get("deslocamento") else None,
                posicao_final=tuple(shot["posicao_final"]) if shot.get("posicao_final") else None,
                alvo_final=tuple(shot["alvo_final"]) if shot.get("alvo_final") else None,
                target_start=target_start,
                target_now=target_now,
            )
            cam.location = pos
            target.location = tgt
            cam_data.lens = lens
            cam.keyframe_insert(data_path="location", frame=f)
            target.keyframe_insert(data_path="location", frame=f)
            cam_data.keyframe_insert(data_path="lens", frame=f)

            char_states = {
                cid: (char_pos_at(cid, t), float(cfg.get("height", 1.0)), _is_speaking_at(cfg, t))
                for cid, cfg in char_configs.items()
            }
            use_dof, fstop, focus_dist = compute_shot_dof(
                cam_pos=pos,
                cam_tgt=tgt,
                lens=lens,
                preset=shot.get("preset"),
                alvo_personagem=alvo_cid,
                char_states=char_states,
                prop_positions=prop_positions,
                dof_enabled=dof_enabled,
                fstop_override=fstop_override,
            )
            if not shot_fstop_set:
                cam_data.dof.use_dof = use_dof
                cam_data.dof.aperture_fstop = fstop
                shot_fstop_set = True
            if use_dof:
                cam_data.dof.focus_distance = focus_dist
                cam_data.dof.keyframe_insert(data_path="focus_distance", frame=f)

        shots_out.append((f_start, f_end, cam))
    return shots_out


def configure_render(
    *,
    width: int,
    height: int,
    fps: int,
    frame_count: int,
    preview: bool,
    file_format: str = "PNG",
    preset_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frame_count
    scene.render.image_settings.file_format = file_format
    if file_format == "JPEG":
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.quality = 90
    else:
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.compression = 1
    scene.render.use_sequencer = False

    eevee_cfg = (preset_cfg or {}).get("eevee") or {}
    default_samples = 12 if preview else 16
    scene.eevee.taa_render_samples = int(
        eevee_cfg.get("preview_samples", default_samples) if preview else eevee_cfg.get("samples", default_samples)
    )
    scene.eevee.use_shadows = True

    setup_volumetrics(preset_cfg or {}, preview=preview)
    return setup_compositor(preset_cfg or {})


def render_set_preview(job: dict[str, Any]) -> None:
    """Renderiza preview.jpg da câmera 'aberto' para um set."""
    clear_scene()
    set_cfg = job["set"]
    preset_cfg = job["preset_cfg"]
    helpers = SetHelpers(
        ink_hex=set_cfg["paleta"].get("ink", INK_HEX),
        shading_cfg=preset_cfg.get("shading"),
    )
    load_set_geometry(helpers, set_cfg, preset_cfg)
    setup_lighting(preset_cfg)

    cam_cfg = job["camera"]
    cam_data = bpy.data.cameras.new("PreviewCamera")
    cam_data.lens = float(cam_cfg["lens"])
    cam = bpy.data.objects.new("PreviewCamera", cam_data)
    cam.location = tuple(cam_cfg["posicao"])
    direction = (Vector(cam_cfg["alvo"]) - Vector(cam_cfg["posicao"])).normalized()
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam)
    bpy.context.scene.camera = cam

    configure_render(
        width=int(job.get("width", 540)),
        height=int(job.get("height", 960)),
        fps=15,
        frame_count=1,
        preview=True,
        file_format="JPEG",
        preset_cfg=preset_cfg,
    )
    out_path = Path(job["output_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.frame_set(1)
    bpy.context.scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_scene_job(job: dict[str, Any]) -> None:
    clear_scene()
    set_cfg = job["set"]
    preset_cfg = job["preset_cfg"]
    extra_presets = [
        c["shot_lighting"]
        for c in job.get("cameras", [])
        if isinstance(c, dict) and isinstance(c.get("shot_lighting"), dict)
    ]
    helpers = SetHelpers(
        ink_hex=set_cfg["paleta"].get("ink", INK_HEX),
        shading_cfg=preset_cfg.get("shading"),
    )
    load_set_geometry(helpers, set_cfg, preset_cfg)
    lighting_rig = setup_lighting(preset_cfg, extra_presets=extra_presets)

    fps = int(job["fps"])
    frame_count = int(job["frame_count"])
    width = int(job["width"])
    height = int(job["height"])
    preview = bool(job.get("preview", False))

    char_configs = {c["id"]: c for c in job["personagens"]}
    shots = build_shot_cameras(
        job["cameras"],
        set_cfg["limites_camera"],
        char_configs,
        frame_count,
        fps,
        prop_configs=job.get("objetos", []),
    )
    shot_configs = [
        (c.get("shot_lighting") if isinstance(c, dict) and isinstance(c.get("shot_lighting"), dict) else preset_cfg)
        for c in job["cameras"]
    ]
    first_cam = shots[0][2]
    bpy.context.scene.camera = first_cam

    char_lighting = preset_cfg.get(
        "character_lighting",
        {"tint_color": "#FFF2DE", "tint_factor": 0.18, "base_brightness": 0.92, "diffuse_mix": 0.14},
    )
    char_objects: dict[str, bpy.types.Object] = {}
    char_materials: dict[str, bpy.types.Material] = {}
    char_constraints: list[bpy.types.Constraint] = []
    char_frames_dirs: dict[str, Path] = {}
    for ccfg in job["personagens"]:
        cid = ccfg["id"]
        obj, cns = create_character_billboard(ccfg, char_lighting, fps, first_cam)
        char_objects[cid] = obj
        mat = bpy.data.materials.get(f"Personagem25D_{cid}")
        if mat is not None:
            char_materials[cid] = mat
        char_constraints.append(cns)
        char_frames_dirs[cid] = Path(ccfg["frames_dir"])

    for pcfg in job.get("objetos", []):
        prop_obj = attach_prop_to_scene(helpers, pcfg, char_objects, char_frames_dirs, frame_count)
        apply_prop_window(prop_obj, pcfg.get("inicio"), pcfg.get("fim"), fps, frame_count)

    comp_handles = configure_render(
        width=width,
        height=height,
        fps=fps,
        frame_count=frame_count,
        preview=preview,
        preset_cfg=preset_cfg,
    )

    out_dir = Path(job["render_frames_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("frame_*.png"):
        old.unlink()

    scene = bpy.context.scene
    frame_times: list[float] = []
    t_total_0 = time.perf_counter()

    def active_shot_for_frame(fnum: int) -> tuple[bpy.types.Object, dict[str, Any]]:
        for (f0, f1, cam_obj), scfg in zip(shots, shot_configs):
            if f0 <= fnum <= f1:
                return cam_obj, scfg
        return shots[-1][2], shot_configs[-1]

    for frame_num in range(1, frame_count + 1):
        cam_obj, active_shot_cfg = active_shot_for_frame(frame_num)
        scene.camera = cam_obj
        for cns in char_constraints:
            cns.target = cam_obj
        scene.frame_set(frame_num)
        apply_frame_lighting(
            t=(frame_num - 1) / fps,
            shot_cfg=active_shot_cfg,
            rig=lighting_rig,
            char_materials=char_materials,
            comp_handles=comp_handles,
        )
        scene.render.filepath = str(out_dir / f"frame_{frame_num:04d}.png")
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        frame_times.append(time.perf_counter() - t0)

    total_s = time.perf_counter() - t_total_0
    avg_s = sum(frame_times) / max(1, len(frame_times))
    stats = {
        "scene_id": job.get("scene_id", "cena"),
        "frame_count": frame_count,
        "width": width,
        "height": height,
        "fps": fps,
        "preview": preview,
        "total_render_s": round(total_s, 3),
        "avg_frame_s": round(avg_s, 4),
        "min_frame_s": round(min(frame_times) if frame_times else 0.0, 4),
        "max_frame_s": round(max(frame_times) if frame_times else 0.0, 4),
    }
    Path(job["stats_path"]).write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[scene3d:{stats['scene_id']}] {frame_count} quadros ({width}x{height}@{fps}fps) "
        f"em {total_s:.2f}s | média={avg_s:.3f}s/quadro"
    )


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Renderizador fixo Blender do motor Cena 3D.")
    parser.add_argument("--job", required=True, help="Caminho para o arquivo JSON do job.")
    args = parser.parse_args(argv)

    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    if job.get("mode") == "set_preview":
        render_set_preview(job)
    else:
        render_scene_job(job)


if __name__ == "__main__":
    main()
