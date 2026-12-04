"""Etapas do Short animado (motion graphics 2D/2.5D): pesquisa, storyboard, assets, preview, qualidade e render.

A IA dirige (pesquisa, roteiro, storyboard em JSON, revisão); a engine desenha. Cada etapa grava o resultado no
job e no diretório dele, então uma produção interrompida retoma sem refazer o que já ficou pronto.
"""

from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

from .. import config, render, sound
from ..motion import catalog, physics, prompts, schema, svgmake
from ..motion import render as motion
from ..providers import ProviderError, llm
from .core import Ctx
from . import animated_e25d as e25
from . import animated_scene3d as c3d
from .media import cover_seconds, default_cover_text

EXAMPLE = config.ROOT / "docs" / "motion" / "examples" / "ar-condicionado.json"


def _opts(c: Ctx) -> dict:
    return c.ch.get("animated") or {}


def _compact(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def storyboard_path(c: Ctx) -> Path:
    return c.dir / "storyboard.json"


def load_storyboard(c: Ctx) -> dict:
    return json.loads(storyboard_path(c).read_text(encoding="utf-8"))


def save_storyboard(c: Ctx, data: dict) -> None:
    storyboard_path(c).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    c.save(storyboard={"file": str(storyboard_path(c)), "scenes": len(data["scenes"]), "saved_at": time.time(),
                       "schema_version": schema.SCHEMA_VERSION})


def _timings(c: Ctx) -> list[list[dict]]:
    return json.loads((c.dir / "timings.json").read_text())


def prepared_spec(c: Ctx) -> tuple[dict, list[str]]:
    data = load_storyboard(c)
    spec, warnings = motion.prepare(data, _timings(c), c.data["durations"])
    cap = _opts(c)
    spec["captions"]["enabled"] = cap.get("captions", True)
    spec["captions"]["max_words"] = int(cap.get("caption_words") or 3)
    return spec, warnings


# ------------------------------------------------------------------ pesquisa
async def stage_pesquisa(c: Ctx) -> None:
    # o canal pode trocar a pesquisa (ex.: passagem bíblica em vez de física); mesmo formato de resposta
    prompt = c.fmt(c.ch["prompts"].get("animated_research") or prompts.RESEARCH_PROMPT)
    out = llm.extract_json(await c.text("ideia", prompt))
    facts = [f for f in out.get("facts") or [] if isinstance(f, dict) and f.get("claim")][:12]
    kinds = {"verified", "calculation", "estimate", "illustrative"}
    for f in facts:
        if f.get("kind") not in kinds:
            f["kind"] = "estimate"
    research = {"question": str(out.get("question") or "")[:300], "facts": facts,
                "safety": str(out.get("safety") or "")[:300], "avoid": [str(x)[:200] for x in out.get("avoid") or []][:6]}
    c.save(research=research)
    by = {k: sum(1 for f in facts if f["kind"] == k) for k in kinds}
    c.log(f"Pesquisa: {len(facts)} fatos ({by['verified']} verificados, {by['calculation']} cálculos, "
          f"{by['estimate']} estimativas)")


def research_brief(c: Ctx) -> str:
    r = c.data.get("research") or {}
    if not r.get("facts"):
        return ""
    lines = [f"- [{f['kind']}] {f['claim']}" + (f" ({f['assumptions']})" if f.get("assumptions") else "")
             for f in r["facts"]]
    extra = []
    if r.get("safety"):
        extra.append(f"Orientação prática: {r['safety']}")
    if r.get("avoid"):
        extra.append("Não afirmar: " + "; ".join(r["avoid"]))
    return "\n\nFATOS DA PESQUISA (use só estes números):\n" + "\n".join(lines + extra)


# ------------------------------------------------------------------ storyboard
def _scenes_brief(c: Ctx) -> str:
    timings = _timings(c)
    out = []
    for i, (sc, dur, words) in enumerate(zip(c.data["script"]["scenes"], c.data["durations"], timings)):
        said = " ".join(f"{w['text']}({w['start']:.2f})" for w in words)
        cues = "; ".join(f"{sfx['word']} → {sfx['sound']}" for sfx in sc.get("sfx") or []
                         if isinstance(sfx, dict) and sfx.get("word") and sfx.get("sound"))
        out.append(f"Cena {i + 1} — {dur:.2f} s\nNarração: {sc['narration']}\nVisual pedido: {sc.get('visual', '')}\n"
                   f"Palavras: {said}" + (f"\nEfeitos sonoros na fala: {cues}" if cues else ""))
    return "\n\n".join(out)


def _fit_timing(data: dict, durations: list[float]) -> None:
    """Início e fim das cenas vêm da narração, não do que a IA escreveu."""
    offset = 0.0
    for i, (sc, d) in enumerate(zip(data.get("scenes") or [], durations)):
        sc["start"], sc["end"] = round(offset, 3), round(offset + d, 3)
        sc["id"] = re.sub(r"[^a-z0-9_]", "_", str(sc.get("id") or f"s{i + 1}").lower())[:40] or f"s{i + 1}"
        offset += d


async def stage_storyboard(c: Ctx) -> None:
    if e25.enabled(c):
        return await e25.stage_storyboard(c)
    if c3d.enabled(c):
        return await c3d.stage_storyboard(c)
    durations = c.data["durations"]
    example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    accent = _opts(c).get("accent") or c.ch["video"].get("highlight_color") or "#F97316"
    facts = (c.data.get("research") or {}).get("facts") or []
    prompt = prompts.STORYBOARD_PROMPT.format(
        catalog=catalog.prompt_catalog() + _assets_hint(c), fields=schema.field_guide(), scenes=_scenes_brief(c), facts=_compact(facts) if facts else "(sem fatos)",
        example=_compact(example["scenes"][2]), accent=accent, n=len(durations), language=c.ch.get("language"))
    c.detail("dirigindo as cenas")
    data = llm.extract_json(await c.text("roteiro", prompt))
    if len(data.get("scenes") or []) != len(durations):
        raise ProviderError(f"O storyboard veio com {len(data.get('scenes') or [])} cenas; o roteiro tem {len(durations)}")
    _fit_timing(data, durations)
    for attempt in range(3):
        # erros mecânicos (faixa, inteiro, opção, tipo) se consertam sem IA; só o resto volta para correção
        data, fixes = schema.repair(data)
        if fixes:
            c.log(f"Storyboard: {len(fixes)} ajuste(s) automático(s): " + "; ".join(fixes[:8])
                  + (f" (+{len(fixes) - 8})" if len(fixes) > 8 else ""))
        try:
            video = schema.validate(data)
            break
        except schema.ValidationError as exc:
            if attempt == 2:
                raise ProviderError("Storyboard inválido depois de 2 correções:\n" + schema.errors_text(exc))
            c.log(f"Storyboard inválido, pedindo correção ({len(exc.errors())} erros):\n"
                  + schema.errors_text(exc, limit=6), "warn")
            c.detail(f"corrigindo o storyboard ({attempt + 1})")
            data = llm.extract_json(await c.text("critica", prompts.FIX_PROMPT.format(
                errors=schema.errors_text(exc), json=_compact(data))))
            _fit_timing(data, durations)
    data = video.model_dump(by_alias=True, exclude_none=True)
    # cores e formato de número do canal valem sobre o que a IA escreveu
    opts = _opts(c)
    theme = data.setdefault("theme", {})
    if opts.get("accent"):
        theme["accent"] = opts["accent"]
    for key in ("accent2", "locale"):
        if opts.get(key):
            theme[key] = opts[key]
    data["facts"] = facts + physics.fall_facts(video)
    data["title"] = c.data["script"].get("title") or data.get("title") or ""
    save_storyboard(c, data)
    _, warnings = prepared_spec(c)
    for w in warnings:
        c.log(w, "warn")
    c.save(assets={**(c.data.get("assets") or {}), "catalog": catalog.usage_report(video),
                   "characters": {ch.id: ch.look.model_dump() for ch in video.characters}})
    n_actions = sum(len(el.actions) for s in video.scenes for el in [*s.characters, *s.objects])
    c.log(f"Storyboard: {len(video.scenes)} cenas, {len(video.characters)} personagens, {n_actions} ações, "
          f"{sum(len(s.overlays) for s in video.scenes)} informativos")


# ------------------------------------------------------------------ assets
def _script_brief(c: Ctx) -> str:
    return "\n".join(f"Cena {i + 1}: {sc.get('narration', '')}\n  Visual: {sc.get('visual', '')}"
                     for i, sc in enumerate(c.data["script"]["scenes"]))


async def _draw_svg(c: Ctx, item: dict, tmp: Path) -> tuple[str, list[str], tuple[float, float]] | None:
    """Pede o SVG à IA, limpa, confere renderizando em 2.5D (com revisão por imagem quando o revisor vê imagem)."""
    w, h = item["size_m"]
    vw = 400 if w >= h else round(400 * w / h)
    vh = 400 if h >= w else round(400 * h / w)
    fix = ""
    can_see = c.ch["models"]["critica"].get("provider") == "codex" and motion.available()
    for attempt in range(3):
        prompt = prompts.SVG_PROMPT.format(label=item["label"], description=item["description"], vw=vw, vh=vh,
                                           fix=f"\nCorrija nesta versão: {fix}\n" if fix else "")
        try:
            out = llm.extract_json(await c.text("roteiro", prompt))
            svg, size = svgmake.sanitize(str(out.get("svg") or ""))
        except (ValueError, svgmake.SvgError, ProviderError) as e:
            fix = f"o SVG anterior foi recusado ({e})"
            c.log(f"SVG de {item['label']} recusado: {e}", "warn")
            continue
        tint = svgmake.tints(svg, str(out.get("main_color") or ""), str(out.get("shade_color") or ""))
        if not can_see or attempt == 2:
            return svg, tint, size
        still = tmp / f"{item['id']}-{attempt}.jpg"
        spec = {"upm": 200, "captions": {"enabled": False, "words": []},
                "svg_assets": {"check": {"svg": svg, "size": [1, size[1] / size[0]], "tint": tint}},
                "scenes": [{"id": "a", "start": 0, "end": 1, "environment": {"type": "studio", "color": "#E8EDF3"},
                            "camera": {"start": {"x": 0, "height": 1, "zoom": 1.6}},
                            "objects": [{"id": "o", "asset": "check", "height": 1 - 0.5 * size[1] / size[0],
                                         "scale": 1, "shadow": False}]}]}
        try:
            await motion.still(spec, 0.5, still, 720, 720)
            review = llm.extract_json(await c.text("critica", prompts.SVG_QA_PROMPT.format(
                label=item["label"], description=item["description"]), image=still))
        except (ProviderError, ValueError) as e:
            c.log(f"Não deu para revisar o SVG de {item['label']}: {e}", "warn")
            return svg, tint, size
        if review.get("ok") is not False:
            return svg, tint, size
        fix = str(review.get("fix") or "deixe o objeto mais reconhecível")[:300]
        c.log(f"SVG de {item['label']} refeito: {fix}")
    return None


async def stage_assets(c: Ctx) -> None:
    if e25.enabled(c):
        c.log("Objetos 2.5D: o 2.5DEngine desenha o cenário na própria cena")
        return
    if c3d.enabled(c):
        c.log("Sets 3D: usando manifestos em assets/sets/")
        return
    """Depois do roteiro: confere se os objetos 2.5D do catálogo bastam e cria os SVGs que faltam."""
    opts = _opts(c)
    max_new = int(opts.get("svg_max_new", 4)) if opts.get("svg_create", True) else 0
    c.detail("conferindo o catálogo de objetos")
    plan = llm.extract_json(await c.text("roteiro", prompts.ASSET_PLAN_PROMPT.format(
        script=_script_brief(c), catalog=svgmake.plan_catalog(), max_new=max(max_new, 0))))
    known = set(catalog.asset_ids())
    reuse = [r for r in plan.get("reuse") or [] if isinstance(r, dict) and r.get("asset") in known]
    wanted = [n for n in plan.get("new") or [] if isinstance(n, dict) and n.get("label") and n.get("description")]
    created, failed = [], []
    tmp = c.dir / "svg-check"
    tmp.mkdir(exist_ok=True)
    for item in wanted[:max_new]:
        try:
            w, h = (float(v) for v in item.get("size_m") or (0.5, 0.5))
        except (TypeError, ValueError):
            w, h = 0.5, 0.5
        item = {**item, "id": svgmake.free_id(str(item.get("id") or item["label"])),
                "label": str(item["label"])[:60], "description": str(item["description"])[:600],
                "size_m": [min(max(w, 0.01), 20), min(max(h, 0.01), 20)]}
        c.detail(f"desenhando {item['label']}")
        drawn = await _draw_svg(c, item, tmp)
        if not drawn:
            failed.append(item["label"])
            continue
        svg, tint, (vw, vh) = drawn
        width = item["size_m"][0]
        tags = [str(t)[:30] for t in item.get("tags") or []][:5] or [item["label"]]
        entry = svgmake.save(item["id"], svg, {
            "category": str(item.get("category") or "objects/ai")[:40], "tags": tags,
            "size_m": [round(width, 3), round(width * vh / vw, 3)], "tint": tint,
            "license": "gerado pela IA no ShortPipeline", "label": item["label"]})
        created.append({"id": entry["id"], "label": item["label"], "size_m": entry["size_m"]})
    c.save(assets={"reuse": reuse, "new": created, "failed": failed})
    msg = f"Objetos 2.5D: {len(reuse)} do catálogo"
    if created:
        msg += "; criados " + ", ".join(f"{a['label']} ({a['id']})" for a in created)
    if failed:
        msg += "; não deu para criar " + ", ".join(failed)
    if len(wanted) > max_new:
        msg += f"; {len(wanted) - max_new} pedido(s) acima do limite ignorados"
    c.log(msg, "warn" if failed else "info")


def _assets_hint(c: Ctx) -> str:
    a = c.data.get("assets") or {}
    lines = [f"- {r['need']}: use {r['asset']}" for r in a.get("reuse") or [] if r.get("need")]
    lines += [f"- {n['label']}: use {n['id']} (criado para este vídeo)" for n in a.get("new") or []]
    return ("\n\nOBJETOS ESCOLHIDOS PARA ESTE ROTEIRO\n" + "\n".join(lines)) if lines else ""


async def _render_preview(c: Ctx, only: set[str] | None = None) -> Path:
    spec, _ = prepared_spec(c)
    p = motion.PREVIEW
    t0 = time.time()
    parts = await motion.render_scenes(spec, c.dir / "motion" / "preview", width=p["width"], height=p["height"],
                                       fps=p["fps"], quality=p["quality"], only=only, log=c.detail)
    silent = c.dir / "motion" / "preview-silent.mp4"
    await motion.concat(parts, silent)
    out = c.dir / "preview.mp4"
    mix = (c.data.get("sound") or {}).get("mix")
    await render.mux_animation(silent, c.dir / "narration.wav", c.ch["video"], c.channel_id, out,
                               total=sum(c.data["durations"]), sfx=Path(mix) if mix else None, music=None)
    c.save(preview=str(out))
    c.log(f"Preview pronto em {time.time() - t0:.0f} s ({p['width']}×{p['height']}, {p['fps']} fps)")
    return out


async def stage_preview(c: Ctx) -> None:
    if e25.enabled(c):
        return await e25.stage_preview(c)
    if c3d.enabled(c):
        return await c3d.stage_preview(c)
    if not motion.available():
        raise ProviderError("Engine de animação indisponível. Execute npm ci e npm run build em motion-canvas.")
    await _render_preview(c)


# ------------------------------------------------------------------ qualidade
async def _freezes(video: Path) -> list[tuple[float, float]]:
    from ..providers import run
    code, _, err = await run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf",
                              "freezedetect=n=0.002:d=1.6", "-map", "0:v", "-f", "null", "-"], timeout=300)
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", err or "")]
    durs = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", err or "")]
    return list(zip(starts, durs))


