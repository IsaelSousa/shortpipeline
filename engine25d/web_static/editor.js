"use strict";

const $ = (id) => document.getElementById(id);
const tracks = [
  {name: "Eventos", kinds: ["event"], color: "var(--gold)"},
  {name: "Clipes", kinds: ["action", "play"], color: "var(--violet)"},
  {name: "Efeitos", kinds: ["spark", "shake"], color: "var(--pink)"},
  {name: "Áudio", kinds: ["sound"], color: "var(--teal)"},
];
const kindLabels = {
  event: "Marcador", action: "Ação", play: "Clipe", spark: "Faíscas", shake: "Tremor", sound: "Áudio",
};
const video = $("video");
const poster = $("poster");
const timeline = $("timeline-scroll");
const content = $("track-content");
let scene = null;
let frame = 0;
let selected = null;
let selectionKeys = new Set();
let zoom = 1;
let snapping = true;
let rulerWidth = 1;
let drag = null;
let pending = false;
let playing = false;
let pendingPlay = false;
let playToken = 0;
let frameToken = 0;
let pictureTimer;
let previewRevision = null;
let droppedFile = null;
let exporting = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function notice(message, error = false) {
  $("feedback").textContent = message;
  $("feedback").classList.toggle("error", error);
}

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 409 && scene) adopt(await api("/api/state"), null);
    throw new Error(data.error || "O editor não conseguiu carregar a operação.");
  }
  return data;
}

