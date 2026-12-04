"""Loopback HTTP editor for the shared timeline document and Python renderer."""
import io
import json
import os
import re
from collections import OrderedDict
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from .character import Character
from .clips import CAMERA_ONLY_PROPERTIES
from .composition import CAMERA
from .export import export_video
from .library import ensure_editable
from .lighting import plane_basis
from .render import render_frame
from .scene import SceneError, _json_object, _number, _object, load_scene, load_scene_data
from .sequence import compile_sequence, export_sequence
from .web_projects import Workspace, write_json

STATIC = Path(__file__).with_name("web_static")
WEB_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/editor.js": ("editor.js", "text/javascript; charset=utf-8"),
    "/projects.js": ("projects.js", "text/javascript; charset=utf-8"),
}
AUDIO_EXTENSIONS = {".wav", ".flac", ".mp3", ".m4a", ".ogg", ".opus", ".aac", ".aiff", ".aif"}
CSP = "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"


@lru_cache(maxsize=48)
def _thumbnail(path, changed, layout):
    if layout == "preset":
        scene = load_scene_data({
            "width": 360, "height": 390, "duration": 1, "background": "#242039",
            "layers": [{"type": "character", "id": "sample", "style_file": str(path), "y": 175, "scale": 0.88}],
        }, path)
    else:
        scene = load_scene(path)
    image = render_frame(scene, scene.duration * 0.14, max_side=240)
    output = io.BytesIO()
    image.save(output, format="PNG", compress_level=3)
    return output.getvalue()


