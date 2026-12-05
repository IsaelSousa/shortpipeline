from pathlib import Path

from fastapi.testclient import TestClient

from shortpipeline import config, db, render
from shortpipeline.pipeline.scene_review import _invalidate_scene
from shortpipeline.server import app


def test_scene_sheet_and_decisions(channel, monkeypatch):
    job = db.create_job(channel, kind="animado", data={"durations": [2, 3],
        "qa": {"score": 6, "ai": [{"scene": 2, "problem": "Corte", "fix": "Reenquadrar"}], "fixed": [1]}})
    job_id = job["id"]
    folder = config.JOBS_DIR / job_id
    folder.mkdir(parents=True)
    (folder / "preview.mp4").touch()
    db.update_job(job_id, status="waiting_approval", stage="qualidade",
                  stages={"qualidade": {"status": "review_pending"}})

    async def frame(args, **kwargs):
        assert args[:2] == ["-ss", "3.050"]
        Path(args[-1]).write_bytes(b"jpeg")

    monkeypatch.setattr(render, "ffmpeg", frame)
    client = TestClient(app)
    base = f"/api/jobs/{job_id}/quality"
    sheet = client.get(base).json()
    assert sheet["score"] == 6
    assert sheet["scenes"][0]["fixed"]
    assert sheet["scenes"][1]["issues"][0]["problem"] == "Corte"
    assert client.get(sheet["scenes"][1]["frames"][0]).content == b"jpeg"
    assert client.post(f"{base}/scenes/0", json={"action": "accept"}).status_code == 200
    assert client.post(f"{base}/scenes/1", json={"action": "instruction", "instruction": "Abrir plano"}).status_code == 200
    assert client.post(f"{base}/scenes/1", json={"action": "redo"}).status_code == 200
    updated = db.get_job(job_id)
    assert updated["status"] == "queued"
    assert updated["data"]["qa_edit"] == {"index": 1, "instruction": "Abrir plano"}
    assert updated["data"]["qa_review"]["1"]["state"] == "accepted"
    assert client.post(f"{base}/scenes/1", json={"action": "accept"}).status_code == 409


def test_cena3d_redo_invalidates_only_selected_scene_cache(tmp_path):
    done = [tmp_path / "scene3d" / "cache" / name / "done.json" for name in ("a__1", "b__2", "a__3")]
    for path in done:
        path.parent.mkdir(parents=True)
        path.touch()
    _invalidate_scene(tmp_path, "cena3d", 0, "a")
    assert [path.exists() for path in done] == [False, True, False]


def test_quality_handles_missing_preview_and_report(channel):
    job = db.create_job(channel, kind="animado", data={"script": {"scenes": [{}]}})
    payload = TestClient(app).get(f"/api/jobs/{job['id']}/quality").json()
    assert payload["score"] is None
    assert payload["scenes"][0]["frames"] == []
