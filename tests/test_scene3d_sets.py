"""Testes de descoberta e validação de manifestos de sets 3D."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from shortpipeline.scene3d.sets import (
    DEFAULT_SETS_DIR,
    SetError,
    clamp_camera_point,
    discover_sets,
    load_set_manifest,
    resolve_set_dir,
)


def test_discover_sets_includes_sala_and_rua_noite():
    sets = discover_sets()
    assert "sala" in sets
    assert "rua_noite" in sets


@pytest.mark.parametrize("set_name", ["sala", "rua_noite"])
def test_builtin_set_manifests_are_valid(set_name: str):
    set_dir = resolve_set_dir(set_name)
    manifest = load_set_manifest(set_dir)

    assert manifest.name == set_name
    assert manifest.tags
    assert manifest.builder_path.is_file()
    assert "aberto" in manifest.cameras
    assert "dois" in manifest.cameras
    assert "de_cima" in manifest.cameras
    assert any(k.startswith("close_") for k in manifest.cameras)
    assert {"dia", "entardecer", "noite"} <= set(manifest.presets_luz)
    assert manifest.luz_padrao in manifest.presets_luz
    assert len(manifest.marcas) >= 2
    for marca in manifest.marcas.values():
        mag = sum(v * v for v in marca.direcao)
        assert mag == pytest.approx(1.0, abs=1e-4)
    assert (DEFAULT_SETS_DIR / set_name / "preview.jpg").is_file()


def test_clamp_camera_point_respects_bounds():
    manifest = load_set_manifest(resolve_set_dir("sala"))
    clamped = clamp_camera_point((999.0, -999.0, 999.0), manifest.limites_camera)
    assert clamped == (
        manifest.limites_camera.x[1],
        manifest.limites_camera.y[0],
        manifest.limites_camera.z[1],
    )


def test_invalid_manifest_raises_set_error(tmp_path: Path):
    bad_dir = tmp_path / "set_invalido"
    bad_dir.mkdir()
    (bad_dir / "build_set.py").write_text("def build_set(*a, **kw): pass\n", encoding="utf-8")
    manifest_data = {
        "name": "set_invalido",
        "script": "build_set.py",
        "tags": ["teste"],
        "paleta": {},
        "marcas": {"centro": {"posicao": [0, 0, 0], "direcao": [0, -1, 0]}},
        "cameras": {"close_centro": {"posicao": [0, -2, 1], "alvo": [0, 0, 1], "lens": 35}},
        "limites_camera": {"x": [-2, 2], "y": [-4, 1], "z": [0.2, 3], "lens": [20, 80]},
        "presets_luz": {"dia": {}},
    }
    (bad_dir / "manifest.json").write_text(json.dumps(manifest_data), encoding="utf-8")
    with pytest.raises(SetError, match="aberto"):
        load_set_manifest(bad_dir)