def auto_checks(video: schema.Video, freezes: list[tuple[float, float]]) -> list[dict]:
    issues = []
    for sc in video.scenes:
        moving = any(el.actions for el in [*sc.characters, *sc.objects]) or sc.camera.moves
        if sc.layer_3d:
            moving = moving or sc.layer_3d.orbit or any(any(obj.spin) or obj.reveal for obj in sc.layer_3d.objects)
        if not moving:
            issues.append({"scene": sc.id, "problem": "cena sem nenhum movimento (personagem, objeto ou câmera)"})
        for o in sc.overlays:
            if o.type == "callout" and o.text and len(o.text) > 60:
                issues.append({"scene": sc.id, "problem": f"balão longo demais ({len(o.text)} caracteres)"})
        if re.search(r"\d", sc.narration) and not sc.overlays:
            issues.append({"scene": sc.id, "problem": "a narração diz um número que não aparece na tela"})
    for start, dur in freezes:
        sc = next((s for s in video.scenes if s.start <= start + 0.05 < s.end), video.scenes[-1])
        issues.append({"scene": sc.id, "problem": f"{dur:.1f} s sem mudança na imagem (a partir de {start:.1f} s)"})
    return issues


def _summary(video: schema.Video) -> str:
    lines = []
    for sc in video.scenes:
        acts = lambda els, key: ", ".join(f"{getattr(e, key)}({'/'.join(a.type for a in e.actions) or 'parado'})" for e in els)
        shapes = ", ".join(obj.shape for obj in sc.layer_3d.objects) if sc.layer_3d else "-"
        lines.append(
            f"{sc.id} [{sc.end - sc.start:.1f}s, entra {sc.enter.type}] \"{sc.narration[:160]}\" | cenário {sc.environment.type}"
            f" | pessoas {acts(sc.characters, 'ref') or '-'} | objetos {acts(sc.objects, 'id') or '-'} | 3D {shapes}"
            f" | câmera {', '.join(m.type + (f'({m.target})' if m.target else '') for m in sc.camera.moves) or 'fixa'}"
            f" | informativos {', '.join(o.type + (f':{o.text}' if o.text else '') for o in sc.overlays) or '-'}"
            f" | efeitos {', '.join(e.type for e in sc.effects) or '-'}")
    return "\n".join(lines)


