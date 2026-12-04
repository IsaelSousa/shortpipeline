"""Construtor procedural do set 'sala' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta a sala de estar: chão, paredes com janela, sofá, mesa, luminária e planta."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    sky_cfg = emissive_cfg.get("sky", {"color": "#FFF3D6", "strength": 1.8})
    lamp_cfg = emissive_cfg.get("lamp_shade", {"color": "#FFE8B8", "strength": 1.35})

    mats = {
        "wall": helpers.make_toon_material("Sala_Parede", *paleta["wall"]),
        "wall_trim": helpers.make_toon_material("Sala_Rodape", *paleta["wall_trim"]),
        "floor": helpers.make_toon_material("Sala_ChaoMadeira", *paleta["floor"]),
        "rug": helpers.make_toon_material("Sala_Tapete", *paleta["rug"]),
        "rug_border": helpers.make_toon_material("Sala_TapeteBorda", *paleta["rug_border"]),
        "sofa": helpers.make_toon_material("Sala_Sofa", *paleta["sofa"]),
        "pillow_warm": helpers.make_toon_material("Sala_AlmofadaLaranja", *paleta["pillow_warm"]),
        "pillow_cream": helpers.make_toon_material("Sala_AlmofadaCreme", *paleta["pillow_cream"]),
        "wood_dark": helpers.make_toon_material("Sala_MadeiraEscura", *paleta["wood_dark"]),
        "window_frame": helpers.make_toon_material("Sala_JanelaMoldura", *paleta["window_frame"]),
        "lamp_metal": helpers.make_toon_material("Sala_AbajurMetal", *paleta["lamp_metal"]),
        "art_frame": helpers.make_toon_material("Sala_QuadroMoldura", *paleta["art_frame"]),
        "art_canvas": helpers.make_toon_material("Sala_QuadroTela", *paleta["art_canvas"]),
        "art_accent": helpers.make_toon_material("Sala_QuadroDetalhe", *paleta["art_accent"]),
        "mug": helpers.make_toon_material("Sala_Caneca", *paleta["mug"]),
        "book": helpers.make_toon_material("Sala_Livro", *paleta["book"]),
        "plant_pot": helpers.make_toon_material("Sala_Vaso", *paleta["plant_pot"]),
        "plant_leaf": helpers.make_toon_material("Sala_Folha", *paleta["plant_leaf"]),
        "lamp_shade": helpers.make_emissive_material(
            "Sala_AbajurCupula", lamp_cfg["color"], strength=float(lamp_cfg["strength"])
        ),
        "sky": helpers.make_emissive_material(
            "Sala_CeuJanela", sky_cfg["color"], strength=float(sky_cfg["strength"])
        ),
    }

    # 1. Chão + tábuas + tapete (sem contorno no piso plano)
    helpers.make_box("Chao", (5.4, 5.4, 0.12), (0.2, 0.2, -0.06), mats["floor"], bevel=0.0, outline=False)
    for i in range(-5, 6):
        helpers.make_box(
            f"Tabua_{i}",
            (0.012, 4.8, 0.002),
            (i * 0.42, 0.2, 0.001),
            mats["wood_dark"],
            bevel=0.0,
            outline=False,
        )

    helpers.make_box(
        "Tapete_Borda", (2.15, 1.58, 0.004), (0.05, 0.45, 0.002), mats["rug_border"],
        bevel=0.002, outline=True, outline_thickness=0.005,
    )
    helpers.make_box(
        "Tapete_Centro", (1.96, 1.40, 0.005), (0.05, 0.45, 0.0025), mats["rug"],
        bevel=0.002, outline=False,
    )

    # 2. Parede de fundo e teto
    helpers.make_box("Parede_Fundo", (5.8, 0.16, 4.0), (0.2, 1.93, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box(
        "Rodape_Fundo", (5.8, 0.03, 0.12), (0.2, 1.835, 0.06), mats["wall_trim"],
        bevel=0.004, outline=True, outline_thickness=0.006,
    )
    helpers.make_box("Teto", (5.8, 5.8, 0.12), (0.2, 0.2, 3.26), mats["wall_trim"], bevel=0.0, outline=False)

    # 3. Parede esquerda com abertura de janela
    wx = -1.63
    for name, size, loc in (
        ("Parede_Esq_Frente", (0.16, 2.15, 4.0), (wx, -1.425, 2.0)),
        ("Parede_Esq_Tras", (0.16, 1.25, 4.0), (wx, 1.475, 2.0)),
        ("Parede_Esq_AbaixoJanela", (0.16, 1.20, 0.95), (wx, 0.25, 0.475)),
        ("Parede_Esq_AcimaJanela", (0.16, 1.20, 1.75), (wx, 0.25, 3.125)),
    ):
        helpers.make_box(name, size, loc, mats["wall"], bevel=0.0, outline=False)
    helpers.make_box(
        "Rodape_Esquerda", (0.03, 4.6, 0.12), (-1.535, -0.2, 0.06), mats["wall_trim"],
        bevel=0.004, outline=True, outline_thickness=0.006,
    )

    # 4. Janela com moldura e travessas
    win_x = -1.56
    helpers.make_box("Janela_Peitoril", (0.24, 1.32, 0.045), (-1.54, 0.25, 0.94), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Topo", (0.18, 1.28, 0.055), (win_x, 0.25, 2.25), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Lado_Frente", (0.18, 0.06, 1.32), (win_x, -0.35, 1.60), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Lado_Tras", (0.18, 0.06, 1.32), (win_x, 0.85, 1.60), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Travessa_V", (0.05, 0.035, 1.26), (win_x, 0.25, 1.60), mats["window_frame"], bevel=0.004, outline_thickness=0.006)
    helpers.make_box("Janela_Travessa_H", (0.05, 1.16, 0.035), (win_x, 0.25, 1.62), mats["window_frame"], bevel=0.004, outline_thickness=0.006)

    helpers.make_box(
        "Ceu_Externo", (0.04, 2.6, 2.6), (-2.35, 0.25, 1.65), mats["sky"],
        bevel=0.0, outline=False, cast_shadow=False,
    )

    # 5. Sofá encostado na parede de fundo
    sx, sy = 0.12, 1.32
    helpers.make_box("Sofa_Base", (1.66, 0.78, 0.16), (sx, sy, 0.20), mats["sofa"], bevel=0.025, outline_thickness=0.010)
    for lx in (-0.72, 0.72):
        for ly in (-0.30, 0.30):
            helpers.make_cylinder(
                f"Sofa_Pe_{lx}_{ly}", 0.022, 0.034, 0.13,
                (sx + lx, sy + ly, 0.065), mats["wood_dark"], segments=16, outline_thickness=0.005,
            )
    for side in (-1, 1):
        helpers.make_box(
            f"Sofa_Assento_{side}", (0.70, 0.68, 0.16),
            (sx + side * 0.36, sy - 0.03, 0.35), mats["sofa"], bevel=0.035, outline_thickness=0.009,
        )
    helpers.make_box("Sofa_Encosto", (1.66, 0.18, 0.56), (sx, sy + 0.31, 0.52), mats["sofa"], bevel=0.035, outline_thickness=0.010)
    for side in (-1, 1):
        helpers.make_box(
            f"Sofa_EncostoAlm_{side}", (0.69, 0.16, 0.38),
            (sx + side * 0.36, sy + 0.18, 0.59), mats["sofa"],
            bevel=0.04, rotation=(math.radians(8), 0.0, 0.0), outline_thickness=0.009,
        )
    for side in (-1, 1):
        helpers.make_box(
            f"Sofa_Braco_{side}", (0.16, 0.80, 0.40),
            (sx + side * 0.77, sy, 0.42), mats["sofa"], bevel=0.03, outline_thickness=0.009,
        )
    helpers.make_box(
        "Almofada_1", (0.28, 0.11, 0.28), (sx - 0.55, sy + 0.05, 0.54),
        mats["pillow_warm"], bevel=0.035, rotation=(math.radians(16), math.radians(-12), math.radians(18)),
        outline_thickness=0.007,
    )
    helpers.make_box(
        "Almofada_2", (0.26, 0.10, 0.26), (sx + 0.56, sy + 0.06, 0.53),
        mats["pillow_cream"], bevel=0.035, rotation=(math.radians(14), math.radians(10), math.radians(-15)),
        outline_thickness=0.007,
    )

    # Quadro decorativo
    helpers.make_box("Quadro_Moldura", (0.72, 0.04, 0.52), (sx, 1.83, 1.62), mats["art_frame"], bevel=0.008, outline_thickness=0.008)
    helpers.make_box("Quadro_Tela", (0.64, 0.02, 0.44), (sx, 1.815, 1.62), mats["art_canvas"], bevel=0.002, outline=False)
    helpers.make_cylinder(
        "Quadro_Sol", 0.10, 0.10, 0.02, (sx - 0.10, 1.805, 1.67),
        mats["art_accent"], rotation=(math.radians(90), 0, 0), outline=False,
    )

    # 6. Mesa de centro + props decorativos
    tx, ty = 0.22, 0.34
    helpers.make_box("Mesa_Tampo", (0.76, 0.44, 0.045), (tx, ty, 0.38), mats["wood_dark"], bevel=0.012, outline_thickness=0.008)
    for lx in (-0.30, 0.30):
        for ly in (-0.15, 0.15):
            helpers.make_cylinder(
                f"Mesa_Pe_{lx}_{ly}", 0.018, 0.026, 0.36,
                (tx + lx, ty + ly, 0.18), mats["wood_dark"], segments=16, outline_thickness=0.005,
            )
    helpers.make_box(
        "Mesa_Livro", (0.22, 0.16, 0.035), (tx - 0.14, ty + 0.03, 0.42),
        mats["book"], bevel=0.005, rotation=(0, 0, math.radians(12)), outline_thickness=0.005,
    )
    helpers.make_cylinder(
        "Mesa_Caneca", 0.042, 0.045, 0.095, (tx + 0.15, ty - 0.04, 0.45),
        mats["mug"], segments=20, outline_thickness=0.004,
    )

    # 7. Luminária de piso
    lx, ly = 1.18, 1.36
    helpers.make_cylinder("Luminaria_Base", 0.18, 0.16, 0.035, (lx, ly, 0.018), mats["lamp_metal"], segments=28, outline_thickness=0.007)
    helpers.make_cylinder("Luminaria_Haste", 0.018, 0.018, 1.48, (lx, ly, 0.76), mats["lamp_metal"], segments=16, outline_thickness=0.005)
    helpers.make_cylinder(
        "Luminaria_Cupula", 0.21, 0.13, 0.30, (lx, ly, 1.56),
        mats["lamp_shade"], segments=28, cap_ends=False, outline_thickness=0.008, cast_shadow=False,
    )

    # 8. Vaso com planta no canto esquerdo do sofá
    px, py = -1.08, 1.38
    helpers.make_cylinder("Planta_Vaso", 0.11, 0.15, 0.28, (px, py, 0.14), mats["plant_pot"], segments=20, outline_thickness=0.007)
    for idx, (dx, dy, dz, tilt_x, tilt_z) in enumerate((
        (0.0, 0.0, 0.42, 0.15, 0.0),
        (-0.08, 0.04, 0.38, 0.45, 0.8),
        (0.08, -0.04, 0.37, -0.40, -0.6),
        (0.04, 0.07, 0.40, 0.35, 2.1),
    )):
        helpers.make_box(
            f"Planta_Folha_{idx}", (0.09, 0.025, 0.26), (px + dx, py + dy, dz),
            mats["plant_leaf"], bevel=0.008, rotation=(tilt_x, 0.0, tilt_z), outline_thickness=0.005,
        )

    # 9. Props opcionais por variação
    if "mesa_lateral" in opt_set:
        mx, my = -0.95, 0.92
        helpers.make_cylinder("MesaLat_Tampo", 0.22, 0.22, 0.03, (mx, my, 0.48), mats["wood_dark"], segments=20, outline_thickness=0.006)
        helpers.make_cylinder("MesaLat_Pe", 0.025, 0.04, 0.47, (mx, my, 0.235), mats["lamp_metal"], segments=14, outline_thickness=0.005)
    if "pilha_livros" in opt_set:
        for i, (dz, rot_z, mat) in enumerate(((0.415, 0.1, mats["book"]), (0.445, -0.2, mats["mug"]), (0.475, 0.25, mats["pillow_warm"]))):
            helpers.make_box(f"PilhaLivro_{i}", (0.20, 0.14, 0.028), (tx - 0.16, ty - 0.08, dz), mat, bevel=0.004, rotation=(0, 0, rot_z), outline_thickness=0.004)
    if "quadro_extra" in opt_set:
        helpers.make_box("QuadroExtra_Moldura", (0.44, 0.04, 0.56), (-0.82, 1.83, 1.56), mats["art_frame"], bevel=0.007, outline_thickness=0.007)
        helpers.make_box("QuadroExtra_Tela", (0.37, 0.02, 0.49), (-0.82, 1.815, 1.56), mats["art_canvas"], bevel=0.002, outline=False)
    if "vaso_mesa" in opt_set:
        helpers.make_cylinder("Mesa_Vasinho", 0.045, 0.06, 0.10, (tx + 0.02, ty + 0.08, 0.45), mats["plant_pot"], segments=16, outline_thickness=0.004)
        helpers.make_sphere("Mesa_VasinhoFolha", 0.065, (tx + 0.02, ty + 0.08, 0.54), mats["plant_leaf"], segments=12, rings=8, outline_thickness=0.004)
