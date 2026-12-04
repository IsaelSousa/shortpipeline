"""Testes do diretor IA (prompts + validação + retry de reparo) do motor Cena 3D."""
from __future__ import annotations

import asyncio
import json

import pytest

from shortpipeline.scene3d.director import direct_scene3d, format_sets_catalog, format_valid_options
from shortpipeline.scene3d.schema import Scene3DError


def _sample_script() -> dict:
    return {
        "title": "A chave desaparecida",
        "scenes": [
            {"narration": "Na sala clara, Ana procura a chave sobre a mesa.", "visual": "Ana acena preocupada"},
            {"narration": "Na rua à noite, ela encontra a caixa perto do poste.", "visual": "Ana caminha até a esquina"},
        ],
    }


def _valid_directed_json() -> dict:
    return {
        "version": 1,
        "titulo": "A chave desaparecida",
        "personagens": {
            "ana": {
                "pose": "idle",
                "style": {
                    "body": "feminine",
                    "build": "regular",
                    "face": "oval",
                    "hair": "ponytail",
                    "outfit": "jacket",
                    "accessories": [],
                    "colors": {
                        "skin": "#D99B72",
                        "hair": "#3A2218",
                        "clothes": "#3B82F6",
                        "pants": "#1E293B",
                        "accent": "#FACC15",
                        "eyes": "#3B2F2F",
                    },
                },
            }
        },
        "cenas": [
            {
                "id": "cena_01",
                "set": "sala",
                "luz": "dia",
                "duracao": 99.0,  # diretor será normalizado para duração exata da narração
                "cameras": [{"inicio": 0.0, "fim": 99.0, "preset": "aberto", "movimento": "aproxima"}],
                "personagens": [
                    {
                        "id": "ana",
                        "marca": "centro",
                        "direcao": [0.0, -1.0, 0.0],
                        "acoes": [
                            {"tempo": 0.1, "acao": "falar", "duracao": 2.0},
                            {"tempo": 0.5, "acao": "pensativo", "duracao": 1.5},
                        ],
                    }
                ],
                "objetos": [
                    {
                        "id": "caneca",
                        "tipo": "procedural",
                        "modelo": "caneca",
                        "anexo": {"tipo": "mao", "personagem": "ana", "mao": "right_hand"},
                    }
                ],
            },
            {
                "id": "cena_02",
                "set": "rua_noite",
                "luz": "noite",
                "duracao": 99.0,
                "cameras": [{"inicio": 0.0, "fim": 99.0, "preset": "dois", "movimento": "segue", "alvo_personagem": "ana"}],
                "personagens": [
                    {
                        "id": "ana",
                        "marca": "banco",
                        "movimentos": [{"inicio": 0.3, "fim": 2.4, "marca": "calcada"}],
                        "acoes": [
                            {"tempo": 0.3, "acao": "andar", "duracao": 2.1},
                            {"tempo": 0.4, "acao": "falar", "duracao": 2.2},
                        ],
                    }
                ],
                "objetos": [
                    {
                        "id": "caixa_item",
                        "tipo": "procedural",
                        "modelo": "caixa",
                        "anexo": {"tipo": "marca", "marca": "esquina"},
                    }
                ],
            },
        ],
    }


def test_sets_catalog_and_valid_options_include_manifests():
    catalog = format_sets_catalog()
    options = format_valid_options()

    assert "sala" in catalog and "rua_noite" in catalog
    assert "centro" in catalog and "calcada" in catalog and "close_esquina" in catalog
    assert "masculine" in options and "feminine" in options
    assert "jacket" in options and "caneca" in options and "orbita" in options


def test_direct_scene3d_repairs_once_on_validation_error():
    bad = _valid_directed_json()
    bad["cenas"][0]["set"] = "set_que_nao_existe"
    good = _valid_directed_json()

    prompts_seen: list[str] = []
    repairs_seen: list[str] = []

    async def ask(prompt: str) -> str:
        prompts_seen.append(prompt)
        return json.dumps(bad, ensure_ascii=False)

    async def repair(prompt: str) -> str:
        repairs_seen.append(prompt)
        return f"```json\n{json.dumps(good, ensure_ascii=False)}\n```"

    payload, spec = asyncio.run(
        direct_scene3d(
            ask,
            _sample_script(),
            [3.2, 4.1],
            repair_fn=repair,
            channel_name="Canal Teste",
            niche="histórias curtas",
        )
    )
    assert len(prompts_seen) == 1
    assert len(repairs_seen) == 1
    assert "set_que_nao_existe" in repairs_seen[0]
    assert [c.duracao for c in spec.cenas] == [3.2, 4.1]
    assert [c.set_name for c in spec.cenas] == ["sala", "rua_noite"]
    assert payload["cenas"][0]["cameras"][0]["fim"] == 3.2


def test_direct_scene3d_raises_after_one_repair_retry():
    bad = _valid_directed_json()
    bad["cenas"][0]["personagens"][0]["style"] = {"outfit": "armadura_inventada"}
    calls = 0

    async def ask(prompt: str) -> str:
        nonlocal calls
        calls += 1
        return json.dumps(bad, ensure_ascii=False)

    with pytest.raises(Scene3DError):
        asyncio.run(direct_scene3d(ask, _sample_script(), [3.0, 3.0]))
    assert calls == 2  # 1 tentativa inicial + 1 tentativa de reparo


def test_overlapping_actions_are_trimmed_or_dropped():
    from shortpipeline.scene3d.director import _resolve_action_overlaps

    acts = [
        {"tempo": 0.0, "acao": "acenar", "duracao": 2.0},
        {"tempo": 1.0, "acao": "apontar", "duracao": 1.0},
        {"tempo": 1.1, "acao": "mao_queixo", "duracao": 1.0},
    ]
    out = _resolve_action_overlaps(acts)
    assert [a["acao"] for a in out] == ["acenar", "apontar"]
    assert out[0]["tempo"] + out[0]["duracao"] < out[1]["tempo"]


def test_scene_without_characters_gets_the_host_at_a_mark():
    from shortpipeline.scene3d.director import _fallback_cast

    project = {"personagens": {"host": {"style": {}}}}
    scene = {"set": "cozinha", "personagens": []}
    out = _fallback_cast(project, scene, [scene])
    assert out and out[0]["id"] == "host" and out[0]["marca"]


def test_close_on_empty_mark_is_retargeted_and_zoom_capped():
    from shortpipeline.scene3d.director import _fix_close_shots

    scene = {"set": "cozinha", "personagens": [{"id": "a", "marca": "centro"}],
             "cameras": [{"preset": "close_balcao", "lens": 90.0}]}
    _fix_close_shots(scene)
    cam = scene["cameras"][0]
    assert cam["preset"] == "close_centro"
    assert cam["lens"] < 90.0
