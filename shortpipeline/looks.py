"""Looks de captura: como cada imagem "teria sido filmada" se fosse real.

Um look junta três coisas, todas genéricas (servem para qualquer canal):
- `prompt`: linguagem de câmera para o gerador de imagem (celular, câmera de segurança, VHS...);
- um pós-processamento no ffmpeg que imita o defeito físico daquela câmera (grão, compressão,
  aberração, data no canto);
- o jeito da câmera se mexer (`handheld`: tremor de câmera na mão; 0 = câmera fixa).

O canal escolhe quais looks a IA pode usar em `look.allowed`; o roteiro escolhe um por cena.
"""

from __future__ import annotations

import hashlib
import time

from . import config

LOOKS: dict[str, dict] = {
    "cinema": {
        "label": "Cinema (película)",
        "hint": "Plano de filme rodado em película, luz do próprio ambiente.",
        "prompt": "a real film still shot on 35mm film with a cinema camera, practical light sources only, "
                  "natural contrast, subtle film grain, slight lens softness at the edges",
        "handheld": 0.5,
    },
    "documentary": {
        "label": "Documentário",
        "hint": "Foto espontânea de fotojornalismo, sem pose.",
        "prompt": "a candid documentary photograph, photojournalism, handheld 35mm camera, available natural "
                  "light, real location, unposed people, slightly imperfect framing",
        "handheld": 1.0,
    },
    "phone": {
        "label": "Celular",
        "hint": "Foto amadora de celular: flash estourado, foco errado, enquadramento torto.",
        "prompt": "an amateur smartphone photo, slightly tilted framing, phone sensor noise, harsh direct flash "
                  "at night or flat daylight, mild motion blur, imperfect focus, unedited",
        "handheld": 1.4,
    },
    "cctv": {
        "label": "Câmera de segurança",
        "hint": "Ângulo alto de canto, grande-angular, preto e branco infravermelho.",
        "prompt": "a still frame from a security camera, mounted high in a corner looking down, wide-angle "
                  "lens distortion, low resolution, monochrome infrared night vision, video compression artifacts",
        "handheld": 0.0,
        "overlay": "cctv",
        "fps": 12,
    },
    "vhs": {
        "label": "Fita VHS",
        "hint": "Vídeo caseiro dos anos 90: cor lavada, ruído de fita, data no canto.",
        "prompt": "a still from 1990s home video shot on a VHS camcorder, soft focus, washed-out colors, "
                  "chroma bleeding, tape noise, on-camera light",
        "handheld": 1.2,
        "overlay": "vhs",
    },
    "archive": {
        "label": "Foto antiga de arquivo",
        "hint": "Fotografia antiga: desbotada, poeira, arranhões, exposição irregular.",
        "prompt": "an old archival photograph, faded film print, dust and scratches, uneven exposure, "
                  "period-accurate clothing and objects",
        "handheld": 0.0,
    },
    "trailcam": {
        "label": "Câmera de trilha",
        "hint": "Armadilha fotográfica noturna: infravermelho, granulado, faixa de dados.",
        "prompt": "a trail camera photo, infrared night shot, grainy grayscale, flash falloff into darkness, "
                  "fixed camera strapped to a tree at knee height",
        "handheld": 0.0,
        "overlay": "trailcam",
        "fps": 6,
    },
    "product": {
        "label": "Foto de produto real",
        "hint": "Objeto real fotografado numa mesa, luz de janela, poeira e marcas de uso.",
        "prompt": "a real photograph of the object in an everyday setting, shot with a DSLR, natural window "
                  "light, shallow depth of field, visible dust, fingerprints and signs of use",
        "handheld": 0.5,
    },
    "screen": {
        "label": "Tela fotografada",
        "hint": "Foto de uma tela de computador ou celular, com reflexo e moiré.",
        "prompt": "a photo of a real computer or phone screen taken with a phone, screen glare, room "
                  "reflections, slight moiré pattern, interface without readable text",
        "handheld": 0.8,
    },
    "news": {
        "label": "Foto de imprensa",
        "hint": "Foto editorial de agência de notícias, luz natural.",
        "prompt": "an editorial press photograph, news agency style, natural light, real event atmosphere, "
                  "telephoto compression",
        "handheld": 0.4,
    },
}

ANTI_AI = ("Make it look like an unretouched real photo: natural imperfections, asymmetric framing, realistic "
           "skin texture and materials. Avoid glossy CGI, airbrushed skin, perfect symmetry, oversaturated "
           "colors, readable text, logos and watermarks.")