class RequestError(ValueError):
    def __init__(self, message, status=HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


@dataclass
class Job:
    id: str
    revision: int
    kind: str
    path: Path
    status: str = "pending"
    progress: float = 0
    error: str = ""

    def public(self):
        data = {key: getattr(self, key) for key in ("id", "revision", "kind", "status", "progress", "error")}
        if self.status == "ready":
            data["url"] = f"/media/{self.id}.mp4"
        return data


class WebEditor:
    def __init__(self, path, directory, soundtrack=None, projects=None):
        self.workspace = Workspace(path, projects)
        self.document, self.recovery = self.workspace.open(self.workspace.initial())
        self.primary_soundtrack = Path(soundtrack).resolve() if soundtrack is not None else None
        if self.primary_soundtrack is not None and not self.primary_soundtrack.is_file():
            raise SceneError(f"Arquivo de áudio não encontrado ({self.primary_soundtrack}).")
        self.directory = directory
        self.lock = RLock()
        self.revision = 0
        self.frames = OrderedDict()
        self.jobs = {}
        self.assembly = {"revision": 0, "shots": [], "music": None, "gain": 0.65, "shot_sound": True}
        if self.workspace.assembly.is_file():
            self.assembly = _json_object(self.workspace.assembly, "Montagem")
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="editor25d-render")
        self._index_items()

    @property
    def soundtrack(self):
        return self.primary_soundtrack if self.document.path.resolve() == self.workspace.primary else None

    def _index_items(self):
        self.items = {}
        for item in self.document.items():
            self.items[self.key(item)] = item

    @staticmethod
    def key(item):
        return f"{item.origin[0]}:{item.origin[1]}|{item.kind}|{item.ordinal}"

    def state(self):
        with self.lock:
            document = self.document
            scene = document.scene
            rules = document.data.get("camera", {}).get("constraints", [])
            lights = document.data.get("lighting", {}).get("lights", [])
            world_targets = [
                target for name, node in scene.composition.nodes.items() if node.space == "world" and name != "@camera"
                for target in (name, *(f"{name}.{anchor}" for anchor in sorted(node.anchors.keys() | node.character_anchors)))
            ]
            return {
                "revision": self.revision, "name": self.workspace.name(document.path), "dirty": document.dirty,
                "project": self.workspace.key(document.path), "recovery": self.recovery,
                "recover_copy": bool(self.workspace.conflicts(document)) or bool(self.recovery and not document.dirty),
                "width": scene.width, "height": scene.height, "duration": scene.duration, "fps": scene.fps,
                "frame_count": scene.frame_count, "undo": bool(document.undo_stack), "redo": bool(document.redo_stack),
                "items": [{**asdict(item), "key": ident} for ident, item in self.items.items()],
                "clips": [{"name": name, "roles": list(spec["tracks"]), "bind": spec.get("bind", {}), "camera_roles": [
                              role for role, tracks in spec["tracks"].items()
                              if CAMERA_ONLY_PROPERTIES.intersection(tracks)
                          ]}
                          for name, spec in scene.clip_specs.items()],
                "targets": list(scene.composition.nodes),
                "characters": [layer.id for layer in scene.layers if isinstance(layer, Character)],
                "optics": {
                    "targets": world_targets,
                    "lights": [{"index": index, "name": light["at"], "angle": light.get("angle", 24)}
                               for index, light in enumerate(lights)],
                    "frames": [{"index": index, "target": rule["target"]} for index, rule in enumerate(rules)
                               if rule["type"] == "frame"],
                    "next_frame": len(rules),
                },
            }

    def _check(self, version):
        if type(version) is not int or version != self.revision:
            raise RequestError("A cena mudou. A timeline foi atualizada. Confira e tente novamente.", HTTPStatus.CONFLICT)

    def _changed(self):
        self.revision += 1
        self.frames.clear()
        self._index_items()
        self.workspace.journal(self.document)
        if not self.document.dirty:
            self.recovery = ""

    def _item(self, key):
        if not isinstance(key, str) or key not in self.items:
            raise RequestError("Selecione um item da timeline.")
        return self.items[key]

    def change(self, request):
        with self.lock:
            self._check(request.get("revision"))
            name = request.get("op")
            selected = None
            notice = None
            if name == "edit":
                key = request.get("key")
                item = self._item(key)
                options = {part: request[part] for part in ("frame", "duration", "intensity") if part in request}
                for label in ("duration", "intensity"):
                    if label in options:
                        options[label] = _number(options[label], label)
                altered = self.document.edit(item, **options)
                selected = key
            elif name in ("move", "delete"):
                keys = request.get("keys")
                if not isinstance(keys, list) or not keys:
                    raise RequestError("Selecione os itens da timeline.")
                items = list({self.key(item): item for item in map(self._item, keys)}.values())
                altered = (self.document.move(items, request.get("delta")) if name == "move"
                           else self.document.delete(items))
            elif name in ("duplicate", "split"):
                item = self._item(request.get("key"))
                operation = self.document.duplicate if name == "duplicate" else self.document.split
                origin, kind, ordinal = operation(item, request.get("frame"))
                selected = f"{origin[0]}:{origin[1]}|{kind}|{ordinal}"
                altered = True
            elif name == "add":
                frame = request.get("frame")
                label = request.get("label")
                if not isinstance(label, str) or not label.strip() or len(label) > 120:
                    raise RequestError("Escolha um nome de até 120 caracteres.")
                draft = {"label": label.strip(), "marker": True}
                if "play" in request:
                    playable = _object(request["play"], "Clipe")
                    draft["play"] = {"clip": playable.get("clip")}
                    if "bind" in playable:
                        draft["play"]["bind"] = playable["bind"]
                origin, kind, ordinal = self.document.add_event(frame, draft)
                selected = f"{origin[0]}:{origin[1]}|{kind}|{ordinal}"
                altered = True
            elif name == "optics":
                altered = self.document.optics(request)
            elif name == "plane":
                altered = self.document.edit_plane(request)
            elif name == "undo":
                altered = self.document.undo()
            elif name == "redo":
                altered = self.document.redo()
            elif name == "save":
                self.workspace.journal(self.document)
                self.document.save()
                self.workspace.draft_path(self.document.path).unlink(missing_ok=True)
                saved = self.workspace.library.save("scene", self.document.path,
                                                    name=self.workspace.name(self.document.path),
                                                    soundtrack=self.soundtrack)
                notice = f"Revisão guardada na biblioteca · {saved.revision[:8]}"
                altered = False
            elif name == "reload":
                if self.document.dirty and request.get("discard") is not True:
                    raise RequestError("Confirme se quer descartar as alterações antes de recarregar.")
                self.document.reload()
                altered = True
            else:
                raise RequestError("Operação desconhecida.")
            if altered:
                self._changed()
            return {"state": self.state(), "selection": selected, "notice": notice}

    def catalog(self):
        with self.lock:
            return self.workspace.list()

    def thumbnail(self, key):
        with self.lock:
            if key == "initial" or key.startswith("project:"):
                path, layout = self.workspace.path(key), "scene"
            else:
                asset = self.workspace.asset(key)
                path, layout = asset.descriptor, asset.layout
        return _thumbnail(path, path.stat().st_mtime_ns, layout)

    def project(self, request):
        with self.lock:
            self._check(request.get("revision"))
            action, name = request.get("op"), request.get("name")
            self.workspace.journal(self.document)
            if action == "open":
                path = self.workspace.path(request.get("key"))
                if path.resolve() == self.document.path.resolve():
                    return {"state": self.state(), "notice": "Cena atual."}
            elif action == "create":
                path = self.workspace.create(name)
            elif action == "open-asset":
                asset = self.workspace.asset(request.get("key"))
                path = self.workspace.copy(asset, name or asset.name)
            elif action == "duplicate":
                self.workspace.destination(name)
                asset = self.workspace.library.save_scene_data(
                    name, self.document.data, source=self.document.path, soundtrack=self.soundtrack
                )
                path = self.workspace.copy(asset, name)
            elif action == "recover":
                self.workspace.destination(name)
                path = self.workspace.recover_copy(self.document, name)
            elif action == "insert":
                ensure_editable(self.document.path)
                asset = self.workspace.asset(request.get("key"))
                if asset.kind != "character":
                    raise RequestError("Escolha um personagem da biblioteca.")
                data = deepcopy(self.document.data)
                used = self.document.scene.composition.nodes
                identifier, counter = asset.id, 2
                while identifier in used:
                    identifier = f"{asset.id}-{counter}"
                    counter += 1
                relative = Path(os.path.relpath(asset.descriptor, self.document.path.parent)).as_posix()
                height = self.document.scene.height
                if asset.layout == "preset":
                    layer = {"type": "character", "id": identifier, "style_file": relative,
                             "y": height * 0.39, "scale": min(1, height / 410)}
                else:
                    source = load_scene(asset.descriptor)
                    layer = {"type": "asset", "id": identifier, "src": relative, "loop": True,
                             "scale": min(1, height / source.height * 0.9)}
                data["layers"].append(layer)
                self.document._commit(data)
                self._changed()
                return {"state": self.state(), "notice": f"{asset.name} foi inserido na cena."}
            else:
                raise RequestError("Escolha uma operação da biblioteca.")
            self.document, self.recovery = self.workspace.open(path)
            self.workspace.remember(path)
            self.revision += 1
            self.frames.clear()
            self._index_items()
            return {"state": self.state(), "notice": self.recovery or "Cena aberta."}

    def import_audio(self, source_file, *, length, filename, version, frame, character, mode):
        with self.lock:
            self._check(version)
            ensure_editable(self.document.path)
            destination = self._receive_audio(source_file, length, filename, self.document.path.parent / "web-audio")
            try:
                origin, _, _ = self.document.import_audio(destination, frame, character, mode)
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
            self._changed()
            return {"state": self.state(), "selection": f"{origin[0]}:{origin[1]}|sound|0",
                    "notice": "Áudio analisado e adicionado à timeline."}

    @staticmethod
    def _receive_audio(source_file, length, filename, directory):
        source = Path(filename)
        if source.suffix.lower() not in AUDIO_EXTENSIONS:
            raise RequestError("Escolha WAV, FLAC, MP3, M4A, OGG, OPUS, AAC ou AIFF.")
        directory.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^\w-]+", "-", source.stem, flags=re.UNICODE).strip("-")[:55] or "audio"
        destination = directory / f"{stem}-{uuid4().hex[:10]}{source.suffix.lower()}"
        try:
            with destination.open("xb") as output:
                while length:
                    block = source_file.read(min(length, 1 << 20))
                    if not block:
                        raise RequestError("O envio do áudio foi interrompido.")
                    output.write(block)
                    length -= len(block)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        return destination

    def sequence_state(self):
        with self.lock:
            return {**self.assembly, "music": self.assembly.get("music_name"),
                    "duration": sum(shot["end"] - shot["start"] for shot in self.assembly["shots"])}

    def _sequence_check(self, revision):
        if type(revision) is not int or revision != self.assembly["revision"]:
            raise RequestError("A montagem mudou. Abra de novo para atualizar.", HTTPStatus.CONFLICT)

    def _save_sequence(self, data):
        data["revision"] = self.assembly["revision"] + 1
        write_json(self.workspace.assembly, data)
        self.assembly = data
        return self.sequence_state()

    def sequence_audio(self, source, *, length, filename, revision):
        with self.lock:
            self._sequence_check(revision)
            path = self._receive_audio(source, length, filename, self.workspace.root / "montagem-media")
            try:
                return self._save_sequence({**self.assembly, "music": path.name, "music_name": Path(filename).name})
            except BaseException:
                path.unlink(missing_ok=True)
                raise

    def sequence_change(self, request):
        with self.lock:
            self._sequence_check(request.get("revision"))
            action = request.get("op")
            data = deepcopy(self.assembly)
            shots = data["shots"]
            if action == "add":
                key = request.get("key")
                if key is None:
                    self._check(request.get("scene_revision"))
                    asset = self.workspace.library.save_scene_data(
                        self.workspace.name(self.document.path), self.document.data,
                        source=self.document.path, soundtrack=self.soundtrack,
                    )
                    key = f"{asset.kind}:{asset.id}:{asset.revision}"
                    duration = self.document.scene.duration
                else:
                    asset = self.workspace.asset(key)
                    if asset.kind != "scene":
                        raise RequestError("Só cenas podem entrar na montagem.")
                    duration = load_scene(asset.descriptor).duration
                shots.append({"id": uuid4().hex, "key": key, "name": asset.name,
                              "duration": duration, "start": 0, "end": duration})
            elif action in ("trim", "remove"):
                shot = next((item for item in shots if item["id"] == request.get("id")), None)
                if shot is None:
                    raise RequestError("Plano não encontrado.")
                if action == "remove":
                    shots.remove(shot)
                else:
                    start = _number(request.get("start"), "Entrada", 0, shot["duration"])
                    end = _number(request.get("end"), "Saída", start, shot["duration"])
                    if end <= start:
                        raise SceneError("A saída precisa ficar depois da entrada.")
                    shot.update(start=start, end=end)
            elif action == "order":
                order = request.get("ids")
                by_id = {shot["id"]: shot for shot in shots}
                if (not isinstance(order, list) or any(not isinstance(item, str) for item in order)
                        or len(order) != len(shots) or set(order) != by_id.keys()):
                    raise RequestError("A nova ordem deve incluir todos os planos.")
                data["shots"] = [by_id[ident] for ident in order]
            elif action == "settings":
                gain = _number(request.get("gain"), "Volume da trilha", 0, 4)
                if type(request.get("shot_sound")) is not bool:
                    raise RequestError("Escolha se a montagem mantém o áudio dos planos.")
                data.update(gain=gain, shot_sound=request["shot_sound"])
            elif action == "clear-music":
                data.update(music=None, music_name=None)
            else:
                raise RequestError("Operação de montagem desconhecida.")
            return self._save_sequence(data)

    def _submit(self, kind, revision, runner, *args):
        match = next((job for job in self.jobs.values()
                      if job.revision == revision and job.kind == kind and job.status != "failed"), None)
        if match is not None:
            return match.public()
        if sum(job.status in ("pending", "running") for job in self.jobs.values()) >= 3:
            raise RequestError("Aguarde uma das renderizações em andamento.", HTTPStatus.TOO_MANY_REQUESTS)
        job_id = uuid4().hex
        job = Job(job_id, revision, kind, self.directory / f"{job_id}.mp4")
        self.jobs[job.id] = job
        self.executor.submit(self._render, job, runner, *args)
        return job.public()

    def sequence_export(self, request):
        with self.lock:
            self._sequence_check(request.get("revision"))
            if not self.assembly["shots"]:
                raise RequestError("Adicione pelo menos um plano.")
            entries = [(self.workspace.asset(shot["key"]).descriptor, shot["start"], shot["end"])
                       for shot in self.assembly["shots"]]
            music = None
            if self.assembly["music"]:
                directory = self.workspace.root / "montagem-media"
                music = (directory / self.assembly["music"]).resolve()
                if not music.is_relative_to(directory):
                    raise RequestError("Trilha da montagem inválida.")
            return self._submit("sequence", self.assembly["revision"], self._render_sequence,
                                entries, music, self.assembly["gain"], self.assembly["shot_sound"])

    def side_view(self, version, frame):
        with self.lock:
            self._check(version)
            scene = self.document.scene
            if not 0 <= frame < scene.frame_count:
                raise RequestError("Quadro fora da cena.")
            time = frame / scene.fps
            pose = scene.composition.frame(time, scene.layers)
            camera = pose.states[CAMERA]
            layers = []
            for layer, name, index in zip(scene.layers, scene.composition.layer_ids, scene.layer_sources):
                if layer.space != "world":
                    continue
                raw = self.document.data["layers"][index] if index is not None else {}
                state = pose.states[name] if name is not None else {key: track.at(time) for key, track in layer.tracks.items()}
                tilt = getattr(layer, "tilt", None)
                outline = None
                if tilt is not None:
                    if hasattr(layer, "image"):
                        density = getattr(layer, "density", 1)
                        width, height = layer.image.width / density, layer.image.height / density
                        px, py = layer.pivot[0] / density, layer.pivot[1] / density
                    else:
                        width, height = layer.scene.width, layer.scene.height
                        px, py = width / 2, height / 2
                    right, down, _ = plane_basis(tilt, state)
                    outline = [
                        [state["z"] + (u - px) * right[2] + (v - py) * down[2],
                         state["y"] + (u - px) * right[1] + (v - py) * down[1]]
                        for u, v in ((0, 0), (width, 0), (width, height), (0, height))
                    ]
                layers.append({"index": index, "name": name or raw.get("name") or f"Camada {index + 1}",
                               "y": state["y"], "z": state["z"], "outline": outline,
                               "visible": bool(state["opacity"] and state["scale"]),
                               "tilt": tilt})
            lights = []
            if scene.lighting:
                for light in scene.lighting.lights:
                    points = []
                    for ref, offset in ((light.at, light.offset), (light.target, light.target_offset)):
                        anchor = pose.anchor(ref)
                        points.append([anchor["z"] + offset[2], anchor["y"] + offset[1]])
                    lights.append(points)
            return {"camera": [camera["z"] - scene.focal_length, camera["y"]],
                    "focus": camera["focus_z"], "layers": layers, "lights": lights}

    def frame(self, version, frame):
        with self.lock:
            self._check(version)
            scene = self.document.scene
            if not 0 <= frame < scene.frame_count:
                raise RequestError("Quadro fora da cena.")
            key = (version, frame)
            if key in self.frames:
                self.frames.move_to_end(key)
                return self.frames[key]
        output = io.BytesIO()
        render_frame(scene, frame / scene.fps, max_side=1000).save(output, format="PNG", compress_level=3)
        data = output.getvalue()
        with self.lock:
            if version == self.revision:
                self.frames[key] = data
                if len(self.frames) > 24:
                    self.frames.popitem(last=False)
        return data

    def start_job(self, request):
        kind = request.get("kind")
        if kind not in ("preview", "export"):
            raise RequestError("Escolha uma prévia ou uma exportação.")
        with self.lock:
            self._check(request.get("revision"))
            document = self.document
            return self._submit(kind, self.revision, self._render_scene, document.scene, document.data,
                                document.path, self.soundtrack)

    def _render_scene(self, job, report, scene, data, path, soundtrack):
        if job.kind == "export":
            self.workspace.library.save_scene_data(self.workspace.name(path), data, source=path, soundtrack=soundtrack)
        preview = job.kind == "preview"
        export_video(scene, job.path, audio=soundtrack, crf=25 if preview else 20,
                     max_side=512 if preview else None, progress=report)

    @staticmethod
    def _render_sequence(job, report, entries, music, gain, shot_sound):
        sequence = compile_sequence(entries, music, music_gain=gain, shot_sound=shot_sound)
        export_sequence(sequence, job.path, progress=report)

    def _render(self, job, runner, *args):
        def report(index, total):
            with self.lock:
                job.progress = index / total * 0.98

        with self.lock:
            job.status = "running"
        try:
            runner(job, report, *args)
        except (ValueError, RuntimeError, OSError) as error:
            with self.lock:
                job.status, job.error = "failed", str(error)
        else:
            with self.lock:
                job.status, job.progress = "ready", 1

    def job(self, ident):
        with self.lock:
            job = self.jobs.get(ident)
            if job is None:
                raise RequestError("Renderização não encontrada.", HTTPStatus.NOT_FOUND)
            return job.public(), job.path


