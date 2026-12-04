"""Descoberta e pontos de extensão genéricos para plugins opcionais do ShortPipeline."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType

PLUGINS_DIR = Path(__file__).resolve().parent


def discover() -> list[ModuleType]:
    """Importa todos os módulos opcionais em `shortpipeline/plugins/` (exceto `_*.py`)."""
    modules: list[ModuleType] = []
    for path in sorted(PLUGINS_DIR.glob("*.py")):
        if path.stem.startswith("_"):
            continue
        modules.append(importlib.import_module(f"{__name__}.{path.stem}"))
    return modules


def _by_name(name: str) -> ModuleType | None:
    for mod in discover():
        if mod.__name__ == name:
            return mod
    return None


def routers() -> list:
    """Routers FastAPI expostos pelos plugins."""
    found = []
    for mod in discover():
        router = getattr(mod, "router", None)
        if router is not None:
            found.append(router)
    return found


def web_assets(web_dir: Path) -> dict[str, list[str]]:
    """Lista scripts e CSS opcionais de `web/js/plugins/` e `web/css/plugins/`."""
    js_dir = web_dir / "js" / "plugins"
    css_dir = web_dir / "css" / "plugins"
    scripts = [f"/static/js/plugins/{p.name}" for p in sorted(js_dir.glob("*.js"))] if js_dir.is_dir() else []
    styles = [f"/static/css/plugins/{p.name}" for p in sorted(css_dir.glob("*.css"))] if css_dir.is_dir() else []
    return {"scripts": scripts, "styles": styles}


def apply_channel_defaults(cid: str, base: dict, ch: dict | None = None) -> dict:
    result = base
    for mod in discover():
        fn = getattr(mod, "channel_defaults", None)
        if callable(fn):
            result = fn(cid, result, ch)
    return result


def clean_config(cfg: dict) -> None:
    for mod in discover():
        fn = getattr(mod, "clean_config", None)
        if callable(fn):
            fn(cfg)


def brand_rules(c) -> list[str]:
    rules: list[str] = []
    for mod in discover():
        fn = getattr(mod, "brand_rules", None)
        if callable(fn):
            rules.extend(fn(c) or ())
    return rules


def signoff_override(c) -> str | None:
    for mod in discover():
        fn = getattr(mod, "signoff_override", None)
        if callable(fn):
            value = fn(c)
            if value is not None:
                return value
    return None


def suppress_loop_ending(c) -> bool:
    for mod in discover():
        fn = getattr(mod, "suppress_loop_ending", None)
        if callable(fn) and fn(c):
            return True
    return False


def creative_hints(c) -> list[str]:
    lines: list[str] = []
    for mod in discover():
        fn = getattr(mod, "creative_hints", None)
        if callable(fn):
            lines.extend(fn(c) or ())
    return lines


def extend_timeline(payload: dict, *, job: dict, channel: dict, scenes: list,
                    durations: list, timings: list) -> None:
    for mod in discover():
        fn = getattr(mod, "extend_timeline", None)
        if callable(fn):
            fn(payload, job=job, channel=channel, scenes=scenes,
               durations=durations, timings=timings)


def prepare_render(c, scenes: list, durations: list, timings: list) -> list[dict]:
    items: list[dict] = []
    for mod in discover():
        fn = getattr(mod, "prepare_render", None)
        if callable(fn):
            data = fn(c, scenes, durations, timings)
            if data:
                items.append({"plugin": mod.__name__, "data": data})
    return items


def collect_overlays(stage_overlays: list[dict] | None, extra: dict) -> list[dict]:
    items = list(stage_overlays or ())
    if extra:
        for mod in discover():
            fn = getattr(mod, "collect_overlay", None)
            if callable(fn):
                data = fn(extra)
                if data:
                    items.append({"plugin": mod.__name__, "data": data})
    return items


def overlay_fps(overlays: list[dict]) -> int | None:
    rates: list[int] = []
    for item in overlays:
        mod = _by_name(item["plugin"])
        fn = getattr(mod, "overlay_fps", None) if mod else None
        if callable(fn):
            rate = fn(item["data"])
            if rate:
                rates.append(int(rate))
    return max(rates) if rates else None


def apply_render_overlays(overlays: list[dict], inputs: list[str], filters: list[str],
                          source: str, next_input: int, frame: tuple[int, int],
                          rate: int) -> tuple[str, int]:
    for item in overlays:
        mod = _by_name(item["plugin"])
        fn = getattr(mod, "apply_render_overlay", None) if mod else None
        if callable(fn):
            source, next_input = fn(item["data"], inputs, filters, source, next_input, frame, rate)
    return source, next_input
