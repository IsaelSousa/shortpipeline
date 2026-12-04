// Estúdio de Sets 3D: catálogo, geração por descrição (staging), variação, câmera e iluminação no Blender.
async function pageSets() {
  const app = $("#app");
  const root = document.createElement("section");
  root.className = "sets-studio";
  root.innerHTML = `<header class="page-head"><h1>Sets 3D</h1><span class="muted">Carregando catálogo…</span></header>`;
  app.replaceChildren(root);

  let sets = [];
  let stagingSets = [];
  let activeJob = null;
  let selected = null; // { name, staging }
  let previewObjectUrl = null;
  let pollHandle = null;

  const clearBlob = () => {
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = null;
    }
  };

  const stopPolling = () => {
    if (pollHandle) {
      clearInterval(pollHandle);
      pollHandle = null;
    }
  };

  async function fetchCatalog() {
    const [prodRes, stgRes, jobsRes] = await Promise.all([
      api("/api/sets"),
      api("/api/sets/staging").catch(() => ({ sets: [] })),
      api("/api/sets/generate").catch(() => ({ jobs: [] })),
    ]);
    sets = prodRes.sets || [];
    stagingSets = stgRes.sets || [];
    const runningJob = (jobsRes.jobs || []).find((j) => j.status === "queued" || j.status === "running");
    if (runningJob && !activeJob) {
      activeJob = runningJob;
    }
  }

  try {
    await fetchCatalog();
  } catch (err) {
    root.innerHTML = `<header class="page-head"><h1>Sets 3D</h1></header><p class="muted">${esc(err.message)}</p>`;
    return;
  }
  if (!root.isConnected) return;

  if (stagingSets.length) {
    selected = { name: stagingSets[0].name, staging: true };
  } else if (sets.length) {
    selected = { name: sets[0].name, staging: false };
  }

  root.innerHTML = `
    <header class="page-head">
      <div class="grow">
        <h1>Sets 3D</h1>
        <p class="muted" id="setsSubtitle"></p>
      </div>
      <button type="button" class="btn primary" id="newSetFocusBtn">${icon("plus", "sm")}<span>Novo set</span></button>
    </header>

    <section class="card sets-new-card" id="newSetCard">
      <div class="card-head">
        <span class="ic">${icon("wand", "sm")}</span>
        <h3 class="grow">Novo set a partir de descrição</h3>
        <span class="small muted">Gera manifest.json + build_set.py em staging antes de aprovar</span>
      </div>
      <div class="card-body">
        <form id="newSetForm" class="sets-new-form">
          <label class="field grow">
            <span>Descrição do cenário</span>
            <textarea id="newSetDesc" name="descricao" class="prose" rows="2" required
              placeholder="Ex.: Uma sala de aula iluminada com lousa verde, carteiras de madeira, janela lateral e mesa do professor"></textarea>
          </label>
          <div class="sets-new-side">
            <label class="field">
              <span>Nome (opcional)</span>
              <input id="newSetName" name="nome" type="text" placeholder="ex.: sala_aula">
            </label>
            <button type="submit" class="btn primary" id="newSetSubmitBtn">
              ${icon("wand", "sm")}<span>Gerar set</span>
            </button>
          </div>
        </form>
        <div id="newSetProgress" class="sets-progress" hidden></div>
      </div>
    </section>

    <div class="sets-layout">
      <div class="sets-catalog" id="setsCatalog"></div>
      <aside class="card sets-inspector" id="setsInspector"></aside>
    </div>`;

  const subtitleEl = $("#setsSubtitle", root);
  const catalogEl = $("#setsCatalog", root);
  const inspector = $("#setsInspector", root);
  const newSetForm = $("#newSetForm", root);
  const newSetDesc = $("#newSetDesc", root);
  const newSetName = $("#newSetName", root);
  const newSetSubmitBtn = $("#newSetSubmitBtn", root);
  const progressEl = $("#newSetProgress", root);

  $("#newSetFocusBtn", root).addEventListener("click", () => {
    newSetDesc.focus();
    $("#newSetCard", root).scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  function updateSubtitle() {
    const parts = [`${sets.length} cenário(s) disponível(is) para Cena 3D`];
    if (stagingSets.length) parts.push(`${stagingSets.length} rascunho(s) em staging`);
    subtitleEl.textContent = parts.join(" · ");
  }

  function currentSelectedSet() {
    if (selected) {
      const pool = selected.staging ? stagingSets : sets;
      const hit = pool.find((x) => x.name === selected.name);
      if (hit) return hit;
    }
    if (stagingSets.length) {
      selected = { name: stagingSets[0].name, staging: true };
      return stagingSets[0];
    }
    if (sets.length) {
      selected = { name: sets[0].name, staging: false };
      return sets[0];
    }
    selected = null;
    return null;
  }

  function renderProgress() {
    if (!activeJob) {
      progressEl.hidden = true;
      progressEl.innerHTML = "";
      newSetSubmitBtn.disabled = false;
      return;
    }
    progressEl.hidden = false;
    const isRunning = activeJob.status === "queued" || activeJob.status === "running";
    const isFailed = activeJob.status === "failed";
    newSetSubmitBtn.disabled = isRunning;

    const badgeCls = isFailed ? "failed" : activeJob.status === "done" ? "done" : "running";
    const badgeLabel = isFailed ? "Falhou" : activeJob.status === "done" ? "Pronto" : "Gerando";
    const pct = Math.max(0, Math.min(100, Number(activeJob.progress || 0)));
    const logsTail = (activeJob.logs || []).slice(-4).map((l) => `<li>${esc(l.message)}</li>`).join("");

    progressEl.innerHTML = `
      <div class="row wrap">
        <span class="badge ${badgeCls}"><span class="dot"></span>${badgeLabel}</span>
        <strong>${esc(activeJob.name)}</strong>
        <span class="muted small grow">${esc(activeJob.detail || "")}</span>
        <span class="small muted">${pct}%</span>
      </div>
      <div class="meter"><div style="width:${pct}%"></div></div>
      ${isFailed && activeJob.error ? `<div class="sets-error small">${esc(activeJob.error)}</div>` : ""}
      ${logsTail ? `<ul class="sets-progress-logs muted tiny">${logsTail}</ul>` : ""}`;
  }

  function renderCard(s) {
    const isActive = selected && selected.name === s.name && Boolean(selected.staging) === Boolean(s.staging);
    const activeCls = isActive ? " is-active" : "";
    const tags = (s.tags || []).slice(0, 4).map((t) => `<span class="set-tag">${esc(t)}</span>`).join("");
    const thumb = s.preview_url
      ? `<img src="${esc(s.preview_url)}" alt="Prévia ${esc(s.name)}" loading="lazy">`
      : `<div class="set-no-preview">Sem prévia</div>`;
    const draftBadge = s.staging ? `<span class="set-draft-pill">Rascunho</span>` : "";
    return `
      <button type="button" class="card set-card${activeCls}${s.staging ? " is-staging" : ""}" data-set="${esc(s.name)}" data-staging="${s.staging ? "1" : "0"}">
        <div class="set-thumb">${thumb}${draftBadge}</div>
        <div class="set-card-body">
          <div class="set-card-title"><strong>${esc(s.name)}</strong><span class="muted small">${Object.keys(s.cameras).length} câm · ${s.presets_luz.length} luz</span></div>
          <p class="muted small">${esc(s.description)}</p>
          <div class="set-tags">${tags}</div>
        </div>
      </button>`;
  }

  function renderGrid() {
    updateSubtitle();
    const sections = [];
    if (stagingSets.length) {
      sections.push(`
        <div class="sets-section">
          <h2 class="sets-section-title">Rascunhos em staging (${stagingSets.length})</h2>
          <div class="sets-grid">${stagingSets.map(renderCard).join("")}</div>
        </div>`);
    }
    if (sets.length) {
      sections.push(`
        <div class="sets-section">
          ${stagingSets.length ? `<h2 class="sets-section-title">Sets aprovados (${sets.length})</h2>` : ""}
          <div class="sets-grid">${sets.map(renderCard).join("")}</div>
        </div>`);
    }
    if (!sections.length) {
      sections.push(`<p class="muted">Nenhum set encontrado em assets/sets/ ou staging.</p>`);
    }
    catalogEl.innerHTML = sections.join("");
    for (const btn of $$(".set-card", catalogEl)) {
      btn.addEventListener("click", () => {
        selected = { name: btn.dataset.set, staging: btn.dataset.staging === "1" };
        clearBlob();
        renderGrid();
        renderInspector();
      });
    }
  }

  function renderInspector() {
    const s = currentSelectedSet();
    if (!s) {
      inspector.innerHTML = `<div class="card-body"><p class="muted">Selecione ou gere um set para inspecionar.</p></div>`;
      return;
    }
    const isStaging = Boolean(s.staging);
    const apiBase = isStaging
      ? `/api/sets/staging/${encodeURIComponent(s.name)}`
      : `/api/sets/${encodeURIComponent(s.name)}`;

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
        <div class="grow">
          <div class="row wrap">
            <h3>${esc(s.name)}</h3>
            ${isStaging ? `<span class="badge waiting_approval"><span class="dot"></span>Rascunho (staging)</span>` : ""}
          </div>
          <p class="muted small">${esc(s.description)}</p>
        </div>
      </div>
      <div class="card-body sets-insp-body">
        ${isStaging ? `
        <div class="sets-staging-actions">
          <button type="button" class="btn success" id="approveDraftBtn">${icon("check", "sm")}<span>Aprovar</span></button>
          <button type="button" class="btn danger" id="discardDraftBtn">${icon("trash", "sm")}<span>Descartar</span></button>
        </div>` : ""}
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

    if (isStaging) {
      const approveBtn = $("#approveDraftBtn", inspector);
      const discardBtn = $("#discardDraftBtn", inspector);

      approveBtn.addEventListener("click", async () => {
        approveBtn.disabled = true;
        discardBtn.disabled = true;
        try {
          const res = await api(`/api/sets/staging/${encodeURIComponent(s.name)}/approve`, { method: "POST" });
          await fetchCatalog();
          selected = { name: res.name || s.name, staging: false };
          clearBlob();
          renderGrid();
          renderInspector();
          if (typeof toast === "function") toast(`Set '${s.name}' aprovado!`);
        } catch (err) {
          approveBtn.disabled = false;
          discardBtn.disabled = false;
          if (typeof toast === "function") toast(err.message || "Erro ao aprovar rascunho", true);
        }
      });

      discardBtn.addEventListener("click", async () => {
        if (!confirm(`Descartar o rascunho '${s.name}'?`)) return;
        approveBtn.disabled = true;
        discardBtn.disabled = true;
        try {
          await api(`/api/sets/staging/${encodeURIComponent(s.name)}`, { method: "DELETE" });
          await fetchCatalog();
          clearBlob();
          renderGrid();
          renderInspector();
          if (typeof toast === "function") toast(`Rascunho '${s.name}' descartado`);
        } catch (err) {
          approveBtn.disabled = false;
          discardBtn.disabled = false;
          if (typeof toast === "function") toast(err.message || "Erro ao descartar rascunho", true);
        }
      });
    }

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
        const res = await api(`${apiBase}/render`, { method: "POST", body: payload });
        const blob = await res.blob();
        if (!inspector.isConnected || !selected || selected.name !== s.name || Boolean(selected.staging) !== isStaging) return;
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

  function startJobPolling(jobId) {
    stopPolling();
    const tick = async () => {
      if (!root.isConnected) {
        stopPolling();
        return;
      }
      try {
        const job = await api(`/api/sets/generate/${encodeURIComponent(jobId)}`);
        activeJob = job;
        renderProgress();
        if (job.status === "done") {
          stopPolling();
          await fetchCatalog();
          selected = { name: job.name, staging: true };
          clearBlob();
          renderGrid();
          renderInspector();
          if (typeof toast === "function") toast(`Rascunho '${job.name}' pronto para revisão`);
        } else if (job.status === "failed") {
          stopPolling();
          if (typeof toast === "function") toast(job.error || "Falha ao gerar set", true);
        }
      } catch (err) {
        stopPolling();
      }
    };
    pollHandle = setInterval(tick, 1200);
    timer = pollHandle;
  }

  newSetForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const descricao = newSetDesc.value.trim();
    const nome = newSetName.value.trim() || null;
    if (!descricao) return;
    newSetSubmitBtn.disabled = true;
    try {
      activeJob = await api("/api/sets/generate", {
        method: "POST",
        body: { descricao, nome },
      });
      renderProgress();
      startJobPolling(activeJob.job_id);
    } catch (err) {
      newSetSubmitBtn.disabled = false;
      if (typeof toast === "function") toast(err.message || "Erro ao iniciar geração", true);
    }
  });

  renderProgress();
  renderGrid();
  renderInspector();
  if (activeJob && (activeJob.status === "queued" || activeJob.status === "running")) {
    startJobPolling(activeJob.job_id);
  }
}
