"""Exportação de personagens 2.5D do engine25d em sequência RGBA + anchors por quadro."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

from engine25d.character import ACTION_DURATIONS, HIP_SPREAD, Pose
from engine25d.render import render_frame
from engine25d.scene import Track, load_scene_data

from .camera import (
    closest_camera_distance,
    eval_character_world_dir,
    eval_character_world_pos,
    evaluate_shot_pose,
    resolve_billboard_view,
    smoothstep,
)
from .schema import CharacterSpec, SceneSpec

# Escala física padrão: 1 unidade do engine25d (a scale=1) = 5 mm (0.005 m).
# Um personagem height=1.0 (~354 unidades) mede ~1.77 m de altura real.
METERS_PER_UNIT = 0.005
BASE_CANVAS_UNITS_W = 330.0
BASE_CANVAS_UNITS_H = 416.0
ROOT_OFFSET_FROM_CENTER_UNITS = 186.0
SHOE_SOLE_BELOW_ROOT_UNITS = 2.2
VIEW_TRANSITION_FRAMES = 7
TURN_SQUASH_DIP = 0.22
TURN_STRETCH_Z = 0.02
HAND_DEPTH_M = 0.06
THREE_QUARTER_FAR_HAND_DEPTH_M = -0.045

VIEW_RING: tuple[tuple[str, bool], ...] = (
    ("front", False),
    ("three_quarter", False),
    ("profile", False),
    ("back", False),
    ("profile", True),
    ("three_quarter", True),
)


@dataclass(frozen=True)
class ExportedCharacter:
    id: str
    frames_dir: Path
    meta_path: Path
    frame_count: int
    width: int
    height: int
    plane_w: float
    plane_h: float
    z_bottom: float
    char_scale: float


def bleed_transparent_rgb(image: Image.Image, iterations: int = 3) -> Image.Image:
    """Propaga cores RGB de borda para pixels transparentes para evitar halo escuro bilinear."""
    if iterations <= 0:
        return image
    bbox = image.getbbox()
    if bbox is None:
        return image
    w, h = image.size
    x0 = max(0, bbox[0] - iterations)
    y0 = max(0, bbox[1] - iterations)
    x1 = min(w, bbox[2] + iterations)
    y1 = min(h, bbox[3] + iterations)

    arr = np.array(image, dtype=np.uint8)
    sub = arr[y0:y1, x0:x1]
    rgb = sub[..., :3]
    filled = sub[..., 3] > 0
    for _ in range(iterations):
        if filled.all():
            break
        pad_rgb = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
        pad_ok = np.pad(filled, ((1, 1), (1, 1)), mode="constant", constant_values=False)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny = slice(1 + dy, 1 + dy + rgb.shape[0])
            nx = slice(1 + dx, 1 + dx + rgb.shape[1])
            take = (~filled) & pad_ok[ny, nx]
            if take.any():
                rgb[take] = pad_rgb[ny, nx][take]
                filled[take] = True
    return Image.fromarray(arr, mode="RGBA")


def _even(value: float) -> int:
    return max(2, int(math.ceil(value / 2.0)) * 2)


def _build_shot_evaluator(
    scene_spec: SceneSpec,
) -> Callable[[float], tuple[tuple[float, float, float], tuple[float, float, float], float]]:
    char_pos_by_id = {
        c.id: (
            lambda spec: lambda t: eval_character_world_pos(
                spec.posicao, [(m.inicio, m.fim, m.destino) for m in spec.movimentos], t
            )
        )(c)
        for c in scene_spec.personagens
    }

    def shot_eval(t: float) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
        shot = scene_spec.cameras[_shot_index_at(scene_spec, t)]
        span = max(1e-6, shot.fim - shot.inicio)
        progress = max(0.0, min(1.0, (t - shot.inicio) / span))
        t_fn = char_pos_by_id.get(shot.alvo_personagem) if shot.alvo_personagem else None
        return evaluate_shot_pose(
            movimento=shot.movimento,
            posicao=shot.posicao,
            alvo=shot.alvo,
            lens=shot.lens,
            progress=progress,
            limits=scene_spec.manifest.limites_camera,
            intensidade=shot.intensidade,
            angulo_graus=shot.angulo_graus,
            deslocamento=shot.deslocamento,
            posicao_final=shot.posicao_final,
            alvo_final=shot.alvo_final,
            target_start=t_fn(shot.inicio) if t_fn else None,
            target_now=t_fn(t) if t_fn else None,
        )

    return shot_eval


def compute_character_export_height(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    *,
    render_height: int,
    preview: bool,
) -> int:
    """Calcula a altura em px necessária para o personagem ficar nítido no plano mais próximo."""
    height_factor = float(char_spec.style.get("height", 1.0))
    plane_h = BASE_CANVAS_UNITS_H * height_factor * METERS_PER_UNIT
    moves = [(m.inicio, m.fim, m.destino) for m in char_spec.movimentos]

    def char_pos_at(t: float) -> tuple[float, float, float]:
        return eval_character_world_pos(char_spec.posicao, moves, t)

    shot_eval = _build_shot_evaluator(scene_spec)

    min_dist, max_lens = closest_camera_distance(
        duration=scene_spec.duracao,
        fps=30,
        char_pos_fn=char_pos_at,
        shot_evaluator=shot_eval,
    )
    # Em câmera vertical do Blender (sensor_fit=AUTO, sensor_width=36mm),
    # a altura projetada na tela é render_height * (plane_h * lens) / (dist * 36.0).
    projected_px = render_height * (plane_h * max_lens) / (min_dist * 36.0)
    target_px = projected_px * 1.15
    lo, hi = (480, 1280) if preview else (720, 2400)
    return _even(max(lo, min(hi, target_px)))


def _action_active_at(char_spec: CharacterSpec, acao: str, t: float) -> bool:
    for a in char_spec.acoes:
        if a.acao != acao:
            continue
        dur = a.duracao if a.duracao is not None else ACTION_DURATIONS.get(acao, 1.5)
        if a.tempo - 1e-6 <= t <= a.tempo + dur + 1e-6:
            return True
    return False


def resolve_character_gaze_target_at(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    t: float,
    cam_pos: tuple[float, float, float],
) -> tuple[tuple[float, float, float] | None, bool, bool]:
    """Resolve (target_world_pos, turn_body, is_explicit) para o olhar do personagem no instante t."""
    target_id: str | None = None
    is_explicit = False
    for g in char_spec.olhar:
        if g.inicio - 1e-6 <= t <= g.fim + 1e-6:
            target_id = g.alvo
            is_explicit = True

    if target_id is None:
        is_walking = any(m.inicio - 1e-6 <= t <= m.fim + 1e-6 for m in char_spec.movimentos)
        is_speaking = _action_active_at(char_spec, "falar", t)
        if not is_walking and not is_speaking and not char_spec.estatico:
            for other in scene_spec.personagens:
                if other.id != char_spec.id and _action_active_at(other, "falar", t):
                    target_id = other.id
                    break

    if target_id is None:
        return (None, False, False)

    if target_id == "camera":
        return (cam_pos, True, is_explicit)

    for other in scene_spec.personagens:
        if other.id == target_id:
            opos = eval_character_world_pos(
                other.posicao, [(m.inicio, m.fim, m.destino) for m in other.movimentos], t
            )
            oh = float(other.style.get("height", 1.0))
            if other.pose == "deitado":
                return ((opos[0] - 0.35 * oh, opos[1], opos[2] + 0.18 * oh), True, is_explicit)
            if other.pose == "sentado":
                return ((opos[0], opos[1], opos[2] + 1.15 * oh), True, is_explicit)
            return ((opos[0], opos[1], opos[2] + 1.55 * oh), True, is_explicit)

    for prop in scene_spec.objetos:
        if prop.id == target_id:
            if prop.anexo.tipo == "marca":
                return (prop.anexo.posicao, True, is_explicit)
            holder_id = prop.anexo.personagem
            if holder_id == char_spec.id:
                cpos = eval_character_world_pos(
                    char_spec.posicao, [(m.inicio, m.fim, m.destino) for m in char_spec.movimentos], t
                )
                return ((cpos[0] + 0.12, cpos[1] - 0.25, cpos[2] + 1.05), False, is_explicit)
            for other in scene_spec.personagens:
                if other.id == holder_id:
                    opos = eval_character_world_pos(
                        other.posicao, [(m.inicio, m.fim, m.destino) for m in other.movimentos], t
                    )
                    return ((opos[0], opos[1], opos[2] + 1.05), True, is_explicit)

    if target_id in scene_spec.manifest.marcas:
        mpos = scene_spec.manifest.marcas[target_id].posicao
        return ((mpos[0], mpos[1], mpos[2] + 1.0), True, is_explicit)

    return (None, False, False)



def _clamp_gaze_facing(
    gaze: tuple[float, float], cpos: tuple[float, float, float], cam_pos: tuple[float, float, float]
) -> tuple[float, float, float]:
    """Looking at something never turns the character's back to the camera: at most a profile."""
    tx, ty = cam_pos[0] - cpos[0], cam_pos[1] - cpos[1]
    mag = math.hypot(tx, ty)
    if mag < 1e-6:
        return (gaze[0], gaze[1], 0.0)
    tx, ty = tx / mag, ty / mag
    dot = gaze[0] * tx + gaze[1] * ty
    if dot >= 0.0:
        return (gaze[0], gaze[1], 0.0)
    sx, sy = gaze[0] - dot * tx, gaze[1] - dot * ty
    if math.hypot(sx, sy) < 1e-6:
        return (tx, ty, 0.0)
    return (sx + 0.15 * tx, sy + 0.15 * ty, 0.0)