def catalog() -> list[dict]:
    """Lista para o painel."""
    return [{"id": k, "label": v["label"], "hint": v["hint"]} for k, v in LOOKS.items()]


def settings(ch: dict) -> dict:
    return ch.get("look") or {}


def allowed(ch: dict) -> list[str]:
    opts = settings(ch)
    ids = [k for k in opts.get("allowed") or [] if k in LOOKS]
    default = opts.get("default")
    if default in LOOKS and default not in ids:
        ids.insert(0, default)
    return ids


def scene_look(ch: dict, scene: dict) -> str | None:
    """O look da cena: o escolhido pelo roteiro (se permitido no canal) ou o padrão do canal."""
    opts = settings(ch)
    if not opts.get("enabled"):
        return None
    ids = allowed(ch)
    wanted = scene.get("look")
    if wanted in LOOKS and (wanted in ids or not ids):
        return wanted
    default = opts.get("default")
    return default if default in LOOKS else (ids[0] if ids else None)


def prompt_suffix(look: str | None, style: str, photo_real: bool) -> str:
    """O que vai depois do image_prompt. Com look e `photo_real`, o estilo do canal vira só paleta e clima,
    para um estilo antigo como "illustration" ou "3D render" não brigar com a foto real."""
    if not look or look not in LOOKS:
        return f". Style: {style}" if style else ""
    out = f". Capture: {LOOKS[look]['prompt']}."
    if style:
        out += (" Color palette and mood only (ignore any medium such as illustration, painting or 3D render): "
                if photo_real else " Style: ") + style + "."
    if photo_real:
        out += " " + ANTI_AI
    return out


def render_spec(ch: dict, scene: dict, seed: str | int = 0) -> dict | None:
    """O que o render precisa saber do look da cena (ou None se o canal não usa looks)."""
    look = scene_look(ch, scene)
    if not look:
        return None
    opts = settings(ch)
    return {"id": look, "intensity": _clamp(opts.get("intensity"), 0.6),
            "handheld": LOOKS[look].get("handheld", 0.0) * _clamp(opts.get("handheld"), 1.0, 2.0),
            "seed": int(hashlib.sha1(str(seed).encode()).hexdigest()[:8], 16)}


def _clamp(value, default: float, top: float = 1.0) -> float:
    try:
        return max(0.0, min(top, float(value)))
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ ffmpeg
def _font() -> str:
    return str(config.FONTS_DIR / "Montserrat-Variable.ttf")


def _text(text: str, x: str, y: str, size: int, extra: str = "") -> str:
    return (f"drawtext=fontfile='{_font()}':text='{text}':x={x}:y={y}:fontsize={size}:"
            f"fontcolor=white@0.88:borderw=2:bordercolor=black@0.55{extra}")


def _epoch(seed: int) -> int:
    """Uma data fixa por cena, em algum lugar dos últimos anos, de madrugada (o relógio corre com o vídeo)."""
    base = int(time.time()) - 86400 * (60 + seed % 1400)
    return base - base % 86400 + 3600 * (seed % 5) + 60 * (seed % 59)


def _overlay(kind: str, frame: tuple[int, int], seed: int) -> list[str]:
    fw, fh = frame
    size = max(18, round(fw * 0.032))
    pad = round(fw * 0.045)
    clock = (r"%{pts\:gmtime\:" + str(_epoch(seed)) + r"\:%Y-%m-%d %H\\\:%M\\\:%S}")
    if kind == "cctv":
        return [_text(f"CAM {1 + seed % 8:02d}", str(pad), str(pad), size),
                _text(clock, f"w-tw-{pad}", str(pad), size),
                f"drawbox=x={pad}:y={pad + round(size * 1.6)}:w={round(size * 0.55)}:h={round(size * 0.55)}:"
                f"color=red@0.9:t=fill:enable='lt(mod(t,1),0.5)'",
                _text("REC", str(pad + round(size * 0.8)), str(pad + round(size * 1.45)), size)]
    if kind == "vhs":
        months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
        date = f"{months[seed % 12]}. {1 + seed % 28:02d} {1989 + seed % 11}"
        return [_text("PLAY", str(pad), str(pad), round(size * 1.3)),
                _text(date, str(pad), f"h-th-{pad * 2}", round(size * 1.2))]
    if kind == "trailcam":
        size = round(size * 0.85)
        bar = round(size * 2.4)
        y = f"h-{bar}+{round(bar * 0.3)}"
        return [f"drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black@0.75:t=fill",
                _text(f"CAM{1 + seed % 4}  {8 + seed % 14}°C", str(pad), y, size),
                _text(clock, f"w-tw-{pad}", y, size)]
    return []


