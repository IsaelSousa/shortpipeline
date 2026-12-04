"""Ponte com o 2.5DEngine: o motor Python que desenha cenas 2.5D (planos com profundidade, luz, névoa,
paralaxe e personagens articulados) a partir de um JSON.

O motor vem embutido no projeto (pacote `engine25d/`, mesmo ambiente Python). `providers.engine25d.path` ou
ENGINE25D_PATH ainda apontam para uma cópia externa com o próprio `.venv`, se alguém quiser testar outra versão.
O `e25d_worker.py` roda num processo separado; o guia de formato que vai para a IA vem do README do motor usado.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

from ..providers import ProviderError, run
from .character_assets import resolve_rig

WORKER = Path(__file__).with_name("e25d_worker.py")
BUNDLED = Path(__file__).resolve().parents[2] / "engine25d"
W, H = 1080, 1920
# seções do README do motor que descrevem o formato da cena (o resto é editor, biblioteca e CLI)
GUIDE_SECTIONS = ("Cena e câmera", "Camadas", "Planos inclinados e luz", "Keyframes", "Configurar um personagem",
                  "Encadear ações e efeitos", "Grupos, pontos e restrições", "Clipes por papéis e eventos")
EXAMPLES = ("examples/caminhada.json", "examples/personagens.json")


def external(providers_cfg: dict) -> Path | None:
    raw = ((providers_cfg.get("engine25d") or {}).get("path") or os.environ.get("ENGINE25D_PATH") or "").strip()
    return Path(raw).expanduser() if raw else None


def root(providers_cfg: dict) -> Path | None:
    """Pasta com README.md e examples/ do motor em uso (a externa, se configurada, senão a embutida)."""
    base = external(providers_cfg)
    if base is not None:
        return base
    return BUNDLED if BUNDLED.is_dir() else None


def python(providers_cfg: dict) -> Path:
    base = external(providers_cfg)
    if base is None:
        if not (BUNDLED / "__init__.py").is_file():
            raise ProviderError("2.5DEngine embutido não encontrado (pasta engine25d/ do projeto)")
        return Path(sys.executable)
    for cand in (base / ".venv" / "bin" / "python", base / ".venv" / "Scripts" / "python.exe"):
        if cand.is_file():
            return cand
    raise ProviderError(f"2.5DEngine sem ambiente Python em {base}/.venv (rode python -m venv .venv e pip install -e .)")


def available(providers_cfg: dict) -> bool:
    try:
        python(providers_cfg)
        return True
    except ProviderError:
        return False


def guide(providers_cfg: dict) -> str:
    """Trechos do README e exemplos do motor, para a IA escrever o JSON no formato certo."""
    base = root(providers_cfg)
    text = (base / "README.md").read_text(encoding="utf-8") if base and (base / "README.md").is_file() else ""
    parts = []
    for title in GUIDE_SECTIONS:
        m = re.search(rf"^(#+) {re.escape(title)}\n(.*?)(?=^#{{1,3}} |\Z)", text, re.S | re.M)
        if m:
            parts.append(f"### {title}\n{m.group(2).strip()}")
    for rel in EXAMPLES:
        p = base / rel if base else None
        if p and p.is_file():
            compact = json.dumps(json.loads(p.read_text(encoding="utf-8")), ensure_ascii=False, separators=(",", ":"))
            parts.append(f"### Exemplo {rel}\n{compact}")
    return "\n\n".join(parts)


def clean(scene: dict, duration: float, fps: int) -> dict:
    """Força tamanho, duração e fps do vídeo e tira o que depende de arquivos (sons, imagens, assets externos):
    o som do short é mixado pelo pipeline."""
    scene = dict(scene)
    scene.update(width=W, height=H, fps=fps, duration=round(max(0.5, duration), 3))
    scene.pop("audio_analysis", None)
    events = []
    for ev in scene.get("events") or []:
        if not isinstance(ev, dict):
            continue
        ev = {k: v for k, v in ev.items() if k != "sound"}
        if "frame" in ev and "time" not in ev:
            ev["time"] = round(float(ev.pop("frame")) / 30, 3)
        t = ev.get("time")
        if isinstance(t, (int, float)) and not 0 <= t <= scene["duration"]:
            ev["time"] = round(min(max(0.0, t), scene["duration"] - 0.05), 3)
        if set(ev) - {"time", "label"}:
            events.append(ev)
    scene["events"] = events
    scene["layers"] = _catalog_layers(scene.get("layers"))
    _walk(scene["layers"])
    _fix_tracks(scene.get("camera"), scene["duration"])
    _fix_tracks(scene["layers"], scene["duration"])
    return scene


def _catalog_layers(layers):
    """Resolve os rigs cadastrados e descarta referências a arquivos vindas da geração."""
    result = []
    for layer in layers if isinstance(layers, list) else []:
        if not isinstance(layer, dict) or layer.get("type") in ("image", "asset"):
            continue
        layer = dict(layer)
        if layer.get("type") == "rig":
            source = resolve_rig(layer.pop("character_asset", None))
            if source is None:
                continue
            layer["src"] = str(source)
        if isinstance(layer.get("layers"), list):
            layer["layers"] = _catalog_layers(layer["layers"])
        result.append(layer)
    return result


MAX_SIDE = 4096


def _fit_shapes(layer: dict) -> None:
    """Camada de formas maior que o limite do motor: desenha menor e compensa com `scale` (mesmo tamanho na tela)."""
    try:
        w, h = float(layer.get("width") or 0), float(layer.get("height") or 0)
    except (TypeError, ValueError):
        return
    if w <= MAX_SIDE and h <= MAX_SIDE:
        if w and h:
            layer["width"], layer["height"] = max(1, round(w)), max(1, round(h))
        return
    k = MAX_SIDE / max(w, h)
    layer["width"], layer["height"] = max(1, min(MAX_SIDE, round(w * k))), max(1, min(MAX_SIDE, round(h * k)))
    for shape in layer.get("shapes") or []:
        if not isinstance(shape, dict):
            continue
        if isinstance(shape.get("box"), list):
            shape["box"] = [v * k if isinstance(v, (int, float)) else v for v in shape["box"]]
        if isinstance(shape.get("points"), list):
            shape["points"] = [[v * k if isinstance(v, (int, float)) else v for v in p] if isinstance(p, list) else p
                               for p in shape["points"]]
        if isinstance(shape.get("weight"), (int, float)):
            shape["weight"] = max(1, shape["weight"] * k)
    sc = layer.get("scale", 1)
    if isinstance(sc, (int, float)):
        layer["scale"] = sc / k
    elif isinstance(sc, list):
        layer["scale"] = [{**kf, "value": kf["value"] / k} if isinstance(kf, dict) and isinstance(kf.get("value"), (int, float))
                          else kf for kf in sc]


def _fix_boxes(layer: dict) -> None:
    """Caixa com lados trocados ([direita, topo, esquerda, base]) vira [esquerda, topo, direita, base]."""
    for shape in layer.get("shapes") or []:
        box = shape.get("box") if isinstance(shape, dict) else None
        if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
            l, t, r, b = box
            l, r = min(l, r), max(l, r)
            t, b = min(t, b), max(t, b)
            shape["box"] = [l, t, r + (r == l), b + (b == t)]


def _walk(layers: list, seen: set | None = None) -> None:
    """Ajustes mecânicos que o motor exige: formas até 4096 px e um `id` único em toda camada."""
    seen = set() if seen is None else seen
    for layer in layers:
        if isinstance(layer, dict):
            if not layer.get("id") or layer["id"] in seen:
                n = len(seen)
                while f"camada_{n}" in seen:
                    n += 1
                layer["id"] = f"camada_{n}"
            seen.add(layer["id"])
            if layer.get("type") == "shapes":
                _fit_shapes(layer)
                _fix_boxes(layer)
            if isinstance(layer.get("layers"), list):
                _walk(layer["layers"], seen)


def _is_track(v) -> bool:
    return isinstance(v, list) and v and all(isinstance(k, dict) and "time" in k and "value" in k for k in v)


def _fix_tracks(node, duration: float) -> None:
    """Keyframes fora da cena ou fora de ordem: corta no fim da cena e mantém os tempos crescentes."""
    if isinstance(node, dict):
        for key, v in list(node.items()):
            if _is_track(v):
                keys, last = [], -1.0
                for k in sorted((k for k in v if isinstance(k.get("time"), (int, float))), key=lambda k: k["time"]):
                    t = min(max(0.0, float(k["time"])), duration)
                    if t > last:
                        keys.append({**k, "time": round(t, 3)})
                        last = t
                node[key] = keys or [{**v[0], "time": 0}]
            else:
                _fix_tracks(v, duration)
    elif isinstance(node, list):
        for v in node:
            _fix_tracks(v, duration)


def with_fps(scene: dict, fps: int) -> dict:
    return {**scene, "fps": fps}


async def check(providers_cfg: dict, scene_file: Path, out_dir: Path, times: list[float]) -> tuple[bool, str, list[Path]]:
    code, out, err = await run([str(python(providers_cfg)), str(WORKER), "check", str(scene_file), str(out_dir),
                                *[f"{t:.3f}" for t in times]], timeout=240)
    try:
        res = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return False, (err or out or f"saída {code}")[-1500:], []
    if not res.get("ok"):
        return False, str(res.get("error"))[:1500], []
    return True, "", [Path(p) for p in res.get("frames") or []]


async def render(providers_cfg: dict, scene_file: Path, dest: Path, max_side: int | None = None,
                 timeout: int = 3600) -> None:
    args = [str(python(providers_cfg)), str(WORKER), "render", str(scene_file), str(dest)]
    if max_side:
        args.append(str(max_side))
    try:
        code, _, err = await run(args, timeout=timeout)
    except asyncio.TimeoutError:
        raise ProviderError(f"2.5DEngine passou de {timeout}s renderizando {scene_file.name}")
    if code != 0 or not dest.is_file():
        raise ProviderError(f"2.5DEngine falhou em {scene_file.name}: {err.strip()[-800:]}")