def compute_frame_views(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    *,
    fps: int,
    total_frames: int,
) -> list[tuple[str, bool]]:
    """Determina (view, flip) por quadro pelo ângulo relativo entre câmera, olhar e personagem."""
    shot_eval = _build_shot_evaluator(scene_spec)
    pos_moves = [(m.inicio, m.fim, m.destino) for m in char_spec.movimentos]
    dir_moves = [
        (
            m.inicio,
            m.fim,
            m.destino,
            scene_spec.manifest.marcas[m.marca].direcao if m.marca and m.marca in scene_spec.manifest.marcas else None,
        )
        for m in char_spec.movimentos
    ]

    views: list[tuple[str, bool]] = []
    prev_view: str | None = None
    for idx in range(total_frames):
        t = min(scene_spec.duracao, idx / fps)
        cam_pos, _, _ = shot_eval(t)
        cpos = eval_character_world_pos(char_spec.posicao, pos_moves, t)
        cdir = eval_character_world_dir(char_spec.posicao, char_spec.direcao, dir_moves, t)
        gaze_target, turn_body, is_explicit = resolve_character_gaze_target_at(
            scene_spec, char_spec, t, cam_pos
        )
        is_walking = any(m.inicio - 1e-6 <= t <= m.fim + 1e-6 for m in char_spec.movimentos)
        if gaze_target is not None and turn_body and (is_explicit or not is_walking):
            gdx, gdy = gaze_target[0] - cpos[0], gaze_target[1] - cpos[1]
            if math.hypot(gdx, gdy) >= 0.08:
                cdir = _clamp_gaze_facing((gdx, gdy), cpos, cam_pos)
        preset_front = any(
            sh.inicio - 1e-6 <= t <= sh.fim + 1e-6 and sh.preset is not None and sh.movimento != "orbita"
            for sh in scene_spec.cameras
        )
        if not is_walking and preset_front and char_spec.view == "auto":
            # Set presets frame the marks from the front, so a character standing still there faces
            # the lens (at most a profile). Free-form cameras placed behind still get the back view.
            cdir = _clamp_gaze_facing((cdir[0], cdir[1]), cpos, cam_pos)
        view, flip = resolve_billboard_view(cpos, cdir, cam_pos, prev_view=prev_view)
        prev_view = view
        if char_spec.view != "auto":
            view = char_spec.view
            if view in ("front", "back"):
                flip = False
            else:
                dx = cam_pos[0] - cpos[0]
                dy = cam_pos[1] - cpos[1]
                cam_mag = math.hypot(dx, dy)
                dir_mag = math.hypot(cdir[0], cdir[1])
                if cam_mag >= 1e-6 and dir_mag >= 1e-6:
                    to_cam = (dx / cam_mag, dy / cam_mag)
                    facing = (cdir[0] / dir_mag, cdir[1] / dir_mag)
                    side_dot = facing[0] * (-to_cam[1]) + facing[1] * to_cam[0]
                    flip = side_dot < 0.0
        views.append((view, flip))
    _lock_close_shot_views(scene_spec, views, fps)
    return views


