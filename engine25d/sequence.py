"""Hard-cut assembly of heterogeneous engine scenes on a single output clock."""
from bisect import bisect_right
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image, ImageOps

from .export import export_video
from .render import render_dimensions, render_frame
from .scene import SceneError, _number, load_scene
from .timeline import Sound
from .timeline_document import _media_seconds


@dataclass(frozen=True)
class AudioEvent:
    time: float
    sound: Sound


@dataclass(frozen=True)
class Shot:
    scene: object
    start: float
    stop: float
    first: int
    length: int


@dataclass(frozen=True)
class Sequence:
    width: int
    height: int
    fps: int
    shots: tuple[Shot, ...]
    boundaries: tuple[int, ...]
    frame_count: int
    events: tuple[AudioEvent, ...]

    @property
    def duration(self):
        return self.frame_count / self.fps


def compile_sequence(entries, music=None, *, music_gain=1, shot_sound=True):
    if not entries:
        raise SceneError("Adicione pelo menos uma cena à montagem.")
    cache = {}
    placed, audio, offset = [], [], 0
    first_scene = load_scene(entries[0][0])
    cache[entries[0][0]] = first_scene
    fps = first_scene.fps
    for path, start, stop in entries:
        if path not in cache:
            cache[path] = load_scene(path)
        scene = cache[path]
        start = _number(start, "Entrada da cena", 0, scene.duration)
        stop = _number(stop, "Saída da cena", start, scene.duration)
        if stop <= start:
            raise SceneError("A saída precisa ficar depois da entrada.")
        length = max(1, round((stop - start) * fps))
        placed.append(Shot(scene, start, stop, offset, length))
        if shot_sound:
            for event in scene.events:
                sound = event.sound
                if sound is None:
                    continue
                begin = max(start, event.time)
                end = min(stop, start + length / fps)
                if sound.duration is not None:
                    end = min(end, event.time + sound.duration)
                info = sound.path.stat()
                media = _media_seconds(sound.path, info.st_mtime_ns, info.st_size)
                if media is not None:
                    end = min(end, event.time + media - sound.offset)
                if end > begin:
                    audio.append(AudioEvent(
                        offset / fps + begin - start,
                        replace(sound, offset=sound.offset + begin - event.time, duration=end - begin),
                    ))
        offset += length
    if music is not None:
        path = Path(music)
        if not path.is_file():
            raise SceneError("A trilha da montagem não está disponível.")
        audio.append(AudioEvent(0, Sound(path, music_gain, offset / fps)))
    return Sequence(
        first_scene.width + first_scene.width % 2, first_scene.height + first_scene.height % 2,
        fps, tuple(placed), tuple(shot.first for shot in placed), offset, tuple(audio),
    )


def _render(sequence, time, *, max_side=None):
    index = max(0, min(sequence.frame_count - 1, round(time * sequence.fps)))
    shot = sequence.shots[bisect_right(sequence.boundaries, index) - 1]
    local = min(shot.stop, shot.start + (index - shot.first) / sequence.fps)
    size, _ = render_dimensions(sequence, max_side)
    source = render_frame(shot.scene, local, max_side=max(size))
    if source.size == size:
        return source
    image = ImageOps.contain(source, size, Image.Resampling.LANCZOS)
    frame = Image.new("RGB", size)
    frame.paste(image, ((size[0] - image.width) // 2, (size[1] - image.height) // 2))
    return frame


def export_sequence(sequence, output, *, progress=None):
    return export_video(sequence, output, frame_provider=_render, progress=progress)
