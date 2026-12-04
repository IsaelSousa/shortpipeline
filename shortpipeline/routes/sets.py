"""Catálogo e pré-visualização interativa de sets do motor Cena 3D."""
from __future__ import annotations

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..scene3d.pipeline import render_set_preview
from ..scene3d.sets import SetError, SetManifest, discover_sets, load_set_manifest, resolve_set_dir

router = APIRouter(prefix="/api/sets")


class SetRenderRequest(BaseModel):
    camera: str | None = None
    luz: str | None = None
    variacao: str | None = None


def _serialize_manifest(set_dir: Path, m: SetManifest) -> dict:
    has_preview = (set_dir / "preview.jpg").is_file()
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
        "preview_url": f"/api/sets/{m.name}/preview" if has_preview else None,
    }


def _load_set_or_404(name: str) -> tuple[Path, SetManifest]:
    try:
        set_dir = resolve_set_dir(name)
        manifest = load_set_manifest(set_dir)
        return set_dir, manifest
    except SetError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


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
    if req.camera and req.camera not in manifest.cameras:
        raise HTTPException(status_code=422, detail=f"Câmera '{req.camera}' inválida para '{name}'.")
    if req.luz and req.luz not in manifest.presets_luz:
        raise HTTPException(status_code=422, detail=f"Luz '{req.luz}' inválida para '{name}'.")
    if req.variacao and req.variacao not in manifest.variacoes:
        raise HTTPException(status_code=422, detail=f"Variação '{req.variacao}' inválida para '{name}'.")

    def _run() -> bytes:
        with TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "preview.jpg"
            render_set_preview(
                name,
                out_path,
                camera=req.camera,
                luz=req.luz,
                variacao=req.variacao,
            )
            return out_path.read_bytes()

    try:
        jpeg_bytes = await asyncio.to_thread(_run)
    except SetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha ao renderizar set '{name}': {exc}") from exc

    return Response(content=jpeg_bytes, media_type="image/jpeg")