def _lock_close_shot_views(scene_spec: SceneSpec, views: list[tuple[str, bool]], fps: int) -> None:
    """A close-up holds one view for the whole shot: a front/profile crossfade on a face doubles the eyes."""
    for idx_shot, shot in enumerate(scene_spec.cameras):
        if not (isinstance(shot.preset, str) and shot.preset.startswith("close")):
            continue
        frames = [
            i for i in range(len(views))
            if _shot_index_at(scene_spec, min(scene_spec.duracao, i / fps)) == idx_shot
        ]
        if not frames:
            continue
        counts: dict[tuple[str, bool], int] = {}
        for i in frames:
            counts[views[i]] = counts.get(views[i], 0) + 1
        held = max(counts, key=lambda v: (counts[v], -frames.index(next(i for i in frames if views[i] == v))))
        for i in frames:
            views[i] = held


def compute_gaze_and_motion_tracks(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    *,
    view_name: str,
    flip: bool,
    fps: int,
    total_frames: int,
) -> dict[str, list[dict[str, float]]]:
    """Gera tracks de olhar (gaze_x, gaze_y, head_angle) e movimento horizontal (motion_x) por quadro."""
    shot_eval = _build_shot_evaluator(scene_spec)
    pos_moves = [(m.inicio, m.fim, m.destino) for m in char_spec.movimentos]
    height_factor = float(char_spec.style.get("height", 1.0))

    gx_kfs: list[dict[str, float]] = []
    gy_kfs: list[dict[str, float]] = []
    ha_kfs: list[dict[str, float]] = []
    mx_kfs: list[dict[str, float]] = []

    cum_screen_m = 0.0
    prev_pos: tuple[float, float, float] | None = None
    last_t = -1.0

    for idx in range(total_frames):
        t = round(min(scene_spec.duracao, idx / fps), 6)
        if t <= last_t:
            continue
        last_t = t
        cam_pos, _, _ = shot_eval(t)
        cpos = eval_character_world_pos(char_spec.posicao, pos_moves, t)

        to_cam_x, to_cam_y = cam_pos[0] - cpos[0], cam_pos[1] - cpos[1]
        cm = max(1e-6, math.hypot(to_cam_x, to_cam_y))
        cam_right = (-to_cam_y / cm, to_cam_x / cm)

        if prev_pos is not None:
            dp_x, dp_y = cpos[0] - prev_pos[0], cpos[1] - prev_pos[1]
            cum_screen_m += dp_x * cam_right[0] + dp_y * cam_right[1]
        prev_pos = cpos

        motion_units = (-cum_screen_m if flip else cum_screen_m) / METERS_PER_UNIT
        mx_kfs.append({"time": t, "value": round(motion_units, 3)})

        target_pos, _, _ = resolve_character_gaze_target_at(scene_spec, char_spec, t, cam_pos)
        if target_pos is None or view_name == "back":
            gx, gy, ha = 0.0, 0.0, 0.0
        else:
            eye_z = cpos[2] + 1.55 * height_factor
            dx = target_pos[0] - cpos[0]
            dy = target_pos[1] - cpos[1]
            dz = target_pos[2] - eye_z
            horiz = math.hypot(dx, dy)
            pitch_deg = math.degrees(math.atan2(dz, max(0.25, horiz)))
            screen_dx = dx * cam_right[0] + dy * cam_right[1]
            local_dx = -screen_dx if flip else screen_dx
            if view_name == "profile":
                ha = max(-18.0, min(18.0, -pitch_deg * 0.45))
                gx = 1.4
                gy = max(-1.2, min(1.2, -pitch_deg / 18.0))
            elif view_name == "three_quarter":
                ha = max(-14.0, min(14.0, -pitch_deg * 0.35))
                gx = max(-2.2, min(2.2, (local_dx / max(0.4, horiz)) * 2.2))
                gy = max(-1.3, min(1.3, -pitch_deg / 18.0))
            else:
                ha = max(-10.0, min(10.0, (local_dx / max(0.5, horiz)) * 7.0))
                gx = max(-2.5, min(2.5, (local_dx / max(0.4, horiz)) * 2.6))
                gy = max(-1.4, min(1.4, -pitch_deg / 16.0))
        gx_kfs.append({"time": t, "value": round(gx, 3)})
        gy_kfs.append({"time": t, "value": round(gy, 3)})
        ha_kfs.append({"time": t, "value": round(ha, 3)})

    out: dict[str, list[dict[str, float]]] = {}
    if any(abs(k["value"]) > 1e-3 for k in gx_kfs):
        out["gaze_x"] = gx_kfs
    if any(abs(k["value"]) > 1e-3 for k in gy_kfs):
        out["gaze_y"] = gy_kfs
    if any(abs(k["value"]) > 1e-3 for k in ha_kfs):
        out["head_angle"] = ha_kfs
    if any(abs(k["value"]) > 1e-3 for k in mx_kfs):
        out["motion_x"] = mx_kfs
    return out


