"""Orquestração do motor Cena 3D: exportação, cache por cena, render paralelo e MP4."""
from __future__ import annotations

import asyncio
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from .cache import (
    compute_character_export_cache_key,
    compute_exported_character_digest,
    compute_scene_cache_key,
    is_character_cached,
    is_scene_cached,
)
from .character_export import export_character_sequence
from .lighting import merge_lighting_config
from .schema import ProjectSpec, SceneSpec, load_project_spec
from .sets import REPO_ROOT, SetError, load_set_manifest, resolve_set_dir, resolve_set_variation

DEFAULT_BLENDER = "/usr/bin/blender"
DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "scene3d_cache"
BUILD_SCRIPT = Path(__file__).with_name("build.py")


@dataclass(frozen=True)
class SceneRenderReport:
    scene_id: str
    set_name: str
    cache_key: str
    cache_hit: bool
    scene_dir: Path
    mp4_path: Path
    render_frames_dir: Path
    stats: dict[str, Any]


@dataclass(frozen=True)
class ProjectRenderReport:
    output_mp4: Path
    preview: bool
    width: int
    height: int
    fps: int
    total_wall_s: float
    scenes: tuple[SceneRenderReport, ...]


def resolve_blender_bin(blender_bin: str | Path | None = None) -> str:
    candidate = str(blender_bin) if blender_bin else os.environ.get("BLENDER_BIN", DEFAULT_BLENDER)
    if Path(candidate).is_file():
        return candidate
    found = shutil.which(candidate) or shutil.which("blender")
    if not found:
        raise RuntimeError(f"Blender não encontrado ({candidate}).")
    return found


def resolve_ffmpeg_bin() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg não encontrado no PATH.")
    return ffmpeg


def _encode_scene_mp4(frames_dir: Path, output_mp4: Path, *, fps: int, crf: int = 18) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(fps),
        "-i", str(frames_dir / "frame_%04d.png"),
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output_mp4),
    ]
    subprocess.run(cmd, check=True)


def _concat_mp4s(mp4_paths: list[Path], output_mp4: Path) -> None:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    if len(mp4_paths) == 1:
        shutil.copyfile(mp4_paths[0], output_mp4)
        return
    ffmpeg = resolve_ffmpeg_bin()
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        concat_file = Path(fh.name)
        for p in mp4_paths:
            escaped = str(p.resolve()).replace("'", "'\\''")
            fh.write(f"file '{escaped}'\n")
    try:
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy", "-movflags", "+faststart",
            str(output_mp4),
        ]
        subprocess.run(cmd, check=True)
    finally:
        concat_file.unlink(missing_ok=True)


