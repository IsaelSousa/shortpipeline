"""Testes da Fase 3 do motor Cena 3D: olhar automático, DOF, movimento secundário, lip-sync por palavras e A/B."""
from __future__ import annotations

from pathlib import Path

import pytest

from engine25d.audio_analysis import STEP, build_word_speech_track, word_timing_envelope
from engine25d.scene import load_scene_data
from shortpipeline.scene3d.camera import compute_shot_dof
from shortpipeline.scene3d.character_export import (
    build_engine25d_scene_dict,
    compute_frame_views,
    compute_gaze_and_motion_tracks,
    resolve_character_gaze_target_at,
)
from shortpipeline.scene3d.schema import Scene3DError, load_project_data


def _two_person_project_dict(*, extra_olhar=None, word_timings=None):
    lara = {
        "id": "lara",
        "marca": "sofa",
        "direcao": [0.0, -1.0, 0.0],
        "movimentos": [],
        "acoes": [{"tempo": 0.2, "acao": "falar", "duracao": 1.4}],
    }
    if extra_olhar is not None:
        lara["olhar"] = extra_olhar

    paulo = {
        "id": "paulo",
        "marca": "janela",
        "direcao": [0.0, -1.0, 0.0],
        "movimentos": [],
        "acoes": [{"tempo": 1.8, "acao": "falar", "duracao": 1.4}],
    }
    cena = {
        "id": "cena_01",
        "set": "sala",
        "luz": "dia",
        "duracao": 3.5,
        "cameras": [
            {"inicio": 0.0, "fim": 1.75, "preset": "dois", "movimento": "fixa", "alvo_personagem": "lara"},
            {"inicio": 1.75, "fim": 3.5, "preset": "close_janela", "movimento": "aproxima", "alvo_personagem": "paulo"},
        ],
        "personagens": [lara, paulo],
        "objetos": [
            {"id": "livro", "modelo": "livro", "anexo": {"tipo": "marca", "marca": "centro", "offset": [0, 0, 0.45]}}
        ],
    }
    if word_timings is not None:
        cena["word_timings"] = word_timings
    return {
        "version": 1,
        "titulo": "Teste Fase 3",
        "width": 540,
        "height": 960,
        "fps": 15,
        "personagens": {
            "lara": {
                "pose": "idle",
                "style": {"body": "feminine", "hair": "ponytail", "outfit": "ranger", "accessories": ["earrings"]},
            },
            "paulo": {
                "pose": "idle",
                "style": {"body": "masculine", "hair": "short", "outfit": "jacket", "accessories": ["hood"]},
            },
        },
        "cenas": [cena],
    }


def test_gaze_schema_rejects_self_or_unknown_target():
    bad_self = _two_person_project_dict(extra_olhar={"alvo": "lara"})
    with pytest.raises(Scene3DError):
        load_project_data(bad_self)

    bad_target = _two_person_project_dict(extra_olhar=[{"inicio": 0.0, "fim": 1.0, "alvo": "inexistente"}])
    with pytest.raises(Scene3DError):
        load_project_data(bad_target)


def test_auto_dialogue_gaze_steers_listener_toward_speaker_and_turns_head_and_pupils():
    spec = load_project_data(_two_person_project_dict())
    cena = spec.cenas[0]
    lara, paulo = cena.personagens[0], cena.personagens[1]

    # Em t=0.6, lara está falando e paulo ouvindo -> paulo olha para lara (não explícito)
    tgt_paulo, turn_paulo, explicit_paulo = resolve_character_gaze_target_at(cena, paulo, 0.6, (0.0, -4.0, 1.3))
    assert turn_paulo is True
    assert explicit_paulo is False
    assert tgt_paulo is not None
    assert tgt_paulo[0] == pytest.approx(lara.posicao[0], abs=0.05)

    # Em t=2.4, paulo está falando e lara ouvindo -> lara olha para paulo
    tgt_lara, turn_lara, explicit_lara = resolve_character_gaze_target_at(cena, lara, 2.4, (0.0, -4.0, 1.3))
    assert turn_lara is True
    assert explicit_lara is False
    assert tgt_lara is not None
    assert tgt_lara[0] == pytest.approx(paulo.posicao[0], abs=0.05)

    # Explicit olhar para prop ("livro") e câmera também direciona pistas de olhos/cabeça
    spec_exp = load_project_data(
        _two_person_project_dict(
            extra_olhar=[
                {"inicio": 0.0, "fim": 1.5, "alvo": "paulo"},
                {"inicio": 1.5, "fim": 3.5, "alvo": "camera"},
            ]
        )
    )
    c_exp = spec_exp.cenas[0]
    views = compute_frame_views(c_exp, c_exp.personagens[0], fps=15, total_frames=53)
    # Enquanto olha para paulo (+X) no começo, lara sai do frontal puro e aponta para paulo
    assert views[6][0] in ("three_quarter", "profile")
    # Quando passa a olhar para camera em t>1.5s, volta para frontal
    assert views[-5][0] == "front"

    tracks = compute_gaze_and_motion_tracks(
        c_exp, c_exp.personagens[0], view_name="three_quarter", flip=False, fps=15, total_frames=53
    )
    assert "gaze_x" in tracks and any(abs(k["value"]) > 0.2 for k in tracks["gaze_x"])