def _shot_index_at(scene_spec: SceneSpec, t: float) -> int:
    last_idx = len(scene_spec.cameras) - 1
    for idx, candidate in enumerate(scene_spec.cameras):
        if idx == last_idx:
            return idx
        if candidate.inicio - 1e-6 <= t < candidate.fim - 1e-6:
            return idx
    return last_idx


def _smootherstep(t: float) -> float:
    p = max(0.0, min(1.0, t))
    return p * p * p * (p * (p * 6.0 - 15.0) + 10.0)


def _ring_path(start: tuple[str, bool], end: tuple[str, bool]) -> list[tuple[str, bool]]:
    """Retorna o menor caminho no anel de vistas (sem pular vistas intermediárias)."""
    if start == end:
        return [start]
    if start not in VIEW_RING or end not in VIEW_RING:
        return [start, end]
    n = len(VIEW_RING)
    i0 = VIEW_RING.index(start)
    i1 = VIEW_RING.index(end)
    fwd = (i1 - i0) % n
    bwd = (i0 - i1) % n
    step_dir = 1 if fwd <= bwd else -1
    steps = min(fwd, bwd)
    return [VIEW_RING[(i0 + step_dir * k) % n] for k in range(steps + 1)]


def _hand_depth_m(view: str, anchor_name: str) -> float:
    """Profundidade local Y (m) da mão relativa ao billboard (-Y = frente, +Y = trás)."""
    slot = "right_hand" if anchor_name == "hand" else anchor_name
    if slot not in ("left_hand", "right_hand"):
        return 0.0
    if view == "back":
        return HAND_DEPTH_M
    if view == "profile":
        # Em profile, left_hand é o braço distante (atrás do torso) e right_hand é o próximo.
        return HAND_DEPTH_M if slot == "left_hand" else -HAND_DEPTH_M
    if view == "three_quarter":
        return THREE_QUARTER_FAR_HAND_DEPTH_M if slot == "left_hand" else -HAND_DEPTH_M
    return -HAND_DEPTH_M


