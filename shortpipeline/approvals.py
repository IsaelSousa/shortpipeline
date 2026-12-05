"""Transições de aprovação compartilhadas pelo painel e pelo worker."""

from . import config, db


class ApprovalError(ValueError):
    pass


def pending_action(job: dict) -> str | None:
    if job["status"] != "waiting_approval":
        return None
    stage = job["stage"]
    if stage in config.REVIEW_AFTER_STAGES and job["stages"].get(stage, {}).get("status") == "review_pending":
        return "stage"
    return {"ideia": "idea", "render": "render", "revisao": "review"}.get(stage)


def idea_selection(job: dict, index: int, topic: str) -> dict:
    options = job["data"].get("idea_options") or []
    if type(index) is not int or not 0 <= index < len(options):
        raise ApprovalError("Escolha uma pauta candidata")
    topic = str(topic or "").strip()
    if not topic or len(topic) > 900:
        raise ApprovalError("Escreva uma pauta de até 900 caracteres")
    idea = dict(options[index])
    source = idea.pop("source", None)
    if topic != idea["topic"]:
        idea, source = {"topic": topic}, None
    return {"topic": topic, "data": {"editorial_idea": idea, "idea_options": [], "source": source}}


def approve_pending(job: dict, action: str, body: dict, *, automatic: bool = False) -> None:
    stage = job["stage"]
    if pending_action(job) != action or action not in ("idea", "stage", "render", "review"):
        raise db.JobChanged(job["id"])
    if action == "stage":
        if body.get("stage") != stage:
            raise db.JobChanged(job["id"])
        fields = {"stages": {stage: {"status": "done"}}}
        message = "Revisão aprovada"
    elif action == "idea":
        fields = idea_selection(job, body.get("index"), body.get("topic"))
        message = f"Pauta aprovada: {fields['topic']}"
    elif action == "render":
        fields = {"data": {"approved_render": True}}
        message = "Render autorizado"
    else:
        fields = {"data": {"approved": True, "upload_mode_override": "manual", "publish_at": None}}
        message = "Vídeo aprovado para baixar"
    db.update_job(job["id"], expected_revision=job["updated_at"], status="queued", **fields)
    source = (fields.get("data") or {}).get("source")
    if source and source.get("link"):
        db.mark_source_used(job["channel"], source["link"])
    db.log(job["id"], f"{message} ({'modo automático' if automatic else 'painel'})", stage=stage)
