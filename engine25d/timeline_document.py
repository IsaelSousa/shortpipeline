"""Transactional timeline edits on the scene JSON and its resolved events."""
import json
import os
import shutil
import stat
import subprocess
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from math import cos, isclose, isfinite, radians, sin
from pathlib import Path
from tempfile import NamedTemporaryFile

from .library import ensure_editable
from .composition import CAMERA
from .scene import SceneError, _coordinates, _integer, _number, load_scene_data


@lru_cache(maxsize=64)
def _media_seconds(path, revision, size):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nokey=1:noprint_wrappers=1", str(path)],
            capture_output=True, text=True, check=True, timeout=4,
        )
        value = float(probe.stdout.strip())
        return value if isfinite(value) and value > 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


@dataclass(frozen=True)
class Item:
    origin: tuple[int, str]
    kind: str
    ordinal: int
    label: str
    time: float
    duration: float | None = None
    intensity: float | None = None
    intensity_label: str = ""
    min_duration: float = 0.001
    max_duration: float = 60
    min_intensity: float = 0
    max_intensity: float = 2

    @property
    def key(self):
        return self.origin, self.kind, self.ordinal


class TimelineDocument:
    def __init__(self, path):
        self.path = Path(path).absolute()
        self.reload()

    def reload(self):
        raw = self.path.read_bytes()
        try:
            data = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise SceneError(f"JSON inválido em {self.path} ({error}).") from error
        scene = load_scene_data(data, self.path)
        self.data, self.scene, self.raw = data, scene, raw
        self.clean = data
        self.undo_stack, self.redo_stack = [], []

    @property
    def dirty(self):
        return self.data != self.clean

    def items(self):
        for event in self.scene.events:
            origin = event.origin
            yield Item(origin, "event", 0, event.label, event.time)
            if event.action:
                action = event.action
                yield Item(origin, "action", 0, f"{action.name} · {event.character}", event.time,
                           action.duration, action.strength, "Intensidade")
            specs = event.payload.get("play") or []
            for index, play in enumerate(specs if isinstance(specs, list) else [specs]):
                name = play["clip"]
                definition = self.scene.clip_specs[name]
                clip = definition["duration"]
                segment = play.get("trim_end", clip) - play.get("trim_start", 0)
                targets = ", ".join(play.get("bind", definition.get("bind", {})).values())
                yield Item(origin, "play", index, f"{name} · {targets}", event.time,
                           segment / play.get("speed", 1), play.get("strength", 1), "Intensidade",
                           segment / 100, segment / 0.01)
            if event.spark:
                yield Item(origin, "spark", 0, "Faíscas", event.time, event.spark.duration,
                           event.spark.size, "Tamanho", 0.01, 60, 0.05, 100)
            if event.shake:
                yield Item(origin, "shake", 0, "Tremor", event.time, event.shake.duration,
                           event.shake.strength, "Força", 0.01, 60, 0, 500)
            if event.sound:
                info = event.sound.path.stat()
                length = _media_seconds(event.sound.path, info.st_mtime_ns, info.st_size)
                length = None if length is None else max(0.001, length - event.sound.offset)
                room = max(0.001, self.scene.duration - event.time)
                duration = event.sound.duration if event.sound.duration is not None else min(length or room, room)
                maximum = min(86400, max(room, duration), length or 86400)
                yield Item(origin, "sound", 0, event.sound.path.name, event.time, duration,
                           event.sound.gain, "Volume", 0.001, max(0.001, maximum), 0, 4)

    def _replace(self, data):
        scene = load_scene_data(data, self.path)
        self.data, self.scene = data, scene

    def _commit(self, data):
        old = self.data
        self._replace(data)
        self.undo_stack.append(old)
        self.undo_stack[:] = self.undo_stack[-32:]
        self.redo_stack.clear()

    def optics(self, request):
        scene = self.scene
        index = _integer(request.get("index"), "index", 0, 100000)
        frame = _integer(request.get("frame"), "frame", 0, scene.frame_count - 1)
        time = frame / scene.fps
        part = request.get("part")
        data = deepcopy(self.data)
        if part == "camera":
            rules = data.setdefault("camera", {}).setdefault("constraints", [])
            if index == len(rules) and "target" in request:
                rules.append({"type": "frame", "target": request["target"]})
            elif index >= len(rules) or rules[index]["type"] != "frame":
                raise SceneError("Selecione um enquadramento da câmera.")
            rule = rules[index]
            if "target" in request:
                rule["target"] = request["target"]
            if "screen" in request:
                rule["screen"] = list(_coordinates(request["screen"], 2, "screen"))
        else:
            specs = data.get("lighting", {}).get("lights", [])
            if index >= len(specs):
                raise SceneError("Selecione uma luz da cena.")
            light = specs[index]
            if part == "angle":
                angle = _number(request.get("value"), "angle", 1, 85)
                keys = light.get("angle")
                if isinstance(keys, list):
                    selected = next((key for key in keys if key["time"] == time), None)
                    if selected is None:
                        keys.append({"time": time, "value": angle})
                        keys.sort(key=lambda key: key["time"])
                    else:
                        selected["value"] = angle
                else:
                    light["angle"] = angle
            elif part in ("move", "aim"):
                dx, dy = _coordinates(request.get("delta"), 2, "delta")
                resolved = scene.lighting.lights[index]
                pose = scene.composition.frame(time, scene.layers)
                camera = pose.states[CAMERA]
                ref = resolved.at if part == "move" else resolved.target
                offset = "offset" if part == "move" else "target_offset"
                x, y, z = light.get(offset, [0, 0, 0])
                distance = scene.focal_length + pose.anchor(ref)["z"] + z - camera["z"]
                if distance < 1:
                    raise SceneError("O ponto da luz está fora do campo da câmera.")
                units = distance / (scene.focal_length * camera["zoom"])
                angle = radians(camera["rotation"] % 360)
                c, s = cos(angle), sin(angle)
                light[offset] = [x + units * (c * dx - s * dy), y + units * (s * dx + c * dy), z]
            else:
                raise SceneError("Controle de luz desconhecido.")
        if data == self.data:
            return False
        self._commit(data)
        return True

    def edit_plane(self, request):
        index = _integer(request.get("index"), "index", 0, len(self.data["layers"]) - 1)
        frame = _integer(request.get("frame"), "frame", 0, self.scene.frame_count - 1)
        data = deepcopy(self.data)
        layer = data["layers"][index]
        if layer.get("space") == "screen":
            raise SceneError("A vista lateral edita apenas camadas do mundo.")
        if "tilt" in request:
            if layer["type"] not in ("image", "text", "shapes", "asset"):
                raise SceneError("Selecione uma camada com superfície para inclinar.")
            layer["tilt"] = list(_coordinates(request["tilt"], 2, "tilt"))
        if "delta_z" in request:
            delta = _number(request["delta_z"], "delta_z")
            keys = layer.get("z", 0)
            if isinstance(keys, list):
                time = frame / self.scene.fps
                previous = next((key for key in keys if key["time"] == time), None)
                if previous is None:
                    resolved = self.scene.layer_sources.index(index)
                    value = self.scene.layers[resolved].tracks["z"].at(time) + delta
                    keys.append({"time": time, "value": value})
                    keys.sort(key=lambda key: key["time"])
                else:
                    previous["value"] += delta
            else:
                layer["z"] = keys + delta
        if data == self.data:
            return False
        self._commit(data)
        return True

    @staticmethod
    def _location(data, origin):
        index, cue = origin
        if not cue:
            return data["events"][index]
        source = data["audio_analysis"][index]
        return source if cue == "audio" else source.setdefault("overrides", {}).setdefault(cue, {})

    def _move_origin(self, data, event, frame):
        target = self._location(data, event.origin)
        cue = event.origin[1]
        if cue == "audio":
            target["time"] = frame / self.scene.fps
        elif cue:
            target["frame_offset"] = target.get("frame_offset", 0) + frame - round(event.time * self.scene.fps)
        else:
            target.pop("time", None)
            target["frame"] = frame

    def move(self, items, delta):
        if type(delta) is not int:
            raise SceneError("Desloque os itens por um número inteiro de quadros.")
        by_origin = {event.origin: event for event in self.scene.events}
        origins = dict.fromkeys(item.origin for item in items)
        sources = {index for index, cue in origins if cue == "audio"}
        events = [by_origin[origin] for origin in origins
                  if origin[1] in ("", "audio") or origin[0] not in sources]
        if not events or not delta:
            return False
        positions = [round(event.time * self.scene.fps) for event in events]
        limit = self.scene.frame_count - 1
        offset = max(-min(positions), min(limit - max(positions), delta))
        if not offset:
            return False
        data = deepcopy(self.data)
        for event, frame in zip(events, positions):
            self._move_origin(data, event, frame + offset)
        self._commit(data)
        return True

    def _part(self, event, item):
        if item.kind == "event":
            return {key: deepcopy(value) for key, value in event.payload.items() if key not in ("time", "frame")}
        context = {key: deepcopy(value) for key, value in event.payload.items()
                   if key in ("character", "anchor", "at", "x", "y", "z", "space")}
        value = deepcopy(event.payload[item.kind])
        if item.kind == "play" and isinstance(value, list):
            value = value[item.ordinal]
        if isinstance(value, str):
            value = {"name" if item.kind == "action" else "src": value}
        return {**context, item.kind: value}

    def duplicate(self, item, frame):
        event = next(event for event in self.scene.events if event.origin == item.origin)
        return self.add_event(frame, self._part(event, item))

    @staticmethod
    def _write_part(target, event, item, value):
        original = event.payload[item.kind]
        if item.kind == "play" and isinstance(original, list):
            plays = deepcopy(target.get("play", original))
            if value is None:
                plays.pop(item.ordinal)
            else:
                plays[item.ordinal] = value
            target["play"] = plays
        elif value is None and item.origin[1]:
            target.setdefault("remove", []).append(item.kind)
            target.pop(item.kind, None)
        elif value is None:
            target.pop(item.kind, None)
            target["marker"] = True
        else:
            target[item.kind] = value

    def delete(self, items):
        data = deepcopy(self.data)
        by_origin = {event.origin: event for event in self.scene.events}
        whole = {item.origin for item in items if item.kind == "event"}
        for item in sorted(items, key=lambda item: item.ordinal, reverse=True):
            index, cue = item.origin
            if item.origin in whole and item.kind != "event":
                continue
            target = self._location(data, item.origin)
            if cue == "audio":
                target["play"] = False
            elif item.kind == "event":
                if cue:
                    target["disabled"] = True
            else:
                self._write_part(target, by_origin[item.origin], item, None)
                if not cue:
                    target["marker"] = True
        for index in sorted((index for index, cue in whole if not cue), reverse=True):
            data["events"].pop(index)
        if data != self.data:
            self._commit(data)
            return True
        return False

    def split(self, item, frame):
        if (type(frame) is not int or not 0 <= frame < self.scene.frame_count
                or item.kind not in ("play", "action", "sound") or item.origin[1] == "audio"):
            raise SceneError("Escolha um clipe de animação ou áudio comum e um quadro dentro dele.")
        cut = frame / self.scene.fps
        elapsed = cut - item.time
        if not 0.001 <= elapsed <= item.duration - 0.001:
            raise SceneError("Posicione o cursor dentro do clipe para dividir.")
        event = next(event for event in self.scene.events if event.origin == item.origin)
        second_event = self._part(event, item)
        first = deepcopy(second_event[item.kind])
        second = second_event[item.kind]
        if item.kind == "play":
            midpoint = first.get("trim_start", 0) + elapsed * first.get("speed", 1)
            first.update(trim_end=midpoint, hold=False, end_exclusive=True)
            second["trim_start"] = midpoint
        else:
            source_duration = item.duration if item.kind == "action" else None
            if source_duration is not None:
                original = first.get("source_duration", source_duration)
                first["source_duration"] = second["source_duration"] = original
            second["offset"] = first.get("offset", 0) + elapsed
            first["duration"], second["duration"] = elapsed, item.duration - elapsed
        data = deepcopy(self.data)
        self._write_part(self._location(data, item.origin), event, item, first)
        events = data.setdefault("events", [])
        events.append({**second_event, "frame": frame})
        self._commit(data)
        return (len(events) - 1, ""), item.kind, 0

    def add_event(self, frame, description):
        data = deepcopy(self.data)
        events = data.setdefault("events", [])
        events.append({**description, "frame": frame})
        self._commit(data)
        return (len(events) - 1, ""), "event", 0

    def import_audio(self, source, frame, character, mode):
        ensure_editable(self.path)
        if type(frame) is not int or not 0 <= frame < self.scene.frame_count:
            raise SceneError("O início do áudio precisa cair em um quadro da cena.")
        from .character import Character

        cast = {layer.id: layer for layer in self.scene.layers if isinstance(layer, Character)}
        if not isinstance(character, str) or character not in cast or mode not in ("beats", "speech"):
            raise SceneError("Escolha um personagem e um modo de análise válidos.")
        relative = os.path.relpath(source, self.path.parent)
        item = {"src": Path(relative).as_posix(), "time": frame / self.scene.fps,
                "character": character, "mode": mode}
        if mode == "beats" and not cast[character].guitar:
            item["action"] = "acenar"
        data = deepcopy(self.data)
        analysis = data.setdefault("audio_analysis", [])
        analysis.append(item)
        self._commit(data)
        return (len(analysis) - 1, "audio"), "sound", 0

    def edit(self, item, *, frame=None, duration=None, intensity=None):
        index, cue = item.origin
        event = next((event for event in self.scene.events if event.origin == item.origin), None)
        if event is None:
            raise SceneError("O evento já não está disponível na timeline.")
        data = deepcopy(self.data)
        target = self._location(data, item.origin)

        changed = False
        if frame is not None:
            if type(frame) is not int or not 0 <= frame < self.scene.frame_count:
                raise SceneError("O início deve cair em um quadro da cena.")
            previous = round(event.time * self.scene.fps)
            if frame != previous:
                changed = True
                self._move_origin(data, event, frame)

        edits = {}
        if duration is not None and (item.duration is None or not isclose(duration, item.duration, abs_tol=1e-6)):
            if item.duration is None or not item.min_duration <= duration <= item.max_duration:
                raise SceneError(f"Duração válida entre {item.min_duration:g} e {item.max_duration:g} s.")
            edits["duration"] = duration
        if intensity is not None and (item.intensity is None or not isclose(intensity, item.intensity, abs_tol=1e-6)):
            if item.intensity is None or not item.min_intensity <= intensity <= item.max_intensity:
                raise SceneError(f"{item.intensity_label} deve ficar entre {item.min_intensity:g} e {item.max_intensity:g}.")
            property_name = {"play": "strength", "action": "strength", "spark": "size",
                             "shake": "strength", "sound": "gain"}[item.kind]
            edits[property_name] = intensity

        if edits:
            changed = True
            if cue == "audio":
                target.update(edits)
            else:
                raw = deepcopy(event.payload[item.kind])
                if item.kind == "play":
                    spec = raw[item.ordinal] if isinstance(raw, list) else raw
                    if "duration" in edits:
                        clip = self.scene.clip_specs[spec["clip"]]["duration"]
                        length = spec.get("trim_end", clip) - spec.get("trim_start", 0)
                        edits["speed"] = length / edits.pop("duration")
                    spec.update(edits)
                else:
                    if isinstance(raw, str):
                        raw = {"name" if item.kind == "action" else "src": raw}
                    raw.update(edits)
                target[item.kind] = raw

        if changed:
            self._commit(data)
        return changed

    def undo(self):
        if self.undo_stack:
            before = self.data
            self._replace(self.undo_stack[-1])
            self.undo_stack.pop()
            self.redo_stack.append(before)
            return True
        return False

    def redo(self):
        if self.redo_stack:
            before = self.data
            self._replace(self.redo_stack[-1])
            self.redo_stack.pop()
            self.undo_stack.append(before)
            return True
        return False

    def save(self):
        if self.path.read_bytes() != self.raw:
            raise SceneError("O JSON mudou fora da janela. Recarregue a cena antes de salvar.")
        if not self.dirty:
            return False
        ensure_editable(self.path)
        data = (json.dumps(self.data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        temporary = None
        try:
            with NamedTemporaryFile(dir=self.path.parent, prefix=".timeline-", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
            temporary.chmod(stat.S_IMODE(self.path.stat().st_mode))
            if self.path.read_bytes() != self.raw:
                raise SceneError("O JSON mudou fora da janela. Recarregue a cena antes de salvar.")
            temporary.replace(self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self.clean, self.raw = self.data, data
        return True
