"""Rotas da API sem subir o worker (TestClient sem `with` não roda o lifespan)."""

import pytest
from fastapi.testclient import TestClient

from shortpipeline import config, db
from shortpipeline.server import app


@pytest.fixture
def client(channel):
    return TestClient(app)


def test_index_and_static(client):
    html = client.get("/").text
    assert "/static/js/main.js" in html
    for src in [part.split('"')[0] for part in html.split('src="/static/')[1:]]:
        assert client.get(f"/static/{src}").status_code == 200, src


def test_meta_lists_stages(client):
    meta = client.get("/api/meta").json()
    assert meta["kind_stages"]["short"][0] == "ideia"
    assert "render" in meta["stage_labels"]


def test_config_roundtrip(client):
    cfg = client.get("/api/config").json()
    cfg["channels"][next(iter(cfg["channels"]))]["name"] = "Nome de teste"
    assert client.put("/api/config", json=cfg).status_code == 200
    assert "Nome de teste" in {c["name"] for c in client.get("/api/config").json()["channels"].values()}
    assert client.put("/api/config", json={"general": {}}).status_code == 400


def test_channel_create_and_delete(client, tmp_path, monkeypatch):
    from shortpipeline import config

    monkeypatch.setattr(config, "MUSIC_DIR", tmp_path / "music")  # não cria pasta dentro do repo
    res = client.post("/api/channels", json={"name": "Dicas de Jardinagem"})
    assert res.status_code == 200
    cid = res.json()["id"]
    assert client.get("/api/config").json()["channels"][cid]["name"] == "Dicas de Jardinagem"
    assert client.post("/api/channels", json={"name": "Dicas de Jardinagem"}).status_code == 409
    assert client.delete(f"/api/channels/{cid}").status_code == 200
    assert cid not in client.get("/api/config").json()["channels"]


def test_job_lifecycle(client, channel):
    res = client.post("/api/jobs", json={"channel": channel, "topic": "um teste", "count": 1})
    assert res.status_code == 200, res.text
    (job_id,) = res.json()["created"]
    job = {"id": job_id}
    assert db.get_job(job_id)["status"] == "queued"
    assert client.get(f"/api/jobs/{job_id}").status_code == 200
    assert client.post("/api/jobs", json={"channel": "nao-existe"}).status_code == 400
    assert client.post(f"/api/jobs/{job['id']}/cancel").status_code == 200
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404
    assert db.get_job(job["id"]) is None


def test_job_file_rejects_path_traversal(client, channel):
    job = db.create_job(channel, topic="arquivos")
    res = client.get(f"/api/jobs/{job['id']}/file/..%2F..%2Fconfig.json")
    assert res.status_code in (400, 403, 404)

def test_job_download_uses_video_title(client, channel):
    from urllib.parse import unquote

    job = db.create_job(channel, topic="Pauta")
    job_dir = config.JOBS_DIR / job["id"]
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "final.mp4").write_bytes(b"video")
    title = "O mistério da névoa de Plutão — e por que ficou visível nas fotos da New Horizons?"
    db.update_job(job["id"], data={"script": {"title": title}})
    url = f"/api/jobs/{job['id']}/file/final.mp4"

    response = client.get(url + "?download=1")

    assert response.status_code == 200
    disposition = unquote(response.headers["content-disposition"])
    assert disposition.endswith(title.rstrip("?") + ".mp4")
    assert "content-disposition" not in client.get(url).headers


def test_retry_and_publish_after_render(client, channel):
    """Refazer a publicação (etapa depois do render) não pode quebrar ao mesclar `data`."""
    job = db.create_job(channel, "tema")
    db.update_job(job["id"], status="failed", stage="upload", error="RefreshError")
    assert client.post(f"/api/jobs/{job['id']}/retry", json={"from_stage": "upload"}).status_code == 200
    assert client.post(f"/api/jobs/{job['id']}/publish", json={}).status_code == 409
    db.update_job(job["id"], status="failed", stage="upload", stages={"revisao": {"status": "done"}})
    assert client.post(f"/api/jobs/{job['id']}/publish", json={}).status_code == 200
    after = db.get_job(job["id"])
    assert after["status"] == "queued" and after["stages"]["upload"]["status"] == "pending"
    assert after["data"]["approved"] is True


def test_job_polling_only_returns_changed_rows_and_reports_removals(client, channel):
    job = db.create_job(channel, "Um exemplo")
    initial = client.get("/api/jobs", params={"channel": channel, "since": 0}).json()
    assert job["id"] in initial["ids"]
    assert job["id"] in {row["id"] for row in initial["jobs"]}
    unchanged = client.get("/api/jobs", params={"channel": channel, "since": initial["revision"]}).json()
    assert unchanged["jobs"] == []
    assert unchanged["ids"] == initial["ids"]
    updated = db.update_job(job["id"], status="running")
    response = client.get("/api/jobs", params={"channel": channel, "since": initial["revision"]}).json()
    assert [(row["id"], row["status"]) for row in response["jobs"]] == [(job["id"], "running")]
    db.log(job["id"], "Nova linha")
    detail = client.get(f"/api/jobs/{job['id']}", params={"revision": updated["updated_at"]}).json()
    assert "job" not in detail and detail["logs"][-1]["message"] == "Nova linha"
    db.delete_job(job["id"])
    removed = client.get("/api/jobs", params={"channel": channel, "since": response["revision"]}).json()
    assert job["id"] not in removed["ids"]
