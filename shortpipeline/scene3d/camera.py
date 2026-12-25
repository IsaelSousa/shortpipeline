"""Avaliação determinística de movimentos de câmera respeitando limites do set."""
from __future__ import annotations

import math
from typing import Any, Callable

from .sets import CameraLimits, clamp_camera_point

Vec3 = tuple[float, float, float]

CAMERA_MOVEMENTS = frozenset({
    "fixa",
    "aproxima",
    "afasta",
    "panoramica",
    "orbita",
    "orbita_limitada",
    "segue",
})


def smoothstep(t: float) -> float:
    p = max(0.0, min(1.0, t))
    return p * p * (3.0 - 2.0 * p)


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _lerp3(a: Vec3, b: Vec3, t: float) -> Vec3:
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def _norm(a: Vec3) -> float:
    return math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)


def evaluate_shot_pose(
    *,
    movimento: str,
    posicao: Vec3,
    alvo: Vec3,
    lens: float,
    progress: float,
    limits: CameraLimits,
    intensidade: float = 0.35,
    angulo_graus: float = 18.0,
    deslocamento: Vec3 | None = None,
    posicao_final: Vec3 | None = None,
    alvo_final: Vec3 | None = None,
    target_start: Vec3 | None = None,
    target_now: Vec3 | None = None,
) -> tuple[Vec3, Vec3, float]:
    """Calcula (posicao, alvo, lens) da câmera num instante normalizado progress in [0, 1]."""
    k = smoothstep(progress)
    mov = "orbita" if movimento == "orbita_limitada" else movimento

    pos = posicao
    tgt = alvo
    cur_lens = lens

    if mov == "fixa":
        pass
    elif mov == "aproxima":
        if posicao_final is not None:
            pos = _lerp3(posicao, posicao_final, k)
        else:
            delta = _sub(alvo, posicao)
            dist = _norm(delta)
            if dist > 0.9:
                max_step = max(0.0, dist - 0.85)
                step = min(max_step, dist * max(0.05, min(0.75, intensidade)))
                pos = _add(posicao, _scale(delta, (step / dist) * k))
        if alvo_final is not None:
            tgt = _lerp3(alvo, alvo_final, k)
    elif mov == "afasta":
        if posicao_final is not None:
            pos = _lerp3(posicao, posicao_final, k)
        else:
            delta = _sub(posicao, alvo)
            dist = _norm(delta)
            if dist > 1e-5:
                step = dist * max(0.05, min(0.85, intensidade))
                pos = _add(posicao, _scale(delta, (step / dist) * k))
        if alvo_final is not None:
            tgt = _lerp3(alvo, alvo_final, k)
    elif mov == "panoramica":
        if alvo_final is not None:
            tgt = _lerp3(alvo, alvo_final, k)
        else:
            shift = deslocamento if deslocamento is not None else (0.9 * max(0.2, intensidade / 0.35), 0.0, 0.0)
            # Centraliza a varredura ao redor do alvo original (-0.5 -> +0.5)
            tgt = _add(alvo, _scale(shift, k - 0.5))
        if posicao_final is not None:
            pos = _lerp3(posicao, posicao_final, k)
    elif mov == "orbita":
        # Órbita azimutal ao redor de alvo (limitada a +-45° em orbita_limitada), mantendo altura suave.
        max_arc = 45.0 if movimento == "orbita_limitada" else 360.0
        arc_deg = max(-max_arc, min(max_arc, angulo_graus))
        angle = math.radians(arc_deg) * (k - 0.5)
        rel = _sub(posicao, alvo)
        c, s = math.cos(angle), math.sin(angle)
        rx = rel[0] * c - rel[1] * s
        ry = rel[0] * s + rel[1] * c
        pos = (alvo[0] + rx, alvo[1] + ry, posicao[2])
        if alvo_final is not None:
            tgt = _lerp3(alvo, alvo_final, k)
    elif mov == "segue":
        if target_start is not None and target_now is not None:
            delta_char = _sub(target_now, target_start)
            pos = _add(posicao, delta_char)
            tgt = _add(alvo, delta_char)
        if posicao_final is not None:
            pos = _lerp3(pos, posicao_final, k)
        if alvo_final is not None:
            tgt = _lerp3(tgt, alvo_final, k)
    else:
        raise ValueError(f"Movimento de câmera desconhecido: {movimento}")

    pos = clamp_camera_point(pos, limits)
    cur_lens = max(limits.lens[0], min(limits.lens[1], cur_lens))
    return pos, tgt, cur_lens


def eval_tremor_intensity(tremor_intervals: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None, t: float) -> float:
    """Retorna a intensidade efetiva de tremor sísmico no instante `t` (com rampa suave nas bordas)."""
    if not tremor_intervals:
        return 0.0
    total = 0.0
    for iv in tremor_intervals:
        inicio = float(iv["inicio"])
        fim = float(iv["fim"])
        if t < inicio - 1e-6 or t > fim + 1e-6 or fim <= inicio:
            continue
        amp = max(0.0, float(iv.get("intensidade", 1.0)))
        ramp = min(0.15, (fim - inicio) * 0.25)
        if ramp > 1e-6:
            fade = min(1.0, max(0.0, (t - inicio) / ramp), max(0.0, (fim - t) / ramp))
        else:
            fade = 1.0
        total = max(total, amp * fade)
    return total


