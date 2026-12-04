import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from .render import render_dimensions, render_frame
from .scene import Scene


def audio_mix_arguments(scene, soundtrack=None, *, first_input=0):
    """Return the FFmpeg inputs and filter graph shared by preview and export."""
    inputs = defaultdict(list)
    if soundtrack is not None:
        inputs[soundtrack].append((0, 1, None, 0))
    for event in scene.events:
        if event.sound is not None:
            inputs[event.sound.path].append((event.time, event.sound.gain, event.sound.duration, event.sound.offset))

    if not inputs:
        return []
    args, filters, clips = [], [], []
    for index, (path, plays) in enumerate(inputs.items(), first_input):
        args.extend(["-i", str(path)])
        source = f"[{index}:a:0]"
        sources = [source]
        if len(plays) > 1:
            sources = [f"[source{index}_{clip}]" for clip in range(len(plays))]
            filters.append(f"{source}asplit={len(plays)}{''.join(sources)}")
        for stream, (time, gain, duration, source_offset) in zip(sources, plays):
            clip = f"[clip{len(clips)}]"
            offset = round(time * 48000)
            if duration is not None or source_offset:
                trim = f"atrim=start_sample={round(source_offset * 48000)}"
                if duration is not None:
                    trim += f":end_sample={round((source_offset + duration) * 48000)}"
                trim += ",asetpts=PTS-STARTPTS,"
            else:
                trim = ""
            filters.append(
                f"{stream}asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo,"
                f"{trim}volume={gain:.6f},adelay={offset}S:all=1{clip}"
            )
            clips.append(clip)

    samples = round(scene.frame_count * 48000 / scene.fps)
    filters.append(
        f"{''.join(clips)}amix=inputs={len(clips)}:normalize=0,"
        f"apad=whole_len={samples},atrim=end_sample={samples},"
        f"alimiter=limit=0.95:level=0:latency=1,atrim=end_sample={samples},asetpts=N/SR/TB[mix]"
    )
    return [*args, "-filter_complex", ";".join(filters)]


def export_video(
    scene: Scene, output: str | Path, *, audio: str | Path | None = None, crf: int = 20,
    max_side: int | None = None, progress=None, frame_provider=None,
) -> Path:
    """Stream rendered frames to FFmpeg and return the exported MP4 path."""
    output = Path(output)
    if output.suffix.lower() != ".mp4":
        raise ValueError("A saída de vídeo deve ter a extensão .mp4.")
    if max_side is None and (scene.width % 2 or scene.height % 2):
        raise ValueError("A largura e a altura devem ser pares para exportar MP4.")
    if type(crf) is not int or not 0 <= crf <= 51:
        raise ValueError("CRF deve ser um inteiro entre 0 e 51.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Instale o FFmpeg com libx264 e adicione-o ao PATH.")

    (width, height), _ = render_dimensions(scene, max_side)
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
        f"{width}x{height}", "-framerate", str(scene.fps), "-i", "pipe:0",
    ]
    if audio is not None:
        audio = Path(audio).resolve()
        if not audio.is_file():
            raise ValueError(f"Arquivo de áudio não encontrado ({audio}).")
        if output.resolve() == audio:
            raise ValueError("Escolha um arquivo de saída diferente da entrada de áudio.")
    if any(event.sound is not None for event in scene.events):
        if any(event.sound is not None and event.sound.path == output.resolve() for event in scene.events):
            raise ValueError("Escolha um arquivo de saída diferente dos sons da timeline.")
        command.extend([
            *audio_mix_arguments(scene, audio, first_input=1),
            "-map", "0:v:0", "-map", "[mix]", "-c:a", "aac", "-b:a", "192k",
        ])
    elif audio is not None:
        video_duration = scene.frame_count / scene.fps
        command.extend([
            "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
            "-c:a", "aac", "-b:a", "192k",
            "-af", f"asetpts=PTS-STARTPTS,apad,atrim=duration={video_duration:.9f}",
        ])
    if width % 2 or height % 2:
        command.extend(["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"])
    command.extend([
        "-c:v", "libx264", "-preset", "veryfast" if max_side is not None else "medium",
        "-crf", str(crf), "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
    ])

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary, tempfile.TemporaryFile() as errors:
        encoded = Path(temporary) / "video.mp4"
        with subprocess.Popen([*command, str(encoded)], stdin=subprocess.PIPE, stderr=errors) as process:
            try:
                with process.stdin as stream:
                    total = scene.frame_count
                    for index in range(total):
                        image = (frame_provider or render_frame)(scene, index / scene.fps, max_side=max_side)
                        stream.write(image.tobytes())
                        if progress is not None:
                            progress(index + 1, total)
            except BrokenPipeError:
                pass
            except BaseException:
                process.kill()
                raise

        if process.returncode != 0:
            errors.seek(0)
            detail = errors.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Falha no FFmpeg (código {process.returncode}). {detail}")
        encoded.replace(output)
    return output