def compute_frame_view_transitions(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    *,
    fps: int,
    total_frames: int,
    transition_frames: int = VIEW_TRANSITION_FRAMES,
) -> tuple[
    list[tuple[str, bool]],
    list[list[tuple[str, bool, float]]],
    list[tuple[float, float, float]],
]:
    """Calcula vistas alvo, blends ordenados no anel de vistas e squash horizontal de giro."""
    frame_views = compute_frame_views(scene_spec, char_spec, fps=fps, total_frames=total_frames)
    blends: list[list[tuple[str, bool, float]]] = []
    turn_scales: list[tuple[float, float, float]] = []

    active_path: list[tuple[str, bool]] = []
    path_pos = 0.0
    step_speed = 0.0
    prev_shot_idx = -1
    allow_ring = char_spec.view == "auto"

    for idx, target in enumerate(frame_views):
        t = min(scene_spec.duracao, idx / fps)
        shot_idx = _shot_index_at(scene_spec, t)

        if idx == 0 or shot_idx != prev_shot_idx or transition_frames <= 0:
            active_path = [target]
            path_pos = 0.0
            step_speed = 0.0
        else:
            if len(active_path) <= 1:
                cur_view = active_path[0]
                if target != cur_view:
                    active_path = _ring_path(cur_view, target) if allow_ring else [cur_view, target]
                    path_pos = 0.0
                    step_speed = (len(active_path) - 1) / (transition_frames + 1)
            elif target != active_path[-1]:
                ext = _ring_path(active_path[-1], target)[1:] if allow_ring else [target]
                if ext:
                    active_path.extend(ext)
                    remaining = max(1e-6, (len(active_path) - 1) - path_pos)
                    step_speed = max(step_speed, remaining / (transition_frames + 1))

            if len(active_path) > 1:
                path_pos += step_speed
                if path_pos >= len(active_path) - 1 - 1e-6:
                    active_path = [active_path[-1]]
                    path_pos = 0.0
                    step_speed = 0.0

        prev_shot_idx = shot_idx

        if len(active_path) <= 1:
            only = active_path[0]
            blends.append([(only[0], only[1], 1.0)])
            turn_scales.append((1.0, 1.0, 1.0))
        else:
            total_segs = len(active_path) - 1
            seg_idx = min(total_segs - 1, max(0, int(math.floor(path_pos))))
            u = max(0.0, min(1.0, path_pos - seg_idx))
            v_a = active_path[seg_idx]
            v_b = active_path[seg_idx + 1]
            w_b = _smootherstep(u)
            w_a = 1.0 - w_b
            entries: list[tuple[str, bool, float]] = []
            if w_a > 1e-6:
                entries.append((v_a[0], v_a[1], round(w_a, 6)))
            if w_b > 1e-6:
                entries.append((v_b[0], v_b[1], round(w_b, 6)))
            if not entries:
                entries.append((v_b[0], v_b[1], 1.0))
            entries.sort(key=lambda item: (item[2], item[0] == target[0] and item[1] == target[1]))
            blends.append(entries)

            arc_u = max(0.0, min(1.0, path_pos / total_segs))
            bell = math.sin(math.pi * arc_u)
            sx = round(1.0 - TURN_SQUASH_DIP * bell, 5)
            sz = round(1.0 + TURN_STRETCH_Z * bell, 5)
            turn_scales.append((sx, 1.0, sz))

    return frame_views, blends, turn_scales


def compute_frame_view_blends(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    *,
    fps: int,
    total_frames: int,
    transition_frames: int = VIEW_TRANSITION_FRAMES,
) -> tuple[list[tuple[str, bool]], list[list[tuple[str, bool, float]]]]:
    """Calcula a vista alvo e os pesos de crossfade suave (~6-8 quadros) dentro de cada shot."""
    frame_views, blends, _ = compute_frame_view_transitions(
        scene_spec,
        char_spec,
        fps=fps,
        total_frames=total_frames,
        transition_frames=transition_frames,
    )
    return frame_views, blends


def blend_rgba_sprites(weighted_images: list[tuple[Image.Image, float]]) -> Image.Image:
    """Mescla múltiplas sprites RGBA em alfa pré-multiplicado para crossfade suave sem halo."""
    if len(weighted_images) == 1:
        return weighted_images[0][0]
    first_arr = np.asarray(weighted_images[0][0], dtype=np.float32)
    pm_rgb = np.zeros((*first_arr.shape[:2], 3), dtype=np.float32)
    alpha_sum = np.zeros((*first_arr.shape[:2], 1), dtype=np.float32)
    for img, weight in weighted_images:
        if weight <= 0.0:
            continue
        arr = np.asarray(img, dtype=np.float32)
        a = arr[..., 3:4] / 255.0
        pm_rgb += weight * (arr[..., :3] * a)
        alpha_sum += weight * a
    out = np.zeros_like(first_arr)
    mask = alpha_sum[..., 0] > 1e-6
    out[mask, :3] = np.clip(pm_rgb[mask] / alpha_sum[mask], 0.0, 255.0)
    out[..., 3:4] = np.clip(alpha_sum * 255.0, 0.0, 255.0)
    return Image.fromarray(out.astype(np.uint8), mode="RGBA")


def _blend_anchors(weighted_anchors: list[tuple[dict[str, dict[str, Any]], float]]) -> dict[str, dict[str, Any]]:
    if len(weighted_anchors) == 1:
        return weighted_anchors[0][0]
    keys = weighted_anchors[0][0].keys()
    out: dict[str, dict[str, Any]] = {}
    for key in keys:
        px_x = sum(w * a[key]["px"][0] for a, w in weighted_anchors)
        px_y = sum(w * a[key]["px"][1] for a, w in weighted_anchors)
        uv_u = sum(w * a[key]["uv"][0] for a, w in weighted_anchors)
        uv_v = sum(w * a[key]["uv"][1] for a, w in weighted_anchors)
        lx = sum(w * a[key]["local_m"][0] for a, w in weighted_anchors)
        ly = sum(w * a[key]["local_m"][1] for a, w in weighted_anchors)
        lz = sum(w * a[key]["local_m"][2] for a, w in weighted_anchors)
        sin_r = sum(w * math.sin(math.radians(a[key]["rotation_deg"])) for a, w in weighted_anchors)
        cos_r = sum(w * math.cos(math.radians(a[key]["rotation_deg"])) for a, w in weighted_anchors)
        rot_deg = math.degrees(math.atan2(sin_r, cos_r))
        out[key] = {
            "px": [round(px_x, 2), round(px_y, 2)],
            "uv": [round(uv_u, 6), round(uv_v, 6)],
            "local_m": [round(lx, 5), round(ly, 5), round(lz, 5)],
            "rotation_deg": round(rot_deg, 3),
        }
    return out