class Handler(BaseHTTPRequestHandler):
    server_version = "Engine25D"

    def log_message(self, *_args):
        pass

    def _send(self, data, mime, status=HTTPStatus.OK, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, data, status=HTTPStatus.OK):
        self._send(json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status)

    def _host(self):
        port = self.server.server_address[1]
        host = self.headers.get("Host")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            raise RequestError("O editor só aceita conexões locais.", HTTPStatus.FORBIDDEN)
        return host

    def _length(self, limit):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise RequestError("Tamanho da requisição inválido.") from None
        if not 0 < length <= limit:
            raise RequestError("O arquivo ou a requisição excede o limite aceito.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        return length

    def _payload(self):
        if self.headers.get_content_type() != "application/json":
            raise RequestError("Envie um corpo JSON.")
        try:
            return _object(json.loads(self.rfile.read(self._length(96 * 1024))), "Requisição")
        except (UnicodeError, json.JSONDecodeError):
            raise RequestError("JSON da requisição inválido.") from None

    def _get(self, path, query):
        editor = self.server.editor
        if path in WEB_FILES:
            filename, mime = WEB_FILES[path]
            self._send((STATIC / filename).read_bytes(), mime)
        elif path == "/api/state":
            self._json(editor.state())
        elif path == "/api/catalog":
            self._json(editor.catalog())
        elif path == "/api/thumbnail":
            self._send(editor.thumbnail(self._parameter(query, "key")), "image/png")
        elif path == "/api/sequence":
            self._json(editor.sequence_state())
        elif path == "/api/frame":
            version = self._parameter(query, "revision", int)
            frame = self._parameter(query, "frame", int)
            self._send(editor.frame(version, frame), "image/png")
        elif path == "/api/side":
            version = self._parameter(query, "revision", int)
            frame = self._parameter(query, "frame", int)
            self._json(editor.side_view(version, frame))
        elif re.fullmatch(r"/api/jobs/[0-9a-f]{32}", path):
            self._json(editor.job(path.rsplit("/", 1)[1])[0])
        elif re.fullmatch(r"/media/[0-9a-f]{32}\.mp4", path):
            info, video = editor.job(path.rsplit("/", 1)[1][:-4])
            if info["status"] != "ready":
                raise RequestError("O vídeo ainda está sendo preparado.", HTTPStatus.NOT_FOUND)
            self._video(video)
        else:
            raise RequestError("Página não encontrada.", HTTPStatus.NOT_FOUND)

    @staticmethod
    def _parameter(query, key, convert=str):
        try:
            return convert(query[key][0])
        except (KeyError, ValueError, IndexError):
            raise RequestError(f"Parâmetro inválido ({key}).") from None

    def _post(self, path, query, host):
        if self.headers.get("X-Engine25D") != "1" or self.headers.get("Origin") not in (None, f"http://{host}"):
            raise RequestError("Origem da edição inválida.", HTTPStatus.FORBIDDEN)
        editor = self.server.editor
        if path == "/api/change":
            self._json(editor.change(self._payload()))
        elif path == "/api/project":
            self._json(editor.project(self._payload()))
        elif path == "/api/sequence":
            self._json(editor.sequence_change(self._payload()))
        elif path == "/api/sequence/export":
            self._json(editor.sequence_export(self._payload()), HTTPStatus.ACCEPTED)
        elif path == "/api/sequence/audio":
            self._json(editor.sequence_audio(
                self.rfile, length=self._length(96 * 1024 * 1024),
                filename=self._parameter(query, "name"), revision=self._parameter(query, "revision", int),
            ))
        elif path == "/api/jobs":
            self._json(editor.start_job(self._payload()), HTTPStatus.ACCEPTED)
        elif path == "/api/import":
            data = editor.import_audio(
                self.rfile, length=self._length(96 * 1024 * 1024),
                filename=self._parameter(query, "name"), version=self._parameter(query, "revision", int),
                frame=self._parameter(query, "frame", int), character=self._parameter(query, "character"),
                mode=self._parameter(query, "mode"),
            )
            self._json(data)
        else:
            raise RequestError("Operação não encontrada.", HTTPStatus.NOT_FOUND)

    def _video(self, path):
        size = path.stat().st_size
        start, end = 0, size - 1
        status = HTTPStatus.OK
        range_header = self.headers.get("Range")
        if range_header is not None:
            match = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", range_header)
            if not match or not any(match.groups()):
                self._send(b"", "video/mp4", HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE,
                           {"Content-Range": f"bytes */{size}"})
                return
            left, right = match.groups()
            if left:
                start = int(left)
                if right:
                    end = min(end, int(right))
            else:
                start = max(0, size - int(right))
            if start > end or start >= size:
                self._send(b"", "video/mp4", HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE,
                           {"Content-Range": f"bytes */{size}"})
                return
            status = HTTPStatus.PARTIAL_CONTENT
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        if range_header is not None:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command != "HEAD":
            with path.open("rb") as source:
                source.seek(start)
                remaining = end - start + 1
                while remaining:
                    block = source.read(min(remaining, 1 << 17))
                    if not block:
                        break
                    self.wfile.write(block)
                    remaining -= len(block)

    def _handle(self):
        try:
            host = self._host()
            url = urlsplit(self.path)
            query = parse_qs(url.query, max_num_fields=20)
            if self.command == "POST":
                self._post(url.path, query, host)
            else:
                self._get(url.path, query)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except RequestError as error:
            self._json({"error": str(error)}, error.status)
        except (ValueError, RuntimeError, OSError) as error:
            self._json({"error": str(error)}, HTTPStatus.UNPROCESSABLE_ENTITY)

    do_GET = _handle
    do_HEAD = _handle
    do_POST = _handle


def serve(path, port=8765, *, soundtrack=None, projects=None):
    if not 0 <= port <= 65535:
        raise ValueError("Escolha uma porta entre 0 e 65535.")
    with TemporaryDirectory(prefix="engine25d-web-") as directory:
        editor = WebEditor(path, Path(directory), soundtrack, projects)
        try:
            with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
                server.editor = editor
                print(f"Editor 2.5D em http://127.0.0.1:{server.server_address[1]}", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
        finally:
            editor.executor.shutdown(cancel_futures=True)
