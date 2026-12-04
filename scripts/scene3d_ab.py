"""Comparativo A/B: renderiza o mesmo roteiro curto no motor 2.5D (engine25d) e no motor Cena 3D."""
from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine25d import export_video, load_scene
from shortpipeline.scene3d.pipeline import render_project


DEFAULT_OUT_DIR = ROOT / "data" / "scene3d-fase3"

DEFAULT_AB_SCRIPT = {
    "title": "Conversa no Quarto (A/B)",
    "duracao": 4.2,
    "words": [
        {"text": "Olha", "start": 0.20, "end": 0.58},
        {"text": "só", "start": 0.62, "end": 0.90},
        {"text": "o", "start": 0.94, "end": 1.06},
        {"text": "que", "start": 1.08, "end": 1.28},
        {"text": "achei", "start": 1.32, "end": 1.82},
        {"text": "aqui", "start": 2.25, "end": 2.65},
        {"text": "na", "start": 2.68, "end": 2.86},
        {"text": "mesa!", "start": 2.90, "end": 3.55},
    ],
}


def generate_speech_wav(path: Path, words: list[dict[str, Any]], duration: float, sample_rate: int = 24000) -> Path:
    """Gera WAV sintético com envelope silábico nas janelas das palavras para lip-sync determinístico."""
    n_samples = max(1, int(round(duration * sample_rate)))
    samples = [0] * n_samples
    for wi, w in enumerate(words):
        s_idx = max(0, int(float(w["start"]) * sample_rate))
        e_idx = min(n_samples, int(float(w["end"]) * sample_rate))
        if e_idx <= s_idx:
            continue
        span = e_idx - s_idx
        f0 = 175.0 + (wi % 3) * 28.0
        for k in range(span):
            u = k / max(1, span - 1)
            env = math.sin(math.pi * u) ** 0.7
            t = (s_idx + k) / sample_rate
            sig = 0.60 * math.sin(2.0 * math.pi * f0 * t) + 0.25 * math.sin(4.0 * math.pi * f0 * t)
            samples[s_idx + k] = int(max(-28000, min(28000, env * sig * 24000)))

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{n_samples}h", *samples))
    return path


def build_default_scene3d_project(
    *,
    audio_path: Path | None = None,
    width: int = 540,
    height: int = 960,
    fps: int = 15,
) -> dict[str, Any]:
    """Cria projeto Cena 3D curto exercitando olhar, DOF, secondary motion e word timings."""
    dur = float(DEFAULT_AB_SCRIPT["duracao"])
    scene_entry: dict[str, Any] = {
        "id": "ab_cena_01",
        "set": "quarto",
        "variacao": "pastel_pessego",
        "luz": "entardecer",
        "duracao": dur,
        "word_timings": list(DEFAULT_AB_SCRIPT["words"]),
        "cameras": [
            {
                "inicio": 0.0,
                "fim": 2.0,
                "preset": "dois",
                "movimento": "aproxima",
                "intensidade": 0.22,
                "alvo_personagem": "lara",
            },
            {
                "inicio": 2.0,
                "fim": dur,
                "preset": "close_escrivaninha",
                "movimento": "aproxima",
                "intensidade": 0.30,
                "alvo_personagem": "lucas",
            },
        ],
        "personagens": [
            {
                "id": "lara",
                "marca": "cama",
                "direcao": [0.45, -0.89, 0.0],
                "olhar": [
                    {"inicio": 0.0, "fim": 2.0, "alvo": "lucas"},
                    {"inicio": 2.0, "fim": dur, "alvo": "camera"},
                ],
                "movimentos": [],
                "acoes": [
                    {"tempo": 0.15, "acao": "falar", "duracao": 1.8},
                    {"tempo": 2.20, "acao": "apontar", "duracao": 0.8},
                ],
            },
            {
                "id": "lucas",
                "marca": "janela",
                "direcao": [0.85, -0.52, 0.0],
                "movimentos": [
                    {"inicio": 0.25, "fim": 2.10, "marca": "escrivaninha"},
                ],
                "acoes": [
                    {"tempo": 0.25, "acao": "andar", "duracao": 1.85},
                    {"tempo": 2.20, "acao": "falar", "duracao": 1.45},
                    {"tempo": 2.30, "acao": "surpreso", "duracao": 0.9},
                ],
            },
        ],
        "objetos": [
            {
                "id": "livro_mesa",
                "modelo": "livro",
                "anexo": {"tipo": "marca", "marca": "escrivaninha", "offset": [0.22, 0.48, 0.78]},
                "cor": "#C95D48",
                "escala": 0.28,
            }
        ],
    }
    if audio_path is not None:
        scene_entry["audio"] = str(Path(audio_path).resolve())

    return {
        "version": 1,
        "titulo": DEFAULT_AB_SCRIPT["title"],
        "width": width,
        "height": height,
        "fps": fps,
        "personagens": {
            "lara": {
                "pose": "idle",
                "style": {
                    "body": "feminine",
                    "build": "slim",
                    "height": 0.96,
                    "face": "oval",
                    "hair": "ponytail",
                    "outfit": "ranger",
                    "accessories": ["earrings"],
                    "colors": {
                        "skin": "#F0C3A0",
                        "hair": "#5A2F1D",
                        "clothes": "#4E7494",
                        "cloak": "#324F6B",
                        "pants": "#2E3A4D",
                        "accent": "#E8B06B",
                        "eyes": "#3A5A46",
                    },
                },
            },
            "lucas": {
                "pose": "idle",
                "style": {
                    "body": "masculine",
                    "build": "regular",
                    "height": 1.03,
                    "face": "square",
                    "hair": "short",
                    "outfit": "jacket",
                    "accessories": ["hood"],
                    "colors": {
                        "skin": "#D89B75",
                        "hair": "#2E211A",
                        "clothes": "#B05248",
                        "hood": "#7D3932",
                        "pants": "#2C3340",
                        "accent": "#F2C572",
                        "eyes": "#38291E",
                    },
                },
            },
        },
        "cenas": [scene_entry],
    }


