"""Testes da geração procedural de sets 3D (staging, reparo no Blender, rotas e UI)."""
from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shortpipeline import config
from shortpipeline.scene3d import sets as sets_mod
from shortpipeline.scene3d.pipeline import resolve_blender_bin
from shortpipeline.scene3d.set_generator import (
    approve_staging_set,
    build_generation_prompt,
    discard_staging_set,
    generate_set_to_staging,
    has_configured_llm,
    list_staging_sets,
    pick_few_shot_examples,
    sanitize_set_name,
    validate_set_slug,
)
from shortpipeline.scene3d.sets import SetError
from shortpipeline.server import app


def _sample_manifest(name: str = "biblioteca") -> dict:
    light_template = {
        "world_color": "#DCE6F0",
        "world_strength": 0.4,
        "sun": {
            "enabled": True,
            "energy": 3.0,
            "color": "#FFF2DC",
            "angle_deg": 1.0,
            "direction": [0.7, -0.3, -0.6],
        },
        "lights": [
            {
                "name": "Luz_Teto",
                "type": "POINT",
                "location": [0.0, 0.2, 2.7],
                "energy": 25.0,
                "color": "#FFF5E0",
                "shadow_soft_size": 0.25,
            }
        ],
        "emissive": {"sky": {"color": "#D4EDFF", "strength": 1.5}},
        "character_lighting": {
            "tint_color": "#FFF2DE",
            "tint_factor": 0.18,
            "base_brightness": 0.92,
            "diffuse_mix": 0.14,
        },
    }
    return {
        "version": 1,
        "name": name,
        "description": "Biblioteca aconchegante com estantes e mesa de leitura.",
        "license": "CC0 / procedural",
        "script": "build_set.py",
        "tags": ["interior", "biblioteca", "livros"],
        "paleta": {
            "wall": ["#9BA9B8", "#C8D5E3", "#E6EFF7"],
            "floor": ["#785032", "#AE7B50", "#D1A072"],
            "wood": ["#593A26", "#8C5D3E", "#B07C59"],
            "ink": "#271f33",
        },
        "variacoes": {
            "padrao": {"label": "Clássica", "paleta": {}, "props_opcionais": []},
            "noturna": {
                "label": "Madeira Escura",
                "paleta": {"wall": ["#48536B", "#687694", "#8B9BB8"]},
                "props_opcionais": ["pilha_livros"],
            },
        },
        "marcas": {
            "centro": {"posicao": [0.0, -0.5, 0.0], "direcao": [0.0, -1.0, 0.0], "descricao": "Centro"},
            "estante": {"posicao": [0.8, 0.2, 0.0], "direcao": [-0.3, -0.95, 0.0], "descricao": "Perto da estante"},
        },
        "cameras": {
            "aberto": {"posicao": [0.2, -4.1, 1.3], "alvo": [0.0, 0.4, 1.0], "lens": 34.0},
            "dois": {"posicao": [0.1, -3.5, 1.25], "alvo": [0.0, -0.3, 1.0], "lens": 35.0},
            "close_centro": {"posicao": [0.0, -2.2, 1.32], "alvo": [0.0, -0.5, 1.25], "lens": 42.0},
            "de_cima": {"posicao": [0.1, -2.7, 2.75], "alvo": [0.0, 0.2, 0.7], "lens": 32.0},
        },
        "limites_camera": {"x": [-1.5, 1.8], "y": [-4.6, 0.8], "z": [0.35, 3.05], "lens": [24.0, 85.0]},
        "luz_padrao": "dia",
        "presets_luz": {
            "dia": light_template,
            "entardecer": {**light_template, "world_color": "#9A748E"},
            "noite": {**light_template, "world_color": "#1A243D"},
        },
    }


