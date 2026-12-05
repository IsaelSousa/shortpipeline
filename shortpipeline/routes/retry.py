"""Planos de refação com invalidação dos insumos que precisam mudar."""

import re

from fastapi import HTTPException

from .. import config, db

RECIPES = {"idea": "ideia", "script": "roteiro", "direction": "storyboard", "render": "render"}


def guided_retry(job: dict, recipe: str, requested_stage: str | None) -> str:
    order = config.stages_for(job["kind"])
    stage = RECIPES.get(recipe) if recipe != "stage" else requested_stage
    if not stage or stage not in order or stage == "upload":
        raise HTTPException(400, "Esta ação não se aplica ao job")
    if job["status"] in ("queued", "running"):
        raise HTTPException(409, "Aguarde ou cancele o processamento antes de refazer")

    folder = config.JOBS_DIR / job["id"]
    data = {"qa_edit": None, "approved": False, "review_notified": False, "upload_mode_override": "manual", "publish_at": None}
    topic = {}
    if stage == "ideia":
        topic["topic"] = None
        data.update(idea_options=[], editorial_idea=None, source=None, format=None, research=None)
    if stage in ("ideia", "pesquisa", "roteiro"):
        data.update(script=None, narration_scene=None, images=[], cover=None)
        for directory in ("images", "cover"):
            for path in (folder / directory).glob("*"):
                if path.is_file():
                    path.unlink()
    if stage in ("download", "transcricao", "selecao"):
        data.update(clip_candidates=[], approved_clip_candidates=None)
    if "storyboard" in order and order.index(stage) <= order.index("storyboard"):
        (folder / "scene3d" / "project.json").unlink(missing_ok=True)
        for scene in (folder / "e25d").glob("s*.json"):
            if re.fullmatch(r"s\d{2,}\.json", scene.name):
                scene.unlink()
        data.update(e25d=None, scene3d=None, storyboard=None, qa=None, qa_review=None, preview=None)
    if "render" in order and order.index(stage) <= order.index("render"):
        data["video"] = None
    if stage == "imagens":
        for path in (folder / "images").glob("*"):
            if path.is_file():
                path.unlink()
        data["images"] = []

    db.reset_from(job["id"], stage, data=data, **topic)
    return stage
