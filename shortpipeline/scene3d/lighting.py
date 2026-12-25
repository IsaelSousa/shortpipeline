"""Helpers puros de iluminação cinematográfica, mesclagem por plano e animação de luzes."""
from __future__ import annotations

import copy
import math
from typing import Any


def hex_to_linear_rgba(hex_color: str) -> tuple[float, float, float, float]:
    """Converte cor hex sRGB (#RRGGBB) para RGBA linear."""
    h = str(hex_color).lstrip("#")
    if len(h) == 8:
        h = h[:6]
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def srgb_to_lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), 1.0)


def _deep_merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_dict(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def merge_lighting_config(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    """Mescla um preset de iluminação com sobrescritas por cena ou por plano."""
    merged = copy.deepcopy(base)
    if not override:
        return merged

    for key, val in override.items():
        if key == "replace_lights":
            continue
        if key == "lights" and isinstance(val, list):
            if override.get("replace_lights"):
                merged["lights"] = copy.deepcopy(val)
                continue
            existing = list(merged.get("lights") or [])
            by_name = {
                entry.get("name"): idx
                for idx, entry in enumerate(existing)
                if isinstance(entry, dict) and entry.get("name")
            }
            for item in val:
                if not isinstance(item, dict):
                    continue
                lname = item.get("name")
                if lname and lname in by_name:
                    existing[by_name[lname]] = _deep_merge_dict(existing[by_name[lname]], item)
                else:
                    if lname:
                        by_name[lname] = len(existing)
                    existing.append(copy.deepcopy(item))
            merged["lights"] = existing
        elif isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge_dict(merged[key], val)
        else:
            merged[key] = copy.deepcopy(val)
    return merged


def resolve_character_lighting_for_char(
    char_lighting: dict[str, Any], char_id: str
) -> dict[str, Any]:
    """Resolve parâmetros efetivos de iluminação para um personagem específico."""
    base = {k: v for k, v in char_lighting.items() if k != "characters"}
    per_char = (char_lighting.get("characters") or {}).get(char_id)
    if isinstance(per_char, dict):
        base.update(per_char)
    return base


def eval_light_animation(
    anim: dict[str, Any] | None,
    t: float,
    base_energy: float,
    base_color_hex: str,
) -> tuple[float, tuple[float, float, float]]:
    """Avalia energia e cor RGB linear de uma luz animada no instante `t` (segundos)."""
    base_rgb = hex_to_linear_rgba(base_color_hex)[:3]
    if not isinstance(anim, dict) or not anim.get("type"):
        return base_energy, base_rgb

    atype = str(anim.get("type", "")).strip().lower()
    phase = float(anim.get("phase_s", 0.0))
    t_eff = max(0.0, t + phase)

    if atype == "flicker":
        speed = float(anim.get("speed", 6.5))
        seed = float(anim.get("seed", 1.7))
        min_f = float(anim.get("min_factor", 0.68))
        max_f = float(anim.get("max_factor", 1.08))
        wave = (
            0.52 * math.sin(t_eff * speed * 2.0 * math.pi + seed)
            + 0.31 * math.sin(t_eff * speed * 5.73 + seed * 2.3)
            + 0.17 * math.sin(t_eff * speed * 11.41 + seed * 4.1)
        )
        u = max(0.0, min(1.0, 0.5 + 0.5 * wave))
        dip_every = float(anim.get("dip_every_s", 0.0))
        if dip_every > 0.2:
            dip_pos = (t_eff % dip_every) / dip_every
            if dip_pos < 0.08:
                u *= 0.25
        factor = min_f + (max_f - min_f) * u
        return base_energy * factor, base_rgb

    if atype in ("flash", "police"):
        period = max(0.1, float(anim.get("period_s", 0.95)))
        u_cycle = (t_eff % period) / period
        colors = anim.get("colors")
        min_f = float(anim.get("min_factor", 0.02))
        max_f = float(anim.get("max_factor", 1.0))
        double_flash = bool(anim.get("double_flash", True))

        chosen_hex = base_color_hex
        if isinstance(colors, list) and len(colors) >= 2:
            if u_cycle < 0.5:
                chosen_hex = str(colors[0])
                sub = u_cycle * 2.0
            else:
                chosen_hex = str(colors[1])
                sub = (u_cycle - 0.5) * 2.0
        else:
            if isinstance(colors, list) and len(colors) == 1:
                chosen_hex = str(colors[0])
            sub = u_cycle

        if double_flash:
            on = (0.04 <= sub <= 0.22) or (0.34 <= sub <= 0.52)
        else:
            duty = max(0.05, min(0.95, float(anim.get("duty", 0.40))))
            on = sub <= duty

        factor = max_f if on else min_f
        return base_energy * factor, hex_to_linear_rgba(chosen_hex)[:3]

    if atype in ("breathe", "pulse"):
        period = max(0.1, float(anim.get("period_s", 2.4)))
        min_f = float(anim.get("min_factor", 0.55))
        max_f = float(anim.get("max_factor", 1.05))
        u = 0.5 + 0.5 * math.sin(2.0 * math.pi * t_eff / period)
        factor = min_f + (max_f - min_f) * u
        return base_energy * factor, base_rgb

    return base_energy, base_rgb


def apply_high_contrast_day_lighting(preset_cfg: dict[str, Any]) -> dict[str, Any]:
    """Aumenta o contraste da iluminação clara sem reduzir samples nem resolução.

    Reduz a luz ambiente difusa lavada (`world_strength`), reforça a luz direcional (`sun`),
    ativa AgX Medium High Contrast + color_balance sutil e aumenta a resposta 3D no personagem.
    """
    out = copy.deepcopy(preset_cfg)

    ws = float(out.get("world_strength", 0.40))
    out["world_strength"] = round(min(0.24, max(0.08, ws * 0.55)), 3)

    sun = out.get("sun")
    if isinstance(sun, dict) and sun.get("enabled", True):
        sun["energy"] = round(float(sun.get("energy", 3.0)) * 1.22, 3)
        sun["angle_deg"] = round(min(float(sun.get("angle_deg", 1.0)), 1.0), 3)

    lights = out.get("lights")
    if isinstance(lights, list):
        for lcfg in lights:
            if not isinstance(lcfg, dict):
                continue
            ltype = str(lcfg.get("type", "POINT")).upper()
            energy = float(lcfg.get("energy", 20.0))
            if ltype == "AREA":
                # Mantém luz de janela/key definida sem estourar o ambiente.
                lcfg["energy"] = round(energy * 0.85, 3)
            elif ltype in ("SPOT", "POINT"):
                lcfg["energy"] = round(energy * 1.12, 3)

    cm = dict(out.get("color_management") or {})
    cm.setdefault("view_transform", "AgX")
    cm.setdefault("look", "AgX - Medium High Contrast")
    cm["exposure"] = round(min(float(cm.get("exposure", 0.0)), -0.05), 3)
    cm.setdefault("gamma", 1.0)
    out["color_management"] = cm

    cl = dict(out.get("character_lighting") or {})
    if cl.get("mode") == "cinematic" or "ambient_floor" in cl or "light_gain" in cl:
        cl["ambient_floor"] = round(min(float(cl.get("ambient_floor", 0.18)), 0.15), 3)
        cl["light_gain"] = round(max(float(cl.get("light_gain", 1.15)), 1.28), 3)
    else:
        cl["base_brightness"] = round(min(float(cl.get("base_brightness", 0.92)), 0.86), 3)
        cl["diffuse_mix"] = round(max(float(cl.get("diffuse_mix", 0.14)), 0.44), 3)
        cl["tint_factor"] = round(min(float(cl.get("tint_factor", 0.18)), 0.14), 3)
    out["character_lighting"] = cl

    comp = dict(out.get("compositor") or {})
    if "color_balance" not in comp:
        comp["enabled"] = True
        comp["color_balance"] = {
            "enabled": True,
            "lift": [0.95, 0.96, 0.98],
            "gamma": [0.98, 0.98, 0.99],
            "gain": [1.04, 1.03, 1.01],
            "factor": 0.75,
        }
    out["compositor"] = comp
    return out
