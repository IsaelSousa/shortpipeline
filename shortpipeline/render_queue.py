"""Coordenação do render final 3D e estimativas a partir das cenas gravadas."""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from pathlib import Path
from statistics import median

from . import config, db

_gpu_slot = None
_gpu_loop = None
_WAITING_GPU = re.compile(r"aguardando.*(?:gpu|trava|lock)|waiting.*(?:gpu|lock)", re.I)


async def run_final_3d(c, render_stage) -> None:
    global _gpu_slot, _gpu_loop
    loop = asyncio.get_running_loop()
    if _gpu_loop is not loop:
        _gpu_slot, _gpu_loop = asyncio.Lock(), loop
    if _gpu_slot.locked():
        c.detail("Aguardando GPU")
    async with _gpu_slot:
        c.detail("Renderizando Cena 3D")
        # O Blender corre numa thread do motor. Mantenha a vaga até o processo
        # terminar, mesmo quando o usuário cancela a etapa que o iniciou.
        task = asyncio.create_task(render_stage(c))
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task, return_exceptions=True)
            raise


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _positive(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _samples(job: dict) -> list[dict]:
    folder = config.JOBS_DIR / job["id"] / "scene3d" / "cache"
    latest = {}
    for path in folder.glob("*/stats.json"):
        data = _json(path)
        frames, seconds = data.get("frame_count"), data.get("total_render_s")
        if data.get("preview") is not False or not _positive(frames) or not _positive(seconds):
            continue
        try:
            modified = path.stat().st_mtime
        except OSError:
            continue
        scene = str(data.get("scene_id") or path.parent.name.partition("__")[0])
        if modified <= latest.get(scene, {}).get("modified", 0):
            continue
        latest[scene] = {"frames": frames,
                         "cost": (seconds + (data.get("export_25d_s") if _positive(data.get("export_25d_s")) else 0)) / frames,
                         "modified": modified}
    return list(latest.values())


def _frames(job: dict) -> int | None:
    durations = job["data"].get("durations")
    if not durations or not isinstance(durations, list) or not all(map(_positive, durations)):
        return None
    project = _json(config.JOBS_DIR / job["id"] / "scene3d" / "project.json")
    fps = project.get("fps")
    fps = fps if _positive(fps) else 30
    return sum(math.ceil(duration * fps) for duration in durations)


def _job_engine(job: dict, cfg: dict) -> str | None:
    if job["kind"] != "animado":
        return None
    return "cena3d" if job["data"].get("scene3d") else (
        (cfg["channels"].get(job["channel"], {}).get("animated") or {}).get("engine"))


def snapshot() -> dict:
    cfg = config.load()
    jobs = db.jobs_with_status("queued", "running")
    ready = []
    for job in jobs:
        stages = job["stages"]
        render = stages.get("render")
        if not render:
            continue
        if job["status"] == "running" and job["stage"] == "render" and render.get("status") == "running":
            ready.append(job)
        elif job["status"] == "queued" and next((s for s, state in stages.items() if state["status"] != "done"), None) == "render":
            ready.append(job)

    active, queue = [], []
    samples = {job["id"]: _samples(job) for job in ready if _job_engine(job, cfg) == "cena3d"}
    if samples:
        history = db.list_jobs(kind="animado", limit=24)
        historical = [sample["cost"] for job in history if job["status"] == "done"
                      for sample in _samples(job)]
        observed = historical or [sample["cost"] for values in samples.values() for sample in values]
        fallback = median(observed) if observed else None
    else:
        fallback = None

    for job in ready:
        stage = job["stages"]["render"]
        state = "rendering" if job["status"] == "running" else "queued"
        if (stage.get("waiting_gpu") or (state == "rendering" and _WAITING_GPU.search(stage.get("detail") or ""))):
            state = "waiting_gpu"
        is_3d = _job_engine(job, cfg) == "cena3d"
        fields = {"id": job["id"], "title": (job["data"].get("script") or {}).get("title") or job["topic"] or "Novo",
                  "state": state, "engine": "cena3d" if is_3d else None, "eta_seconds": None}
        job_samples = samples.get(job["id"], [])
        costs = [sample["cost"] for sample in job_samples]
        cost = median(costs) if costs else fallback
        frames = _frames(job) if is_3d else None
        if frames and cost:
            started = stage.get("started") if state == "rendering" else None
            finished = [sample for sample in job_samples if started and sample["modified"] >= started]
            elapsed = max(0, time.time() - max([started, *(sample["modified"] for sample in finished)])) if started else 0
            unrendered = max(0, frames - sum(sample["frames"] for sample in finished))
            # A estimativa usa trabalho observado por quadro. Numa cena ainda em curso,
            # desconta tempo somente até o custo estimado dessa cena.
            scene_limit = max(job["data"]["durations"]) * (frames / sum(job["data"]["durations"])) * cost
            fields["eta_seconds"] = max(5, int(unrendered * cost - min(elapsed, scene_limit)))
        (active if state == "rendering" else queue).append(fields)

    gpu_jobs = [job for job in active if job["engine"] == "cena3d"]
    queue.sort(key=lambda job: job["state"] != "waiting_gpu")
    wait = sum(job["eta_seconds"] or 0 for job in gpu_jobs) if all(job["eta_seconds"] is not None for job in gpu_jobs) else None
    for job in queue:
        if job["engine"] != "cena3d":
            continue
        if gpu_jobs:
            job["state"] = "waiting_gpu"
        if wait is None or job["eta_seconds"] is None:
            job["eta_seconds"] = wait = None
        else:
            wait += job["eta_seconds"]
            job["eta_seconds"] = wait
    return {"active": active, "queue": queue}
