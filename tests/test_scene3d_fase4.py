"""Testes da Fase 4 do motor Cena 3D: 7 sets, variações, rotação por canal e Estúdio de Sets."""
from __future__ import annotations

import asyncio
import json

from fastapi.testclient import TestClient

from shortpipeline import db
from shortpipeline.pipeline import animated_scene3d
from shortpipeline.scene3d.cache import compute_scene_cache_key
from shortpipeline.scene3d.director import direct_scene3d, format_sets_catalog
from shortpipeline.scene3d.schema import load_project_data
from shortpipeline.scene3d.sets import discover_sets, load_set_manifest, resolve_set_dir, resolve_set_variation
from shortpipeline.server import app

EXPECTED_SETS = {
    "cozinha",
    "floresta_noite",
    "laboratorio",
    "quarto",
    "rua_noite",
    "sala",
    "taverna",
}


def test_all_seven_sets_manifests_and_variations_and_previews():
    found = set(discover_sets())
    assert EXPECTED_SETS <= found

    for name in sorted(EXPECTED_SETS):
        sdir = resolve_set_dir(name)
        manifest = load_set_manifest(sdir)
        assert {"dia", "entardecer", "noite"} <= set(manifest.presets_luz)
        assert len(manifest.cameras) >= 4
        assert "aberto" in manifest.cameras
        assert "de_cima" in manifest.cameras
        assert any(k in manifest.cameras for k in ("dois", "meio"))
        assert any(k.startswith("close") for k in manifest.cameras)
        assert len(manifest.marcas) >= 3
        assert len(manifest.variacoes) >= 2
        assert (sdir / "preview.jpg").is_file()

        paleta_resolved, opt_props = resolve_set_variation(manifest, next(iter(k for k in manifest.variacoes if k != "padrao")))
        assert paleta_resolved
        assert isinstance(opt_props, tuple)


def test_variation_changes_scene_cache_key():
    base = {
        "version": 1,
        "titulo": "Var Cache",
        "personagens": {"ana": {"pose": "idle", "style": {"body": "feminine"}}},
        "cenas": [
            {
                "id": "c1",
                "set": "quarto",
                "variacao": "padrao",
                "luz": "dia",
                "duracao": 1.0,
                "cameras": [{"inicio": 0.0, "fim": 1.0, "preset": "aberto", "movimento": "fixa"}],
                "personagens": [{"id": "ana", "marca": "centro", "direcao": [0, -1, 0], "movimentos": [], "acoes": []}],
            }
        ],
    }
    spec_a = load_project_data(base)
    spec_b = load_project_data({**base, "cenas": [{**base["cenas"][0], "variacao": "pastel_pessego"}]})
    assert spec_a.cenas[0].variacao == "padrao"
    assert spec_b.cenas[0].variacao == "pastel_pessego"
    assert (
        compute_scene_cache_key(spec_a.cenas[0], width=540, height=960, fps=15, preview=True)
        != compute_scene_cache_key(spec_b.cenas[0], width=540, height=960, fps=15, preview=True)
    )
    assert "pastel_pessego" in format_sets_catalog()