def _review_samples(spec: dict, fps: int) -> list[tuple[int, str]]:
    """Dá prioridade à abertura e aos cortes, dentro do limite da folha de contato."""
    opening = {}
    cuts = []
    context = {}
    total = round(spec["scenes"][-1]["end"] * fps)
    for sc in spec["scenes"]:
        first = math.ceil(sc["start"] * fps - 1e-6)
        stop = min(total, math.ceil(sc["end"] * fps - 1e-6))
        if stop <= first:
            continue
        duration = sc["end"] - sc["start"]
        if not opening:
            opening[min(stop - 1, first + round(0.6 * fps))] = sc["id"]
        opening[first] = sc["id"]
        context[min(stop - 1, round((sc["start"] + 0.55 * duration) * fps))] = sc["id"]
        context[stop - 1] = sc["id"]
        # A câmera de uma cena com time_warp usa o relógio da simulação.
        if sc.get("time_warp"):
            continue
        for move in (sc.get("camera") or {}).get("moves") or []:
            cut = math.ceil((sc["start"] + (move.get("start") or 0)) * fps - 1e-6)
            if move["type"] == "cut" and first < cut < stop:
                cuts.append({cut - 1: sc["id"], cut: sc["id"]})
    if len(opening) > 24:
        frames = sorted(opening.items())
        return [frames[round(i * (len(frames) - 1) / 23)] for i in range(24)]
    if not opening:
        return [(0, spec["scenes"][0]["id"])]

    samples = dict(opening)
    for pair in sorted(cuts, key=min):
        if len(samples | pair) <= 24:
            samples.update(pair)
    for frame, scene in sorted(context.items()):
        if len(samples) == 24:
            break
        samples.setdefault(frame, scene)
    return sorted(samples.items())


