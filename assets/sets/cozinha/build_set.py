"""Construtor procedural do set 'cozinha' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta a cozinha: piso quadriculado, bancada, pia, fogão, geladeira, armários e mesa."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    sky_cfg = emissive_cfg.get("sky", {"color": "#E0F2FF", "strength": 1.8})
    bulb_cfg = emissive_cfg.get("lamp_bulb", {"color": "#FFF3CC", "strength": 1.5})

    mats = {
        "wall": helpers.make_toon_material("Cozinha_Parede", *paleta["wall"]),
        "tile": helpers.make_toon_material("Cozinha_Azulejo", *paleta["tile"]),
        "floor_a": helpers.make_toon_material("Cozinha_PisoA", *paleta["floor_a"]),
        "floor_b": helpers.make_toon_material("Cozinha_PisoB", *paleta["floor_b"]),
        "cabinet": helpers.make_toon_material("Cozinha_Armario", *paleta["cabinet"]),
        "counter_top": helpers.make_toon_material("Cozinha_Bancada", *paleta["counter_top"]),
        "fridge": helpers.make_toon_material("Cozinha_Geladeira", *paleta["fridge"]),
        "metal": helpers.make_toon_material("Cozinha_Metal", *paleta["metal"]),
        "wood": helpers.make_toon_material("Cozinha_Madeira", *paleta["wood"]),
        "pot": helpers.make_toon_material("Cozinha_Panela", *paleta["pot"]),
        "fruit": helpers.make_toon_material("Cozinha_Fruta", *paleta["fruit"]),
        "window_frame": helpers.make_toon_material("Cozinha_Janela", *paleta["window_frame"]),
        "sky": helpers.make_emissive_material("Cozinha_Ceu", sky_cfg["color"], strength=float(sky_cfg["strength"])),
        "lamp_bulb": helpers.make_emissive_material("Cozinha_Luminaria", bulb_cfg["color"], strength=float(bulb_cfg["strength"])),
    }

    # 1. Piso base + xadrez sutil
    helpers.make_box("Chao_Base", (5.6, 5.6, 0.12), (0.1, 0.1, -0.06), mats["floor_a"], bevel=0.0, outline=False)
    for ix in range(-4, 5):
        for iy in range(-4, 4):
            if (ix + iy) % 2 == 0:
                helpers.make_box(f"Piso_{ix}_{iy}", (0.54, 0.54, 0.004), (ix * 0.56, iy * 0.56, 0.001), mats["floor_b"], bevel=0.0, outline=False)

    # 2. Paredes + azulejo + teto
    helpers.make_box("Parede_Fundo", (5.8, 0.16, 4.0), (0.2, 1.93, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Azulejo_Fundo", (4.2, 0.02, 0.72), (-0.1, 1.84, 1.24), mats["tile"], bevel=0.0, outline=False)
    helpers.make_box("Teto", (5.8, 5.8, 0.12), (0.2, 0.2, 3.26), mats["wall"], bevel=0.0, outline=False)

    # 3. Parede esquerda com janela
    wx = -1.65
    for name, size, loc in (
        ("Parede_Esq_F", (0.16, 2.2, 4.0), (wx, -1.5, 2.0)),
        ("Parede_Esq_T", (0.16, 1.3, 4.0), (wx, 1.45, 2.0)),
        ("Parede_Esq_B", (0.16, 1.15, 0.98), (wx, 0.22, 0.49)),
        ("Parede_Esq_A", (0.16, 1.15, 1.72), (wx, 0.22, 3.14)),
    ):
        helpers.make_box(name, size, loc, mats["wall"], bevel=0.0, outline=False)
    win_x = -1.58
    helpers.make_box("Janela_Peitoril", (0.22, 1.24, 0.045), (-1.56, 0.22, 0.98), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Topo", (0.18, 1.20, 0.05), (win_x, 0.22, 2.26), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_F", (0.18, 0.06, 1.30), (win_x, -0.35, 1.62), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_T", (0.18, 0.06, 1.30), (win_x, 0.79, 1.62), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_CruzV", (0.05, 0.035, 1.24), (win_x, 0.22, 1.62), mats["window_frame"], bevel=0.003, outline_thickness=0.005)
    helpers.make_box("Ceu_Externo", (0.04, 2.4, 2.4), (-2.35, 0.22, 1.65), mats["sky"], bevel=0.0, outline=False, cast_shadow=False)

    # 4. Bancada principal (pia + fogão)
    helpers.make_box("Bancada_Corpo", (2.10, 0.64, 0.86), (-0.25, 1.50, 0.43), mats["cabinet"], bevel=0.012, outline_thickness=0.009)
    helpers.make_box("Bancada_Tampo", (2.16, 0.68, 0.05), (-0.25, 1.50, 0.885), mats["counter_top"], bevel=0.008, outline_thickness=0.008)
    # Torneira e pia
    helpers.make_box("Pia_Cuba", (0.48, 0.38, 0.02), (-0.75, 1.48, 0.915), mats["metal"], bevel=0.004, outline_thickness=0.005)
    helpers.make_cylinder("Torneira_Base", 0.024, 0.020, 0.22, (-0.75, 1.72, 1.02), mats["metal"], segments=14, outline_thickness=0.004)
    helpers.make_box("Torneira_Bico", (0.035, 0.14, 0.03), (-0.75, 1.64, 1.12), mats["metal"], bevel=0.004, outline_thickness=0.004)

    # Fogão embutido + coifa + panela
    helpers.make_box("Fogao_Base", (0.64, 0.56, 0.03), (0.42, 1.48, 0.92), mats["metal"], bevel=0.005, outline_thickness=0.005)
    helpers.make_box("Fogao_Forno", (0.56, 0.04, 0.46), (0.42, 1.17, 0.44), mats["metal"], bevel=0.006, outline_thickness=0.006)
    helpers.make_cylinder("Panela_Corpo", 0.11, 0.11, 0.12, (0.34, 1.46, 0.995), mats["pot"], segments=20, outline_thickness=0.005)
    helpers.make_box("Panela_Cabo", (0.14, 0.025, 0.02), (0.20, 1.46, 1.02), mats["metal"], bevel=0.003, outline_thickness=0.004)

    helpers.make_box("Coifa_Corpo", (0.72, 0.46, 0.22), (0.42, 1.54, 1.88), mats["metal"], bevel=0.012, outline_thickness=0.007)
    helpers.make_box("Coifa_Duto", (0.26, 0.24, 1.20), (0.42, 1.66, 2.58), mats["metal"], bevel=0.008, outline_thickness=0.007)

    # Armários superiores
    helpers.make_box("Armario_Sup_E", (0.98, 0.34, 0.64), (-0.75, 1.68, 2.02), mats["cabinet"], bevel=0.010, outline_thickness=0.008)
    helpers.make_box("Armario_Sup_Div", (0.02, 0.36, 0.62), (-0.75, 1.67, 2.02), mats["ink"] if "ink" in mats else mats["metal"], bevel=0.0, outline=False)

    # 5. Geladeira à direita
    fx, fy = 1.24, 1.44
    helpers.make_box("Geladeira_Corpo", (0.68, 0.66, 1.82), (fx, fy, 0.91), mats["fridge"], bevel=0.022, outline_thickness=0.010)
    helpers.make_box("Geladeira_Fenda", (0.69, 0.04, 0.02), (fx, fy - 0.32, 1.22), mats["metal"], bevel=0.002, outline=False)
    for hz in (1.46, 0.98):
        helpers.make_cylinder(f"Geladeira_Pux_{hz}", 0.014, 0.014, 0.24, (fx - 0.24, fy - 0.35, hz), mats["metal"], segments=12, outline_thickness=0.004)

    # 6. Pequena mesa de café à esquerda
    mx, my = -1.06, -0.78
    helpers.make_cylinder("Mesa_Tampo", 0.36, 0.36, 0.04, (mx, my, 0.74), mats["wood"], segments=24, outline_thickness=0.007)
    helpers.make_cylinder("Mesa_Coluna", 0.045, 0.055, 0.70, (mx, my, 0.36), mats["metal"], segments=16, outline_thickness=0.006)
    helpers.make_cylinder("Mesa_Base", 0.22, 0.24, 0.03, (mx, my, 0.015), mats["metal"], segments=20, outline_thickness=0.006)
    helpers.make_cylinder("Fruteira", 0.08, 0.13, 0.07, (mx + 0.04, my + 0.04, 0.795), mats["pot"], segments=18, outline_thickness=0.004)
    helpers.make_sphere("Laranja_1", 0.038, (mx + 0.02, my + 0.03, 0.84), mats["fruit"], segments=12, rings=8, outline_thickness=0.003)
    helpers.make_sphere("Laranja_2", 0.036, (mx + 0.08, my + 0.05, 0.835), mats["fruit"], segments=12, rings=8, outline_thickness=0.003)

    # 7. Luminária pendente no teto
    helpers.make_cylinder("Pendente_Cabo", 0.012, 0.012, 0.56, (0.10, 0.20, 2.98), mats["metal"], segments=10, outline_thickness=0.004)
    helpers.make_cylinder("Pendente_Cupula", 0.18, 0.06, 0.16, (0.10, 0.20, 2.66), mats["cabinet"], segments=20, outline_thickness=0.006)
    helpers.make_sphere("Pendente_Lampada", 0.065, (0.10, 0.20, 2.58), mats["lamp_bulb"], segments=14, rings=10, outline=False, cast_shadow=False)

    # 8. Props opcionais por variação
    if "bule_fogao" in opt_set:
        helpers.make_cylinder("Bule_Corpo", 0.075, 0.055, 0.14, (0.55, 1.48, 1.00), mats["metal"], segments=16, outline_thickness=0.004)
    if "vaso_janela" in opt_set:
        helpers.make_cylinder("Janela_Vaso", 0.05, 0.07, 0.12, (-1.52, 0.22, 1.06), mats["pot"], segments=14, outline_thickness=0.004)
    if "torradeira" in opt_set:
        helpers.make_box("Torradeira", (0.20, 0.14, 0.15), (-0.18, 1.50, 0.985), mats["metal"], bevel=0.012, outline_thickness=0.005)
    if "garrafas_mesa" in opt_set:
        helpers.make_cylinder("Mesa_Garrafa", 0.036, 0.020, 0.20, (mx - 0.12, my - 0.08, 0.86), mats["cabinet"], segments=14, outline_thickness=0.004)
