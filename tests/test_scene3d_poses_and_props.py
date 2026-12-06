"""Tests for seated/lying poses, static statue mode, sweat drop, clown/pajamas styles, character windows, and new props."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from engine25d.character import VIEWS
from engine25d.render import render_frame
from engine25d.scene import load_scene_data
from shortpipeline.scene3d.character_export import export_character_sequence
from shortpipeline.scene3d.pipeline import _build_blender_job
from shortpipeline.scene3d.schema import PROCEDURAL_MODELS, Scene3DError, load_project_data


def _base_scene(personagens, objetos=(), duracao=2.6):
    return {
        "set": "quarto",
        "luz": "noite",
        "duracao": duracao,
        "cameras": [{"inicio": 0.0, "fim": duracao, "preset": "aberto", "movimento": "fixa"}],
        "personagens": personagens,
        "objetos": list(objetos),
    }


def test_seated_and_lying_poses_render_cleanly_in_all_views():
    for pose in ("sentado", "deitado"):
        for view in VIEWS:
            scene = load_scene_data(
                {
                    "width": 520,
                    "height": 480,
                    "fps": 10,
                    "duration": 1.0,
                    "layers": [
                        {
                            "type": "character",
                            "id": "p",
                            "x": 0,
                            "y": 180,
                            "pose": pose,
                            "style": {
                                "view": view,
                                "outfit": "clown" if pose == "sentado" else "pajamas",
                                "hair": "clown_tufts" if pose == "sentado" else "short",
                                "accessories": ["clown_makeup"] if pose == "sentado" else [],
                                "height": 1.0 if pose == "sentado" else 0.65,
                            },
                        }
                    ],
                },
                Path(__file__),
            )
            img = render_frame(scene, 0.3, transparent=True)
            bbox = img.getbbox()
            assert bbox is not None, f"{pose}/{view} rendered empty"
            assert bbox[0] > 0 and bbox[1] > 0 and bbox[2] < 520 and bbox[3] < 480


def test_seated_profile_anatomy_keeps_knees_bent_and_feet_planted():
    scene = load_scene_data(
        {
            "width": 320,
            "height": 420,
            "fps": 10,
            "duration": 1.0,
            "layers": [
                {
                    "type": "character",
                    "id": "p",
                    "x": 0,
                    "y": 190,
                    "pose": "sentado",
                    "style": {"view": "profile", "body": "masculine"},
                }
            ],
        },
        Path(__file__),
    )
    ch = scene.layers[0]
    joints, *_ = ch.pose(0.4)
    legs = ch.seated_profile_legs(joints["torso"])
    hip = joints["torso"].attach(4.0, 4.0)
    assert legs["right_foot"].y == pytest.approx(-10.0, abs=1.0)
    assert legs["right_foot"].x > hip.x + 30.0
    assert legs["right_shin"].y < legs["right_foot"].y


def test_static_statue_freezes_idle_sway_and_blink_while_sweat_trickles():
    scene_static = load_scene_data(
        {
            "width": 320,
            "height": 420,
            "fps": 10,
            "duration": 2.6,
            "layers": [
                {
                    "type": "character",
                    "id": "statue",
                    "x": 0,
                    "y": 190,
                    "pose": "sentado",
                    "still": True,
                    "style": {
                        "view": "front",
                        "body": "masculine",
                        "hair": "clown_tufts",
                        "outfit": "clown",
                        "accessories": ["clown_makeup"],
                    },
                }
            ],
        },
        Path(__file__),
    )
    ch_static = scene_static.layers[0]
    j0, blink0, *_ = ch_static.pose(0.0)
    j1, blink1, *_ = ch_static.pose(1.05)  # would normally blink & sway
    assert blink0 == 0.0 and blink1 == 0.0
    assert j0["torso"] == j1["torso"]
    assert j0["head"] == j1["head"]

    # Adding 'suando' animates the sweat drop downward along the cheek/chin without moving the torso
    scene_sweat = load_scene_data(
        {
            "width": 320,
            "height": 420,
            "fps": 10,
            "duration": 2.6,
            "layers": [
                {
                    "type": "character",
                    "id": "statue",
                    "x": 0,
                    "y": 190,
                    "pose": "sentado",
                    "still": True,
                    "style": {
                        "view": "front",
                        "body": "masculine",
                        "hair": "clown_tufts",
                        "outfit": "clown",
                        "accessories": ["clown_makeup"],
                    },
                }
            ],
            "events": [{"time": 0.0, "character": "statue", "action": {"name": "suando", "duration": 2.6}}],
        },
        Path(__file__),
    )
    ch_sweat = scene_sweat.layers[0]
    js0, *_ = ch_sweat.pose(0.2)
    js1, *_ = ch_sweat.pose(1.8)
    assert js0["torso"] == js1["torso"]
    assert js1["sweat_drop"].y > js0["sweat_drop"].y + 20.0
    im0 = np.array(render_frame(scene_sweat, 0.3, transparent=True))
    im1 = np.array(render_frame(scene_sweat, 1.8, transparent=True))
    assert np.abs(im1.astype(int) - im0.astype(int)).sum() > 200


def test_schema_character_window_estatico_and_new_props(tmp_path: Path):
    for model in ("bolsa", "lencol_dobrado", "cadeira", "chave"):
        assert model in PROCEDURAL_MODELS
    data = _base_scene(
        [
            {
                "id": "livia",
                "marca": "centro",
                "inicio": 0.0,
                "fim": 1.8,
                "style": {"body": "feminine", "hair": "ponytail", "outfit": "jacket"},
            },
            {
                "id": "palhaco",
                "marca": "escrivaninha",
                "pose": "sentado",
                "estatico": True,
                "style": {
                    "body": "masculine",
                    "hair": "clown_tufts",
                    "outfit": "clown",
                    "accessories": ["clown_makeup"],
                },
                "acoes": [{"tempo": 0.0, "acao": "suando", "duracao": 2.6}],
            },
            {
                "id": "theo",
                "marca": "cama",
                "pose": "deitado",
                "style": {"body": "masculine", "height": 0.65, "hair": "short", "outfit": "pajamas"},
            },
        ],
        objetos=[
            {"id": "bolsa_chao", "modelo": "bolsa", "anexo": {"tipo": "marca", "marca": "escrivaninha"}},
            {"id": "lencol", "modelo": "lencol_dobrado", "anexo": {"tipo": "marca", "marca": "centro"}},
        ],
    )
    spec = load_project_data(data)
    cena = spec.cenas[0]
    assert (cena.personagens[0].inicio, cena.personagens[0].fim) == (0.0, 1.8)
    assert cena.personagens[1].estatico is True
    assert cena.personagens[1].pose == "sentado"
    assert cena.personagens[2].pose == "deitado"

    # Export lying character to verify horizontal canvas has no clipping
    out_dir = tmp_path / "theo"
    exp = export_character_sequence(cena, cena.personagens[2], out_dir, fps=5, render_height=960, preview=True)
    with Image.open(out_dir / "frame_0001.png") as img:
        bbox = img.getbbox()
        assert bbox is not None
        assert bbox[0] > 0 and bbox[2] < exp.width

    dirs = {c.id: tmp_path for c in cena.personagens}
    job = _build_blender_job(
        cena,
        exported_dirs=dirs,
        render_frames_dir=tmp_path,
        stats_path=tmp_path / "stats.json",
        width=540,
        height=960,
        fps=15,
        frame_count=39,
        preview=True,
    )
    by_id = {p["id"]: p for p in job["personagens"]}
    assert (by_id["livia"]["inicio"], by_id["livia"]["fim"]) == (0.0, 1.8)
    assert by_id["palhaco"]["estatico"] is True
    assert by_id["theo"]["pose"] == "deitado"


def test_schema_rejects_invalid_character_window():
    bad = _base_scene([{"id": "a", "marca": "centro", "inicio": 2.0, "fim": 1.0, "style": {"body": "neutral"}}])
    with pytest.raises(Scene3DError):
        load_project_data(bad)


@pytest.mark.parametrize("view", ["front", "three_quarter"])
def test_seated_front_arms_keep_elbows_outside_hands(view):
    """Seated arms must not cross the chest: each elbow sits outside its own hand."""
    scene = load_scene_data(
        {
            "width": 420, "height": 520, "fps": 10, "duration": 1.0,
            "layers": [{"type": "character", "id": "p", "x": 0, "y": 200, "pose": "sentado",
                        "style": {"view": view, "outfit": "clown"}}],
        },
        Path(__file__),
    )
    joints, *_ = scene.layers[0].pose(0.3)
    left_elbow = joints["left_forearm"]
    right_elbow = joints["right_forearm"]
    assert left_elbow.x < joints["left_hand"].x
    assert right_elbow.x > joints["right_hand"].x
