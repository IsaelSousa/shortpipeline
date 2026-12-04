"""Scene timeline events and their deterministic effects."""
from dataclasses import dataclass
from math import cos, sin, tau
from pathlib import Path

from .character import ACTION_CHANNELS, ACTION_DURATIONS, ANCHORS, Action, Character, ease
from .character_art import contour, ellipse, sprite_data
from .clips import Change, compile_event_changes
from .composition import Ref
from .scene import Layer, SceneError, _asset_path, _color, _integer, _image_layer, _number, _object, _shape_image


@dataclass(frozen=True)
class Sound:
    path: Path
    gain: float
    duration: float | None = None
    offset: float = 0


@dataclass(frozen=True)
class Spark:
    layer: Layer
    duration: float
    size: float


@dataclass(frozen=True)
class Shake:
    duration: float
    strength: float
    roll: float = 0


@dataclass(frozen=True)
class Event:
    time: float
    label: str
    character: str | None
    anchor: str
    action: Action | None
    sound: Sound | None
    spark: Spark | None
    shake: Shake | None
    position: tuple[float, float, float]
    attachment: Ref | None = None
    changes: tuple[tuple[str, Change], ...] = ()
    origin: tuple[int, str] | None = None
    payload: dict | None = None

    def spark_frame(self, time, characters, composition_frame=None):
        if self.spark is None or not 0 <= time - self.time < self.spark.duration:
            return None
        progress = (time - self.time) / self.spark.duration
        scale = self.spark.size * (0.65 + 0.70 * ease(progress))
        opacity = (1 - progress) ** 2
        if self.attachment is not None:
            state = composition_frame.anchor(self.attachment)
        elif self.character is not None:
            if composition_frame is not None:
                state = composition_frame.anchor(Ref(self.character, self.anchor))
            else:
                state = characters[self.character].anchor(time, self.anchor)
        else:
            x, y, z = self.position
            state = {"x": x, "y": y, "z": z}
        if self.character is not None or self.attachment is not None:
            scale *= state["scale"]
            opacity *= state["opacity"]
        return self.spark.layer, {
            **state, "rotation": -16 + progress * 37, "scale": scale, "opacity": opacity,
        }

    def camera_motion(self, time):
        if self.shake is None or not 0 <= time - self.time < self.shake.duration:
            return 0, 0, 0
        age = time - self.time
        envelope = (1 - age / self.shake.duration) ** 2
        displacement = self.shake.strength * envelope
        return (
            sin(age * tau * 19 + 0.4) * displacement,
            sin(age * tau * 14 + 1.1) * displacement * 0.66,
            sin(age * tau * 11 + 0.8) * self.shake.roll * envelope,
        )

    def camera_offset(self, time):
        x, y, _ = self.camera_motion(time)
        return x, y


def _spark(value, label, space):
    value = _object(value, label)
    size = _number(value.get("size", 1), f"{label}.size", 0.05, 100)
    duration = _number(value.get("duration", 0.42), f"{label}.duration", 0.01, 60)
    rgb = _color(value.get("color", "#77ffe0"), f"{label}.color", "RGB")
    color = "#" + bytes(rgb).hex()
    shapes = [ellipse(color + "70", (-10, -10, 10, 10)), ellipse("#fff9ef", (-5, -5, 5, 5))]
    for index in range(9):
        angle = tau * index / 9
        length = 52 + 10 * (index % 3)
        c, s = cos(angle), sin(angle)
        points = [(10 * c, 10 * s), (26 * c - 5 * s, 26 * s + 5 * c),
                  (32 * c + 4 * s, 32 * s - 4 * c), (length * c, length * s)]
        shapes.extend([
            contour(color + "55", *points, weight=8),
            contour(color, *points, weight=2.7),
            contour("#fff9ef", *points[:3], weight=1.05),
            ellipse(color, (length * c - 2, length * s - 2, length * c + 2, length * s + 2)),
        ])
    art, pivot = sprite_data(shapes)
    return Spark(_image_layer(_shape_image(art, label), space=space, pivot=pivot), duration, size)


def _action(value, time, label, character):
    if not isinstance(value, str):
        value = _object(value, label)
    name = value if isinstance(value, str) else value.get("name")
    if not isinstance(name, str) or name not in ACTION_DURATIONS:
        raise SceneError(f"{label} aceita {', '.join(ACTION_DURATIONS)}.")
    if character is None:
        raise SceneError(f"{label} precisa de um personagem.")
    if name == "guitarra" and not character.guitar:
        raise SceneError(f"{label} exige o acessório guitar.")
    if name == "levantar_escudo" and character.shield_hand is None:
        raise SceneError(f"{label} exige sun_shield em uma das mãos.")
    duration = ACTION_DURATIONS[name] if isinstance(value, str) else _number(
        value.get("duration", ACTION_DURATIONS[name]), f"{label}.duration", 0.001, 60
    )
    strength = 1 if isinstance(value, str) else _number(value.get("strength", 1), f"{label}.strength", 0, 2)
    if isinstance(value, str):
        return Action(name, time, duration, strength)
    original = _number(value.get("source_duration", duration), f"{label}.source_duration", 0.001, 60)
    offset = _number(value.get("offset", 0), f"{label}.offset", 0, original)
    if "source_duration" in value and offset + duration > original + 1e-9:
        raise SceneError(f"{label} excede a duração original da ação.")
    return Action(name, time, duration, strength, offset, original)


