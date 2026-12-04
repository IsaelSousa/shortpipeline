from __future__ import annotations

import json
import math
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageColor, ImageDraw, ImageFont

if TYPE_CHECKING:
    from .character import Character
    from .composition import Composition, Group
    from .timeline import Event
    from .lighting import ContactShadow, Lighting


class SceneError(ValueError):
    """Invalid scene data or unreadable scene assets."""


EASINGS = {"linear", "ease-in", "ease-out", "ease-in-out", "hold"}
DEFAULT_FONT = Path(__file__).with_name("fonts") / "NotoSans-Regular.ttf"
CAMERA_LIMITS = {"zoom": (0.001, 1e4), "defocus": (0, 64), "vignette": (0, 1)}
CAMERA_DEFAULTS = dict(x=0, y=0, z=0, rotation=0, zoom=1, focus_z=0, defocus=0, vignette=0)


@dataclass(frozen=True)
class Track:
    times: tuple[float, ...]
    values: tuple[float, ...]
    easings: tuple[str, ...]

    def at(self, time: float) -> float:
        right = bisect_right(self.times, time)
        if right == 0:
            return self.values[0]
        if right == len(self.times):
            return self.values[-1]

        left = right - 1
        progress = (time - self.times[left]) / (self.times[right] - self.times[left])
        easing = self.easings[left]
        if easing == "hold":
            return self.values[left]
        if easing == "ease-in":
            progress **= 2
        elif easing == "ease-out":
            progress = 1 - (1 - progress) ** 2
        elif easing == "ease-in-out":
            progress = progress * progress * (3 - 2 * progress)
        return self.values[left] * (1 - progress) + self.values[right] * progress


@dataclass(frozen=True)
class Layer:
    image: Image.Image
    tracks: dict[str, Track]
    space: str
    pivot: tuple[float, float]
    tilt: tuple[float, float] = (0, 0)
    unlit: bool = False
    ambient: float | None = None
    # Pixels per scene unit: artwork rasterized at 2x stays sharp when scaled up.
    density: float = 1


@dataclass(frozen=True)
class Embedded:
    scene: Scene
    tracks: dict[str, Track]
    space: str
    start: float
    rate: float
    loop: bool
    transparent: bool
    tilt: tuple[float, float] = (0, 0)
    unlit: bool = False
    ambient: float | None = None


@dataclass(frozen=True)
class Fog:
    color: tuple[int, int, int]
    near: float
    far: float
    strength: float


@dataclass(frozen=True)
class Scene:
    width: int
    height: int
    fps: int
    duration: float
    background: tuple[int, int, int]
    focal_length: float
    camera: dict[str, Track]
    layers: tuple[Layer | Character | Group | Embedded, ...]
    events: tuple[Event, ...] = ()
    composition: Composition | None = None
    fog: Fog | None = None
    lighting: Lighting | None = None
    depth_test: bool = False
    contact_shadows: tuple[ContactShadow, ...] = ()
    clip_specs: dict = field(default_factory=dict)
    layer_sources: tuple[int | None, ...] = ()

    @property
    def frame_count(self) -> int:
        frames = Decimal(str(self.duration)) * self.fps
        return int(frames.to_integral_value(rounding=ROUND_CEILING))


def _object(value, label):
    if not isinstance(value, dict):
        raise SceneError(f"{label} deve ser um objeto.")
    return value


def _number(value, label, minimum=-1e9, maximum=1e9):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise SceneError(f"{label} deve ser um número entre {minimum:g} e {maximum:g}.")
    return float(value)


