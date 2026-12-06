"""Tests for reusable Cena 3D cinematic lighting, per-shot overrides, volumetrics, and animated lights."""
from __future__ import annotations

import shutil
from copy import deepcopy
from pathlib import Path

import pytest

from shortpipeline.scene3d.cache import compute_scene_cache_key
from shortpipeline.scene3d.lighting import (
    eval_light_animation,
    merge_lighting_config,
    resolve_character_lighting_for_char,
)
from shortpipeline.scene3d.pipeline import _build_blender_job, render_project
from shortpipeline.scene3d.schema import Scene3DError, load_project_data

HAS_BLENDER = Path("/usr/bin/blender").is_file() or shutil.which("blender") is not None


def _base_project() -> dict:
    return {
        "version": 1,
        "titulo": "Teste Iluminação",
        "width": 540,
        "height": 960,
        "fps": 15,
        "personagens": {
            "ana": {
                "pose": "idle",
                "style": {"body": "feminine", "outfit": "jacket", "hair": "ponytail"},
            }
        },
        "cenas": [
            {
                "id": "cena_01",
                "set": "sala",
                "luz": "noite",
                "duracao": 1.0,
                "cameras": [
                    {"inicio": 0.0, "fim": 0.5, "preset": "aberto", "movimento": "fixa"},
                    {
                        "inicio": 0.5,
                        "fim": 1.0,
                        "preset": "close_centro",
                        "movimento": "fixa",
                        "luz": "entardecer",
                        "iluminacao": {
                            "world_strength": 0.06,
                            "lights": [{"name": "Luz_Extra", "type": "POINT", "location": [0, 0, 1.5], "energy": 25.0}],
                        },
                    },
                ],
                "personagens": [{"id": "ana", "marca": "centro", "acoes": []}],
                "objetos": [
                    {
                        "id": "cel",
                        "modelo": "celular",
                        "emissivo": True,
                        "luz_ativa": True,
                        "luz_cor": "#99E5FF",
                        "luz_energia": 12.0,
                        "anexo": {"tipo": "mao", "personagem": "ana", "mao": "right_hand"},
                    }
                ],
            }
        ],
    }


def test_schema_and_cache_support_per_scene_and_per_shot_lighting():
    data = _base_project()
    data["cenas"][0]["iluminacao"] = {"world_strength": 0.08}
    spec1 = load_project_data(data)
    assert spec1.cenas[0].iluminacao == {"world_strength": 0.08}
    assert spec1.cenas[0].cameras[1].luz == "entardecer"
    assert spec1.cenas[0].objetos[0].luz_ativa is True
    assert spec1.cenas[0].objetos[0].luz_cor == "#99E5FF"
    assert spec1.cenas[0].objetos[0].luz_energia == 12.0

    data_mod = deepcopy(data)
    data_mod["cenas"][0]["cameras"][1]["iluminacao"]["world_strength"] = 0.02
    spec2 = load_project_data(data_mod)
    k1 = compute_scene_cache_key(spec1.cenas[0], width=540, height=960, fps=15, preview=True)
    k2 = compute_scene_cache_key(spec2.cenas[0], width=540, height=960, fps=15, preview=True)
    assert k1 != k2

    bad = deepcopy(data)
    bad["cenas"][0]["cameras"][0]["luz"] = "preset_inexistente"
    with pytest.raises(Scene3DError, match="luz"):
        load_project_data(bad)


def test_merge_lighting_config_merges_by_light_name_and_nested_dicts():
    base = {
        "world_strength": 0.1,
        "lights": [
            {"name": "Moon", "type": "SPOT", "energy": 500.0, "color": "#7AA8FF"},
            {"name": "Hall", "type": "SPOT", "energy": 200.0, "color": "#FFB866"},
        ],
        "character_lighting": {"mode": "cinematic", "ambient_floor": 0.16},
    }
    merged = merge_lighting_config(
        base,
        {
            "world_strength": 0.04,
            "lights": [
                {"name": "Moon", "energy": 250.0},
                {"name": "Police", "type": "SPOT", "energy": 900.0},
            ],
            "character_lighting": {"characters": {"villain": {"ambient_floor": 0.10}}},
        },
    )
    assert merged["world_strength"] == 0.04
    assert [l["name"] for l in merged["lights"]] == ["Moon", "Hall", "Police"]
    assert merged["lights"][0]["color"] == "#7AA8FF"
    assert merged["lights"][0]["energy"] == 250.0
    assert merged["character_lighting"]["ambient_floor"] == 0.16
    assert resolve_character_lighting_for_char(merged["character_lighting"], "villain")["ambient_floor"] == 0.10
    assert resolve_character_lighting_for_char(merged["character_lighting"], "hero")["ambient_floor"] == 0.16

    replaced = merge_lighting_config(base, {"replace_lights": True, "lights": [{"name": "Only", "energy": 10.0}]})
    assert [l["name"] for l in replaced["lights"]] == ["Only"]


