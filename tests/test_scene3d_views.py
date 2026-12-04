"""Testes de vistas 3/4, perfil, espelhamento esquerda/direita e lip-sync por áudio no Cena 3D."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from engine25d.scene import load_scene_data
from shortpipeline.scene3d.camera import eval_character_world_dir, resolve_billboard_view
from shortpipeline.scene3d.character_export import export_character_sequence
from shortpipeline.scene3d.schema import load_project_data

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def test_resolve_billboard_view_angles_and_flips():
    char_pos = (0.0, 0.0, 0.0)
    cam_pos = (0.0, -3.0, 1.3)

    assert resolve_billboard_view(char_pos, (0.0, -1.0, 0.0), cam_pos) == ("front", False)
    assert resolve_billboard_view(char_pos, (0.707, -0.707, 0.0), cam_pos) == ("three_quarter", False)
    assert resolve_billboard_view(char_pos, (-0.707, -0.707, 0.0), cam_pos) == ("three_quarter", True)
    assert resolve_billboard_view(char_pos, (1.0, 0.0, 0.0), cam_pos) == ("profile", False)
    assert resolve_billboard_view(char_pos, (-1.0, 0.0, 0.0), cam_pos) == ("profile", True)
    assert resolve_billboard_view(char_pos, (0.0, 1.0, 0.0), cam_pos) == ("back", False)
    assert resolve_billboard_view(char_pos, (0.3, 0.95, 0.0), cam_pos) == ("back", False)
    assert resolve_billboard_view(char_pos, (-0.3, 0.95, 0.0), cam_pos) == ("back", False)


def test_eval_character_world_dir_follows_walk_and_destination_mark():
    moves = [(0.5, 2.5, (1.0, 0.0, 0.0), (0.0, -1.0, 0.0))]
    d_before = eval_character_world_dir((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), moves, 0.2)
    d_during = eval_character_world_dir((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), moves, 1.5)
    d_after = eval_character_world_dir((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), moves, 3.0)

    assert d_before == pytest.approx((-1.0, 0.0, 0.0))
    assert d_during == pytest.approx((1.0, 0.0, 0.0))
    assert d_after == pytest.approx((0.0, -1.0, 0.0))


def test_profile_and_three_quarter_anatomy_during_walk():
    for view in ("three_quarter", "profile"):
        scene_dict = {
            "width": 320,
            "height": 480,
            "fps": 20,
            "duration": 1.6,
            "layers": [
                {
                    "type": "character",
                    "id": "ator",
                    "x": 0.0,
                    "y": 180.0,
                    "scale": 1.0,
                    "style": {"body": "masculine", "outfit": "jacket", "view": view},
                }
            ],
            "events": [{"time": 0.0, "character": "ator", "action": {"name": "andar", "duration": 1.6}}],
        }
        sc = load_scene_data(scene_dict, Path(__file__))
        ch = sc.layers[0]
        walk = ch.actions["walk"][0]
        root = {k: tr.at(0.4) for k, tr in ch.tracks.items()}
        sample_root = lambda m: {k: tr.at(m) for k, tr in ch.tracks.items()}

        for step in range(16):
            t = step * 0.1
            joints, *_ = ch.pose(t)
            # Boca acompanha o lado voltado da vista
            if view == "profile":
                assert joints["mouth"].x > joints["head"].x + 15
            elif view == "three_quarter":
                assert joints["mouth"].x > joints["head"].x + 5

            if view == "profile":
                leg_joints = ch.walking_joints(t, walk, root, sample_root)
                seg = (ch.legs - 12) / 2
                for side in ("left", "right"):
                    thigh = leg_joints[f"{side}_thigh"]
                    ankle = leg_joints[f"{side}_foot"]
                    knee = thigh.attach(0, seg)
                    # Joelho humano em perfil para +x nunca dobra para trás
                    assert knee.x >= min(thigh.x, ankle.x) - 1e-3
                    assert math.hypot(ankle.x - thigh.x, ankle.y - thigh.y) <= 2 * seg + 1e-3


def test_export_sequence_selects_profile_views_and_flips_left_right(tmp_path: Path):
    def _render_facing(direction: list[float], out_dir: Path) -> Path:
        data = {
            "set": "sala",
            "luz": "dia",
            "duracao": 0.2,
            "cameras": [{"inicio": 0.0, "fim": 0.2, "preset": "aberto", "movimento": "fixa"}],
            "personagens": [
                {
                    "id": "personagem",
                    "marca": "centro",
                    "direcao": direction,
                    "style": {"body": "masculine", "outfit": "jacket"},
                    "acoes": [{"tempo": 0.0, "acao": "apontar", "duracao": 0.2}],
                }
            ],
        }
        spec = load_project_data(data).cenas[0]
        export_character_sequence(spec, spec.personagens[0], out_dir, fps=10, render_height=960, preview=True)
        return out_dir

    right_dir = _render_facing([1.0, 0.0, 0.0], tmp_path / "right")
    left_dir = _render_facing([-1.0, 0.0, 0.0], tmp_path / "left")

    meta_r = json.loads((right_dir / "frame_0001.json").read_text(encoding="utf-8"))
    meta_l = json.loads((left_dir / "frame_0001.json").read_text(encoding="utf-8"))

    assert meta_r["view"] == "profile" and meta_r["flip"] is False
    assert meta_l["view"] == "profile" and meta_l["flip"] is True
    # Anchor da mão espelha horizontalmente quando o personagem vira para a esquerda
    assert meta_l["anchors"]["right_hand"]["local_m"][0] == pytest.approx(
        -meta_r["anchors"]["right_hand"]["local_m"][0], abs=1e-4
    )

    with Image.open(right_dir / "frame_0001.png") as img_r, Image.open(left_dir / "frame_0001.png") as img_l:
        arr_r = np.array(img_r)
        arr_l = np.array(img_l)
        # Máscara alfa espelhada deve coincidir entre esquerda e direita
        assert np.array_equal(arr_l[..., 3], np.fliplr(arr_r[..., 3]))


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg não encontrado no PATH.")
def test_export_sequence_audio_driven_lip_sync(tmp_path: Path):
    audio_path = tmp_path / "speech.wav"
    # 0.0-0.4s silêncio, 0.4-1.0s tom alto simulando fala
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono:d=0.45",
            "-f",
            "lavfi",
            "-i",
            "sine=f=320:r=16000:d=0.55",
            "-filter_complex",
            "[0:a][1:a]concat=n=2:v=0:a=1[a]",
            "-map",
            "[a]",
            str(audio_path),
        ],
        check=True,
    )

    data = {
        "set": "sala",
        "luz": "dia",
        "duracao": 1.0,
        "cameras": [{"inicio": 0.0, "fim": 1.0, "preset": "close_centro", "movimento": "fixa"}],
        "personagens": [
            {
                "id": "narrador",
                "marca": "centro",
                "style": {"body": "neutral", "outfit": "tee"},
                "acoes": [{"tempo": 0.0, "acao": "falar", "duracao": 1.0}],
            }
        ],
    }
    spec = load_project_data(data).cenas[0]
    out_dir = tmp_path / "chars"
    export_character_sequence(
        spec,
        spec.personagens[0],
        out_dir,
        fps=10,
        render_height=960,
        preview=True,
        speech_audio=audio_path,
    )

    with Image.open(out_dir / "frame_0002.png") as silent_img, Image.open(out_dir / "frame_0008.png") as talk_img:
        diff = np.abs(np.array(talk_img, dtype=int) - np.array(silent_img, dtype=int)).sum()
        # A boca muda visivelmente do trecho em silêncio para o trecho falado
        assert diff > 5000


def test_all_style_combinations_load_in_all_views():
    from engine25d.character import ACCESSORIES, STYLE_OPTIONS, VIEWS

    for view in VIEWS:
        for hair in STYLE_OPTIONS["hair"]:
            for outfit in STYLE_OPTIONS["outfit"]:
                scene = {
                    "width": 240,
                    "height": 320,
                    "fps": 10,
                    "duration": 0.4,
                    "layers": [
                        {
                            "type": "character",
                            "id": "p",
                            "x": 0,
                            "y": 140,
                            "style": {
                                "view": view,
                                "hair": hair,
                                "outfit": outfit,
                                "body": "feminine" if outfit == "dress" else "masculine",
                                "accessories": [a for a in ACCESSORIES if a != "guitar"],
                            },
                        }
                    ],
                }
                load_scene_data(scene, Path(__file__))


def test_gaze_behind_the_character_turns_to_profile_not_back():
    from shortpipeline.scene3d.character_export import _clamp_gaze_facing

    cam = (0.0, -3.0, 1.4)
    pos = (0.0, 0.0, 0.0)
    facing = _clamp_gaze_facing((0.2, 1.0), pos, cam)
    assert facing[1] < 0.0 or abs(facing[1]) < 0.2  # never pointing away from the camera
    assert facing[0] > 0.0  # turns toward the target's side
