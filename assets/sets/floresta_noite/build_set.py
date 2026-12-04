"""Construtor procedural do set 'floresta_noite' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta floresta noturna genérica: trilha plana, árvores, poste-lampião e canto antigo de pedra."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    sky_cfg = emissive_cfg.get("sky", {"color": "#0F172B", "strength": 0.85})
    moon_cfg = emissive_cfg.get("moon", {"color": "#E6F0FF", "strength": 2.1})
    lan_cfg = emissive_cfg.get("lantern_glass", {"color": "#FFE09E", "strength": 2.6})

    mats = {
        "ground": helpers.make_toon_material("Floresta_Chao", *paleta["ground"]),
        "path": helpers.make_toon_material("Floresta_Trilha", *paleta["path"]),
        "trunk": helpers.make_toon_material("Floresta_Tronco", *paleta["trunk"]),
        "foliage": helpers.make_toon_material("Floresta_Copa", *paleta["foliage"]),
        "stone": helpers.make_toon_material("Floresta_Pedra", *paleta["stone"]),
        "iron": helpers.make_toon_material("Floresta_Ferro", *paleta["iron"]),
        "wood_post": helpers.make_toon_material("Floresta_Poste", *paleta["wood_post"]),
        "moss": helpers.make_toon_material("Floresta_Musgo", *paleta["moss"]),
        "sky": helpers.make_emissive_material("Floresta_Ceu", sky_cfg["color"], strength=float(sky_cfg["strength"])),
        "moon": helpers.make_emissive_material("Floresta_Lua", moon_cfg["color"], strength=float(moon_cfg["strength"])),
        "lantern_glass": helpers.make_emissive_material("Floresta_Lampiao", lan_cfg["color"], strength=float(lan_cfg["strength"])),
    }

    # 1. Chão plano (z = 0.0 para apoio exato dos personagens) + trilha de terra e pedras planas
    helpers.make_box("Chao_Floresta", (14.0, 12.0, 0.14), (0.0, 0.8, -0.07), mats["ground"], bevel=0.0, outline=False)
    for idx, (px, py, sx, sy, ang) in enumerate((
        (-0.20, -1.85, 1.35, 1.30, 0.08),
        (-0.26, -0.65, 1.45, 1.35, -0.05),
        (-0.32, 0.55, 1.35, 1.35, 0.12),
        (-0.22, 1.75, 1.30, 1.35, -0.10),
    )):
        helpers.make_box(f"Trilha_{idx}", (sx, sy, 0.006), (px, py, 0.002), mats["path"], bevel=0.002, rotation=(0, 0, ang), outline=False)

    # 2. Céu e Lua
    helpers.make_box("Ceu_Fundo", (20.0, 0.1, 12.0), (0.0, 7.2, 4.6), mats["sky"], bevel=0.0, outline=False, cast_shadow=False)
    if float(moon_cfg["strength"]) > 0.05:
        helpers.make_cylinder("Lua", 0.36, 0.36, 0.04, (-0.55, 6.4, 4.85), mats["moon"], segments=28, rotation=(math.radians(90), 0, 0), outline=False, cast_shadow=False)

    # 3. Árvores estilizadas (tronco + camadas cônicas)
    trees = (
        (-1.85, 0.85, 3.8, 0.16, 0.85),
        (-1.55, 2.35, 4.4, 0.18, 0.98),
        (-0.55, 3.15, 4.6, 0.19, 1.02),
        (0.65, 3.30, 4.2, 0.17, 0.94),
        (1.95, 2.40, 4.5, 0.18, 1.00),
        (2.15, 0.55, 3.7, 0.15, 0.82),
        (-2.25, -0.45, 3.5, 0.14, 0.78),
    )
    for idx, (tx, ty, h, r, cr) in enumerate(trees):
        helpers.make_cylinder(f"Arvore_Tronco_{idx}", r * 1.15, r * 0.72, h * 0.48, (tx, ty, h * 0.24), mats["trunk"], segments=12, outline_thickness=0.010)
        for layer_i, (z_frac, rad_m, ch) in enumerate(((0.48, 1.0, 1.35), (0.68, 0.78, 1.20), (0.86, 0.54, 1.05))):
            helpers.make_cylinder(
                f"Arvore_Copa_{idx}_{layer_i}",
                cr * rad_m,
                0.04,
                ch,
                (tx, ty, h * z_frac),
                mats["foliage"],
                segments=14,
                outline_thickness=0.011,
            )

    # 4. Poste de madeira com lampião à esquerda da trilha
    lx, ly = -1.06, -0.78
    helpers.make_cylinder("Poste_Mad", 0.065, 0.052, 2.35, (lx, ly, 1.175), mats["wood_post"], segments=10, outline_thickness=0.008)
    helpers.make_box("Poste_Braco", (0.38, 0.05, 0.05), (lx + 0.16, ly + 0.06, 2.28), mats["wood_post"], bevel=0.005, rotation=(0, math.radians(-10), math.radians(15)), outline_thickness=0.006)
    helpers.make_box("Lampiao_Corpo", (0.14, 0.14, 0.20), (lx + 0.30, ly + 0.10, 2.12), mats["lantern_glass"], bevel=0.006, outline_thickness=0.006, cast_shadow=False)
    helpers.make_cylinder("Lampiao_Chapeu", 0.14, 0.03, 0.09, (lx + 0.30, ly + 0.10, 2.25), mats["iron"], segments=8, outline_thickness=0.006)

    # 5. Canto antigo de pedra à direita (muro baixo, grade de ferro e três lápides genéricas)
    helpers.make_box("Muro_Pedra_Base", (1.45, 0.24, 0.42), (1.35, 1.35, 0.21), mats["stone"], bevel=0.014, rotation=(0, 0, math.radians(-16)), outline_thickness=0.009)
    helpers.make_box("Muro_Pilar_E", (0.28, 0.28, 0.72), (0.68, 1.16, 0.36), mats["stone"], bevel=0.012, outline_thickness=0.009)
    helpers.make_box("Muro_Pilar_D", (0.28, 0.28, 0.72), (1.98, 1.54, 0.36), mats["stone"], bevel=0.012, outline_thickness=0.009)
    for gx_off in (-0.36, -0.18, 0.0, 0.18, 0.36):
        helpers.make_cylinder(f"Grade_{gx_off}", 0.016, 0.012, 0.42, (1.35 + gx_off, 1.35 + gx_off * 0.28, 0.62), mats["iron"], segments=8, outline_thickness=0.004)
    helpers.make_box("Grade_Barra", (1.05, 0.03, 0.035), (1.35, 1.35, 0.76), mats["iron"], bevel=0.003, rotation=(0, 0, math.radians(-16)), outline_thickness=0.005)

    for idx, (sx, sy, h, tilt_y, tilt_z) in enumerate((
        (1.06, 0.68, 0.68, 0.06, -0.22),
        (1.48, 0.92, 0.80, -0.05, -0.35),
        (1.76, 0.48, 0.56, 0.08, -0.12),
    )):
        helpers.make_box(f"Lapide_{idx}", (0.34, 0.11, h), (sx, sy, h * 0.5), mats["stone"], bevel=0.018, rotation=(0.0, tilt_y, tilt_z), outline_thickness=0.008)
        helpers.make_box(f"Lapide_Musgo_{idx}", (0.30, 0.13, 0.08), (sx, sy, 0.04), mats["moss"], bevel=0.010, rotation=(0.0, 0.0, tilt_z), outline_thickness=0.005)

    # 6. Arbustos / pedras decorativas nas bordas
    for idx, (rx, ry, rad) in enumerate(((-1.35, 0.65, 0.22), (-1.52, 1.45, 0.26), (1.12, -0.68, 0.18))):
        helpers.make_sphere(f"Arbusto_{idx}", rad, (rx, ry, rad * 0.65), mats["moss"], segments=12, rings=8, outline_thickness=0.007)

    # 7. Props opcionais por variação
    if "pedras_trilha" in opt_set:
        for idx, (px, py, r) in enumerate(((0.18, -0.85, 0.09), (0.24, 0.22, 0.11), (-0.72, -0.18, 0.08))):
            helpers.make_sphere(f"PedraTrilha_{idx}", r, (px, py, r * 0.45), mats["stone"], segments=10, rings=7, outline_thickness=0.005)
    if "tocha_muro" in opt_set:
        helpers.make_cylinder("Tocha_Haste", 0.025, 0.020, 0.34, (0.68, 1.16, 0.86), mats["wood_post"], segments=10, outline_thickness=0.004)
        helpers.make_sphere("Tocha_Chama", 0.065, (0.68, 1.16, 1.06), mats["lantern_glass"], segments=10, rings=8, outline=False, cast_shadow=False)
    if "tronco_caido" in opt_set:
        helpers.make_cylinder("Tronco_Caido", 0.14, 0.12, 1.15, (-1.28, 1.25, 0.12), mats["trunk"], segments=12, rotation=(math.radians(90), 0, math.radians(38)), outline_thickness=0.007)
    if "cerca_extra" in opt_set:
        helpers.make_box("Cerca_Madeira", (0.95, 0.08, 0.56), (-1.38, 0.12, 0.28), mats["wood_post"], bevel=0.006, rotation=(0, 0, math.radians(78)), outline_thickness=0.006)