async def _review_frames(spec: dict, preview: Path, output: Path) -> str:
    """Extrai do preview os quadros que correspondem ao tempo real da narração."""
    fps = motion.PREVIEW["fps"]
    frames = _review_samples(spec, fps)
    cols = min(4, len(frames))
    rows = (len(frames) + cols - 1) // cols
    select = "+".join(f"eq(n,{frame})" for frame, _ in frames)
    sheet = f"select='{select}',scale=216:384,tile={cols}x{rows}:nb_frames={len(frames)}:padding=4"
    await render.ffmpeg(["-i", str(preview), "-an", "-vf", sheet, "-frames:v", "1",
                         "-update", "1", "-q:v", "3", str(output)], timeout=90)
    return ", ".join(f"{sc} ({frame / fps:.2f}s)" for frame, sc in frames)


async def stage_qualidade(c: Ctx) -> None:
    if e25.enabled(c):
        return await e25.stage_qualidade(c)
    if c3d.enabled(c):
        return await c3d.stage_qualidade(c)
    opts = _opts(c)
    video = schema.validate(load_storyboard(c))
    preview = Path(c.data.get("preview") or c.dir / "preview.mp4")
    freezes = await _freezes(preview) if preview.is_file() else []
    issues = auto_checks(video, freezes)
    for i in issues:
        c.log(f"Checagem: cena {i['scene']}: {i['problem']}", "warn")
    report = {"auto": issues, "score": None, "visual_reviewed": False, "ai": [], "fixed": []}
    if opts.get("ai_review", True):
        image = None
        visual = ""
        model = c.ch["models"]["critica"]
        if preview.is_file() and "codex" in (model.get("provider"), model.get("fallback_provider")):
            sheet = c.dir / "motion" / "review-frames.jpg"
            try:
                spec, _ = prepared_spec(c)
                order = await _review_frames(spec, preview, sheet)
                if sheet.is_file():
                    image = sheet
                    visual = ("Se houver imagem anexa, use os quadros para avaliar enquadramento, legibilidade e "
                              "colisões de texto. A ordem é da esquerda para a direita, de cima para baixo: " + order)
            except (ProviderError, TimeoutError) as e:
                c.log(f"Quadros para revisão indisponíveis: {e}", "warn")
        try:
            options = {"image": image} if image is not None else {}
            out = llm.extract_json(await c.text("critica", prompts.QA_PROMPT.format(
                checks="\n".join(f"- {i['scene']}: {i['problem']}" for i in issues) or "(nada encontrado)",
                summary=_summary(video), visual=visual), **options))
            score = out.get("score")
            report["score"] = int(score) if type(score) in (int, float) and 0 <= score <= 10 else None
            report["visual_reviewed"] = image is not None
            report["ai"] = [i for i in out.get("issues") or [] if isinstance(i, dict) and i.get("scene")][:3]
            c.log(f"Qualidade: nota {report['score']}/10" + (
                f" — {'; '.join(i.get('problem', '') for i in report['ai'])}" if report["ai"] else ""))
        except ProviderError as e:
            c.log(f"Revisão de qualidade pela IA falhou, seguindo: {e}", "warn")
    min_score = int(opts.get("min_score") or 7)
    if report["score"] is not None and report["score"] < min_score and report["ai"]:
        data = load_storyboard(c)
        changed = set()
        for issue in report["ai"][:2]:
            idx = next((k for k, s in enumerate(data["scenes"]) if s["id"] == issue["scene"]), None)
            if idx is None:
                continue
            c.detail(f"refazendo a cena {issue['scene']}")
            try:
                scene = llm.extract_json(await c.text("roteiro", prompts.SCENE_FIX_PROMPT.format(
                    catalog=catalog.prompt_catalog(), problem=issue.get("problem", ""), fix=issue.get("fix", ""),
                    where=issue.get("where", ""), keep=issue.get("keep", ""),
                    scene=_compact(data["scenes"][idx]))))
                old = data["scenes"][idx]
                trial = None
                for attempt in range(2):
                    scene.update(id=old["id"], start=old["start"], end=old["end"], narration=old.get("narration", ""))
                    trial = {**data, "scenes": [*data["scenes"][:idx], scene, *data["scenes"][idx + 1:]]}
                    trial, fixes = schema.repair(trial)  # erros mecânicos não derrubam a correção da cena
                    if fixes:
                        c.log(f"Cena {old['id']}: {len(fixes)} ajuste(s) automático(s): " + "; ".join(fixes[:5]))
                    try:
                        trial = schema.validate(trial).model_dump(by_alias=True, exclude_none=True)
                        break
                    except schema.ValidationError as exc:
                        if attempt:
                            raise
                        scene = llm.extract_json(await c.text("critica", prompts.FIX_PROMPT.format(
                            errors=schema.errors_text(exc), json=_compact(scene))))
                trial["facts"] = data.get("facts") or []
            except (ProviderError, schema.ValidationError) as e:
                c.log(f"Correção da cena {issue['scene']} descartada: {str(e)[:200]}", "warn")
                continue
            data = trial
            changed.add(old["id"])
        if changed:
            save_storyboard(c, data)
            report["fixed"] = sorted(changed)
            c.log(f"Cenas refeitas pela qualidade: {', '.join(sorted(changed))}")
            await _render_preview(c, only=changed | {s["id"] for s in data["scenes"]})
    c.save(qa=report)


