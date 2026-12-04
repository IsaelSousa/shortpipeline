"""SVGs 2.5D criados pela IA: limpeza (lista branca), checagem e gravação na biblioteca do usuário.

O SVG vem de um modelo de texto, então nada dele é confiável: o arquivo é refeito do zero só com as tags, atributos e
valores permitidos. Os criados ficam em data/motion-assets (fora do git) e valem para qualquer canal.
"""

from __future__ import annotations

import json
import re
import threading
import xml.etree.ElementTree as ET

from . import catalog

MAX_BYTES = 60_000
TAGS = {"svg", "g", "path", "rect", "circle", "ellipse", "polygon", "polyline", "line"}
SHAPES = TAGS - {"svg", "g"}
ATTRS = {"d", "x", "y", "width", "height", "rx", "ry", "cx", "cy", "r", "points", "x1", "y1", "x2", "y2",
         "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "fill-opacity",
         "stroke-opacity", "transform", "fill-rule"}
COLOR = re.compile(r"^(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}|none|rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\))$")
SAFE = re.compile(r"^[-0-9a-zA-Z.,\s()]*$")
KEYWORDS = {"stroke-linecap": {"butt", "round", "square"}, "stroke-linejoin": {"miter", "round", "bevel"},
            "fill-rule": {"nonzero", "evenodd"}}
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_lock = threading.Lock()


class SvgError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _clean_attrs(el: ET.Element) -> dict[str, str]:
    out = {}
    for key, value in el.attrib.items():
        key = _local(key)
        value = value.strip()
        if key not in ATTRS or len(value) > 8000:
            continue
        if key in ("fill", "stroke"):
            if not COLOR.match(value):
                continue
        elif key in KEYWORDS:
            if value not in KEYWORDS[key]:
                continue
        elif not SAFE.match(value) or "url" in value.lower():
            continue
        out[key] = value
    return out


def sanitize(svg: str) -> tuple[str, tuple[float, float]]:
    """Refaz o SVG só com o permitido. Devolve (svg limpo, (largura, altura) do viewBox)."""
    svg = (svg or "").strip()
    if not svg or len(svg) > MAX_BYTES:
        raise SvgError("SVG vazio ou grande demais")
    if re.search(r"<!(DOCTYPE|ENTITY)", svg, re.I):
        raise SvgError("SVG com DOCTYPE/ENTITY")
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as e:
        raise SvgError(f"SVG inválido: {e}") from None
    if _local(root.tag) != "svg":
        raise SvgError("a raiz não é <svg>")
    vb = [float(x) for x in re.split(r"[\s,]+", root.get("viewBox", "").strip()) if x] if root.get("viewBox") else []
    if len(vb) != 4 or vb[2] <= 0 or vb[3] <= 0:
        raise SvgError("SVG sem viewBox válido")
    shapes = 0

    def render(el: ET.Element, depth: int) -> str:
        nonlocal shapes
        tag = _local(el.tag)
        if tag not in TAGS or depth > 8:
            return ""
        if tag in SHAPES:
            shapes += 1
        attrs = _clean_attrs(el) if tag != "svg" else {}
        inner = "".join(render(child, depth + 1) for child in el)
        text = "".join(f' {k}="{v}"' for k, v in attrs.items())
        return f"<{tag}{text}>{inner}</{tag}>" if inner else f"<{tag}{text}/>"

    body = "".join(render(child, 1) for child in root)
    if shapes < 3:
        raise SvgError(f"SVG com só {shapes} formas")
    if shapes > 400:
        raise SvgError("SVG com formas demais")
    x, y, w, h = vb
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x:g} {y:g} {w:g} {h:g}" '
            f'width="{w * 2:g}" height="{h * 2:g}">')
    return f"{head}\n{body}\n</svg>\n", (w, h)


def free_id(wanted: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "_", (wanted or "").lower()).strip("_")[:28] or "object"
    if not base[0].isalpha():
        base = "o_" + base
    taken = set(catalog.asset_ids())
    if base not in taken:
        return base
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"


def tints(svg: str, main: str, shade: str) -> list[str]:
    """As cores que `color` recolore: a principal e o tom escuro, se aparecem mesmo no SVG."""
    present = {c.upper() for c in HEX.findall(svg)}
    out = []
    for c in (main, shade):
        if c and HEX.fullmatch(c.strip()) and c.strip().upper() in present and c.strip().upper() not in out:
            out.append(c.strip().upper())
        else:
            break
    return out


def save(asset_id: str, svg: str, meta: dict) -> dict:
    """Grava o SVG e o registro do usuário (de forma atômica) e recarrega o catálogo."""
    user_dir = catalog.USER_REGISTRY.parent
    with _lock:
        (user_dir / "svg").mkdir(parents=True, exist_ok=True)
        (user_dir / "svg" / f"{asset_id}.svg").write_text(svg, encoding="utf-8")
        reg_file = catalog.USER_REGISTRY
        try:
            reg = json.loads(reg_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            reg = {"version": 1, "assets": []}
        entry = {"id": asset_id, "svg": f"svg/{asset_id}.svg", "style": "svg-2.5d", "version": 1,
                 "actions": list(catalog.SVG_ACTIONS), "source": "ai", **meta}
        reg["assets"] = [a for a in reg.get("assets", []) if a.get("id") != asset_id] + [entry]
        tmp = reg_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(reg_file)
        catalog.registry.cache_clear()
    return entry


def plan_catalog() -> str:
    """Catálogo enxuto para o plano: id, medida e tags."""
    lines = []
    for a in catalog.registry()["assets"]:
        w, h = a["size_m"]
        lines.append(f"- {a['id']} [{w:g}×{h:g}]: {', '.join(a.get('tags') or [])}")
    return "\n".join(lines)
