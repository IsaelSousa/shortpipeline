"""Cache determinístico por cena baseado em hash do JSON + assets + código do motor."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .schema import SceneSpec

ENGINE_FILES = (
    Path(__file__).with_name("build.py"),
    Path(__file__).with_name("lighting.py"),
    Path(__file__).with_name("pipeline.py"),
    Path(__file__).with_name("props.py"),
    Path(__file__).with_name("schema.py"),
    Path(__file__).with_name("character_export.py"),
    Path(__file__).with_name("camera.py"),
    Path(__file__).resolve().parents[2] / "engine25d" / "character.py",
    Path(__file__).resolve().parents[2] / "engine25d" / "character_art.py",
    Path(__file__).resolve().parents[2] / "engine25d" / "character_fantasy.py",
)


def _hash_file(hasher: "hashlib._Hash", path: Path) -> None:
    hasher.update(path.name.encode("utf-8"))
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            hasher.update(chunk)


def _serialize_scene(scene: SceneSpec) -> dict[str, Any]:
    return {
        "id": scene.id,
        "set_name": scene.set_name,
        "luz": scene.luz,
        "iluminacao": scene.iluminacao,
        "variacao": scene.variacao,
        "duracao": scene.duracao,
        "word_timings": list(scene.word_timings),
        "cameras": [asdict(c) for c in scene.cameras],
        "personagens": [asdict(p) for p in scene.personagens],
        "objetos": [
            {
                **asdict(o),
                "arquivo": str(o.arquivo) if o.arquivo else None,
            }
            for o in scene.objetos
        ],
    }


def compute_scene_cache_key(
    scene: SceneSpec,
    *,
    width: int,
    height: int,
    fps: int,
    preview: bool,
) -> str:
    """Computa um hash SHA-256 curto combinando JSON da cena, perfil de render e assets."""
    h = hashlib.sha256()
    payload = {
        "profile": {"width": width, "height": height, "fps": fps, "preview": preview},
        "scene": _serialize_scene(scene),
    }
    h.update(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8"))

    manifest_path = scene.set_dir / "manifest.json"
    if manifest_path.is_file():
        _hash_file(h, manifest_path)
    if scene.manifest.builder_path.is_file():
        _hash_file(h, scene.manifest.builder_path)

    for obj in scene.objetos:
        if obj.arquivo is not None and obj.arquivo.is_file():
            _hash_file(h, obj.arquivo)
    if scene.audio is not None and scene.audio.is_file():
        _hash_file(h, scene.audio)

    for code_file in ENGINE_FILES:
        if code_file.is_file():
            _hash_file(h, code_file)

    return h.hexdigest()[:24]


def is_scene_cached(scene_dir: Path) -> bool:
    """Verifica se a cena já tem vídeo e estatísticas finalizados no cache."""
    return (scene_dir / "scene.mp4").is_file() and (scene_dir / "done.json").is_file()