def test_eval_light_animation_modes():
    e_on, col_r = eval_light_animation(
        {"type": "police", "period_s": 1.0, "colors": ["#FF0000", "#0000FF"], "double_flash": True},
        0.05,
        100.0,
        "#FFFFFF",
    )
    assert e_on == pytest.approx(100.0)
    assert col_r[0] > 0.9 and col_r[2] < 0.01

    e_blue, col_b = eval_light_animation(
        {"type": "police", "period_s": 1.0, "colors": ["#FF0000", "#0000FF"], "double_flash": True},
        0.55,
        100.0,
        "#FFFFFF",
    )
    assert e_blue == pytest.approx(100.0)
    assert col_b[2] > 0.9 and col_b[0] < 0.01

    e_flicker, _ = eval_light_animation(
        {"type": "flicker", "min_factor": 0.6, "max_factor": 1.0},
        0.37,
        50.0,
        "#FFAA55",
    )
    assert 30.0 <= e_flicker <= 50.0

    e_breathe, _ = eval_light_animation(
        {"type": "breathe", "period_s": 2.0, "min_factor": 0.5, "max_factor": 1.0},
        0.5,
        10.0,
        "#FF0000",
    )
    assert e_breathe == pytest.approx(10.0)


def test_build_blender_job_attaches_shot_lighting():
    spec = load_project_data(_base_project())
    job = _build_blender_job(
        spec.cenas[0],
        exported_dirs={"ana": Path("/tmp/ana")},
        render_frames_dir=Path("/tmp/out"),
        stats_path=Path("/tmp/stats.json"),
        width=540,
        height=960,
        fps=15,
        frame_count=15,
        preview=True,
    )
    assert job["cameras"][0]["shot_lighting"] is None
    assert job["cameras"][1]["shot_lighting"]["world_strength"] == 0.06
    assert any(l["name"] == "Luz_Extra" for l in job["cameras"][1]["shot_lighting"]["lights"])


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender não encontrado no sistema.")
def test_render_cinematic_lighting_volumetrics_and_compositor(tmp_path: Path):
    data = _base_project()
    data["cenas"][0]["duracao"] = 0.2
    data["cenas"][0]["cameras"] = [
        {
            "inicio": 0.0,
            "fim": 0.2,
            "preset": "aberto",
            "movimento": "fixa",
            "iluminacao": {
                "lights": [
                    {
                        "name": "Policia",
                        "type": "SPOT",
                        "location": [-1.2, -0.5, 1.8],
                        "target_location": [0.0, 0.0, 0.8],
                        "energy": 240.0,
                        "animacao": {"type": "police", "period_s": 0.4, "colors": ["#FF1A1A", "#1E66FF"]},
                    }
                ]
            },
        }
    ]
    data["cenas"][0]["iluminacao"] = {
        "shading": {"mode": "lit", "roughness": 0.8, "specular": 0.2},
        "color_management": {"view_transform": "AgX", "exposure": 0.2},
        "volumetrics": {"enabled": True, "density": 0.04, "preview_samples": 16},
        "compositor": {
            "enabled": True,
            "glare": {"enabled": True, "type": "Fog Glow", "threshold": 0.9, "strength": 0.3},
            "color_balance": {"enabled": True, "lift": [0.95, 0.98, 1.04], "gamma": [1.0, 1.0, 1.0], "gain": [1.04, 1.0, 0.96]},
        },
        "character_lighting": {"mode": "cinematic", "ambient_floor": 0.2, "light_gain": 1.1},
    }
    spec = load_project_data(data)
    out_mp4 = tmp_path / "cinematic.mp4"
    rep = render_project(spec, out_mp4, preview=True, cache_dir=tmp_path / "cache")
    assert out_mp4.is_file()
    assert out_mp4.stat().st_size > 1000
    assert rep.scenes[0].cache_hit is False