def build_default_e25d_scene(
    *,
    audio_path: Path | None = None,
    width: int = 540,
    height: int = 960,
    fps: int = 15,
) -> dict[str, Any]:
    """Constrói a cena equivalente no motor 2.5D clássico (`engine25d`) para comparação A/B."""
    dur = float(DEFAULT_AB_SCRIPT["duracao"])
    proj = build_default_scene3d_project(audio_path=audio_path, width=width, height=height, fps=fps)
    lara_style = proj["personagens"]["lara"]["style"]
    lucas_style = proj["personagens"]["lucas"]["style"]

    speech_events = [
        {"frame": round(0.15 * fps), "character": "lara", "action": "falar"},
        {"frame": round(2.20 * fps), "character": "lara", "action": "apontar"},
        {"frame": round(0.25 * fps), "character": "lucas", "action": "andar"},
        {"frame": round(2.20 * fps), "character": "lucas", "action": "falar"},
        {"frame": round(2.30 * fps), "character": "lucas", "action": "surpreso"},
    ]

    scene: dict[str, Any] = {
        "width": width,
        "height": height,
        "fps": fps,
        "duration": dur,
        "background": "#5E4F61",
        "camera": {
            "x": [
                {"time": 0.0, "value": 0.0},
                {"time": 2.0, "value": 0.0},
                {"time": dur, "value": 65.0, "ease": "ease-in-out"},
            ],
            "zoom": [
                {"time": 0.0, "value": 1.0},
                {"time": 2.0, "value": 1.05},
                {"time": dur, "value": 1.32, "ease": "ease-in-out"},
            ],
        },
        "layers": [
            {
                "type": "shapes",
                "width": width,
                "height": height,
                "z": 400,
                "scale": 1.75,
                "shapes": [
                    {"type": "rectangle", "box": [0, 0, width, int(height * 0.62)], "fill": "#B89B90"},
                    {"type": "rectangle", "box": [0, int(height * 0.62), width, height], "fill": "#8F6140"},
                    {"type": "rectangle", "box": [int(width * 0.06), int(height * 0.24), int(width * 0.28), int(height * 0.44)], "fill": "#FFCC99"},
                    {"type": "rectangle", "box": [int(width * 0.62), int(height * 0.50), int(width * 0.95), int(height * 0.66)], "fill": "#704832"},
                ],
            },
            {
                "type": "character",
                "id": "lara",
                "view": "three_quarter",
                "flip": False,
                "x": -115,
                "y": 140,
                "scale": 1.35,
                "style": lara_style,
            },
            {
                "type": "character",
                "id": "lucas",
                "view": "three_quarter",
                "flip": True,
                "x": [
                    {"time": 0.25, "value": -185},
                    {"time": 2.10, "value": 120, "ease": "ease-in-out"},
                ],
                "y": 148,
                "scale": 1.35,
                "style": lucas_style,
            },
        ],
        "events": speech_events,
    }
    if audio_path is not None and Path(audio_path).is_file():
        abs_audio = str(Path(audio_path).resolve())
        scene["audio_analysis"] = [
            {
                "character": "lara",
                "src": abs_audio,
                "mode": "speech",
                "play": False,
                "time": 0.0,
                "duration": 2.0,
                "words": [w for w in DEFAULT_AB_SCRIPT["words"] if w["start"] < 2.0],
            },
            {
                "character": "lucas",
                "src": abs_audio,
                "mode": "speech",
                "play": False,
                "time": 2.0,
                "duration": dur - 2.0,
                "words": [w for w in DEFAULT_AB_SCRIPT["words"] if w["start"] >= 2.0],
            },
        ]
    return scene


