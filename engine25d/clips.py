"""Compile reusable property clips against a scene's named targets."""
from dataclasses import dataclass, field

from .composition import CAMERA, TRANSFORMS
from .scene import CAMERA_DEFAULTS, CAMERA_LIMITS, SceneError, Track, _number, _object, _track

CAMERA_ONLY_PROPERTIES = CAMERA_DEFAULTS.keys() - set(TRANSFORMS)
PROPERTY_LIMITS = {"scale": (0, 1e4), "opacity": (0, 1), **CAMERA_LIMITS}


@dataclass(frozen=True)
class Channel:
    property: str
    track: Track
    mode: str


@dataclass(frozen=True)
class Clip:
    duration: float
    roles: dict[str, tuple[Channel, ...]]
    bindings: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Change:
    time: float
    channels: tuple[Channel, ...]
    duration: float = 0
    speed: float = 1
    hold: bool = False
    strength: float = 1
    offset: float = 0
    end_exclusive: bool = False

    def apply(self, time, state):
        elapsed = (time - self.time) * self.speed
        past_end = elapsed >= self.duration - 1e-9 if self.end_exclusive else elapsed > self.duration + 1e-9
        if past_end and not self.hold:
            return
        for channel in self.channels:
            name = channel.property
            value = channel.track.at(self.offset + min(self.duration, elapsed))
            if channel.mode == "add":
                value += state[name]
            elif channel.mode == "multiply":
                value *= state[name]
            if self.strength != 1:
                value = state[name] + (value - state[name]) * self.strength
            if name in PROPERTY_LIMITS:
                lower, upper = PROPERTY_LIMITS[name]
                value = min(upper, max(lower, value))
            state[name] = value


def _allowed(target):
    return CAMERA_DEFAULTS if target == CAMERA else TRANSFORMS


def load_clips(data):
    clips = {}
    for name, definition in _object(data, "clips").items():
        key = f"clips.{name}"
        if not name.strip():
            raise SceneError("Cada clipe precisa de um nome.")
        definition = _object(definition, key)
        duration = _number(definition.get("duration"), f"{key}.duration", 0.001, 86400)
        roles = {}
        for role, properties in _object(definition.get("tracks"), f"{key}.tracks").items():
            label = f"{key}.tracks.{role}"
            if not role.strip():
                raise SceneError(f"{label} precisa de um nome de papel.")
            channels = []
            for prop, keys in _object(properties, label).items():
                prop_label = f"{label}.{prop}"
                if prop not in TRANSFORMS and prop not in CAMERA_DEFAULTS:
                    raise SceneError(f"{prop_label} é uma propriedade desconhecida.")
                mode = "set"
                if isinstance(keys, dict):
                    mode, keys = keys.get("mode", "set"), keys.get("keys")
                if mode not in ("set", "add", "multiply"):
                    raise SceneError(f"{prop_label}.mode aceita set, add ou multiply.")
                channels.append(Channel(prop, _track(keys, prop_label, duration, ()), mode))
            if not channels:
                raise SceneError(f"{label} precisa de pelo menos uma propriedade.")
            roles[role] = tuple(channels)
        if not roles:
            raise SceneError(f"{key}.tracks precisa de pelo menos um papel.")
        bindings = _object(definition.get("bind", {}), f"{key}.bind")
        if bindings and (bindings.keys() != roles.keys() or any(not isinstance(value, str) for value in bindings.values())):
            raise SceneError(f"{key}.bind deve preencher todos os papéis.")
        clips[name] = Clip(duration, roles, bindings)
    return clips


def _payloads(data, label):
    if data is None:
        return ()
    return tuple(_object(value, label) for value in (data if isinstance(data, list) else [data]))


def _target(composition, value, label):
    target = composition.reference(value, label)
    if target.anchor:
        raise SceneError(f"{label} deve apontar para a camada, não para um ponto.")
    return target.node


def compile_event_changes(composition, clips, time, play, setting, label):
    """Bind roles and validate all property targets before rendering."""
    changes = []
    for spec in _payloads(setting, f"{label}.set"):
        target = _target(composition, spec.get("target"), f"{label}.set.target")
        channels = []
        for prop, value in spec.items():
            if prop == "target":
                continue
            if prop not in _allowed(target):
                raise SceneError(f"{label}.set.{prop} não é uma propriedade de {target}.")
            track = _track(value, f"{label}.set.{prop}", 0, ())
            channels.append(Channel(prop, track, "set"))
        if not channels:
            raise SceneError(f"{label}.set precisa de pelo menos uma propriedade.")
        changes.append((target, Change(time, tuple(channels), hold=True)))

    for spec in _payloads(play, f"{label}.play"):
        name = spec.get("clip")
        if not isinstance(name, str) or name not in clips:
            raise SceneError(f"{label}.play.clip não existe.")
        clip = clips[name]
        bindings = _object(spec.get("bind", clip.bindings), f"{label}.play.bind")
        if bindings.keys() != clip.roles.keys():
            raise SceneError(f"{label}.play.bind deve preencher os papéis {', '.join(clip.roles)}.")
        speed = _number(spec.get("speed", 1), f"{label}.play.speed", 0.01, 100)
        strength = _number(spec.get("strength", 1), f"{label}.play.strength", 0, 2)
        offset = _number(spec.get("trim_start", 0), f"{label}.play.trim_start", 0, clip.duration)
        end = _number(spec.get("trim_end", clip.duration), f"{label}.play.trim_end", offset, clip.duration)
        if end <= offset:
            raise SceneError(f"{label}.play precisa de um intervalo positivo no clipe.")
        hold = spec.get("hold", False)
        end_exclusive = spec.get("end_exclusive", False)
        if type(hold) is not bool or type(end_exclusive) is not bool:
            raise SceneError(f"{label}.play.hold e end_exclusive devem ser booleanos.")
        for role, channels in clip.roles.items():
            target = _target(composition, bindings[role], f"{label}.play.bind.{role}")
            for channel in channels:
                if channel.property not in _allowed(target):
                    raise SceneError(f"{label}.play.bind.{role} usa {channel.property}, indisponível em {target}.")
            changes.append((target, Change(time, channels, end - offset, speed, hold, strength, offset, end_exclusive)))
    return tuple(changes)
