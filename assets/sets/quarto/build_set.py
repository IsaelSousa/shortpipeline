"""Construtor procedural do set 'quarto' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta o quarto: chão, paredes com janela, cama, criado-mudo com abajur, tapete e escrivaninha."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    sky_cfg = emissive_cfg.get("sky", {"color": "#D4EDFF", "strength": 1.8})
    lamp_cfg = emissive_cfg.get("lamp_shade", {"color": "#FFE6B3", "strength": 1.2})
    mon_cfg = emissive_cfg.get("monitor", {"color": "#8EE6FF", "strength": 0.9})

    mats = {
        "wall": helpers.make_toon_material("Quarto_Parede", *paleta["wall"]),
        "wall_trim": helpers.make_toon_material("Quarto_Rodape", *paleta["wall_trim"]),
        "floor": helpers.make_toon_material("Quarto_Chao", *paleta["floor"]),
        "rug": helpers.make_toon_material("Quarto_Tapete", *paleta["rug"]),
        "rug_border": helpers.make_toon_material("Quarto_TapeteBorda", *paleta["rug_border"]),
        "bed_wood": helpers.make_toon_material("Quarto_CamaMadeira", *paleta["bed_wood"]),
        "mattress": helpers.make_toon_material("Quarto_Colchao", *paleta["mattress"]),
        "blanket": helpers.make_toon_material("Quarto_Cobertor", *paleta["blanket"]),
        "pillow": helpers.make_toon_material("Quarto_Travesseiro", *paleta["pillow"]),
        "desk_wood": helpers.make_toon_material("Quarto_Escrivaninha", *paleta["desk_wood"]),
        "window_frame": helpers.make_toon_material("Quarto_Janela", *paleta["window_frame"]),
        "lamp_base": helpers.make_toon_material("Quarto_AbajurBase", *paleta["lamp_base"]),
        "poster_frame": helpers.make_toon_material("Quarto_QuadroMoldura", *paleta["poster_frame"]),
        "poster_art": helpers.make_toon_material("Quarto_QuadroArte", *paleta["poster_art"]),
        "book": helpers.make_toon_material("Quarto_Livro", *paleta["book"]),
        "sky": helpers.make_emissive_material("Quarto_Ceu", sky_cfg["color"], strength=float(sky_cfg["strength"])),
        "lamp_shade": helpers.make_emissive_material("Quarto_AbajurCupula", lamp_cfg["color"], strength=float(lamp_cfg["strength"])),
        "monitor": helpers.make_emissive_material("Quarto_MonitorTela", mon_cfg["color"], strength=float(mon_cfg["strength"])),
    }

    # 1. Chão e tapete
    helpers.make_box("Chao", (5.6, 5.6, 0.12), (0.1, 0.1, -0.06), mats["floor"], bevel=0.0, outline=False)
    for i in range(-5, 6):
        helpers.make_box(f"Tabua_{i}", (0.012, 5.0, 0.002), (i * 0.44, 0.1, 0.001), mats["bed_wood"], bevel=0.0, outline=False)

    helpers.make_box("Tapete_Borda", (1.68, 1.38, 0.004), (0.18, -0.35, 0.002), mats["rug_border"], bevel=0.002, outline_thickness=0.005)
    helpers.make_box("Tapete_Centro", (1.50, 1.22, 0.005), (0.18, -0.35, 0.0025), mats["rug"], bevel=0.002, outline=False)

    # 2. Paredes e teto
    helpers.make_box("Parede_Fundo", (5.8, 0.16, 4.0), (0.2, 1.93, 2.0), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Rodape_Fundo", (5.8, 0.03, 0.12), (0.2, 1.835, 0.06), mats["wall_trim"], bevel=0.004, outline_thickness=0.006)
    helpers.make_box("Teto", (5.8, 5.8, 0.12), (0.2, 0.2, 3.26), mats["wall_trim"], bevel=0.0, outline=False)

    # 3. Parede esquerda com janela
    wx = -1.65
    for name, size, loc in (
        ("Parede_Esq_Frente", (0.16, 2.15, 4.0), (wx, -1.55, 2.0)),
        ("Parede_Esq_Tras", (0.16, 1.35, 4.0), (wx, 1.38, 2.0)),
        ("Parede_Esq_AbaixoJanela", (0.16, 1.15, 0.95), (wx, 0.10, 0.475)),
        ("Parede_Esq_AcimaJanela", (0.16, 1.15, 1.75), (wx, 0.10, 3.125)),
    ):
        helpers.make_box(name, size, loc, mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Rodape_Esquerda", (0.03, 4.6, 0.12), (-1.555, -0.2, 0.06), mats["wall_trim"], bevel=0.004, outline_thickness=0.006)

    win_x = -1.58
    helpers.make_box("Janela_Peitoril", (0.22, 1.26, 0.045), (-1.56, 0.10, 0.94), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Topo", (0.18, 1.22, 0.055), (win_x, 0.10, 2.25), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Lado_F", (0.18, 0.06, 1.32), (win_x, -0.48, 1.60), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Lado_T", (0.18, 0.06, 1.32), (win_x, 0.68, 1.60), mats["window_frame"], bevel=0.006, outline_thickness=0.008)
    helpers.make_box("Janela_Travessa_V", (0.05, 0.035, 1.26), (win_x, 0.10, 1.60), mats["window_frame"], bevel=0.004, outline_thickness=0.006)
    helpers.make_box("Janela_Travessa_H", (0.05, 1.12, 0.035), (win_x, 0.10, 1.62), mats["window_frame"], bevel=0.004, outline_thickness=0.006)
    helpers.make_box("Ceu_Externo", (0.04, 2.5, 2.5), (-2.35, 0.10, 1.65), mats["sky"], bevel=0.0, outline=False, cast_shadow=False)

    # 4. Cama encostada na parede de fundo à esquerda
    bx, by = -0.84, 1.16
    helpers.make_box("Cama_Cabeceira", (1.12, 0.08, 0.88), (bx, by + 0.68, 0.44), mats["bed_wood"], bevel=0.015, outline_thickness=0.009)
    helpers.make_box("Cama_Base", (1.10, 1.48, 0.20), (bx, by, 0.18), mats["bed_wood"], bevel=0.014, outline_thickness=0.009)
    helpers.make_box("Cama_Colchao", (1.02, 1.40, 0.18), (bx, by - 0.02, 0.35), mats["mattress"], bevel=0.025, outline_thickness=0.008)
    helpers.make_box("Cama_Cobertor", (1.05, 0.94, 0.20), (bx, by - 0.24, 0.36), mats["blanket"], bevel=0.028, outline_thickness=0.008)
    for px_off in (-0.23, 0.23):
        helpers.make_box(f"Cama_Travesseiro_{px_off}", (0.38, 0.24, 0.11), (bx + px_off, by + 0.46, 0.49), mats["pillow"], bevel=0.028, rotation=(math.radians(12), 0, 0), outline_thickness=0.006)

    # 5. Criado-mudo + abajur
    nx, ny = -0.04, 1.60
    helpers.make_box("Criado_Corpo", (0.42, 0.38, 0.48), (nx, ny, 0.24), mats["desk_wood"], bevel=0.010, outline_thickness=0.008)
    helpers.make_box("Criado_Gaveta", (0.36, 0.02, 0.16), (nx, ny - 0.19, 0.34), mats["wall_trim"], bevel=0.004, outline_thickness=0.005)
    helpers.make_cylinder("Abajur_Base", 0.075, 0.055, 0.12, (nx, ny, 0.54), mats["lamp_base"], segments=18, outline_thickness=0.005)
    helpers.make_cylinder("Abajur_Cupula", 0.12, 0.075, 0.18, (nx, ny, 0.70), mats["lamp_shade"], segments=20, cap_ends=False, outline_thickness=0.006, cast_shadow=False)

    # 6. Escrivaninha + monitor + cadeira à direita
    dx, dy = 1.06, 1.56
    helpers.make_box("Escrivaninha_Tampo", (1.08, 0.54, 0.045), (dx, dy, 0.74), mats["desk_wood"], bevel=0.010, outline_thickness=0.008)
    for lx in (-0.46, 0.46):
        for ly in (-0.21, 0.21):
            helpers.make_box(f"Escrivaninha_Pe_{lx}_{ly}", (0.045, 0.045, 0.72), (dx + lx, dy + ly, 0.36), mats["lamp_base"], bevel=0.005, outline_thickness=0.005)
    helpers.make_box("Monitor_Base", (0.18, 0.14, 0.025), (dx, dy + 0.10, 0.775), mats["lamp_base"], bevel=0.004, outline_thickness=0.004)
    helpers.make_box("Monitor_Corpo", (0.50, 0.035, 0.32), (dx, dy + 0.12, 0.99), mats["lamp_base"], bevel=0.006, outline_thickness=0.006)
    helpers.make_box("Monitor_Tela", (0.44, 0.015, 0.26), (dx, dy + 0.10, 0.99), mats["monitor"], bevel=0.001, outline=False, cast_shadow=False)

    # Cadeira simples
    cx, cy = 1.06, 1.06
    helpers.make_box("Cadeira_Assento", (0.42, 0.40, 0.045), (cx, cy, 0.44), mats["blanket"], bevel=0.012, outline_thickness=0.006)
    helpers.make_box("Cadeira_Encosto", (0.40, 0.045, 0.36), (cx, cy - 0.18, 0.65), mats["blanket"], bevel=0.012, outline_thickness=0.006)
    helpers.make_cylinder("Cadeira_Haste", 0.025, 0.025, 0.42, (cx, cy, 0.21), mats["lamp_base"], segments=12, outline_thickness=0.004)

    # 7. Quadro e prateleira na parede
    helpers.make_box("Quadro_Moldura", (0.64, 0.04, 0.48), (-0.75, 1.83, 1.56), mats["poster_frame"], bevel=0.008, outline_thickness=0.007)
    helpers.make_box("Quadro_Tela", (0.56, 0.02, 0.40), (-0.75, 1.815, 1.56), mats["poster_art"], bevel=0.002, outline=False)
    helpers.make_box("Prateleira", (0.76, 0.22, 0.035), (1.06, 1.75, 1.56), mats["desk_wood"], bevel=0.006, outline_thickness=0.006)
    for i, off in enumerate((-0.24, -0.18, -0.12, 0.16)):
        helpers.make_box(f"PratLivro_{i}", (0.045, 0.16, 0.20 + (i % 2) * 0.04), (1.06 + off, 1.74, 1.68), mats["book"] if i % 2 == 0 else mats["pillow"], bevel=0.004, outline_thickness=0.004)

    # 8. Props opcionais por variação
    if "estante_extra" in opt_set:
        helpers.make_box("Estante_Lateral", (0.44, 0.30, 1.35), (1.76, 1.68, 0.675), mats["desk_wood"], bevel=0.008, outline_thickness=0.007)
    if "almofada_chao" in opt_set:
        helpers.make_cylinder("Almofada_Chao", 0.24, 0.22, 0.12, (0.35, -0.05, 0.06), mats["pillow"], segments=18, outline_thickness=0.006)
    if "mochila_canto" in opt_set:
        helpers.make_box("Mochila_Corpo", (0.30, 0.18, 0.38), (0.52, 1.52, 0.19), mats["pillow"], bevel=0.03, outline_thickness=0.007)
    if "pilha_livros" in opt_set:
        for idx, dz in enumerate((0.775, 0.805, 0.835)):
            helpers.make_box(f"DeskLivro_{idx}", (0.20, 0.15, 0.026), (dx - 0.34, dy - 0.06, dz), mats["book"], bevel=0.003, rotation=(0, 0, idx * 0.18), outline_thickness=0.004)
