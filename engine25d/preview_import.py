"""Import analyzed audio into the preview scene after validating it."""
import json
import os
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile

from .library import ensure_editable
from .scene import SceneError, _object, load_scene


def add_audio_source(scene_path, source, character, mode, time, *, guitar):
    scene_path, source = scene_path.resolve(), source.resolve()
    ensure_editable(scene_path)
    original = scene_path.read_bytes()
    data = _object(json.loads(original), "Cena")
    entries = data.setdefault("audio_analysis", [])
    if not isinstance(entries, list):
        raise SceneError("audio_analysis deve ser uma lista.")
    try:
        relative = os.path.relpath(source, scene_path.parent)
    except ValueError:
        relative = str(source)
    item = {"src": relative, "character": character, "mode": mode, "time": time}
    if mode == "beats" and not guitar:
        item["action"] = "acenar"
    entries.append(item)

    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=scene_path.parent, suffix=".json",
                                delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        scene = load_scene(temporary)
        if scene_path.read_bytes() != original:
            raise SceneError("O JSON mudou durante a análise. Recarregue a cena antes de tentar de novo.")
        temporary.chmod(stat.S_IMODE(scene_path.stat().st_mode))
        temporary.replace(scene_path)
        return scene
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def ask_audio_options(root, source, characters, time):
    import tkinter as tk
    from tkinter import ttk

    dialog = tk.Toplevel(root, background="#1a1926")
    dialog.title("Importar áudio")
    dialog.transient(root)
    dialog.resizable(False, False)
    frame = ttk.Frame(dialog, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=source.name, wraplength=415).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
    ttk.Label(frame, text="Personagem").grid(row=1, column=0, padx=(0, 12), sticky="w")
    names = tuple(characters)
    chosen = ttk.Combobox(frame, values=names, state="readonly", width=24)
    chosen.set(next((name for name, layer in characters.items() if layer.guitar), names[0]))
    chosen.grid(row=1, column=1, sticky="ew")
    ttk.Label(frame, text="Analisar como").grid(row=2, column=0, sticky="w", pady=7)
    mode = ttk.Combobox(frame, values=("Ataques do riff", "Fala e pausas"), state="readonly", width=24)
    mode.set("Ataques do riff")
    mode.grid(row=2, column=1, sticky="ew", pady=7)
    ttk.Label(frame, text=f"Início na cena: {time:.3f} s").grid(row=3, column=0, columnspan=2, sticky="w", pady=(1, 10))
    answer = []

    def accept():
        answer.extend((chosen.get(), "beats" if mode.get() == "Ataques do riff" else "speech"))
        dialog.destroy()

    controls = ttk.Frame(frame)
    controls.grid(row=4, column=0, columnspan=2, sticky="ew")
    ttk.Button(controls, text="Cancelar", command=dialog.destroy).pack(side="left")
    ttk.Button(controls, text="Adicionar à cena", command=accept).pack(side="right")
    dialog.bind("<Escape>", lambda *_: dialog.destroy())
    dialog.grab_set()
    dialog.wait_window()
    return tuple(answer) if answer else None


def register_drop(root, surface, on_file):
    """Use native file drops when the optional TkDND extension is installed."""
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        TkinterDnD.require(root)
    except (ImportError, RuntimeError):
        return

    def dropped(event):
        paths = root.tk.splitlist(event.data)
        if paths:
            root.after_idle(on_file, Path(paths[0]))
        return event.action

    surface.drop_target_register(DND_FILES)
    surface.dnd_bind("<<Drop>>", dropped)
