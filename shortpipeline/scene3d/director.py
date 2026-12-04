"""Diretor IA do motor Cena 3D: transforma roteiro em JSON validado com 1 tentativa de reparo."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Awaitable, Callable

from engine25d.character import ACCESSORIES, ACTION_DURATIONS, BODIES, STYLE_OPTIONS

from .camera import CAMERA_MOVEMENTS
from .prompts import DIRECTOR_PROMPT, REPAIR_PROMPT
from .schema import HAND_ANCHORS, PROCEDURAL_MODELS, ProjectSpec, Scene3DError, load_project_data
from .sets import discover_sets, load_set_manifest, resolve_set_dir

AskFn = Callable[[str], Awaitable[str]]


def format_sets_catalog(sets_root: Path | None = None) -> str:
    """Descreve todos os sets disponíveis em assets/sets/ a partir de seus manifests."""
    names = discover_sets(sets_root)
    if not names:
        return "(nenhum set encontrado)"
    blocks: list[str] = []
    for name in names:
        manifest = load_set_manifest(resolve_set_dir(name, sets_root=sets_root))
        marcas_str = "; ".join(
            f"{m.name} pos={list(m.posicao)} dir={list(m.direcao)}"
            + (f" ({m.descricao})" if m.descricao else "")
            for m in manifest.marcas.values()
        )
        cams_str = "; ".join(
            f"{c.name} pos={list(c.posicao)} alvo={list(c.alvo)} lens={c.lens}"
            for c in manifest.cameras.values()
        )
        lim = manifest.limites_camera
        blocks.append(
            f"- Set '{manifest.name}': {manifest.description} | tags={list(manifest.tags)}\n"
            f"  luz_padrao='{manifest.luz_padrao}' | presets_luz={sorted(manifest.presets_luz)}\n"
            f"  marcas: {marcas_str}\n"
            f"  cameras: {cams_str}\n"
            f"  limites_camera: x={list(lim.x)}, y={list(lim.y)}, z={list(lim.z)}, lens={list(lim.lens)}"
        )
    return "\n".join(blocks)


def format_valid_options() -> str:
    """Lista todas as opções válidas do schema Cena 3D e do engine25d."""
    return "\n".join(
        [
            f"- body: {', '.join(BODIES)}",
            f"- build: {', '.join(STYLE_OPTIONS['build'])}",
            f"- face: {', '.join(STYLE_OPTIONS['face'])}",
            f"- hair: {', '.join(STYLE_OPTIONS['hair'])}",
            f"- outfit: {', '.join(STYLE_OPTIONS['outfit'])}",
            f"- accessories: {', '.join(a for a in ACCESSORIES if a != 'guitar')}",
            "- pose: idle, guard",
            f"- acoes: {', '.join(sorted(ACTION_DURATIONS))}",
            f"- camera.movimento: {', '.join(sorted(CAMERA_MOVEMENTS))}",
            f"- objetos.modelo (procedural): {', '.join(PROCEDURAL_MODELS)}",
            f"- objetos.anexo.mao: {', '.join(HAND_ANCHORS)}",
        ]
    )


def format_script_brief(
    script: dict[str, Any],
    durations: list[float],
    timings: list[list[dict[str, Any]]] | None = None,
) -> str:
    """Resume cenas, narração, visual pedido e tempos de palavras para o diretor IA."""
    scenes = script.get("scenes") or []
    parts: list[str] = []
    for idx, (sc, dur) in enumerate(zip(scenes, durations)):
        lines = [
            f"Cena {idx + 1} (id sugerido: cena_{idx + 1:02d}, duracao exata: {dur:.2f}s):",
            f"  Narração: {sc.get('narration', '')}",
            f"  Visual pedido: {sc.get('visual', '')}",
        ]
        if timings and idx < len(timings) and timings[idx]:
            words = " ".join(f"{w['text']}({w['start']:.2f})" for w in timings[idx])
            lines.append(f"  Palavras (s): {words}")
        sfx = [
            f"{x.get('word')}->{x.get('sound')}"
            for x in sc.get("sfx") or []
            if isinstance(x, dict) and x.get("sound")
        ]
        if sfx:
            lines.append(f"  SFX: {'; '.join(sfx)}")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def extract_json_object(raw: str) -> dict[str, Any]:
    """Extrai o primeiro objeto JSON válido de uma resposta de texto da IA."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("Resposta da IA não contém objeto JSON.")
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(text[start:])
    if not isinstance(obj, dict):
        raise ValueError("JSON retornado pela IA deve ser um objeto na raiz.")
    return obj


