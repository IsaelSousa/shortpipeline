// Estúdio de Sets 3D: catálogo, variação, câmera, iluminação e pré-visualização no Blender.
async function pageSets() {
  const app = $("#app");
  const root = document.createElement("section");
  root.className = "sets-studio";
  root.innerHTML = `<header class="page-head"><h1>Sets 3D</h1><span class="muted">Carregando catálogo…</span></header>`;
  app.replaceChildren(root);

  let data;
  try {
    data = await api("/api/sets");
  } catch (err) {
    root.innerHTML = `<header class="page-head"><h1>Sets 3D</h1></header><p class="muted">${esc(err.message)}</p>`;
    return;
  }
  if (!root.isConnected) return;

  const sets = data.sets || [];
  if (!sets.length) {
    root.innerHTML = `<header class="page-head"><h1>Sets 3D</h1></header><p class="muted">Nenhum set encontrado em assets/sets/.</p>`;
    return;
  }

  let selectedName = sets[0].name;
  let previewObjectUrl = null;
  const clearBlob = () => {
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = null;
    }
  };

  root.innerHTML = `
    <header class="page-head">
      <div><h1>Sets 3D</h1><p class="muted">${sets.length} cenário(s) disponível(is) para Cena 3D</p></div>
    </header>
    <div class="sets-layout">
      <div class="sets-grid" id="setsGrid"></div>
      <aside class="card sets-inspector" id="setsInspector"></aside>
    </div>`;

  const grid = $("#setsGrid", root);
  const inspector = $("#setsInspector", root);

  function renderGrid() {
    grid.innerHTML = sets.map((s) => {
      const active = s.name === selectedName ? " is-active" : "";
      const tags = (s.tags || []).slice(0, 4).map((t) => `<span class="set-tag">${esc(t)}</span>`).join("");
      const thumb = s.preview_url
        ? `<img src="${esc(s.preview_url)}" alt="Prévia ${esc(s.name)}" loading="lazy">`
        : `<div class="set-no-preview">Sem prévia</div>`;
      return `
        <button type="button" class="card set-card${active}" data-set="${esc(s.name)}">
          <div class="set-thumb">${thumb}</div>
          <div class="set-card-body">
            <div class="set-card-title"><strong>${esc(s.name)}</strong><span class="muted small">${Object.keys(s.cameras).length} câm · ${s.presets_luz.length} luz</span></div>
            <p class="muted small">${esc(s.description)}</p>
            <div class="set-tags">${tags}</div>
          </div>
        </button>`;
    }).join("");
    for (const btn of $$(".set-card", grid)) {
      btn.addEventListener("click", () => {
        selectedName = btn.dataset.set;
        clearBlob();
        renderGrid();
        renderInspector();
      });
    }
  }

  function renderInspector() {
    const s = sets.find((x) => x.name === selectedName) || sets[0];
    const camNames = Object.keys(s.cameras || {});
    const varEntries = Object.entries(s.variacoes || {});
    const defaultCam = camNames.includes("aberto") ? "aberto" : (camNames[0] || "");
    const defaultVar = varEntries.some(([k]) => k === "padrao") ? "padrao" : (varEntries[0]?.[0] || "");

    const optHtml = (items, defVal) =>
      items.map(([v, label]) => `<option value="${esc(v)}"${v === defVal ? " selected" : ""}>${esc(label)}</option>`).join("");

    const marcasHtml = Object.entries(s.marcas || {}).map(([k, m]) =>
      `<li><code>${esc(k)}</code> <span class="muted small">[${m.posicao.map((n) => Number(n).toFixed(2)).join(", ")}]</span>${m.descricao ? ` — ${esc(m.descricao)}` : ""}</li>`
    ).join("");

    const paletteSwatches = Object.entries(s.paleta || {})
      .filter(([, v]) => Array.isArray(v) && v.length >= 2)
      .slice(0, 8)
      .map(([k, v]) => `<span class="set-swatch" title="${esc(k)}"><i style="background:${esc(v[1])}"></i>${esc(k)}</span>`)
      .join("");

    inspector.innerHTML = `
      <div class="card-head">
        <div class="grow"><h3>${esc(s.name)}</h3><p class="muted small">${esc(s.description)}</p></div>
      </div>
      <div class="card-body sets-insp-body">
        <div class="sets-stage">
          <img id="setPreviewImg" src="${esc(s.preview_url || "")}" alt="Preview de ${esc(s.name)}" ${s.preview_url ? "" : "hidden"}>
          <div class="muted small" id="setRenderStatus">${s.preview_url ? "Prévia padrão" : "Sem prévia salva"}</div>
        </div>
        <form class="sets-controls" id="setRenderForm">
          <label class="field"><span>Câmera</span>
            <select name="camera">${optHtml(camNames.map((k) => [k, `${k} (${s.cameras[k].lens}mm)`]), defaultCam)}</select>
          </label>
          <label class="field"><span>Iluminação</span>
            <select name="luz">${optHtml((s.presets_luz || []).map((k) => [k, k]), s.luz_padrao)}</select>
          </label>
          ${varEntries.length ? `
          <label class="field"><span>Variação</span>
            <select name="variacao">${optHtml(varEntries.map(([k, v]) => [k, (v && v.label) ? `${k} — ${v.label}` : k]), defaultVar)}</select>
          </label>` : ""}
          <button type="submit" class="btn primary" id="setRenderBtn">${icon("image", "sm")}<span>Renderizar prévia</span></button>
        </form>
        <div class="sets-meta">
          <div><h4>Marcas de palco</h4><ul class="sets-list">${marcasHtml}</ul></div>
          ${varEntries.length ? `<div><h4>Variações (${varEntries.length})</h4><ul class="sets-list">${varEntries.map(([k, v]) => `<li><code>${esc(k)}</code> — ${esc(v.label || k)}${(v.props_opcionais || []).length ? ` <span class="muted small">(+${esc(v.props_opcionais.join(", "))})</span>` : ""}</li>`).join("")}</ul></div>` : ""}
          ${paletteSwatches ? `<div><h4>Paleta base</h4><div class="set-swatches">${paletteSwatches}</div></div>` : ""}
        </div>
      </div>`;

    const form = $("#setRenderForm", inspector);
    const btn = $("#setRenderBtn", inspector);
    const img = $("#setPreviewImg", inspector);
    const statusEl = $("#setRenderStatus", inspector);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const payload = {
        camera: fd.get("camera") || null,
        luz: fd.get("luz") || null,
        variacao: fd.get("variacao") || null,
      };
      btn.disabled = true;
      statusEl.textContent = "Renderizando no Blender…";
      try {
        const res = await api(`/api/sets/${encodeURIComponent(s.name)}/render`, { method: "POST", body: payload });
        const blob = await res.blob();
        if (!inspector.isConnected || selectedName !== s.name) return;
        clearBlob();
        previewObjectUrl = URL.createObjectURL(blob);
        img.src = previewObjectUrl;
        img.hidden = false;
        statusEl.textContent = `Render: ${payload.camera || "padrão"} · ${payload.luz || s.luz_padrao}${payload.variacao ? ` · ${payload.variacao}` : ""}`;
      } catch (err) {
        statusEl.textContent = err.message || "Falha ao renderizar";
        if (typeof toast === "function") toast(err.message || "Erro ao renderizar", true);
      } finally {
        btn.disabled = false;
      }
    });
  }

  renderGrid();
  renderInspector();
}
