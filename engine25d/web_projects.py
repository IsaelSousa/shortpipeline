"""Local project catalog and recovery files for the browser editor."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

from .library import AssetLibrary, _slug
from .scene import SceneError, _json_object
from .timeline_document import TimelineDocument


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Workspace:
    def __init__(self, primary, root=None):
        self.primary = Path(primary).resolve()
        self.root = Path(root or os.environ.get("ENGINE25D_PROJECTS") or Path.cwd() / "projects").resolve()
        self.library = AssetLibrary()
        self.session = self.root / ".drafts" / (digest(str(self.primary).encode())[:24] + "-active.json")
        self.assembly = self.root / "montagem.json"

    def documents(self):
        docs = {"initial": self.primary}
        for path in sorted(self.root.glob("*/scene.json")):
            if not path.parent.name.startswith(".") and path.resolve().is_relative_to(self.root):
                docs["project:" + path.parent.name] = path
        return docs

    def key(self, path):
        path = Path(path).resolve()
        return next((key for key, item in self.documents().items() if item.resolve() == path), "initial")

    def path(self, key):
        if not isinstance(key, str) or key not in self.documents():
            raise SceneError("Cena de trabalho não encontrada.")
        return self.documents()[key]

    def assets(self):
        return {f"{asset.kind}:{asset.id}:{asset.revision}": asset for asset in self.library.list()}

    def asset(self, key):
        if not isinstance(key, str) or key not in self.assets():
            raise SceneError("Asset não encontrado na biblioteca.")
        return self.assets()[key]

    def list(self):
        documents = [{"key": key, "name": self.name(path), "draft": self.draft_path(path).is_file()}
                     for key, path in self.documents().items()]
        assets = [{"key": key, "name": asset.name, "kind": asset.kind,
                   "revision": asset.revision[:8], "layout": asset.layout} for key, asset in self.assets().items()]
        return {"documents": documents, "assets": assets}

    def name(self, path):
        return path.parent.name if path.name == "scene.json" and path.parent.parent == self.root else path.stem

    def initial(self):
        if self.session.is_file():
            try:
                return self.path(_json_object(self.session, "Sessão").get("scene"))
            except SceneError:
                pass
        return self.primary

    def remember(self, path):
        write_json(self.session, {"scene": self.key(path)})

    def draft_path(self, path):
        return self.root / ".drafts" / (digest(str(path.resolve()).encode())[:24] + ".json")

    def journal(self, document):
        path = self.draft_path(document.path)
        if path.is_file() and _json_object(path, "Rascunho").get("base") != digest(document.raw):
            fingerprint = digest(path.read_bytes())[:12]
            path.replace(path.with_suffix(f".{fingerprint}.conflict.json"))
        if document.dirty:
            write_json(path, {"base": digest(document.raw), "data": document.data})
        else:
            path.unlink(missing_ok=True)

    def open(self, path):
        document = TimelineDocument(path)
        draft = self.draft_path(document.path)
        if not draft.is_file():
            notice = "Existe um rascunho anterior guardado para recuperar em uma cópia."
            return document, notice if self.conflicts(document) else ""
        stored = _json_object(draft, "Rascunho")
        if stored.get("base") != digest(document.raw):
            return document, "O arquivo mudou fora do editor. O rascunho anterior continua guardado."
        try:
            document._commit(stored.get("data"))
        except SceneError:
            return document, "O rascunho não pôde abrir. Ele continua guardado."
        return document, "Rascunho recuperado automaticamente."

    def conflicts(self, document):
        draft = self.draft_path(document.path)
        alternates = list(draft.parent.glob(f"{draft.stem}.*.conflict.json"))
        if draft.is_file() and _json_object(draft, "Rascunho").get("base") != digest(document.raw):
            alternates.append(draft)
        return sorted(alternates, key=lambda path: path.stat().st_mtime_ns, reverse=True)

    def recover_copy(self, document, name):
        draft = self.draft_path(document.path)
        alternates = self.conflicts(document)
        source = _json_object(alternates[0] if alternates else draft, "Rascunho")
        asset = self.library.save_scene_data(name, source["data"], source=document.path)
        return self.copy(asset, name)

    def destination(self, name):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise SceneError("Digite um nome para a cena de até 80 caracteres.")
        stem = _slug(name.strip())
        target = self.root / stem
        index = 2
        while target.exists():
            target = self.root / f"{stem}-{index}"
            index += 1
        return target

    def create(self, name):
        path = self.destination(name) / "scene.json"
        write_json(path, {"width": 840, "height": 520, "fps": 30, "duration": 5, "background": "#181722",
                          "layers": [{"type": "group", "id": "cena"}]})
        self.library.save("scene", path, name=name)
        return path

    def copy(self, asset, name):
        if asset.kind != "scene":
            raise SceneError("Escolha um asset de cena.")
        return self.library.use(asset.directory, self.destination(name))
