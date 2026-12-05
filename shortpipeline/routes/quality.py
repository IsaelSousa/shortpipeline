"""Quadros e decisões por cena da revisão de qualidade."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse

from .. import config, db, render
from ..pipeline.scene_review import scene_ids
from ..providers import ProviderError
from ..worker import worker
from .common import _job_or_404

router = APIRouter()


def _duration(value) -> float | None:
    return float(value) if type(value) in (int, float) and math.isfinite(value) and value > 0 else None


def _project(job: dict) -> tuple[Path, list, list[str]]:
    if job["kind"] != "animado":
        raise HTTPException(404, "Revisão por cena disponível para Shorts animados")
    folder = config.JOBS_DIR / job["id"]
    data = job["data"]
    raw_durations = data.get("durations")
    durations = [_duration(value) for value in raw_durations] if isinstance(raw_durations, list) else []
    if not durations:
        scenes = (data.get("script") or {}).get("scenes") or []
        durations = [None] * len(scenes)
    channel = config.load()["channels"].get(job["channel"], {})
    engine = (channel.get("animated") or {}).get("engine")
    if not engine:
        engine = "cena3d" if data.get("scene3d") else "engine25d" if data.get("e25d") else "motion"
    return folder, durations, scene_ids(folder, engine, len(durations))


def _issues(report: dict, index: int, scene_id: str) -> list[dict]:
    return [{"problem": str(item.get("problem") or ""), "fix": str(item.get("fix") or ""), "source": label}
            for key, label in (("ai", "IA"), ("auto", "Checagem"))
            for item in (report.get(key) if isinstance(report.get(key), list) else [])
            if isinstance(item, dict) and str(item.get("scene")) in (scene_id, str(index + 1))]


def _editable(job: dict) -> bool:
    return (job["status"] == "waiting_approval" and job["stage"] in ("qualidade", "render")
            and job["id"] not in worker.running)


@router.get("/api/jobs/{job_id}/quality")
def quality_review(job_id: str):
    job = _job_or_404(job_id)
    folder, durations, ids = _project(job)
    data = job["data"]
    qa = data.get("qa") or {}
    review = data.get("qa_review") or {}
    preview = folder / "preview.mp4"
    has_preview = preview.is_file()
    version = preview.stat().st_mtime_ns if has_preview else None
    fixed = {str(value) for value in qa.get("fixed") or []}
    scenes = []
    time_known = has_preview
    for index, (duration, scene_id) in enumerate(zip(durations, ids)):
        time_known = time_known and duration is not None
        state = review.get(str(index + 1)) or {}
        issues = _issues(qa, index, scene_id)
        scenes.append({"index": index, "id": scene_id, "issues": issues,
                       "fixed": scene_id in fixed or str(index + 1) in fixed,
                       "state": state.get("state"), "instruction": state.get("instruction"),
                       "frames": [f"/api/jobs/{job_id}/quality/scenes/{index}/frame/{sample}?v={version}"
                                  for sample in (0, 1)] if time_known else []})
    unmatched = [{"scene": item.get("scene"), "problem": item.get("problem"), "fix": item.get("fix")}
                 for item in (qa.get("ai") or []) if isinstance(item, dict)
                 and str(item.get("scene")) not in {*ids, *(str(i + 1) for i in range(len(ids)))}]
    return {"score": qa.get("score"), "previous_score": qa.get("previous_score"),
            "visual_reviewed": bool(qa.get("visual_reviewed")), "editable": _editable(job),
            "scenes": scenes, "unmatched": unmatched}


@router.get("/api/jobs/{job_id}/quality/scenes/{index}/frame/{sample}")
async def quality_frame(job_id: str, index: int, sample: int):
    job = _job_or_404(job_id)
    folder, durations, _ = _project(job)
    preview = folder / "preview.mp4"
    if not (0 <= index < len(durations) and sample in (0, 1) and preview.is_file()
            and all(durations[i] is not None for i in range(index + 1))):
        raise HTTPException(404, "Quadro indisponível")
    when = sum(durations[:index]) + durations[index] * (0.35, 0.8)[sample]
    key = hashlib.sha256(f"{preview.stat().st_mtime_ns}:{when:.3f}".encode()).hexdigest()[:16]
    cache = folder / "quality-frames"
    cache.mkdir(exist_ok=True)
    frame = cache / f"{key}.jpg"
    if not frame.is_file():
        with TemporaryDirectory(dir=cache) as tmp:
            temp_frame = Path(tmp) / "frame.jpg"
            try:
                await render.ffmpeg(["-ss", f"{when:.3f}", "-i", str(preview), "-an", "-frames:v", "1",
                                     "-vf", "scale=240:-2", "-q:v", "3", str(temp_frame)], timeout=30)
            except (ProviderError, TimeoutError) as exc:
                raise HTTPException(422, "Não foi possível extrair o quadro") from exc
            if not temp_frame.is_file():
                raise HTTPException(404, "Quadro indisponível")
            temp_frame.replace(frame)
    return FileResponse(frame, headers={"Cache-Control": "private, max-age=3600"})


@router.post("/api/jobs/{job_id}/quality/scenes/{index}")
async def update_quality_scene(job_id: str, index: int, body: dict = Body(...)):
    job = _job_or_404(job_id)
    _, durations, ids = _project(job)
    if not 0 <= index < len(durations):
        raise HTTPException(404, "Cena não encontrada")
    if not _editable(job):
        raise HTTPException(409, "Aguarde uma pausa de qualidade ou de pré-render")
    action = body.get("action")
    if action not in ("accept", "instruction", "redo"):
        raise HTTPException(400, "Ação inválida")
    review = dict(job["data"].get("qa_review") or {})
    state = dict(review.get(str(index + 1)) or {})
    fields = {}
    if action == "instruction":
        instruction = body.get("instruction")
        if not isinstance(instruction, str) or len(instruction.strip()) > 2000:
            raise HTTPException(400, "A instrução aceita até 2000 caracteres")
        state["instruction"] = instruction.strip()
    elif action == "accept":
        state["state"] = "accepted"
    else:
        suggestion = next((item["fix"] for item in _issues(job["data"].get("qa") or {}, index, ids[index])
                           if item["fix"]), "")
        state["state"] = "pending"
        stages = {stage: {"status": "pending", "started": None, "ended": None, "detail": None, "error": None}
                  for stage in ("preview", "qualidade", "render", "revisao", "upload")}
        fields.update(status="queued", stage="preview", stages=stages, error=None)
    review[str(index + 1)] = state
    data = {"qa_review": review}
    if action == "redo":
        data.update(qa_edit={"index": index, "instruction": state.get("instruction", suggestion)[:2000]},
                    approved=False, approved_render=False, explicit_upload=False, upload_mode_override="manual",
                    video=None, error_details=None)
    try:
        db.update_job(job_id, expected_revision=job["updated_at"], data=data, **fields)
    except db.JobChanged as exc:
        raise HTTPException(409, "O job mudou. Atualize a revisão.") from exc
    db.log(job_id, f"Cena {index + 1}: " + {"accept": "aceita", "instruction": "instrução salva", "redo": "refação solicitada"}[action],
           stage="qualidade")
    if action == "redo":
        worker.wake()
    return {"ok": True}