def _integer(value, label, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise SceneError(f"{label} deve ser um inteiro entre {minimum} e {maximum}.")
    return value


def _color(value, label, mode="RGBA"):
    try:
        return ImageColor.getcolor(value, mode)
    except (ValueError, TypeError, AttributeError) as error:
        raise SceneError(f"{label} deve ser uma cor válida.") from error


def _track(value, label, duration, bounds):
    if not isinstance(value, list):
        return Track((0,), (_number(value, label, *bounds),), ("linear",))
    if not value:
        raise SceneError(f"{label} precisa de pelo menos um keyframe.")

    times, values, easings = [], [], []
    for index, entry in enumerate(value):
        key = f"{label}[{index}]"
        entry = _object(entry, key)
        time = _number(entry.get("time"), f"{key}.time", 0, duration)
        if times and time <= times[-1]:
            raise SceneError(f"{key}.time deve ser maior que o tempo anterior.")
        easing = entry.get("ease", "linear")
        if not isinstance(easing, str) or easing not in EASINGS:
            raise SceneError(f"{key}.ease inválido. Use {', '.join(sorted(EASINGS))}.")
        times.append(time)
        values.append(_number(entry.get("value"), f"{key}.value", *bounds))
        easings.append(easing)
    return Track(tuple(times), tuple(values), tuple(easings))


def _asset_path(base, value, label):
    if not isinstance(value, str) or not value.strip():
        raise SceneError(f"{label} precisa de um caminho de arquivo.")
    return base / value


def _coordinates(value, count, label):
    if not isinstance(value, list) or len(value) != count:
        raise SceneError(f"{label} deve conter {count} coordenadas.")
    return tuple(_number(point, label) for point in value)


def _shape_image(data, label):
    width = _integer(data.get("width"), f"{label}.width", 1, 4096)
    height = _integer(data.get("height"), f"{label}.height", 1, 4096)
    shapes = data.get("shapes")
    if not isinstance(shapes, list) or not shapes:
        raise SceneError(f"{label}.shapes deve ser uma lista de formas.")

    supersample = 2
    image = Image.new("RGBA", (width * supersample, height * supersample))
    for index, shape in enumerate(shapes):
        key = f"{label}.shapes[{index}]"
        shape = _object(shape, key)
        fill = _color(shape.get("fill"), f"{key}.fill")
        target = image if fill[3] == 255 else Image.new("RGBA", image.size)
        draw = ImageDraw.Draw(target)
        kind = shape.get("type")
        if kind in ("rectangle", "ellipse"):
            box = _coordinates(shape.get("box"), 4, f"{key}.box")
            if box[0] > box[2] or box[1] > box[3]:
                raise SceneError(f"{key}.box deve seguir [esquerda, topo, direita, base].")
            draw_box = draw.rectangle if kind == "rectangle" else draw.ellipse
            draw_box(tuple(value * supersample for value in box), fill=fill)
        elif kind in ("polygon", "line"):
            points = shape.get("points")
            minimum = 3 if kind == "polygon" else 2
            if not isinstance(points, list) or len(points) < minimum:
                raise SceneError(f"{key}.points precisa de pelo menos {minimum} pontos.")
            points = [_coordinates(point, 2, f"{key}.points") for point in points]
            points = [(x * supersample, y * supersample) for x, y in points]
            if kind == "polygon":
                draw.polygon(points, fill=fill)
            else:
                weight = _number(shape.get("weight", 1), f"{key}.weight", 0.5, 4096)
                draw.line(points, fill=fill, width=round(weight * supersample), joint="curve")
        else:
            raise SceneError(f"{key}.type inválido. Use rectangle, ellipse, polygon ou line.")
        if target is not image:
            image.alpha_composite(target)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def _text_image(data, base, label):
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise SceneError(f"{label}.text precisa de um texto.")
    size = _integer(data.get("size", 48), f"{label}.size", 1, 1024)
    fill = _color(data.get("fill", "#ffffff"), f"{label}.fill")
    align = data.get("align", "left")
    if align not in ("left", "center", "right"):
        raise SceneError(f"{label}.align inválido. Use left, center ou right.")
    font_path = _asset_path(base, data["font"], f"{label}.font") if "font" in data else DEFAULT_FONT
    try:
        font = ImageFont.truetype(str(font_path), size)
    except OSError as error:
        raise SceneError(f"{label}.font não pôde ser aberta ({error}).") from error

    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    spacing = max(1, size // 5)
    left, top, right, bottom = draw.multiline_textbbox(
        (0, 0), text, font=font, align=align, spacing=spacing
    )
    image = Image.new("RGBA", (max(1, math.ceil(right - left)), max(1, math.ceil(bottom - top))))
    ImageDraw.Draw(image).multiline_text(
        (-left, -top), text, fill=fill, font=font, align=align, spacing=spacing
    )
    return image


def _load_layer(data, base, index, duration):
    label = f"layers[{index}]"
    data = _object(data, label)
    space = data.get("space", "world")
    if space not in ("world", "screen"):
        raise SceneError(f"{label}.space inválido. Use world ou screen.")
    kind = data.get("type")
    if kind == "image":
        path = _asset_path(base, data.get("src"), f"{label}.src")
        try:
            with Image.open(path) as source:
                image = source.convert("RGBA")
        except (OSError, Image.DecompressionBombError, ValueError) as error:
            raise SceneError(f"{label}.src não pôde ser aberta ({path}).") from error
    elif kind == "text":
        image = _text_image(data, base, label)
    elif kind == "shapes":
        image = _shape_image(data, label)
    else:
        raise SceneError(f"{label}.type inválido. Use image, text ou shapes.")

    return _image_layer(image, _transform_tracks(data, label, duration), space,
                        **_surface_options(data, label, space))


def _surface_options(data, label, space):
    tilt = _coordinates(data.get("tilt", [0, 0]), 2, f"{label}.tilt")
    unlit = data.get("unlit", False)
    if any(not -89.9 <= angle <= 89.9 for angle in tilt) or (any(tilt) and space == "screen"):
        raise SceneError(f"{label}.tilt aceita dois ângulos entre -89,9 e 89,9 em um plano do mundo.")
    if type(unlit) is not bool:
        raise SceneError(f"{label}.unlit deve ser booleano.")
    ambient = _number(data["ambient"], f"{label}.ambient", 0, 1) if "ambient" in data else None
    return {"tilt": tilt, "unlit": unlit, "ambient": ambient}


def _transform_tracks(data, label, duration):
    defaults = {"x": 0, "y": 0, "z": 0, "rotation": 0, "scale": 1, "opacity": 1}
    bounds = {"scale": (0, 1e4), "opacity": (0, 1)}
    return {
        name: _track(data.get(name, default), f"{label}.{name}", duration, bounds.get(name, ()))
        for name, default in defaults.items()
    }


def _image_layer(image, tracks=None, space="world", pivot=None, *, tilt=(0, 0), unlit=False, ambient=None, density=1):
    pivot_x, pivot_y = pivot if pivot is not None else (image.width / 2, image.height / 2)
    left, top, right, bottom = image.getbbox() or (0, 0, 1, 1)
    # Keep transparent pixels around the content for bicubic interpolation.
    left, top = max(0, left - 2), max(0, top - 2)
    right, bottom = min(image.width, right + 2), min(image.height, bottom + 2)
    if (left, top, right, bottom) != (0, 0, image.width, image.height):
        image = image.crop((left, top, right, bottom))
    return Layer(image, {} if tracks is None else tracks, space, (pivot_x - left, pivot_y - top), tilt, unlit,
                 ambient, density)


def _json_object(path, label):
    try:
        return _object(json.loads(path.read_text(encoding="utf-8")), label)
    except json.JSONDecodeError as error:
        raise SceneError(f"JSON inválido em {path} ({error}).") from error
    except (OSError, UnicodeError) as error:
        raise SceneError(f"Não foi possível ler {path} ({error}).") from error


def load_scene(path: str | Path, *, _ancestors: tuple[Path, ...] = ()) -> Scene:
    """Load a JSON scene, its assets and any requested audio analysis."""
    path = Path(path).absolute()
    return load_scene_data(_json_object(path, "Cena"), path, _ancestors=_ancestors)


def load_scene_data(data, path, *, _ancestors=()):
    """Validate an in-memory scene using the same source directory as the saved JSON."""
    from .audio_analysis import analyze_sources
    from .character import Character, load_character
    from .clips import load_clips
    from .composition import Group, load_composition
    from .lighting import load_contact_shadows, load_lighting
    from .rig import expand_rigs
    from .timeline import character_actions, load_events

    path = Path(path).absolute()
    identity = path.resolve()
    if identity in _ancestors:
        raise SceneError(f"Referência circular entre assets de cena ({path}).")
    ancestors = (*_ancestors, identity)
    data = _object(data, "Cena")
    width = _integer(data.get("width", 1920), "width", 1, 8192)
    height = _integer(data.get("height", 1080), "height", 1, 8192)
    fps = _integer(data.get("fps", 30), "fps", 1, 240)
    duration = _number(data.get("duration"), "duration", 1 / fps, 86400)
    depth_test = data.get("depth_test", False)
    if type(depth_test) is not bool:
        raise SceneError("depth_test deve ser booleano.")
    focal_length = _number(data.get("focal_length", 1000), "focal_length", 2, 1e6)
    background = _color(data.get("background", "#000000"), "background", "RGB")
    fog = None
    if "fog" in data:
        spec = _object(data["fog"], "fog")
        near = _number(spec.get("near", 0), "fog.near")
        far = _number(spec.get("far", focal_length), "fog.far")
        if far <= near:
            raise SceneError("fog.far deve ser maior que fog.near.")
        fog = Fog(_color(spec.get("color", "#8495ad"), "fog.color", "RGB"), near, far,
                  _number(spec.get("strength", 1), "fog.strength", 0, 1))
    camera_data = _object(data.get("camera", {}), "camera")
    camera = {
        name: _track(camera_data.get(name, default), f"camera.{name}", duration, CAMERA_LIMITS.get(name, ()))
        for name, default in CAMERA_DEFAULTS.items()
    }

    layer_data = data.get("layers")
    if not isinstance(layer_data, list) or not layer_data:
        raise SceneError("layers deve ser uma lista com pelo menos uma camada.")
    expanded, clip_specs = expand_rigs(layer_data, path, data.get("clips", {}))
    layer_data = [entry[0] for entry in expanded]
    layers = []
    characters = {}
    for index, (item, base, _) in enumerate(expanded):
        if isinstance(item, dict) and item.get("type") == "character":
            layer = load_character(item, f"layers[{index}]", duration, base=base)
        elif isinstance(item, dict) and item.get("type") == "asset":
            label = f"layers[{index}]"
            source = _asset_path(base, item.get("src"), f"{label}.src")
            space = item.get("space", "world")
            if space not in ("world", "screen"):
                raise SceneError(f"{label}.space aceita world ou screen.")
            start = _number(item.get("start", 0), f"{label}.start", 0, duration)
            rate = _number(item.get("rate", 1), f"{label}.rate", 0.01, 100)
            loop, transparent = item.get("loop", False), item.get("transparent", True)
            if type(loop) is not bool or type(transparent) is not bool:
                raise SceneError(f"{label}.loop e {label}.transparent devem ser booleanos.")
            subscene = load_scene(source, _ancestors=ancestors)
            layer = Embedded(subscene, _transform_tracks(item, label, duration), space,
                             start, rate, loop, transparent, **_surface_options(item, label, space))
        elif isinstance(item, dict) and item.get("type") == "group":
            space = item.get("space", "world")
            if space not in ("world", "screen"):
                raise SceneError(f"layers[{index}].space aceita world ou screen.")
            layer = Group(_transform_tracks(item, f"layers[{index}]", duration), space)
        else:
            layer = _load_layer(item, base, index, duration)
        if isinstance(layer, Character):
            if layer.id in characters:
                raise SceneError(f"layers[{index}].id duplicado ({layer.id}).")
            characters[layer.id] = layer
        layers.append(layer)
    composition = load_composition(layer_data, layers, camera_data, camera, duration, focal_length=focal_length)
    lighting = load_lighting(data["lighting"], composition, duration) if "lighting" in data else None
    contact_shadows = load_contact_shadows(data.get("contact_shadows", []), composition, layers)
    clips = load_clips(clip_specs)

    def parse_events(entries, origins=None):
        return load_events(entries, path.parent, duration, fps, characters, composition, clips, origins=origins)

    events = parse_events(data.get("events", []))
    automatic, speech = analyze_sources(
        data.get("audio_analysis", []), path.parent, duration, fps, characters,
        lambda template: parse_events([template]),
    )
    events = tuple(sorted(
        (*events, *parse_events([entry for _, entry in automatic], [origin for origin, _ in automatic])),
        key=lambda event: event.time,
    ))
    for event in events:
        for target, change in event.changes:
            composition.changes.setdefault(target, []).append(change)
    actions = character_actions(events)
    scheduled = tuple(
        replace(layer, actions=actions.get(layer.id, {}), speech=tuple(speech.get(layer.id, ())))
        if isinstance(layer, Character) and (layer.id in actions or layer.id in speech) else layer
        for layer in layers
    )
    return Scene(width, height, fps, duration, background, focal_length, camera, scheduled, events, composition, fog,
                 lighting, depth_test, contact_shadows, clip_specs, tuple(entry[2] for entry in expanded))
