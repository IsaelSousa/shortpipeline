"""Testes da Fase 2C: oclusão de props na mão, squash de giro nas transições e caminhada natural."""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from engine25d.character import leg_segment
from engine25d.scene import load_scene_data
from shortpipeline.scene3d.character_export import (
    VIEW_TRANSITION_FRAMES,
    compute_frame_view_transitions,
    export_character_sequence,
)
from shortpipeline.scene3d.pipeline import render_project
from shortpipeline.scene3d.schema import load_project_data

HAS_BLENDER = Path("/usr/bin/blender").is_file() or shutil.which("blender") is not None


def _load_walk_char(view: str, *, height: float = 1.0, build: str = "regular", action: str = "andar"):
    scene_dict = {
        "width": 320,
        "height": 480,
        "fps": 30,
        "duration": 1.6,
        "layers": [
            {
                "type": "character",
                "id": "p",
                "x": 0.0,
                "y": 180.0,
                "scale": 1.0,
                "style": {"body": "masculine", "outfit": "jacket", "view": view, "height": height, "build": build},
            }
        ],
        "events": [{"time": 0.0, "character": "p", "action": {"name": action, "duration": 1.6}}],
    }
    return load_scene_data(scene_dict, Path(__file__)).layers[0]


def test_hand_depth_by_view_and_smooth_interpolation(tmp_path: Path):
    orbit_data = {
        "set": "rua_noite",
        "luz": "dia",
        "duracao": 4.0,
        "cameras": [
            {
                "inicio": 0.0,
                "fim": 4.0,
                "posicao": [0.0, 0.0, 1.35],
                "alvo": [0.0, -1.8, 1.10],
                "lens": 34.0,
                "movimento": "orbita",
                "angulo_graus": 360.0,
            }
        ],
        "personagens": [
            {
                "id": "ator",
                "posicao": [0.0, -1.8, 0.0],
                "direcao": [0.0, -1.0, 0.0],
                "style": {"body": "masculine", "outfit": "jacket"},
            }
        ],
    }
    scene_spec = load_project_data(orbit_data).cenas[0]
    exported = export_character_sequence(
        scene_spec, scene_spec.personagens[0], tmp_path / "orbit", fps=30, render_height=960, preview=True
    )

    metas = [
        json.loads((tmp_path / "orbit" / f"frame_{f:04d}.json").read_text(encoding="utf-8"))
        for f in range(1, exported.frame_count + 1)
    ]

    front_pure = [m for m in metas if m["view"] == "front" and "view_blend" not in m]
    prof_pure = [m for m in metas if m["view"] == "profile" and "view_blend" not in m]
    back_pure = [m for m in metas if m["view"] == "back" and "view_blend" not in m]
    assert front_pure and prof_pure and back_pure

    # Front: ambas as mãos à frente (-Y)
    assert front_pure[0]["anchors"]["left_hand"]["local_m"][1] < -0.04
    assert front_pure[0]["anchors"]["right_hand"]["local_m"][1] < -0.04

    # Profile: left_hand (mão distante) atrás (+Y), right_hand (mão próxima) à frente (-Y)
    assert prof_pure[0]["anchors"]["left_hand"]["local_m"][1] > 0.04
    assert prof_pure[0]["anchors"]["right_hand"]["local_m"][1] < -0.04

    # Back: ambas as mãos atrás (+Y) para oclusão pelo corpo
    assert back_pure[0]["anchors"]["left_hand"]["local_m"][1] > 0.04
    assert back_pure[0]["anchors"]["right_hand"]["local_m"][1] > 0.04

    # Sem saltos abruptos (pop) de profundidade Y quadro a quadro
    for key in ("left_hand", "right_hand"):
        ys = [m["anchors"][key]["local_m"][1] for m in metas]
        max_step = max(abs(b - a) for a, b in zip(ys, ys[1:]))
        assert max_step < 0.04