def _build_blender_job(
    scene: SceneSpec,
    *,
    exported_dirs: dict[str, Path],
    render_frames_dir: Path,
    stats_path: Path,
    width: int,
    height: int,
    fps: int,
    frame_count: int,
    preview: bool,
) -> dict[str, Any]:
    paleta, props_opcionais = resolve_set_variation(scene.manifest, scene.variacao)
    scene_preset = merge_lighting_config(scene.manifest.presets_luz[scene.luz], scene.iluminacao)
    cameras_payload: list[dict[str, Any]] = []
    for cam in scene.cameras:
        cam_dict = asdict(cam)
        if cam.luz is not None or cam.iluminacao is not None:
            shot_base = (
                merge_lighting_config(scene.manifest.presets_luz[cam.luz], scene.iluminacao)
                if cam.luz is not None
                else scene_preset
            )
            cam_dict["shot_lighting"] = merge_lighting_config(shot_base, cam.iluminacao)
        else:
            cam_dict["shot_lighting"] = None
        cameras_payload.append(cam_dict)
    return {
        "mode": "render_scene",
        "scene_id": scene.id,
        "width": width,
        "height": height,
        "fps": fps,
        "frame_count": frame_count,
        "preview": preview,
        "render_frames_dir": str(render_frames_dir),
        "stats_path": str(stats_path),
        "set": {
            "name": scene.manifest.name,
            "builder_kind": scene.manifest.builder_kind,
            "builder_path": str(scene.manifest.builder_path),
            "paleta": paleta,
            "variacao": scene.variacao,
            "props_opcionais": list(props_opcionais),
            "limites_camera": {
                "x": list(scene.manifest.limites_camera.x),
                "y": list(scene.manifest.limites_camera.y),
                "z": list(scene.manifest.limites_camera.z),
                "lens": list(scene.manifest.limites_camera.lens),
            },
        },
        "preset_cfg": scene_preset,
        "cameras": cameras_payload,
        "personagens": [
            {
                "id": ch.id,
                "posicao": list(ch.posicao),
                "direcao": list(ch.direcao),
                "pose": ch.pose,
                "estatico": ch.estatico,
                "inicio": ch.inicio,
                "fim": ch.fim,
                "height": float(ch.style.get("height", 1.0)),
                "frames_dir": str(exported_dirs[ch.id]),
                "movimentos": [
                    {"inicio": m.inicio, "fim": m.fim, "destino": list(m.destino)}
                    for m in ch.movimentos
                ],
                "acoes": [
                    {"tempo": a.tempo, "acao": a.acao, "duracao": a.duracao}
                    for a in ch.acoes
                ],
            }
            for ch in scene.personagens
        ],
        "objetos": [
            {
                "id": obj.id,
                "tipo": obj.tipo,
                "modelo": obj.modelo,
                "arquivo": str(obj.arquivo) if obj.arquivo else None,
                "cor": obj.cor,
                "escala": obj.escala,
                "emissivo": obj.emissivo,
                "luz_ativa": obj.luz_ativa,
                "luz_cor": obj.luz_cor,
                "luz_energia": obj.luz_energia,
                "anexo": asdict(obj.anexo),
                "inicio": obj.inicio,
                "fim": obj.fim,
            }
            for obj in scene.objetos
        ],
    }


_CHAR_EXPORT_LOCK_GUARD = threading.Lock()
_CHAR_EXPORT_LOCKS: dict[Path, threading.Lock] = {}


def _char_export_lock(char_dir: Path) -> threading.Lock:
    with _CHAR_EXPORT_LOCK_GUARD:
        lock = _CHAR_EXPORT_LOCKS.get(char_dir)
        if lock is None:
            lock = threading.Lock()
            _CHAR_EXPORT_LOCKS[char_dir] = lock
        return lock


def _prepare_scene_characters(
    scene: SceneSpec,
    *,
    cache_root: Path,
    height: int,
    fps: int,
    preview: bool,
    use_cache: bool,
) -> tuple[dict[str, Path], dict[str, str], int, float, Path | None]:
    """Exporta ou reaproveita do cache as sequências 2.5D de cada personagem da cena."""
    t_export_0 = time.perf_counter()
    frame_count = max(1, int(math.ceil(scene.duracao * fps)))
    exported_dirs: dict[str, Path] = {}
    char_digests: dict[str, str] = {}

    if use_cache:
        chars_cache_root = cache_root / "_characters"
        chars_cache_root.mkdir(parents=True, exist_ok=True)
        for ch in scene.personagens:
            ckey = compute_character_export_cache_key(
                scene, ch, fps=fps, render_height=height, preview=preview
            )
            char_dir = chars_cache_root / f"{ch.id}__{ckey}"
            with _char_export_lock(char_dir):
                if is_character_cached(char_dir):
                    done = json.loads((char_dir / "char_done.json").read_text(encoding="utf-8"))
                    char_digests[ch.id] = str(done["digest"])
                    frame_count = int(done["frame_count"])
                else:
                    staging = chars_cache_root / f".tmp_{ch.id}__{ckey}_{uuid4().hex[:8]}"
                    try:
                        exp = export_character_sequence(
                            scene,
                            ch,
                            staging,
                            fps=fps,
                            render_height=height,
                            preview=preview,
                        )
                        digest = compute_exported_character_digest(staging)
                        (staging / "char_done.json").write_text(
                            json.dumps(
                                {
                                    "cache_key": ckey,
                                    "digest": digest,
                                    "frame_count": exp.frame_count,
                                    "ok": True,
                                }
                            ),
                            encoding="utf-8",
                        )
                        if char_dir.exists():
                            shutil.rmtree(char_dir)
                        staging.replace(char_dir)
                        char_digests[ch.id] = digest
                        frame_count = exp.frame_count
                    finally:
                        if staging.exists():
                            shutil.rmtree(staging, ignore_errors=True)
            exported_dirs[ch.id] = char_dir
        return exported_dirs, char_digests, frame_count, time.perf_counter() - t_export_0, None

    staging_root = cache_root / f".tmp_nocache_{scene.id}_{uuid4().hex[:8]}"
    staging_root.mkdir(parents=True, exist_ok=True)
    for ch in scene.personagens:
        exp = export_character_sequence(
            scene,
            ch,
            staging_root / ch.id,
            fps=fps,
            render_height=height,
            preview=preview,
        )
        exported_dirs[ch.id] = exp.frames_dir
        char_digests[ch.id] = compute_exported_character_digest(exp.frames_dir)
        frame_count = exp.frame_count
    return exported_dirs, char_digests, frame_count, time.perf_counter() - t_export_0, staging_root