def _sample_build_set_py(*, broken: bool = False) -> str:
    body = (
        "    if broken_undefined_var:\n        pass\n"
        if broken
        else ""
    )
    return (
        '"""Construtor procedural do set de teste."""\n'
        "from __future__ import annotations\n\n\n"
        "def build_set(helpers, *, preset_cfg: dict, paleta: dict, optional_props: tuple[str, ...] | list[str] = ()) -> None:\n"
        "    opt_set = set(optional_props or ())\n"
        "    mats = {\n"
        '        "wall": helpers.make_toon_material("Parede", *paleta["wall"]),\n'
        '        "floor": helpers.make_toon_material("Chao", *paleta["floor"]),\n'
        '        "wood": helpers.make_toon_material("Madeira", *paleta["wood"]),\n'
        "    }\n"
        '    helpers.make_box("Chao", (5.4, 5.4, 0.12), (0.0, 0.0, -0.06), mats["floor"], bevel=0.0, outline=False)\n'
        '    helpers.make_box("Parede_Fundo", (5.6, 0.16, 4.0), (0.0, 1.9, 2.0), mats["wall"], bevel=0.0, outline=False)\n'
        '    helpers.make_box("Estante", (1.2, 0.4, 1.8), (0.8, 1.5, 0.9), mats["wood"], bevel=0.01, outline_thickness=0.008)\n'
        f"{body}"
        '    if "pilha_livros" in opt_set:\n'
        '        helpers.make_box("Livros", (0.25, 0.2, 0.12), (-0.4, 1.2, 0.06), mats["wood"])\n'
    )


def _format_llm_response(manifest: dict, script_py: str) -> str:
    return (
        "```json\n"
        + json.dumps(manifest, ensure_ascii=False, indent=2)
        + "\n```\n\n```python\n"
        + script_py
        + "\n```"
    )


def test_sanitize_set_name_and_few_shot_prompt():
    assert sanitize_set_name(None, "uma sala de aula iluminada") == "sala_aula_iluminada"
    assert sanitize_set_name(None, "uma sala de aula", existing_names={"sala_aula"}) == "sala_aula_2"
    assert sanitize_set_name("Biblioteca Antiga!", "desc") == "biblioteca_antiga"
    with pytest.raises(SetError):
        validate_set_slug("../fora")

    examples = pick_few_shot_examples()
    assert len(examples) == 2
    prompt = build_generation_prompt("uma biblioteca antiga", "biblioteca_antiga", examples=examples)
    assert examples[0][0] in prompt and examples[1][0] in prompt
    assert "make_toon_material" in prompt
    assert "dia" in prompt and "entardecer" in prompt and "noite" in prompt


def test_generate_set_to_staging_with_mock_llm_and_blender(tmp_path: Path):
    stg_root = tmp_path / "staging"
    prod_root = tmp_path / "assets_sets"
    prod_root.mkdir()

    prompts_seen: list[str] = []
    render_calls: list[dict] = []

    async def fake_ask(prompt: str) -> str:
        prompts_seen.append(prompt)
        return _format_llm_response(_sample_manifest("biblioteca"), _sample_build_set_py())

    def fake_render(name, output_path, **kwargs):
        render_calls.append({"name": name, "output_path": output_path, **kwargs})
        Path(output_path).write_bytes(b"\xff\xd8\xff\xe0FAKE_PREVIEW")
        return Path(output_path)

    res = asyncio.run(
        generate_set_to_staging(
            "uma biblioteca iluminada",
            nome="biblioteca",
            ask_fn=fake_ask,
            render_fn=fake_render,
            staging_root=stg_root,
            sets_root=prod_root,
        )
    )
    assert len(prompts_seen) == 1
    assert len(render_calls) == 1
    assert res["repairs_used"] == 0
    assert (stg_root / "biblioteca" / "manifest.json").is_file()
    assert (stg_root / "biblioteca" / "build_set.py").is_file()
    assert (stg_root / "biblioteca" / "preview.jpg").is_file()
    assert not (prod_root / "biblioteca").exists()