def eval_tremor_camera_offsets(
    tremor_intervals: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
    t: float,
) -> tuple[Vec3, Vec3]:
    """Calcula deslocamento determinístico (delta_pos, delta_alvo) para shake sísmico da câmera."""
    amp = eval_tremor_intensity(tremor_intervals, t)
    if amp <= 1e-6:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    dx = amp * 0.022 * (0.60 * math.sin(t * 37.0) + 0.40 * math.sin(t * 61.3 + 1.1))
    dy = amp * 0.014 * (0.60 * math.cos(t * 43.0 + 0.5) + 0.40 * math.sin(t * 71.7))
    dz = amp * 0.026 * (0.65 * math.sin(t * 49.0 + 2.0) + 0.35 * math.cos(t * 79.1))
    tx = amp * 0.032 * (0.65 * math.sin(t * 41.0 + 0.7) + 0.35 * math.cos(t * 67.0))
    ty = amp * 0.012 * math.sin(t * 33.0 + 1.9)
    tz = amp * 0.035 * (0.65 * math.cos(t * 53.0 + 1.4) + 0.35 * math.sin(t * 73.0))
    return (dx, dy, dz), (tx, ty, tz)


_TREMOR_SWAY_INCLUDE = (
    "abajur", "luminaria", "lamp", "quadro", "poster", "moldura",
    "prateleira", "pratlivro", "desklivro", "monitor", "janela_travessa",
)
_TREMOR_SWAY_EXCLUDE = (
    "parede", "chao", "teto", "rodape", "ceu", "tapete", "quadro_luz",
)


def is_tremor_sway_object(name: str) -> bool:
    """Identifica objetos do set (luminárias, quadros, prateleiras) que balançam durante o tremor."""
    low = str(name or "").lower()
    if any(tok in low for tok in _TREMOR_SWAY_EXCLUDE):
        return False
    return any(tok in low for tok in _TREMOR_SWAY_INCLUDE)


def eval_character_world_pos(
    start_pos: Vec3,
    moves: list[tuple[float, float, Vec3]],
    t: float,
) -> Vec3:
    """Interpola a posição 3D do personagem no chão ao longo dos deslocamentos."""
    cur = start_pos
    for inicio, fim, dest in moves:
        if t < inicio:
            return cur
        if t <= fim and fim > inicio:
            u = smoothstep((t - inicio) / (fim - inicio))
            return _lerp3(cur, dest, u)
        cur = dest
    return cur


def _normalize_xy(vec: Vec3) -> tuple[float, float] | None:
    mag = math.hypot(vec[0], vec[1])
    if mag < 1e-6:
        return None
    return (vec[0] / mag, vec[1] / mag)


def eval_character_world_dir(
    start_pos: Vec3,
    start_dir: Vec3,
    moves: list[tuple[float, float, Vec3, Vec3 | None]],
    t: float,
) -> Vec3:
    """Retorna a direção horizontal normalizada para onde o personagem olha no instante t."""
    cur_pos = start_pos
    cur_dir = _normalize_xy(start_dir) or (0.0, -1.0)
    for inicio, fim, dest, dest_dir in moves:
        if t < inicio:
            return (cur_dir[0], cur_dir[1], 0.0)
        move_dir = _normalize_xy((dest[0] - cur_pos[0], dest[1] - cur_pos[1], 0.0))
        if t <= fim and fim > inicio:
            d = move_dir or cur_dir
            return (d[0], d[1], 0.0)
        cur_pos = dest
        if dest_dir is not None:
            cur_dir = _normalize_xy(dest_dir) or cur_dir
        elif move_dir is not None:
            cur_dir = move_dir
    return (cur_dir[0], cur_dir[1], 0.0)