def ffmpeg_filter(spec: dict | None, frame: tuple[int, int], fps: int) -> str:
    """Cadeia de filtros do look (aplicada a cada cena, já no tamanho final). '' se não houver look."""
    if not spec or spec.get("id") not in LOOKS:
        return ""
    look, k, seed = spec["id"], spec["intensity"], spec["seed"]
    fw, fh = frame
    grain = lambda base: f"noise=alls={max(1, round(base * (0.4 + k)))}:allf=t"  # noqa: E731
    soft = lambda f: f"scale={max(2, round(fw / f / 2) * 2)}:-2,scale={fw}:{fh}"  # noqa: E731 — perde resolução
    chain: list[str]
    if look == "cinema":
        chain = ["eq=contrast=1.04:saturation=0.92", grain(5), "vignette=PI/5"]
    elif look == "documentary":
        chain = ["eq=contrast=1.03:saturation=0.9", grain(5)]
    elif look == "phone":
        chain = [soft(1 + 0.6 * k), "unsharp=5:5:0.9", "colorbalance=rs=0.04:bs=-0.04",
                 "eq=saturation=1.08:gamma=1.04", grain(8)]
    elif look == "cctv":
        chain = ["hue=s=0", "eq=contrast=1.1:brightness=0.06:gamma=1.3", soft(2 + 1.5 * k),
                 f"lenscorrection=k1={-0.12 * k - 0.03:.3f}:k2=-0.02", grain(14), "vignette=PI/4"]
    elif look == "vhs":
        shift = max(1, round(2 + 4 * k))
        chain = [soft(1.6 + k), f"chromashift=cbh={shift}:crh={-shift}", "eq=saturation=1.2:contrast=0.92:brightness=0.03",
                 f"drawgrid=w=iw:h=4:t=1:color=black@{0.1 + 0.2 * k:.2f}", grain(10)]
    elif look == "archive":
        chain = ["colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
                 f"eq=contrast=1.08:brightness='-0.02+{0.025 * k:.3f}*sin(37*t)':eval=frame",
                 "gblur=sigma=0.7", grain(16), "vignette=PI/3.5"]
    elif look == "trailcam":
        chain = ["hue=s=0", "eq=contrast=1.05:brightness=0.08:gamma=1.45", soft(1.5 + k), grain(18), "vignette=PI/3.5"]
    elif look == "product":
        chain = ["eq=saturation=0.96", grain(3)]
    elif look == "screen":
        chain = ["gblur=sigma=0.45", "eq=contrast=0.96:brightness=0.02", grain(6)]
    else:  # news
        chain = ["eq=saturation=0.93:contrast=1.04", grain(4)]
    low_fps = LOOKS[look].get("fps")
    if low_fps and low_fps < fps:
        # a troca de fps pode comer o último quadro; o tpad repõe e o -frames:v do render corta no tamanho certo
        chain += [f"fps={low_fps}", f"fps={fps}", "tpad=stop_mode=clone:stop_duration=1"]
    chain += _overlay(LOOKS[look].get("overlay", ""), frame, seed)
    return ",".join(chain)


def handheld(amount: float, seed: int, fps: int, frame: tuple[int, int]) -> tuple[str, str]:
    """Deslocamento (x, y) do zoompan imitando câmera na mão: duas senoides lentas e uma rápida bem pequena.
    A unidade é o pixel da imagem de entrada do zoompan (o dobro do quadro final)."""
    if amount <= 0:
        return "", ""
    a = round(frame[0] * 0.012 * amount, 2)
    r = 30 / fps  # a mesma velocidade em qualquer fps
    p = seed % 97 / 10
    x = f"+{a}*(sin(on*{0.051 * r:.4f}+{p})+0.5*sin(on*{0.137 * r:.4f}+{p * 2})+0.12*sin(on*{0.9 * r:.4f}))"
    y = f"+{a * 0.8:.2f}*(sin(on*{0.043 * r:.4f}+{p * 3})+0.5*sin(on*{0.121 * r:.4f}+{p}))"
    return x, y
