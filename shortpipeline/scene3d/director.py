"""Diretor IA do motor Cena 3D: transforma roteiro em JSON validado com 1 tentativa de reparo."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Awaitable, Callable, Sequence

from engine25d.character import ACCESSORIES, ACTION_DURATIONS, BODIES, STYLE_OPTIONS

from .camera import CAMERA_MOVEMENTS
from .prompts import DIRECTOR_PROMPT, REPAIR_PROMPT
from .schema import HAND_ANCHORS, PROCEDURAL_MODELS, ProjectSpec, Scene3DError, load_project_data
from .sets import SetManifest, discover_sets, load_set_manifest, resolve_set_dir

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
        var_names = ", ".join(
            f"{vk} ({vv.get('label', vk)})" for vk, vv in manifest.variacoes.items()
        )
        var_line = f"\n  variacoes: {var_names}" if var_names else ""
        blocks.append(
            f"- Set '{manifest.name}': {manifest.description} | tags={list(manifest.tags)}\n"
            f"  luz_padrao='{manifest.luz_padrao}' | presets_luz={sorted(manifest.presets_luz)}{var_line}\n"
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
            "- pose: idle, guard, sentado, deitado (estatico: true congela respiração e piscar)",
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



MIN_ACTION_S = 0.3


def _resolve_action_overlaps(acts: list[Any]) -> list[Any]:
    """Trim or drop actions that overlap on the same engine25d channel (the engine rejects overlaps)."""
    from engine25d.character import ACTION_CHANNELS

    keep: list[Any] = [a for a in acts if not isinstance(a, dict) or a.get("acao") not in ACTION_CHANNELS]
    by_channel: dict[str, list[dict[str, Any]]] = {}
    for a in acts:
        if isinstance(a, dict) and a.get("acao") in ACTION_CHANNELS:
            by_channel.setdefault(ACTION_CHANNELS[a["acao"]], []).append(a)
    for clips in by_channel.values():
        clips.sort(key=lambda a: float(a.get("tempo", 0.0)))
        last: dict[str, Any] | None = None
        for a in clips:
            t = float(a.get("tempo", 0.0))
            if last is not None:
                lt = float(last.get("tempo", 0.0))
                ld = float(last.get("duracao") or ACTION_DURATIONS.get(last["acao"], 1.0))
                if lt + ld > t - 0.01:
                    room = round(t - lt - 0.02, 3)
                    if room < MIN_ACTION_S:
                        continue
                    last["duracao"] = room
            keep.append(a)
            last = a
    return sorted(keep, key=lambda a: float(a.get("tempo", 0.0)) if isinstance(a, dict) else 0.0)


def _fallback_cast(project: dict[str, Any], scene: dict[str, Any], scenes: list[Any]) -> list[dict[str, Any]]:
    """A scene without characters (e.g. an object close-up) keeps the host standing at a set mark."""
    cast = project.get("personagens")
    cid = next(iter(cast), None) if isinstance(cast, dict) and cast else None
    if cid is None:
        for other in scenes:
            for ch in (other.get("personagens") or []) if isinstance(other, dict) else []:
                if isinstance(ch, dict) and ch.get("id"):
                    cid = ch["id"]
                    break
            if cid:
                break
    if cid is None:
        return []
    try:
        manifest = load_set_manifest(resolve_set_dir(str(scene.get("set"))))
        mark = next(iter(manifest.marcas))
    except Exception:
        return []
    return [{"id": cid, "marca": mark, "acoes": []}]


CLOSE_MOVES = {"fixa", "aproxima", "afasta"}
CLOSE_MAX_INTENSITY = 0.12


def _mark_at(ch: dict[str, Any], t0: float, t1: float) -> str | None:
    """Mark where the character stands still for the whole [t0, t1], or None when it walks meanwhile."""
    mark = ch.get("marca")
    for mv in sorted((m for m in ch.get("movimentos") or [] if isinstance(m, dict)), key=lambda m: float(m.get("inicio", 0.0))):
        ini = float(mv.get("inicio", 0.0))
        fim = float(mv.get("fim", ini))
        if fim <= t0 + 1e-3:
            mark = mv.get("marca") if mv.get("marca") else None
        elif ini < t1 - 1e-3:
            return None
    return mark if isinstance(mark, str) else None


def _wide_preset(manifest: Any) -> str:
    for name in ("dois", "aberto"):
        if name in manifest.cameras:
            return name
    return next((n for n in manifest.cameras if not n.startswith("close")), next(iter(manifest.cameras)))


def _fix_close_shots(scene: dict[str, Any]) -> None:
    """Close-ups frame a character standing still on its mark, whole and centred.

    A close is re-aimed at the mark the character actually occupies during the shot; when every
    character is walking it opens to a wide preset. Closes only push in or out a little: pans and
    orbits slide a face off the narrow vertical frame, and zoom never goes past the preset lens.
    """
    try:
        manifest = load_set_manifest(resolve_set_dir(str(scene.get("set"))))
    except Exception:
        return
    chars = [p for p in scene.get("personagens") or [] if isinstance(p, dict)]
    for cam in scene.get("cameras") or []:
        if not isinstance(cam, dict):
            continue
        name = cam.get("preset")
        if isinstance(name, str) and name in manifest.cameras:
            # Presets are framed for their mark; free-form aim overrides keep pointing at walls.
            for key in ("alvo", "pos", "posicao"):
                cam.pop(key, None)
        if not isinstance(name, str) or not name.startswith("close"):
            continue
        t0 = float(cam.get("inicio", 0.0) or 0.0)
        t1 = float(cam.get("fim", scene.get("duracao") or t0 + 1.0) or t0 + 1.0)
        still = [m for m in (_mark_at(ch, t0, t1) for ch in chars) if m]
        target = name[len("close_"):] if name.startswith("close_") else None
        if target not in still:
            options = [f"close_{m}" for m in still if f"close_{m}" in manifest.cameras]
            cam["preset"] = options[0] if options else _wide_preset(manifest)
            name = cam["preset"]
        if not name.startswith("close"):
            if cam.get("movimento") == "segue":
                cam["movimento"] = "fixa"
            cam.pop("lens", None)
            continue
        for key in ("posicao_final", "alvo_final", "deslocamento", "angulo_graus", "alvo_personagem"):
            cam.pop(key, None)
        if cam.get("movimento") not in CLOSE_MOVES:
            cam["movimento"] = "fixa"
        if cam.get("intensidade") is not None:
            cam["intensidade"] = round(min(CLOSE_MAX_INTENSITY, max(0.0, float(cam["intensidade"]))), 3)
        elif cam["movimento"] != "fixa":
            cam["intensidade"] = CLOSE_MAX_INTENSITY
        preset = manifest.cameras.get(name)
        if preset is not None and cam.get("lens") is not None:
            cam["lens"] = round(max(preset.lens * 0.85, min(float(cam["lens"]), preset.lens)), 1)
        mark = manifest.marcas.get(name[len("close_"):]) if name.startswith("close_") else None
        if preset is not None and mark is not None:
            _frame_whole_character(cam, preset, mark.posicao, manifest.limites_camera)


# Character billboards are BASE_CANVAS_UNITS_H * METERS_PER_UNIT tall (2.08 m with headroom).
CLOSE_FRAME_HEIGHT_M = 2.08 * 1.08
CLOSE_SENSOR_MM = 36.0


def _frame_whole_character(cam: dict[str, Any], preset: Any, mark_pos: Any, limits: Any) -> None:
    """Aim the close at the character standing on the mark and back off until it fits the vertical frame
    head to feet, centred. The preset only contributes its viewing direction and lens."""
    mx, my = float(mark_pos[0]), float(mark_pos[1])
    dx, dy = preset.posicao[0] - preset.alvo[0], preset.posicao[1] - preset.alvo[1]
    mag = math.hypot(dx, dy) or 1.0
    ux, uy = dx / mag, dy / mag
    lens = float(cam.get("lens") or preset.lens)
    push = float(cam.get("intensidade") or 0.0) if cam.get("movimento") == "aproxima" else 0.0
    # Vertical frame: sensor_fit AUTO puts the 36 mm sensor on the height.
    dist = CLOSE_FRAME_HEIGHT_M * lens / CLOSE_SENSOR_MM / max(0.5, 1.0 - push)
    tz = CLOSE_FRAME_HEIGHT_M / 2.0 / 1.08
    pos = [mx + ux * dist, my + uy * dist, tz + 0.1]
    for axis, key in ((0, "x"), (1, "y"), (2, "z")):
        lo, hi = getattr(limits, key)
        pos[axis] = max(lo, min(hi, pos[axis]))
    real = math.hypot(pos[0] - mx, pos[1] - my)
    if real < dist - 1e-3:
        lens = max(limits.lens[0], CLOSE_SENSOR_MM * real * max(0.5, 1.0 - push) / CLOSE_FRAME_HEIGHT_M)
    cam["posicao"] = [round(v, 3) for v in pos]
    cam["alvo"] = [round(mx, 3), round(my, 3), round(tz, 3)]
    cam["lens"] = round(lens, 1)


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
        if not chars:
            chars = sc["personagens"] = _fallback_cast(out, sc, cenas)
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
                    ch_copy["acoes"] = _resolve_action_overlaps(norm_acts)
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
                raw_olhar = ch_copy.get("olhar")
                if isinstance(raw_olhar, str) and raw_olhar.strip():
                    ch_copy["olhar"] = {"alvo": raw_olhar.strip()}
                elif isinstance(raw_olhar, list):
                    norm_olhar = []
                    for g in raw_olhar:
                        if isinstance(g, dict):
                            gc = dict(g)
                            if "inicio" in gc or "fim" in gc:
                                gi = max(0.0, min(exact_dur - 0.05, float(gc.get("inicio", 0.0))))
                                gf = max(gi + 0.05, min(exact_dur, float(gc.get("fim", exact_dur))))
                                gc["inicio"] = round(gi, 3)
                                gc["fim"] = round(gf, 3)
                            norm_olhar.append(gc)
                    ch_copy["olhar"] = norm_olhar
                norm_chars.append(ch_copy)
            sc["personagens"] = norm_chars

        _fix_close_shots(sc)
        fixed_cenas.append(sc)
    out["cenas"] = fixed_cenas
    return out


def _format_avoid_rule(avoid_sets: Sequence[str] | None) -> str:
    cleaned = [str(s).strip() for s in (avoid_sets or ()) if str(s).strip()]
    if not cleaned:
        return ""
    return (
        "\nROTAÇÃO DE SETS DO CANAL — NÃO USE os sets abaixo (foram usados nos vídeos recentes; "
        "escolha um dos outros sets disponíveis):\n- Evitar: "
        + ", ".join(dict.fromkeys(cleaned))
        + "\n"
    )


def _pick_replacement_set(avoided_name: str, candidates: list[SetManifest], orig_manifest: SetManifest | None) -> SetManifest:
    if not candidates:
        raise Scene3DError(f"Sem alternativa ao set evitado '{avoided_name}'.")
    orig_tags = set(orig_manifest.tags) if orig_manifest else set()

    def _score(m: SetManifest) -> tuple[int, str]:
        return (-len(orig_tags.intersection(m.tags)), m.name)

    return sorted(candidates, key=_score)[0]


def _remap_avoided_scenes(
    normalized: dict[str, Any],
    avoid_set_names: set[str],
    *,
    sets_root: Path | None = None,
) -> dict[str, Any]:
    """Substitui deterministicamente sets evitados quando o reparo ainda insiste neles."""
    names = discover_sets(sets_root)
    manifests: dict[str, SetManifest] = {
        n: load_set_manifest(resolve_set_dir(n, sets_root=sets_root))
        for n in names
    }
    candidates = [m for n, m in manifests.items() if n not in avoid_set_names]
    if not candidates:
        return normalized

    out = dict(normalized)
    remapped: list[dict[str, Any]] = []
    for raw_sc in out.get("cenas") or []:
        if not isinstance(raw_sc, dict):
            remapped.append(raw_sc)
            continue
        sc = dict(raw_sc)
        set_name = str(sc.get("set") or "").strip()
        if set_name not in avoid_set_names:
            remapped.append(sc)
            continue
        target = _pick_replacement_set(set_name, candidates, manifests.get(set_name))
        sc["set"] = target.name
        if sc.get("luz") not in target.presets_luz:
            sc["luz"] = target.luz_padrao
        if sc.get("variacao") and sc["variacao"] not in target.variacoes:
            sc.pop("variacao", None)

        marca_names = list(target.marcas.keys())
        default_marca = "centro" if "centro" in target.marcas else marca_names[0]
        cam_names = list(target.cameras.keys())
        default_cam = "aberto" if "aberto" in target.cameras else cam_names[0]

        if isinstance(sc.get("cameras"), list):
            new_cams = []
            for cam in sc["cameras"]:
                if not isinstance(cam, dict):
                    new_cams.append(cam)
                    continue
                c = dict(cam)
                preset = c.get("preset")
                if preset not in target.cameras:
                    if isinstance(preset, str) and preset.startswith("close_"):
                        c["preset"] = next((k for k in cam_names if k.startswith("close_")), default_cam)
                    else:
                        c["preset"] = default_cam
                new_cams.append(c)
            sc["cameras"] = new_cams

        if isinstance(sc.get("personagens"), list):
            new_chars = []
            for idx_c, ch in enumerate(sc["personagens"]):
                if not isinstance(ch, dict):
                    new_chars.append(ch)
                    continue
                cc = dict(ch)
                if cc.get("marca") not in target.marcas:
                    cc["marca"] = marca_names[idx_c % len(marca_names)]
                if isinstance(cc.get("movimentos"), list):
                    for mv in cc["movimentos"]:
                        if isinstance(mv, dict) and mv.get("marca") not in target.marcas:
                            mv["marca"] = default_marca
                new_chars.append(cc)
            sc["personagens"] = new_chars

        if isinstance(sc.get("objetos"), list):
            new_objs = []
            for obj in sc["objetos"]:
                if not isinstance(obj, dict):
                    new_objs.append(obj)
                    continue
                oo = dict(obj)
                anexo = oo.get("anexo")
                if isinstance(anexo, dict) and "marca" in anexo and anexo["marca"] not in target.marcas:
                    oo["anexo"] = {**anexo, "marca": default_marca}
                new_objs.append(oo)
            sc["objetos"] = new_objs

        _fix_close_shots(sc)
        remapped.append(sc)
    out["cenas"] = remapped
    return out


def enforce_director_rules(
    data: dict[str, Any],
    *,
    durations: list[float],
    title: str,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    avoid_sets: Sequence[str] | None = None,
    sets_root: Path | None = None,
) -> dict[str, Any]:
    """Every rewrite of a project (director, QA repair) goes through the same rules: exact narration
    timing, fallback cast, close-up framing, no overlapping actions and no recently used sets."""
    out = _normalize_directed_project(data, durations=durations, title=title, width=width, height=height, fps=fps)
    all_sets = discover_sets(sets_root)
    avoid = {str(x).strip() for x in (avoid_sets or ()) if str(x).strip()}
    if avoid and any(x not in avoid for x in all_sets):
        out = _remap_avoided_scenes(out, avoid, sets_root=sets_root)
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
    avoid_sets: Sequence[str] | None = None,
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
    all_sets = discover_sets(sets_root)
    raw_avoid = {str(s).strip() for s in (avoid_sets or ()) if str(s).strip()}
    allowed_sets = [s for s in all_sets if s not in raw_avoid]
    active_avoid = raw_avoid if allowed_sets else set()
    avoid_rule = _format_avoid_rule(sorted(active_avoid))

    prompt = DIRECTOR_PROMPT.format(
        channel=channel_name or "Canal",
        niche=niche or "histórias curtas",
        sets_catalog=sets_catalog,
        avoid_rule=avoid_rule,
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
    avoid_fallback: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            parsed = extract_json_object(last_raw)
            normalized = _normalize_directed_project(
                parsed, durations=durations, title=title, width=width, height=height, fps=fps
            )
            if attempt == 1 and active_avoid:
                normalized = _remap_avoided_scenes(normalized, active_avoid, sets_root=sets_root)
            spec = load_project_data(normalized, base_dir=base_dir, sets_root=sets_root)
            if attempt == 0 and active_avoid:
                used_avoided = [sc.set_name for sc in spec.cenas if sc.set_name in active_avoid]
                if used_avoided:
                    avoid_fallback = normalized
                    raise Scene3DError(
                        f"Set(s) recente(s) do canal deve(m) ser evitado(s): {', '.join(dict.fromkeys(used_avoided))}. "
                        f"Escolha entre: {', '.join(allowed_sets)}."
                    )
            return normalized, spec
        except (ValueError, Scene3DError) as exc:
            if attempt == 1:
                if avoid_fallback is not None and active_avoid:
                    remapped = _remap_avoided_scenes(avoid_fallback, active_avoid, sets_root=sets_root)
                    remapped_spec = load_project_data(remapped, base_dir=base_dir, sets_root=sets_root)
                    return remapped, remapped_spec
                raise Scene3DError(f"JSON Cena 3D inválido após reparo: {exc}") from exc
            fixer = repair_fn or ask_fn
            repair_prompt = REPAIR_PROMPT.format(
                error=str(exc),
                sets_catalog=sets_catalog,
                avoid_rule=avoid_rule,
                valid_options=valid_options,
                json=last_raw[:24000],
            )
            last_raw = await fixer(repair_prompt)

    raise AssertionError("inalcançável")
