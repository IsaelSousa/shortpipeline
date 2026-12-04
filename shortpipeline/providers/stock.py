"""Banco de imagens e vídeos reais: Pexels, Pixabay (com API key) e Wikimedia Commons (sem key).

Pexels e Pixabay têm licença livre, sem atribuição obrigatória; da Wikimedia só entram arquivos
CC0, domínio público ou CC BY / BY-SA, e esses exigem crédito (`attribution`).
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path

import httpx

from . import ProviderError

USER_AGENT = "ShortPipeline/1.0 (automated video tool)"
MAX_BYTES = 80 * 1024 * 1024
PROVIDERS = ("pexels", "pixabay", "wikimedia")
LABELS = {"pexels": "Pexels", "pixabay": "Pixabay", "wikimedia": "Wikimedia Commons"}


def api_key(provider: str, providers_cfg: dict) -> str:
    env = {"pexels": "PEXELS_API_KEY", "pixabay": "PIXABAY_API_KEY"}.get(provider)
    if not env:
        return ""
    return ((providers_cfg.get(provider) or {}).get("api_key") or os.environ.get(env) or "").strip()


def available(provider: str, providers_cfg: dict) -> bool:
    return provider == "wikimedia" or bool(api_key(provider, providers_cfg))


def _portrait(aspect: str) -> bool:
    return aspect != "16:9"


def _fits(w: int, h: int, aspect: str) -> bool:
    return bool(w and h) and (h > w if _portrait(aspect) else w > h)


MIN_SIDE = 480


def _score(rank: int, item: dict, need: float) -> tuple:
    """Ordena candidatos já na orientação certa: duração suficiente (vídeo) e, depois, a relevância da busca."""
    long_enough = item["kind"] == "image" or item.get("duration", 0) >= need
    return (long_enough, -rank)


async def _pexels(client: httpx.AsyncClient, key: str, query: str, kind: str, aspect: str) -> list[dict]:
    orientation = "portrait" if _portrait(aspect) else "landscape"
    headers = {"Authorization": key}
    if kind == "video":
        r = await client.get("https://api.pexels.com/videos/search", headers=headers,
                             params={"query": query, "orientation": orientation, "per_page": 15})
        r.raise_for_status()
        out = []
        for v in r.json().get("videos") or []:
            files = [f for f in v.get("video_files") or [] if f.get("link") and f.get("file_type") == "video/mp4"
                     and (f.get("width") or 0) <= 2160 and (f.get("height") or 0) <= 3840]
            if not files:
                continue
            best = max(files, key=lambda f: min(f.get("width") or 0, f.get("height") or 0, 1080))
            out.append({"kind": "video", "url": best["link"], "width": best.get("width") or 0,
                        "height": best.get("height") or 0, "duration": float(v.get("duration") or 0),
                        "id": f"pexels-v{v.get('id')}", "source_url": v.get("url") or "",
                        "credit": f"{(v.get('user') or {}).get('name') or 'Pexels'} / Pexels", "attribution": False})
        return out
    r = await client.get("https://api.pexels.com/v1/search", headers=headers,
                         params={"query": query, "orientation": orientation, "per_page": 15})
    r.raise_for_status()
    return [{"kind": "image", "url": (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("original"),
             "width": p.get("width") or 0, "height": p.get("height") or 0, "id": f"pexels-p{p.get('id')}",
             "source_url": p.get("url") or "", "credit": f"{p.get('photographer') or 'Pexels'} / Pexels",
             "attribution": False}
            for p in r.json().get("photos") or [] if (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("original")]


async def _pixabay(client: httpx.AsyncClient, key: str, query: str, kind: str, aspect: str) -> list[dict]:
    if kind == "video":
        r = await client.get("https://pixabay.com/api/videos/",
                             params={"key": key, "q": query[:100], "per_page": 15, "safesearch": "true"})
        r.raise_for_status()
        out = []
        for v in r.json().get("hits") or []:
            files = [f for f in (v.get("videos") or {}).values() if isinstance(f, dict) and f.get("url")]
            if not files:
                continue
            best = max(files, key=lambda f: min(f.get("width") or 0, f.get("height") or 0, 1080))
            out.append({"kind": "video", "url": best["url"], "width": best.get("width") or 0,
                        "height": best.get("height") or 0, "duration": float(v.get("duration") or 0),
                        "id": f"pixabay-v{v.get('id')}", "source_url": v.get("pageURL") or "",
                        "credit": f"{v.get('user') or 'Pixabay'} / Pixabay", "attribution": False})
        return out
    r = await client.get("https://pixabay.com/api/", params={
        "key": key, "q": query[:100], "image_type": "photo", "per_page": 15, "safesearch": "true",
        "orientation": "vertical" if _portrait(aspect) else "horizontal"})
    r.raise_for_status()
    return [{"kind": "image", "url": p["largeImageURL"], "width": p.get("imageWidth") or 0,
             "height": p.get("imageHeight") or 0, "id": f"pixabay-p{p.get('id')}",
             "source_url": p.get("pageURL") or "", "credit": f"{p.get('user') or 'Pixabay'} / Pixabay",
             "attribution": False}
            for p in r.json().get("hits") or [] if p.get("largeImageURL")]


FREE_LICENSES = ("cc0", "public domain", "pd", "no restrictions")
ATTRIBUTION_LICENSES = ("cc by", "cc-by")


def _plain(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", value or ""))).strip()


async def _wikimedia(client: httpx.AsyncClient, _key: str, query: str, kind: str, aspect: str) -> list[dict]:
    if kind == "video":
        return []
    r = await client.get("https://commons.wikimedia.org/w/api.php", params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 15,
        "gsrsearch": f"{query} filetype:bitmap -newspaper -map -diagram -drawing -logo -illustration", "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600})
    r.raise_for_status()
    out = []
    pages = sorted(((r.json().get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 0))
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = _plain((meta.get("LicenseShortName") or {}).get("value", "")).lower()
        if info.get("mime") != "image/jpeg" or "nc" in lic.split("-") or "nd" in lic.split("-"):
            continue
        free = lic.startswith(FREE_LICENSES)
        if not free and not lic.startswith(ATTRIBUTION_LICENSES):
            continue
        artist = _plain((meta.get("Artist") or {}).get("value", "")) or "autor desconhecido"
        title = re.sub(r"^File:|\.\w+$", "", page.get("title") or "").strip()
        out.append({"kind": "image", "url": info.get("thumburl") or info.get("url"),
                    "width": info.get("thumbwidth") or info.get("width") or 0,
                    "height": info.get("thumbheight") or info.get("height") or 0,
                    "id": f"wikimedia-{page.get('pageid')}", "source_url": info.get("descriptionurl") or "",
                    "credit": f"{title} — {artist} ({lic.upper() if not free else 'domínio público'}), Wikimedia Commons"[:240],
                    "attribution": not free})
    return out


SEARCH = {"pexels": _pexels, "pixabay": _pixabay, "wikimedia": _wikimedia}


async def search(query: str, providers_cfg: dict, *, aspect: str = "9:16", need: float = 0,
                 prefer_video: bool = True, providers: list[str] | None = None,
                 exclude: set[str] | None = None) -> dict | None:
    """O melhor candidato para a busca: vídeo primeiro (se `prefer_video`), depois foto. None se não achar."""
    names = [p for p in (providers or PROVIDERS) if p in SEARCH and available(p, providers_cfg)]
    exclude = exclude or set()
    errors = []
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for kind in (("video", "image") if prefer_video else ("image",)):
            for name in names:
                try:
                    found = await SEARCH[name](client, api_key(name, providers_cfg), query, kind, aspect)
                except (httpx.HTTPError, ValueError) as e:
                    errors.append(f"{LABELS[name]}: {e}")
                    continue
                found = [f for f in found if f["id"] not in exclude and f.get("url")]
                # só aceita a orientação certa: um vídeo deitado cortado em 9:16 perde quase tudo
                found = [f for f in found if _fits(f["width"], f["height"], aspect)
                         and min(f["width"], f["height"]) >= MIN_SIDE]
                if found:
                    _, best = max(enumerate(found), key=lambda pair: _score(pair[0], pair[1], need))
                    return {**best, "provider": name}
    if errors:
        raise ProviderError("Banco de imagens indisponível: " + "; ".join(errors)[:400])
    return None


async def download(item: dict, dest_dir: Path) -> Path:
    """Baixa o arquivo do candidato (até MAX_BYTES). Devolve o caminho com a extensão certa."""
    suffix = ".mp4" if item["kind"] == "video" else (".png" if item["url"].lower().split("?")[0].endswith(".png") else ".jpg")
    dest = dest_dir / f"download{suffix}"
    size = 0
    async with httpx.AsyncClient(timeout=120, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        async with client.stream("GET", item["url"]) as r:
            if r.status_code != 200:
                raise ProviderError(f"Download do banco de imagens falhou (HTTP {r.status_code})")
            with dest.open("wb") as f:
                async for chunk in r.aiter_bytes(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ProviderError("Arquivo do banco de imagens grande demais")
                    f.write(chunk)
    if size < 1024:
        raise ProviderError("Arquivo do banco de imagens vazio")
    return dest
