"""Short animado desenhado pelo 2.5DEngine (canal com animated.engine = "engine25d").

A IA define o elenco e o visual do vídeo, depois escreve, para cada cena, um programa Python que gera o JSON da cena
no formato do motor. O motor confere e renderiza cada cena; aqui juntamos as cenas, queimamos a legenda e mixamos o
som como no short animado comum. Cada cena fica em `e25d/sNN.py` e `e25d/sNN.json`, então uma produção interrompida
retoma sem refazer as cenas prontas.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from pathlib import Path

from .. import config, render, sound
from ..motion import e25d
from ..motion import e25d_prompts as prompts
from ..motion import render as motion
from ..providers import ProviderError, llm, run
from .core import Ctx
from .media import cover_seconds, default_cover_text

PREVIEW_SIDE, PREVIEW_FPS = 960, 15
LLM_TIMEOUT = 900


def enabled(c: Ctx) -> bool:
    return (c.ch.get("animated") or {}).get("engine") == "engine25d"


def _dir(c: Ctx) -> Path:
    d = c.dir / "e25d"
    d.mkdir(exist_ok=True)
    return d


def _timings(c: Ctx) -> list[list[dict]]:
    return json.loads((c.dir / "timings.json").read_text())


def _scene_file(c: Ctx, i: int) -> Path:
    return _dir(c) / f"s{i + 1:02d}.json"


def _code(text: str) -> str:
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


async def _run_program(code: str, folder: Path, name: str) -> dict:
    """Roda o programa da IA isolado (python -I, pasta própria, tempo limitado) e lê o JSON impresso."""
    src = folder / f"{name}.py"
    src.write_text(code, encoding="utf-8")
    try:
        rc, out, err = await run([sys.executable, "-I", src.name], cwd=folder, timeout=90)
    except asyncio.TimeoutError:
        raise ValueError("o programa passou de 90 s; gere menos formas ou laços menores")
    if rc != 0:
        raise ValueError(f"o programa terminou com erro:\n{err.strip()[-1500:]}")
    start = out.find("{")
    if start < 0:
        raise ValueError("o programa não imprimiu o JSON da cena")
    try:
        data = json.loads(out[start:])
    except json.JSONDecodeError as e:
        raise ValueError(f"a saída não é um JSON válido: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("layers"), list):
        raise ValueError("a cena precisa ser um objeto com a lista 'layers'")
    return data


def _bible_text(bible: dict, i: int | None = None) -> str:
    keep = {k: bible.get(k) for k in ("palette", "style_notes", "cast")}
    out = json.dumps(keep, ensure_ascii=False)
    return out


async def _bible(c: Ctx) -> dict:
    scenes = c.data["script"]["scenes"]
    script = "\n".join(f"Cena {i + 1} ({d:.1f}s): {sc.get('narration', '')}\n  Visual: {sc.get('visual', '')}"
                       for i, (sc, d) in enumerate(zip(scenes, c.data["durations"])))
    accent = (c.ch.get("animated") or {}).get("accent") or c.ch["video"].get("highlight_color") or "#FACC15"
    prompt = prompts.BIBLE_PROMPT.format(channel=c.ch.get("name") or c.channel_id, niche=c.ch.get("niche") or "",
                                         script=script, accent=accent, n=len(scenes))
    bible = llm.extract_json(await c.text("roteiro", prompt, timeout=LLM_TIMEOUT))
    plans = bible.get("scenes") or []
    if len(plans) != len(scenes):
        plans = (plans + [{}] * len(scenes))[:len(scenes)]
    bible["scenes"] = plans
    return bible


async def _build_scene(c: Ctx, i: int, bible: dict, guide: str, extra: str = "") -> Path:
    scenes = c.data["script"]["scenes"]
    sc, dur = scenes[i], c.data["durations"][i]
    words = " ".join(f"{w['text']}({w['start']:.2f})" for w in _timings(c)[i])
    prompt = prompts.SCENE_PROMPT.format(
        guide=guide, duration=dur, bible=_bible_text(bible), index=i + 1, n=len(scenes),
        narration=sc.get("narration", ""), visual=sc.get("visual", ""),
        plan=json.dumps(bible["scenes"][i], ensure_ascii=False), words=words,
        extra=f"\nCORRIJA NESTA VERSÃO: {extra}\n" if extra else "")
    folder = _dir(c)
    name = f"s{i + 1:02d}"
    code = _code(await c.text("roteiro", prompt, timeout=LLM_TIMEOUT))
    for attempt in range(3):
        try:
            data = e25d.clean(await _run_program(code, folder, name), dur, render.FPS)
            dest = _scene_file(c, i)
            trial = folder / f"{name}.trial.json"  # só vira sNN.json depois que o motor aceita
            trial.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            ok, error, _ = await e25d.check(c.cfg["providers"], trial, folder / "check", [0.1, dur / 2, dur - 0.1])
            if ok:
                trial.replace(dest)
                c.log(f"Cena {i + 1}: {len(data['layers'])} camadas, {len(data['events'])} eventos")
                return dest
            raise ValueError(f"o 2.5DEngine recusou a cena: {error}")
        except ValueError as e:
            if attempt == 2:
                raise ProviderError(f"Cena {i + 1} não ficou válida no 2.5DEngine: {e}")
            c.log(f"Cena {i + 1}: {str(e)[:300]} — pedindo correção", "warn")
            code = _code(await c.text("critica" if attempt else "roteiro",
                                      prompts.FIX_PROMPT.format(error=str(e), guide=guide, code=code),
                                      timeout=LLM_TIMEOUT))
    raise AssertionError("inalcançável")


# ------------------------------------------------------------------ storyboard (cenas no 2.5DEngine)
async def stage_storyboard(c: Ctx) -> None:
    if not e25d.available(c.cfg["providers"]):
        raise ProviderError("2.5DEngine indisponível: configure providers.engine25d.path com a pasta do motor")
    guide = e25d.guide(c.cfg["providers"])
    state = c.data.get("e25d") or {}
    bible = state.get("bible")
    if not bible or len(bible.get("scenes") or []) != len(c.data["durations"]):
        c.detail("definindo elenco e visual")
        bible = await _bible(c)
        c.save(e25d={"bible": bible})
        c.log(f"Visual: {len(bible.get('cast') or [])} personagens — {bible.get('style_notes', '')[:200]}")
    n = len(c.data["durations"])
    todo = [i for i in range(n) if not _scene_file(c, i).is_file()]
    sem = asyncio.Semaphore(9)  # cada cena é uma chamada independente à IA; todas de uma vez
    done = n - len(todo)

    async def one(i: int):
        nonlocal done
        async with sem:
            await _build_scene(c, i, bible, guide)
        done += 1
        c.detail(f"{done}/{n} cenas")

    c.detail(f"{done}/{n} cenas")
    await asyncio.gather(*(one(i) for i in todo))
    c.save(e25d={"bible": bible, "scenes": [str(_scene_file(c, i)) for i in range(n)], "saved_at": time.time()})
    c.log(f"Cenas no 2.5DEngine: {n}")


# ------------------------------------------------------------------ render
async def _render_scenes(c: Ctx, out_dir: Path, *, max_side: int | None, fps: int, concurrency: int,
                         only: set[int] | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(c.data["durations"])
    parts = [out_dir / f"s{i + 1:02d}.mp4" for i in range(n)]
    sem = asyncio.Semaphore(concurrency)
    done = 0

    async def one(i: int):
        nonlocal done
        src = _scene_file(c, i)
        if parts[i].is_file() and parts[i].stat().st_mtime > src.stat().st_mtime and (only is None or i not in only):
            done += 1
            return
        scene = json.loads(src.read_text(encoding="utf-8"))
        tmp = out_dir / f"s{i + 1:02d}.scene.json"
        tmp.write_text(json.dumps(e25d.with_fps(scene, fps), ensure_ascii=False), encoding="utf-8")
        async with sem:
            await e25d.render(c.cfg["providers"], tmp, parts[i], max_side=max_side)
        done += 1
        c.detail(f"renderizando {done}/{n} cenas")

    await asyncio.gather(*(one(i) for i in range(n)))
    return parts


def _words(c: Ctx) -> list[dict]:
    words, offset = [], 0.0
    for scene_words, d in zip(_timings(c), c.data["durations"]):
        for w in scene_words:
            words.append({"text": w["text"], "start": w["start"] + offset, "end": w["end"] + offset})
        offset += d
    return words


async def _captioned(c: Ctx, silent: Path, dest: Path, size: tuple[int, int], *,
                     caption_zones: list[dict] | None = None) -> Path:
    opts = c.ch.get("animated") or {}
    if not opts.get("captions", True):
        return silent
    ass = silent.with_suffix(".ass")
    video = {**c.ch["video"], "words_per_caption": int(opts.get("caption_words") or 3)}
    scale = size[0] / render.W
    render.build_ass(_words(c), video, ass, size,
                     size=round(int(video.get("caption_size") or 92) * scale) if scale != 1 else None,
                     caption_zones=caption_zones)
    # Trim before muxing so B-frames retain their presentation order.
    total = sum(c.data["durations"])
    await render.ffmpeg(["-i", str(silent), "-t", f"{total:.3f}", "-vf", f"ass='{ass}':fontsdir='{config.FONTS_DIR}',format=yuv420p",
                         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-an", str(dest)])
    return dest


async def _mux(c: Ctx, silent: Path, out: Path, *, music, cover: Path | None = None) -> None:
    total = sum(c.data["durations"])
    snd = c.data.get("sound") or {}
    if (snd.get("events") or snd.get("beds")) and snd.get("mix_version") != sound.MIX_VERSION:
        snd = await sound.remix_saved(snd, total, c.dir / "sfx.wav", c.creative().get("ambience_volume"))
        c.save(sound=snd)
    sfx = Path(snd["mix"]) if snd.get("mix") and Path(snd["mix"]).exists() else None
    await render.mux_animation(silent, c.dir / "narration.wav", c.ch["video"], c.channel_id, out, total=total,
                               sfx=sfx, beats=snd.get("beats") or [], music=music,
                               cover=cover, cover_seconds=cover_seconds(c))


async def render_preview(c: Ctx, only: set[int] | None = None) -> Path:
    t0 = time.time()
    folder = c.dir / "e25d" / "preview"
    parts = await _render_scenes(c, folder, max_side=PREVIEW_SIDE, fps=PREVIEW_FPS, concurrency=6, only=only)
    silent = folder / "silent.mp4"
    await motion.concat(parts, silent)
    shown = await _captioned(c, silent, folder / "captioned.mp4", (540, 960))
    out = c.dir / "preview.mp4"
    await _mux(c, shown, out, music=None)
    c.save(preview=str(out))
    c.log(f"Preview do 2.5DEngine pronto em {time.time() - t0:.0f} s")
    return out


async def stage_preview(c: Ctx) -> None:
    await render_preview(c)


# ------------------------------------------------------------------ qualidade
async def _sheet(c: Ctx, preview: Path, dest: Path) -> str:
    """Dois quadros por cena (meio e fim) numa folha só, para a revisão por imagem."""
    times, labels, offset = [], [], 0.0
    for i, d in enumerate(c.data["durations"]):
        for frac in (0.35, 0.85):
            times.append(offset + d * frac)
            labels.append(f"cena {i + 1} ({offset + d * frac:.1f}s)")
        offset += d
    times, labels = times[:24], labels[:24]
    select = "+".join(f"between(t,{t:.3f},{t + 1 / PREVIEW_FPS:.3f})" for t in times)
    cols = 4
    rows = (len(times) + cols - 1) // cols
    await render.ffmpeg(["-i", str(preview), "-an", "-vf",
                         f"select='{select}',scale=216:384,tile={cols}x{rows}:nb_frames={len(times)}:padding=4",
                         "-frames:v", "1", "-fps_mode", "vfr", "-update", "1", "-q:v", "3", str(dest)], timeout=120)
    return ", ".join(labels)


async def stage_qualidade(c: Ctx) -> None:
    opts = c.ch.get("animated") or {}
    report = {"score": None, "visual_reviewed": False, "ai": [], "fixed": []}
    preview = Path(c.data.get("preview") or c.dir / "preview.mp4")
    model = c.ch["models"]["critica"]
    if not opts.get("ai_review", True) or not preview.is_file() \
            or "codex" not in (model.get("provider"), model.get("fallback_provider")):
        c.log("Revisão por imagem desligada (precisa do codex como revisor)")
        c.save(qa=report)
        return
    sheet = c.dir / "e25d" / "review.jpg"
    try:
        order = await _sheet(c, preview, sheet)
    except ProviderError as e:
        c.log(f"Quadros para revisão indisponíveis: {e}", "warn")
        c.save(qa=report)
        return
    summary = "\n".join(f"Cena {i + 1}: {sc.get('narration', '')} | visual: {sc.get('visual', '')}"
                        for i, sc in enumerate(c.data["script"]["scenes"]))
    try:
        out = llm.extract_json(await c.text("critica", prompts.QA_PROMPT.format(order=order, summary=summary),
                                            image=sheet))
    except ProviderError as e:
        c.log(f"Revisão de qualidade falhou, seguindo: {e}", "warn")
        c.save(qa=report)
        return
    score = out.get("score")
    report["score"] = int(score) if type(score) in (int, float) and 0 <= score <= 10 else None
    report["visual_reviewed"] = True
    report["ai"] = [x for x in out.get("issues") or [] if isinstance(x, dict) and x.get("scene")][:3]
    c.log(f"Qualidade: nota {report['score']}/10" + (
        f" — {'; '.join(str(x.get('problem', '')) for x in report['ai'])}" if report["ai"] else ""))
    if report["score"] is not None and report["score"] < int(opts.get("min_score") or 7) and report["ai"]:
        bible = (c.data.get("e25d") or {}).get("bible") or {}
        guide = e25d.guide(c.cfg["providers"])
        n = len(c.data["durations"])
        changed: set[int] = set()
        picked: dict[int, dict] = {}
        for issue in report["ai"][:3]:
            try:
                i = int(issue["scene"]) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= i < n and i not in picked:
                picked[i] = issue

        async def redo(i: int, issue: dict):
            old = _scene_file(c, i)
            backup = old.with_suffix(".prev.json")
            old.replace(backup)
            try:
                await _build_scene(c, i, bible, guide, extra=f"{issue.get('problem', '')}. {issue.get('fix', '')}")
                changed.add(i)
            except ProviderError as e:
                backup.replace(old)
                c.log(f"Correção da cena {i + 1} descartada: {str(e)[:200]}", "warn")

        c.detail("refazendo as cenas " + ", ".join(str(i + 1) for i in picked))
        await asyncio.gather(*(redo(i, x) for i, x in picked.items()))  # as correções saem juntas
        if changed:
            report["fixed"] = sorted(i + 1 for i in changed)
            c.log(f"Cenas refeitas pela qualidade: {', '.join(str(i + 1) for i in sorted(changed))}")
            await render_preview(c, only=changed)
    c.save(qa=report)


# ------------------------------------------------------------------ render final
async def render_final(c: Ctx, log) -> None:
    t0 = time.time()
    folder = c.dir / "e25d" / "final"
    parts = await _render_scenes(c, folder, max_side=None, fps=render.FPS, concurrency=6)
    silent = folder / "silent.mp4"
    await motion.concat(parts, silent)
    log(f"Animação do 2.5DEngine renderizada em {time.time() - t0:.0f} s")
    total = sum(c.data["durations"])
    cov = c.ch.get("cover") or {}
    cdir = c.dir / "cover"
    cdir.mkdir(exist_ok=True)
    bg = cdir / "frame.jpg"
    t = min(total - 0.1, c.data["durations"][0] * 0.6)
    await render.ffmpeg(["-ss", f"{t:.3f}", "-i", str(silent), "-frames:v", "1", "-q:v", "2", str(bg)], timeout=60)
    shown = await _captioned(c, silent, folder / "captioned.mp4", (render.W, render.H))
    music = render.pick_music(c.channel_id, c.data["script"].get("music"))
    log(f"Música: {music.name}" if music else "Sem música de fundo")
    script = c.data["script"]
    text = (c.data.get("cover_text_override") or script.get("cover_text") or default_cover_text(script)).strip() \
        if cov.get("text_enabled", True) else ""
    png, jpg = cdir / "cover.png", cdir / "cover.jpg"
    await render.build_cover(bg, text, dict(cov), png, jpg, c.frame)
    c.save(cover={"image": str(png), "jpg": str(jpg), "bg": str(bg), "text": text})
    await _mux(c, shown, c.dir / "final.mp4", music=music, cover=png)
