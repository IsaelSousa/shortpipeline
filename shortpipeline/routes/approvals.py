"""Caixa de entrada de aprovações de todos os canais."""

from fastapi import APIRouter, Body, HTTPException

from .. import approvals, db
from ..worker import worker
from .common import _job_or_404

router = APIRouter()


@router.get("/api/approvals")
def inbox():
    items = []
    for job in db.jobs_with_status("waiting_approval"):
        data = job["data"]
        action = approvals.pending_action(job)
        items.append({
            "id": job["id"], "channel": job["channel"], "kind": job["kind"], "stage": job["stage"],
            "revision": job["updated_at"], "action": action,
            "title": (data.get("script") or {}).get("title") or job["topic"] or "Novo",
            "detail": job["stages"].get(job["stage"], {}).get("detail"),
            "ideas": data.get("idea_options") if action == "idea" else None,
            "video": "final.mp4" if action == "review" and data.get("video") else
                     "preview.mp4" if action in ("stage", "render") and data.get("preview") else None,
        })
    return {"items": items, "count": len(items)}


@router.post("/api/approvals/batch")
async def batch(body: dict = Body(...)):
    actions = body.get("actions")
    if not isinstance(actions, list) or not 1 <= len(actions) <= 100:
        raise HTTPException(400, "Selecione entre 1 e 100 aprovações")
    results = []
    for item in actions:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            results.append({"ok": False, "error": "Ação inválida"})
            continue
        job_id = item["id"]
        try:
            job = _job_or_404(job_id)
            if item.get("revision") != job["updated_at"]:
                raise db.JobChanged(job_id)
            approvals.approve_pending(job, item.get("action"), item)
        except (HTTPException, KeyError, db.JobChanged, approvals.ApprovalError) as exc:
            if isinstance(exc, HTTPException):
                error = exc.detail
            elif isinstance(exc, approvals.ApprovalError):
                error = str(exc)
            else:
                error = "O job mudou. Confira a etapa atual."
            results.append({"id": job_id, "ok": False, "error": error})
        else:
            results.append({"id": job_id, "ok": True})
    worker.wake()
    return {"results": results}
