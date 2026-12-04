"use strict";

let catalog = null;
let catalogFilter = "documents";
let namedAction = null;
let assembly = null;
let assemblyBusy = false;
let assemblyExporting = false;
let draggedShot = null;

function catalogMessage(message, failed = false) {
  $("catalog-feedback").textContent = message;
  $("catalog-feedback").classList.toggle("error", failed);
}

function showCatalog() {
  const entries = catalogFilter === "documents" ? catalog.documents :
    catalog.assets.filter((asset) => asset.kind === catalogFilter);
  const list = $("catalog-list");
  document.querySelectorAll("[data-filter]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.filter === catalogFilter));
  });
  list.replaceChildren();
  if (!entries.length) {
    list.append(el("p", "empty", "Nenhum item nesta seção."));
    return;
  }
  for (const entry of entries) {
    const card = el("article", "asset-card");
    const image = el("img", "asset-thumb");
    image.src = `/api/thumbnail?${new URLSearchParams({key: entry.key})}`;
    image.loading = "lazy";
    image.alt = "";
    const body = el("div", "asset-body");
    const title = el("strong", "", entry.name);
    const detail = entry.revision ? `Revisão ${entry.revision}` : entry.draft ? "Rascunho guardado" : "Cena de trabalho";
    const button = el("button", "button outline", entry.kind === "character" ? "Inserir" :
      entry.kind === "scene" ? "Abrir cópia" : "Abrir");
    button.type = "button";
    button.setAttribute("aria-label", `${button.textContent} ${entry.name}`);
    button.addEventListener("click", () => {
      const op = entry.kind === "character" ? "insert" : entry.kind === "scene" ? "open-asset" : "open";
      changeProject({op, key: entry.key});
    });
    body.append(title, el("span", "metadata", detail), button);
    card.append(image, body);
    list.append(card);
  }
}

async function loadCatalog() {
  catalog = await api("/api/catalog");
  return catalog;
}

async function changeProject(data) {
  if (pending) return;
  pending = true;
  buttonState();
  try {
    const result = await post("/api/project", {revision: scene.revision, ...data});
    adopt(result.state, data.op === "insert" ? undefined : null);
    notice(result.notice);
    catalogMessage(result.notice);
    if (data.op !== "insert") $("library-dialog").close();
    else {
      await loadCatalog();
      showCatalog();
    }
  } catch (error) {
    notice(error.message, true);
    catalogMessage(error.message, true);
  } finally {
    pending = false;
    buttonState();
  }
}

$("library-open").addEventListener("click", async () => {
  stopPlayback();
  $("catalog-list").replaceChildren();
  catalogMessage("Carregando biblioteca…");
  $("recover-scene").hidden = !scene.recover_copy;
  $("library-dialog").showModal();
  try {
    await loadCatalog();
    catalogFilter = "documents";
    showCatalog();
    catalogMessage(scene.recovery || "");
  } catch (error) {
    catalogMessage(error.message, true);
  }
});

document.querySelectorAll("[data-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    if (!catalog) return;
    catalogFilter = button.dataset.filter;
    showCatalog();
  });
});

function requestName(action, title, initial = "") {
  namedAction = action;
  $("name-title").textContent = title;
  $("project-name").value = initial;
  $("name-dialog").showModal();
  $("project-name").select();
}
$("new-scene").addEventListener("click", () => requestName("create", "Nova cena"));
$("duplicate-scene").addEventListener("click", () =>
  requestName("duplicate", "Duplicar cena", `${scene.name} — cópia`));
$("recover-scene").addEventListener("click", () =>
  requestName("recover", "Recuperar rascunho", `${scene.name} — recuperada`));

$("name-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = $("project-name").value.trim();
  if (!name) return;
  $("name-dialog").close();
  changeProject({op: namedAction, name});
});

function sequenceMessage(message, failed = false) {
  $("sequence-feedback").textContent = message;
  $("sequence-feedback").classList.toggle("error", failed);
}

function setAssemblyControls() {
  $("add-current-shot").disabled = assemblyBusy || !assembly;
  $("saved-shot").disabled = assemblyBusy || !$("saved-shot").options.length;
  $("add-saved-shot").disabled = $("saved-shot").disabled || !assembly;
  $("sequence-export").disabled = assemblyBusy || assemblyExporting || !assembly?.shots.length;
  $("sequence-settings").disabled = assemblyBusy || !assembly;
  $("clear-music").disabled = assemblyBusy || !assembly?.music;
}

function renderSavedOptions() {
  const select = $("saved-shot");
  const current = select.value;
  const assets = catalog.assets.filter((asset) => asset.kind === "scene");
  select.replaceChildren(...assets.map((asset) => {
    const option = el("option", "", `${asset.name} · ${asset.revision}`);
    option.value = asset.key;
    return option;
  }));
  if (assets.some((asset) => asset.key === current)) select.value = current;
}

function nudgeShot(index, offset) {
  const ids = assembly.shots.map((shot) => shot.id);
  const other = index + offset;
  if (other < 0 || other >= ids.length) return;
  [ids[index], ids[other]] = [ids[other], ids[index]];
  changeSequence("order", {ids});
}

function secondsField(label, value, maximum) {
  const field = el("label", "shot-field", label);
  const input = el("input");
  input.type = "number";
  input.min = 0;
  input.max = maximum;
  input.step = "any";
  input.value = value;
  input.required = true;
  field.append(input);
  return [field, input];
}

