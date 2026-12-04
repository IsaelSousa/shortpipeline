"""Catálogo, geração com IA (staging) e pré-visualização interativa de sets do motor Cena 3D."""
from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..scene3d.pipeline import render_set_preview
from ..scene3d.set_generator import (
    SetConflictError,
    approve_staging_set,
    ask_configured_llm,
    default_staging_dir,
    discard_staging_set,
    get_generation_job,
    list_generation_jobs,
    list_staging_sets,
    start_generation_job,
    validate_set_slug,
)
from ..scene3d.sets import SetError, SetManifest, discover_sets, load_set_manifest, resolve_set_dir

router = APIRouter(prefix="/api/sets")


class SetRenderRequest(BaseModel):
    camera: str | None = None
    luz: str | None = None
    variacao: str | None = None


class SetGenerateRequest(BaseModel):
    descricao: str
    nome: str | None = None


def _serialize_manifest(set_dir: Path, m: SetManifest, *, staging: bool = False) -> dict:
    has_preview = (set_dir / "preview.jpg").is_file()
    preview_prefix = f"/api/sets/staging/{m.name}/preview" if staging else f"/api/sets/{m.name}/preview"
    return {
        "name": m.name,
        "description": m.description,
        "tags": list(m.tags),
        "luz_padrao": m.luz_padrao,
        "presets_luz": sorted(m.presets_luz.keys()),
        "cameras": {
            k: {"posicao": list(v.posicao), "alvo": list(v.alvo), "lens": v.lens}
            for k, v in m.cameras.items()
        },
        "marcas": {
            k: {"posicao": list(v.posicao), "direcao": list(v.direcao), "descricao": v.descricao}
            for k, v in m.marcas.items()
        },
        "variacoes": dict(m.variacoes),
        "paleta": dict(m.paleta),
        "has_preview": has_preview,
        "preview_url": preview_prefix if has_preview else None,
        "staging": staging,
    }


def _load_set_or_404(name: str, *, sets_root: Path | None = None) -> tuple[Path, SetManifest]:
    try:
        set_dir = resolve_set_dir(name, sets_root=sets_root)
        manifest = load_set_manifest(set_dir)
        return set_dir, manifest
    except SetError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


async def _ask_llm_route(prompt: str) -> str:
    return await ask_configured_llm(prompt)


def _render_preview_route(*args, **kwargs) -> Path:
    return render_set_preview(*args, **kwargs)


def _validate_render_params(manifest: SetManifest, req: SetRenderRequest, name: str) -> None:
    if req.camera and req.camera not in manifest.cameras:
        raise HTTPException(status_code=422, detail=f"Câmera '{req.camera}' inválida para '{name}'.")
    if req.luz and req.luz not in manifest.presets_luz:
        raise HTTPException(status_code=422, detail=f"Luz '{req.luz}' inválida para '{name}'.")
    if req.variacao and req.variacao not in manifest.variacoes:
        raise HTTPException(status_code=422, detail=f"Variação '{req.variacao}' inválida para '{name}'.")


async def _render_still_bytes(
    name: str,
    req: SetRenderRequest,
    *,
    sets_root: Path | None = None,
) -> bytes:
    def _run() -> bytes:
        with TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "preview.jpg"
            kwargs: dict = {
                "camera": req.camera,
                "luz": req.luz,
                "variacao": req.variacao,
            }
            if sets_root is not None:
                kwargs["sets_root"] = sets_root
            _render_preview_route(name, out_path, **kwargs)
            return out_path.read_bytes()

    try:
        return await asyncio.to_thread(_run)
    except SetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()[-800:]
        raise HTTPException(status_code=500, detail=f"Falha ao renderizar set '{name}': {detail}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha ao renderizar set '{name}': {exc}") from exc


@router.get("")
def list_sets():
    items = []
    for name in discover_sets():
        try:
            set_dir = resolve_set_dir(name)
            manifest = load_set_manifest(set_dir)
            items.append(_serialize_manifest(set_dir, manifest))
        except SetError:
            continue
    return {"sets": items}


# ------------------------------------------------------------------ geração e staging

@router.post("/generate")
def generate_set(req: SetGenerateRequest):
    try:
        job = start_generation_job(
            req.descricao,
            nome=req.nome,
            ask_fn=_ask_llm_route,
            render_fn=_render_preview_route,
            serialize_fn=lambda d, m: _serialize_manifest(d, m, staging=True),
        )
    except SetConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return job


@router.get("/generate")
def list_set_generation_jobs():
    return {"jobs": list_generation_jobs()}


@router.get("/generate/{job_id}")
def get_set_generation_status(job_id: str):
    job = get_generation_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' não encontrado.")
    return job


@router.get("/staging")
def list_staging():
    items = [
        _serialize_manifest(sdir, manifest, staging=True)
        for sdir, manifest in list_staging_sets()
    ]
    return {"sets": items}


@router.get("/staging/{name}/preview")
def get_staging_preview(name: str):
    try:
        slug = validate_set_slug(name)
    except SetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    set_dir, _ = _load_set_or_404(slug, sets_root=default_staging_dir())
    preview = set_dir / "preview.jpg"
    if not preview.is_file():
        raise HTTPException(status_code=404, detail=f"Preview não encontrado para rascunho '{slug}'.")
    return Response(content=preview.read_bytes(), media_type="image/jpeg")


@router.post("/staging/{name}/render")
async def render_staging_still(name: str, req: SetRenderRequest):
    try:
        slug = validate_set_slug(name)
    except SetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    stg_root = default_staging_dir()
    _, manifest = _load_set_or_404(slug, sets_root=stg_root)
    _validate_render_params(manifest, req, slug)
    jpeg_bytes = await _render_still_bytes(slug, req, sets_root=stg_root)
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@router.post("/staging/{name}/approve")
def approve_staging(name: str):
    try:
        dest_dir, manifest = approve_staging_set(name)
    except SetConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SetError as exc:
        detail = str(exc)
        status = 404 if "não encontrado" in detail else 422
        raise HTTPException(status_code=status, detail=detail) from exc
    return {"ok": True, "name": manifest.name, "set": _serialize_manifest(dest_dir, manifest)}


@router.delete("/staging/{name}")
def discard_staging(name: str):
    try:
        discard_staging_set(name)
    except SetError as exc:
        detail = str(exc)
        status = 404 if "não encontrado" in detail else 400
        raise HTTPException(status_code=status, detail=detail) from exc
    return {"ok": True, "name": name}


# ------------------------------------------------------------------ sets aprovados

@router.get("/{name}/preview")
def get_set_preview(name: str):
    set_dir, _ = _load_set_or_404(name)
    preview = set_dir / "preview.jpg"
    if not preview.is_file():
        raise HTTPException(status_code=404, detail=f"Preview padrão não encontrado para '{name}'.")
    return Response(content=preview.read_bytes(), media_type="image/jpeg")


@router.post("/{name}/render")
async def render_set_still(name: str, req: SetRenderRequest):
    _, manifest = _load_set_or_404(name)
    _validate_render_params(manifest, req, name)
    jpeg_bytes = await _render_still_bytes(name, req)
    return Response(content=jpeg_bytes, media_type="image/jpeg")
