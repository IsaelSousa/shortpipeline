import asyncio

from fastapi.testclient import TestClient

from shortpipeline import approvals, config, db
from shortpipeline.pipeline import assembly, runner
from shortpipeline.server import app


def test_automatic_quality_only_accepts_reviewed_score(channel):
    ch = {"review": {"automatic": True, "automatic_min_score": 8}}
    job = db.create_job(channel, kind="animado")
    for qa in ({"score": 9}, {"score": 7, "visual_reviewed": True}):
        job = db.update_job(job["id"], stage="qualidade", status="waiting_approval", data={"qa": qa},
                            stages={"qualidade": {"status": "review_pending"}})
        assert not approvals.approve_automatically(job, ch)
    job = db.update_job(job["id"], data={"qa": {"score": 8, "visual_reviewed": True}})
    assert approvals.approve_automatically(job, ch)
    assert db.get_job(job["id"])["stages"]["qualidade"]["status"] == "done"


def test_automatic_selects_recommended_idea_and_authorizes_render(channel):
    ch = {"review": {"automatic": True}}
    job = db.create_job(channel, kind="animado", data={"idea_options": [{"topic": "Recomendada"}, {"topic": "Outra"}]})
    job = db.update_job(job["id"], stage="ideia", status="waiting_approval")
    assert approvals.approve_automatically(job, ch)
    assert db.get_job(job["id"])["topic"] == "Recomendada"
    job = db.update_job(job["id"], stage="render", status="waiting_approval")
    assert approvals.approve_automatically(job, ch)
    assert db.get_job(job["id"])["data"]["approved_render"] is True


def test_automatic_requires_final_review_and_never_uploads(channel, monkeypatch):
    cfg = config.load()
    ch = cfg["channels"][channel]
    ch["review"].update(automatic=True, require_approval=False)
    ch["upload"].update(mode="auto", publish_to_instagram=True)
    config.save(cfg)

    async def unexpected_upload(*args, **kwargs):
        raise AssertionError("Upload chegou ao provedor")

    monkeypatch.setattr(assembly.upload, "upload", unexpected_upload)
    job = db.create_job(channel, "Pauta de teste", data={"upload_mode_override": "draft"})
    job_id = job["id"]
    db.update_job(job_id, stages={s: {"status": "done"} for s in config.STAGES if s not in ("revisao", "upload")})
    asyncio.run(runner.run_job(job_id))
    waiting = db.get_job(job_id)
    assert (waiting["status"], waiting["stage"]) == ("waiting_approval", "revisao")
    assert not approvals.approve_automatically(waiting, ch)
    client = TestClient(app)
    assert client.post(f"/api/jobs/{job_id}/publish").status_code == 409
    assert client.post(f"/api/jobs/{job_id}/approve", json={"upload_mode": "auto"}).status_code == 200
    # O job conserva a entrega manual mesmo se a automação do canal for desligada.
    ch["review"]["automatic"] = False
    config.save(cfg)
    asyncio.run(runner.run_job(job_id))
    assert db.get_job(job_id)["data"]["publish"]["mode"] == "manual"
