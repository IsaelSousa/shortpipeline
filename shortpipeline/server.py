"""Painel web + API. Rode com: uv run shortpipeline  (abre em http://localhost:8765)."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, db, looks, plugins
from .providers import resolve_bin, ProviderError
from .routes import approvals, channels, characters, integrations, jobs, quality, sets, timeline
from .routes.common import PORT
from .worker import WorkerBusy, worker

os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
WEB_DIR = config.ROOT / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.load()
    task = asyncio.create_task(worker.loop())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        db.recover_interrupted()
        jobs_running = list(worker.running.values())
        for running in jobs_running:
            if not running.cancelling():
                running.cancel()
        await asyncio.gather(*jobs_running, return_exceptions=True)


app = FastAPI(title="ShortPipeline", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
for _r in (approvals.router, channels.router, characters.router, jobs.router, quality.router, sets.router, timeline.router, integrations.router, *plugins.routers()):
    app.include_router(_r)


@app.exception_handler(WorkerBusy)
async def worker_busy(_request, error):
    return JSONResponse(status_code=409, content={"detail": str(error)})


@app.get("/", response_class=HTMLResponse)
def index():
    return (WEB_DIR / "index.html").read_text()


@app.get("/api/plugins")
def list_plugins():
    return plugins.web_assets(WEB_DIR)


# ------------------------------------------------------------------ meta
@app.get("/api/meta")
def meta():
    cli = {}
    for name in ("claude", "codex", "agy", "ffmpeg", "ffprobe"):
        try:
            cli[name] = resolve_bin(name)
        except ProviderError:
            cli[name] = None
    return {
        "stages": config.STAGES,
        "kind_stages": config.KIND_STAGES,
        "kind_labels": config.KIND_LABELS,
        "animated_engines": config.ANIMATED_ENGINES,
        "stage_labels": config.STAGE_LABELS,
        "review_after_stages": config.REVIEW_AFTER_STAGES,
        "model_stages": config.MODEL_STAGES,
        "provider_labels": config.PROVIDER_LABELS,
        "model_suggestions": config.MODEL_SUGGESTIONS,
        "fonts": sorted({p.stem.split("-")[0] for p in config.FONTS_DIR.glob("*.ttf")}),
        "effects": ["none", "terror", "vibrante"],
        "looks": looks.catalog(),
        "cli": cli,
        "paused": worker.paused,
    }


def main():
    import logging

    import uvicorn

    # avisos dos módulos (logging.getLogger(__name__)) saem no terminal
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("shortpipeline").setLevel(logging.INFO)
    print(f"ShortPipeline em http://localhost:{PORT}")
    uvicorn.run(app, host=os.environ.get("SHORTPIPELINE_HOST", "127.0.0.1"), port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
