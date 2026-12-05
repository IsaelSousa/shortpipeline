"""Short animado renderizado pelo motor Cena 3D (canal com animated.engine = "cena3d").

A IA dirige o roteiro para um JSON Cena 3D (sets, elenco, blocking, ações, objetos e câmeras),
validado pelo schema do motor. A narração define a duração exata de cada cena e dirige o lip-sync
dos personagens falantes; o Blender Eevee renderiza cada cena com cache, e o vídeo passa pelas
etapas normais de som, legenda, capa e montagem final.
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import replace
from pathlib import Path

from .. import config, db, render
from ..providers import ProviderError, llm
from ..scene3d import ProjectSpec, Scene3DError, load_project_spec, render_project
from ..scene3d.director import (
    _format_avoid_rule,
    direct_scene3d,
    format_sets_catalog,
    format_valid_options,
)
from ..scene3d.director import enforce_director_rules
from ..scene3d.prompts import QA_PROMPT, REPAIR_PROMPT
from ..scene3d.schema import load_project_data
from ..scene3d.sets import discover_sets
from . import animated_e25d as e25_pipe
from .core import Ctx
from .media import cover_seconds, default_cover_text

LLM_TIMEOUT = 900


def enabled(c: Ctx) -> bool:
    return (c.ch.get("animated") or {}).get("engine") == "cena3d"


def _dir(c: Ctx) -> Path:
    d = c.dir / "scene3d"
    d.mkdir(exist_ok=True)
    return d


def _project_file(c: Ctx) -> Path:
    return _dir(c) / "project.json"


def _timings(c: Ctx) -> list[list[dict]]:
    path = c.dir / "timings.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def _load_spec_with_audio(c: Ctx) -> ProjectSpec:
    spec = load_project_spec(_project_file(c))
    timings = _timings(c)
    scenes_with_audio = []
    for i, sc in enumerate(spec.cenas):
        audio_file = c.dir / "audio" / f"{i:02d}.mp3"
        words = tuple(timings[i]) if i < len(timings) and isinstance(timings[i], list) else sc.word_timings
        scenes_with_audio.append(
            replace(
                sc,
                audio=audio_file if audio_file.is_file() else sc.audio,
                word_timings=words,
            )
        )
    return replace(spec, cenas=tuple(scenes_with_audio))


def _extract_sets_from_project_file(path: Path) -> list[str]:
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    found: list[str] = []
    for sc in raw.get("cenas") or []:
        if isinstance(sc, dict) and sc.get("set"):
            found.append(str(sc["set"]).strip())
    return list(dict.fromkeys(s for s in found if s))


def recently_used_sets(
    channel: str,
    *,
    last_n: int = 2,
    exclude_job_id: str | None = None,
    jobs_dir: Path | None = None,
    sets_root: Path | None = None,
) -> list[str]:
    """Retorna os sets usados nos últimos `last_n` jobs Cena 3D do canal, preservando >=1 set livre."""
    if last_n <= 0 or not channel:
        return []
    all_sets = discover_sets(sets_root)
    if len(all_sets) <= 1:
        return []

    base_jobs = jobs_dir or config.JOBS_DIR
    avoided: list[str] = []
    seen_jobs = 0
    for job in db.list_jobs(channel, limit=50):
        jid = str(job.get("id") or "")
        if exclude_job_id and jid == exclude_job_id:
            continue
        if job.get("status") == "cancelled":
            continue
        s3d = (job.get("data") or {}).get("scene3d")
        job_sets: list[str] = []
        if isinstance(s3d, dict):
            raw_sets = s3d.get("sets")
            if isinstance(raw_sets, list):
                job_sets = [str(x).strip() for x in raw_sets if str(x).strip()]
            elif s3d.get("file"):
                job_sets = _extract_sets_from_project_file(Path(str(s3d["file"])))
        if not job_sets and jid:
            job_sets = _extract_sets_from_project_file(base_jobs / jid / "scene3d" / "project.json")
        if not job_sets:
            continue
        seen_jobs += 1
        for s in job_sets:
            if s in all_sets and s not in avoided:
                avoided.append(s)
        if seen_jobs >= last_n:
            break

    max_avoid = max(0, len(all_sets) - 1)
    return avoided[:max_avoid]


async def stage_storyboard(c: Ctx) -> None:
    proj_path = _project_file(c)
    durations = c.data["durations"]
    if proj_path.is_file():
        try:
            existing = load_project_spec(proj_path)
            if len(existing.cenas) == len(durations):
                sets_existing = list(dict.fromkeys(sc.set_name for sc in existing.cenas))
                c.save(scene3d={"file": str(proj_path), "scenes": len(existing.cenas), "sets": sets_existing, "saved_at": time.time()})
                c.log(f"Cena 3D reaproveitada ({len(existing.cenas)} cenas)")
                return
        except Scene3DError:
            pass

    avoid = recently_used_sets(c.channel_id, last_n=2, exclude_job_id=c.job.get("id"))
    if avoid:
        c.detail(f"dirigindo cenas 3D (rotação evita: {', '.join(avoid)})")
    else:
        c.detail("dirigindo cenas 3D")
    try:
        payload, spec = await direct_scene3d(
            lambda prompt: c.text("roteiro", prompt, timeout=LLM_TIMEOUT),
            c.data["script"],
            durations,
            repair_fn=lambda prompt: c.text("critica", prompt, timeout=LLM_TIMEOUT),
            timings=_timings(c),
            avoid_sets=avoid,
            channel_name=c.ch.get("name") or c.channel_id,
            niche=c.ch.get("niche") or "",
            language=c.ch.get("language") or "português do Brasil",
            width=render.W,
            height=render.H,
            fps=render.FPS,
        )
    except (Scene3DError, ProviderError) as exc:
        raise ProviderError(f"Direção Cena 3D falhou: {exc}") from exc

    proj_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    sets_list = list(dict.fromkeys(sc.set_name for sc in spec.cenas))
    c.save(scene3d={"file": str(proj_path), "scenes": len(spec.cenas), "sets": sets_list, "saved_at": time.time()})
    sets_used = ", ".join(sets_list)
    chars_used = len({ch.id for sc in spec.cenas for ch in sc.personagens})
    c.log(f"Cena 3D: {len(spec.cenas)} cenas (sets: {sets_used}), {chars_used} personagem(ns)")


async def render_preview(c: Ctx) -> Path:
    t0 = time.time()
    folder = _dir(c) / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    silent = folder / "silent.mp4"
    spec = _load_spec_with_audio(c)
    c.detail("renderizando preview Cena 3D")
    await asyncio.to_thread(
        render_project,
        spec,
        silent,
        preview=True,
        cache_dir=_dir(c) / "cache",
    )
    shown = await e25_pipe._captioned(c, silent, folder / "captioned.mp4", (540, 960))
    out = c.dir / "preview.mp4"
    await e25_pipe._mux(c, shown, out, music=None)
    c.save(preview=str(out))
    c.log(f"Preview Cena 3D pronto em {time.time() - t0:.0f} s")
    return out


async def stage_preview(c: Ctx) -> None:
    await render_preview(c)


async def stage_qualidade(c: Ctx) -> None:
    opts = c.ch.get("animated") or {}
    report = {"score": None, "visual_reviewed": False, "ai": [], "fixed": []}
    preview = Path(c.data.get("preview") or c.dir / "preview.mp4")
    model = c.ch["models"]["critica"]
    if not opts.get("ai_review", True) or not preview.is_file() \
            or "codex" not in (model.get("provider"), model.get("fallback_provider")):
        c.log("Revisão por imagem desligada (precisa do codex como revisor)")
        c.save(qa=report)
        return

    sheet = _dir(c) / "review.jpg"
    try:
        order = await e25_pipe._sheet(c, preview, sheet)
    except ProviderError as exc:
        c.log(f"Quadros para revisão indisponíveis: {exc}", "warn")
        c.save(qa=report)
        return

    summary = "\n".join(
        f"Cena {i + 1}: {sc.get('narration', '')} | visual: {sc.get('visual', '')}"
        for i, sc in enumerate(c.data["script"]["scenes"])
    )
    try:
        out = llm.extract_json(
            await c.text("critica", QA_PROMPT.format(order=order, summary=summary), image=sheet)
        )
    except ProviderError as exc:
        c.log(f"Revisão de qualidade falhou, seguindo: {exc}", "warn")
        c.save(qa=report)
        return

    score = out.get("score")
    report["score"] = int(score) if type(score) in (int, float) and 0 <= score <= 10 else None
    report["visual_reviewed"] = True
    report["ai"] = [x for x in out.get("issues") or [] if isinstance(x, dict) and x.get("scene")][:3]
    c.log(
        f"Qualidade Cena 3D: nota {report['score']}/10"
        + (f" — {'; '.join(str(x.get('problem', '')) for x in report['ai'])}" if report["ai"] else "")
    )
    if report["score"] is not None and report["score"] < int(opts.get("min_score") or 7) and report["ai"]:
        proj_path = _project_file(c)
        raw_proj = proj_path.read_text(encoding="utf-8")
        issues_txt = "\n".join(
            f"- Cena {x.get('scene')}: {x.get('problem', '')} | Ajuste: {x.get('fix', '')}"
            for x in report["ai"]
        )
        try:
            avoid = recently_used_sets(c.channel_id, last_n=2, exclude_job_id=c.job.get("id"))
            fixed_raw = await c.text(
                "roteiro",
                REPAIR_PROMPT.format(
                    error=issues_txt,
                    sets_catalog=format_sets_catalog(),
                    avoid_rule=_format_avoid_rule(avoid),
                    valid_options=format_valid_options(),
                    json=raw_proj[:24000],
                ),
                timeout=LLM_TIMEOUT,
            )
            fixed_data = enforce_director_rules(
                llm.extract_json(fixed_raw),
                durations=list(c.data["durations"]),
                title=str(json.loads(raw_proj).get("titulo") or c.data["script"].get("title") or "Cena 3D"),
                width=render.W,
                height=render.H,
                fps=render.FPS,
                avoid_sets=avoid,
            )
            spec = load_project_data(fixed_data)
            proj_path.with_suffix(".prev.json").write_text(raw_proj, encoding="utf-8")
            proj_path.write_text(json.dumps(fixed_data, ensure_ascii=False, indent=2), encoding="utf-8")
            sets_list = list(dict.fromkeys(sc.set_name for sc in spec.cenas))
            c.save(scene3d={**(c.data.get("scene3d") or {}), "sets": sets_list, "scenes": len(spec.cenas)})
            report["fixed"] = sorted({int(x["scene"]) for x in report["ai"] if str(x.get("scene", "")).isdigit()})
            await render_preview(c)
        except (ProviderError, Scene3DError, ValueError) as exc:
            c.log(f"Ajuste da qualidade Cena 3D descartado: {str(exc)[:200]}", "warn")
    c.save(qa=report)


async def render_final(c: Ctx, log) -> None:
    t0 = time.time()
    folder = _dir(c) / "final"
    folder.mkdir(parents=True, exist_ok=True)
    silent = folder / "silent.mp4"
    spec = _load_spec_with_audio(c)
    await asyncio.to_thread(
        render_project,
        spec,
        silent,
        preview=False,
        cache_dir=_dir(c) / "cache",
    )
    log(f"Animação Cena 3D renderizada em {time.time() - t0:.0f} s")

    total = sum(c.data["durations"])
    cov = c.ch.get("cover") or {}
    cdir = c.dir / "cover"
    cdir.mkdir(exist_ok=True)
    bg = cdir / "frame.jpg"
    t = min(total - 0.1, c.data["durations"][0] * 0.6)
    await render.ffmpeg(["-ss", f"{t:.3f}", "-i", str(silent), "-frames:v", "1", "-q:v", "2", str(bg)], timeout=60)
    shown = await e25_pipe._captioned(c, silent, folder / "captioned.mp4", (render.W, render.H))
    music = render.pick_music(c.channel_id, c.data["script"].get("music"))
    log(f"Música: {music.name}" if music else "Sem música de fundo")
    script = c.data["script"]
    text = (
        (c.data.get("cover_text_override") or script.get("cover_text") or default_cover_text(script)).strip()
        if cov.get("text_enabled", True)
        else ""
    )
    png, jpg = cdir / "cover.png", cdir / "cover.jpg"
    await render.build_cover(bg, text, dict(cov), png, jpg, c.frame)
    c.save(cover={"image": str(png), "jpg": str(jpg), "bg": str(bg), "text": text})
    await e25_pipe._mux(c, shown, c.dir / "final.mp4", music=music, cover=png)
