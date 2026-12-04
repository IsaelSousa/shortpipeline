"""Testes de exportação RGBA + anchors por quadro e chave de cache por cena."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from shortpipeline.scene3d.cache import compute_scene_cache_key
from shortpipeline.scene3d.character_export import (
    compute_character_export_height,
    export_character_sequence,
)
from shortpipeline.scene3d.schema import load_project_data


def _scene_with_closeup(preset: str, action: str = "acenar") -> dict:
    return {
        "set": "sala",
        "luz": "dia",
        "duracao": 0.6,
        "cameras": [{"inicio": 0.0, "fim": 0.6, "preset": preset, "movimento": "fixa"}],
        "personagens": [
            {
                "id": "lucas",
                "marca": "centro",
                "style": {"body": "masculine", "outfit": "jacket"},
                "acoes": [{"tempo": 0.0, "acao": action, "duracao": 0.6}],
            }
        ],
    }


def test_closeup_exports_higher_resolution_than_wide():
    wide_spec = load_project_data(_scene_with_closeup("aberto")).cenas[0]
    close_spec = load_project_data(_scene_with_closeup("close_centro")).cenas[0]

    h_wide = compute_character_export_height(
        wide_spec, wide_spec.personagens[0], render_height=1920, preview=False
    )
    h_close = compute_character_export_height(
        close_spec, close_spec.personagens[0], render_height=1920, preview=False
    )
    assert h_close > h_wide
    assert h_close >= 1920


def test_export_character_sequence_writes_rgba_and_per_frame_anchors(tmp_path: Path):
    proj = load_project_data(_scene_with_closeup("close_centro", action="acenar"))
    scene_spec = proj.cenas[0]
    char_spec = scene_spec.personagens[0]

    exported = export_character_sequence(
        scene_spec,
        char_spec,
        tmp_path,
        fps=10,
        render_height=960,
        preview=True,
    )
    assert exported.frame_count == 6
    assert (tmp_path / "meta.json").is_file()

    hand_z_positions: list[float] = []
    for f in range(1, exported.frame_count + 1):
        png_path = tmp_path / f"frame_{f:04d}.png"
        json_path = tmp_path / f"frame_{f:04d}.json"
        assert png_path.is_file()
        assert json_path.is_file()

        with Image.open(png_path) as img:
            assert img.mode == "RGBA"
            assert img.size == (exported.width, exported.height)
            bbox = img.getbbox()
            assert bbox is not None
            # Verifica que o personagem cabe inteiro dentro do canvas sem cortes
            assert bbox[0] > 0 and bbox[1] > 0
            assert bbox[2] < exported.width and bbox[3] < exported.height

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        anchors = payload["anchors"]
        assert {"root", "left_foot", "right_foot", "head", "hand", "left_hand", "right_hand"} <= set(anchors)
        for key in ("left_foot", "right_foot", "head", "left_hand", "right_hand"):
            assert len(anchors[key]["px"]) == 2
            assert len(anchors[key]["local_m"]) == 3
            assert "rotation_deg" in anchors[key]
        hand_z_positions.append(anchors["right_hand"]["local_m"][2])
        assert anchors["head"]["local_m"][2] > anchors["left_foot"]["local_m"][2] + 1.0

    # Durante o gesto 'acenar', a mão direita sobe significativamente ao longo dos quadros
    assert max(hand_z_positions) - min(hand_z_positions) > 0.25


def test_cache_key_is_deterministic_and_invalidates_on_change():
    s1 = load_project_data(_scene_with_closeup("aberto", action="acenar")).cenas[0]
    s2 = load_project_data(_scene_with_closeup("aberto", action="acenar")).cenas[0]
    s3 = load_project_data(_scene_with_closeup("aberto", action="apontar")).cenas[0]

    k1 = compute_scene_cache_key(s1, width=540, height=960, fps=15, preview=True)
    k2 = compute_scene_cache_key(s2, width=540, height=960, fps=15, preview=True)
    k3 = compute_scene_cache_key(s3, width=540, height=960, fps=15, preview=True)
    k4 = compute_scene_cache_key(s1, width=1080, height=1920, fps=30, preview=False)

    assert k1 == k2
    assert k1 != k3
    assert k1 != k4
