"""Catálogo de componentes e assets da animação: o que a IA pode usar, num resumo curto para o prompt."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .. import config

REGISTRY = config.ASSETS_DIR / "motion" / "registry.json"
USER_REGISTRY = config.DATA_DIR / "motion-assets" / "registry.json"
MAX_SVG_BYTES = 200_000


def _svg_file(asset: dict, base: Path) -> Path | None:
    """Arquivo SVG do asset (relativo à pasta do registry), ou None se ele é desenhado por código."""
    rel = asset.get("svg")
    if not rel:
        return None
    path = (base / rel).resolve()
    if not path.is_relative_to(base.resolve()) or path.suffix.lower() != ".svg" or not path.is_file():
        return None
    return path if path.stat().st_size <= MAX_SVG_BYTES else None


@lru_cache(maxsize=1)
def registry() -> dict:
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    for a in data["assets"]:
        if a.get("svg"):
            a["_svg"] = _svg_file(a, REGISTRY.parent)
    data["assets"] = [a for a in data["assets"] if not a.get("svg") or a["_svg"]]
    try:
        user = json.loads(USER_REGISTRY.read_text(encoding="utf-8"))
        known = {a["id"] for a in data["assets"]}
        # assets do usuário só entram com um SVG válido: a engine não tem como desenhar outra coisa
        for a in user.get("assets", []):
            if a.get("id") in known or not ID.match(str(a.get("id") or "")) or len(a.get("size_m") or ()) != 2:
                continue
            if svg := _svg_file(a, USER_REGISTRY.parent):
                data["assets"].append({"tags": [], "actions": list(SVG_ACTIONS), **a, "_svg": svg})
    except (OSError, ValueError):
        pass
    return data


ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
SVG_ACTIONS = ("appear", "fall", "move", "rotate", "turn", "shake", "wobble", "vanish")


def svg_ids() -> list[str]:
    return [a["id"] for a in registry()["assets"] if a.get("_svg")]


def svg_assets(ids) -> dict:
    """Os assets SVG usados, prontos para a engine: o SVG inline, a medida real e as cores tingíveis."""
    out = {}
    for a in registry()["assets"]:
        if a["id"] in ids and a.get("_svg"):
            out[a["id"]] = {"svg": a["_svg"].read_text(encoding="utf-8"), "size": list(a["size_m"]),
                            "tint": list(a.get("tint") or [])}
    return out


def asset_ids() -> list[str]:
    return [a["id"] for a in registry()["assets"]]


def prompt_catalog() -> str:
    """Resumo compacto (uma linha por asset) para o prompt do storyboard: o registry inteiro gastaria tokens."""
    r = registry()
    ch = r["characters"]
    lines = ["Objetos (id [largura×altura m]: ações):"]
    for a in r["assets"]:
        w, h = a["size_m"]
        kind = " 2.5D" if a.get("_svg") else ""
        lines.append(f"- {a['id']} [{w:g}×{h:g}{kind}] {', '.join(a['tags'][:3])}: {', '.join(a['actions'])}")
    lines.append("Cenários: " + "; ".join(f"{e['id']} ({', '.join(e['params'])})" for e in r["environments"]))
    lines.append(f"Personagem: ações {', '.join(ch['actions'])}; reaction.style {', '.join(ch['reaction_styles'])}; "
                 f"expressões {', '.join(ch['expressions'])}; cabelo {', '.join(ch['hair_styles'])}; "
                 f"acessórios {', '.join(ch['accessories'])}")
    lines.append(f"Câmera: {', '.join(r['camera'])}. Informativos: {', '.join(r['overlays'])}. "
                 f"Efeitos: {', '.join(r['effects'])}. Entradas de cena: {', '.join(r['transitions'])}.")
    lines.append(
        'Camada opcional "layer_3d" para mostrar forma, profundidade ou rotação de um objeto geométrico. '
        'Shapes: box, sphere, cylinder, cone, torus; ou asset com qualquer objeto 2.5D do catálogo (extrudado, '
        'com depth 0.05 a 1). Use color em #RRGGBB, scale entre 0.1 e 4, '
        'position [x,y,z] com origem no centro e y para cima, rotation [x,y,z] em graus, '
        'spin [x,y,z] e orbit em graus por segundo. view_height ajusta o enquadramento (padrão 7). '
        'reveal usa start ou at_word e dur. A câmera 3D é independente da câmera 2D. '
        'Para informativos sobre o 3D, use posição de tela x/y.'
    )
    return "\n".join(lines)


def usage_report(video) -> dict:
    """Quantos usos de cada asset o storyboard fez (o catálogo inteiro é reaproveitado; nada é gerado)."""
    counts: dict[str, int] = {}
    for sc in video.scenes:
        for o in sc.objects:
            counts[o.asset] = counts.get(o.asset, 0) + 1
    return counts
