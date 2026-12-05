import asyncio
import signal
import subprocess

from fastapi.testclient import TestClient

from shortpipeline import config, db, failures
from shortpipeline.pipeline import runner
from shortpipeline.server import app


def test_restart_recovers_and_resume_preserves_render_cache(channel):
    job = db.create_job(channel, kind="animado", data={"approved_render": True})
    job_id = job["id"]
    cache = config.JOBS_DIR / job_id / "scene3d" / "cache" / "scene_01" / "done.json"
    cache.parent.mkdir(parents=True)
    cache.write_text("{}")
    stages = {stage: {"status": "done"} for stage in config.ANIMATED_STAGES[:config.ANIMATED_STAGES.index("render")]}
    db.update_job(job_id, status="running", stage="render", stages={**stages, "render": {"status": "running"}})
    assert db.recover_interrupted() >= 1
    assert db.get_job(job_id)["status"] == "interrupted"
    client = TestClient(app)
    assert client.post(f"/api/jobs/{job_id}/resume").status_code == 200
    after = db.get_job(job_id)
    assert after["status"] == "queued"
    assert after["stages"]["render"]["status"] == "pending"
    assert after["data"]["approved_render"] is True
    assert after["stages"]["qualidade"]["status"] == "done"
    assert cache.is_file()
    assert client.post(f"/api/jobs/{job_id}/resume").status_code == 409


def test_sigterm_is_interrupted_and_generic_error_has_collapsible_trace(channel, monkeypatch):
    job = db.create_job(channel, kind="animado")
    job_id = job["id"]
    prior = config.ANIMATED_STAGES[:config.ANIMATED_STAGES.index("render")]
    db.update_job(job_id, stages={s: {"status": "done"} for s in prior})

    async def terminated(_):
        raise subprocess.CalledProcessError(-signal.SIGTERM, ["blender"])

    monkeypatch.setitem(runner.STAGE_FUNCS, "render", terminated)
    asyncio.run(runner.run_job(job_id))
    interrupted = db.get_job(job_id)
    assert interrupted["status"] == "interrupted"
    assert "SIGTERM" in interrupted["data"]["error_details"]
    assert "Traceback" not in interrupted["error"]
    assert failures.record(job_id, "render", RuntimeError("Falha de teste")) == ("failed", "Falha de teste")
    assert db.get_job(job_id)["data"]["error_details"]


def test_startup_recovers_legacy_sigterm_but_leaves_other_failures(channel):
    old_job = db.create_job(channel, kind="animado")
    failed_job = db.create_job(channel, kind="animado")
    db.update_job(old_job["id"], stage="render", status="failed", error="Blender died with <Signals.SIGTERM: 15>")
    db.update_job(failed_job["id"], stage="render", status="failed", error="Arquivo ausente")
    assert failures.recover() >= 1
    assert db.get_job(old_job["id"])["status"] == "interrupted"
    assert db.get_job(failed_job["id"])["status"] == "failed"
