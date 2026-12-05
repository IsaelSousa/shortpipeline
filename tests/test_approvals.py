from fastapi.testclient import TestClient

from shortpipeline import db
from shortpipeline.server import app


def test_inbox_and_batch(fresh_config):
    client = TestClient(app)
    cases = [
        ("ideia", "idea", {"idea_options": [{"topic": "Teste de pauta"}]}),
        ("qualidade", "stage", {}),
        ("render", "render", {}),
        ("revisao", "review", {"upload_mode_override": "auto"}),
    ]
    actions = []
    for index, (stage, action, data) in enumerate(cases):
        job = db.create_job(f"canal-teste-{index}", kind="animado", data=data)
        job = db.update_job(job["id"], status="waiting_approval", stage=stage,
                            stages={stage: {"status": "review_pending" if action == "stage" else "waiting"}})
        actions.append({"id": job["id"], "revision": job["updated_at"], "stage": stage, "action": action,
                        "index": 0, "topic": "Teste de pauta", "upload_mode": "auto"})
    pending = client.get("/api/approvals").json()
    assert {item["id"] for item in pending["items"]} >= {item["id"] for item in actions}
    result = client.post("/api/approvals/batch", json={"actions": [*actions, actions[0]]}).json()
    assert [item["ok"] for item in result["results"]] == [True, True, True, True, False]
    idea, quality, render, review = [db.get_job(item["id"]) for item in actions]
    assert idea["topic"] == "Teste de pauta"
    assert quality["stages"]["qualidade"]["status"] == "done"
    assert render["data"]["approved_render"] is True
    assert review["data"]["upload_mode_override"] == "manual"
    assert all(job["status"] == "queued" for job in (idea, quality, render, review))


def test_approvals_feed_reports_new_failures_without_replaying_history(channel):
    client = TestClient(app)
    old = db.create_job(channel, "Falha anterior")
    db.update_job(old["id"], stage="render", status="failed")
    baseline = client.get("/api/approvals").json()
    assert baseline["failures"] == []
    job = db.create_job(channel, "Falha recente")
    db.update_job(job["id"], stage="render", status="interrupted")
    update = client.get("/api/approvals", params={"errors_since": baseline["cursor"]}).json()
    assert job["id"] in {item["id"] for item in update["failures"]}
    assert old["id"] not in {item["id"] for item in update["failures"]}
