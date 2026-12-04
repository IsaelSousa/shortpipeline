"""Visual editor for reusable character styles."""
import json
import tempfile
from dataclasses import replace
from pathlib import Path
from time import monotonic

from .character import ACCESSORIES, ACTION_CHANNELS, ACTION_DURATIONS, PALETTE, STYLE_DEFAULTS, STYLE_OPTIONS, Action, load_character
from .library import AssetLibrary, ensure_editable
from .render import render_frame
from .scene import Scene, _color, _json_object, _track

BACKGROUND = "#1a1926"
FIELDS = {"build": "Corpo", "face": "Rosto", "hair": "Cabelo", "outfit": "Roupa"}
COLORS = {
    "skin": "Pele", "hair": "Cabelo", "clothes": "Roupa", "pants": "Calça",
    "accent": "Detalhes", "eyes": "Olhos", "lips": "Boca",
}
ITEMS = {"earrings": "Argolas", "aviators": "Óculos aviador", "guitar": "Guitarra"}
ACTIONS = {"Aceno": "acenar", "Apontar": "apontar", "Fala": "falar", "Guitarra": "guitarra", "Caminhada": "andar"}


def save_preset(path, style):
    path = Path(path)
    if path.suffix.lower() != ".json":
        raise ValueError("Use a extensão .json para o preset.")
    ensure_editable(path)
    load_character({"id": "editor", "style": style}, "Preset", 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        temporary.write_text(json.dumps(style, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)


def edit_character(source=None, output=None):
    try:
        import tkinter as tk
        from tkinter import colorchooser, filedialog, ttk
        from PIL import ImageTk
    except ImportError as error:
        raise RuntimeError("O editor precisa de uma instalação do Python com Tkinter.") from error

    initial = _json_object(source, "Preset") if source is not None else {}
    load_character({"id": "editor", "style": initial}, "Preset", 4)
    if output is not None and output.suffix.lower() != ".json":
        raise ValueError("Use a extensão .json para o preset.")

    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise RuntimeError(f"O editor precisa de uma sessão gráfica acessível. {error}") from error
    root.title("2.5DEngine · Editor de personagem")
    root.geometry("880x660")
    root.minsize(695, 560)
    root.configure(background=BACKGROUND)
    theme = ttk.Style(root)
    theme.theme_use("clam")
    theme.configure("TFrame", background=BACKGROUND)
    theme.configure("TLabel", background=BACKGROUND, foreground="#f2edf8", font=("TkDefaultFont", 10))
    theme.configure("Heading.TLabel", font=("TkDefaultFont", 15, "bold"))
    theme.configure("TButton", background="#3a3153", foreground="#f6f0ff", padding=(8, 5))
    theme.map("TButton", background=[("active", "#524072")])
    theme.configure("TCheckbutton", background=BACKGROUND, foreground="#eee5fa")
    theme.map("TCheckbutton", background=[("active", BACKGROUND)])
    theme.configure("TCombobox", padding=4)
    theme.configure("TScale", background=BACKGROUND, troughcolor="#372d4b")

    host = ttk.Frame(root, padding=16)
    host.pack(fill="both", expand=True)
    host.columnconfigure(0, weight=1)
    host.rowconfigure(1, weight=1)
    ttk.Label(host, text="Editor de personagem", style="Heading.TLabel").grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
    )
    stage = tk.Canvas(host, width=340, height=400, background="#292138", highlightthickness=0)
    stage.grid(row=1, column=0, sticky="nsew", padx=(0, 17))
    picture = stage.create_image(0, 0)
    tools = ttk.Frame(host)
    tools.grid(row=1, column=1, sticky="new")
    controls = ttk.Frame(host)
    controls.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 2))
    status = ttk.Label(host, foreground="#c7b2df")
    status.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

    fields = {name: tk.StringVar(value=initial.get(name, default)) for name, default in STYLE_DEFAULTS.items()}
    height = tk.DoubleVar(value=initial.get("height", 1))
    accessories = {name: tk.BooleanVar(value=name in initial.get("accessories", [])) for name in ACCESSORIES}
    palette = {**PALETTE, **{name: value for name, value in initial.get("colors", {}).items() if name in PALETTE}}
    color_widgets = {}
    camera = {key: _track(0, key, 4, ()) for key in ("x", "y", "z", "rotation")}
    camera["zoom"] = _track(1, "zoom", 4, ())
    image = None
    loaded = None
    job = None
    started = monotonic()
    selected_action = ""
    target = output

    def current_style():
        return {
            **{name: field.get() for name, field in fields.items()},
            "height": round(height.get(), 3),
            "accessories": [name for name, variable in accessories.items() if variable.get()],
            "colors": dict(palette),
        }

    def redraw():
        nonlocal image
        if loaded is None:
            return
        width, tall = stage.winfo_width(), stage.winfo_height()
        if min(width, tall) <= 1:
            return
        time = monotonic() - started
        character = loaded
        if selected_action and time < ACTION_DURATIONS[selected_action]:
            character = replace(loaded, actions={
                ACTION_CHANNELS[selected_action]: (Action(selected_action, 0, ACTION_DURATIONS[selected_action]),)
            })
        scene = Scene(400, 480, 30, max(4, time), (41, 33, 56), 1000, camera, (character,))
        size = max(1, min(tall, round(width * 480 / 400), 580))
        image = ImageTk.PhotoImage(render_frame(scene, time, max_side=size))
        stage.coords(picture, width / 2, tall / 2)
        stage.itemconfigure(picture, image=image)

    def refresh():
        nonlocal job, loaded, selected_action
        job = None
        style = current_style()
        loaded = load_character({"id": "editor", "style": style, "y": 193, "scale": 0.94},
                                "Preset", 4)
        if not loaded.guitar and selected_action == "guitarra":
            selected_action = ""
        height_label.configure(text=f"{style['height']:.2f}×")
        redraw()

    def schedule(*_):
        nonlocal job
        if job is None:
            job = root.after_idle(refresh)

    def animate():
        if stage.winfo_ismapped():
            redraw()
        root.after(55, animate)

    def choose_color(name):
        rgb = _color(palette[name], name, "RGB")
        _, value = colorchooser.askcolor("#" + bytes(rgb).hex(), parent=root, title=COLORS[name])
        if value:
            palette[name] = value
            color_widgets[name].configure(bg=value, activebackground=value)
            schedule()

    def try_action():
        nonlocal started, selected_action
        action = ACTIONS[action_picker.get()]
        if action == "guitarra" and not loaded.guitar:
            status.configure(text="Ative o acessório Guitarra para tocar.")
            return
        selected_action = action
        started = monotonic()
        status.configure(text="")
        redraw()

    def save():
        nonlocal target
        if target is None:
            destination = filedialog.asksaveasfilename(parent=root, defaultextension=".json",
                                                      filetypes=[("Preset JSON", "*.json")])
            if not destination:
                return
            target = Path(destination)
        try:
            style = current_style()
            save_preset(target, style)
            asset = AssetLibrary().save_character(target.stem, style)
        except (ValueError, OSError) as error:
            status.configure(text=str(error))
            return
        status.configure(text=f"Preset salvo · biblioteca/{asset.id}/{asset.revision}")

    for row, (name, options) in enumerate(STYLE_OPTIONS.items()):
        ttk.Label(tools, text=FIELDS[name]).grid(row=row, column=0, sticky="w", pady=3)
        picker = ttk.Combobox(tools, textvariable=fields[name], values=options, state="readonly", width=17)
        picker.grid(row=row, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=3)
        picker.bind("<<ComboboxSelected>>", schedule)
    ttk.Label(tools, text="Altura").grid(row=4, column=0, sticky="w", pady=7)
    ttk.Scale(tools, variable=height, from_=0.75, to=1.30, command=schedule).grid(
        row=4, column=1, sticky="ew", padx=(10, 5), pady=7
    )
    height_label = ttk.Label(tools, width=6)
    height_label.grid(row=4, column=2, sticky="e")
    ttk.Label(tools, text="Acessórios").grid(row=5, column=0, sticky="w", pady=(6, 3))
    for index, (name, variable) in enumerate(accessories.items(), 6):
        ttk.Checkbutton(tools, text=ITEMS[name], variable=variable, command=schedule).grid(
            row=index, column=1, columnspan=2, sticky="w"
        )
    ttk.Label(tools, text="Paleta").grid(row=9, column=0, sticky="w", pady=(9, 3))
    colors = ttk.Frame(tools)
    colors.grid(row=10, column=0, columnspan=3, sticky="ew")
    for index, (name, label) in enumerate(COLORS.items()):
        rgb = _color(palette[name], name, "RGB")
        color = "#" + bytes(rgb).hex()
        swatch = tk.Button(colors, width=2, background=color, activebackground=color, relief="flat",
                           command=lambda item=name: choose_color(item))
        swatch.grid(row=index // 2, column=index % 2 * 2, sticky="w", padx=(0, 5), pady=3)
        ttk.Label(colors, text=label).grid(row=index // 2, column=index % 2 * 2 + 1, sticky="w", padx=(0, 14))
        color_widgets[name] = swatch

    action_picker = ttk.Combobox(controls, values=tuple(ACTIONS), state="readonly", width=13)
    action_picker.set("Aceno")
    action_picker.pack(side="left", padx=(0, 7))
    ttk.Button(controls, text="Testar ação", command=try_action).pack(side="left")
    ttk.Button(controls, text="Salvar preset", command=save).pack(side="right")
    stage.bind("<Configure>", lambda *_: redraw())
    schedule()
    animate()
    root.mainloop()