def test_generate_set_repairs_blender_errors_up_to_two_rounds(tmp_path: Path):
    stg_root = tmp_path / "staging"
    prod_root = tmp_path / "assets_sets"
    prod_root.mkdir()

    repair_prompts: list[str] = []

    async def fake_ask(prompt: str) -> str:
        return _format_llm_response(_sample_manifest("cafeteria"), _sample_build_set_py(broken=True))

    async def fake_repair(prompt: str) -> str:
        repair_prompts.append(prompt)
        # Primeira tentativa de reparo ainda vem quebrada; segunda corrige.
        broken = len(repair_prompts) == 1
        return _format_llm_response(_sample_manifest("cafeteria"), _sample_build_set_py(broken=broken))

    render_attempt = 0

    def flaky_render(name, output_path, **kwargs):
        nonlocal render_attempt
        render_attempt += 1
        if render_attempt == 1:
            raise subprocess.CalledProcessError(
                1, ["blender"], output="", stderr="Traceback:\n  NameError: name 'broken_undefined_var' is not defined"
            )
        if render_attempt == 2:
            raise subprocess.CalledProcessError(
                1, ["blender"], output="", stderr="Traceback:\n  AttributeError: 'SetHelpers' object has no attribute 'bad'"
            )
        Path(output_path).write_bytes(b"\xff\xd8\xff\xe0REPAIRED_JPG")
        return Path(output_path)

    res = asyncio.run(
        generate_set_to_staging(
            "uma cafeteria retrô",
            nome="cafeteria",
            ask_fn=fake_ask,
            repair_fn=fake_repair,
            render_fn=flaky_render,
            staging_root=stg_root,
            sets_root=prod_root,
        )
    )
    assert res["repairs_used"] == 2
    assert len(repair_prompts) == 2
    assert "broken_undefined_var" in repair_prompts[0]
    assert "AttributeError" in repair_prompts[1]
    assert (stg_root / "cafeteria" / "preview.jpg").read_bytes().startswith(b"\xff\xd8\xff\xe0")

    # Se falhar também após 2 rounds de reparo, deve abortar com SetError
    async def always_broken(prompt: str) -> str:
        return _format_llm_response(_sample_manifest("falha"), _sample_build_set_py(broken=True))

    def always_fail_render(name, output_path, **kwargs):
        raise subprocess.CalledProcessError(1, ["blender"], stderr="RuntimeError: boom")

    with pytest.raises(SetError, match="após 2 tentativa"):
        asyncio.run(
            generate_set_to_staging(
                "set quebrado",
                nome="falha",
                ask_fn=always_broken,
                render_fn=always_fail_render,
                staging_root=stg_root,
                sets_root=prod_root,
            )
        )