def _foot_anchors(ch: Any, t: float, root_state: dict[str, float]) -> dict[str, tuple[float, float, float]]:
    joints, *_ = ch.pose(t)
    walk = ch._action_at("walk", t)
    walking = walk is not None and walk.strength and root_state["scale"]
    if walking:
        def sample_root(moment: float) -> dict[str, float]:
            return {key: track.at(moment) for key, track in ch.tracks.items()}

        foot_joints = ch.walking_joints(t, walk, root_state, sample_root)
    elif ch.stance == "deitado":
        foot_joints = ch.lying_legs(joints["torso"])
    elif ch.stance == "sentado" and ch.view == "profile":
        foot_joints = ch.seated_profile_legs(joints["torso"])
    elif ch.actions.get("shield"):
        foot_joints = ch.braced_legs(joints["torso"])
    else:
        foot_joints = {
            "left_foot": Pose(-ch.width * HIP_SPREAD, -10.0, 0.0),
            "right_foot": Pose(ch.width * HIP_SPREAD, -10.0, 0.0),
        }

    orientation = Pose(root_state["x"], root_state["y"], root_state["rotation"])
    scale = root_state["scale"]
    out: dict[str, tuple[float, float, float]] = {}
    for slot in ("left_foot", "right_foot"):
        p = foot_joints[slot]
        # Centro da sola: y+10 relativo ao tornozelo
        world = orientation.attach(p.x * scale, (p.y + 10.0) * scale, p.angle)
        out[slot] = (world.x, world.y, world.angle)
    return out


def _gate_speech_tracks(
    ch: Any,
    falar_windows: list[tuple[float, float]],
) -> Any:
    """Restringe os envelopes de fala do áudio às janelas em que o personagem fala."""
    if not ch.speech or not falar_windows:
        return ch
    gated: list[Track] = []
    for track in ch.speech:
        new_vals = []
        for t, val in zip(track.times, track.values):
            active = any((a - 0.05) <= t <= (b + 0.05) for a, b in falar_windows)
            new_vals.append(val if active else 0.0)
        gated.append(Track(track.times, tuple(new_vals), track.easings))
    return replace(ch, speech=tuple(gated))


def build_engine25d_scene_dict(
    char_spec: CharacterSpec,
    *,
    duration: float,
    fps: int,
    canvas_w: int,
    canvas_h: int,
    char_scale: float,
    char_y_px: float,
    view: str = "front",
    speech_audio: Path | None = None,
    speech_words: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None = None,
    extra_tracks: dict[str, list[dict[str, float]]] | None = None,
) -> dict[str, Any]:
    """Monta o dicionário de cena do engine25d para exportar o personagem."""
    has_falar = any(a.acao == "falar" for a in char_spec.acoes)
    has_audio = speech_audio is not None and speech_audio.is_file()
    has_words = bool(speech_words)
    use_audio_lip = has_falar and (has_audio or has_words)
    events = []
    for a in char_spec.acoes:
        if use_audio_lip and a.acao == "falar":
            continue
        act: dict[str, Any] = {"name": a.acao, "strength": a.intensidade}
        if a.duracao is not None:
            act["duration"] = a.duracao
        events.append({"time": a.tempo, "character": char_spec.id, "action": act})

    char_layer: dict[str, Any] = {
        "type": "character",
        "id": char_spec.id,
        "x": 0.0,
        "y": char_y_px,
        "scale": char_scale,
        "pose": char_spec.pose,
        "still": char_spec.estatico,
        "style": {**char_spec.style, "ground_shadow": False, "view": view},
    }
    if char_spec.estatico:
        char_layer["secondary_motion"] = False
    if extra_tracks:
        char_layer.update(extra_tracks)

    payload: dict[str, Any] = {
        "width": canvas_w,
        "height": canvas_h,
        "fps": fps,
        "duration": duration,
        "background": "#000000",
        "layers": [char_layer],
        "events": events,
    }
    if use_audio_lip:
        entry: dict[str, Any] = {
            "character": char_spec.id,
            "mode": "speech",
            "play": False,
            "time": 0.0,
        }
        if has_audio and speech_audio is not None:
            entry["src"] = str(speech_audio.resolve())
        if has_words and speech_words is not None:
            entry["words"] = list(speech_words)
        payload["audio_analysis"] = [entry]
    return payload


