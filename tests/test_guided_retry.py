from fastapi.testclient import TestClient

from shortpipeline import config, db
from shortpipeline.server import app


def test_new_direction_invalidates_project_and_preserves_render_cache(channel):
    job = db.create_job(channel, "Pauta", kind="animado", data={"script": {"title": "Roteiro"}, "video": "old"})
    job_id = job["id"]
    root = config.JOBS_DIR / job_id / "scene3d"
    (root / "cache").mkdir(parents=True)
    project = root / "project.json"
    cached = root / "cache" / "done.json"
    for path in (project, cached):
        path.write_text("{}")
    db.update_job(job_id, status="done", stages={"roteiro": {"status": "done"}, "render": {"status": "done"}})
    assert TestClient(app).post(f"/api/jobs/{job_id}/retry", json={"recipe": "direction"}).status_code == 200
    after = db.get_job(job_id)
    assert after["data"]["script"]["title"] == "Roteiro"
    assert after["data"]["video"] is None
    assert after["stages"]["roteiro"]["status"] == "done"
    assert after["stages"]["render"]["status"] == "pending"
    assert cached.is_file() and not project.exists()


def test_swap_idea_clears_manual_topic(channel):
    job = db.create_job(channel, "Pauta antiga", data={"editorial_idea": {"topic": "Pauta antiga"}})
    db.update_job(job["id"], status="done")
    assert TestClient(app).post(f"/api/jobs/{job['id']}/retry", json={"recipe": "idea"}).status_code == 200
    after = db.get_job(job["id"])
    assert after["topic"] is None and after["data"]["editorial_idea"] is None