# ------------------------------------------------------------------ render final
async def render_final(c: Ctx, log) -> None:
    if e25.enabled(c):
        return await e25.render_final(c, log)
    if c3d.enabled(c):
        return await c3d.render_final(c, log)
    spec, _ = prepared_spec(c)
    t0 = time.time()
    parts = await motion.render_scenes(spec, c.dir / "motion" / "final", width=1080, height=1920, fps=render.FPS,
                                       quality=0.92, concurrency=2, log=log)
    silent = c.dir / "motion" / "final-silent.mp4"
    await motion.concat(parts, silent)
    log(f"Animação renderizada em {time.time() - t0:.0f} s")
    total = sum(c.data["durations"])
    snd = c.data.get("sound") or {}
    if (snd.get("events") or snd.get("beds")) and snd.get("mix_version") != sound.MIX_VERSION:
        snd = await sound.remix_saved(snd, total, c.dir / "sfx.wav", c.creative().get("ambience_volume"))
        c.save(sound=snd)
    sfx = Path(snd["mix"]) if snd.get("mix") and Path(snd["mix"]).exists() else None
    music = render.pick_music(c.channel_id, c.data["script"].get("music"))
    log(f"Música: {music.name}" if music else "Sem música de fundo")
    # capa: um quadro da própria animação com o texto de capa por cima; todo short abre com ela
    cov = c.ch.get("cover") or {}
    cdir = c.dir / "cover"
    cdir.mkdir(exist_ok=True)
    bg = cdir / "frame.jpg"
    t = spec.get("cover_time")
    if t is None or not 0 <= float(t) < total:
        t = min(total - 0.1, spec["scenes"][0]["end"] * 0.6)
    await motion.still({**spec, "captions": {**spec["captions"], "enabled": False}}, float(t), bg)
    script = c.data["script"]
    text = (c.data.get("cover_text_override") or script.get("cover_text") or default_cover_text(script)).strip() \
        if cov.get("text_enabled", True) else ""
    png, jpg = cdir / "cover.png", cdir / "cover.jpg"
    await render.build_cover(bg, text, dict(cov), png, jpg, c.frame)
    c.save(cover={"image": str(png), "jpg": str(jpg), "bg": str(bg), "text": text})
    out = c.dir / "final.mp4"
    await render.mux_animation(silent, c.dir / "narration.wav", c.ch["video"], c.channel_id, out, total=total,
                               sfx=sfx, beats=snd.get("beats") or [], music=music,
                               cover=png, cover_seconds=cover_seconds(c))
