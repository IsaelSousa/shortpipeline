"""Construtor procedural do set 'rua_noite' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta a rua urbana: calçada, asfalto, faixa, prédios, poste de luz, banco e hidrante."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    sky_cfg = emissive_cfg.get("sky", {"color": "#111A33", "strength": 0.85})
    moon_cfg = emissive_cfg.get("moon", {"color": "#E6F0FF", "strength": 2.0})
    globe_cfg = emissive_cfg.get("lamp_globe", {"color": "#FFE09E", "strength": 2.6})
    win_lit_cfg = emissive_cfg.get("window_lit", {"color": "#FFD385", "strength": 1.75})
    win_dark_cfg = emissive_cfg.get("window_dark", {"color": "#1F2A40", "strength": 0.45})

    mats = {
        "asphalt": helpers.make_toon_material("Rua_Asfalto", *paleta["asphalt"]),
        "sidewalk": helpers.make_toon_material("Rua_Calcada", *paleta["sidewalk"]),
        "curb": helpers.make_toon_material("Rua_MeioFio", *paleta["curb"]),
        "building_a": helpers.make_toon_material("Rua_PredioA", *paleta["building_a"]),
        "building_b": helpers.make_toon_material("Rua_PredioB", *paleta["building_b"]),
        "building_c": helpers.make_toon_material("Rua_PredioC", *paleta["building_c"]),
        "awning": helpers.make_toon_material("Rua_Toldo", *paleta["awning"]),
        "trim": helpers.make_toon_material("Rua_Moldura", *paleta["trim"]),
        "lamp_post": helpers.make_toon_material("Rua_Poste", *paleta["lamp_post"]),
        "bench_wood": helpers.make_toon_material("Rua_BancoMadeira", *paleta["bench_wood"]),
        "hydrant": helpers.make_toon_material("Rua_Hidrante", *paleta["hydrant"]),
        "trash_bin": helpers.make_toon_material("Rua_Lixeira", *paleta["trash_bin"]),
        "stripe": helpers.make_toon_material("Rua_Faixa", *paleta["stripe"]),
        "sky": helpers.make_emissive_material("Rua_Ceu", sky_cfg["color"], strength=float(sky_cfg["strength"])),
        "moon": helpers.make_emissive_material("Rua_Lua", moon_cfg["color"], strength=float(moon_cfg["strength"])),
        "lamp_globe": helpers.make_emissive_material(
            "Rua_PosteGlobo", globe_cfg["color"], strength=float(globe_cfg["strength"])
        ),
        "window_lit": helpers.make_emissive_material(
            "Rua_JanelaAcesa", win_lit_cfg["color"], strength=float(win_lit_cfg["strength"])
        ),
        "window_dark": helpers.make_emissive_material(
            "Rua_JanelaApagada", win_dark_cfg["color"], strength=float(win_dark_cfg["strength"])
        ),
    }

    # 1. Calçada (z = 0.0 no topo) + meio-fio + asfalto
    helpers.make_box("Calcada", (10.0, 3.6, 0.16), (0.0, 0.45, -0.08), mats["sidewalk"], bevel=0.0, outline=False)
    for i in range(-5, 6):
        helpers.make_box(
            f"Junta_Calcada_{i}", (0.015, 3.4, 0.002), (i * 0.85, 0.45, 0.001),
            mats["curb"], bevel=0.0, outline=False,
        )
    helpers.make_box(
        "MeioFio", (10.0, 0.16, 0.18), (0.0, -1.35, -0.07),
        mats["curb"], bevel=0.012, outline=True, outline_thickness=0.007,
    )
    helpers.make_box("Asfalto", (12.0, 6.0, 0.12), (0.0, -4.35, -0.17), mats["asphalt"], bevel=0.0, outline=False)

    # Faixa de pedestres em primeiro plano
    for i in range(-3, 4):
        helpers.make_box(
            f"Faixa_Pedestre_{i}", (0.34, 1.15, 0.004), (0.20 + i * 0.68, -2.25, -0.108),
            mats["stripe"], bevel=0.0, outline=False,
        )

    # 2. Céu de fundo e Lua
    helpers.make_box(
        "Ceu_Fundo", (18.0, 0.1, 12.0), (0.0, 6.5, 4.5), mats["sky"],
        bevel=0.0, outline=False, cast_shadow=False,
    )
    if float(moon_cfg["strength"]) > 0.05:
        helpers.make_cylinder(
            "Lua", 0.34, 0.34, 0.04, (0.75, 5.8, 4.90), mats["moon"],
            segments=28, rotation=(math.radians(90), 0, 0), outline=False, cast_shadow=False,
        )

    # 3. Fachadas de prédios ao fundo (y = +2.35)
    buildings = [
        ("Predio_Esq", 2.35, 1.35, 3.85, (-1.95, 2.75, 1.925), mats["building_a"]),
        ("Predio_Centro", 2.65, 1.40, 3.15, (0.45, 2.80, 1.575), mats["building_b"]),
        ("Predio_Dir", 2.40, 1.35, 4.10, (2.85, 2.75, 2.05), mats["building_c"]),
    ]
    for name, bw, bd, bh, loc, mat in buildings:
        helpers.make_box(name, (bw, bd, bh), loc, mat, bevel=0.02, outline_thickness=0.012)
        # Cornija no topo
        helpers.make_box(
            f"{name}_Cornija", (bw + 0.14, bd + 0.14, 0.14),
            (loc[0], loc[1] - 0.04, bh + 0.04), mats["trim"], bevel=0.01, outline_thickness=0.010,
        )

    # Janelas e toldo/vitrine do prédio central e lateral
    win_specs = [
        ("Win_E1", -2.35, 2.07, 1.65, True),
        ("Win_E2", -1.55, 2.07, 1.65, False),
        ("Win_E3", -2.35, 2.07, 2.75, False),
        ("Win_E4", -1.55, 2.07, 2.75, True),
        ("Win_C1", -0.15, 2.09, 2.25, True),
        ("Win_C2", 0.55, 2.09, 2.25, True),
        ("Win_C3", 1.25, 2.09, 2.25, False),
        ("Win_D1", 2.35, 2.07, 1.65, True),
        ("Win_D2", 3.15, 2.07, 1.65, False),
        ("Win_D3", 2.35, 2.07, 2.85, True),
    ]
    for wname, wx, wy, wz, lit in win_specs:
        helpers.make_box(
            f"{wname}_Moldura", (0.44, 0.06, 0.62), (wx, wy, wz),
            mats["trim"], bevel=0.008, outline_thickness=0.007,
        )
        helpers.make_box(
            f"{wname}_Vidro", (0.34, 0.03, 0.52), (wx, wy - 0.02, wz),
            mats["window_lit"] if lit else mats["window_dark"],
            bevel=0.0, outline=False, cast_shadow=False,
        )

    # Vitrine térrea no prédio central + travessa + toldo
    helpers.make_box("Vitrine_Moldura", (1.65, 0.08, 1.35), (0.20, 2.08, 0.72), mats["trim"], bevel=0.008, outline_thickness=0.008)
    helpers.make_box("Vitrine_Vidro", (1.50, 0.04, 1.20), (0.20, 2.05, 0.72), mats["window_lit"], bevel=0.0, outline=False, cast_shadow=False)
    helpers.make_box("Vitrine_Divisoria", (0.05, 0.06, 1.22), (0.20, 2.03, 0.72), mats["trim"], bevel=0.004, outline_thickness=0.005)
    helpers.make_box(
        "Toldo", (1.90, 0.55, 0.14), (0.20, 1.82, 1.52), mats["awning"],
        bevel=0.015, rotation=(math.radians(18), 0, 0), outline_thickness=0.008,
    )

    # 4. Poste de luz clássico próximo à calçada
    px, py = -1.04, -0.88
    helpers.make_cylinder("Poste_Base", 0.13, 0.09, 0.42, (px, py, 0.21), mats["lamp_post"], segments=16, outline_thickness=0.008)
    helpers.make_cylinder("Poste_Haste", 0.045, 0.036, 2.55, (px, py, 1.62), mats["lamp_post"], segments=16, outline_thickness=0.008)
    helpers.make_box(
        "Poste_Braco", (0.48, 0.05, 0.05), (px + 0.20, py + 0.05, 2.86), mats["lamp_post"],
        bevel=0.006, rotation=(0, math.radians(-10), math.radians(14)), outline_thickness=0.007,
    )
    helpers.make_cylinder(
        "Poste_Chapeu", 0.18, 0.06, 0.11, (px + 0.38, py + 0.10, 2.84),
        mats["lamp_post"], segments=16, outline_thickness=0.007,
    )
    helpers.make_sphere(
        "Poste_Globo", 0.11, (px + 0.38, py + 0.10, 2.71), mats["lamp_globe"],
        segments=18, rings=12, outline_thickness=0.006, cast_shadow=False,
    )

    # 5. Banco de rua
    bx, by = -0.85, 1.15
    helpers.make_box("Banco_Assento", (1.15, 0.40, 0.05), (bx, by, 0.42), mats["bench_wood"], bevel=0.01, outline_thickness=0.007)
    helpers.make_box(
        "Banco_Encosto", (1.15, 0.045, 0.36), (bx, by + 0.19, 0.66), mats["bench_wood"],
        bevel=0.01, rotation=(math.radians(-10), 0, 0), outline_thickness=0.007,
    )
    for lx in (-0.48, 0.48):
        helpers.make_box(f"Banco_Pe_{lx}", (0.06, 0.38, 0.42), (bx + lx, by, 0.21), mats["lamp_post"], bevel=0.006, outline_thickness=0.006)

    # 6. Hidrante e Lixeira à direita
    hx, hy = 0.88, -1.05
    helpers.make_cylinder("Hidrante_Corpo", 0.09, 0.085, 0.48, (hx, hy, 0.24), mats["hydrant"], segments=16, outline_thickness=0.006)
    helpers.make_sphere("Hidrante_Topo", 0.092, (hx, hy, 0.49), mats["hydrant"], segments=16, rings=10, outline_thickness=0.006)
    helpers.make_cylinder(
        "Hidrante_Bico", 0.036, 0.036, 0.22, (hx, hy, 0.34), mats["hydrant"],
        segments=12, rotation=(0, math.radians(90), 0), outline_thickness=0.005,
    )

    lx, ly = 1.16, 0.65
    helpers.make_cylinder("Lixeira_Corpo", 0.16, 0.18, 0.66, (lx, ly, 0.33), mats["trash_bin"], segments=18, outline_thickness=0.007)
    helpers.make_cylinder("Lixeira_Tampa", 0.19, 0.14, 0.08, (lx, ly, 0.69), mats["lamp_post"], segments=18, outline_thickness=0.006)

    # 7. Props opcionais por variação
    if "cones_rua" in opt_set:
        cone_mat = helpers.make_toon_material("Rua_Cone", "#9E3B1B", "#EB632D", "#FF8F59")
        for idx, (cx, cy) in enumerate(((1.12, -1.62), (1.42, -1.58))):
            helpers.make_box(f"ConeBase_{idx}", (0.20, 0.20, 0.03), (cx, cy, -0.095), mats["trim"], bevel=0.003, outline_thickness=0.005)
            helpers.make_cylinder(f"ConeCorpo_{idx}", 0.085, 0.022, 0.34, (cx, cy, 0.085), cone_mat, segments=14, outline_thickness=0.005)
    if "placa_esquina" in opt_set:
        px2, py2 = 1.15, -0.82
        helpers.make_cylinder("Placa_Haste", 0.022, 0.022, 2.15, (px2, py2, 1.075), mats["lamp_post"], segments=12, outline_thickness=0.005)
        helpers.make_box("Placa_Topo", (0.44, 0.04, 0.14), (px2, py2, 2.08), mats["trash_bin"], bevel=0.005, outline_thickness=0.006)
    if "caixotes_calcada" in opt_set:
        helpers.make_box("Caixote_1", (0.36, 0.32, 0.32), (-1.45, 1.45, 0.16), mats["bench_wood"], bevel=0.008, outline_thickness=0.007)
        helpers.make_box("Caixote_2", (0.28, 0.26, 0.24), (-1.42, 1.44, 0.44), mats["bench_wood"], bevel=0.007, rotation=(0, 0, math.radians(16)), outline_thickness=0.006)
