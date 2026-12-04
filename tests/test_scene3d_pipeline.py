"""Testes de integração do motor Cena 3D no pipeline do ShortPipeline e na UI."""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import needs_ffmpeg
from fastapi.testclient import TestClient

from shortpipeline import config, db
from shortpipeline.pipeline import core, run_job
from shortpipeline.providers import tts
from shortpipeline.server import app

HAS_BLENDER = Path("/usr/bin/blender").is_file() or shutil.which("blender") is not None


def _generic_script() -> dict:
    return {
        "title": "A lanterna na sala #shorts",
        "description": "História curta de teste.",
        "tags": ["teste", "historia"],
        "cover_text": "a [lanterna]",
        "scenes": [
            {"narration": "Na sala clara, Carlos acena antes de sair.", "visual": "Carlos na sala"},
            {"narration": "Na rua à noite, ele encontra a caixa iluminada.", "visual": "Carlos com lanterna na rua"},
        ],
    }


def _directed_json() -> dict:
    return {
        "version": 1,
        "titulo": "A lanterna na sala",
        "personagens": {
            "carlos": {
                "pose": "idle",
                "style": {
                    "body": "masculine",
                    "build": "regular",
                    "face": "oval",
                    "hair": "short",
                    "outfit": "jacket",
                    "accessories": [],
                    "colors": {
                        "skin": "#C68B5E",
                        "hair": "#2A1B12",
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
                "duracao": 1.0,
                "cameras": [{"inicio": 0.0, "fim": 1.0, "preset": "aberto", "movimento": "aproxima"}],
                "personagens": [
                    {
                        "id": "carlos",
                        "marca": "centro",
                        "acoes": [
                            {"tempo": 0.0, "acao": "falar", "duracao": 0.9},
                            {"tempo": 0.1, "acao": "acenar", "duracao": 0.7},
                        ],
                    }
                ],
                "objetos": [],
            },
            {
                "id": "cena_02",
                "set": "rua_noite",
                "luz": "noite",
                "duracao": 1.0,
                "cameras": [{"inicio": 0.0, "fim": 1.0, "preset": "close_esquina", "movimento": "fixa"}],
                "personagens": [
                    {
                        "id": "carlos",
                        "marca": "esquina",
                        "acoes": [{"tempo": 0.0, "acao": "falar", "duracao": 0.9}],
                    }
                ],
                "objetos": [
                    {
                        "id": "lanterna",
                        "tipo": "procedural",
                        "modelo": "lanterna",
                        "luz_ativa": True,
                        "anexo": {"tipo": "mao", "personagem": "carlos", "mao": "right_hand"},
                    }
                ],
            },
        ],
    }


def test_meta_and_ui_expose_cena3d_engine(channel):
    client = TestClient(app)
    meta = client.get("/api/meta").json()
    assert "cena3d" in meta["animated_engines"]
    assert "motion" in meta["animated_engines"]
    assert "engine25d" in meta["animated_engines"]

    channels_js = (config.ROOT / "web" / "js" / "channels.js").read_text(encoding="utf-8")
    assert "animated.engine" in channels_js
    assert "cena3d" in channels_js


@needs_ffmpeg
def test_cena3d_pipeline_stages_with_mocked_blender(channel, monkeypatch):
    from shortpipeline.pipeline import animated_scene3d

    rendered_calls: list[dict] = []

    def fake_render_project(spec, output_mp4, *, preview=False, cache_dir=None, **_kwargs):
        w, h, fps = (540, 960, 15) if preview else (spec.width, spec.height, spec.fps)
        total = sum(c.duracao for c in spec.cenas)
        Path(output_mp4).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                "-i", f"color=c=#223344:s={w}x{h}:r={fps}:d={total:.3f}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(output_mp4),
            ],
            check=True,
        )
        rendered_calls.append({
            "preview": preview,
            "durations": [c.duracao for c in spec.cenas],
            "audios": [c.audio for c in spec.cenas],
        })

    async def fake_text(self, stage_key, prompt, *, image=None, timeout=None):
        if "pesquisador" in prompt:
            return json.dumps({"question": "Onde está a lanterna?", "facts": [], "safety": "", "avoid": []})
        if "diretor de cena e cinematografia 3D" in prompt:
            return json.dumps(_directed_json(), ensure_ascii=False)
        if "Avalie como diretor de animação 3D" in prompt:
            return json.dumps({"score": 9, "issues": []})
        return json.dumps(_generic_script(), ensure_ascii=False)

    async def fake_synthesize(text_, dest, opts, providers_cfg):
        plain = tts.strip_tags(text_)
        seconds = max(0.4, len(plain.split()) * 0.08)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=240:d={seconds}", "-ac", "1", str(dest)],
            check=True,
        )
        return tts.even_words(plain, seconds)

    monkeypatch.setattr(animated_scene3d, "render_project", fake_render_project)
    monkeypatch.setattr(core.Ctx, "text", fake_text)
    monkeypatch.setattr(tts, "synthesize", fake_synthesize)

    cfg = config.load()
    ch = cfg["channels"][channel]
    ch["review"].update(require_approval=False, approve_before_render=False)
    ch["creative"].update(sound=False, review_script=False)
    ch["animated"]["engine"] = "cena3d"
    ch["models"]["critica"]["provider"] = "codex"
    config.save(cfg)

    job = db.create_job(channel, topic="uma lanterna na sala", kind="animado")
    asyncio.run(asyncio.wait_for(run_job(job["id"]), timeout=180))
    saved = db.get_job(job["id"])
    assert saved["status"] == "done", saved.get("error")
    assert len(rendered_calls) == 2
    assert rendered_calls[0]["preview"] is True and rendered_calls[1]["preview"] is False
    # Durações das cenas no Cena 3D vêm diretamente dos áudios de narração
    assert rendered_calls[1]["durations"] == pytest.approx(saved["data"]["durations"], abs=0.01)
    assert all(p is not None and p.is_file() for p in rendered_calls[1]["audios"])

    jdir = config.JOBS_DIR / job["id"]
    assert (jdir / "scene3d" / "project.json").is_file()
    assert (jdir / "preview.mp4").is_file()
    assert (jdir / "final.mp4").is_file()
    assert (jdir / "cover" / "cover.jpg").is_file()