function post(url, body) {
  return api(url, {
    method: "POST",
    headers: {"X-Engine25D": "1", "Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
}

function selectedItem() {
  return scene?.items.find((item) => item.key === selected) || null;
}

function itemLabel(item) {
  if (item.kind === "sound" && /^[0-9a-f]{24}\./i.test(item.label)) {
    return item.origin[1] === "audio" ? "Trilha analisada" : "Faixa de áudio";
  }
  return item.label.replace(/\s·\s[0-9a-f]{24}$/i, "");
}

function formatTime(value) {
  const stamp = Math.floor(value / scene.fps);
  return [Math.floor(stamp / 60), stamp % 60, value % scene.fps]
    .map((part) => String(part).padStart(2, "0")).join(":");
}

function showPlayhead() {
  if (!scene) return;
  $("playhead").style.left = `${Math.min(rulerWidth - 1, (frame / scene.fps) / scene.duration * rulerWidth)}px`;
  $("timecode").value = formatTime(frame);
  $("frame-count").textContent = `Quadro ${frame + 1} de ${scene.frame_count}`;
}

function queuePicture() {
  const token = ++frameToken;
  clearTimeout(pictureTimer);
  if (!scene || playing) return;
  pictureTimer = setTimeout(() => {
    const revision = scene.revision;
    const requested = frame;
    const image = new Image();
    image.onload = () => {
      if (token === frameToken && !playing && requested === frame && revision === scene.revision) {
        poster.src = image.src;
      }
    };
    image.src = `/api/frame?revision=${revision}&frame=${requested}`;
  }, 30);
}

function setFrame(value) {
  frame = Math.max(0, Math.min(scene.frame_count - 1, value));
  showPlayhead();
  queuePicture();
  showLightAngle();
  queueSideView();
}

function inspector() {
  const item = selectedItem();
  $("inspector-empty").hidden = !!item;
  $("inspector-form").hidden = !item;
  if (!item) return;
  $("selection-kind").textContent = kindLabels[item.kind];
  $("selection-label").textContent = itemLabel(item);
  $("selection-origin").textContent = item.origin[1] ? "Detectado pelo áudio" : "Evento da cena";
  const start = $("field-start");
  start.value = Number(item.time.toFixed(8));
  start.max = (scene.frame_count - 1) / scene.fps + 1e-8;
  $("duration-row").hidden = item.duration === null;
  $("intensity-row").hidden = item.intensity === null;
  const duration = $("field-duration");
  duration.disabled = item.duration === null;
  if (!duration.disabled) {
    duration.value = Number(item.duration.toFixed(8));
    duration.min = item.min_duration;
    duration.max = item.max_duration;
  }
  const intensity = $("field-intensity");
  intensity.disabled = item.intensity === null;
  if (!intensity.disabled) {
    intensity.value = item.intensity;
    intensity.min = item.min_intensity;
    intensity.max = item.max_intensity;
    $("intensity-label").textContent = item.intensity_label;
  }
}

function select(key, {toggle = false, keep = false} = {}) {
  if (!key) selectionKeys.clear();
  else if (toggle) {
    if (selectionKeys.has(key)) selectionKeys.delete(key);
    else selectionKeys.add(key);
  } else if (!keep || !selectionKeys.has(key)) {
    selectionKeys = new Set([key]);
  }
  selected = selectionKeys.has(key) ? key : [...selectionKeys].at(-1) || null;
  inspector();
  content.querySelectorAll("[data-key]").forEach((node) => {
    const current = selectionKeys.has(node.dataset.key);
    node.classList.toggle("selected", current);
    node.setAttribute("aria-pressed", String(current));
  });
  buttonState();
}

function bands() {
  return tracks.map((track) => {
    const lanes = [];
    for (const item of scene.items.filter((entry) => track.kinds.includes(entry.kind))) {
      const stop = item.time + Math.max(item.duration || 0, scene.duration * 17 / rulerWidth);
      const free = lanes.findIndex((lane) => lane.stop <= item.time + 1e-8);
      if (free < 0) lanes.push({stop, items: [item]});
      else {
        lanes[free].stop = stop;
        lanes[free].items.push(item);
      }
    }
    return {...track, lanes: lanes.length ? lanes : [{items: []}]};
  });
}

function xFor(seconds) {
  return seconds / scene.duration * rulerWidth;
}

function drawTimeline() {
  if (!scene) return;
  const left = timeline.scrollLeft;
  const top = timeline.scrollTop;
  const labelWidth = $("track-labels").getBoundingClientRect().width || 108;
  rulerWidth = Math.floor(Math.max(120, timeline.clientWidth - labelWidth) * zoom);
  content.style.width = `${rulerWidth}px`;

  const labels = document.createDocumentFragment();
  labels.append(el("div", "ruler-label", "Faixas"));
  const lanes = document.createDocumentFragment();
  const ruler = el("div", "ruler");
  lanes.append(ruler);
  const base = scene.duration * 86 / rulerWidth;
  const magnitude = 10 ** Math.floor(Math.log10(base));
  const step = [1, 2, 5, 10].find((number) => number * magnitude >= base) * magnitude;
  for (let index = 0; index <= scene.duration / step + 1e-9; index++) {
    const seconds = index * step;
    const tick = el("span", "tick", `${Number(seconds.toPrecision(5))} s`);
    const gridLine = el("i", "grid-line");
    const offset = `${xFor(seconds)}px`;
    tick.style.left = offset;
    gridLine.style.left = offset;
    ruler.append(tick);
    lanes.append(gridLine);
  }
  let parity = 0;
  for (const band of bands()) {
    const label = el("div", "band-label", band.name);
    label.style.setProperty("--lane-accent", band.color);
    label.style.height = `${29 * band.lanes.length}px`;
    labels.append(label);
    for (const track of band.lanes) {
      const lane = el("div", parity++ % 2 ? "lane alt" : "lane");
      lane.style.setProperty("--lane-accent", band.color);
      for (const item of track.items) {
        const marker = item.duration === null;
        const button = el("button", marker ? `marker${item.origin[1] ? " auto" : ""}` : "clip");
        button.type = "button";
        button.dataset.key = item.key;
        const name = itemLabel(item);
        button.title = `${name} · ${item.time.toFixed(3)} s`;
        button.setAttribute("aria-label", name);
        button.style.left = `${Math.min(rulerWidth - 2, xFor(item.time))}px`;
        if (!marker) {
          button.style.width = `${Math.max(17, xFor(Math.min(item.duration, scene.duration - item.time)))}px`;
          button.append(el("span", "", name));
          const grip = el("span", "resize");
          grip.setAttribute("aria-hidden", "true");
          button.append(grip);
        }
        lane.append(button);
      }
      lanes.append(lane);
    }
  }
  $("track-labels").replaceChildren(labels);
  $("track-lanes").replaceChildren(lanes);
  timeline.scrollLeft = left;
  timeline.scrollTop = top;
  select(selected, {keep: true});
  showPlayhead();
}

function adopt(state, selection) {
  const previous = scene?.revision;
  const switched = scene && scene.project !== state.project;
  scene = state;
  if (switched) {
    frame = 0;
    selected = null;
    selectionKeys.clear();
  }
  if (previous !== scene.revision) stopPlayback();
  if (selection !== undefined) {
    selected = selection;
    selectionKeys = new Set(selection ? [selection] : []);
  }
  selectionKeys = new Set([...selectionKeys].filter((key) => scene.items.some((item) => item.key === key)));
  if (!selectedItem()) selected = [...selectionKeys].at(-1) || null;
  $("scene-name").textContent = scene.name;
  $("scene-name").dataset.dirty = String(scene.dirty);
  $("resolution").textContent = `${scene.width} × ${scene.height} · ${scene.fps} fps`;
  $("total-time").textContent = `${scene.duration.toFixed(2)} s`;
  showOptics();
  drawTimeline();
  setFrame(frame);
  buttonState();
}

function buttonState() {
  for (const id of ["save", "reload", "add-marker", "previous", "next"]) $(id).disabled = !scene || pending;
  $("play").disabled = !scene || pending;
  $("export").disabled = !scene || pending || exporting;
  $("undo").disabled = !scene?.undo || pending;
  $("redo").disabled = !scene?.redo || pending;
  $("add-clip").disabled = !scene?.clips.length || pending;
  $("add-audio").disabled = !scene?.characters.length || pending;
  $("library-open").disabled = !scene || pending;
  $("sequence-open").disabled = !scene || pending;
  const item = selectedItem();
  $("duplicate-item").disabled = pending || !item || selectionKeys.size > 1;
  $("split-item").disabled = pending || selectionKeys.size !== 1 ||
    !["play", "action", "sound"].includes(item?.kind) || item?.origin[1] === "audio";
  $("delete-item").disabled = pending || !selectionKeys.size;
}

async function change(op, values = {}) {
  if (!scene || pending) return false;
  stopPlayback();
  pending = true;
  buttonState();
  try {
    const result = await post("/api/change", {op, revision: scene.revision, ...values});
    adopt(result.state, result.selection ?? (op === "delete" ? null : undefined));
    if ("frame" in values) setFrame(values.frame);
    notice(result.notice || (result.state.dirty ? "Rascunho salvo automaticamente. Salve a cena para registrar uma revisão." : "Cena carregada."));
    return true;
  } catch (error) {
    notice(error.message, true);
    return false;
  } finally {
    pending = false;
    buttonState();
  }
}

function stopPlayback() {
  ++playToken;
  pendingPlay = false;
  playing = false;
  video.pause();
  video.hidden = true;
  poster.hidden = false;
  $("stage-progress").hidden = true;
  $("play").setAttribute("aria-label", "Reproduzir");
  queuePicture();
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function renderJob(kind, version, update, alive) {
  let job = await post("/api/jobs", {kind, revision: version});
  while (job.status !== "ready") {
    if (!alive()) return null;
    if (job.status === "failed") throw new Error(job.error);
    update(job.progress);
    await sleep(240);
    if (!alive()) return null;
    job = await api(`/api/jobs/${job.id}`);
  }
  return alive() ? job : null;
}

async function togglePlayback() {
  if (!scene || pending) return;
  if (playing || pendingPlay) {
    stopPlayback();
    return;
  }
  const token = ++playToken;
  const version = scene.revision;
  const alive = () => token === playToken && version === scene.revision;
  if (frame === scene.frame_count - 1) setFrame(0);
  pendingPlay = true;
  $("play").setAttribute("aria-label", "Pausar");
  try {
    if (previewRevision !== version) {
      $("stage-progress").hidden = false;
      $("preview-progress").value = 0;
      const result = await renderJob("preview", version,
        (progress) => { $("preview-progress").value = progress * 100; }, alive);
      if (!result) return;
      await new Promise((resolve, reject) => {
        const done = () => {
          video.removeEventListener("loadedmetadata", loaded);
          video.removeEventListener("error", failed);
        };
        const loaded = () => { done(); resolve(); };
        const failed = () => { done(); reject(new Error("O navegador não abriu o vídeo da prévia.")); };
        video.addEventListener("loadedmetadata", loaded);
        video.addEventListener("error", failed);
        video.src = result.url;
        video.load();
      });
      if (!alive()) return;
      previewRevision = version;
    }
    video.currentTime = frame / scene.fps;
    video.hidden = false;
    poster.hidden = true;
    playing = true;
    pendingPlay = false;
    $("stage-progress").hidden = true;
    await video.play();
    if (!alive()) return;
    const follow = () => {
      if (!alive() || !playing) return;
      frame = Math.min(scene.frame_count - 1, Math.floor(video.currentTime * scene.fps + 1e-6));
      showPlayhead();
      requestAnimationFrame(follow);
    };
    requestAnimationFrame(follow);
  } catch (error) {
    if (alive()) {
      stopPlayback();
      if (error.name === "NotAllowedError") notice("Prévia pronta. Clique em Reproduzir para ouvir.");
      else notice(error.message, true);
    }
  }
}

async function exportScene() {
  if (!scene || exporting || pending) return;
  exporting = true;
  buttonState();
  const version = scene.revision;
  try {
    $("export").textContent = "Exportando…";
    const result = await renderJob("export", version, (progress) => {
      $("export").textContent = `Exportando ${Math.floor(progress * 100)}%`;
    }, () => true);
    const download = el("a");
    download.href = result.url;
    download.download = `${scene.name}.mp4`;
    document.body.append(download);
    download.click();
    download.remove();
    notice("MP4 pronto. A revisão renderizada foi guardada na biblioteca.");
  } catch (error) {
    notice(error.message, true);
  } finally {
    exporting = false;
    $("export").textContent = "Exportar MP4";
    buttonState();
  }
}

function snap(time) {
  return Math.max(0, Math.min(scene.frame_count - 1, Math.round(time * scene.fps)));
}

function scrub(clientX) {
  const box = content.getBoundingClientRect();
  setFrame(snap((clientX - box.left) * scene.duration / rulerWidth));
}

content.addEventListener("pointerdown", (event) => {
  if (!scene || pending || event.button !== 0) return;
  stopPlayback();
  const button = event.target.closest("[data-key]");
  const item = scene.items.find((candidate) => candidate.key === button?.dataset.key);
  if (item) {
    const toggle = event.ctrlKey || event.metaKey || event.shiftKey;
    select(item.key, {toggle, keep: !toggle});
    setFrame(Math.min(scene.frame_count - 1, Math.ceil(item.time * scene.fps - 1e-9)));
    if (toggle) {
      notice(`${selectionKeys.size} itens selecionados.`);
      event.preventDefault();
      return;
    }
    const resize = event.target.classList.contains("resize");
    const keys = [...selectionKeys];
    const linked = new Set(scene.items.filter((candidate) => keys.includes(candidate.key))
      .map((candidate) => candidate.origin.join(":")));
    const outside = scene.items.filter((candidate) => !linked.has(candidate.origin.join(":")));
    const anchors = [0, scene.duration, ...outside.flatMap((candidate) => [
      candidate.time, candidate.time + (candidate.duration ?? 0),
    ])];
    drag = {id: event.pointerId, x: event.clientX, mode: resize ? "resize" : "move", item, button, keys, anchors};
    notice(itemLabel(item));
  } else {
    scrub(event.clientX);
    drag = {id: event.pointerId, mode: "scrub"};
  }
  content.setPointerCapture(event.pointerId);
  event.preventDefault();
});

function edgeSnap(time, extent, bypass) {
  if (!snapping || bypass) return time;
  let best = 9 * scene.duration / rulerWidth;
  let result = time;
  for (const anchor of drag.anchors) {
    for (const position of [time, time + extent]) {
      const distance = Math.abs(anchor - position);
      if (distance < best) {
        best = distance;
        result = time + anchor - position;
      }
    }
  }
  return result;
}

function dragValue(delta, bypass) {
  const item = drag.item;
  const change = delta * scene.duration / rulerWidth;
  if (drag.mode === "move") return {frame: snap(edgeSnap(item.time + change, item.duration ?? 0, bypass))};
  const end = edgeSnap(item.time + item.duration + change, 0, bypass);
  const estimate = Math.round((end - item.time) * scene.fps) / scene.fps;
  return {duration: Math.max(item.min_duration, Math.min(item.max_duration, scene.duration - item.time, estimate))};
}

content.addEventListener("pointermove", (event) => {
  if (drag?.id !== event.pointerId) return;
  if (drag.mode === "scrub") {
    scrub(event.clientX);
    return;
  }
  const diff = event.clientX - drag.x;
  const ghost = $("drag-ghost");
  ghost.hidden = Math.abs(diff) < 3;
  if (ghost.hidden) return;
  const trackBox = content.getBoundingClientRect();
  const itemBox = drag.button.getBoundingClientRect();
  const values = dragValue(diff, event.altKey);
  ghost.style.left = `${xFor(values.frame === undefined ? drag.item.time : values.frame / scene.fps)}px`;
  ghost.style.top = `${itemBox.top - trackBox.top}px`;
  ghost.style.width = `${values.duration === undefined ? itemBox.width : Math.max(17, xFor(values.duration))}px`;
});

function endDrag(event, cancel) {
  if (drag?.id !== event.pointerId) return;
  $("drag-ghost").hidden = true;
  const diff = event.clientX - drag.x;
  const active = drag;
  const edit = !cancel && active.item && Math.abs(diff) >= 3 ? dragValue(diff, event.altKey) : null;
  drag = null;
  if (edit && "frame" in edit) {
    const delta = edit.frame - snap(active.item.time);
    change("move", {keys: active.keys, delta}).then((moved) => {
      if (moved) setFrame(snap(selectedItem()?.time ?? edit.frame / scene.fps));
    });
  } else if (edit) change("edit", {key: active.item.key, ...edit});
}

content.addEventListener("pointerup", (event) => endDrag(event, false));
content.addEventListener("pointercancel", (event) => endDrag(event, true));
content.addEventListener("click", (event) => {
  // Keyboard activation produces a click without pointer coordinates.
  if (event.detail !== 0) return;
  const key = event.target.closest("[data-key]")?.dataset.key;
  if (key) {
    stopPlayback();
    select(key);
    setFrame(snap(selectedItem().time));
  }
});

function zoomBy(multiplier) {
  zoom = Math.max(1, Math.min(16, zoom * multiplier));
  $("zoom-label").value = `${zoom * 100}%`;
  drawTimeline();
  timeline.scrollLeft = Math.max(0, xFor(frame / scene.fps) - timeline.clientWidth * 0.45);
}

$("inspector-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const item = selectedItem();
  if (!item) return;
  const options = {key: item.key, frame: Math.round($("field-start").valueAsNumber * scene.fps)};
  if (item.duration !== null) options.duration = $("field-duration").valueAsNumber;
  if (item.intensity !== null) options.intensity = $("field-intensity").valueAsNumber;
  if (Object.values(options).some((value) => typeof value === "number" && !Number.isFinite(value))) {
    notice("Preencha os campos com valores válidos.", true);
    return;
  }
  change("edit", options);
});

function options(selectElement, texts) {
  selectElement.replaceChildren(...texts.map((text) => {
    const option = el("option", "", text);
    option.value = text;
    return option;
  }));
}

let opticsDrag = null;
let sideTimer;
let sideState = null;
let sideDrag = null;

function queueSideView() {
  clearTimeout(sideTimer);
  if (!scene || !$("side-view").open) return;
  const version = scene.revision;
  const requested = frame;
  sideTimer = setTimeout(async () => {
    try {
      const side = await api(`/api/side?revision=${version}&frame=${requested}`);
      if (scene.revision !== version || frame !== requested) return;
      sideState = side;
      opticsOptions("side-layer", side.layers.filter(({index}) => index !== null).map(({index, name}) => [index, name]));
      showPlane();
    } catch (error) {
      notice(error.message, true);
    }
  }, 60);
}

function sideLayer() {
  return sideState?.layers.find((layer) => String(layer.index) === $("side-layer").value);
}

function showPlane() {
  const tilt = sideLayer()?.tilt;
  for (const [index, id] of ["side-pitch", "side-yaw"].entries()) {
    $(id).disabled = tilt == null;
    $(id).value = tilt?.[index] ?? "";
  }
  drawSideView();
}

function drawSideView() {
  if (!sideState) return null;
  const canvas = $("side-canvas");
  const ctx = canvas.getContext("2d");
  const {camera, focus, lights, layers} = sideState;
  const points = [camera, [focus, camera[1]], ...lights.flat(),
    ...layers.flatMap((layer) => layer.outline || [[layer.z, layer.y]])];
  const z = points.map((point) => point[0]);
  const y = points.map((point) => point[1]);
  const near = Math.min(...z) - 25;
  const top = Math.min(...y) - 25;
  const xScale = (canvas.width - 56) / (Math.max(...z) + 25 - near);
  const yScale = (canvas.height - 58) / (Math.max(...y) + 25 - top);
  const xAt = (value) => 24 + (value - near) * xScale;
  const yAt = (value) => 22 + (value - top) * yScale;
  const mark = ([depth, vertical], color, label) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(xAt(depth), yAt(vertical), 4, 0, Math.PI * 2);
    ctx.fill();
    if (label) ctx.fillText(label, xAt(depth) + 7, yAt(vertical) - 6);
  };
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.font = "12px sans-serif";
  ctx.strokeStyle = "#565075";
  ctx.setLineDash([5, 4]);
  ctx.beginPath();
  ctx.moveTo(xAt(focus), 11);
  ctx.lineTo(xAt(focus), canvas.height - 26);
  ctx.stroke();
  ctx.setLineDash([]);
  mark(camera, "#9fcafd", "Câmera");
  for (const [from, to] of lights) {
    ctx.strokeStyle = "#e7ab57";
    ctx.beginPath();
    ctx.moveTo(xAt(from[0]), yAt(from[1]));
    ctx.lineTo(xAt(to[0]), yAt(to[1]));
    ctx.stroke();
    mark(from, "#ffd82a");
  }
  const selected = sideLayer();
  for (const layer of layers) {
    const active = layer === selected;
    const delta = active ? (sideDrag?.delta || 0) : 0;
    const color = active ? "#e0c6ff" : "#685c85";
    ctx.globalAlpha = layer.visible || active ? 1 : 0.35;
    if (layer.outline) {
      ctx.strokeStyle = color;
      ctx.beginPath();
      for (const [depth, vertical] of layer.outline) ctx.lineTo(xAt(depth + delta), yAt(vertical));
      ctx.closePath();
      ctx.stroke();
    }
    mark([layer.z + delta, layer.y], color, active ? layer.name : "");
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#a69cbb";
  ctx.fillText("Profundidade →", 15, canvas.height - 8);
  return xScale * canvas.getBoundingClientRect().width / canvas.width;
}

$("side-view").addEventListener("toggle", queueSideView);
$("side-layer").addEventListener("change", showPlane);
for (const id of ["side-pitch", "side-yaw"]) {
  $(id).addEventListener("change", async () => {
    if (!$(id).reportValidity() || !$(id).value || !sideLayer()) return;
    const changed = await change("plane", {index: sideLayer().index, frame,
      tilt: [$("side-pitch").valueAsNumber, $("side-yaw").valueAsNumber]});
    if (!changed) showPlane();
  });
}
const sideCanvas = $("side-canvas");
sideCanvas.addEventListener("pointerdown", (event) => {
  if (event.button !== 0 || !sideLayer() || pending || playing) return;
  sideDrag = {id: event.pointerId, index: sideLayer().index, start: event.clientX,
    scale: drawSideView(), frame, revision: scene.revision, delta: 0};
  sideCanvas.setPointerCapture(event.pointerId);
});
sideCanvas.addEventListener("pointermove", (event) => {
  if (sideDrag?.id !== event.pointerId) return;
  sideDrag.delta = (event.clientX - sideDrag.start) / sideDrag.scale;
  drawSideView();
});
sideCanvas.addEventListener("pointercancel", () => {
  sideDrag = null;
  drawSideView();
});
sideCanvas.addEventListener("pointerup", (event) => {
  if (sideDrag?.id !== event.pointerId) return;
  const drag = sideDrag;
  sideDrag = null;
  drawSideView();
  if (scene.revision === drag.revision && frame === drag.frame && Math.abs(event.clientX - drag.start) > 1) {
    change("plane", {index: drag.index, frame, delta_z: (event.clientX - drag.start) / drag.scale});
  }
});

function opticsOptions(id, entries) {
  const select = $(id);
  const previous = select.value;
  select.replaceChildren(...entries.map(([value, label]) => {
    const option = el("option", "", label);
    option.value = value;
    return option;
  }));
  if (entries.some(([value]) => String(value) === previous)) select.value = previous;
}

function showLightAngle() {
  const angle = scene?.optics.lights.find((light) => String(light.index) === $("optics-light").value)?.angle;
  const time = scene ? frame / scene.fps : 0;
  let value = angle;
  if (Array.isArray(angle)) {
    const right = angle.findIndex((key) => key.time > time);
    value = right === 0 ? angle[0].value : angle.at(-1).value;
    if (right > 0) {
      const a = angle[right - 1];
      const b = angle[right];
      let p = (time - a.time) / (b.time - a.time);
      if (a.ease === "hold") p = 0;
      if (a.ease === "ease-in") p *= p;
      if (a.ease === "ease-out") p = 1 - (1 - p) ** 2;
      if (a.ease === "ease-in-out") p = p * p * (3 - 2 * p);
      value = a.value + (b.value - a.value) * p;
    }
  }
  $("optics-angle").value = value === undefined ? "" : Number(value.toFixed(2));
  $("optics-angle").disabled = value === undefined;
}

function showCameraTarget() {
  const rule = scene.optics.frames.find((item) => String(item.index) === $("optics-camera").value);
  $("optics-target").value = rule?.target || "";
}

function updateOpticsCursor() {
  poster.classList.toggle("optics-active", $("optics").open && !!$("optics-mode").value);
}

function showOptics() {
  const {lights, frames, targets, next_frame: nextFrame} = scene.optics;
  opticsOptions("optics-light", lights.map(({index, name}) => [index, name]));
  opticsOptions("optics-camera", [...frames.map(({index, target}) => [index, target]), [nextFrame, "Novo enquadramento"]]);
  options($("optics-target"), ["", ...targets]);
  $("optics-target").options[0].textContent = "Escolher ponto da cena";
  $("optics-target").options[0].disabled = true;
  $("optics-target").disabled = !targets.length;
  for (const option of $("optics-mode").options) {
    option.disabled = ["move", "aim"].includes(option.value) ? !lights.length
      : option.value === "camera" && !targets.length;
  }
  if ($("optics-mode").selectedOptions[0]?.disabled) $("optics-mode").value = "";
  showLightAngle();
  showCameraTarget();
  updateOpticsCursor();
}

function stagePoint(event) {
  const box = poster.getBoundingClientRect();
  const scale = Math.min(box.width / scene.width, box.height / scene.height);
  return [(event.clientX - box.left - box.width / 2) / scale,
          (event.clientY - box.top - box.height / 2) / scale];
}

$("optics").addEventListener("toggle", updateOpticsCursor);
$("optics-mode").addEventListener("change", updateOpticsCursor);
$("optics-light").addEventListener("change", showLightAngle);
$("optics-camera").addEventListener("change", showCameraTarget);
$("optics-angle").addEventListener("change", async () => {
  if ($("optics-angle").reportValidity() && $("optics-angle").value) {
    const changed = await change("optics", {frame, part: "angle", index: Number($("optics-light").value),
                                           value: $("optics-angle").valueAsNumber});
    if (!changed) showLightAngle();
  }
});
$("optics-target").addEventListener("change", async () => {
  const changed = await change("optics", {frame, part: "camera", index: Number($("optics-camera").value),
                                         target: $("optics-target").value});
  if (!changed) showCameraTarget();
});
poster.addEventListener("dragstart", (event) => event.preventDefault());
poster.addEventListener("pointerdown", (event) => {
  const part = $("optics-mode").value;
  if (event.button !== 0 || !scene || pending || playing || !$("optics").open || !part) return;
  const point = stagePoint(event);
  if (Math.abs(point[0]) > scene.width / 2 || Math.abs(point[1]) > scene.height / 2) return;
  if (part === "camera" && !$("optics-target").value) {
    notice("Escolha um alvo de enquadramento.", true);
    return;
  }
  opticsDrag = {part, point, id: event.pointerId, revision: scene.revision, frame};
  poster.setPointerCapture(event.pointerId);
  poster.classList.add("optics-dragging");
});
poster.addEventListener("pointercancel", () => {
  opticsDrag = null;
  poster.classList.remove("optics-dragging");
});
poster.addEventListener("pointerup", (event) => {
  const start = opticsDrag;
  if (!start || start.id !== event.pointerId) return;
  opticsDrag = null;
  poster.classList.remove("optics-dragging");
  if (scene.revision !== start.revision || frame !== start.frame) return;
  const point = stagePoint(event);
  if (start.part === "camera") {
    change("optics", {frame, part: "camera", index: Number($("optics-camera").value), screen: point});
  } else {
    const delta = point.map((value, index) => value - start.point[index]);
    if (Math.hypot(...delta) > 1) {
      change("optics", {frame, part: start.part, index: Number($("optics-light").value), delta});
    }
  }
});

function showDialog(id) {
  stopPlayback();
  $(id).showModal();
}

document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
$("add-marker").addEventListener("click", () => {
  $("marker-name").value = "";
  showDialog("marker-dialog");
});
$("marker-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const label = $("marker-name").value.trim();
  $("marker-dialog").close();
  if (label) await change("add", {label, frame});
});

function bindRoles() {
  const clip = scene.clips.find((entry) => entry.name === $("clip-name").value);
  $("clip-roles").replaceChildren(...clip.roles.flatMap((role, index) => {
    const label = el("label", "", role);
    const selectElement = el("select");
    selectElement.id = `clip-role-${index}`;
    selectElement.dataset.role = role;
    label.htmlFor = selectElement.id;
    options(selectElement, scene.targets);
    if (clip.bind[role]) {
      selectElement.value = clip.bind[role];
    } else if (clip.camera_roles.includes(role)) {
      selectElement.value = "@camera";
    } else if (!/c[aâ]mera|lente/i.test(role) && scene.targets.length > 1) {
      selectElement.value = scene.targets.find((name) => name !== "@camera");
    }
    return [label, selectElement];
  }));
}
$("add-clip").addEventListener("click", () => {
  options($("clip-name"), scene.clips.map((clip) => clip.name));
  bindRoles();
  showDialog("clip-dialog");
});
$("clip-name").addEventListener("change", bindRoles);
$("clip-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const clip = $("clip-name").value;
  const bind = Object.fromEntries([...$("clip-roles").querySelectorAll("select")]
    .map((selectElement) => [selectElement.dataset.role, selectElement.value]));
  $("clip-dialog").close();
  await change("add", {label: clip, frame, play: {clip, bind}});
});

function openAudio(file = null) {
  if (!scene?.characters.length || pending) return;
  droppedFile = file;
  const input = $("audio-file");
  input.value = "";
  if (file) {
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
  }
  options($("audio-character"), scene.characters);
  showDialog("audio-dialog");
}
$("add-audio").addEventListener("click", () => openAudio());
$("audio-file").addEventListener("change", () => { droppedFile = null; });
$("stage").addEventListener("dragover", (event) => { if (scene?.characters.length) event.preventDefault(); });
$("stage").addEventListener("drop", (event) => {
  if (!scene?.characters.length) return;
  event.preventDefault();
  if (event.dataTransfer.files.length) openAudio(event.dataTransfer.files[0]);
});
$("audio-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("audio-file").files[0] || droppedFile;
  if (!file || pending) return;
  pending = true;
  buttonState();
  $("audio-dialog").close();
  notice("Analisando áudio…");
  const query = new URLSearchParams({
    name: file.name, revision: scene.revision, frame, character: $("audio-character").value, mode: $("audio-mode").value,
  });
  try {
    const result = await api(`/api/import?${query}`, {method: "POST", headers: {"X-Engine25D": "1"}, body: file});
    adopt(result.state, result.selection);
    notice(result.notice);
  } catch (error) {
    notice(error.message, true);
  } finally {
    pending = false;
    buttonState();
  }
});

