"""Local preview and timeline editor backed by the export renderer and mixer."""
from pathlib import Path
from time import monotonic

from .character import Character
from .library import AssetLibrary
from .preview_audio import PreviewAudio
from .preview_import import add_audio_source, ask_audio_options, register_drop
from .render import render_frame
from .timeline_document import TimelineDocument


def preview_scene(path, soundtrack=None):
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog, ttk
        from PIL import ImageTk

        from .timeline_inspector import TimelineInspector, ask_clip
        from .timeline_view import TimelineView
    except ImportError as error:
        raise RuntimeError("A prévia precisa de uma instalação do Python com Tkinter.") from error

    path = Path(path)
    document = TimelineDocument(path)
    scene = document.scene
    if soundtrack is not None:
        soundtrack = soundtrack.resolve()
        if not soundtrack.is_file():
            raise ValueError(f"Arquivo de áudio não encontrado ({soundtrack}).")
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise RuntimeError(f"A prévia precisa de uma sessão gráfica acessível. {error}") from error
    root.geometry("1120x760")
    root.minsize(790, 595)
    root.configure(background="#1a1926")

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background="#1a1926")
    style.configure("TLabel", background="#1a1926", foreground="#f2edf8", font=("TkDefaultFont", 10))
    style.configure("Title.TLabel", font=("TkDefaultFont", 12, "bold"))
    style.configure("Status.TLabel", foreground="#baa9cf")
    style.configure("TButton", background="#302a43", foreground="#f2edf8", padding=(8, 5))
    style.map("TButton", background=[("active", "#493964")], foreground=[("active", "#ffffff")])

    host = ttk.Frame(root, padding=12)
    host.pack(expand=True, fill="both")
    top = ttk.Frame(host)
    top.pack(fill="x", pady=(0, 9))
    title = ttk.Label(top, style="Title.TLabel")
    title.pack(side="left")
    status = ttk.Label(top, style="Status.TLabel")
    status.pack(side="right")

    workbench = ttk.Frame(host)
    workbench.pack(expand=True, fill="both")
    viewport = tk.Canvas(workbench, width=1, height=1, background="#100f19", highlightthickness=0)
    viewport.pack(side="left", expand=True, fill="both")
    image_item = viewport.create_image(0, 0)

    selected_frame = 0
    selection = None
    queued = None
    playing = None
    sound_on = True
    with_sound = False
    play_from = 0
    image = None
    audio = PreviewAudio()
    audio_poll = None

    def draw():
        nonlocal image, queued
        queued = None
        width, height = viewport.winfo_width(), viewport.winfo_height()
        if width <= 1 or height <= 1:
            return
        scale = min(1, width / scene.width, height / scene.height, 900 / max(scene.width, scene.height))
        max_side = max(1, round(scale * max(scene.width, scene.height)))
        image = ImageTk.PhotoImage(render_frame(scene, selected_frame / scene.fps, max_side=max_side))
        viewport.coords(image_item, width / 2, height / 2)
        viewport.itemconfigure(image_item, image=image)
        clock.configure(text=f"{selected_frame / scene.fps:.3f} s   ·   {selected_frame + 1} / {scene.frame_count}")
        timeline.set_playhead(selected_frame)

    def request_draw(*_):
        nonlocal queued
        if queued is None:
            queued = root.after_idle(draw)

    def pause():
        nonlocal playing
        playing = None
        audio.pause()
        play.configure(text="Reproduzir")

    def seek(frame):
        nonlocal selected_frame
        selected_frame = max(0, min(scene.frame_count - 1, frame))
        request_draw()

    def scrub(frame):
        pause()
        seek(frame)

    def change_frame(delta):
        scrub(selected_frame + delta)

    def tick(start):
        if playing != start:
            return
        elapsed = monotonic() - start
        position = audio.position() if with_sound else None
        if with_sound and position is None and elapsed < 0.6:
            root.after(20, lambda: tick(start))
            return
        if position is None:
            position = play_from + max(0, elapsed - (0.6 if with_sound else 0))
        frame = max(selected_frame, int(position * scene.fps + 1e-6))
        update_status()
        if frame >= scene.frame_count:
            seek(scene.frame_count - 1)
            pause()
        else:
            seek(frame)
            root.after(25, lambda: tick(start))

    def toggle():
        nonlocal playing, with_sound, play_from
        if playing is not None:
            pause()
        elif audio.mix is None:
            if selected_frame == scene.frame_count - 1:
                seek(0)
            play_from = selected_frame / scene.fps
            with_sound = sound_on and audio.play(play_from)
            playing = monotonic()
            play.configure(text="Pausar")
            tick(playing)

    def update_status():
        status.configure(text=f"{scene.width} × {scene.height}   {scene.fps} fps   ·   {audio.status}")

    def poll_audio():
        nonlocal audio_poll
        audio_poll = None
        ready = audio.update()
        update_status()
        play.state(("!disabled",) if ready else ("disabled",))
        if not ready:
            audio_poll = root.after(60, poll_audio)

    def prepare_audio():
        nonlocal audio_poll
        if audio_poll is not None:
            root.after_cancel(audio_poll)
            audio_poll = None
        audio.prepare(scene, soundtrack)
        poll_audio()

    def toggle_sound():
        nonlocal sound_on
        resume = playing is not None
        pause()
        sound_on = not sound_on
        mute.configure(text="Som: ligado" if sound_on else "Som: mudo")
        if resume:
            toggle()

    def announce(text):
        feedback.configure(text=text)

    def update_title():
        caption = path.stem + ("  •" if document.dirty else "")
        title.configure(text=caption)
        root.title(f"2.5DEngine · {caption}")
        undo_button.state(("!disabled",) if document.undo_stack else ("disabled",))
        redo_button.state(("!disabled",) if document.redo_stack else ("disabled",))

    def selected(item):
        nonlocal selection
        selection = item.key if item else None
        inspector.show(item, scene)
        if item is None:
            announce("Arraste um item para mover o evento. Use a borda clara para ajustar a duração.")
        elif item.duration is None:
            announce(item.label)
        else:
            announce(f"{item.label} · mover mantém os efeitos do mesmo evento juntos.")

    def sound_signature(value):
        return tuple((event.time, event.sound) for event in value.events if event.sound is not None)

    def update_document(*, force_audio=False, seek_selection=False):
        nonlocal scene
        mix_changed = force_audio or sound_signature(scene) != sound_signature(document.scene)
        scene = document.scene
        items = list(document.items())
        item = next((entry for entry in items if entry.key == selection), None)
        selected(item)
        timeline.update(scene, items, selection)
        update_title()
        if mix_changed:
            prepare_audio()
        frame = round(item.time * scene.fps) if seek_selection and item else selected_frame
        seek(frame)

    def edit_item(item, **fields):
        pause()
        try:
            if document.edit(item, **fields):
                update_document(seek_selection="frame" in fields)
                announce("Alteração na prévia. Salve a cena para guardar esta versão.")
        except (ValueError, OSError) as error:
            announce(str(error))

    def history(operation):
        pause()
        try:
            if operation():
                update_document(seek_selection=True)
        except (ValueError, OSError) as error:
            announce(str(error))

    def insert(description):
        nonlocal selection
        try:
            selection = document.add_event(selected_frame, description)
            update_document(seek_selection=True)
        except (ValueError, OSError) as error:
            announce(str(error))

    def add_marker():
        pause()
        label = simpledialog.askstring("Novo marcador", "Nome do evento", parent=root)
        if label and label.strip():
            insert({"label": label.strip(), "marker": True})

    def add_clip():
        pause()
        clips = document.scene.clip_specs
        if not clips:
            announce("Esta cena ainda não tem clipes definidos em clips no JSON.")
            return
        play_spec = ask_clip(root, clips, tuple(scene.composition.nodes))
        if play_spec is not None:
            insert({"label": play_spec["clip"], "play": play_spec})

    def save_asset():
        pause()
        try:
            changed = document.save()
            saved = AssetLibrary().save("scene", path, soundtrack=soundtrack)
        except (ValueError, OSError) as error:
            update_title()
            messagebox.showerror("Salvar cena", str(error), parent=root)
            return False
        update_title()
        verb = "Alterações salvas" if changed else "Cena guardada"
        announce(f"{verb} · {saved.id} · {saved.revision}")
        return True

    def confirm_pending(action):
        if not document.dirty:
            return True
        decision = messagebox.askyesnocancel(
            action, "Salvar as alterações da timeline antes de continuar?", parent=root
        )
        return decision is False or bool(decision and save_asset())

    def reload_scene():
        pause()
        if not confirm_pending("Recarregar JSON"):
            return
        try:
            document.reload()
            update_document(force_audio=True)
        except (ValueError, OSError) as error:
            announce(str(error))

    def import_file(source=None):
        characters = {layer.id: layer for layer in scene.layers if isinstance(layer, Character)}
        if not characters:
            messagebox.showinfo("Importar áudio", "Adicione um personagem à cena para receber a animação.", parent=root)
            return
        pause()
        if not confirm_pending("Importar áudio"):
            return
        if source is None:
            filename = filedialog.askopenfilename(parent=root, title="Escolher áudio", filetypes=[
                ("Áudio", "*.wav *.flac *.mp3 *.m4a *.ogg *.opus *.aac *.aiff"), ("Todos os arquivos", "*"),
            ])
            if not filename:
                return
            source = Path(filename)
        time = selected_frame / scene.fps
        options = ask_audio_options(root, source, characters, time)
        if options is None:
            return
        identity, mode = options
        announce("Analisando áudio…")
        root.update_idletasks()
        try:
            add_audio_source(path, source, identity, mode, time, guitar=characters[identity].guitar)
            document.reload()
            update_document(force_audio=True)
        except (ValueError, OSError) as error:
            messagebox.showerror("Importar áudio", str(error), parent=root)

    def close():
        pause()
        if confirm_pending("Fechar prévia"):
            root.destroy()

    def key_transport(event, command):
        if isinstance(event.widget, (tk.Entry, ttk.Entry, ttk.Combobox)):
            return None
        command()
        return "break"

    def shortcut(command):
        command()
        return "break"

    inspector = TimelineInspector(workbench, edit_item, lambda error: announce(str(error)))
    inspector.widget.pack(side="right", fill="y")
    timeline = TimelineView(host, selected, scrub, edit_item, add_marker, add_clip)
    timeline.widget.pack(fill="x")
    buttons = ttk.Frame(host)
    buttons.pack(fill="x", pady=(5, 0))
    clock = ttk.Label(buttons)
    clock.pack(side="right")
    feedback = ttk.Label(host, style="Status.TLabel", wraplength=850)
    feedback.pack(fill="x", pady=(6, 0))

    play = ttk.Button(buttons, text="Reproduzir", command=toggle)
    play.pack(side="left", padx=(0, 7))
    ttk.Button(buttons, text="‹ Quadro", command=lambda: change_frame(-1)).pack(side="left", padx=3)
    ttk.Button(buttons, text="Quadro ›", command=lambda: change_frame(1)).pack(side="left", padx=3)
    mute = ttk.Button(buttons, text="Som: ligado", command=toggle_sound)
    mute.pack(side="left", padx=(6, 7))
    undo_button = ttk.Button(buttons, text="Desfazer", command=lambda: history(document.undo))
    undo_button.pack(side="left", padx=3)
    redo_button = ttk.Button(buttons, text="Refazer", command=lambda: history(document.redo))
    redo_button.pack(side="left", padx=3)
    ttk.Button(buttons, text="Recarregar JSON", command=reload_scene).pack(side="left", padx=3)
    ttk.Button(top, text="Importar áudio", command=import_file).pack(side="left", padx=12)
    ttk.Button(top, text="Salvar cena", command=save_asset).pack(side="left")

    register_drop(root, viewport, import_file)
    viewport.bind("<Configure>", request_draw)
    root.bind("<space>", lambda event: key_transport(event, toggle))
    root.bind("<Left>", lambda event: key_transport(event, lambda: change_frame(-1)))
    root.bind("<Right>", lambda event: key_transport(event, lambda: change_frame(1)))
    root.bind("<Control-z>", lambda _: shortcut(lambda: history(document.undo)))
    root.bind("<Control-y>", lambda _: shortcut(lambda: history(document.redo)))
    root.bind("<Control-s>", lambda _: shortcut(save_asset))
    root.protocol("WM_DELETE_WINDOW", close)
    try:
        update_document(force_audio=True)
        root.mainloop()
    finally:
        audio.close()