def test_camera_dof_focuses_target_and_varies_fstop_between_wide_and_closeup():
    states = {
        "lara": ((0.0, -0.3, 0.0), 0.96, True),
        "paulo": ((1.1, 0.6, 0.0), 1.04, False),
    }
    cam_pos = (0.0, -4.2, 1.3)
    cam_tgt = (0.0, 0.0, 1.0)

    use_w, fstop_w, dist_w = compute_shot_dof(
        cam_pos=cam_pos, cam_tgt=cam_tgt, lens=30.0, preset="aberto",
        alvo_personagem=None, char_states=states,
    )
    assert use_w is True
    assert fstop_w >= 7.5

    use_c, fstop_c, dist_c = compute_shot_dof(
        cam_pos=(0.4, -1.8, 1.32), cam_tgt=cam_tgt, lens=45.0, preset="close_janela",
        alvo_personagem="paulo", char_states=states,
    )
    assert use_c is True
    assert fstop_c <= 3.5
    assert dist_c < dist_w
    # Foco acompanha exatamente a distância até o rosto de "paulo"
    paulo_head = (1.1, 0.6, 1.38 * 1.04)
    expected_dist = sum((a - b) ** 2 for a, b in zip((0.4, -1.8, 1.32), paulo_head)) ** 0.5
    assert dist_c == pytest.approx(expected_dist, abs=1e-3)


def test_secondary_motion_is_deterministic_and_follows_motion():
    scene_dict = {
        "width": 540,
        "height": 960,
        "fps": 30,
        "duration": 2.0,
        "layers": [
            {
                "type": "character",
                "id": "viajante",
                "view": "three_quarter",
                "x": [{"time": 0.0, "value": -120}, {"time": 0.6, "value": 120}],
                "y": 140,
                "secondary_motion": True,
                "style": {
                    "body": "feminine",
                    "hair": "ponytail",
                    "outfit": "ranger",
                    "accessories": ["hood"],
                },
            }
        ],
        "events": [{"frame": 0, "character": "viajante", "action": "andar"}],
    }
    scene = load_scene_data(scene_dict, Path("inline_sec.json"))
    char = scene.layers[0]

    # Chamada fora de ordem vs em ordem precisa dar exatamente a mesma pose (determinístico)
    def _part_states(ch, t):
        return [
            (round(st["x"], 4), round(st["y"], 4), round(st["rotation"], 4))
            for _, st in ch.frame(t)
        ]

    frame_late_first = _part_states(char, 0.65)
    frame_early = _part_states(char, 0.10)
    frame_late_second = _part_states(char, 0.65)
    assert frame_late_first == frame_late_second
    assert frame_early != frame_late_first

    # Capa e capuz têm atraso dinâmico distinto da pose sem secondary_motion
    char_no_sec = load_scene_data(
        {
            **scene_dict,
            "layers": [{**scene_dict["layers"][0], "secondary_motion": False}],
        },
        Path("inline_no_sec.json"),
    ).layers[0]
    p_sec = _part_states(char, 0.62)
    p_raw = _part_states(char_no_sec, 0.62)
    assert p_sec != p_raw


def test_word_timing_lip_sync_opens_on_syllables_and_closes_in_pauses():
    words = [
        {"text": "Ola", "start": 0.2, "end": 0.6},
        {"text": "mundo", "start": 1.2, "end": 1.7},
    ]
    env = word_timing_envelope(words, duration=2.2)
    # Durante pausa [0.7..1.1], abertura deve zerar; picos de sílabas abrem forte
    assert env[round(0.85 / STEP)] == 0.0
    assert env[round(0.30 / STEP)] > 0.60
    assert env[round(0.40 / STEP)] == pytest.approx(0.16, abs=0.05)
    assert env[round(1.325 / STEP)] > 0.60

    track = build_word_speech_track(words, duration=2.2)
    assert track.at(0.30) > 0.60
    assert track.at(0.85) == 0.0
    assert track.at(1.325) > 0.60

    # Encaminhamento do word_timings para build_engine25d_scene_dict embute audio_analysis com words
    spec = load_project_data(_two_person_project_dict(word_timings=words))
    e25 = build_engine25d_scene_dict(
        spec.cenas[0].personagens[0],
        duration=spec.cenas[0].duracao,
        fps=15,
        canvas_w=256,
        canvas_h=512,
        char_scale=1.0,
        char_y_px=120.0,
        view="front",
        speech_words=spec.cenas[0].word_timings,
    )
    assert "audio_analysis" in e25
    assert e25["audio_analysis"][0]["words"] == [
        {"text": "Ola", "start": 0.2, "end": 0.6},
        {"text": "mundo", "start": 1.2, "end": 1.7},
    ]


def test_ab_comparison_builders_produce_valid_specs():
    from scripts.scene3d_ab import build_default_e25d_scene, build_default_scene3d_project

    e25d_dict = build_default_e25d_scene(width=540, height=960, fps=15)
    scene = load_scene_data(e25d_dict, Path("inline_ab.json"))
    assert scene.width == 540 and scene.height == 960

    s3d_dict = build_default_scene3d_project(width=540, height=960, fps=15)
    spec = load_project_data(s3d_dict)
    assert len(spec.cenas) == 1
    assert spec.cenas[0].variacao == "pastel_pessego"