def test_sets_api_generate_poll_staging_approve_and_discard(monkeypatch, tmp_path: Path, fresh_config):
    prod_root = tmp_path / "assets_sets"
    prod_root.mkdir()
    monkeypatch.setattr(sets_mod, "DEFAULT_SETS_DIR", prod_root)

    async def fake_ask_route(prompt: str) -> str:
        name = "estufa" if "estufa" in prompt.lower() else "oficina"
        return _format_llm_response(_sample_manifest(name), _sample_build_set_py())

    def fake_render_route(name, output_path=None, **kwargs):
        out = Path(output_path)
        out.write_bytes(b"\xff\xd8\xff\xe0STAGING_PREVIEW")
        return out

    monkeypatch.setattr("shortpipeline.routes.sets._ask_llm_route", fake_ask_route)
    monkeypatch.setattr("shortpipeline.routes.sets._render_preview_route", fake_render_route)

    client = TestClient(app)

    # Validação de entrada
    assert client.post("/api/sets/generate", json={"descricao": "   "}).status_code == 422

    # 1. Inicia geração em background e faz polling até concluir
    res_gen = client.post("/api/sets/generate", json={"descricao": "uma estufa botânica", "nome": "estufa"})
    assert res_gen.status_code == 200
    job_id = res_gen.json()["job_id"]
    assert res_gen.json()["name"] == "estufa"

    job_state = None
    for _ in range(100):
        poll = client.get(f"/api/sets/generate/{job_id}")
        assert poll.status_code == 200
        job_state = poll.json()
        if job_state["status"] in ("done", "failed"):
            break
        time.sleep(0.02)
    assert job_state is not None and job_state["status"] == "done", job_state
    assert job_state["set"]["staging"] is True
    assert job_state["set"]["name"] == "estufa"

    # 2. Lista staging, lê preview e renderiza com outra câmera/luz no staging
    res_stg = client.get("/api/sets/staging")
    assert res_stg.status_code == 200
    assert [s["name"] for s in res_stg.json()["sets"]] == ["estufa"]

    res_prev = client.get("/api/sets/staging/estufa/preview")
    assert res_prev.status_code == 200
    assert res_prev.content.startswith(b"\xff\xd8\xff\xe0")

    res_stg_render = client.post(
        "/api/sets/staging/estufa/render",
        json={"camera": "de_cima", "luz": "noite", "variacao": "noturna"},
    )
    assert res_stg_render.status_code == 200
    assert res_stg_render.content.startswith(b"\xff\xd8\xff\xe0")

    # Ainda não foi para assets/sets
    assert client.get("/api/sets").json()["sets"] == []

    # 3. Aprova o rascunho -> move para assets/sets
    res_app = client.post("/api/sets/staging/estufa/approve")
    assert res_app.status_code == 200
    assert res_app.json()["ok"] is True
    assert (prod_root / "estufa" / "manifest.json").is_file()
    assert (prod_root / "estufa" / "preview.jpg").is_file()
    assert client.get("/api/sets/staging").json()["sets"] == []
    assert [s["name"] for s in client.get("/api/sets").json()["sets"]] == ["estufa"]

    # Nome já existente em produção retorna 409
    assert client.post("/api/sets/generate", json={"descricao": "outra estufa", "nome": "estufa"}).status_code == 409

    # 4. Gera outro e descarta com DELETE
    res_gen2 = client.post("/api/sets/generate", json={"descricao": "uma oficina mecânica", "nome": "oficina"})
    assert res_gen2.status_code == 200
    job2 = res_gen2.json()["job_id"]
    for _ in range(100):
        st = client.get(f"/api/sets/generate/{job2}").json()
        if st["status"] in ("done", "failed"):
            break
        time.sleep(0.02)
    assert len(list_staging_sets()) == 1

    res_del = client.delete("/api/sets/staging/oficina")
    assert res_del.status_code == 200
    assert client.get("/api/sets/staging").json()["sets"] == []
    assert client.delete("/api/sets/staging/oficina").status_code == 404
    assert client.get("/api/sets/staging/..%2Fetc/preview").status_code in (400, 404)


def test_real_e2e_set_generation_if_llm_configured(tmp_path: Path, fresh_config):
    cfg = fresh_config.load()
    if not has_configured_llm(cfg):
        pytest.skip("Nenhum provedor LLM configurado localmente.")
    try:
        resolve_blender_bin()
    except RuntimeError:
        pytest.skip("Blender não encontrado no ambiente.")

    stg_root = tmp_path / "staging_e2e"
    res = asyncio.run(
        generate_set_to_staging(
            "uma pequena livraria de esquina com estante de livros, balcão de madeira e luminária",
            nome="livraria_e2e",
            staging_root=stg_root,
        )
    )
    manifest = res["manifest"]
    assert manifest.name == "livraria_e2e"
    assert {"dia", "entardecer", "noite"} <= set(manifest.presets_luz)
    assert len(manifest.cameras) >= 4
    assert len(manifest.marcas) >= 2
    assert len(manifest.variacoes) >= 2
    assert res["preview_path"].is_file()
    assert res["preview_path"].read_bytes().startswith(b"\xff\xd8\xff\xe0")