def test_view_transitions_use_ring_ordering_and_horizontal_turn_squash():
    assert VIEW_TRANSITION_FRAMES == 7

    # Rotação rápida de 180° dentro do mesmo shot: front -> back deve passar pelas vistas intermediárias
    fast_turn = {
        "set": "sala",
        "luz": "dia",
        "duracao": 1.0,
        "cameras": [
            {"inicio": 0.0, "fim": 1.0, "posicao": [0.0, -3.0, 1.3], "alvo": [0.0, -0.5, 1.1], "movimento": "fixa"}
        ],
        "personagens": [
            {
                "id": "ator",
                "posicao": [0.0, -0.5, 0.0],
                "direcao": [0.0, -1.0, 0.0],
                "movimentos": [
                    {"inicio": 0.3, "fim": 0.35, "destino": [0.0, -0.45, 0.0]},
                ],
                "style": {"body": "neutral", "outfit": "tee"},
            }
        ],
    }
    # Força troca instantânea front -> profile -> back via direção em marcas de movimento
    fast_turn["personagens"][0]["movimentos"] = [
        {"inicio": 0.25, "fim": 0.30, "destino": [0.2, -0.5, 0.0]},
        {"inicio": 0.55, "fim": 0.60, "destino": [0.2, -0.3, 0.0]},
    ]
    spec = load_project_data(fast_turn).cenas[0]
    views, blends, turn_scales = compute_frame_view_transitions(spec, spec.personagens[0], fps=30, total_frames=30)

    assert views[0][0] == "front"
    assert any(v == "back" for v, _ in views)
    # Nunca mistura front diretamente com profile ou back num mesmo quadro
    for blend in blends:
        names = {v for v, _, _ in blend}
        assert not ({"front", "profile"} <= names)
        assert not ({"front", "back"} <= names)
        assert not ({"three_quarter", "back"} <= names)

    # Durante as transições, scale.x tem queda suave de 15-25% no ponto médio e retorna a 1.0 fora
    sxs = [s[0] for s in turn_scales]
    min_sx = min(sxs)
    assert 0.75 <= min_sx <= 0.85
    assert turn_scales[0] == (1.0, 1.0, 1.0)
    assert turn_scales[-1] == (1.0, 1.0, 1.0)


def test_profile_walk_biomechanics_and_heel_strike():
    for height in (0.75, 1.0, 1.25):
        ch = _load_walk_char("profile", height=height)
        walk = ch.actions["walk"][0]
        seg = leg_segment(ch.legs)
        sample_root = lambda m: {k: tr.at(m) for k, tr in ch.tracks.items()}
        root = sample_root(0.0)

        period = 0.8
        n_samples = 80
        stance_mid_bends = []
        swing_bends = []
        hip_ys = []
        torso_hip_diffs = []
        stance_xs = []
        swing_xs = []

        for i in range(n_samples):
            t = i * (period / n_samples)
            phase = (t / period) % 1.0
            joints_pose, *_ = ch.pose(t)
            legs = ch.walking_joints(t, walk, root, sample_root)

            thigh = legs["left_thigh"]
            shin = legs["left_shin"]
            foot = legs["left_foot"]
            knee_bend = (shin.angle - thigh.angle + 180) % 360 - 180

            hip_ys.append(thigh.y)
            torso_hip_diffs.append(thigh.y - joints_pose["torso"].y)
            # Joelho nunca dobra para trás e perna não estica além de 2*seg
            knee = thigh.attach(0, seg)
            assert knee.x >= min(thigh.x, foot.x) - 1e-3
            assert math.hypot(foot.x - thigh.x, foot.y - thigh.y) <= 2 * seg + 1e-3

            if phase < 0.55:
                stance_xs.append(foot.x)
                if 0.22 <= phase <= 0.34:
                    stance_mid_bends.append(abs(knee_bend))
            else:
                swing_xs.append(foot.x)
                swing_bends.append(abs(knee_bend))

        # Perna de apoio quase reta no meio do apoio (<= 18 graus)
        assert stance_mid_bends and max(stance_mid_bends) <= 18.0
        # Joelho da perna de balanço dobra moderadamente (entre 35 e 60 graus)
        assert 35.0 <= max(swing_bends) <= 60.0
        # Quadril sobe/desce levemente e tronco acompanha sem descolar
        bob_range = max(hip_ys) - min(hip_ys)
        assert 1.5 * (ch.legs / 139.0) <= bob_range <= 4.5 * (ch.legs / 139.0)
        assert max(torso_hip_diffs) - min(torso_hip_diffs) < 2.5
        # Caminha para frente: pé apoiado recua (+x -> -x), pé no ar avança (-x -> +x)
        assert stance_xs[0] > stance_xs[-1]
        assert swing_xs[-1] > swing_xs[0]

        # Calcanhar toca primeiro (ângulo negativo no início do apoio), depois fica plano
        strike = ch.walking_joints(0.0, walk, root, sample_root)["left_foot"]
        mid_st = ch.walking_joints(0.24, walk, root, sample_root)["left_foot"]
        push_off = ch.walking_joints(0.43, walk, root, sample_root)["left_foot"]
        assert strike.angle < -10.0
        assert abs(mid_st.angle) < 1.0
        assert push_off.angle > 10.0


