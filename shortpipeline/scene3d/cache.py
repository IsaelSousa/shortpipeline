"""Cache determinístico por cena baseado em hash do JSON + assets + código do motor."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .schema import CharacterSpec, SceneSpec

_SCENE3D_DIR = Path(__file__).resolve().parent
_ENGINE25D_DIR = Path(__file__).resolve().parents[2] / "engine25d"

RENDER_ENGINE_FILES = (
    _SCENE3D_DIR / "build.py",
    _SCENE3D_DIR / "lighting.py",
    _SCENE3D_DIR / "pipeline.py",
    _SCENE3D_DIR / "props.py",
    _SCENE3D_DIR / "schema.py",
    _SCENE3D_DIR / "camera.py",
    _SCENE3D_DIR / "sets.py",
)

CHARACTER_EXPORT_FILES = (
    _SCENE3D_DIR / "character_export.py",
    _SCENE3D_DIR / "camera.py",
    _SCENE3D_DIR / "schema.py",
    _SCENE3D_DIR / "sets.py",
    _ENGINE25D_DIR / "__init__.py",
    _ENGINE25D_DIR / "audio_analysis.py",
    _ENGINE25D_DIR / "character.py",
    _ENGINE25D_DIR / "character_art.py",
    _ENGINE25D_DIR / "character_fantasy.py",
    _ENGINE25D_DIR / "clips.py",
    _ENGINE25D_DIR / "composition.py",
    _ENGINE25D_DIR / "kinematics.py",
    _ENGINE25D_DIR / "library.py",
    _ENGINE25D_DIR / "lighting.py",
    _ENGINE25D_DIR / "render.py",
    _ENGINE25D_DIR / "rig.py",
    _ENGINE25D_DIR / "scene.py",
    _ENGINE25D_DIR / "sequence.py",
    _ENGINE25D_DIR / "surfaces.py",
)

ENGINE_FILES = tuple(dict.fromkeys((*RENDER_ENGINE_FILES, *CHARACTER_EXPORT_FILES)))


def _hash_file(hasher: "hashlib._Hash", path: Path) -> None:
    hasher.update(path.name.encode("utf-8"))
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            hasher.update(chunk)


def compute_character_export_cache_key(
    scene: SceneSpec,
    char_spec: CharacterSpec,
    *,
    fps: int,
    render_height: int,
    preview: bool,
) -> str:
    """Computa hash SHA-256 curto para a exportação 2.5D de um personagem específico."""
    h = hashlib.sha256()
    has_speech = any(a.acao == "falar" for a in char_spec.acoes)
    payload = {
        "profile": {"fps": fps, "render_height": render_height, "preview": preview},
        "duracao": scene.duracao,
        "limites_camera": asdict(scene.manifest.limites_camera),
        "marcas": {name: asdict(m) for name, m in sorted(scene.manifest.marcas.items())},
        "cameras": [
            {
                "inicio": c.inicio,
                "fim": c.fim,
                "preset": c.preset,
                "posicao": c.posicao,
                "alvo": c.alvo,
                "lens": c.lens,
                "movimento": c.movimento,
                "intensidade": c.intensidade,
                "angulo_graus": c.angulo_graus,
                "deslocamento": c.deslocamento,
                "alvo_personagem": c.alvo_personagem,
                "posicao_final": c.posicao_final,
                "alvo_final": c.alvo_final,
            }
            for c in scene.cameras
        ],
        "character": asdict(char_spec),
        "scene_characters": [
            {
                "id": p.id,
                "posicao": p.posicao,
                "direcao": p.direcao,
                "pose": p.pose,
                "estatico": p.estatico,
                "height": float(p.style.get("height", 1.0)),
                "movimentos": [asdict(m) for m in p.movimentos],
                "acoes": [{"tempo": a.tempo, "acao": a.acao, "duracao": a.duracao} for a in p.acoes],
            }
            for p in scene.personagens
        ],
        "objetos": [{"id": o.id, "anexo": asdict(o.anexo)} for o in scene.objetos],
        "word_timings": list(scene.word_timings) if has_speech else [],
    }
    h.update(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8"))

    if has_speech and scene.audio is not None and scene.audio.is_file():
        _hash_file(h, scene.audio)

    for code_file in CHARACTER_EXPORT_FILES:
        if code_file.is_file():
            _hash_file(h, code_file)

    return h.hexdigest()[:24]


def compute_exported_character_digest(char_dir: Path) -> str:
    """Computa digest SHA-256 do conteúdo exportado (meta, anchors e PNGs) de um personagem."""
    meta_path = char_dir / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"meta.json ausente em {char_dir}")
    h = hashlib.sha256()
    _hash_file(h, meta_path)
    for path in sorted(char_dir.glob("frame_*.json")):
        _hash_file(h, path)
    for path in sorted(char_dir.glob("frame_*.png")):
        _hash_file(h, path)
    return h.hexdigest()[:32]


def is_character_cached(char_dir: Path) -> bool:
    """Verifica se a sequência 2.5D do personagem está finalizada no cache."""
    done_path = char_dir / "char_done.json"
    if not (char_dir / "meta.json").is_file() or not done_path.is_file():
        return False
    try:
        done = json.loads(done_path.read_text(encoding="utf-8"))
        fc = int(done.get("frame_count", 0))
        return bool(done.get("ok")) and bool(done.get("digest")) and fc > 0 and (char_dir / "frame_0001.png").is_file()
    except (OSError, ValueError, TypeError):
        return False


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
    character_digests: dict[str, str] | None = None,
) -> str:
    """Computa um hash SHA-256 curto combinando JSON da cena, perfil de render e assets.

    Quando ``character_digests`` é informado, a chave de render depende dos digests dos
    artefatos 2.5D exportados (em vez do código-fonte de pose/personagem), permitindo
    reaproveitar renders Blender quando mudanças no engine25d não alteram a cena.
    """
    h = hashlib.sha256()
    payload: dict[str, Any] = {
        "profile": {"width": width, "height": height, "fps": fps, "preview": preview},
        "scene": _serialize_scene(scene),
    }
    if character_digests is not None:
        payload["character_digests"] = {k: character_digests[k] for k in sorted(character_digests)}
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

    code_files = RENDER_ENGINE_FILES if character_digests is not None else ENGINE_FILES
    for code_file in code_files:
        if code_file.is_file():
            _hash_file(h, code_file)

    return h.hexdigest()[:24]


def is_scene_cached(scene_dir: Path) -> bool:
    """Verifica se a cena já tem vídeo e estatísticas finalizados no cache."""
    return (scene_dir / "scene.mp4").is_file() and (scene_dir / "done.json").is_file()