@needs_ffmpeg
@pytest.mark.skipif(not HAS_BLENDER, reason="Blender não encontrado no sistema.")
def test_cena3d_pipeline_real_blender_short_e2e(channel, monkeypatch):
    async def fake_text(self, stage_key, prompt, *, image=None, timeout=None):
        if "pesquisador" in prompt:
            return json.dumps({"question": "Como iluminar a rua?", "facts": [], "safety": "", "avoid": []})
        if "diretor de cena e cinematografia 3D" in prompt:
            return json.dumps(_directed_json(), ensure_ascii=False)
        if "Avalie como diretor de animação 3D" in prompt:
            return json.dumps({"score": 9, "issues": []})
        return json.dumps(_generic_script(), ensure_ascii=False)

    async def fake_synthesize(text_, dest, opts, providers_cfg):
        plain = tts.strip_tags(text_)
        seconds = 0.25
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=240:d={seconds}", "-ac", "1", str(dest)],
            check=True,
        )
        return tts.even_words(plain, seconds)

    monkeypatch.setattr(core.Ctx, "text", fake_text)
    monkeypatch.setattr(tts, "synthesize", fake_synthesize)

    cfg = config.load()
    ch = cfg["channels"][channel]
    ch["review"].update(require_approval=False, approve_before_render=False)
    ch["creative"].update(sound=False, review_script=False)
    ch["animated"]["engine"] = "cena3d"
    ch["models"]["critica"]["provider"] = "codex"
    config.save(cfg)

    job = db.create_job(channel, topic="lanterna na sala", kind="animado")
    asyncio.run(asyncio.wait_for(run_job(job["id"]), timeout=300))
    saved = db.get_job(job["id"])
    assert saved["status"] == "done", saved.get("error")

    final = config.JOBS_DIR / job["id"] / "final.mp4"
    info = json.loads(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(final)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}
    assert abs(float(info["format"]["duration"]) - sum(saved["data"]["durations"])) < 0.25