$("save").addEventListener("click", () => change("save"));
$("reload").addEventListener("click", () => {
  if (!scene?.dirty || window.confirm("Descartar as alterações da timeline e recarregar o JSON?")) {
    change("reload", {discard: true});
  }
});
$("undo").addEventListener("click", () => change("undo"));
$("redo").addEventListener("click", () => change("redo"));
function duplicateItem() {
  const item = selectedItem();
  if (!item || selectionKeys.size !== 1) return;
  const next = Math.ceil((item.time + (item.duration || 1 / scene.fps)) * scene.fps - 1e-8);
  if (next >= scene.frame_count) {
    notice("Abra espaço depois do clipe para duplicar.", true);
    return;
  }
  change("duplicate", {key: item.key, frame: Math.max(frame, next)});
}

function splitItem() {
  if (!$("split-item").disabled) change("split", {key: selected, frame});
}

function deleteItems() {
  if (selectionKeys.size) change("delete", {keys: [...selectionKeys]});
}

$("duplicate-item").addEventListener("click", duplicateItem);
$("split-item").addEventListener("click", splitItem);
$("delete-item").addEventListener("click", deleteItems);
$("snap").addEventListener("click", () => {
  snapping = !snapping;
  $("snap").setAttribute("aria-pressed", String(snapping));
});
$("export").addEventListener("click", exportScene);
$("play").addEventListener("click", togglePlayback);
$("previous").addEventListener("click", () => { stopPlayback(); setFrame(frame - 1); });
$("next").addEventListener("click", () => { stopPlayback(); setFrame(frame + 1); });
$("mute").addEventListener("click", () => {
  video.muted = !video.muted;
  $("mute").textContent = video.muted ? "Som mudo" : "Som ligado";
  $("mute").setAttribute("aria-pressed", String(video.muted));
});
$("zoom-in").addEventListener("click", () => zoomBy(2));
$("zoom-out").addEventListener("click", () => zoomBy(0.5));
video.addEventListener("ended", () => { stopPlayback(); setFrame(scene.frame_count - 1); });
window.addEventListener("resize", drawTimeline);
window.addEventListener("beforeunload", (event) => {
  if (pending) {
    event.preventDefault();
    event.returnValue = "";
  }
});
document.addEventListener("keydown", (event) => {
  if (!scene || document.querySelector("dialog[open]")) return;
  const key = event.key.toLowerCase();
  if ((event.ctrlKey || event.metaKey) && key === "s") {
    event.preventDefault();
    change("save");
    return;
  }
  if (event.target.matches("input, select, textarea")) return;
  if ((event.ctrlKey || event.metaKey) && (key === "z" || key === "y")) {
    event.preventDefault();
    change(key === "y" || event.shiftKey ? "redo" : "undo");
  } else if ((event.ctrlKey || event.metaKey) && key === "d") {
    event.preventDefault();
    duplicateItem();
  } else if (key === "delete") {
    event.preventDefault();
    deleteItems();
  } else if (key === "s") {
    splitItem();
  } else if (key === " " && !event.target.matches("button")) {
    event.preventDefault();
    togglePlayback();
  } else if (key === "arrowleft" || key === "arrowright") {
    event.preventDefault();
    stopPlayback();
    setFrame(frame + (key === "arrowleft" ? -1 : 1));
  }
});

buttonState();
api("/api/state").then((state) => {
  const item = state.items.find((candidate) => !candidate.origin[1] && candidate.kind === "play") ||
    state.items.find((candidate) => candidate.kind === "action");
  adopt(state, item?.key || null);
  notice(state.recovery || "Use Ctrl ou Shift para selecionar vários itens. Alt desativa o encaixe durante o arraste.");
}).catch((error) => notice(error.message, true));
