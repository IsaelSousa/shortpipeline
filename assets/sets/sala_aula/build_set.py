"""Construtor procedural do set 'sala_aula' para o motor Cena 3D."""
from __future__ import annotations

import math


def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:
    """Monta a sala de aula: lousa, mesa do professor, carteiras, janela, mapa, estante e luminárias."""
    opt_set = set(optional_props or ())
    emissive_cfg = preset_cfg.get("emissive", {})
    sky_cfg = emissive_cfg.get("sky", {"color": "#D6EEFF", "strength": 1.8})
    lamp_cfg = emissive_cfg.get("lamp_ceiling", {"color": "#F5F9FF", "strength": 1.3})

    keys = (
        "wall", "wainscot", "trim", "floor", "floor_line", "board", "board_frame", "chalk",
        "desk_wood", "desk_metal", "chair", "teacher_wood", "paper", "accent_red",
        "accent_blue", "accent_yellow", "accent_green", "window_frame", "cork", "door",
    )
    mats = {k: helpers.make_toon_material(f"SalaAula_{k}", *paleta[k]) for k in keys}
    mats["sky"] = helpers.make_emissive_material("SalaAula_Ceu", sky_cfg["color"], strength=float(sky_cfg["strength"]))
    mats["lamp"] = helpers.make_emissive_material("SalaAula_Luminaria", lamp_cfg["color"], strength=float(lamp_cfg["strength"]))

    accents = ("accent_red", "accent_blue", "accent_yellow", "accent_green")
    face_y = (math.radians(90), 0.0, 0.0)

    def box(name, size, loc, mat, bevel=0.006, thick=0.006, rot=(0.0, 0.0, 0.0)):
        helpers.make_box(name, size, loc, mats[mat], bevel=bevel, rotation=rot, outline=True, outline_thickness=thick)

    def flat(name, size, loc, mat, rot=(0.0, 0.0, 0.0)):
        helpers.make_box(name, size, loc, mats[mat], bevel=0.0, rotation=rot, outline=False, cast_shadow=False)

    # 1. Piso de tábuas
    helpers.make_box("Chao", (4.6, 7.4, 0.12), (0.0, -1.4, -0.06), mats["floor"], bevel=0.0, outline=False)
    for i in range(-5, 6):
        flat(f"Tabua_{i}", (0.010, 7.2, 0.002), (i * 0.40, -1.4, 0.001), "floor_line")
        for j in range(4):
            y = -3.8 + j * 1.55 + (i % 3) * 0.38
            flat(f"Emenda_{i}_{j}", (0.40, 0.010, 0.002), (i * 0.40 + 0.20, y, 0.0012), "floor_line")

    # 2. Parede de fundo, lambri, rodapé e teto
    helpers.make_box("Parede_Fundo", (4.6, 0.16, 3.5), (0.0, 2.18, 1.75), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Lambri_Fundo", (4.3, 0.02, 0.80), (0.0, 2.092, 0.40), mats["wainscot"], bevel=0.0, outline=False)
    box("Lambri_Friso", (4.3, 0.035, 0.045), (0.0, 2.08, 0.815), "trim", 0.004, 0.005)
    box("Rodape_Fundo", (4.3, 0.035, 0.10), (0.0, 2.075, 0.05), "trim", 0.004, 0.005)
    helpers.make_box("Teto", (4.6, 7.4, 0.12), (0.0, -1.4, 3.46), mats["wall"], bevel=0.0, outline=False)

    # 3. Parede esquerda com janela grande
    wx = -2.15
    for name, size, loc in (
        ("Parede_Esq_Frente", (0.16, 4.65, 3.5), (wx, -2.775, 1.75)),
        ("Parede_Esq_Tras", (0.16, 0.95, 3.5), (wx, 1.725, 1.75)),
        ("Parede_Esq_Baixo", (0.16, 1.70, 0.95), (wx, 0.40, 0.475)),
        ("Parede_Esq_Alto", (0.16, 1.70, 1.10), (wx, 0.40, 2.95)),
    ):
        helpers.make_box(name, size, loc, mats["wall"], bevel=0.0, outline=False)
    win_x = -2.08
    box("Janela_Peitoril", (0.22, 1.80, 0.05), (-2.06, 0.40, 0.96), "window_frame", 0.006, 0.008)
    box("Janela_Topo", (0.16, 1.78, 0.06), (win_x, 0.40, 2.40), "window_frame", 0.006, 0.008)
    for i, y in enumerate((-0.45, 0.12, 0.68, 1.25)):
        box(f"Janela_Montante_{i}", (0.10, 0.05, 1.44), (win_x, y, 1.69), "window_frame", 0.004, 0.006)
    box("Janela_Travessa", (0.08, 1.70, 0.04), (win_x, 0.40, 1.95), "window_frame", 0.003, 0.005)
    helpers.make_box("Ceu_Externo", (0.04, 3.0, 2.6), (-2.85, 0.40, 1.75), mats["sky"], bevel=0.0, outline=False, cast_shadow=False)

    # 4. Parede direita com porta e mural de cortiça
    helpers.make_box("Parede_Dir", (0.16, 7.4, 3.5), (2.15, -1.4, 1.75), mats["wall"], bevel=0.0, outline=False)
    helpers.make_box("Lambri_Dir", (0.02, 7.2, 0.80), (2.062, -1.4, 0.40), mats["wainscot"], bevel=0.0, outline=False)
    box("Porta", (0.04, 0.88, 2.10), (2.035, -1.45, 1.05), "door", 0.008, 0.008)
    box("Porta_Visor", (0.02, 0.34, 0.42), (2.008, -1.45, 1.55), "window_frame", 0.004, 0.005)
    helpers.make_sphere("Porta_Macaneta", 0.035, (1.98, -1.14, 1.02), mats["accent_yellow"], segments=12, rings=8, outline_thickness=0.004)
    box("Cortica_Moldura", (0.04, 1.14, 0.78), (2.045, 0.30, 1.55), "board_frame", 0.006, 0.007)
    flat("Cortica", (0.015, 1.04, 0.68), (2.02, 0.30, 1.55), "cork")
    for i, (dy, dz) in enumerate(((-0.32, 0.14), (0.02, 0.10), (0.33, 0.15), (-0.18, -0.17), (0.22, -0.15))):
        box(f"Cortica_Folha_{i}", (0.008, 0.22, 0.24), (2.006, 0.30 + dy, 1.55 + dz), "paper" if i % 2 == 0 else "accent_yellow",
            0.001, 0.003, (math.radians(-6 + i * 3), 0.0, 0.0))
        helpers.make_sphere(f"Cortica_Pino_{i}", 0.018, (1.992, 0.30 + dy, 1.65 + dz), mats[accents[i % 4]], segments=10, rings=6, outline_thickness=0.003)

    # 5. Lousa verde com moldura, giz e desenhos
    bx, bz = -0.18, 1.52
    box("Lousa_Moldura", (2.30, 0.05, 1.20), (bx, 2.075, bz), "board_frame", 0.010, 0.010)
    flat("Lousa_Quadro", (2.16, 0.02, 1.06), (bx, 2.042, bz), "board")
    box("Lousa_Canaleta", (2.20, 0.10, 0.035), (bx, 2.01, 0.91), "board_frame", 0.006, 0.006)
    for i, off in enumerate((-0.70, -0.60, 0.52)):
        box(f"Giz_{i}", (0.075, 0.018, 0.016), (bx + off, 1.99, 0.937), "chalk" if i != 1 else "accent_yellow", 0.003, 0.002)
    box("Apagador", (0.17, 0.065, 0.05), (bx + 0.78, 1.99, 0.953), "teacher_wood", 0.008, 0.004)

    gy = 2.028
    # Título e linhas de texto em giz
    for row, (z, n, start) in enumerate(((1.92, 6, -0.45), (1.72, 7, -0.98), (1.56, 6, -0.98), (1.40, 5, -0.98))):
        x = bx + start
        for k in range(n):
            w = 0.07 + ((k * 3 + row) % 4) * 0.025
            flat(f"Texto_{row}_{k}", (w, 0.006, 0.030 if row == 0 else 0.020), (x + w / 2, gy, z), "accent_yellow" if row == 0 else "chalk")
            x += w + 0.035
    # Triângulo retângulo
    tx = bx + 0.46
    flat("Tri_Base", (0.46, 0.006, 0.016), (tx + 0.23, gy, 1.22), "chalk")
    flat("Tri_Altura", (0.016, 0.006, 0.34), (tx, gy, 1.39), "chalk")
    flat("Tri_Hipotenusa", (math.hypot(0.46, 0.34), 0.006, 0.016), (tx + 0.23, gy, 1.39), "chalk",
         (0.0, math.atan2(0.34, 0.46), 0.0))
    # Sol desenhado
    sx, sz = bx + 0.76, 1.78
    helpers.make_cylinder("Giz_Sol", 0.075, 0.075, 0.006, (sx, gy, sz), mats["accent_yellow"], segments=20, rotation=face_y, outline=False, cast_shadow=False)
    for k in range(8):
        a = k * math.pi / 4
        flat(f"Giz_Raio_{k}", (0.07, 0.006, 0.014), (sx + math.cos(a) * 0.14, gy, sz + math.sin(a) * 0.14), "accent_yellow", (0.0, -a, 0.0))
    # Conta simples
    for k, off in enumerate((-0.90, -0.72, -0.54, -0.36)):
        flat(f"Conta_{k}", (0.085, 0.006, 0.022), (bx + off, gy, 1.17), "chalk")
    flat("Conta_Mais", (0.022, 0.006, 0.085), (bx - 0.72, gy, 1.17), "chalk")

    # 6. Cartões coloridos e relógio acima da lousa
    for k in range(9):
        x = bx - 0.96 + k * 0.24
        box(f"Cartao_{k}", (0.18, 0.014, 0.17), (x, 2.085, 2.28), accents[k % 4], 0.003, 0.004)
        flat(f"Cartao_Letra_{k}", (0.06, 0.006, 0.085), (x, 2.074, 2.28), "paper")
    cz = 2.68
    helpers.make_cylinder("Relogio_Aro", 0.20, 0.20, 0.05, (bx, 2.075, cz), mats["accent_red"], segments=28, rotation=face_y, outline_thickness=0.008)
    helpers.make_cylinder("Relogio_Face", 0.165, 0.165, 0.012, (bx, 2.044, cz), mats["paper"], segments=28, rotation=face_y, outline=False)
    flat("Relogio_Minuto", (0.014, 0.006, 0.125), (bx, 2.034, cz + 0.055), "desk_metal")
    flat("Relogio_Hora", (0.090, 0.006, 0.018), (bx + 0.038, 2.032, cz), "desk_metal")

    # 7. Mapa-múndi à direita
    mx = 1.52
    box("Mapa_Fundo", (0.84, 0.025, 0.60), (mx, 2.083, 1.65), "accent_blue", 0.004, 0.006)
    box("Mapa_Haste_Topo", (0.92, 0.04, 0.04), (mx, 2.07, 1.97), "teacher_wood", 0.006, 0.005)
    box("Mapa_Haste_Base", (0.92, 0.04, 0.04), (mx, 2.07, 1.33), "teacher_wood", 0.006, 0.005)
    for i, (dx, dz, w, h) in enumerate(((-0.23, 0.11, 0.20, 0.17), (-0.17, -0.11, 0.11, 0.20), (0.07, 0.10, 0.13, 0.11),
                                        (0.10, -0.06, 0.13, 0.19), (0.25, 0.12, 0.22, 0.15), (0.28, -0.16, 0.13, 0.09))):
        box(f"Continente_{i}", (w, 0.008, h), (mx + dx, 2.064, 1.65 + dz), "accent_green", 0.003, 0.002)

    # 8. Estante baixa com livros no fundo à esquerda
    ex, ey = -1.68, 1.90
    box("Estante_Fundo", (0.68, 0.03, 1.06), (ex, ey + 0.15, 0.53), "teacher_wood", 0.004, 0.006)
    for sgn in (-1, 1):
        box(f"Estante_Lado_{sgn}", (0.04, 0.34, 1.06), (ex + sgn * 0.34, ey, 0.53), "teacher_wood", 0.006, 0.007)
    for i, z in enumerate((0.05, 0.38, 0.71, 1.06)):
        box(f"Estante_Prat_{i}", (0.72, 0.34, 0.035), (ex, ey, z), "teacher_wood", 0.005, 0.006)
    for row, z0 in enumerate((0.068, 0.398, 0.728)):
        x = ex - 0.29
        for k in range(8):
            w = 0.045 + ((k + row) % 3) * 0.010
            h = 0.20 + ((k * 2 + row) % 3) * 0.030
            box(f"Livro_{row}_{k}", (w, 0.22, h), (x + w / 2, ey - 0.02, z0 + h / 2), accents[(k + row) % 4], 0.004, 0.004)
            x += w + 0.012
    helpers.make_cylinder("Vaso", 0.055, 0.080, 0.13, (ex - 0.16, ey - 0.02, 1.143), mats["accent_red"], segments=16, outline_thickness=0.005)
    for i, (dx, dz) in enumerate(((0.0, 0.13), (-0.06, 0.09), (0.06, 0.10))):
        helpers.make_sphere(f"Planta_{i}", 0.065, (ex - 0.16 + dx, ey - 0.02, 1.17 + dz), mats["accent_green"], segments=12, rings=8, outline_thickness=0.004)

    # 9. Mesa e cadeira do professor
    px, py = 1.10, 1.46
    box("Prof_Tampo", (0.98, 0.52, 0.05), (px, py, 0.75), "teacher_wood", 0.012, 0.009)
    box("Prof_Painel", (0.90, 0.035, 0.52), (px, py - 0.20, 0.45), "teacher_wood", 0.008, 0.008)
    for sgn in (-1, 1):
        box(f"Prof_Lateral_{sgn}", (0.05, 0.46, 0.73), (px + sgn * 0.43, py, 0.365), "teacher_wood", 0.008, 0.007)
    box("Prof_Gaveta", (0.30, 0.012, 0.13), (px + 0.22, py - 0.224, 0.58), "board_frame", 0.003, 0.004)
    box("Prof_Cadeira_Assento", (0.40, 0.30, 0.05), (px, 1.89, 0.46), "accent_red", 0.012, 0.006)
    box("Prof_Cadeira_Encosto", (0.40, 0.05, 0.46), (px, 2.01, 0.80), "accent_red", 0.014, 0.006)
    helpers.make_cylinder("Prof_Cadeira_Haste", 0.030, 0.030, 0.44, (px, 1.89, 0.22), mats["desk_metal"], segments=12, outline_thickness=0.004)
    for i, mat in enumerate(("accent_blue", "accent_green", "accent_red")):
        box(f"Prof_Livro_{i}", (0.24, 0.17, 0.035), (px - 0.27, py, 0.793 + i * 0.036), mat, 0.004, 0.004, (0.0, 0.0, (i - 1) * 0.16))
    box("Prof_Papeis", (0.20, 0.26, 0.012), (px + 0.04, py - 0.05, 0.782), "paper", 0.002, 0.003, (0.0, 0.0, 0.12))
    helpers.make_sphere("Maca", 0.052, (px + 0.23, py - 0.10, 0.825), mats["accent_red"], segments=16, rings=10, outline_thickness=0.004)
    box("Maca_Folha", (0.035, 0.016, 0.012), (px + 0.248, py - 0.10, 0.882), "accent_green", 0.003, 0.002, (0.0, math.radians(-25), 0.0))
    helpers.make_cylinder("Porta_Lapis", 0.045, 0.045, 0.11, (px + 0.37, py + 0.08, 0.83), mats["accent_yellow"], segments=14, outline_thickness=0.004)
    for i, off in enumerate((-0.018, 0.0, 0.018)):
        helpers.make_cylinder(f"Lapis_{i}", 0.007, 0.007, 0.14, (px + 0.37 + off, py + 0.08, 0.92), mats[accents[i]],
                              segments=8, rotation=(0.0, off * 9.0, 0.0), outline_thickness=0.002)

    # 10. Carteiras dos alunos nas laterais (corredor central livre)
    desks = ((-1.66, -1.00), (-1.66, -0.12), (-1.66, 0.88), (1.66, -0.72), (1.66, 0.18), (1.66, 0.98))
    for i, (dx, dy) in enumerate(desks):
        box(f"Carteira_{i}_Tampo", (0.52, 0.38, 0.040), (dx, dy, 0.66), "desk_wood", 0.012, 0.008)
        box(f"Carteira_{i}_Gaveta", (0.44, 0.30, 0.075), (dx, dy + 0.01, 0.595), "desk_metal", 0.006, 0.005)
        for lx in (-0.22, 0.22):
            for ly in (-0.15, 0.15):
                box(f"Carteira_{i}_Pe_{lx}_{ly}", (0.032, 0.032, 0.64), (dx + lx, dy + ly, 0.32), "desk_metal", 0.004, 0.004)
        sy = dy - 0.33
        box(f"Cadeira_{i}_Assento", (0.34, 0.28, 0.035), (dx, sy, 0.40), "chair", 0.012, 0.006)
        box(f"Cadeira_{i}_Encosto", (0.34, 0.035, 0.18), (dx, sy - 0.14, 0.68), "chair", 0.014, 0.006)
        for lx in (-0.14, 0.14):
            box(f"Cadeira_{i}_PeF_{lx}", (0.028, 0.028, 0.39), (dx + lx, sy + 0.11, 0.195), "desk_metal", 0.003, 0.003)
            box(f"Cadeira_{i}_PeT_{lx}", (0.028, 0.028, 0.72), (dx + lx, sy - 0.13, 0.36), "desk_metal", 0.003, 0.003)
        box(f"Caderno_{i}", (0.17, 0.22, 0.016), (dx - 0.06, dy, 0.689), accents[i % 4], 0.003, 0.003, (0.0, 0.0, (i % 3 - 1) * 0.18))
        box(f"Lapis_Aluno_{i}", (0.014, 0.15, 0.012), (dx + 0.12, dy, 0.687), "accent_yellow", 0.002, 0.002, (0.0, 0.0, 0.25))

    # 11. Luminárias de teto
    for i, (lx, ly) in enumerate(((-0.85, -0.50), (0.85, -0.50), (-0.85, 1.10), (0.85, 1.10))):
        box(f"Luminaria_Caixa_{i}", (0.30, 0.90, 0.06), (lx, ly, 3.37), "window_frame", 0.008, 0.006)
        helpers.make_box(f"Luminaria_Luz_{i}", (0.24, 0.82, 0.02), (lx, ly, 3.332), mats["lamp"], bevel=0.002, outline=False, cast_shadow=False)

    # 12. Props opcionais por variação
    if "globo_mesa" in opt_set:
        gx, gyy = px + 0.18, py + 0.10
        helpers.make_cylinder("Globo_Base", 0.075, 0.060, 0.025, (gx, gyy, 0.788), mats["teacher_wood"], segments=18, outline_thickness=0.004)
        helpers.make_cylinder("Globo_Haste", 0.012, 0.012, 0.08, (gx, gyy, 0.838), mats["accent_yellow"], segments=10, outline_thickness=0.003)
        helpers.make_sphere("Globo", 0.115, (gx, gyy, 0.98), mats["accent_blue"], segments=20, rings=14, outline_thickness=0.005)
        helpers.make_sphere("Globo_Terra_A", 0.050, (gx - 0.035, gyy - 0.075, 1.01), mats["accent_green"], segments=12, rings=8, outline=False)
        helpers.make_sphere("Globo_Terra_B", 0.038, (gx + 0.055, gyy - 0.070, 0.94), mats["accent_green"], segments=12, rings=8, outline=False)
    if "planetas_suspensos" in opt_set:
        planets = ((-1.45, 2.62, 0.13, "accent_yellow"), (-1.05, 2.88, 0.07, "accent_red"),
                   (0.80, 2.74, 0.09, "accent_blue"), (1.35, 2.50, 0.12, "accent_green"))
        for i, (x, z, r, mat) in enumerate(planets):
            length = 3.40 - (z + r)
            helpers.make_cylinder(f"Planeta_Fio_{i}", 0.004, 0.004, length, (x, 1.72, z + r + length / 2), mats["desk_metal"], segments=6, outline=False)
            helpers.make_sphere(f"Planeta_{i}", r, (x, 1.72, z), mats[mat], segments=18, rings=12, outline_thickness=0.006)
        helpers.make_cylinder("Planeta_Anel", 0.19, 0.19, 0.012, (1.35, 1.72, 2.50), mats["paper"], segments=28,
                              rotation=(math.radians(14), math.radians(12), 0.0), outline_thickness=0.004)
    if "bandeirinhas" in opt_set:
        count = 17
        for k in range(count):
            t = k / (count - 1)
            x = -1.90 + 3.80 * t
            z = 3.10 - 0.18 * math.sin(math.pi * t)
            box(f"Bandeirinha_{k}", (0.11, 0.008, 0.11), (x, 1.86, z - 0.075), accents[k % 4], 0.002, 0.004, (0.0, math.radians(45), 0.0))
            slope = -0.18 * math.pi * math.cos(math.pi * t) / 3.80
            flat(f"Cordao_{k}", (0.245, 0.006, 0.008), (x, 1.86, z), "desk_metal", (0.0, -math.atan(slope), 0.0))
    if "baloes" in opt_set:
        for i, (dx, dz) in enumerate(((0.0, 0.0), (-0.15, -0.17), (0.14, -0.20))):
            x, z = 1.76 + dx, 2.45 + dz
            helpers.make_sphere(f"Balao_{i}", 0.13, (x, 1.80, z), mats[accents[i]], segments=18, rings=12, outline_thickness=0.006)
            flat(f"Balao_Fio_{i}", (0.006, 0.006, 0.36), (x, 1.80, z - 0.31), "desk_metal")
    if "mochilas_chao" in opt_set:
        for i, (x, y, mat) in enumerate(((-1.28, 0.62, "accent_red"), (1.30, -0.98, "accent_green"))):
            box(f"Mochila_{i}", (0.20, 0.17, 0.30), (x, y, 0.15), mat, 0.045, 0.007)
            box(f"Mochila_Bolso_{i}", (0.15, 0.04, 0.13), (x, y - 0.10, 0.11), "accent_yellow", 0.015, 0.004)
            box(f"Mochila_Alca_{i}", (0.09, 0.03, 0.05), (x, y, 0.32), "desk_metal", 0.008, 0.004)