function renderAssembly() {
  const list = $("shot-list");
  list.replaceChildren();
  if (!assembly.shots.length) list.append(el("p", "empty", "Adicione cenas para montar o vídeo."));
  assembly.shots.forEach((shot, index) => {
    const row = el("form", "shot");
    row.dataset.id = shot.id;
    const handle = el("span", "shot-handle", "⠿");
    handle.draggable = true;
    handle.title = "Arrastar plano";
    handle.addEventListener("dragstart", (event) => {
      draggedShot = shot.id;
      event.dataTransfer.setData("text/plain", shot.id);
      event.dataTransfer.effectAllowed = "move";
    });
    handle.addEventListener("dragend", () => { draggedShot = null; });
    row.addEventListener("dragover", (event) => { if (draggedShot) event.preventDefault(); });
    row.addEventListener("drop", (event) => {
      if (!draggedShot) return;
      event.preventDefault();
      const moved = draggedShot;
      draggedShot = null;
      if (moved === shot.id) return;
      const ids = assembly.shots.map((entry) => entry.id).filter((id) => id !== moved);
      ids.splice(Math.min(index, ids.length), 0, moved);
      changeSequence("order", {ids});
    });
    const title = el("div", "shot-title");
    title.append(el("strong", "", shot.name), el("span", "metadata", `${(shot.end - shot.start).toFixed(2)} s`));
    const [startField, start] = secondsField("Entrada", shot.start, shot.duration);
    const [endField, end] = secondsField("Saída", shot.end, shot.duration);
    const trim = el("button", "button outline", "Aplicar corte");
    row.addEventListener("submit", (event) => {
      event.preventDefault();
      changeSequence("trim", {id: shot.id, start: start.valueAsNumber, end: end.valueAsNumber});
    });
    const actions = el("div", "shot-actions");
    for (const [label, operation, disabled] of [
      ["Subir", () => nudgeShot(index, -1), index === 0],
      ["Descer", () => nudgeShot(index, 1), index === assembly.shots.length - 1],
      ["Remover", () => changeSequence("remove", {id: shot.id}), false],
    ]) {
      const button = el("button", "button quiet", label);
      button.type = "button";
      button.disabled = disabled;
      button.addEventListener("click", operation);
      actions.append(button);
    }
    row.append(handle, title, startField, endField, trim, actions);
    list.append(row);
  });
  $("music-name").textContent = assembly.music || "Escolha uma faixa para tocar entre os cortes.";
  $("sequence-gain").value = assembly.gain;
  $("sequence-shot-sound").checked = assembly.shot_sound;
  $("sequence-length").value = `Duração estimada · ${assembly.duration.toFixed(2)} s`;
  setAssemblyControls();
}

async function changeSequence(op, values = {}) {
  if (!assembly || assemblyBusy) return;
  assemblyBusy = true;
  setAssemblyControls();
  try {
    assembly = await post("/api/sequence", {op, revision: assembly.revision, ...values});
    if (op === "add") {
      await loadCatalog();
      renderSavedOptions();
    }
    renderAssembly();
    sequenceMessage("Montagem guardada.");
  } catch (error) {
    sequenceMessage(error.message, true);
  } finally {
    assemblyBusy = false;
    setAssemblyControls();
  }
}

$("sequence-open").addEventListener("click", async () => {
  stopPlayback();
  $("sequence-dialog").showModal();
  setAssemblyControls();
  sequenceMessage("Carregando montagem…");
  try {
    [assembly] = await Promise.all([api("/api/sequence"), loadCatalog()]);
    renderSavedOptions();
    renderAssembly();
    sequenceMessage("");
  } catch (error) {
    sequenceMessage(error.message, true);
  }
});

$("add-current-shot").addEventListener("click", () => changeSequence("add", {scene_revision: scene.revision}));
$("add-saved-shot").addEventListener("click", () => changeSequence("add", {key: $("saved-shot").value}));
$("sequence-settings").addEventListener("click", () => {
  const gain = $("sequence-gain");
  if (gain.reportValidity()) changeSequence("settings", {gain: gain.valueAsNumber, shot_sound: $("sequence-shot-sound").checked});
});
$("clear-music").addEventListener("click", () => changeSequence("clear-music"));
$("sequence-audio").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file || assemblyBusy || !assembly) return;
  assemblyBusy = true;
  setAssemblyControls();
  try {
    const query = new URLSearchParams({name: file.name, revision: assembly.revision});
    assembly = await api(`/api/sequence/audio?${query}`, {method: "POST", headers: {"X-Engine25D": "1"}, body: file});
    renderAssembly();
    sequenceMessage("Trilha contínua guardada.");
  } catch (error) {
    sequenceMessage(error.message, true);
  } finally {
    event.target.value = "";
    assemblyBusy = false;
    setAssemblyControls();
  }
});

$("sequence-export").addEventListener("click", async () => {
  if (!assembly || assemblyExporting || assemblyBusy || !assembly.shots.length) return;
  assemblyExporting = true;
  setAssemblyControls();
  try {
    let job = await post("/api/sequence/export", {revision: assembly.revision});
    while (job.status !== "ready") {
      if (job.status === "failed") throw new Error(job.error);
      sequenceMessage(`Exportando montagem · ${Math.floor(job.progress * 100)}%`);
      await sleep(240);
      job = await api(`/api/jobs/${job.id}`);
    }
    const anchor = el("a");
    anchor.href = job.url;
    anchor.download = "montagem.mp4";
    anchor.click();
    sequenceMessage("Montagem pronta para baixar.");
  } catch (error) {
    sequenceMessage(error.message, true);
  } finally {
    assemblyExporting = false;
    setAssemblyControls();
  }
});
