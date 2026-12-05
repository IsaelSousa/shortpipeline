// ShortPipeline — as aprovações na página de um vídeo

function clipApprovalCard(job) {
  return `<section class="card stack" style="margin-top:16px;padding:16px">
    <h2>Revisar cortes propostos</h2>
    <form id="clipApproval" class="stack">
      <div class="idea-options">
        ${(job.data.clip_candidates || []).map((clip, index) => `<div class="clip-context clip-candidate stack">
          <label class="row" style="gap:8px"><input type="checkbox" name="candidate" value="${index}" checked>
            <strong>${esc(clip.title || "Corte")}</strong></label>
          <div class="small muted">${fmtTimeMs(clip.start)}–${fmtTimeMs(clip.end)} · nota ${esc(clip.score ?? "—")}</div>
          ${clip.reason ? `<div class="small">${esc(clip.reason)}</div>` : ""}
          <div><button class="btn sm" type="button" data-clip-context="${index}">Ver com contexto</button></div>
          <div class="clip-source-preview" hidden><video controls playsinline preload="metadata"></video></div>
          <span class="small muted" data-context-times></span>
        </div>`).join("")}
      </div>
      <div class="row wrap" style="gap:8px">
        <button class="btn primary" type="submit">Criar cortes escolhidos</button>
        <button class="btn sm" id="clipRetry" type="button">Buscar outros cortes</button>
      </div>
    </form>
  </section>`;
}

function ideaApprovalCard(job) {
  const ideas = job.data.idea_options || [];
  return `<section class="card stack" style="margin-top:16px;padding:16px">
    <h2>Escolher pauta</h2>
    ${ideas.length ? `<form id="ideaApproval" class="stack">
      <div class="idea-options">
        ${ideas.map((idea, index) => `<label class="idea-option">
          <input type="radio" name="candidate" value="${index}" ${index === 0 ? "checked" : ""}>
          <span>
            <strong>${esc(idea.topic)}</strong>
            ${idea.reason ? `<span class="small" style="color:var(--accent)">Recomendada · ${esc(idea.reason)}</span>` : ""}
            ${[["Recorte", idea.angle], ["Primeiro quadro", idea.opening], ["Entrega", idea.payoff]].map(([label, text]) =>
              text ? `<span class="small muted">${label} · ${esc(text)}</span>` : "").join("")}
          </span>
        </label>`).join("")}
      </div>
      <label class="field"><span>Pauta para o roteiro</span><textarea name="topic" maxlength="900" required>${esc(ideas[0].topic)}</textarea></label>
      <div><button class="btn primary" type="submit">Aprovar e gerar roteiro</button></div>
    </form>` : `<p class="small muted">Nenhuma candidata disponível.</p>`}
    <div><button class="btn sm" id="ideaRetry">Gerar outras pautas</button></div>
  </section>`;
}

function renderApproveCard(job) {
  return `<div class="card approve render-approve" style="margin-top:16px">
    <div class="card-head"><span class="ic">${icon("sliders")}</span><h3 class="grow">Pronto para renderizar</h3><span class="small muted">Confira a timeline com todas as faixas antes de iniciar o render</span></div>
    <div class="card-body stack">
      <p style="line-height:1.6">Todas as etapas anteriores (roteiro, narração, imagens, capa, legendas e som) foram concluídas.
      Você pode conferir a timeline abaixo com todas as faixas sincronizadas, dar play para ouvir e ver a prévia ao vivo, clicar em qualquer cena para inspecionar ou regerar, ou pedir correções para a IA antes de renderizar.</p>
      <div class="row wrap" style="justify-content:flex-end;gap:12px">
        <button class="btn" id="tlTopAi">${icon("wand")}Pedir correção para IA</button>
        <button class="btn primary" id="tlTopRender">${icon("play")}Aprovar e Iniciar Render</button>
      </div>
    </div></div>`;
}

function approveCard(job, script, ch) {
  const automatic = job.data.manual_delivery || ch.review?.automatic;
  const mode = automatic ? "manual" : ch.upload?.mode || "manual";
  return `<div class="card approve" style="margin-top:16px">
    <div class="card-head"><span class="ic">${icon("eye")}</span><h3 class="grow">Revisar e aprovar</h3><span class="small muted">Assista ao vídeo abaixo antes de aprovar</span></div>
    <div class="card-body stack">
      <div class="fields two">
        <label class="field"><span>Título</span><input id="apTitle" value="${esc(script.title || "")}" maxlength="100"></label>
        <label class="field"><span>Publicação</span><select id="apMode" ${automatic ? "disabled" : ""}>
          <option value="manual" ${mode === "manual" ? "selected" : ""}>Manual: eu baixo e posto</option>
          <option value="draft" ${mode === "draft" ? "selected" : ""}>Rascunho: subir privado e terminar no Studio</option>
          <option value="auto" ${mode === "auto" ? "selected" : ""}>Automática: enviar ao YouTube</option></select></label>
      </div>
      <label class="field"><span>Descrição</span><textarea id="apDesc" class="prose">${esc(script.description || "")}</textarea></label>
      <div class="row wrap">
        ${automatic ? '<input id="apWhen" type="hidden">' : '<label class="field" style="width:260px"><span>Agendar publicação</span><input id="apWhen" type="datetime-local"><span class="hint">Opcional, só no modo automático</span></label>'}
        <div class="grow"></div>
        <button class="btn danger" id="apNo">${icon("x")}Rejeitar</button>
        ${automatic ? "" : `<button class="btn" id="apDraft" title="Sobe privado, sem avisar inscritos; você termina no YouTube Studio">${icon("yt")}Enviar como rascunho</button>`}
        <button class="btn success" id="apOk">${icon("check")}${automatic ? "Aprovar para baixar" : "Aprovar"}</button>
      </div>
    </div></div>`;
}

