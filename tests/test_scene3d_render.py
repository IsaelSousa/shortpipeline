"""Teste de integração do render Blender no motor Cena 3D (ignorado se Blender ausente)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from shortpipeline.scene3d.pipeline import render_project
from shortpipeline.scene3d.schema import load_project_data

HAS_BLENDER = Path("/usr/bin/blender").is_file() or shutil.which("blender") is not None


@pytest.mark.skipif(not HAS_BLENDER, reason="Blender não encontrado no sistema.")
def test_render_preview_and_cache_hit(tmp_path: Path):
    data = {
        "set": "sala",
        "luz": "noite",
        "duracao": 0.2,
        "cameras": [{"inicio": 0.0, "fim": 0.2, "preset": "aberto", "movimento": "aproxima"}],
        "personagens": [
            {
                "id": "lucas",
                "marca": "centro",
                "style": {"body": "masculine", "outfit": "jacket"},
                "acoes": [{"tempo": 0.0, "acao": "acenar", "duracao": 0.2}],
            }
        ],
        "objetos": [
            {
                "id": "caneca",
                "tipo": "procedural",
                "modelo": "caneca",
                "anexo": {"tipo": "mao", "personagem": "lucas", "mao": "right_hand"},
            }
        ],
    }
    spec = load_project_data(data)
    out_mp4 = tmp_path / "mini_preview.mp4"
    cache_dir = tmp_path / "cache"

    rep1 = render_project(spec, out_mp4, preview=True, cache_dir=cache_dir)
    assert out_mp4.is_file()
    assert out_mp4.stat().st_size > 1000
    assert rep1.scenes[0].cache_hit is False

    rep2 = render_project(spec, out_mp4, preview=True, cache_dir=cache_dir)
    assert rep2.scenes[0].cache_hit is True