def _normalize_directed_project(
    data: dict[str, Any],
    *,
    durations: list[float],
    title: str,
    width: int,
    height: int,
    fps: int,
) -> dict[str, Any]:
    """Ajusta metadados e sincroniza durações/tempos exatos da narração antes de validar."""
    out = dict(data)
    out.setdefault("version", 1)
    out["titulo"] = str(out.get("titulo") or title or "Cena 3D")
    out["width"] = width
    out["height"] = height
    out["fps"] = fps

    cenas = out.get("cenas")
    if not isinstance(cenas, list):
        return out
    if len(cenas) != len(durations):
        raise Scene3DError(f"Diretor gerou {len(cenas)} cena(s), mas o roteiro tem {len(durations)}.")

    fixed_cenas: list[dict[str, Any]] = []
    for idx, (raw_sc, dur) in enumerate(zip(cenas, durations)):
        if not isinstance(raw_sc, dict):
            raise Scene3DError(f"cenas[{idx}] deve ser um objeto.")
        sc = dict(raw_sc)
        exact_dur = round(max(0.2, float(dur)), 3)
        sc["duracao"] = exact_dur
        sc["id"] = re.sub(r"[^a-zA-Z0-9_-]", "_", str(sc.get("id") or f"cena_{idx + 1:02d}")).strip("_") or f"cena_{idx + 1:02d}"

        cams = sc.get("cameras")
        if isinstance(cams, list) and cams:
            norm_cams: list[dict[str, Any]] = []
            prev_end = 0.0
            for cidx, cam in enumerate(cams):
                if not isinstance(cam, dict):
                    norm_cams.append(cam)
                    continue
                c = dict(cam)
                ini = float(c.get("inicio", c.get("tempo", prev_end)))
                ini = max(prev_end, min(exact_dur - 0.05, ini))
                if cidx == 0:
                    ini = 0.0
                if cidx == len(cams) - 1:
                    fim = exact_dur
                else:
                    raw_fim = c.get("fim")
                    if raw_fim is None and "duracao" in c:
                        raw_fim = ini + float(c["duracao"])
                    fim = float(raw_fim) if raw_fim is not None else min(exact_dur, ini + (exact_dur - ini) / max(1, len(cams) - cidx))
                    fim = max(ini + 0.05, min(exact_dur - 0.05 * (len(cams) - 1 - cidx), fim))
                c["inicio"] = round(ini, 3)
                c["fim"] = round(fim, 3)
                c.pop("duracao", None)
                c.pop("tempo", None)
                prev_end = c["fim"]
                norm_cams.append(c)
            sc["cameras"] = norm_cams

        chars = sc.get("personagens")
        if isinstance(chars, list):
            norm_chars: list[dict[str, Any]] = []
            for ch in chars:
                if not isinstance(ch, dict):
                    norm_chars.append(ch)
                    continue
                ch_copy = dict(ch)
                if isinstance(ch_copy.get("acoes"), list):
                    norm_acts = []
                    for act in ch_copy["acoes"]:
                        if not isinstance(act, dict):
                            norm_acts.append(act)
                            continue
                        a = dict(act)
                        if "tempo" in a or "inicio" in a:
                            t = float(a.get("tempo", a.get("inicio", 0.0)))
                            a["tempo"] = round(max(0.0, min(exact_dur - 0.05, t)), 3)
                        if "duracao" in a and a["duracao"] is not None:
                            a["duracao"] = round(max(0.05, min(60.0, float(a["duracao"]))), 3)
                        norm_acts.append(a)
                    ch_copy["acoes"] = norm_acts
                if isinstance(ch_copy.get("movimentos"), list):
                    norm_moves = []
                    for mv in ch_copy["movimentos"]:
                        if not isinstance(mv, dict):
                            norm_moves.append(mv)
                            continue
                        m = dict(mv)
                        m_ini = max(0.0, min(exact_dur - 0.05, float(m.get("inicio", 0.0))))
                        m_fim = max(m_ini + 0.05, min(exact_dur, float(m.get("fim", exact_dur))))
                        m["inicio"] = round(m_ini, 3)
                        m["fim"] = round(m_fim, 3)
                        norm_moves.append(m)
                    ch_copy["movimentos"] = norm_moves
                norm_chars.append(ch_copy)
            sc["personagens"] = norm_chars

        fixed_cenas.append(sc)
    out["cenas"] = fixed_cenas
    return out


async def direct_scene3d(
    ask_fn: AskFn,
    script: dict[str, Any],
    durations: list[float],
    *,
    repair_fn: AskFn | None = None,
    sets_root: Path | None = None,
    base_dir: Path | None = None,
    timings: list[list[dict[str, Any]]] | None = None,
    channel_name: str = "Canal",
    niche: str = "",
    language: str = "português do Brasil",
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> tuple[dict[str, Any], ProjectSpec]:
    """Gera JSON Cena 3D a partir do roteiro, valida com o schema e faz até 1 tentativa de reparo."""
    if not durations or len(script.get("scenes") or []) != len(durations):
        raise Scene3DError("Roteiro e lista de durações precisam ter o mesmo tamanho não vazio.")

    sets_catalog = format_sets_catalog(sets_root)
    valid_options = format_valid_options()
    title = str(script.get("title") or "Short Cena 3D")
    scenes_brief = format_script_brief(script, durations, timings)

    prompt = DIRECTOR_PROMPT.format(
        channel=channel_name or "Canal",
        niche=niche or "histórias curtas",
        sets_catalog=sets_catalog,
        valid_options=valid_options,
        language=language,
        title=title,
        width=width,
        height=height,
        fps=fps,
        n=len(durations),
        scenes_brief=scenes_brief,
    )

    raw_response = await ask_fn(prompt)
    last_raw = raw_response
    for attempt in range(2):
        try:
            parsed = extract_json_object(last_raw)
            normalized = _normalize_directed_project(
                parsed, durations=durations, title=title, width=width, height=height, fps=fps
            )
            spec = load_project_data(normalized, base_dir=base_dir, sets_root=sets_root)
            return normalized, spec
        except (ValueError, Scene3DError) as exc:
            if attempt == 1:
                raise Scene3DError(f"JSON Cena 3D inválido após reparo: {exc}") from exc
            fixer = repair_fn or ask_fn
            repair_prompt = REPAIR_PROMPT.format(
                error=str(exc),
                sets_catalog=sets_catalog,
                valid_options=valid_options,
                json=last_raw[:24000],
            )
            last_raw = await fixer(repair_prompt)

    raise AssertionError("inalcançável")
