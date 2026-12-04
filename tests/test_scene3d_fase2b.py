"""Testes da Fase 2B: vista back, transições suaves de vista/espelhamento e equipamentos em todas as vistas."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from engine25d import character_art as art
from engine25d import character_fantasy as fantasy
from engine25d.character import ACCESSORIES, EQUIPMENT, STYLE_OPTIONS, VIEWS, WRIST_RANGE, leg_segment
from engine25d.render import render_frame
from engine25d.scene import load_scene_data
from shortpipeline.scene3d.camera import resolve_billboard_view
from shortpipeline.scene3d.character_export import (
    VIEW_TRANSITION_FRAMES,
    blend_rgba_sprites,
    compute_frame_view_blends,
    export_character_sequence,
)
from shortpipeline.scene3d.schema import CHARACTER_VIEWS, load_project_data


def _load_e25d_char(
    *,
    view: str = "back",
    style: dict | None = None,
    pose: str = "idle",
    equipment: dict | None = None,
    events: list | None = None,
):
    st = {"body": "masculine", "outfit": "jacket", "hair": "short", "view": view, **(style or {})}
    layer: dict = {"type": "character", "id": "p", "x": 0.0, "y": 170.0, "scale": 1.0, "pose": pose, "style": st}
    if equipment:
        layer["equipment"] = equipment
    scene_dict = {
        "width": 320,
        "height": 420,
        "fps": 20,
        "duration": 2.0,
        "layers": [layer],
        "events": events or [],
    }
    return load_scene_data(scene_dict, Path(__file__))


def test_back_view_in_views_schema_and_hysteresis():
    assert "back" in VIEWS
    assert "back" in CHARACTER_VIEWS

    char_pos = (0.0, 0.0, 0.0)
    cam_pos = (0.0, -3.0, 1.3)

    # 116° (> 115°) sem prev_view vai para back
    ang_116 = math.radians(116.0)
    dir_116 = (math.sin(ang_116), -math.cos(ang_116), 0.0)
    assert resolve_billboard_view(char_pos, dir_116, cam_pos) == ("back", False)
    # Histerese: vindo de profile, 116° permanece em profile; 119° muda para back
    assert resolve_billboard_view(char_pos, dir_116, cam_pos, prev_view="profile") == ("profile", False)
    ang_119 = math.radians(119.0)
    dir_119 = (math.sin(ang_119), -math.cos(ang_119), 0.0)
    assert resolve_billboard_view(char_pos, dir_119, cam_pos, prev_view="profile") == ("back", False)
    # Histerese: vindo de back, 114° permanece em back; 110° volta para profile
    ang_114 = math.radians(114.0)
    dir_114 = (math.sin(ang_114), -math.cos(ang_114), 0.0)
    assert resolve_billboard_view(char_pos, dir_114, cam_pos, prev_view="back") == ("back", False)
    ang_110 = math.radians(110.0)
    dir_110 = (math.sin(ang_110), -math.cos(ang_110), 0.0)
    assert resolve_billboard_view(char_pos, dir_110, cam_pos, prev_view="back") == ("profile", False)

    # Schema do scene3d aceita view="back" explícito
    spec = load_project_data(
        {
            "set": "sala",
            "luz": "dia",
            "duracao": 0.4,
            "cameras": [{"inicio": 0.0, "fim": 0.4, "preset": "aberto", "movimento": "fixa"}],
            "personagens": [
                {"id": "p", "marca": "centro", "view": "back", "style": {"body": "neutral", "outfit": "tee"}}
            ],
        }
    )
    assert spec.cenas[0].personagens[0].view == "back"


def test_back_view_renders_all_styles_and_omits_facial_layers():
    for hair in STYLE_OPTIONS["hair"]:
        for outfit in STYLE_OPTIONS["outfit"]:
            sc = _load_e25d_char(
                view="back",
                style={
                    "hair": hair,
                    "outfit": outfit,
                    "body": "feminine" if outfit == "dress" else "masculine",
                    "accessories": ["hood", "wizard_hat", "elf_ears", "earrings", "aviators", "long_beard"],
                },
                events=[{"time": 0.0, "character": "p", "action": {"name": "surpreso", "duration": 1.6}}],
            )
            ch = sc.layers[0]
            visibilities = {p.visibility for p in ch.parts}
            assert not any(v.startswith("expr:") for v in visibilities)
            assert not ({"open", "closed", "smile", "speaking", "eyebrows"} & visibilities)
            img = render_frame(sc, 0.5, transparent=True)
            assert img.getbbox() is not None


def test_back_view_anatomy_and_profile_mao_queixo_preserved():
    # Preserva pose mao_queixo em profile: chin_x=27, chin_y=-torso+6, bend=-1
    sc_prof = _load_e25d_char(
        view="profile",
        events=[{"time": 0.0, "character": "p", "action": {"name": "mao_queixo", "duration": 1.8}}],
    )
    ch_prof = sc_prof.layers[0]
    joints_p, *_ = ch_prof.pose(0.9)
    expected_chin = joints_p["torso"].attach(27, -ch_prof.torso + 6)
    assert joints_p["right_hand"].x == pytest.approx(expected_chin.x, abs=1.5)
    assert joints_p["right_hand"].y == pytest.approx(expected_chin.y, abs=1.5)

    # Em back view durante caminhada, pés nunca se cruzam (left_foot.x > right_foot.x)
    sc_walk = _load_e25d_char(
        view="back",
        events=[{"time": 0.0, "character": "p", "action": {"name": "andar", "duration": 1.6}}],
    )
    ch_back = sc_walk.layers[0]
    walk = ch_back.actions["walk"][0]
    sample_root = lambda m: {k: tr.at(m) for k, tr in ch_back.tracks.items()}
    for step in range(12):
        t = step * 0.12
        legs = ch_back.walking_joints(t, walk, sample_root(t), sample_root)
        assert legs["left_foot"].x > legs["right_foot"].x
        seg = leg_segment(ch_back.legs)
        for side in ("left", "right"):
            assert math.hypot(legs[f"{side}_foot"].x - legs[f"{side}_thigh"].x,
                              legs[f"{side}_foot"].y - legs[f"{side}_thigh"].y) <= 2 * seg + 1e-3


def test_equipment_and_guitar_have_distinct_art_and_valid_grips_across_all_views():
    # Cada item deve gerar geometria distinta entre front, three_quarter, profile e back
    assert art.sword("#ffcc77", view="front") != art.sword("#ffcc77", view="profile")
    assert art.sword("#ffcc77", view="front") != art.sword("#ffcc77", view="three_quarter")
    assert art.sword("#ffcc77", view="front") != art.sword("#ffcc77", view="back")

    assert art.sun_shield("#7955b2", "#ffcc77", view="front") != art.sun_shield("#7955b2", "#ffcc77", view="profile")
    assert art.sun_shield("#7955b2", "#ffcc77", view="front") != art.sun_shield("#7955b2", "#ffcc77", view="three_quarter")
    assert art.sun_shield("#7955b2", "#ffcc77", view="front") != art.sun_shield("#7955b2", "#ffcc77", view="back")

    assert fantasy.staff(120, "#7fe3ff", view="front") != fantasy.staff(120, "#7fe3ff", view="profile")
    assert fantasy.staff(120, "#7fe3ff", view="front") != fantasy.staff(120, "#7fe3ff", view="three_quarter")
    assert fantasy.staff(120, "#7fe3ff", view="front") != fantasy.staff(120, "#7fe3ff", view="back")

    assert fantasy.bow(1, view="front") != fantasy.bow(1, view="profile")
    assert fantasy.bow(1, view="front") != fantasy.bow(1, view="three_quarter")
    assert fantasy.bow(1, view="front") != fantasy.bow(1, view="back")

    assert fantasy.axe(1, "#ffcc77", view="front") != fantasy.axe(1, "#ffcc77", view="profile")
    assert fantasy.axe(1, "#ffcc77", view="front") != fantasy.axe(1, "#ffcc77", view="three_quarter")
    assert fantasy.axe(1, "#ffcc77", view="front") != fantasy.axe(1, "#ffcc77", view="back")

    assert art.guitar(view="front") != art.guitar(view="profile")
    assert art.guitar(view="front") != art.guitar(view="three_quarter")
    assert art.guitar(view="front") != art.guitar(view="back")

    # Em profile, arco e machado apontam sempre para a frente (+x) independentemente da mão
    for side in (-1, 1):
        bow_prof = fantasy.bow(side, view="profile")
        string_x = bow_prof[0]["points"][0][0]
        limb_max_x = max(x for x, _ in bow_prof[1]["points"])
        assert string_x < -10
        assert limb_max_x > 5

        axe_prof = fantasy.axe(side, "#ffcc77", view="profile")
        blade_max_x = max(x for x, _ in axe_prof[4]["points"])
        assert blade_max_x > 30

    # Todos os equipamentos respeitam o encaixe do punho e alcance do pulso em todas as 4 vistas
    for view in VIEWS:
        for item in EQUIPMENT:
            for slot in ("left_hand", "right_hand"):
                sc = _load_e25d_char(view=view, pose="guard", equipment={slot: item})
                ch = sc.layers[0]
                joints, *_ = ch.pose(0.4)
                if item == "sun_shield":
                    strap = joints[slot.replace("hand", "forearm")].attach(0, ch.lower * 0.55)
                    assert (joints[f"{slot}_item"].x, joints[f"{slot}_item"].y) == pytest.approx((strap.x, strap.y))
                else:
                    grip = joints[slot].attach(0, 8)
                    held = joints[f"{slot}_item"]
                    assert (held.x, held.y) == pytest.approx((grip.x, grip.y))
                    dev = (held.angle - joints[slot].angle + 180) % 360 - 180
                    assert abs(dev) <= WRIST_RANGE + 1e-6
                assert render_frame(sc, 0.4, transparent=True).getbbox() is not None


def test_profile_and_back_equipment_layering_order():
    # Em profile, mão distante (left_hand) + item ficam ANTES do torso; mão próxima (right_hand) + item DEPOIS
    sc_prof = _load_e25d_char(
        view="profile",
        equipment={"left_hand": "sun_shield", "right_hand": "sword"},
    )
    joints_prof = [p.joint for p in sc_prof.layers[0].parts]
    idx_torso = joints_prof.index("torso")
    assert joints_prof.index("left_hand") < idx_torso
    assert joints_prof.index("left_hand_item") < idx_torso
    assert joints_prof.index("right_hand") > idx_torso
    assert joints_prof.index("right_hand_item") > idx_torso

    # Em back com escudo, o escudo fica antes do antebraço/mão visível (para mostrar o braço nas alças)
    sc_back = _load_e25d_char(
        view="back",
        equipment={"left_hand": "sun_shield", "right_hand": "sword"},
    )
    joints_back = [p.joint for p in sc_back.layers[0].parts if p.visibility != "back_forearm_behind"]
    assert joints_back.index("left_hand_item") < joints_back.index("left_hand")
    assert joints_back.index("right_hand_item") < joints_back.index("right_hand")

    # Guitarra em back view fica atrás do torso, com alça desenhada no torso
    sc_guitar_back = _load_e25d_char(view="back", style={"accessories": ["guitar"]})
    joints_gb = [p.joint for p in sc_guitar_back.layers[0].parts]
    assert joints_gb.index("guitar") < joints_gb.index("torso")


def test_smooth_view_transitions_within_shot_and_hard_cut_across_shots(tmp_path: Path):
    # Órbita 360° num único shot gera transições suaves (~7 quadros) e chega à vista back
    orbit_data = {
        "set": "rua_noite",
        "luz": "dia",
        "duracao": 2.4,
        "cameras": [
            {
                "inicio": 0.0,
                "fim": 2.4,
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
    char_spec = scene_spec.personagens[0]
    total = 72  # 30fps * 2.4s
    frame_views, blends = compute_frame_view_blends(scene_spec, char_spec, fps=30, total_frames=total)
    assert any(v == "back" for v, _ in frame_views)

    # Verifica que transições têm ~7 quadros intermediários (não corte seco de 1 quadro)
    blend_lengths = []
    cur_len = 0
    for b in blends:
        if len(b) > 1:
            cur_len += 1
        elif cur_len:
            blend_lengths.append(cur_len)
            cur_len = 0
    if cur_len:
        blend_lengths.append(cur_len)
    assert blend_lengths
    assert any(l == VIEW_TRANSITION_FRAMES for l in blend_lengths)

    # Exportação grava view_blend nos quadros de transição e mantém opacidade sólida na sobreposição
    exported = export_character_sequence(
        scene_spec, char_spec, tmp_path / "orbit", fps=30, render_height=960, preview=True
    )
    assert exported.frame_count == total
    transition_metas = [
        json.loads((tmp_path / "orbit" / f"frame_{f:04d}.json").read_text(encoding="utf-8"))
        for f in range(1, total + 1)
    ]
    assert any("view_blend" in m for m in transition_metas)

    # Corte seco entre dois shots distintos NÃO mistura o shot anterior no primeiro quadro do shot 2
    cut_data = {
        "set": "sala",
        "luz": "dia",
        "duracao": 1.0,
        "cameras": [
            {"inicio": 0.0, "fim": 0.5, "posicao": [0.0, -3.0, 1.3], "alvo": [0.0, -0.5, 1.1], "movimento": "fixa"},
            {"inicio": 0.5, "fim": 1.0, "posicao": [0.0, 0.7, 1.3], "alvo": [0.0, -0.5, 1.1], "movimento": "fixa"},
        ],
        "personagens": [
            {"id": "ator", "posicao": [0.0, -0.5, 0.0], "direcao": [0.0, -1.0, 0.0], "style": {"body": "neutral", "outfit": "tee"}}
        ],
    }
    cut_spec = load_project_data(cut_data).cenas[0]
    cut_views, cut_blends = compute_frame_view_blends(cut_spec, cut_spec.personagens[0], fps=20, total_frames=20)
    assert cut_views[0][0] == "front"
    assert cut_views[10][0] == "back"
    assert len(cut_blends[10]) == 1 and cut_blends[10][0] == ("back", False, 1.0)


def test_mirroring_flip_change_transitions_without_pop():
    # Força troca direta de flip (profile flip=False -> profile flip=True) dentro do mesmo shot
    flip_data = {
        "set": "rua_noite",
        "luz": "dia",
        "duracao": 1.0,
        "cameras": [
            {
                "inicio": 0.0,
                "fim": 1.0,
                "posicao": [0.0, -2.5, 1.3],
                "alvo": [0.0, -1.8, 1.1],
                "movimento": "fixa",
            }
        ],
        "personagens": [
            {
                "id": "ator",
                "posicao": [0.0, -1.8, 0.0],
                "direcao": [1.0, 0.0, 0.0],
                "view": "profile",
                "movimentos": [{"inicio": 0.4, "fim": 0.6, "destino": [-0.5, -1.8, 0.0]}],
                "style": {"body": "masculine", "outfit": "jacket"},
            }
        ],
    }
    spec = load_project_data(flip_data).cenas[0]
    views, blends = compute_frame_view_blends(spec, spec.personagens[0], fps=30, total_frames=30)
    assert views[0] == ("profile", False)
    assert views[15] == ("profile", True)
    # Durante a inversão de espelhamento, há crossfade entre flip=False e flip=True
    flip_blends = [b for b in blends if len(b) == 2 and {x[1] for x in b} == {False, True}]
    assert len(flip_blends) == VIEW_TRANSITION_FRAMES

    # Verifica blend_rgba_sprites preserva opacidade quando ambos os sprites são opacos
    a = Image.new("RGBA", (8, 8), (200, 40, 40, 255))
    b = Image.new("RGBA", (8, 8), (40, 40, 200, 255))
    mid = np.asarray(blend_rgba_sprites([(a, 0.5), (b, 0.5)]))
    assert np.all(mid[..., 3] == 255)
    assert np.all(mid[..., 0] == 120) and np.all(mid[..., 2] == 120)
