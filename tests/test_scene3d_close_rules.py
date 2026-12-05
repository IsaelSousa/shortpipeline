"""Close-up rules: one view per close, framing stays on a still character, captions drop glyphless emoji."""
from __future__ import annotations

import copy

from shortpipeline import render
from shortpipeline.scene3d.character_export import compute_frame_view_transitions, compute_frame_views
from shortpipeline.scene3d.director import _fix_close_shots, enforce_director_rules
from shortpipeline.scene3d.schema import load_project_data
from test_scene3d_fase3 import _two_person_project_dict

FPS = 15
FRAMES = 53


def _turning_listener(close: bool) -> dict:
    data = _two_person_project_dict()
    cena = data["cenas"][0]
    cena["personagens"][1]["olhar"] = [
        {"inicio": 0.0, "fim": 2.5, "alvo": "camera"},
        {"inicio": 2.5, "fim": 3.5, "alvo": "lara"},
    ]
    if not close:
        cena["cameras"][1]["preset"] = "dois"
    return data


def _close_frames(spec) -> list[int]:
    return [i for i in range(FRAMES) if i / FPS >= 1.75 + 1e-6]


def test_close_shot_holds_one_view_without_crossfade():
    free = load_project_data(_turning_listener(close=False)).cenas[0]
    free_views = compute_frame_views(free, free.personagens[1], fps=FPS, total_frames=FRAMES)
    assert len({free_views[i] for i in _close_frames(free)}) > 1  # the gaze really turns him

    cena = load_project_data(_turning_listener(close=True)).cenas[0]
    views, blends, _ = compute_frame_view_transitions(cena, cena.personagens[1], fps=FPS, total_frames=FRAMES)
    frames = _close_frames(cena)
    assert len({views[i] for i in frames}) == 1
    assert all(len(blends[i]) == 1 for i in frames)


def test_close_on_character_walking_away_opens_to_wide():
    scene = {
        "set": "cozinha",
        "duracao": 6.0,
        "personagens": [{"id": "a", "marca": "geladeira", "movimentos": [{"inicio": 3.0, "fim": 4.2, "marca": "balcao"}]}],
        "cameras": [
            {"inicio": 0.0, "fim": 3.0, "preset": "close_geladeira", "movimento": "panoramica", "intensidade": 0.4, "lens": 60},
            {"inicio": 3.0, "fim": 4.6, "preset": "close_geladeira", "movimento": "fixa"},
            {"inicio": 4.6, "fim": 6.0, "preset": "close_geladeira", "movimento": "aproxima", "intensidade": 0.35},
        ],
    }
    _fix_close_shots(scene)
    first, walk, after = scene["cameras"]
    assert first["preset"] == "close_geladeira"
    assert first["movimento"] == "fixa"  # no pan sliding the face off a vertical frame
    assert first["lens"] <= 44.0
    assert not walk["preset"].startswith("close")
    assert after["preset"] == "close_balcao"
    assert after["intensidade"] <= 0.12


def test_repair_output_goes_through_director_rules():
    data = _turning_listener(close=True)
    broken = copy.deepcopy(data)
    cam = broken["cenas"][0]["cameras"][1]
    cam.update({"movimento": "orbita", "lens": 120.0, "fim": 99.0})
    broken["cenas"][0]["personagens"][0]["acoes"] = [
        {"tempo": 0.2, "acao": "acenar", "duracao": 2.0},
        {"tempo": 1.0, "acao": "acenar", "duracao": 1.0},
    ]
    out = enforce_director_rules(broken, durations=[3.5], title="t", width=540, height=960, fps=15)
    sc = out["cenas"][0]
    assert sc["cameras"][-1]["fim"] == 3.5
    assert sc["cameras"][1]["movimento"] == "fixa"
    assert sc["cameras"][1]["lens"] <= 45.0
    acts = sc["personagens"][0]["acoes"]
    assert all(a["tempo"] + a["duracao"] <= b["tempo"] + 1e-6 for a, b in zip(acts, acts[1:]) if a.get("duracao"))
    load_project_data(out)


def test_repair_remaps_recently_used_sets():
    data = _turning_listener(close=True)
    out = enforce_director_rules(data, durations=[3.5], title="t", width=540, height=960, fps=15, avoid_sets=["sala"])
    assert out["cenas"][0]["set"] != "sala"
    load_project_data(out)


def test_captions_drop_emoji_and_symbols_the_font_cannot_draw(tmp_path):
    assert render.strip_glyphless("CHOQUE⚡") == "CHOQUE"
    assert render.strip_glyphless("olá👁️‍🗨️ mundo ✨!") == "olá mundo !"
    assert render.strip_glyphless("ÇÃO, 3,5% $10") == "ÇÃO, 3,5% $10"
    dest = tmp_path / "subs.ass"
    words = [{"text": t, "start": i * 0.4, "end": i * 0.4 + 0.35}
             for i, t in enumerate(["o", "choque⚡", "atravessa", "a", "velocidade", "🔥"])]
    render.build_ass(words, {"words_per_caption": 3, "dynamic_emojis": True}, dest)
    body = dest.read_text(encoding="utf-8").split("[Events]", 1)[1]
    import unicodedata
    assert not [ch for ch in body if unicodedata.category(ch) in ("So", "Cs", "Co", "Cn") or ch in "️‍"]
    assert "CHOQUE" in body and "VELOCIDADE" in body


def test_close_frames_the_whole_character_centred_on_its_mark():
    import math

    from shortpipeline.scene3d.director import CLOSE_FRAME_HEIGHT_M
    from shortpipeline.scene3d.sets import load_set_manifest, resolve_set_dir

    manifest = load_set_manifest(resolve_set_dir("rua_noite"))
    scene = {"set": "rua_noite", "duracao": 4.0, "personagens": [{"id": "a", "marca": "esquina"}],
             "cameras": [{"inicio": 0.0, "fim": 4.0, "preset": "close_esquina", "movimento": "aproxima",
                          "intensidade": 0.3, "lens": 41.8}]}
    _fix_close_shots(scene)
    cam = scene["cameras"][0]
    mark = manifest.marcas["esquina"].posicao
    assert cam["alvo"][:2] == [round(mark[0], 3), round(mark[1], 3)]
    dist = math.hypot(cam["posicao"][0] - mark[0], cam["posicao"][1] - mark[1]) * (1 - cam["intensidade"])
    visible = 36.0 * dist / cam["lens"]  # metres of the vertical frame at the character, after the push-in
    assert visible >= CLOSE_FRAME_HEIGHT_M - 0.02
    lim = manifest.limites_camera
    assert lim.x[0] <= cam["posicao"][0] <= lim.x[1] and lim.y[0] <= cam["posicao"][1] <= lim.y[1]
    load_project_data({"version": 1, "titulo": "t", "width": 540, "height": 960, "fps": 15,
                       "personagens": {"a": {"style": {"body": "feminine"}}}, "cenas": [{**scene, "id": "c1", "luz": manifest.luz_padrao}]})
