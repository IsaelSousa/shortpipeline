"""Tk timeline lanes and drag handles for the scene preview."""
import math
import tkinter as tk
from tkinter import ttk

TRACKS = (
    ("Eventos", ("event",), "#e1b878"),
    ("Clipes", ("action", "play"), "#9473e4"),
    ("Efeitos", ("spark", "shake"), "#dc7ead"),
    ("Áudio", ("sound",), "#59bdba"),
)
ROW = 26
RULER = 24


class TimelineView:
    def __init__(self, parent, on_select, on_seek, on_edit, add_marker, add_clip):
        self.on_select, self.on_seek, self.on_edit = on_select, on_seek, on_edit
        self.items, self.drawn, self.hit_targets = [], {}, {}
        self.scene = None
        self.selection = None
        self.drag = None
        self.ghost = None
        self.playhead = None
        self.frame = 0
        self.zoom = 1
        self.width = 1

        self.widget = ttk.Frame(parent)
        self.widget.columnconfigure(1, weight=1)
        toolbar = ttk.Frame(self.widget)
        toolbar.grid(row=0, columnspan=3, sticky="ew", pady=(6, 4))
        ttk.Label(toolbar, text="Timeline", style="Title.TLabel").pack(side="left")
        ttk.Button(toolbar, text="Novo marcador", command=add_marker).pack(side="left", padx=(11, 4))
        ttk.Button(toolbar, text="Inserir clipe", command=add_clip).pack(side="left")
        ttk.Button(toolbar, text="+", width=3, command=lambda: self.change_zoom(2)).pack(side="right")
        ttk.Button(toolbar, text="−", width=3, command=lambda: self.change_zoom(0.5)).pack(side="right", padx=4)
        self.zoom_label = ttk.Label(toolbar, text="1×")
        self.zoom_label.pack(side="right", padx=(0, 4))
        self.labels = tk.Canvas(self.widget, width=108, height=166, bg="#211d31", highlightthickness=0)
        self.labels.grid(row=1, column=0, sticky="ns")
        self.canvas = tk.Canvas(self.widget, height=166, bg="#252136", highlightthickness=0, cursor="arrow")
        self.canvas.grid(row=1, column=1, sticky="ew")
        horizontal = ttk.Scrollbar(self.widget, orient="horizontal", command=self.canvas.xview)
        horizontal.grid(row=2, column=1, sticky="ew")
        vertical = ttk.Scrollbar(self.widget, orient="vertical", command=self.canvas.yview)
        vertical.grid(row=1, column=2, sticky="ns")

        def sync_labels(first, last):
            vertical.set(first, last)
            self.labels.yview_moveto(first)

        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=sync_labels)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Escape>", lambda _: self.cancel())
        for canvas in (self.canvas, self.labels):
            canvas.bind("<MouseWheel>", lambda event: self.canvas.yview_scroll(-int(event.delta / 120), "units"))
            canvas.bind("<Button-4>", lambda _: self.canvas.yview_scroll(-1, "units"))
            canvas.bind("<Button-5>", lambda _: self.canvas.yview_scroll(1, "units"))

    def update(self, scene, items, selected=None):
        self.scene, self.items = scene, list(items)
        self.selection = selected
        self.draw()

    def change_zoom(self, factor):
        self.zoom = min(16, max(1, self.zoom * factor))
        self.zoom_label.configure(text=f"{self.zoom:g}×")
        self.draw()
        if self.scene is not None:
            playhead = self.x_for(self.frame / self.scene.fps)
            self.canvas.xview_moveto(max(0, playhead - self.canvas.winfo_width() / 2) / (self.width + 18))

    def x_for(self, seconds):
        return 10 + seconds / self.scene.duration * self.width

    def frame_at(self, x):
        estimate = round((x - 10) * self.scene.duration / self.width * self.scene.fps)
        return max(0, min(self.scene.frame_count - 1, estimate))

    def set_playhead(self, frame):
        self.frame = frame
        if self.playhead is not None:
            x = self.x_for(frame / self.scene.fps)
            self.canvas.coords(self.playhead, x, 0, x, self.height)
            self.canvas.tag_raise(self.playhead)

    def _lanes(self):
        for title, kinds, color in TRACKS:
            items = [item for item in self.items if item.kind in kinds]
            lanes = []
            for item in items:
                end = item.time + max(item.duration or 0, self.scene.duration * 15 / self.width)
                for occupied, entries in lanes:
                    if occupied[0] <= item.time + 1e-9:
                        entries.append(item)
                        occupied[0] = end
                        break
                else:
                    lanes.append(([end], [item]))
            if not lanes:
                yield title, color, ()
            for index, (_, entries) in enumerate(lanes):
                yield title if index == 0 else "", color, entries

    def draw(self):
        if self.scene is None:
            return
        c = self.canvas
        c.delete("all")
        self.labels.delete("all")
        self.drawn.clear()
        self.hit_targets.clear()
        self.ghost = None
        self.width = max(1, c.winfo_width() - 20) * self.zoom
        lanes = list(self._lanes())
        self.height = RULER + len(lanes) * ROW
        span = self.width + 20
        c.configure(scrollregion=(0, 0, span, self.height), yscrollincrement=ROW)
        self.labels.configure(scrollregion=(0, 0, 108, self.height), yscrollincrement=ROW)
        self.labels.create_text(12, 12, text="FAIXAS", anchor="w", fill="#b5a4ca", font=("TkDefaultFont", 8, "bold"))
        for index, (title, color, items) in enumerate(lanes):
            y = RULER + index * ROW
            fill = "#2b253b" if index % 2 else "#242034"
            c.create_rectangle(0, y, span, y + ROW, fill=fill, outline="")
            self.labels.create_rectangle(0, y, 108, y + ROW, fill=fill, outline="")
            if title:
                self.labels.create_rectangle(10, y + 8, 13, y + 18, fill=color, outline="")
                self.labels.create_text(21, y + 13, text=title, anchor="w", fill="#e0d4ef")
        preferred = self.scene.duration * 85 / self.width
        magnitude = 10 ** math.floor(math.log10(preferred))
        tick = next(step * magnitude for step in (1, 2, 5, 10) if step * magnitude >= preferred)
        for index in range(int(self.scene.duration / tick) + 1):
            time = index * tick
            x = self.x_for(time)
            c.create_line(x, RULER - 5, x, self.height, fill="#4a405c")
            c.create_text(x + 2, 10, text=f"{time:g} s", anchor="w", fill="#cbbce0", font=("TkDefaultFont", 8))
        for index, (_, color, lane) in enumerate(lanes):
            y = RULER + index * ROW
            for item in lane:
                self.draw_item(item, y, color)
        self.playhead = c.create_line(0, 0, 0, self.height, fill="#fbf5ff", width=2, tags=("playhead",))
        self.set_playhead(self.frame)

    def draw_item(self, item, y, color):
        c = self.canvas
        x = self.x_for(item.time)
        selected = item.key == self.selection
        edge = "#fff2ff" if selected else color
        ids = []
        if item.duration is None:
            fill = color if not item.origin[1] else "#90c6f2"
            ids.append(c.create_polygon(x, y + 5, x + 7, y + 13, x, y + 21, x - 7, y + 13,
                                       fill=fill, outline=edge, width=2 if selected else 1))
            self.drawn[item.key] = (x - 7, y + 5, x + 7, y + 21)
        else:
            end = self.x_for(min(self.scene.duration, item.time + item.duration))
            end = max(x + 14, end)
            ids.append(c.create_rectangle(x, y + 4, end, y + 22, fill=color, outline=edge,
                                         width=2 if selected else 1))
            available = max(0, int((end - x - 17) / 6))
            if available >= 3:
                label = item.label if len(item.label) <= available else item.label[:available - 1] + "…"
                ids.append(c.create_text(x + 4, y + 13, text=label, anchor="w",
                                         fill="#181226", font=("TkDefaultFont", 8, "bold")))
            handle = c.create_rectangle(end - 5, y + 5, end - 1, y + 21, fill="#fffaea", outline="")
            self.hit_targets[handle] = item, True
            self.drawn[item.key] = (x, y + 4, end, y + 22)
        for identifier in ids:
            self.hit_targets[identifier] = item, False

    def _hit(self, x, y):
        for item_id in reversed(self.canvas.find_overlapping(x - 1, y - 1, x + 1, y + 1)):
            if item_id in self.hit_targets:
                return self.hit_targets[item_id]
        return None

    def hover(self, event):
        target = self._hit(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        cursor = "arrow" if target is None else "sb_h_double_arrow" if target[1] else "hand2"
        self.canvas.configure(cursor=cursor)

    def press(self, event):
        self.canvas.focus_set()
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        hit = self._hit(x, y)
        if hit is None:
            self.selection = None
            self.on_select(None)
            self.on_seek(self.frame_at(x))
            self.drag = ("scrub",)
            self.draw()
            return
        item, resize = hit
        self.selection = item.key
        self.on_select(item)
        start = min(self.scene.frame_count - 1, math.ceil(item.time * self.scene.fps - 1e-9))
        self.on_seek(start)
        self.drag = ("resize" if resize else "move", x, item)
        self.draw()

    def move(self, event):
        if self.drag is None or self.scene is None:
            return
        x = self.canvas.canvasx(event.x)
        if self.drag[0] == "scrub":
            self.on_seek(self.frame_at(x))
            return
        mode, origin, item = self.drag
        if abs(x - origin) < 3:
            if self.ghost:
                self.canvas.delete(self.ghost)
                self.ghost = None
            return
        left, top, right, bottom = self.drawn[item.key]
        shift = x - origin
        if mode == "resize":
            right = min(self.x_for(self.scene.duration), max(left + 7, right + shift))
        else:
            frame = self.frame_at(self.x_for(item.time) + shift)
            delta = self.x_for(frame / self.scene.fps) - self.x_for(item.time)
            left, right = left + delta, right + delta
        if self.ghost:
            self.canvas.delete(self.ghost)
        self.ghost = self.canvas.create_rectangle(left, top, right, bottom, dash=(4, 2),
                                                  outline="#ffe6a7", width=2)

    def release(self, event):
        drag, self.drag = self.drag, None
        if self.ghost:
            self.canvas.delete(self.ghost)
            self.ghost = None
        if not drag or drag[0] == "scrub":
            return
        mode, origin, item = drag
        delta = self.canvas.canvasx(event.x) - origin
        if abs(delta) < 3:
            return
        if mode == "move":
            self.on_edit(item, frame=self.frame_at(self.x_for(item.time) + delta))
        else:
            span = item.duration + delta / self.width * self.scene.duration
            span = round(span * self.scene.fps) / self.scene.fps
            end = max(item.min_duration, min(item.max_duration, self.scene.duration - item.time, span))
            self.on_edit(item, duration=end)

    def cancel(self):
        self.drag = None
        if self.ghost:
            self.canvas.delete(self.ghost)
            self.ghost = None