def resolve_billboard_view(
    char_pos: Vec3,
    char_dir: Vec3,
    cam_pos: Vec3,
    *,
    prev_view: str | None = None,
) -> tuple[str, bool]:
    """Escolhe ('front'|'three_quarter'|'profile'|'back', flip_left) pelo ângulo câmera vs personagem.

    No plano XY do mundo (câmera em -Y olhando para +Y), cam_right = (-to_cam_y, to_cam_x).
    side_dot >= 0 significa personagem voltado para a direita da tela; side_dot < 0 para a esquerda (flip=True).
    """
    to_cam = _normalize_xy((cam_pos[0] - char_pos[0], cam_pos[1] - char_pos[1], 0.0))
    facing = _normalize_xy(char_dir)
    if to_cam is None or facing is None:
        return ("front", False)

    forward_dot = facing[0] * to_cam[0] + facing[1] * to_cam[1]
    cam_right = (-to_cam[1], to_cam[0])
    side_dot = facing[0] * cam_right[0] + facing[1] * cam_right[1]
    angle_deg = math.degrees(math.atan2(abs(side_dot), forward_dot))

    if prev_view == "front":
        view = (
            "front" if angle_deg <= 28.0
            else "three_quarter" if angle_deg <= 65.0
            else "profile" if angle_deg <= 115.0
            else "back"
        )
    elif prev_view == "three_quarter":
        view = (
            "front" if angle_deg < 22.0
            else "three_quarter" if angle_deg <= 68.0
            else "profile" if angle_deg <= 115.0
            else "back"
        )
    elif prev_view == "profile":
        view = (
            "front" if angle_deg < 22.0
            else "three_quarter" if angle_deg < 62.0
            else "profile" if angle_deg <= 118.0
            else "back"
        )
    elif prev_view == "back":
        view = (
            "front" if angle_deg < 22.0
            else "three_quarter" if angle_deg < 62.0
            else "profile" if angle_deg < 112.0
            else "back"
        )
    else:
        view = (
            "front" if angle_deg <= 25.0
            else "three_quarter" if angle_deg <= 65.0
            else "profile" if angle_deg <= 115.0
            else "back"
        )

    flip = False if view in ("front", "back") else (side_dot < 0.0)
    return (view, flip)


def closest_camera_distance(
    *,
    duration: float,
    fps: int,
    char_pos_fn: Callable[[float], Vec3],
    shot_evaluator: Callable[[float], tuple[Vec3, Vec3, float]],
    samples_per_sec: int = 4,
) -> tuple[float, float]:
    """Retorna (menor_distancia_m, maior_lens_mm) entre câmera e personagem na cena."""
    steps = max(2, int(math.ceil(duration * samples_per_sec)) + 1)
    min_dist = 1e9
    max_lens = 24.0
    # Mede até o centro do tronco (z + 0.95m) para estimar distância real ao plano
    for i in range(steps):
        t = min(duration, (i / max(1, steps - 1)) * duration)
        cam_pos, _, lens = shot_evaluator(t)
        cpos = char_pos_fn(t)
        chest = (cpos[0], cpos[1], cpos[2] + 0.95)
        dist = _norm(_sub(cam_pos, chest))
        if dist < min_dist:
            min_dist = dist
        if lens > max_lens:
            max_lens = lens
    return max(0.5, min_dist), max_lens


def compute_shot_dof(
    *,
    cam_pos: Vec3,
    cam_tgt: Vec3,
    lens: float,
    preset: str | None,
    alvo_personagem: str | None,
    char_states: dict[str, tuple[Vec3, float, bool]],
    prop_positions: dict[str, Vec3] | None = None,
    dof_enabled: bool = True,
    fstop_override: float | None = None,
    enquadramento: str | None = None,
) -> tuple[bool, float, float]:
    """Calcula (use_dof, aperture_fstop, focus_distance) para focar no falante ou alvo do plano."""
    if not dof_enabled:
        return (False, 8.0, max(0.5, _norm(_sub(cam_pos, cam_tgt))))

    props = prop_positions or {}
    focus_pt: Vec3 | None = None

    if alvo_personagem and alvo_personagem in char_states:
        cpos, h, _ = char_states[alvo_personagem]
        focus_pt = (cpos[0], cpos[1], cpos[2] + 1.38 * h)
    elif alvo_personagem and alvo_personagem in props:
        focus_pt = props[alvo_personagem]
    else:
        speakers = [(cid, st) for cid, st in char_states.items() if st[2]]
        if speakers:
            _, (cpos, h, _) = min(
                speakers,
                key=lambda item: _norm(_sub((item[1][0][0], item[1][0][1], item[1][0][2] + 1.38 * item[1][1]), cam_tgt)),
            )
            focus_pt = (cpos[0], cpos[1], cpos[2] + 1.38 * h)
        elif char_states:
            _, (cpos, h, _) = min(
                char_states.items(),
                key=lambda item: _norm(_sub((item[1][0][0], item[1][0][1], item[1][0][2] + 1.38 * item[1][1]), cam_tgt)),
            )
            focus_pt = (cpos[0], cpos[1], cpos[2] + 1.38 * h)
        else:
            focus_pt = cam_tgt

    focus_dist = max(0.35, _norm(_sub(cam_pos, focus_pt)))
    if fstop_override is not None:
        fstop = float(fstop_override)
    else:
        norm_dist = focus_dist * (36.0 / max(15.0, lens))
        fstop = max(2.4, min(10.0, 1.2 + 1.8 * norm_dist))
        if enquadramento == "close_rosto" or (preset and preset.startswith("close")):
            fstop = min(fstop, 3.5)
        elif preset in ("aberto", "de_cima"):
            fstop = max(fstop, 7.5)
    return (True, round(fstop, 2), round(focus_dist, 4))
