import asyncio
import json
import time

from fastapi.testclient import TestClient

from shortpipeline import config, db
from shortpipeline.render_queue import run_final_3d
from shortpipeline.server import app


def test_render_queue_eta_uses_only_final_render_stats(channel):
    stage = {key: {"status": "done"} for key in config.ANIMATED_STAGES[:config.ANIMATED_STAGES.index("render")]}
    running = db.create_job(channel, "Render atual", kind="animado", data={"scene3d": {"scenes": 2}, "durations": [1, 1]})
    queued = db.create_job(channel, "Render na fila", kind="animado", data={"scene3d": {"scenes": 1}, "durations": [1]})
    start = time.time()
    db.update_job(running["id"], stage="render", status="running",
                  stages={**stage, "render": {"status": "running", "started": start}})
    db.update_job(queued["id"], stages=stage)
    cache = config.JOBS_DIR / running["id"] / "scene3d" / "cache"
    for name, preview, seconds in (("a", False, 30), ("a-preview", True, 500)):
        path = cache / name / "stats.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"frame_count": 30, "total_render_s": seconds, "preview": preview, "scene_id": name}))
    payload = TestClient(app).get("/api/render-queue").json()
    active = next(job for job in payload["active"] if job["id"] == running["id"])
    waiting = next(job for job in payload["queue"] if job["id"] == queued["id"])
    assert 28 <= active["eta_seconds"] <= 30
    assert waiting["state"] == "waiting_gpu"
    assert 58 <= waiting["eta_seconds"] <= 60


def test_render_slot_reports_contention():
    class Context:
        def __init__(self):
            self.details = []

        def detail(self, message):
            self.details.append(message)

    async def run():
        release = asyncio.Event()
        entered = asyncio.Event()
        first, second = Context(), Context()

        async def render(context):
            if context is first:
                entered.set()
                await release.wait()

        one = asyncio.create_task(run_final_3d(first, render))
        await entered.wait()
        two = asyncio.create_task(run_final_3d(second, render))
        await asyncio.sleep(0)
        assert second.details == ["Aguardando GPU"]
        release.set()
        await asyncio.gather(one, two)
        assert second.details[-1] == "Renderizando Cena 3D"

    asyncio.run(run())