def _export_context(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    *,
    fps: int,
    render_height: int,
    preview: bool,
    speech_audio: Path | None,
    word_timings: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None,
) -> dict[str, Any]:
    """Monta tudo o que a exportação precisa (determinístico: cada processo reconstrói igual)."""
    height_factor = float(char_spec.style.get("height", 1.0))
    base_canvas_w = 440.0 if char_spec.pose == "deitado" else BASE_CANVAS_UNITS_W
    unit_w = base_canvas_w * max(1.0, height_factor)
    unit_h = BASE_CANVAS_UNITS_H * height_factor

    canvas_h = compute_character_export_height(
        scene_spec, char_spec, render_height=render_height, preview=preview
    )
    char_scale = canvas_h / unit_h
    canvas_w = _even(unit_w * char_scale)
    unit_w = canvas_w / char_scale  # ajusta exato após arredondamento par

    root_offset_units = ROOT_OFFSET_FROM_CENTER_UNITS * height_factor
    char_y_px = root_offset_units * char_scale

    plane_w = unit_w * METERS_PER_UNIT
    plane_h = unit_h * METERS_PER_UNIT
    # Posiciona o plano de modo que a sola dos sapatos fique exatamente em z = 0.0
    v_sole = 0.5 - (root_offset_units + SHOE_SOLE_BELOW_ROOT_UNITS) / unit_h
    z_bottom = -v_sole * plane_h

    total = max(1, int(math.ceil(scene_spec.duracao * fps)))
    frame_views, frame_blends, turn_scales = compute_frame_view_transitions(
        scene_spec, char_spec, fps=fps, total_frames=total
    )
    audio_src = speech_audio or scene_spec.audio
    words_src = list(word_timings) if word_timings is not None else list(scene_spec.word_timings)
    falar_windows = [
        (a.tempo, min(scene_spec.duracao, a.tempo + (a.duracao or ACTION_DURATIONS["falar"])))
        for a in char_spec.acoes
        if a.acao == "falar"
    ]

    scenes_by_view: dict[tuple[str, bool], Any] = {}
    needed_views = dict.fromkeys(
        (view_name, b_flip)
        for blend_list in frame_blends
        for view_name, b_flip, _ in blend_list
    )
    for view_name, b_flip in needed_views:
        extra_tracks = compute_gaze_and_motion_tracks(
            scene_spec,
            char_spec,
            view_name=view_name,
            flip=b_flip,
            fps=fps,
            total_frames=total,
        )
        e25d_dict = build_engine25d_scene_dict(
            char_spec,
            duration=scene_spec.duracao,
            fps=fps,
            canvas_w=canvas_w,
            canvas_h=canvas_h,
            char_scale=char_scale,
            char_y_px=char_y_px,
            view=view_name,
            speech_audio=audio_src,
            speech_words=words_src,
            extra_tracks=extra_tracks,
        )
        sc = load_scene_data(e25d_dict, Path(__file__))
        if (audio_src is not None or words_src) and falar_windows:
            gated_ch = _gate_speech_tracks(sc.layers[0], falar_windows)
            sc = replace(sc, layers=(gated_ch, *sc.layers[1:]))
        scenes_by_view[(view_name, b_flip)] = sc

    return {
        "canvas_w": canvas_w,
        "canvas_h": canvas_h,
        "char_scale": char_scale,
        "plane_w": plane_w,
        "plane_h": plane_h,
        "z_bottom": z_bottom,
        "total": total,
        "frame_views": frame_views,
        "frame_blends": frame_blends,
        "turn_scales": turn_scales,
        "scenes_by_view": scenes_by_view,
    }


def _anchor_entry(
    ctx: dict[str, Any], ax: float, ay: float, rot: float, *, flip: bool = False, local_y: float = 0.0
) -> dict[str, Any]:
    canvas_w, canvas_h = ctx["canvas_w"], ctx["canvas_h"]
    if flip:
        ax = -ax
        rot = -rot
    u = 0.5 + ax / canvas_w
    v = 0.5 - ay / canvas_h
    local_x = (u - 0.5) * ctx["plane_w"]
    local_z = ctx["z_bottom"] + v * ctx["plane_h"]
    return {
        "px": [round(canvas_w * u, 2), round(canvas_h * (1.0 - v), 2)],
        "uv": [round(u, 6), round(v, 6)],
        "local_m": [round(local_x, 5), round(local_y, 5), round(local_z, 5)],
        "rotation_deg": round(float(rot), 3),
    }


def _sample_anchors(ctx: dict[str, Any], ch: Any, t: float, *, flip: bool, view_name: str) -> dict[str, dict[str, Any]]:
    root_state = ch.anchor(t, "root")
    feet = _foot_anchors(ch, t, root_state)
    payload = {
        "root": _anchor_entry(ctx, root_state["x"], root_state["y"], root_state["rotation"], flip=flip),
        "left_foot": _anchor_entry(ctx, *feet["left_foot"], flip=flip),
        "right_foot": _anchor_entry(ctx, *feet["right_foot"], flip=flip),
    }
    for name in ("head", "hand", "left_hand", "right_hand"):
        st = ch.anchor(t, name)
        payload[name] = _anchor_entry(
            ctx, st["x"], st["y"], st["rotation"], flip=flip, local_y=_hand_depth_m(view_name, name)
        )
    return payload