def test_director_rotation_avoids_recent_sets_via_repair_and_deterministic_remap():
    script = {
        "title": "Teste Rotação",
        "scenes": [{"narration": "Oi, tudo bem?", "visual": "Personagem acena."}],
    }
    bad_payload = {
        "version": 1,
        "titulo": "Teste Rotação",
        "personagens": {"ana": {"pose": "idle", "style": {"body": "feminine"}}},
        "cenas": [
            {
                "id": "cena_01",
                "set": "sala",
                "luz": "dia",
                "duracao": 2.0,
                "cameras": [{"inicio": 0.0, "fim": 2.0, "preset": "aberto", "movimento": "fixa"}],
                "personagens": [{"id": "ana", "marca": "sofa", "direcao": [0, -1, 0], "movimentos": [], "acoes": []}],
                "objetos": [{"id": "copo", "modelo": "caneca", "anexo": {"tipo": "marca", "marca": "mesa"}}],
            }
        ],
    }

    # Caso 1: prompt inclui avoid_sets; se IA devolver set evitado na tentativa 0, reparo troca
    prompts_seen: list[str] = []
    repairs_seen: list[str] = []

    async def ask_first_bad(p: str) -> str:
        prompts_seen.append(p)
        return json.dumps(bad_payload)

    repaired_payload = {
        **bad_payload,
        "cenas": [
            {
                **bad_payload["cenas"][0],
                "set": "quarto",
                "cameras": [{"inicio": 0.0, "fim": 2.0, "preset": "aberto", "movimento": "fixa"}],
                "personagens": [{"id": "ana", "marca": "centro", "direcao": [0, -1, 0], "movimentos": [], "acoes": []}],
                "objetos": [],
            }
        ],
    }

    async def repair_good(p: str) -> str:
        repairs_seen.append(p)
        return json.dumps(repaired_payload)

    _, spec1 = asyncio.run(
        direct_scene3d(ask_first_bad, script, [2.0], repair_fn=repair_good, avoid_sets=["sala", "rua_noite"])
    )
    assert "sala" in prompts_seen[0] and "rua_noite" in prompts_seen[0]
    assert len(repairs_seen) == 1
    assert spec1.cenas[0].set_name == "quarto"

    # Caso 2: mesmo se o reparo insistir em "sala", o remap determinístico troca por um set válido não-evitado
    async def repair_stubborn(p: str) -> str:
        return json.dumps(bad_payload)

    norm2, spec2 = asyncio.run(
        direct_scene3d(ask_first_bad, script, [2.0], repair_fn=repair_stubborn, avoid_sets=["sala", "rua_noite"])
    )
    assert spec2.cenas[0].set_name not in {"sala", "rua_noite"}
    assert norm2["cenas"][0]["set"] == spec2.cenas[0].set_name


def test_recently_used_sets_reads_last_n_channel_jobs(monkeypatch, tmp_path):
    p_old = tmp_path / "j1_proj.json"
    p_old.write_text(json.dumps({"cenas": [{"set": "quarto"}]}), encoding="utf-8")

    fake_jobs = [
        {"id": "current_job", "status": "running", "data": {}},
        {"id": "job_recent", "status": "done", "data": {"scene3d": {"sets": ["sala"]}}},
        {"id": "job_cancelled", "status": "cancelled", "data": {"scene3d": {"sets": ["cozinha"]}}},
        {"id": "job_prev", "status": "done", "data": {"scene3d": {"file": str(p_old)}}},
        {"id": "job_older", "status": "done", "data": {"scene3d": {"sets": ["laboratorio"]}}},
    ]
    monkeypatch.setattr(db, "list_jobs", lambda channel, limit=50: fake_jobs if channel == "canal_teste" else [])

    avoided = animated_scene3d.recently_used_sets(
        "canal_teste", last_n=2, exclude_job_id="current_job", jobs_dir=tmp_path
    )
    assert avoided == ["sala", "quarto"]


def test_sets_studio_api_routes(monkeypatch):
    client = TestClient(app)

    res_list = client.get("/api/sets")
    assert res_list.status_code == 200
    sets_data = {s["name"]: s for s in res_list.json()["sets"]}
    assert EXPECTED_SETS <= set(sets_data)
    assert sets_data["quarto"]["preview_url"] == "/api/sets/quarto/preview"

    res_prev = client.get("/api/sets/quarto/preview")
    assert res_prev.status_code == 200
    assert res_prev.headers["content-type"].startswith("image/jpeg")
    assert len(res_prev.content) > 1000

    called = {}

    def fake_render_set_preview(name, out_path=None, **kwargs):
        called["name"] = name
        called.update(kwargs)
        out_path.write_bytes(b"\xff\xd8\xff\xe0FAKEJPEG")
        return out_path

    monkeypatch.setattr("shortpipeline.routes.sets.render_set_preview", fake_render_set_preview)
    res_render = client.post(
        "/api/sets/quarto/render",
        json={"camera": "aberto", "luz": "noite", "variacao": "pastel_pessego"},
    )
    assert res_render.status_code == 200
    assert res_render.content.startswith(b"\xff\xd8\xff\xe0")
    assert called == {
        "name": "quarto",
        "camera": "aberto",
        "luz": "noite",
        "variacao": "pastel_pessego",
    }

    res_bad = client.post("/api/sets/quarto/render", json={"camera": "nao_existe"})
    assert res_bad.status_code == 422
