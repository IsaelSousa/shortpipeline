"""Portable, immutable snapshots of characters and scenes."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .character import load_character
from .scene import SceneError, _asset_path, _json_object, load_scene

FORMAT = "engine25d.asset"
DIRECTORIES = {"character": "characters", "scene": "scenes"}
DESCRIPTOR = "asset.json"


def _hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(256 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def _slug(name):
    if not name:
        raise SceneError("Escolha um nome para o asset.")
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    identifier = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:72].rstrip("-")
    return identifier or "asset-" + hashlib.sha256(name.encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Asset:
    directory: Path
    kind: str
    layout: str
    name: str
    id: str
    revision: str

    @property
    def descriptor(self):
        return self.directory / DESCRIPTOR


def read_asset(path):
    path = Path(path).resolve()
    directory = path if path.is_dir() else path.parent
    manifest = _json_object(directory / "manifest.json", "Manifesto")
    if (manifest.get("format") != FORMAT or manifest.get("version") != 1
            or manifest.get("kind") not in ("character", "scene")
            or manifest.get("layout") not in ("preset", "scene")
            or any(not isinstance(manifest.get(key), str) or not manifest[key].strip()
                   for key in ("id", "name", "revision"))
            or not (directory / DESCRIPTOR).is_file()):
        raise SceneError(f"Asset inválido ({directory}).")
    return Asset(directory, *(manifest[key] for key in ("kind", "layout", "name", "id", "revision")))


def ensure_editable(path):
    path = Path(path).resolve()
    manifest = path.parent / "manifest.json"
    if path.name == DESCRIPTOR and manifest.is_file():
        data = _json_object(manifest, "Manifesto")
        if data.get("format") == FORMAT:
            raise SceneError("Crie uma cópia editável com engine25d asset use.")


class _Packager:
    def __init__(self, directory):
        self.directory = directory
        self.media = {}
        self.scenes = {}
        self.presets = []

    def _file(self, base, value, label):
        path = _asset_path(base, value, label).absolute()
        if not path.is_file():
            raise SceneError(f"{label} não foi encontrado ({path}).")
        return path

    def _relative(self, destination, parent):
        return Path(os.path.relpath(destination, parent)).as_posix()

    def file(self, source, parent):
        if source not in self.media:
            fingerprint = _hash_file(source)
            suffix = source.suffix.lower()
            destination = self.directory / "deps" / f"{fingerprint[:24]}{suffix}"
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.is_file():
                shutil.copyfile(source, destination)
                if _hash_file(destination) != fingerprint:
                    raise SceneError(f"O arquivo mudou durante o empacotamento ({source}).")
            self.media[source] = destination
        return self._relative(self.media[source], parent)

    def _event(self, event, base, parent):
        if not isinstance(event, dict) or "sound" not in event:
            return
        sound = event["sound"]
        if isinstance(sound, str):
            event["sound"] = self.file(self._file(base, sound, "sound"), parent)
        elif isinstance(sound, dict):
            sound["src"] = self.file(self._file(base, sound.get("src"), "sound.src"), parent)

    def _embedded(self, source, parent, ancestors):
        identity = source.resolve()
        if identity in ancestors:
            raise SceneError(f"Referência circular entre assets de cena ({source}).")
        if source not in self.scenes:
            data = _json_object(source, "Asset de cena")
            nested = self.directory / "deps"
            nested.mkdir(parents=True, exist_ok=True)
            self.scene(data, source.parent, nested, (*ancestors, identity))
            content = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            destination = nested / f"{digest[:24]}-scene.json"
            _write_json(destination, data)
            self.scenes[source] = destination
        return self._relative(self.scenes[source], parent)

    def scene(self, data, base, parent, ancestors):
        layers = data.get("layers")
        if isinstance(layers, list):
            for layer in layers:
                if not isinstance(layer, dict):
                    continue
                kind = layer.get("type")
                if kind == "image":
                    layer["src"] = self.file(self._file(base, layer.get("src"), "Imagem"), parent)
                elif kind in ("asset", "rig"):
                    source = self._file(base, layer.get("src"), "Asset de cena")
                    layer["src"] = self._embedded(source, parent, ancestors)
                elif kind == "text" and "font" in layer:
                    layer["font"] = self.file(self._file(base, layer["font"], "Fonte"), parent)
                elif kind == "character":
                    if "style_file" in layer:
                        style = self._file(base, layer["style_file"], "Preset de personagem")
                        layer["style_file"] = self.file(style, parent)
                        preset = _json_object(style, "Preset")
                    else:
                        preset = layer.get("style", {})
                    self.presets.append((layer.get("id"), preset))
        events = data.get("events", [])
        if isinstance(events, list):
            for event in events:
                self._event(event, base, parent)
        analysis = data.get("audio_analysis", [])
        if isinstance(analysis, list):
            for item in analysis:
                if isinstance(item, dict):
                    item["src"] = self.file(self._file(base, item.get("src"), "Áudio da análise"), parent)
                    for key in ("on_beat", "on_speech", "on_pause"):
                        self._event(item.get(key), base, parent)
                    overrides = item.get("overrides", {})
                    if isinstance(overrides, dict):
                        for override in overrides.values():
                            self._event(override, base, parent)


class AssetLibrary:
    def __init__(self, root=None):
        self.root = Path(root or os.environ.get("ENGINE25D_LIBRARY") or Path.cwd() / "library").resolve()

    def list(self, kind=None):
        for category, subdirectory in DIRECTORIES.items():
            if kind is not None and category != kind:
                continue
            for manifest in sorted((self.root / subdirectory).glob("*/*/manifest.json")):
                yield read_asset(manifest.parent)

    def save(self, kind, source, *, name=None, soundtrack=None):
        source = Path(source).absolute()
        if kind not in DIRECTORIES:
            raise SceneError("Use character ou scene para o tipo de asset.")
        if (name is None and soundtrack is None and source.name == DESCRIPTOR
                and source.resolve().is_relative_to(self.root) and (source.parent / "manifest.json").is_file()):
            existing = read_asset(source)
            if existing.kind == kind:
                return existing
        data = _json_object(source, "Asset")
        if kind == "character" and "layers" not in data:
            if soundtrack is not None:
                raise SceneError("Um preset de personagem não recebe trilha. Salve o áudio em uma cena.")
            return self.save_character(name or source.stem, data)
        return self.save_scene_data(name or source.stem, data, source=source, kind=kind, soundtrack=soundtrack)

    def save_character(self, name, style):
        load_character({"id": "asset", "style": style}, "Preset", 4)
        return self._snapshot("character", "preset", name, style)

    def save_scene_data(self, name, data, *, source, kind="scene", soundtrack=None):
        source = Path(source).absolute()
        # Work on a separate copy, leaving the caller's scene and file references editable.
        copied = json.loads(json.dumps(data))
        if soundtrack is not None:
            events = copied.setdefault("events", [])
            if not isinstance(events, list):
                raise SceneError("events deve ser uma lista.")
            events.insert(0, {"time": 0, "label": "Trilha do vídeo",
                              "sound": str(Path(soundtrack).resolve())})
        return self._snapshot(kind, "scene", name, copied, source)

    def _snapshot(self, kind, layout, name, data, source=None):
        self.root.mkdir(parents=True, exist_ok=True)
        label = str(name).strip()
        identifier = _slug(label)
        directory = self.root / DIRECTORIES[kind] / identifier
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".staging-", dir=self.root) as work:
            stage = Path(work) / "bundle"
            stage.mkdir()
            if layout == "scene":
                packager = _Packager(stage)
                packager.scene(data, source.parent, stage, (source.resolve(),))
            descriptor = stage / DESCRIPTOR
            _write_json(descriptor, data)
            digest = hashlib.sha256(f"{kind}/{layout}\n".encode())
            for payload in sorted(stage.rglob("*")):
                if payload.is_file():
                    key = payload.relative_to(stage).as_posix()
                    digest.update(f"{key}:{_hash_file(payload)}\n".encode("utf-8"))
            revision = digest.hexdigest()[:24]
            destination = directory / revision
            if destination.exists():
                return read_asset(destination)
            if layout == "scene":
                load_scene(descriptor)
                for character, style in packager.presets:
                    # IDs have already been validated by load_scene.
                    self.save_character(character, style)
            _write_json(stage / "manifest.json", {
                "format": FORMAT, "version": 1, "kind": kind, "layout": layout,
                "name": label, "id": identifier, "revision": revision,
            })
            try:
                stage.rename(destination)
            except OSError:
                if not destination.exists():
                    raise
            return read_asset(destination)

    def use(self, asset, output):
        """Materialize a self-contained, editable copy in a new directory."""
        asset = read_asset(asset)
        output = Path(output).resolve()
        if output.exists():
            raise SceneError(f"A pasta de saída já existe ({output}).")
        output.parent.mkdir(parents=True, exist_ok=True)
        filename = "preset.json" if asset.layout == "preset" else "scene.json"
        with tempfile.TemporaryDirectory(prefix=".asset-use-", dir=output.parent) as work:
            stage = Path(work) / "copy"
            stage.mkdir()
            shutil.copyfile(asset.descriptor, stage / filename)
            dependencies = asset.directory / "deps"
            if dependencies.is_dir():
                shutil.copytree(dependencies, stage / "deps")
            if output.exists():
                raise SceneError(f"A pasta de saída já existe ({output}).")
            stage.rename(output)
        return output / filename