def _render_single_scene(
    scene: SceneSpec,
    *,
    cache_root: Path,
    width: int,
    height: int,
    fps: int,
    preview: bool,
    use_cache: bool,
    blender_bin: str,
    gpu_sem: threading.Semaphore | None = None,
) -> SceneRenderReport:
    exported_dirs, char_digests, frame_count, export_s, nocache_chars_root = _prepare_scene_characters(
        scene,
        cache_root=cache_root,
        height=height,
        fps=fps,
        preview=preview,
        use_cache=use_cache,
    )
    key = compute_scene_cache_key(
        scene,
        width=width,
        height=height,
        fps=fps,
        preview=preview,
        character_digests=char_digests,
    )
    scene_dir = cache_root / f"{scene.id}__{key}"
    mp4_path = scene_dir / "scene.mp4"
    render_frames_dir = scene_dir / "render_frames"
    stats_path = scene_dir / "stats.json"
    done_path = scene_dir / "done.json"

    try:
        if use_cache and is_scene_cached(scene_dir):
            stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.is_file() else {}
            return SceneRenderReport(
                scene_id=scene.id,
                set_name=scene.set_name,
                cache_key=key,
                cache_hit=True,
                scene_dir=scene_dir,
                mp4_path=mp4_path,
                render_frames_dir=render_frames_dir,
                stats=stats,
            )

        scene_dir.mkdir(parents=True, exist_ok=True)
        if nocache_chars_root is not None:
            chars_root = scene_dir / "characters"
            if chars_root.exists():
                shutil.rmtree(chars_root)
            nocache_chars_root.replace(chars_root)
            nocache_chars_root = None
            exported_dirs = {ch.id: chars_root / ch.id for ch in scene.personagens}

        job = _build_blender_job(
            scene,
            exported_dirs=exported_dirs,
            render_frames_dir=render_frames_dir,
            stats_path=stats_path,
            width=width,
            height=height,
            fps=fps,
            frame_count=frame_count,
            preview=preview,
        )
        job_path = scene_dir / "job.json"
        job_path.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")

        cmd = [
            blender_bin,
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(BUILD_SCRIPT),
            "--",
            "--job",
            str(job_path),
        ]
        if gpu_sem is not None:
            with gpu_sem:
                subprocess.run(cmd, check=True)
        else:
            subprocess.run(cmd, check=True)

        _encode_scene_mp4(render_frames_dir, mp4_path, fps=fps, crf=21 if preview else 18)

        stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.is_file() else {}
        stats["export_25d_s"] = round(export_s, 3)
        stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
        done_path.write_text(json.dumps({"cache_key": key, "ok": True}), encoding="utf-8")

        return SceneRenderReport(
            scene_id=scene.id,
            set_name=scene.set_name,
            cache_key=key,
            cache_hit=False,
            scene_dir=scene_dir,
            mp4_path=mp4_path,
            render_frames_dir=render_frames_dir,
            stats=stats,
        )
    finally:
        if nocache_chars_root is not None and nocache_chars_root.exists():
            shutil.rmtree(nocache_chars_root, ignore_errors=True)


