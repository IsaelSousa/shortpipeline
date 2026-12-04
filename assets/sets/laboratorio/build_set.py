"""Construtor procedural do set 'laboratorio' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta laboratório sci-fi: piso modulado, vigas, console holográfico, cápsula e rack."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    neon_cfg = emissive_cfg.get("neon", {"color": "#4CE8FF", "strength": 2.4})
    holo_cfg = emissive_cfg.get("holo", {"color": "#7AF4FF", "strength": 2.6})
    led_cfg = emissive_cfg.get("led", {"color": "#FFB84D", "strength": 2.0})
    vp_cfg = emissive_cfg.get("viewport", {"color": "#0F223D", "strength": 1.1})

    mats = {
        "wall": helpers.make_toon_material("Lab_Parede", *paleta["wall"]),
        "wall_panel": helpers.make_toon_material("Lab_Painel", *paleta["wall_panel"]),
        "floor": helpers.make_toon_material("Lab_Piso", *paleta["floor"]),
        "metal_dark": helpers.make_toon_material("Lab_MetalEscuro", *paleta["metal_dark"]),
        "console": helpers.make_toon_material("Lab_Console", *paleta["console"]),
        "glass_frame": helpers.make_toon_material("Lab_VidroMoldura", *paleta["glass_frame"]),
        "accent": helpers.make_toon_material("Lab_Detalhe", *paleta["accent"]),
        "neon": helpers.make_emissive_material("Lab_Neon", neon_cfg["color"], strength=float(neon_cfg["strength"])),
        "holo": helpers.make_emissive_material("Lab_Holo", holo_cfg["color"], strength=float(holo_cfg["strength"])),
        "led": helpers.make_emissive_material("Lab_Led", led_cfg["color"], strength=float(led_cfg["strength"])),
        "viewport": helpers.make_emissive_material("Lab_Visor", vp_cfg["color"], strength=float(vp_cfg["strength"])),
    }

    # 1. Piso metálico com faixas luminosas
    helpers.make_box("Piso", (5.8, 5.8, 0.12), (0.0, 0.2, -0.06), mats["floor"], bevel=0.0, outline=False)
    for x in (-1.35, 1.35):
        helpers.make_box(f"Piso_Neon_{x}", (0.04, 4.4, 0.004), (x, 0.0, 0.002), mats["neon"], bevel=0.0, outline=False, cast_shadow=False)
    for y in (-1.4, -0.2, 1.0):
        helpers.make_box(f"Piso_Junta_{y}", (5.2, 0.02, 0.003), (0.0, y, 0.0015), mats["metal_dark"], bevel=0.0, outline=False)

    # 2. Paredes, pilares angulados e teto com faixa luminosa
    helpers.make_box("Parede_Fundo", (6.0, 0.16, 4.0), (0.0, 1.98, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Parede_Esq", (0.16, 5.8, 4.0), (-1.82, 0.2, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Parede_Dir", (0.16, 5.8, 4.0), (1.92, 0.2, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Teto", (6.0, 6.0, 0.14), (0.0, 0.2, 3.32), mats["metal_dark"], bevel=0.0, outline=False)
    helpers.make_box("Teto_Luz", (1.6, 1.8, 0.03), (0.0, 0.4, 3.24), mats["neon"], bevel=0.0, outline=False, cast_shadow=False)

    for px in (-1.52, -0.68, 0.68, 1.58):
        helpers.make_box(f"Pilar_{px}", (0.20, 0.22, 3.25), (px, 1.82, 1.625), mats["wall_panel"], bevel=0.012, outline_thickness=0.009)

    # Visor panorâmico central
    helpers.make_box("Visor_Moldura", (1.16, 0.08, 0.96), (0.0, 1.88, 1.95), mats["glass_frame"], bevel=0.010, outline_thickness=0.009)
    helpers.make_box("Visor_Tela", (1.02, 0.03, 0.82), (0.0, 1.85, 1.95), mats["viewport"], bevel=0.0, outline=False, cast_shadow=False)

    # 3. Console holográfico central
    cx, cy = 0.05, 1.05
    helpers.make_cylinder("Console_Base", 0.36, 0.30, 0.16, (cx, cy, 0.08), mats["metal_dark"], segments=8, outline_thickness=0.008)
    helpers.make_cylinder("Console_Corpo", 0.24, 0.28, 0.72, (cx, cy, 0.52), mats["console"], segments=8, outline_thickness=0.008)
    helpers.make_cylinder("Console_Anel", 0.31, 0.31, 0.05, (cx, cy, 0.89), mats["neon"], segments=16, outline_thickness=0.005, cast_shadow=False)
    helpers.make_sphere("Holo_Orbe", 0.13, (cx, cy, 1.18), mats["holo"], segments=16, rings=10, outline=False, cast_shadow=False)
    helpers.make_cylinder("Holo_Aro", 0.21, 0.21, 0.018, (cx, cy, 1.18), mats["holo"], segments=24, rotation=(math.radians(22), math.radians(15), 0), outline=False, cast_shadow=False)

    # 4. Cápsula de contenção à esquerda
    tx, ty = -1.25, 1.25
    helpers.make_cylinder("Capsula_Base", 0.34, 0.30, 0.28, (tx, ty, 0.14), mats["metal_dark"], segments=18, outline_thickness=0.008)
    helpers.make_cylinder("Capsula_Nucleo", 0.20, 0.20, 1.55, (tx, ty, 1.05), mats["neon"], segments=20, outline_thickness=0.006, cast_shadow=False)
    helpers.make_cylinder("Capsula_Topo", 0.30, 0.34, 0.26, (tx, ty, 1.95), mats["metal_dark"], segments=18, outline_thickness=0.008)
    for ang_deg in (30, 150, 270):
        ang = math.radians(ang_deg)
        helpers.make_cylinder(f"Capsula_Haste_{ang_deg}", 0.022, 0.022, 1.60, (tx + 0.26 * math.cos(ang), ty + 0.26 * math.sin(ang), 1.05), mats["wall_panel"], segments=10, outline_thickness=0.004)

    # 5. Rack de servidores à direita
    rx, ry = 1.28, 1.28
    helpers.make_box("Rack_Corpo", (0.58, 0.46, 1.88), (rx, ry, 0.94), mats["metal_dark"], bevel=0.012, outline_thickness=0.009)
    for row in range(5):
        rz = 0.36 + row * 0.32
        helpers.make_box(f"Rack_Modulo_{row}", (0.48, 0.04, 0.18), (rx, ry - 0.22, rz), mats["console"], bevel=0.004, outline_thickness=0.004)
        helpers.make_box(f"Rack_Led_{row}", (0.10, 0.02, 0.03), (rx + 0.14, ry - 0.245, rz), mats["led"] if row % 2 == 0 else mats["neon"], bevel=0.0, outline=False, cast_shadow=False)

    # 6. Props opcionais por variação
    if "drones_bancada" in opt_set:
        helpers.make_sphere("Drone_Corpo", 0.11, (0.75, 1.48, 1.42), mats["wall_panel"], segments=14, rings=10, outline_thickness=0.006)
        helpers.make_sphere("Drone_Olho", 0.04, (0.75, 1.38, 1.42), mats["led"], segments=10, rings=8, outline=False, cast_shadow=False)
    if "cabos_piso" in opt_set:
        helpers.make_cylinder("Cabo_Piso_1", 0.024, 0.024, 1.30, (-0.58, 1.15, 0.024), mats["accent"], segments=10, rotation=(math.radians(90), 0, math.radians(78)), outline_thickness=0.004)
    if "tubos_amostra" in opt_set:
        for i in range(3):
            helpers.make_cylinder(f"Tubo_Amostra_{i}", 0.028, 0.028, 0.20, (0.86 + i * 0.08, 1.50, 0.72), mats["neon"], segments=12, outline_thickness=0.003, cast_shadow=False)