function bindJobApproval({ job, load, stageReview, stageReviewTab, showTab }) {
  const id = job.id;
  if (stageReview) {
    const quality = $("#jobQualityReview");
    if (quality) renderQualityReview(quality, job, load);
    const view = $("#viewStageReview");
    if (view) view.onclick = () => { showTab(stageReviewTab); $("#tabBody").scrollIntoView({block:"nearest"}); };
    const reviewedStage = job.stage;
    $("#approveStage").onclick = () => act(async () => {
      await api(`/api/jobs/${id}/approve-stage`, {method:"POST", body:{stage:reviewedStage}});
      await load(true);
    }, "Revisão aprovada");
  } else if (job.status === "waiting_approval" && job.stage === "ideia") {
    const form = $("#ideaApproval");
    const options = job.data.idea_options || [];
    if (form) {
      form.onchange = (event) => {
        if (event.target.name === "candidate") form.elements.topic.value = options[Number(event.target.value)].topic;
      };
      form.onsubmit = (event) => {
        event.preventDefault();
        act(async () => {
          await api(`/api/jobs/${id}/approve-idea`, {method:"POST", body:{
            index: Number(form.elements.candidate.value), topic: form.elements.topic.value,
          }});
          await load(true);
        }, "Pauta aprovada");
      };
    }
    $("#ideaRetry").onclick = () => act(async () => {
      await api(`/api/jobs/${id}/retry`, {method:"POST", body:{from_stage:"ideia"}});
      await load(true);
    }, "Gerando novas candidatas");
  } else if (job.status === "waiting_approval" && job.stage === "selecao") {
    const form = $("#clipApproval");
    form.onsubmit = (event) => {
      event.preventDefault();
      const indices = new FormData(form).getAll("candidate").map(Number);
      act(async () => {
        await api(`/api/jobs/${id}/approve-clips`, {method:"POST", body:{indices}});
        await load(true);
      }, "Cortes aprovados");
    };
    $("#clipRetry").onclick = () => act(async () => {
      await api(`/api/jobs/${id}/retry`, {method:"POST", body:{from_stage:"selecao"}});
      await load(true);
    }, "Buscando outros cortes");
    $$("[data-clip-context]", form).forEach((button) => bindJobClipContext(id, button, Number(button.dataset.clipContext)));
  } else if (job.status === "waiting_approval") bindApprove(job, load, showTab);
}

function bindApprove(job, load, showTab) {
  const id = job.id;
  if (job.status === "waiting_approval" && job.stage === "render") {
    $("#tlTopRender") && ($("#tlTopRender").onclick = () => act(async () => {
      await api(`/api/jobs/${id}/start-render`, { method: "POST" });
      load(true);
    }, "Iniciando renderização"));
    $("#tlTopAi") && ($("#tlTopAi").onclick = () => {
      showTab("timeline");
      const drawer = $("#tlAiDrawer");
      if (drawer) {
        drawer.hidden = false;
        $("#tlAiInput")?.focus();
      }
    });
    return;
  }
  $("#apOk").onclick = () => act(async () => {
    const when = $("#apWhen").value;
    await api(`/api/jobs/${id}/approve`, { method: "POST", body: {
      title: $("#apTitle").value, description: $("#apDesc").value, upload_mode: $("#apMode").value,
      publish_at: when ? new Date(when).toISOString() : null } });
    document.activeElement?.blur();
    load(true);
  }, "Aprovado");
  const draft = $("#apDraft");
  if (draft) draft.onclick = () => act(async () => {
    await api(`/api/jobs/${id}/approve`, { method: "POST", body: {
      title: $("#apTitle").value, description: $("#apDesc").value, upload_mode: "draft" } });
    document.activeElement?.blur();
    load(true);
  }, "Enviando como rascunho");
  $("#apNo").onclick = () => confirm("Rejeitar este vídeo?") && act(async () => { await api(`/api/jobs/${id}/reject`, { method: "POST" }); load(true); }, "Rejeitado");
}
