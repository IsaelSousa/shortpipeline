"""Controls for the selected timeline item."""
import math
import tkinter as tk
from tkinter import ttk

from .clips import CAMERA_ONLY_PROPERTIES
from .scene import SceneError


class TimelineInspector:
    def __init__(self, parent, on_edit, on_error):
        self.on_edit, self.on_error = on_edit, on_error
        self.item, self.scene = None, None
        self.widget = ttk.Frame(parent, padding=(13, 8, 3, 8))
        self.widget.columnconfigure(0, weight=1, minsize=205)
        ttk.Label(self.widget, text="Propriedades", style="Title.TLabel").grid(sticky="w", pady=(0, 12))
        self.label = ttk.Label(self.widget, wraplength=202)
        self.label.grid(row=1, sticky="ew", pady=(0, 10))
        self.origin = ttk.Label(self.widget, style="Status.TLabel")
        self.origin.grid(row=2, sticky="w", pady=(0, 12))
        self.values = {
            "frame": tk.StringVar(), "duration": tk.StringVar(), "intensity": tk.StringVar(),
        }
        self.fields = {}
        for index, (key, value) in enumerate(self.values.items()):
            label = ttk.Label(self.widget)
            label.grid(row=3 + 2 * index, sticky="w", pady=(3, 2))
            field = ttk.Entry(self.widget, textvariable=value, width=18)
            field.grid(row=4 + 2 * index, sticky="ew", pady=(0, 6))
            field.bind("<Return>", lambda _: self.apply())
            self.fields[key] = label, field
        self.apply_button = ttk.Button(self.widget, text="Aplicar", command=self.apply)
        self.apply_button.grid(row=9, sticky="ew", pady=(7, 0))
        self.show(None, None)

    def show(self, item, scene):
        self.item, self.scene = item, scene
        if item is None:
            self.label.configure(text="Selecione um item na timeline.")
            self.origin.configure(text="")
        else:
            self.label.configure(text=item.label)
            self.origin.configure(text="Detectado pelo áudio" if item.origin[1] else "Evento da cena")
        values = (
            ("Início (s)", item.time if item else None),
            ("Duração (s)", item.duration if item else None),
            (item.intensity_label if item else "", item.intensity if item else None),
        )
        for key, (label, value) in zip(self.fields, values):
            caption, field = self.fields[key]
            if value is None:
                caption.grid_remove()
                field.grid_remove()
            else:
                caption.configure(text=label)
                self.values[key].set(f"{value:.9g}")
                caption.grid()
                field.grid()
        if item is None:
            self.apply_button.grid_remove()
        else:
            self.apply_button.grid()

    def apply(self):
        if self.item is None:
            return "break"
        try:
            changes = {}
            for key, shown in (("frame", True), ("duration", self.item.duration is not None),
                               ("intensity", self.item.intensity is not None)):
                if shown:
                    raw = float(self.values[key].get().strip().replace(",", "."))
                    if not math.isfinite(raw):
                        raise ValueError
                    if key == "frame":
                        changes[key] = round(raw * self.scene.fps)
                    else:
                        changes[key] = raw
        except ValueError:
            self.on_error(SceneError("Preencha os campos com números válidos."))
            return "break"
        self.on_edit(self.item, **changes)
        return "break"


def ask_clip(root, clips, targets):
    dialog = tk.Toplevel(root, background="#1a1926")
    dialog.title("Inserir clipe")
    dialog.transient(root)
    panel = ttk.Frame(dialog, padding=16)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="Clipe").pack(anchor="w")
    choice = ttk.Combobox(panel, state="readonly", values=tuple(clips), width=29)
    choice.pack(fill="x", pady=(4, 10))
    choice.current(0)
    roles = ttk.Frame(panel)
    roles.pack(fill="x")
    bindings, answer = {}, []

    def rebuild(*_):
        for widget in roles.winfo_children():
            widget.destroy()
        bindings.clear()
        clip = clips[choice.get()]
        for index, (role, viewer) in enumerate(clip["tracks"].items()):
            ttk.Label(roles, text=role).grid(row=index, column=0, sticky="w", padx=(0, 10), pady=3)
            picker = ttk.Combobox(roles, values=targets, state="readonly", width=24)
            picker.grid(row=index, column=1, sticky="ew", pady=3)
            preferred = clip.get("bind", {}).get(role) or (
                "@camera" if CAMERA_ONLY_PROPERTIES.intersection(viewer)
                else next((name for name in targets if name != "@camera"), targets[0])
            )
            picker.set(preferred)
            bindings[role] = picker

    def accept():
        answer.append({"clip": choice.get(), "bind": {role: widget.get() for role, widget in bindings.items()}})
        dialog.destroy()

    choice.bind("<<ComboboxSelected>>", rebuild)
    rebuild()
    buttons = ttk.Frame(panel)
    buttons.pack(fill="x", pady=(12, 0))
    ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text="Inserir", command=accept).pack(side="right")
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()
    dialog.wait_window()
    return answer[0] if answer else None
