"""Construtor procedural do set 'taverna' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta uma taverna estilizada com lareira, balcão, barris, mesa, pequeno palco e lustre."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    fire_cfg = emissive_cfg.get("fire", {"color": "#FF8A2B", "strength": 3.4})
    candle_cfg = emissive_cfg.get("candle", {"color": "#FFE08A", "strength": 2.6})
    sky_cfg = emissive_cfg.get("sky", {"color": "#1A2542", "strength": 0.7})

    mats = {
        "wall": helpers.make_toon_material("Taverna_Parede", *paleta["wall"]),
        "beam_wood": helpers.make_toon_material("Taverna_Viga", *paleta["beam_wood"]),
        "floor": helpers.make_toon_material("Taverna_Chao", *paleta["floor"]),
        "stone": helpers.make_toon_material("Taverna_Pedra", *paleta["stone"]),
        "bar_wood": helpers.make_toon_material("Taverna_Balcao", *paleta["bar_wood"]),
        "barrel": helpers.make_toon_material("Taverna_Barril", *paleta["barrel"]),
        "metal": helpers.make_toon_material("Taverna_Metal", *paleta["metal"]),
        "brass": helpers.make_toon_material("Taverna_Latao", *paleta["brass"]),
        "fabric_red": helpers.make_toon_material("Taverna_Tecido", *paleta["fabric_red"]),
        "bottle_green": helpers.make_toon_material("Taverna_GarrafaVerde", *paleta["bottle_green"]),
        "bottle_amber": helpers.make_toon_material("Taverna_GarrafaAmbar", *paleta["bottle_amber"]),
        "mug": helpers.make_toon_material("Taverna_Caneca", *paleta["mug"]),
        "fire": helpers.make_emissive_material("Taverna_Fogo", fire_cfg["color"], strength=float(fire_cfg["strength"])),
        "candle": helpers.make_emissive_material("Taverna_Chama", candle_cfg["color"], strength=float(candle_cfg["strength"])),
        "sky": helpers.make_emissive_material("Taverna_Ceu", sky_cfg["color"], strength=float(sky_cfg["strength"])),
    }

    # 1. Chão de tábuas largas
    helpers.make_box("Chao", (6.2, 6.2, 0.14), (0.0, 0.0, -0.07), mats["floor"], bevel=0.0, outline=False)
    for i in range(-6, 7):
        helpers.make_box(f"Tabua_{i}", (0.015, 5.6, 0.002), (i * 0.44, 0.0, 0.001), mats["beam_wood"], bevel=0.0, outline=False)

    # 2. Paredes e vigas enxaimel
    helpers.make_box("Parede_Fundo", (6.2, 0.18, 4.0), (0.0, 2.05, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Parede_Esq", (0.18, 5.4, 4.0), (-1.92, -0.2, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Parede_Dir", (0.18, 5.4, 4.0), (1.92, -0.2, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Teto", (6.2, 6.2, 0.14), (0.0, 0.1, 3.45), mats["beam_wood"], bevel=0.0, outline=False)

    # Vigas verticais e horizontais no fundo
    for vx in (-1.65, -0.55, 0.55, 1.65):
        helpers.make_box(f"Viga_V_{vx}", (0.14, 0.10, 3.45), (vx, 1.94, 1.72), mats["beam_wood"], bevel=0.006, outline_thickness=0.006)
    for hz in (1.05, 2.45):
        helpers.make_box(f"Viga_H_{hz}", (5.4, 0.10, 0.13), (0.0, 1.94, hz), mats["beam_wood"], bevel=0.006, outline_thickness=0.006)
    for ty in (-0.8, 0.4, 1.5):
        helpers.make_box(f"Viga_Teto_{ty}", (3.9, 0.16, 0.18), (0.0, ty, 3.32), mats["beam_wood"], bevel=0.006, outline_thickness=0.006)

    # Janela alta na parede direita
    helpers.make_box("Janela_Quadro", (0.14, 0.88, 0.78), (1.84, -0.25, 2.05), mats["beam_wood"], bevel=0.008, outline_thickness=0.006)
    helpers.make_box("Janela_Vidro", (0.04, 0.72, 0.62), (1.82, -0.25, 2.05), mats["sky"], bevel=0.0, outline=False, cast_shadow=False)
    helpers.make_box("Janela_Grade_V", (0.06, 0.04, 0.64), (1.80, -0.25, 2.05), mats["metal"], bevel=0.003, outline=False)
    helpers.make_box("Janela_Grade_H", (0.06, 0.74, 0.04), (1.80, -0.25, 2.05), mats["metal"], bevel=0.003, outline=False)

    # 3. Lareira de pedra no canto esquerdo-fundo (visível no enquadramento aberto)
    fx, fy = -1.56, 0.55
    helpers.make_box("Lareira_Base", (0.56, 1.18, 0.14), (fx + 0.08, fy, 0.07), mats["stone"], bevel=0.010, outline_thickness=0.008)
    helpers.make_box("Lareira_Pilar_F", (0.48, 0.24, 1.05), (fx + 0.06, fy - 0.42, 0.64), mats["stone"], bevel=0.010, outline_thickness=0.008)
    helpers.make_box("Lareira_Pilar_T", (0.48, 0.24, 1.05), (fx + 0.06, fy + 0.42, 0.64), mats["stone"], bevel=0.010, outline_thickness=0.008)
    helpers.make_box("Lareira_Chamine", (0.44, 0.96, 2.15), (fx + 0.04, fy, 2.25), mats["stone"], bevel=0.012, outline_thickness=0.008)
    helpers.make_box("Lareira_Prateleira", (0.52, 1.16, 0.08), (fx + 0.10, fy, 1.18), mats["beam_wood"], bevel=0.008, outline_thickness=0.007)
    # Lenha e chamas na lareira
    helpers.make_cylinder("Lenha_1", 0.055, 0.05, 0.48, (fx + 0.08, fy - 0.06, 0.20), mats["beam_wood"], rotation=(math.radians(90), 0, math.radians(15)), outline_thickness=0.005)
    helpers.make_cylinder("Lenha_2", 0.05, 0.045, 0.44, (fx + 0.10, fy + 0.06, 0.22), mats["beam_wood"], rotation=(math.radians(90), 0, math.radians(-18)), outline_thickness=0.005)
    helpers.make_cylinder("Fogo_1", 0.12, 0.01, 0.30, (fx + 0.09, fy, 0.36), mats["fire"], segments=10, outline=False, cast_shadow=False)
    helpers.make_cylinder("Fogo_2", 0.08, 0.01, 0.22, (fx + 0.12, fy - 0.11, 0.32), mats["fire"], segments=10, outline=False, cast_shadow=False)
    helpers.make_cylinder("Fogo_3", 0.08, 0.01, 0.24, (fx + 0.10, fy + 0.10, 0.33), mats["fire"], segments=10, outline=False, cast_shadow=False)

    # 4. Pequeno palco ao fundo + estandarte
    helpers.make_box("Palco_Tablado", (1.65, 1.02, 0.14), (0.05, 1.18, 0.07), mats["bar_wood"], bevel=0.010, outline_thickness=0.008)
    helpers.make_box("Palco_Degrau", (0.72, 0.26, 0.07), (0.05, 0.58, 0.035), mats["bar_wood"], bevel=0.006, outline_thickness=0.006)
    helpers.make_box("Estandarte_Fundo", (0.64, 0.03, 1.05), (0.05, 1.92, 1.75), mats["fabric_red"], bevel=0.004, outline_thickness=0.006)
    helpers.make_box("Estandarte_Barra", (0.74, 0.045, 0.045), (0.05, 1.91, 2.28), mats["brass"], bevel=0.004, outline_thickness=0.005)

    # 5. Balcão e prateleira de garrafas à direita
    bx, by = 1.12, 0.72
    helpers.make_box("Balcao_Corpo", (0.48, 1.48, 0.94), (bx, by, 0.47), mats["bar_wood"], bevel=0.012, outline_thickness=0.008)
    helpers.make_box("Balcao_Tampo", (0.58, 1.56, 0.06), (bx - 0.03, by, 0.97), mats["beam_wood"], bevel=0.010, outline_thickness=0.008)
    for bi in range(2):
        helpers.make_cylinder(f"Caneca_Balcao_{bi}", 0.045, 0.05, 0.12, (bx - 0.05, by - 0.35 + bi * 0.62, 1.06), mats["mug"], segments=14, outline_thickness=0.005)

    # Barril grande ao lado do balcão
    helpers.make_cylinder("Barril_Fundo", 0.22, 0.20, 0.68, (1.36, 1.62, 0.34), mats["barrel"], segments=16, outline_thickness=0.008)
    for hz in (0.14, 0.54):
        helpers.make_cylinder(f"Barril_Aro_{hz}", 0.228, 0.228, 0.04, (1.36, 1.62, hz), mats["metal"], segments=16, outline=False)

    # Prateleira atrás do balcão
    helpers.make_box("Prateleira_Bar_1", (0.24, 1.15, 0.04), (1.64, 0.85, 1.38), mats["bar_wood"], bevel=0.006, outline_thickness=0.006)
    for gi, gy in enumerate((0.46, 0.64, 0.82, 1.02, 1.20)):
        mat_b = mats["bottle_green"] if gi % 2 == 0 else mats["bottle_amber"]
        helpers.make_cylinder(f"Garrafa_{gi}", 0.036, 0.034, 0.16, (1.63, gy, 1.48), mat_b, segments=12, outline_thickness=0.004)
        helpers.make_cylinder(f"Garrafa_Garg_{gi}", 0.014, 0.016, 0.07, (1.63, gy, 1.59), mat_b, segments=10, outline=False)

    # 6. Mesa redonda + banquetas à esquerda-centro
    mx, my = -0.88, -0.78
    helpers.make_cylinder("Mesa_Tampo", 0.42, 0.42, 0.05, (mx, my, 0.72), mats["bar_wood"], segments=20, outline_thickness=0.008)
    helpers.make_cylinder("Mesa_Pe", 0.075, 0.12, 0.70, (mx, my, 0.35), mats["beam_wood"], segments=14, outline_thickness=0.007)
    helpers.make_cylinder("Mesa_Caneca", 0.045, 0.05, 0.12, (mx + 0.12, my - 0.05, 0.81), mats["mug"], segments=14, outline_thickness=0.005)
    helpers.make_cylinder("Mesa_Vela", 0.024, 0.026, 0.11, (mx - 0.08, my + 0.08, 0.80), mats["mug"], segments=12, outline_thickness=0.004)
    helpers.make_cylinder("Mesa_Chama", 0.016, 0.002, 0.045, (mx - 0.08, my + 0.08, 0.88), mats["candle"], segments=8, outline=False, cast_shadow=False)

    for si, (sx, sy) in enumerate(((mx - 0.48, my + 0.05), (mx + 0.36, my + 0.28))):
        helpers.make_cylinder(f"Banqueta_Assento_{si}", 0.15, 0.15, 0.04, (sx, sy, 0.46), mats["bar_wood"], segments=14, outline_thickness=0.006)
        helpers.make_cylinder(f"Banqueta_Pe_{si}", 0.045, 0.08, 0.45, (sx, sy, 0.225), mats["beam_wood"], segments=12, outline_thickness=0.005)

    # 7. Lustre suspenso no centro
    helpers.make_cylinder("Lustre_Corrente", 0.02, 0.02, 1.05, (0.0, 0.0, 2.86), mats["metal"], segments=10, outline=False)
    helpers.make_cylinder("Lustre_Aro", 0.46, 0.46, 0.06, (0.0, 0.0, 2.34), mats["metal"], segments=24, cap_ends=False, outline_thickness=0.006)
    for ci in range(4):
        ang = math.radians(ci * 90 + 45)
        cx, cy = 0.44 * math.cos(ang), 0.44 * math.sin(ang)
        helpers.make_cylinder(f"Lustre_Vela_{ci}", 0.022, 0.024, 0.11, (cx, cy, 2.42), mats["brass"], segments=10, outline=False)
        helpers.make_cylinder(f"Lustre_Chama_{ci}", 0.018, 0.002, 0.05, (cx, cy, 2.50), mats["candle"], segments=8, outline=False, cast_shadow=False)

    # 8. Props opcionais de variação
    if "bandeirolas" in opt_set:
        for bi in range(-4, 5):
            bx_flag = bi * 0.26
            bz_flag = 2.68 - 0.12 * (1.0 - (bi / 4.0) ** 2)
            mat_flag = mats["brass"] if bi % 2 == 0 else mats["fabric_red"]
            helpers.make_cylinder(f"Bandeirola_{bi}", 0.075, 0.005, 0.14, (bx_flag, 1.88, bz_flag), mat_flag, segments=4, rotation=(math.radians(180), 0, 0), outline_thickness=0.004)
    if "alaude_palco" in opt_set:
        helpers.make_cylinder("Alaude_Corpo", 0.13, 0.09, 0.08, (0.62, 1.48, 0.30), mats["bar_wood"], segments=14, rotation=(math.radians(82), 0, math.radians(-18)), outline_thickness=0.006)
        helpers.make_box("Alaude_Braco", (0.04, 0.03, 0.38), (0.64, 1.46, 0.54), mats["beam_wood"], rotation=(math.radians(-8), 0, math.radians(-18)), outline_thickness=0.004)
    if "barril_extra" in opt_set:
        helpers.make_cylinder("Barril_Extra", 0.20, 0.18, 0.62, (-1.45, -1.25, 0.31), mats["barrel"], segments=16, outline_thickness=0.007)
    if "escudo_parede" in opt_set:
        helpers.make_cylinder("Escudo_Parede", 0.26, 0.26, 0.04, (-1.05, 1.91, 1.72), mats["metal"], segments=18, rotation=(math.radians(90), 0, 0), outline_thickness=0.006)
        helpers.make_cylinder("Escudo_Centro", 0.08, 0.06, 0.06, (-1.05, 1.88, 1.72), mats["brass"], segments=14, rotation=(math.radians(90), 0, 0), outline=False)