def _combine_side_by_side(
    left_mp4: Path,
    right_mp4: Path,
    out_mp4: Path,
    *,
    width: int,
    height: int,
    left_label: str = "A: engine25d (2.5D)",
    right_label: str = "B: Cena 3D (Blender Eevee)",
) -> Path:
    """Combina dois vídeos lado a lado (`hstack`) com rótulos limpos e extrai strip de verificação."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg não encontrado no PATH.")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Usa Pillow para faixa superior se drawtext não estiver disponível ou para garantia visual uniforme.
    from PIL import Image, ImageDraw, ImageFont

    header_h = 52
    header_png = out_mp4.parent / "_ab_header.png"
    img = Image.new("RGB", (width * 2, header_h), (18, 20, 28))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    draw.text((24, 16), left_label, fill=(170, 215, 255), font=font)
    draw.line([(width, 6), (width, header_h - 6)], fill=(70, 76, 95), width=2)
    draw.text((width + 24, 16), right_label, fill=(255, 214, 145), font=font)
    img.save(header_png)

    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(left_mp4),
        "-i", str(right_mp4),
        "-i", str(header_png),
        "-filter_complex",
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1[l];"
        f"[1:v]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1[r];"
        "[l][r]hstack=inputs=2[body];"
        "[2:v][body]vstack=inputs=2[v]",
        "-map", "[v]",
        "-map", "1:a?",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
        "-c:a", "aac", "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    header_png.unlink(missing_ok=True)
    return out_mp4


def make_contact_strip(video_mp4: Path, out_png: Path, *, count: int = 4) -> Path:
    """Extrai `count` quadros distribuídos do vídeo em tira horizontal para inspeção visual."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg não encontrado no PATH.")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_mp4),
            "-vf", f"fps=0.9,tile={count}x1:padding=4:color=black",
            "-frames:v", "1",
            str(out_png),
        ],
        check=True,
    )
    return out_png


def run_ab_comparison(
    out_dir: Path = DEFAULT_OUT_DIR,
    *,
    preview: bool = True,
    blender_bin: str | None = None,
) -> dict[str, Path]:
    """Executa o comparativo A/B completo e salva os MP4s + strip PNG em `out_dir`."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height, fps = (540, 960, 15) if preview else (1080, 1920, 30)

    audio_wav = out_dir / "ab_audio.wav"
    generate_speech_wav(audio_wav, DEFAULT_AB_SCRIPT["words"], float(DEFAULT_AB_SCRIPT["duracao"]))

    e25d_dict = build_default_e25d_scene(audio_path=audio_wav, width=width, height=height, fps=fps)
    e25d_json = out_dir / "ab_engine25d.json"
    e25d_json.write_text(json.dumps(e25d_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    e25d_mp4 = out_dir / "ab_engine25d.mp4"
    e25d_scene = load_scene(e25d_json)
    export_video(e25d_scene, e25d_mp4, audio=audio_wav)

    s3d_dict = build_default_scene3d_project(audio_path=audio_wav, width=width, height=height, fps=fps)
    s3d_json = out_dir / "ab_scene3d.json"
    s3d_json.write_text(json.dumps(s3d_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    s3d_mp4 = out_dir / "ab_scene3d.mp4"
    render_project(
        s3d_json,
        s3d_mp4,
        preview=preview,
        use_cache=False,
        cache_dir=out_dir / "cache",
        blender_bin=blender_bin,
    )

    ab_mp4 = out_dir / "ab_comparativo.mp4"
    _combine_side_by_side(e25d_mp4, s3d_mp4, ab_mp4, width=width, height=height)
    strip_png = out_dir / "ab_comparativo_strip.png"
    make_contact_strip(ab_mp4, strip_png, count=4)
    return {
        "audio": audio_wav,
        "engine25d": e25d_mp4,
        "scene3d": s3d_mp4,
        "ab": ab_mp4,
        "strip": strip_png,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Renderiza comparativo A/B (engine25d vs Cena 3D).")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Diretório de saída.")
    parser.add_argument("--final", action="store_true", help="Renderiza em 1080x1920@30fps em vez de preview.")
    parser.add_argument("--blender", type=str, default=None, help="Executável do Blender.")
    args = parser.parse_args(argv)

    outputs = run_ab_comparison(
        out_dir=args.out_dir,
        preview=not args.final,
        blender_bin=args.blender,
    )
    for k, v in outputs.items():
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