def render_project(
    project: str | Path | ProjectSpec,
    output_mp4: str | Path,
    *,
    preview: bool = False,
    use_cache: bool = True,
    cache_dir: str | Path | None = None,
    max_workers: int | None = None,
    blender_bin: str | Path | None = None,
) -> ProjectRenderReport:
    """Exporta personagens, renderiza cenas em paralelo no Blender e gera o MP4 final."""
    spec = project if isinstance(project, ProjectSpec) else load_project_spec(project)
    out_path = Path(output_mp4).resolve()

    if preview:
        width, height, fps = 540, 960, 15
    else:
        width, height, fps = spec.width, spec.height, spec.fps

    blender = resolve_blender_bin(blender_bin)
    cache_root = Path(cache_dir).resolve() if cache_dir else DEFAULT_CACHE_DIR
    cache_root.mkdir(parents=True, exist_ok=True)

    # Medido numa GPU só (16 samples): 1 Blender por vez na GPU rende mais que 2 (1.21 vs 1.33 s/quadro efetivos),
    # mantendo 2 workers para sobrepor exportação 2.5D (CPU) e encode MP4 (CPU) enquanto a GPU renderiza.
    workers = max_workers or min(len(spec.cenas), max(1, (os.cpu_count() or 2) // 2), 2)
    workers = max(1, workers)
    gpu_sem = threading.Semaphore(1)

    t0 = time.perf_counter()
    results_by_idx: dict[int, SceneRenderReport] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {
            pool.submit(
                _render_single_scene,
                scene,
                cache_root=cache_root,
                width=width,
                height=height,
                fps=fps,
                preview=preview,
                use_cache=use_cache,
                blender_bin=blender,
                gpu_sem=gpu_sem,
            ): idx
            for idx, scene in enumerate(spec.cenas)
        }
        for future in as_completed(future_map):
            idx = future_map[future]
            results_by_idx[idx] = future.result()

    ordered_reports = tuple(results_by_idx[i] for i in range(len(spec.cenas)))
    _concat_mp4s([r.mp4_path for r in ordered_reports], out_path)
    total_wall_s = time.perf_counter() - t0

    return ProjectRenderReport(
        output_mp4=out_path,
        preview=preview,
        width=width,
        height=height,
        fps=fps,
        total_wall_s=round(total_wall_s, 3),
        scenes=ordered_reports,
    )


def render_set_preview(
    set_ref: str | Path,
    output_path: str | Path | None = None,
    *,
    camera: str | None = None,
    luz: str | None = None,
    variacao: str | None = None,
    sets_root: Path | None = None,
    blender_bin: str | Path | None = None,
    width: int = 540,
    height: int = 960,
) -> Path:
    """Gera preview JPEG para um set usando câmera, luz e variação escolhidas."""
    set_dir = resolve_set_dir(set_ref, sets_root=sets_root)
    manifest = load_set_manifest(set_dir)
    cam_name = camera or "aberto"
    if cam_name not in manifest.cameras:
        raise SetError(f"Câmera '{cam_name}' não existe no set '{manifest.name}'.")
    luz_name = luz or manifest.luz_padrao
    if luz_name not in manifest.presets_luz:
        raise SetError(f"Preset de luz '{luz_name}' não existe no set '{manifest.name}'.")
    paleta, props_opcionais = resolve_set_variation(manifest, variacao)

    out = Path(output_path).resolve() if output_path else (set_dir / "preview.jpg")
    blender = resolve_blender_bin(blender_bin)
    cam = manifest.cameras[cam_name]

    job = {
        "mode": "set_preview",
        "width": width,
        "height": height,
        "output_path": str(out),
        "set": {
            "name": manifest.name,
            "builder_kind": manifest.builder_kind,
            "builder_path": str(manifest.builder_path),
            "paleta": paleta,
            "variacao": variacao,
            "props_opcionais": list(props_opcionais),
        },
        "preset_cfg": manifest.presets_luz[luz_name],
        "camera": {
            "posicao": list(cam.posicao),
            "alvo": list(cam.alvo),
            "lens": cam.lens,
        },
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        job_path = Path(fh.name)
        json.dump(job, fh, indent=2, ensure_ascii=False)

    try:
        subprocess.run(
            [
                blender,
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(BUILD_SCRIPT),
                "--",
                "--job",
                str(job_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    finally:
        job_path.unlink(missing_ok=True)
    return out