def test_three_quarter_and_back_walks_keep_anatomy_and_hip_alignment():
    for view in ("three_quarter", "back"):
        ch = _load_walk_char(view)
        walk = ch.actions["walk"][0]
        seg = leg_segment(ch.legs)
        sample_root = lambda m: {k: tr.at(m) for k, tr in ch.tracks.items()}
        root = sample_root(0.0)

        for step in range(24):
            t = step * 0.05
            joints_pose, *_ = ch.pose(t)
            legs = ch.walking_joints(t, walk, root, sample_root)
            if view == "back":
                assert legs["left_foot"].x > legs["right_foot"].x
            else:
                assert legs["right_foot"].x > legs["left_foot"].x
            for side in ("left", "right"):
                thigh = legs[f"{side}_thigh"]
                foot = legs[f"{side}_foot"]
                assert math.hypot(foot.x - thigh.x, foot.y - thigh.y) <= 2 * seg + 1e-3
                assert abs((thigh.y - joints_pose["torso"].y) - 4.0) < 2.5


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender não encontrado no sistema.")
def test_back_view_occludes_hand_prop_behind_body_in_blender(tmp_path: Path):
    def _render_view(view_name: str, out_name: str) -> Image.Image:
        data = {
            "set": "sala",
            "luz": "dia",
            "duracao": 0.3,
            "cameras": [
                {
                    "inicio": 0.0,
                    "fim": 0.3,
                    "posicao": [0.0, -2.5, 1.15],
                    "alvo": [0.0, -0.2, 1.0],
                    "lens": 45.0,
                    "movimento": "fixa",
                }
            ],
            "personagens": [
                {
                    "id": "ator",
                    "posicao": [0.0, -0.2, 0.0],
                    "direcao": [0.0, -1.0, 0.0],
                    "view": view_name,
                    "style": {"body": "masculine", "outfit": "jacket"},
                    "acoes": [{"tempo": 0.0, "acao": "mao_queixo", "duracao": 0.3}],
                }
            ],
            "objetos": [
                {
                    "id": "caneca",
                    "tipo": "procedural",
                    "modelo": "caneca",
                    "cor": "#00EE22",
                    "anexo": {
                        "tipo": "mao",
                        "personagem": "ator",
                        "mao": "right_hand",
                    },
                }
            ],
        }
        spec = load_project_data(data)
        out_mp4 = tmp_path / f"{out_name}.mp4"
        rep = render_project(spec, out_mp4, preview=True, cache_dir=tmp_path / f"cache_{out_name}")
        frame_path = rep.scenes[0].render_frames_dir / "frame_0003.png"
        return Image.open(frame_path).convert("RGB")

    img_front = np.asarray(_render_view("front", "front"))
    img_back = np.asarray(_render_view("back", "back"))

    # A caneca é verde vivo (#00EE22): na região do rosto/queixo fica visível em front e ocluída pelo corpo em back.
    def green_count(arr: np.ndarray) -> int:
        crop = arr[250:420, 200:340]
        r, g, b = crop[..., 0].astype(int), crop[..., 1].astype(int), crop[..., 2].astype(int)
        return int(((g > 140) & (g - r > 50) & (g - b > 50)).sum())

    assert green_count(img_front) > 400
    assert green_count(img_back) < 50
