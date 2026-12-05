"""Ordem das etapas e execução de um job."""

from __future__ import annotations


import asyncio
import time

from .. import approvals, config, db, failures, render_queue
from .core import Ctx, WaitingApproval
from .writing import stage_ideia, stage_roteiro
from .media import stage_capa, stage_imagens, stage_legendas, stage_narracao
from .assembly import stage_render, stage_revisao, stage_som, stage_upload
from .clips import stage_download, stage_recorte, stage_selecao, stage_transcricao
from .scene_review import finish_scene_edit, prepare_scene_edit
from .animated import stage_assets, stage_pesquisa, stage_preview, stage_qualidade, stage_storyboard

STAGE_FUNCS = {
    "ideia": stage_ideia,
    "roteiro": stage_roteiro,
    "narracao": stage_narracao,
    "imagens": stage_imagens,
    "capa": stage_capa,
    "legendas": stage_legendas,
    "render": stage_render,
    "revisao": stage_revisao,
    "upload": stage_upload,
    "som": stage_som,
    "download": stage_download,
    "transcricao": stage_transcricao,
    "selecao": stage_selecao,
    "recorte": stage_recorte,
    "pesquisa": stage_pesquisa,
    "storyboard": stage_storyboard,
    "assets": stage_assets,
    "preview": stage_preview,
    "qualidade": stage_qualidade,
}


async def run_job(job_id: str) -> None:
    cfg = config.load()
    job = db.get_job(job_id)
    c = Ctx(job, cfg)
    automatic = approvals.automatic_enabled(c.ch)
    c.job = db.update_job(job_id, status="running", error=None,
                          data={"manual_delivery": True} if automatic else {})
    review_after = (c.ch.get("review") or {}).get("after") or {}
    for stage in config.stages_for(c.kind):
        state = c.job["stages"][stage].get("status")
        if state == "done":
            continue
        if state == "review_pending":
            db.update_job(job_id, stage=stage, status="waiting_approval")
            return
        c.stage = stage
        c.job = db.update_job(job_id, stage=stage,
                              stages={stage: {"status": "running", "started": time.time(), "error": None,
                                              "detail": None}})
        try:
            if stage == "preview" and c.data.get("qa_edit"):
                await prepare_scene_edit(c)
            if stage == "qualidade" and c.data.get("qa_edit"):
                finish_scene_edit(c)
            elif (stage == "render" and c.kind == "animado" and (c.ch.get("animated") or {}).get("engine") == "cena3d"
                  and (c.data.get("approved_render") or automatic or not c.ch["review"].get("approve_before_render", True))):
                await render_queue.run_final_3d(c, STAGE_FUNCS[stage])
            else:
                await STAGE_FUNCS[stage](c)
        except WaitingApproval:
            db.update_job(job_id, status="waiting_approval", stages={stage: {"status": "waiting"}})
            c.log("Aguardando sua aprovação no painel")
            return
        except asyncio.CancelledError:
            latest = db.get_job(job_id)
            if latest and latest["status"] == "running":
                db.update_job(job_id, status="canceled", stages={stage: {"status": "canceled", "ended": time.time()}})
                c.log("Cancelado", "warn")
            raise
        except Exception as e:
            status, msg = failures.record(job_id, stage, e)
            if status == "interrupted":
                return
            from .. import notify
            try:
                await notify.notify_event(c.cfg, "error", db.get_job(job_id), {"error": msg})
            except Exception as ne:
                c.log(f"Aviso de falha não enviado: {ne}", "warn")
            return
        quality_reason = None
        if c.kind == "animado" and stage == "qualidade":
            qa = c.data.get("qa") or {}
            minimum = (approvals.automatic_minimum(c.ch) if automatic
                       else int((c.ch.get("animated") or {}).get("min_score") or 7))
            score = qa.get("score")
            if not qa.get("visual_reviewed") or score is None:
                quality_reason = "Prévia sem avaliação visual automática. Revise a qualidade no painel."
            elif type(score) not in (int, float) or not minimum <= score <= 10:
                quality_reason = f"Qualidade {score}/10 abaixo do mínimo {minimum}/10. Revise a prévia no painel."
        if quality_reason or (not automatic and not c.data.get("qa_edit") and stage in config.REVIEW_AFTER_STAGES and review_after.get(stage)):
            db.update_job(job_id, status="waiting_approval",
                          stages={stage: {"status": "review_pending", "ended": time.time(),
                                          **({"detail": quality_reason} if quality_reason else {})}})
            c.log(quality_reason or f"{config.STAGE_LABELS[stage]} concluído. Aguardando revisão antes de continuar.")
            return
        c.job = db.update_job(job_id, stages={stage: {"status": "done", "ended": time.time()}})
    db.update_job(job_id, status="done", stage=None)
    c.log("Pipeline concluído")