def load_events(data, base, duration, fps, characters: dict[str, Character], composition, clips, *, origins=None):
    if not isinstance(data, list):
        raise SceneError("events deve ser uma lista.")
    events = []
    for index, entry in enumerate(data):
        label = f"events[{index}]"
        entry = _object(entry, label)
        if ("time" in entry) == ("frame" in entry):
            raise SceneError(f"{label} precisa de time ou frame.")
        if "frame" in entry:
            time = _integer(entry["frame"], f"{label}.frame", 0, 86400 * fps) / fps
        else:
            time = _number(entry["time"], f"{label}.time", 0, duration)
        if time >= duration:
            raise SceneError(f"{label} deve começar antes do fim da cena.")

        character_id = entry.get("character")
        if character_id is not None and (not isinstance(character_id, str) or character_id not in characters):
            raise SceneError(f"{label}.character deve referenciar o id de um personagem da cena.")
        character = characters.get(character_id)
        anchor = entry.get("anchor", "hand" if character else "root")
        if not isinstance(anchor, str) or anchor not in ANCHORS:
            raise SceneError(f"{label}.anchor aceita root, head, hand, left_hand, right_hand e guitar.")
        if "anchor" in entry and character is None:
            raise SceneError(f"{label}.anchor precisa de um personagem.")
        if anchor == "guitar" and not character.guitar:
            raise SceneError(f"{label}.anchor exige o acessório guitar.")

        attachment = None
        if "at" in entry:
            if any(key in entry for key in ("x", "y", "z", "space")) or "anchor" in entry:
                raise SceneError(f"{label}.at já define o ponto e o espaço do efeito.")
            attachment = composition.reference(entry["at"], f"{label}.at")
        position = tuple(_number(entry.get(key, 0), f"{label}.{key}") for key in ("x", "y", "z"))
        if character and any(key in entry for key in ("x", "y", "z", "space")):
            raise SceneError(f"{label} deve usar character ou uma posição fixa.")
        if attachment is not None:
            space = composition.nodes[attachment.node].space
        else:
            space = character.space if character else entry.get("space", "world")
        if space not in ("world", "screen"):
            raise SceneError(f"{label}.space aceita world e screen.")

        action = _action(entry["action"], time, f"{label}.action", character) if "action" in entry else None
        spark = _spark(entry["spark"], f"{label}.spark", space) if "spark" in entry else None
        shake = None
        if "shake" in entry:
            spec = _object(entry["shake"], f"{label}.shake")
            shake = Shake(
                _number(spec.get("duration", 0.24), f"{label}.shake.duration", 0.01, 60),
                _number(spec.get("strength", 9), f"{label}.shake.strength", 0, 500),
                _number(spec.get("roll", 0), f"{label}.shake.roll", 0, 45),
            )
        sound = None
        if "sound" in entry:
            spec = entry["sound"]
            if isinstance(spec, str):
                spec = {"src": spec}
            spec = _object(spec, f"{label}.sound")
            path = _asset_path(base, spec.get("src"), f"{label}.sound.src").resolve()
            if not path.is_file():
                raise SceneError(f"{label}.sound.src não foi encontrado ({path}).")
            length = None
            if "duration" in spec:
                length = _number(spec["duration"], f"{label}.sound.duration", 0.001, 86400)
            offset = _number(spec.get("offset", 0), f"{label}.sound.offset", 0, 86400)
            sound = Sound(path, _number(spec.get("gain", 1), f"{label}.sound.gain", 0, 4), length, offset)
        changes = compile_event_changes(composition, clips, time, entry.get("play"), entry.get("set"), label)

        kinds = [name for name, value in (
            (action.name if action else "", action), ("Som", sound), ("Faíscas", spark), ("Tremor", shake),
        ) if value is not None]
        marker = entry.get("marker", False)
        if type(marker) is not bool:
            raise SceneError(f"{label}.marker deve ser booleano.")
        if changes:
            kinds.append("Clipe" if entry.get("play") else "Propriedade")
        if not kinds and not marker:
            raise SceneError(f"{label} precisa de action, sound, spark, shake, play ou set.")
        title = entry.get("label", " · ".join(kinds) or "Marcador")
        if not isinstance(title, str) or not title.strip():
            raise SceneError(f"{label}.label precisa ser um texto.")
        origin = (index, "") if origins is None else origins[index]
        events.append(Event(time, title, character_id, anchor, action, sound, spark, shake,
                            position, attachment, changes, origin, entry))
    return tuple(sorted(events, key=lambda event: event.time))


def character_actions(events):
    actions = {}
    for event in events:
        if event.action is None:
            continue
        channels = actions.setdefault(event.character, {})
        clips = channels.setdefault(ACTION_CHANNELS[event.action.name], [])
        if clips and clips[-1].time + clips[-1].duration - event.time > 1e-9:
            raise SceneError(f"Ações sobrepostas para {event.character} em {event.time:g}s.")
        clips.append(event.action)
    return {identifier: {channel: tuple(clips) for channel, clips in channels.items()}
            for identifier, channels in actions.items()}
