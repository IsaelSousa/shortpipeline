// ShortPipeline — painel: página do job

const emptyTab = (ic, msg) => `<div class="empty-state"><div class="ic">${icon(ic, "lg")}</div><p>${esc(msg)}</p></div>`;

// ------------------------------------------------------------------ detalhe
const fmtTime = (t) => { t = Math.max(0, Math.round(t)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
const fmtTimeMs = (t) => { t = Math.max(0, t || 0); const m = Math.floor(t / 60); const s = Math.floor(t % 60); const ms = Math.floor((t % 1) * 10); return `${m}:${String(s).padStart(2, "0")}.${ms}`; };

async function pageJob(id, action) {
  const app = $("#app");
  app.innerHTML = `<div class="skeleton" style="height:28px;width:320px;margin-bottom:24px"></div><div class="card skeleton" style="height:120px"></div>`;
  let job = null, children = [], parent = null;
  const routeAtStart = routeVersion;
  const regions = new Map();
  const childrenById = new Map();
  let childrenRevision = 0, request = null, tabSignature = null;
  let pendingPaint = true;
  let lastLogId = 0;
  let logs = [];
  let tab = null;
  let transcript = null;
  timelineScene = 0;
  async function load(force = false) {
    if (request && !force) return;
    if (request) await request.catch(() => {});
    if (routeAtStart !== routeVersion) return;
    const query = new URLSearchParams({ after: lastLogId, children_since: childrenRevision });
    if (job) query.set("revision", job.updated_at);
    const current = api(`/api/jobs/${id}?${query}`);
    request = current;
    let result;
    try {
      result = await current;
    } finally {
      if (request === current) request = null;
    }
    if (routeAtStart !== routeVersion) return;
    if (result.job) {
      job = result.job;
      pendingPaint = true;
    }
    if (result.children_ids) {
      const oldChildren = children;
      result.children.forEach((child) => childrenById.set(child.id, child));
      const childIds = new Set(result.children_ids);
      for (const childId of childrenById.keys()) if (!childIds.has(childId)) childrenById.delete(childId);
      children = result.children_ids.map((id) => childrenById.get(id)).filter(Boolean);
      childrenRevision = result.children_revision;
      if (children.length !== oldChildren.length || children.some((child, i) => child !== oldChildren[i])) pendingPaint = true;
    }
    if (result.parent?.topic !== parent?.topic || result.parent?.id !== parent?.id) pendingPaint = true;
    parent = result.parent || null;
    const incoming = result.logs.filter((entry) => entry.id > lastLogId);
    if (incoming.length) {
      logs = logs.concat(incoming);
      lastLogId = incoming.at(-1).id;
      appendLogs(incoming);
    }
    if (force || pendingPaint) render(force);
  }

  function patchJobRegions(html, force) {
    if (!regions.size) {
      app.innerHTML = html;
      $$("[data-job-region]", app).forEach((node) => regions.set(node.dataset.jobRegion, node.outerHTML));
      return new Set(regions.keys());
    }
    const template = document.createElement("template");
    template.innerHTML = html;
    const changed = new Set();
    for (const node of $$("[data-job-region]", template.content)) {
      const key = node.dataset.jobRegion;
      const markup = node.outerHTML;
      if (regions.get(key) === markup) continue;
      const current = $(`[data-job-region="${key}"]`, app);
      if (!force && (containsActiveEdit(current) || $$("video", current).some((video) => !video.paused))) {
        pendingPaint = true;
        continue;
      }
      current.replaceWith(node);
      regions.set(key, markup);
      changed.add(key);
    }
    return changed;
  }

  const logLine = (l) => `<div class="${l.level}"><span class="ts">${new Date(l.ts * 1000).toLocaleTimeString()}</span><span class="lst">${esc(META.stage_labels[l.stage] || l.stage || "")}</span><span class="m">${esc(l.message)}</span></div>`;

  function appendLogs(items) {
    const box = $("#logs");
    if (!box) return;
    const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
    box.insertAdjacentHTML("beforeend", items.map(logLine).join(""));
    if (stick) box.scrollTop = box.scrollHeight;
    const n = $("#logCount");
    if (n) n.textContent = logs.length;
  }

  function tabsFor(kind) {
    const d = job.data, script = d.script || {};
    const imgs = (d.images || []).filter(Boolean).length;
    const hasTimeline = Boolean((script.scenes && script.scenes.length) || d.clip || d.words);
    const T = {
      timeline: `${icon("sliders", "sm")}Timeline`,
      roteiro: `${icon("file", "sm")}Roteiro`,
      capa: `${icon("cover", "sm")}Capa`,
      cenas: `${icon("image", "sm")}Cenas<span class="n">${imgs}/${script.scenes?.length || 0}</span>`,
      cortes: `${icon("scissors", "sm")}Cortes<span class="n">${children.length}</span>`,
      transcricao: `${icon("wave", "sm")}Transcrição`,
      corte: `${icon("scissors", "sm")}Corte`,
      log: `${icon("term", "sm")}Log<span class="n" id="logCount">${logs.length}</span>`,
      animacao: `${icon("wand", "sm")}Animação`,
    };
    const order = {
      fonte: ["cortes", "transcricao", "log"],
      corte: hasTimeline ? ["timeline", "corte", "capa", "log"] : ["corte", "capa", "log"],
      animado: ["animacao", "roteiro", "capa", "log"],
    }[kind] || (hasTimeline ? ["timeline", "roteiro", "capa", "cenas", "log"] : ["roteiro", "capa", "cenas", "log"]);
    return order.map((k) => [k, T[k]]);
  }

  function render(force = false) {
    pendingPaint = false;
    const d = job.data, script = d.script || {}, ch = CFG.channels[job.channel] || {};
    const kind = job.kind;
    const isLong = kind === "long", isFonte = kind === "fonte", isCorte = kind === "corte";
    const wide = isLong || isFonte;
    const stageReview = job.status === "waiting_approval" && job.stages[job.stage]?.status === "review_pending";
    const stageReviewTab = {roteiro:"roteiro", imagens:"cenas", capa:"capa", transcricao:"transcricao", recorte:"corte",
      narracao:"timeline", som:"timeline", legendas:"timeline", render:"timeline", storyboard:"animacao",
      preview:"animacao", qualidade:"animacao"}[job.stage];
    const videoPath = isFonte ? relPath(job, d.source?.path)
      : stageReview && job.stage === "recorte" && d.reframed ? "reframed.mp4"
      : (d.video ? "final.mp4" : kind === "animado" && d.preview ? "preview.mp4" : null);
    const video = videoPath ? fileUrl(job, videoPath) : null;
    const title = script.title || d.source?.title || job.topic || "Novo";
    const tabs = tabsFor(kind);
    if (!tab || !tabs.some(([k]) => k === tab)) {
      const suggested = stageReview ? stageReviewTab : job.status === "waiting_approval" && job.stage === "render"
        ? (kind === "animado" ? "animacao" : "timeline") : null;
      tab = tabs.some(([key]) => key === suggested) ? suggested : tabs[0][0];
    }
    const facts = isFonte ? [
      ["Duração", d.source?.duration ? fmtTime(d.source.duration) : "—"], ["Cortes", children.length || "—"],
      ["Transcrição", d.transcript?.provider || "—"], ["Palavras", d.transcript?.words?.toLocaleString() || "—"],
    ] : isCorte ? [
      ["Duração", d.duration ? `${d.duration}s` : `${Math.round(d.clip.end - d.clip.start)}s`], ["Nota", d.clip.score ?? "—"],
      ["Trecho", `${fmtTime(d.clip.start)}–${fmtTime(d.clip.end)}`], ["Enquadramento", { face: "rosto", blur: "desfocado", center: "centro" }[d.reframe_mode] || "—"],
    ] : [
      ["Duração", d.duration ? (isLong ? fmtTime(d.duration) : `${d.duration}s`) : "—"], ["Cenas", script.scenes?.length || "—"],
      ["Voz", d.narration?.provider || "—"], ["Caracteres", d.narration?.chars?.toLocaleString() || "—"],
    ];
    const canSend = job.status === "done" && d.publish?.mode === "manual";
    const failedSend = job.status === "failed" && job.stage === "upload" && d.explicit_upload;
    const what = { short: "short", long: "vídeo", fonte: "fonte e o vídeo de origem", corte: "corte" }[kind];

    const changed = patchJobRegions(`
      <div class="crumbs" data-job-region="crumbs"><a href="#painel">Pipeline</a>${parent ? `${icon("chev", "sm")}<a href="#job/${parent.id}" class="ellipsis" style="max-width:240px">${esc(parent.topic || "Fonte")}</a>` : ""}${icon("chev", "sm")}<span class="ellipsis">${esc(title)}</span></div>
      <div class="detail-head" data-job-region="head">
        <div class="grow detail-title">
          <h1>${esc(title)}</h1>
          <div class="meta">${kindTag(kind)}${chanChip(job.channel)}${badge(job.status)}<span class="faint small">Criado ${ago(job.created_at)}</span><span class="faint mono">${job.id}</span></div>
        </div>
        <div class="row detail-actions" role="group" aria-label="Ações do vídeo">
          ${job.status === "interrupted" && job.stage !== "upload" ? `<button class="btn primary" id="resumeJob">${icon("play")}Retomar</button>` : ""}
          <button class="btn" id="retry" aria-keyshortcuts="R" ${["running", "queued"].includes(job.status) ? "disabled" : ""}>${icon("refresh")}Refazer</button>
          ${["running", "queued"].includes(job.status) ? `<button class="btn" id="cancel">${icon("x")}Cancelar</button>` : ""}
          <button class="btn danger icon" id="del" title="Excluir">${icon("trash")}</button>
        </div>
      </div>

      <div class="card" data-job-region="stepper">${stepper(job)}</div>
      <div data-job-region="notices">${jobErrorBanner(job)}${publishedBanner(job, children)}</div>
      <div data-job-region="approval">${stageReview ? `<section class="card stack" style="margin-top:16px;padding:16px">
        <h2>Revisar ${esc(META.stage_labels[job.stage])}</h2>
        ${job.stage === "qualidade" ? `<div id="jobQualityReview"></div>
          ${job.stages.qualidade.detail ? `<p class="small muted">${esc(job.stages.qualidade.detail)}</p>` : ""}` : ""}
        <div class="row wrap" style="gap:8px">
          ${tabs.some(([key]) => key === stageReviewTab) ? '<button class="btn" id="viewStageReview">Ver resultado</button>' : ""}
          <button class="btn primary" id="approveStage" aria-keyshortcuts="A">Aprovar e continuar</button>
        </div></section>`
        : job.status === "waiting_approval" ? (job.stage === "ideia" ? ideaApprovalCard(job) : job.stage === "selecao" ? clipApprovalCard(job) : job.stage === "render" ? renderApproveCard(job) : approveCard(script)) : ""}</div>

      <div class="detail-grid ${wide ? "wide" : ""}">
        <div class="phone">
          <div class="frame" data-job-region="media">${video
            ? `<video src="${video}?v=${job.stages[videoPath === "reframed.mp4" ? "recorte" : videoPath === "preview.mp4" ? "preview" : "render"]?.ended || ""}" controls playsinline preload="metadata" id="mainVideo"></video>`
            : (d.images?.some(Boolean) || d.cover?.image
              ? `<div class="phone-live-player" id="phoneLivePlayer">
                  <img id="plpImg" src="${fileUrl(job, relPath(job, (d.images?.find(Boolean) || d.cover?.image)))}" alt="">
                  <div class="caption-overlay" id="plpCaption"></div>
                  <div class="meter-overlay" id="plpMeter" style="display:none">
                    <span class="muted small" id="plpMeterLabel">${esc(ch.creative?.rating_label || "NOTA")}</span>
                    <b style="font-size:16px;color:var(--warn)" id="plpMeterScore">${esc(script.rating != null ? script.rating + "/10" : "")}</b>
                  </div>
                </div>`
              : `<div class="empty">${job.status === "running" ? icon("loader", "lg spin") : icon("film", "lg")}<span>${job.status === "running" ? "O vídeo aparece aqui quando estiver pronto" : "Sem vídeo ainda"}</span></div>`)}</div>
          <div data-job-region="media-actions">${video && !isFonte ? `<div class="row" style="margin-top:12px"><a class="btn grow" href="${video}?download=1">${icon("download")}Baixar MP4</a>
            ${canSend || failedSend ? `<button class="btn grow" id="pubNow">${icon("yt")}${failedSend ? "Reenviar ao YouTube" : "Enviar ao YouTube"}</button>
              <button class="btn grow" id="pubDraft" title="Sobe privado, sem avisar inscritos">${icon("yt")}Rascunho</button>` : ""}</div>` : ""}
          ${isFonte && d.source?.url ? `<div class="row" style="margin-top:12px"><a class="btn grow" href="${esc(d.source.url)}" target="_blank" rel="noreferrer">${icon("ext")}Abrir original</a></div>` : ""}</div>
          <dl class="facts" data-job-region="facts">${facts.map(([k, v]) => `<div><dt>${k}</dt><dd class="ellipsis">${esc(v)}</dd></div>`).join("")}</dl>
        </div>

        <div class="card" style="min-width:0">
          <div class="tabs-line" data-job-region="tabs">${tabs.map(([k, l]) => `<button data-tab="${k}">${l}</button>`).join("")}</div>
          <div id="tabBody"></div>
        </div>
      </div>`, force);

    const resume = $("#resumeJob");
    if (resume) resume.onclick = () => act(async () => {
      await api(`/api/jobs/${id}/resume`, { method: "POST" });
      await load(true);
    }, "Processamento retomado");
    $("#retry").onclick = () => openRetryDialog(job, () => load(true));
    $("#cancel") && ($("#cancel").onclick = () => act(async () => { await api(`/api/jobs/${id}/cancel`, { method: "POST" }); load(true); }, "Cancelado"));
    $("#del").onclick = () => confirm(`Excluir este ${what} e todos os arquivos?`) && act(async () => { await api(`/api/jobs/${id}`, { method: "DELETE" }); location.hash = parent ? `#job/${parent.id}` : "#painel"; }, "Excluído");
    $("#pubDraft") && ($("#pubDraft").onclick = () => act(async () => { await api(`/api/jobs/${id}/publish`, { method: "POST", body: { draft: true } }); load(true); }, "Enviando como rascunho"));
    $("#pubNow") && ($("#pubNow").onclick = () => openPublishDialog(id, load));
    $("#reuploadThumb") && ($("#reuploadThumb").onclick = () => act(async () => { await api(`/api/jobs/${id}/upload-thumbnail`, { method: "POST" }); load(true); }, "Capa reenviada ao YouTube como thumbnail"));
    $("#btnPublishIg") && ($("#btnPublishIg").onclick = () => act(async () => {
      await api(`/api/jobs/${id}/publish-instagram`, { method: "POST", body: {} });
      load(true);
    }, "Enviando vídeo para o Instagram Reels"));
    if (changed.has("approval")) {
      bindJobApproval({ job, load, stageReview, stageReviewTab, showTab: (key) => { tab = key; renderTab(); } });
    }
    $$(".tabs-line button").forEach((b) => b.onclick = () => { tab = b.dataset.tab; renderTab(); });
    const signature = currentTabSignature();
    const content = $("#tabBody");
    if (signature !== tabSignature || (force && tab !== "log")) {
      const editing = $("#scriptEdit") && !$("#scriptEdit").hidden;
      if (!force && (editing || containsActiveEdit(content) || content.dataset.playing === "true"
                     || $$("video", content).some((video) => !video.paused))) {
        pendingPaint = true;
      } else renderTab();
    } else {
      $$(".tabs-line button").forEach((button) => button.classList.toggle("active", button.dataset.tab === tab));
      if ($("#logCount")) $("#logCount").textContent = logs.length;
    }
  }

  function currentTabSignature() {
    const d = job.data;
    const values = {
      timeline: [d, job.status, job.stage, $("#mainVideo")?.getAttribute("src")],
      animacao: [d.preview, d.video, d.qa, d.qa_review, d.research, d.storyboard, d.scene3d, job.status, job.stage],
      roteiro: [d.script, d.critique],
      capa: [d.cover, d.cover_text_override],
      cenas: [d.images, d.script?.scenes],
      cortes: [children, job.status],
      transcricao: [d.transcript, job.stages.transcricao?.ended],
      corte: [d.clip, d.words, d.script, d.source_title, parent],
    };
    return JSON.stringify([tab, values[tab]]);
  }

  function renderTab() {
    tabSignature = currentTabSignature();
    stopTimelineAudio?.();
    $$(".tabs-line button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    const body = $("#tabBody");
    const d = job.data, script = d.script || {};
    if (tab === "timeline") {
      renderTimeline(body, job, load);
      return;
    }
    if (tab === "animacao") {
      renderAnimation(body, job, load);
      return;
    }
    if (tab === "log") {
      body.innerHTML = `<div class="logs" id="logs">${logs.map(logLine).join("")}</div>`;
      const box = $("#logs"); box.scrollTop = box.scrollHeight;
      return;
    }
    if (tab === "cortes") {
      if (!children.length) { body.innerHTML = emptyTab("scissors", job.status === "running" ? "Os cortes aparecem aqui quando a seleção terminar." : "Nenhum corte criado ainda."); return; }
      body.innerHTML = `<div>${children.map((c) => {
        const cl = c.data.clip || {};
        const img = c.data.cover?.image;
        return `<a class="trow clip-row" href="#job/${c.id}">
          <div class="lead"><div class="thumb" style="${img ? `background-image:url('${fileUrl(c, relPath(c, img))}')` : ""}">${img ? "" : icon("scissors", "sm")}</div>
            <div style="min-width:0"><div class="title ellipsis">${esc(c.data.script?.title || c.topic)}</div>
            <div class="sub ellipsis">${fmtTime(cl.start)}–${fmtTime(cl.end)} · ${Math.round(cl.end - cl.start)}s · ${esc(cl.reason || "")}</div></div></div>
          <div><span class="score">${cl.score ?? "—"}</span></div>
          <div>${badge(c.status)}</div>
          <div class="c-steps">${segs(c)}</div>
        </a>`;
      }).join("")}</div>`;
      return;
    }
    if (tab === "transcricao") {
      if (!d.transcript) { body.innerHTML = emptyTab("wave", "A transcrição aparece aqui quando a etapa terminar."); return; }
      const draw = () => {
        body.innerHTML = `<div class="logs transcript">${transcript.lines.map((l) => `<div><span class="ts">${fmtTime(l.start)}</span><span class="m">${esc(l.text)}</span></div>`).join("")}</div>`;
      };
      if (transcript) draw();
      else {
        body.innerHTML = `<div class="card-body"><div class="skeleton" style="height:200px"></div></div>`;
        api(`/api/jobs/${id}/transcript`).then((t) => { transcript = t; if (tab === "transcricao") draw(); }).catch((e) => { body.innerHTML = emptyTab("alert", e.message); });
      }
      return;
    }
    if (tab === "corte") return renderJobClip(body, job, load, parent);
    if (tab === "capa") return renderJobCover(body, job, load);
    if (tab === "cenas") return renderJobScenes(body, job, load);
    renderJobScript(body, job, load);
  }

  try { await load(true); } catch (e) {
    if (routeAtStart !== routeVersion) return;
    app.innerHTML = `<div class="card empty-state"><div class="ic">${icon("alert", "lg")}</div><h3>Não encontrado</h3><p>${esc(e.message)}</p><a class="btn" href="#painel">${icon("back")}Voltar ao pipeline</a></div>`;
    return;
  }
  if (routeAtStart === routeVersion) {
    if (action === "refazer") $("#retry")?.click();
    timer = setInterval(() => load().catch(() => {}), 2500);
  }
}
