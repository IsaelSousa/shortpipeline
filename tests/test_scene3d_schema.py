"""Testes de validação de schema e avaliação de câmera do motor Cena 3D."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from shortpipeline.scene3d.camera import evaluate_shot_pose
from shortpipeline.scene3d.schema import Scene3DError, load_project_data, load_project_spec
from shortpipeline.scene3d.sets import REPO_ROOT, load_set_manifest, resolve_set_dir

DEMO_JSON = REPO_ROOT / "data" / "scene3d-fase1" / "historia_exemplo.json"


def _minimal_scene() -> dict:
    return {
        "set": "sala",
        "luz": "dia",
        "duracao": 3.0,
        "cameras": [
            {"inicio": 0.0, "fim": 3.0, "preset": "aberto", "movimento": "fixa"},
        ],
        "personagens": [
            {
                "id": "p1",
                "marca": "centro",
                "style": {"body": "masculine", "outfit": "jacket"},
                "acoes": [{"tempo": 0.2, "acao": "acenar", "duracao": 1.2}],
            }
        ],
        "objetos": [
            {
                "id": "caneca1",
                "tipo": "procedural",
                "modelo": "caneca",
                "anexo": {"tipo": "mao", "personagem": "p1", "mao": "right_hand"},
            }
        ],
    }


def test_demo_json_validates_cleanly():
    if not DEMO_JSON.is_file():
        pytest.skip("historia_exemplo.json ainda não criado.")
    spec = load_project_spec(DEMO_JSON)
    assert len(spec.cenas) == 2
    assert spec.cenas[0].set_name == "sala"
    assert spec.cenas[1].set_name == "rua_noite"
    assert sum(c.duracao for c in spec.cenas) == pytest.approx(12.0)


def test_single_scene_shorthand_and_all_camera_movements():
    manifest = load_set_manifest(resolve_set_dir("sala"))
    cam = manifest.cameras["aberto"]

    for mov in ("fixa", "aproxima", "afasta", "panoramica", "orbita", "orbita_limitada", "segue"):
        data = _minimal_scene()
        cam_cfg = {"inicio": 0.0, "fim": 3.0, "preset": "aberto", "movimento": mov}
        if mov == "segue":
            cam_cfg["alvo_personagem"] = "p1"
        data["cameras"] = [cam_cfg]
        proj = load_project_data(data)
        assert proj.cenas[0].cameras[0].movimento == mov

        pos, tgt, lens = evaluate_shot_pose(
            movimento=mov,
            posicao=cam.posicao,
            alvo=cam.alvo,
            lens=cam.lens,
            progress=0.8,
            limits=manifest.limites_camera,
            target_start=(0.0, 0.0, 0.0),
            target_now=(0.4, 0.2, 0.0),
        )
        assert manifest.limites_camera.x[0] <= pos[0] <= manifest.limites_camera.x[1]
        assert manifest.limites_camera.y[0] <= pos[1] <= manifest.limites_camera.y[1]
        assert manifest.limites_camera.z[0] <= pos[2] <= manifest.limites_camera.z[1]
        assert len(tgt) == 3
        assert lens > 0


@pytest.mark.parametrize(
    ("mutator", "err_match"),
    [
        (lambda d: d.update({"set": "inexistente"}), "não encontrado"),
        (lambda d: d.update({"luz": "luz_inventada"}), "luz"),
        (lambda d: d["cameras"][0].update({"preset": "inexistente"}), "preset"),
        (lambda d: d["cameras"][0].update({"movimento": "teleporte"}), "movimento"),
        (lambda d: d["cameras"][0].update({"movimento": "segue"}), "alvo_personagem"),
        (lambda d: d["cameras"][0].update({"posicao": [99.0, 0.0, 1.0]}), "fora dos limites"),
        (lambda d: d["personagens"][0].update({"marca": "marca_que_nao_existe"}), "marca"),
        (lambda d: d["personagens"][0]["acoes"][0].update({"acao": "voar"}), "engine25d"),
        (lambda d: d["objetos"][0]["anexo"].update({"personagem": "fantasma"}), "personagem"),
        (lambda d: d["objetos"][0]["anexo"].update({"mao": "cabeca"}), "mao"),
        (lambda d: d["objetos"][0].update({"tipo": "gltf", "arquivo": "nao_existe.glb"}), "não encontrado"),
    ],
)
def test_schema_rejects_invalid_inputs(mutator, err_match: str):
    data = deepcopy(_minimal_scene())
    mutator(data)
    with pytest.raises(Scene3DError, match=err_match):
        load_project_data(data)


def test_overlapping_camera_shots_rejected():
    data = _minimal_scene()
    data["cameras"] = [
        {"inicio": 0.0, "fim": 2.0, "preset": "aberto", "movimento": "fixa"},
        {"inicio": 1.5, "fim": 3.0, "preset": "dois", "movimento": "fixa"},
    ]
    with pytest.raises(Scene3DError, match="sobrepõe"):
        load_project_data(data)
