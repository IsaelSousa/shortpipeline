"""Construtores de objetos de cena (procedurais e glTF) no Blender para o Cena 3D."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import bpy
from mathutils import Euler


def _hex_tint_variants(hex_color: str) -> tuple[str, str, str]:
    """Deriva sombra, meio-tom e brilho a partir de uma cor hex sRGB."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "D65D45"
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))

    def clamp_hex(rv: float, gv: float, bv: float) -> str:
        return "#{:02X}{:02X}{:02X}".format(
            max(0, min(255, round(rv))),
            max(0, min(255, round(gv))),
            max(0, min(255, round(bv))),
        )

    shadow = clamp_hex(r * 0.65, g * 0.65, b * 0.65)
    mid = clamp_hex(r, g, b)
    high = clamp_hex(r + (255 - r) * 0.30, g + (255 - g) * 0.30, b + (255 - b) * 0.30)
    return shadow, mid, high


def _attach_part(part: bpy.types.Object, parent: bpy.types.Object) -> bpy.types.Object:
    part.parent = parent
    return part


def build_prop(helpers: Any, prop_cfg: dict[str, Any]) -> bpy.types.Object:
    """Cria um objeto de cena procedural ou importa glTF, retornando o nó raiz."""
    prop_id = prop_cfg["id"]
    tipo = prop_cfg["tipo"]
    escala = float(prop_cfg.get("escala", 1.0))
    cor = prop_cfg.get("cor", "#D65D45")

    root = bpy.data.objects.new(f"Prop_{prop_id}", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.08
    bpy.context.collection.objects.link(root)

    if tipo == "gltf":
        filepath = Path(prop_cfg["arquivo"])
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(filepath))
        imported = [obj for obj in bpy.data.objects if obj not in before]
        for obj in imported:
            if obj.parent is None:
                obj.parent = root
            if obj.type == "MESH":
                helpers.apply_outline(obj, thickness=0.006)
        root.scale = (escala, escala, escala)
        return root

    modelo = prop_cfg["modelo"]
    shadow_hex, mid_hex, high_hex = _hex_tint_variants(cor)
    main_mat = helpers.make_toon_material(f"PropMat_{prop_id}", shadow_hex, mid_hex, high_hex)

    if modelo == "caneca":
        coffee_mat = helpers.make_toon_material(f"PropMat_{prop_id}_Cafe", "#1F120C", "#362016", "#4D2F20")
        body = helpers.make_cylinder(
            f"{prop_id}_Corpo", 0.048, 0.052, 0.115, (0.0, 0.0, 0.058),
            main_mat, segments=22, outline_thickness=0.0045,
        )
        _attach_part(body, root)
        coffee = helpers.make_cylinder(
            f"{prop_id}_Cafe", 0.043, 0.043, 0.008, (0.0, 0.0, 0.106),
            coffee_mat, segments=20, outline=False,
        )
        _attach_part(coffee, root)
        # Alça lateral em formato C (3 segmentos conectados)
        for name, size, loc, rot in (
            ("Alca_Sup", (0.036, 0.014, 0.014), (0.058, 0.0, 0.088), (0.0, 0.0, 0.0)),
            ("Alca_Vert", (0.014, 0.014, 0.056), (0.072, 0.0, 0.058), (0.0, 0.0, 0.0)),
            ("Alca_Inf", (0.036, 0.014, 0.014), (0.058, 0.0, 0.028), (0.0, 0.0, 0.0)),
        ):
            h_part = helpers.make_box(
                f"{prop_id}_{name}", size, loc, main_mat,
                bevel=0.003, rotation=rot, outline_thickness=0.0035,
            )
            _attach_part(h_part, root)

    elif modelo == "lanterna":
        dark_mat = helpers.make_toon_material(f"PropMat_{prop_id}_Corpo", "#1E222B", "#343B4A", "#4F596E")
        lens_mat = helpers.make_emissive_material(f"PropMat_{prop_id}_Lente", "#FFF4BD", strength=3.0)
        # Orientada para frente/esquerda (-Y local = direção da câmera, então apontamos para +X/-Y diagonal)
        grip = helpers.make_cylinder(
            f"{prop_id}_Punho", 0.026, 0.028, 0.17, (0.0, 0.0, 0.0),
            main_mat, segments=18, rotation=(math.radians(90), 0.0, math.radians(-20)),
            outline_thickness=0.0045,
        )
        _attach_part(grip, root)
        head = helpers.make_cylinder(
            f"{prop_id}_Cabeca", 0.029, 0.046, 0.058, (-0.036, -0.098, 0.0),
            dark_mat, segments=20, rotation=(math.radians(90), 0.0, math.radians(-20)),
            outline_thickness=0.0045,
        )
        _attach_part(head, root)
        lens = helpers.make_cylinder(
            f"{prop_id}_Lente", 0.040, 0.040, 0.008, (-0.046, -0.125, 0.0),
            lens_mat, segments=20, rotation=(math.radians(90), 0.0, math.radians(-20)),
            outline=False, cast_shadow=False,
        )
        _attach_part(lens, root)
        if prop_cfg.get("luz_ativa", True):
            spot_data = bpy.data.lights.new(name=f"{prop_id}_Feixe", type="SPOT")
            spot_data.energy = 85.0
            spot_data.color = helpers.hex_to_linear("#FFEBC2")[:3]
            spot_data.spot_size = math.radians(46.0)
            spot_data.spot_blend = 0.45
            spot_data.shadow_soft_size = 0.08
            spot = bpy.data.objects.new(f"{prop_id}_Feixe", spot_data)
            spot.location = (-0.055, -0.145, 0.0)
            spot.rotation_euler = Euler((math.radians(82), 0.0, math.radians(-20)), "XYZ")
            bpy.context.collection.objects.link(spot)
            _attach_part(spot, root)

    elif modelo == "livro":
        pages_mat = helpers.make_toon_material(f"PropMat_{prop_id}_Paginas", "#B5AC99", "#E8DFCB", "#FAF3E3")
        cover = helpers.make_box(
            f"{prop_id}_Capa", (0.18, 0.24, 0.034), (0.0, 0.0, 0.017),
            main_mat, bevel=0.004, outline_thickness=0.0045,
        )
        pages = helpers.make_box(
            f"{prop_id}_Paginas", (0.165, 0.225, 0.026), (0.006, 0.0, 0.017),
            pages_mat, bevel=0.002, outline=False,
        )
        _attach_part(cover, root)
        _attach_part(pages, root)

    elif modelo == "caixa":
        tape_mat = helpers.make_toon_material(f"PropMat_{prop_id}_Fita", "#8A775C", "#C9B08B", "#E6CFA8")
        box = helpers.make_box(
            f"{prop_id}_Caixa", (0.28, 0.22, 0.20), (0.0, 0.0, 0.10),
            main_mat, bevel=0.008, outline_thickness=0.006,
        )
        tape = helpers.make_box(
            f"{prop_id}_Fita", (0.284, 0.048, 0.204), (0.0, 0.0, 0.10),
            tape_mat, bevel=0.002, outline=False,
        )
        _attach_part(box, root)
        _attach_part(tape, root)

    elif modelo == "celular":
        screen_mat = helpers.make_emissive_material(f"PropMat_{prop_id}_Tela", "#B5ECFF", strength=1.7)
        case = helpers.make_box(
            f"{prop_id}_Corpo", (0.076, 0.012, 0.156), (0.0, 0.0, 0.078),
            main_mat, bevel=0.003, outline_thickness=0.0035,
        )
        screen = helpers.make_box(
            f"{prop_id}_Tela", (0.066, 0.004, 0.142), (0.0, -0.005, 0.078),
            screen_mat, bevel=0.001, outline=False, cast_shadow=False,
        )
        _attach_part(case, root)
        _attach_part(screen, root)

    elif modelo == "garrafa":
        cap_mat = helpers.make_toon_material(f"PropMat_{prop_id}_Tampa", "#7A2E2E", "#BD4848", "#E06B6B")
        body = helpers.make_cylinder(
            f"{prop_id}_Corpo", 0.042, 0.042, 0.16, (0.0, 0.0, 0.08),
            main_mat, segments=18, outline_thickness=0.0045,
        )
        neck = helpers.make_cylinder(
            f"{prop_id}_Gargalo", 0.040, 0.017, 0.065, (0.0, 0.0, 0.19),
            main_mat, segments=18, outline_thickness=0.004,
        )
        cap = helpers.make_cylinder(
            f"{prop_id}_Tampa", 0.019, 0.019, 0.022, (0.0, 0.0, 0.232),
            cap_mat, segments=16, outline_thickness=0.0035,
        )
        for p in (body, neck, cap):
            _attach_part(p, root)

    elif modelo == "vaso":
        leaf_mat = helpers.make_toon_material(f"PropMat_{prop_id}_Folha", "#2D593A", "#488A5B", "#6BB37E")
        pot = helpers.make_cylinder(
            f"{prop_id}_Vaso", 0.08, 0.11, 0.18, (0.0, 0.0, 0.09),
            main_mat, segments=18, outline_thickness=0.005,
        )
        _attach_part(pot, root)
        for idx, (dx, dy, tilt) in enumerate(((0.0, 0.0, 0.1), (-0.05, 0.03, 0.45), (0.05, -0.03, -0.4))):
            leaf = helpers.make_box(
                f"{prop_id}_Folha_{idx}", (0.06, 0.018, 0.18), (dx, dy, 0.25),
                leaf_mat, bevel=0.005, rotation=(tilt, 0.0, idx * 1.1), outline_thickness=0.004,
            )
            _attach_part(leaf, root)

    root.scale = (escala, escala, escala)
    return root
