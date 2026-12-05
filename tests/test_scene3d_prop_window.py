"""Props with a time window: the cup in the hand and the cup on the floor never coexist."""
from __future__ import annotations

from pathlib import Path

import pytest

from shortpipeline.scene3d.pipeline import _build_blender_job
from shortpipeline.scene3d.schema import Scene3DError, load_project_data
from test_scene3d_fase3 import _two_person_project_dict


def _project(objs):
    data = _two_person_project_dict()
    data["cenas"][0]["objetos"] = objs
    return data


HAND = {"id": "copo_mao", "modelo": "caneca", "anexo": {"tipo": "mao", "personagem": "lara", "mao": "left_hand"},
        "inicio": 0.0, "fim": 1.5}
FLOOR = {"id": "copo_chao", "modelo": "caneca", "anexo": {"tipo": "marca", "marca": "centro"}, "inicio": 1.5}


def test_prop_window_survives_schema_and_reaches_blender_job(tmp_path):
    cena = load_project_data(_project([HAND, FLOOR])).cenas[0]
    assert (cena.objetos[0].inicio, cena.objetos[0].fim) == (0.0, 1.5)
    assert (cena.objetos[1].inicio, cena.objetos[1].fim) == (1.5, None)
    dirs = {c.id: tmp_path for c in cena.personagens}
    job = _build_blender_job(cena, exported_dirs=dirs, render_frames_dir=tmp_path, stats_path=tmp_path / "s.json",
                             width=540, height=960, fps=15, frame_count=53, preview=True)
    windows = {o["id"]: (o["inicio"], o["fim"]) for o in job["objetos"]}
    assert windows == {"copo_mao": (0.0, 1.5), "copo_chao": (1.5, None)}


def test_props_without_window_stay_visible_all_scene():
    cena = load_project_data(_project([{**HAND, "inicio": None, "fim": None}])).cenas[0]
    assert cena.objetos[0].inicio is None and cena.objetos[0].fim is None


def test_prop_window_rejects_end_before_start():
    with pytest.raises(Scene3DError):
        load_project_data(_project([{**HAND, "inicio": 2.0, "fim": 1.0}]))
