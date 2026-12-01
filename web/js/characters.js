async function pageCharacters() {
  const app = $("#app");
  const editor = document.createElement("section");
  editor.className = "character-editor";
  editor.textContent = "Carregando personagens…";
  app.replaceChildren(editor);

  let catalog;
  try {
    catalog = await api("/api/personagens");
  } catch (error) {
    editor.textContent = error.message;
    return;
  }
  if (!editor.isConnected) return;

  const select = (key, title, options) =>
    `<label>${title}<select name="${key}">${Object.entries(options).map(([id, name]) =>
      `<option value="${id}">${esc(name)}</option>`).join("")}</select></label>`;

  editor.innerHTML = `
    <header><h1>${esc(catalog.nome)}</h1></header>
    <div class="character-workspace">
      <div class="card character-stage">
        <canvas width="312" height="416" aria-label="Prévia animada da Bruxinha das Poções"></canvas>
        <div class="character-playback">
          <button class="btn sm" data-step="-1" aria-label="Quadro anterior">−1</button>
          <button class="btn sm" data-play>Pausar</button>
          <button class="btn sm" data-step="1" aria-label="Próximo quadro">+1</button>
          <label>Quadro <input data-frame type="range" min="0" value="0" step="1"></label>
          <output data-position>1 / 60</output>
        </div>
        <p class="muted" role="status"></p>
      </div>
      <form class="card character-controls">
        <fieldset><legend>Câmera</legend>
          ${select("vista", "Vista", catalog.vistas)}
          ${select("camera", "Enquadramento", {corpo: "Corpo inteiro", rosto: "Rosto"})}
        </fieldset>
        <fieldset data-face><legend>Rosto</legend>
          ${select("expressao", "Expressão", catalog.expressoes)}
          <label>Intensidade <input name="intensidade" type="range" min="0" max="1" step="0.05"></label>
        </fieldset>
        <fieldset><legend>Ação</legend>
          ${select("acao", "Clipe", Object.fromEntries(Object.entries(catalog.acoes).map(([id, [label]]) => [id, label])))}
          <label>Velocidade <input data-speed name="velocidade" type="range" min="0.25" max="2" step="0.25" value="1">
            <output data-speed-label>1×</output></label>
        </fieldset>
        <fieldset><legend>Peças</legend>
          ${select("chapeu", "Chapéu", catalog.pecas.chapeu)}
          ${select("cachecol", "Cachecol", catalog.pecas.cachecol)}
          ${select("pocao", "Frasco", catalog.pecas.pocao)}
        </fieldset>
        <div class="character-files">
          <button type="button" class="btn sm" data-save>Salvar ficha</button>
          <button type="button" class="btn sm" data-open>Abrir ficha</button>
          <input type="file" accept=".json,application/json" hidden>
          <button type="button" class="btn sm" data-export="png">PNG transparente 4K</button>
          <button type="button" class="btn sm" data-export="folha">Folha de 12 poses</button>
        </div>
      </form>
    </div>`;

  const find = (selector) => editor.querySelector(selector);
  const form = find("form");
  const canvas = find("canvas");
  const ctx = canvas.getContext("2d");
  const status = find("[role=status]");
  const frameInput = find("[data-frame]");
  let picture, request, frame = 0, count = 1, playing = true, changed = 0, timer;
  let position = 0, last = performance.now(), ready = false;

  const sheet = () => ({...catalog.ficha, ...Object.fromEntries(
    Object.keys(catalog.ficha).filter(key => form.elements.namedItem(key))
      .map(key => [key, form.elements[key].type === "range" ? form.elements[key].valueAsNumber : form.elements[key].value])
  )});

  function fill(values) {
    for (const [key, value] of Object.entries(values)) {
      if (form.elements.namedItem(key)) form.elements[key].value = value;
    }
    find("[data-speed-label]").value = `${form.elements.velocidade.value}×`;
  }

  function draw(next) {
    frame = next;
    frameInput.value = frame;
    find("[data-position]").textContent = `${frame + 1} / ${count}`;
    if (picture) {
      const {width, height} = canvas;
      ctx.drawImage(picture, frame % 8 * width, Math.floor(frame / 8) * height,
                    width, height, 0, 0, width, height);
    }
  }

  function tick(now) {
    if (!editor.isConnected) {
      request?.abort();
      clearTimeout(timer);
      picture?.close();
      return;
    }
    if (playing && picture && ready) {
      position = (position + (now - last) * 0.03 * Number(find("[data-speed]").value)) % count;
      const next = Math.floor(position);
      if (next !== frame) draw(next);
    }
    last = now;
    requestAnimationFrame(tick);
  }

  async function render(mode, values, index, signal) {
    const response = await fetch(`/api/personagens/render/${mode}?frame=${index}`, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(values), signal,
    });
    if (!response.ok) {
      const body = await response.json();
      throw new Error(typeof body.detail === "string" ? body.detail : "Ficha inválida.");
    }
    return response.blob();
  }

  async function refresh(version) {
    const values = sheet();
    request = new AbortController();
    try {
      const image = await createImageBitmap(await render("previa", values, 0, request.signal));
      if (version !== changed || !editor.isConnected) {
        image.close();
        return;
      }
      picture?.close();
      picture = image;
      count = Math.round(catalog.acoes[values.acao][1] * 30);
      frameInput.max = count - 1;
      position = 0;
      draw(0);
      ready = true;
      status.textContent = "";
    } catch (error) {
      if (version === changed && error.name !== "AbortError") status.textContent = error.message;
    }
  }

  function schedule() {
    const back = form.elements.vista.value === "costas";
    find("[data-face]").disabled = back;
    for (const action of catalog.acoes_faciais) {
      form.elements.acao.querySelector(`[value="${action}"]`).disabled = back;
    }
    if (back && catalog.acoes_faciais.includes(form.elements.acao.value)) form.elements.acao.value = "parada";
    request?.abort();
    clearTimeout(timer);
    const version = ++changed;
    ready = false;
    status.textContent = "Renderizando prévia…";
    timer = setTimeout(() => refresh(version), 180);
  }

  function play(value) {
    playing = value;
    find("[data-play]").textContent = value ? "Pausar" : "Reproduzir";
  }

  form.addEventListener("submit", event => event.preventDefault());
  form.addEventListener("input", event => {
    if (event.target.matches("[data-speed]")) {
      find("[data-speed-label]").value = `${event.target.value}×`;
    } else if (event.target.name) {
      schedule();
    }
  });
  find("[data-play]").onclick = () => play(!playing);
  frameInput.oninput = () => { play(false); draw(position = Number(frameInput.value)); };
  editor.querySelectorAll("[data-step]").forEach(button => {
    button.onclick = () => {
      play(false);
      draw(position = (frame + Number(button.dataset.step) + count) % count);
    };
  });

  function download(blob, filename) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  find("[data-save]").onclick = () => download(
    new Blob([JSON.stringify(sheet(), null, 2)], {type: "application/json"}), "bruxinha.json");
  const fileInput = find('input[type="file"]');
  find("[data-open]").onclick = () => fileInput.click();
  fileInput.onchange = async () => {
    if (!fileInput.files.length) return;
    try {
      const file = fileInput.files[0];
      if (file.size > 8192) throw new Error();
      const values = JSON.parse(await file.text());
      if (values.version !== 1 || values.personagem !== catalog.id) throw new Error();
      const fields = {...catalog.ficha, ...values};
      for (const select of form.querySelectorAll("select")) {
        if (![...select.options].some(option => option.value === fields[select.name])) throw new Error();
      }
      if (!Number.isFinite(fields.intensidade) || fields.intensidade < 0 || fields.intensidade > 1) throw new Error();
      if (!Number.isFinite(fields.velocidade) || fields.velocidade < 0.25 || fields.velocidade > 2) throw new Error();
      if (fields.vista === "costas" && catalog.acoes_faciais.includes(fields.acao)) throw new Error();
      fill(fields);
      schedule();
    } catch {
      status.textContent = "O arquivo não contém uma ficha válida da Bruxinha das Poções.";
    } finally {
      fileInput.value = "";
    }
  };

  editor.querySelectorAll("[data-export]").forEach(button => {
    button.onclick = async () => {
      const mode = button.dataset.export;
      const index = ready ? frame : 0;
      button.disabled = true;
      const label = button.textContent;
      button.textContent = "Exportando…";
      try {
        download(await render(mode, sheet(), index), `bruxinha-${mode}.png`);
      } catch (error) {
        status.textContent = error.message;
      } finally {
        button.disabled = false;
        button.textContent = label;
      }
    };
  });

  fill(catalog.ficha);
  schedule();
  requestAnimationFrame(tick);
}