def _write_export_frames(
    ctx: dict[str, Any], scene_spec: SceneSpec, char_spec: CharacterSpec, output_dir: Path, fps: int,
    indices: range,
) -> None:
    for idx in indices:
        view_name, flip = ctx["frame_views"][idx]
        blend_entries = ctx["frame_blends"][idx]
        turn_scale = ctx["turn_scales"][idx]
        t = min(scene_spec.duracao, idx / fps)
        frame_num = idx + 1

        weighted_images: list[tuple[Image.Image, float]] = []
        weighted_anchors: list[tuple[dict[str, dict[str, Any]], float]] = []
        for b_view, b_flip, weight in blend_entries:
            e25d_scene = ctx["scenes_by_view"][(b_view, b_flip)]
            ch = e25d_scene.layers[0]
            t_clamped = min(e25d_scene.duration, t)
            raw_img = render_frame(e25d_scene, t_clamped, transparent=True)
            if b_flip:
                raw_img = raw_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            weighted_images.append((raw_img, weight))
            weighted_anchors.append((_sample_anchors(ctx, ch, t_clamped, flip=b_flip, view_name=b_view), weight))

        blended_img = blend_rgba_sprites(weighted_images)
        img = bleed_transparent_rgb(blended_img)
        img.save(output_dir / f"frame_{frame_num:04d}.png", format="PNG", compress_level=1)

        anchors_payload = _blend_anchors(weighted_anchors)
        frame_meta: dict[str, Any] = {
            "frame": frame_num,
            "time": round(t, 6),
            "character_id": char_spec.id,
            "view": view_name,
            "flip": flip,
            "anchors": anchors_payload,
        }
        if len(blend_entries) > 1:
            frame_meta["view_blend"] = [
                {"view": b_view, "flip": b_flip, "weight": weight}
                for b_view, b_flip, weight in blend_entries
            ]
        if turn_scale != (1.0, 1.0, 1.0):
            frame_meta["turn_scale"] = list(turn_scale)
        (output_dir / f"frame_{frame_num:04d}.json").write_text(
            json.dumps(frame_meta, ensure_ascii=False), encoding="utf-8"
        )


def _export_chunk_worker(args: tuple) -> None:
    scene_spec, char_spec, output_dir, fps, render_height, preview, speech_audio, word_timings, start, stop = args
    ctx = _export_context(
        scene_spec, char_spec, fps=fps, render_height=render_height, preview=preview,
        speech_audio=speech_audio, word_timings=word_timings,
    )
    _write_export_frames(ctx, scene_spec, char_spec, Path(output_dir), fps, range(start, stop))


def export_workers() -> int:
    """Processos por exportação de personagem (SHORTPIPELINE_EXPORT_WORKERS sobrescreve)."""
    import os

    env = os.environ.get("SHORTPIPELINE_EXPORT_WORKERS")
    if env:
        try:
            return max(1, int(env))
        except ValueError:
            pass
    return max(1, min(6, (os.cpu_count() or 2) // 3))


def export_character_sequence(
    scene_spec: SceneSpec,
    char_spec: CharacterSpec,
    output_dir: Path,
    *,
    fps: int,
    render_height: int,
    preview: bool = False,
    speech_audio: Path | None = None,
    word_timings: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None = None,
    workers: int | None = None,
) -> ExportedCharacter:
    """Exporta sequência PNG RGBA + JSON de anchors por quadro para um personagem.

    Os quadros são independentes, então são divididos entre processos; o resultado é idêntico
    ao da exportação serial.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for old in output_dir.glob("frame_*.png"):
        old.unlink()
    for old in output_dir.glob("frame_*.json"):
        old.unlink()

    ctx = _export_context(
        scene_spec, char_spec, fps=fps, render_height=render_height, preview=preview,
        speech_audio=speech_audio, word_timings=word_timings,
    )
    total = ctx["total"]
    n = workers if workers is not None else export_workers()
    n = max(1, min(n, total // 24 or 1))
    if n <= 1:
        _write_export_frames(ctx, scene_spec, char_spec, output_dir, fps, range(total))
    else:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor

        step = math.ceil(total / n)
        chunks = [
            (scene_spec, char_spec, str(output_dir), fps, render_height, preview, speech_audio,
             list(word_timings) if word_timings is not None else None, a, min(total, a + step))
            for a in range(0, total, step)
        ]
        with ProcessPoolExecutor(max_workers=n, mp_context=mp.get_context("spawn")) as pool:
            for _ in pool.map(_export_chunk_worker, chunks):
                pass

    canvas_w, canvas_h = ctx["canvas_w"], ctx["canvas_h"]
    meta = {
        "character_id": char_spec.id,
        "fps": fps,
        "duration": scene_spec.duracao,
        "frame_count": total,
        "width": canvas_w,
        "height": canvas_h,
        "char_scale": round(ctx["char_scale"], 5),
        "plane_w": round(ctx["plane_w"], 5),
        "plane_h": round(ctx["plane_h"], 5),
        "z_bottom": round(ctx["z_bottom"], 5),
    }
    meta_path = output_dir / "meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    return ExportedCharacter(
        id=char_spec.id,
        frames_dir=output_dir,
        meta_path=meta_path,
        frame_count=total,
        width=canvas_w,
        height=canvas_h,
        plane_w=ctx["plane_w"],
        plane_h=ctx["plane_h"],
        z_bottom=ctx["z_bottom"],
        char_scale=ctx["char_scale"],
    )
