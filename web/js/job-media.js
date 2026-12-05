// ShortPipeline — roteiro, capa, imagens e edição de cortes

function bindJobClipContext(id, button, index) {
  button.onclick = async () => {
    const section = button.closest(".clip-context");
    const preview = $(".clip-source-preview", section), video = $("video", preview);
    const times = $("[data-context-times]", section);
    button.disabled = true;
    await act(async () => {
      const suffix = index == null ? "" : `?index=${index}`;
      const result = await api(`/api/jobs/${id}/clip-context${suffix}`, {method:"POST"});
      if (!section.isConnected) return;
      video.src = result.url;
      preview.hidden = false;
      times.textContent = `Contexto na fonte: ${fmtTimeMs(result.start)}–${fmtTimeMs(result.end)}`;
    });
    button.disabled = false;
  };
}

function renderJobClip(body, job, load, parent) {
  const id = job.id, d = job.data, script = d.script || {};
  const cl = d.clip || {};
  const framing = cl.framing || {};
  const text = (d.words || []).map((w) => w.text).join(" ");
  body.innerHTML = `<div class="card-body stack">
    <dl class="kv">
      <dt>Nota</dt><dd><span class="score">${cl.score ?? "—"}</span></dd>
      <dt>Por quê</dt><dd>${esc(cl.reason || "—")}</dd>
      <dt>Origem</dt><dd>${parent ? `<a href="#job/${parent.id}" class="row" style="gap:6px">${icon("scissors", "sm")}<span class="ellipsis">${esc(d.source_title || parent.topic)}</span></a>` : esc(d.source_title || "—")}</dd>
      <dt>Título</dt><dd style="font-weight:550">${esc(script.title || "—")}</dd>
      <dt>Descrição</dt><dd class="muted" style="white-space:pre-wrap">${esc(script.description || "—")}</dd>
    </dl>
    <div style="border-top:1px solid var(--border);padding-top:16px" class="stack">
      <h3 style="font-size:14px">Ajustar trecho</h3>
      <div class="row wrap" style="align-items:flex-end">
        <label class="field" style="width:140px"><span>Início (s)</span><input id="clipStart" type="number" step="0.1" value="${cl.start}"></label>
        <label class="field" style="width:140px"><span>Fim (s)</span><input id="clipEnd" type="number" step="0.1" value="${cl.end}"></label>
        <label class="field"><span>Enquadramento</span><select id="clipFrameMode">
          ${[["channel","Padrão do canal"],["face","Seguir rosto"],["blur","Fundo desfocado"],["center","Centro"],["manual","Manual"]]
            .map(([mode,label]) => `<option value="${mode}" ${mode === (framing.mode || "channel") ? "selected" : ""}>${label}</option>`).join("")}
        </select></label>
        <button class="btn" id="clipApply">${icon("scissors")}Aplicar e refazer</button>
      </div>
      <div class="fields two" id="clipFrameControls" hidden>
        <label class="field"><span>Posição horizontal</span><input type="range" id="clipFrameX" min="0" max="1" step="0.01" value="${framing.x ?? 0.5}"></label>
        <label class="field"><span>Posição vertical</span><input type="range" id="clipFrameY" min="0" max="1" step="0.01" value="${framing.y ?? 0.5}"></label>
      </div>
      <div class="clip-context stack">
        <div><button class="btn sm" id="clipContext">Ouvir e ver com contexto</button></div>
        <div class="clip-source-preview" hidden>
          <video controls playsinline preload="metadata"></video>
          <div class="clip-crop-guide" hidden></div>
        </div>
        <span class="small muted" data-context-times></span>
      </div>
    </div>
    <div style="border-top:1px solid var(--border);padding-top:16px"><h3 style="font-size:14px;margin-bottom:8px">Fala do corte</h3><p style="line-height:1.65">${esc(text || "—")}</p></div>
  </div>`;
  const frameMode = $("#clipFrameMode"), x = $("#clipFrameX"), y = $("#clipFrameY");
  const preview = $(".clip-source-preview", body), video = $("video", preview), guide = $(".clip-crop-guide", preview);
  function updateCrop() {
    const manual = frameMode.value === "manual";
    $("#clipFrameControls").hidden = !manual;
    guide.hidden = !manual || !video.videoWidth;
    if (!video.videoWidth) return;
    preview.style.maxWidth = `${320 * video.videoWidth / video.videoHeight}px`;
    const width = Math.min(1, video.videoHeight * 9 / 16 / video.videoWidth);
    const height = Math.min(1, video.videoWidth * 16 / 9 / video.videoHeight);
    guide.style.width = `${width * 100}%`;
    guide.style.height = `${height * 100}%`;
    guide.style.left = `${(1 - width) * Number(x.value) * 100}%`;
    guide.style.top = `${(1 - height) * Number(y.value) * 100}%`;
  }
  frameMode.onchange = x.oninput = y.oninput = video.onloadedmetadata = updateCrop;
  updateCrop();
  bindJobClipContext(id, $("#clipContext"));
  $("#clipApply").onclick = () => act(async () => {
    await api(`/api/jobs/${id}/clip`, { method: "PUT", body: {
      start: +$("#clipStart").value, end: +$("#clipEnd").value,
      framing: {mode: frameMode.value, x: +x.value, y: +y.value},
    } });
    document.activeElement?.blur();
    load(true);
  }, "Refazendo o corte");
}

function renderJobCover(body, job, load) {
  const id = job.id, d = job.data, script = d.script || {};
  const cov = d.cover;
  const chCov = CFG.channels[job.channel]?.cover || {};
  const isLong = job.kind === "long";
  if (!chCov.enabled && !cov) { body.innerHTML = emptyTab("cover", "A capa está desligada para este canal (Canais → Capa)."); return; }
  const src = cov?.image ? `${fileUrl(job, relPath(job, cov.image))}?v=${job.stages.capa?.ended || ""}` : null;
  const text = d.cover_text_override ?? cov?.text ?? script.cover_text ?? "";
  const bgDesc = job.kind === "corte" ? "Frame do próprio corte" : chCov.source === "scene" ? `Imagem da cena ${chCov.scene || 1}` : "Imagem própria gerada por IA";
  body.innerHTML = `<div class="card-body"><div class="cover-wrap ${isLong ? "wide" : ""}">
    ${src ? `<a href="${src}" target="_blank"><img class="cover-img" src="${src}" alt="Capa"></a>` : `<div class="cover-img">${icon("cover", "lg")}</div>`}
    <div class="stack">
      <label class="field"><span>Texto da ${isLong ? "thumbnail" : "capa"}</span><input id="covText" value="${esc(text)}" placeholder="Sem texto">
        <span class="hint">Coloque a palavra de destaque entre [colchetes]. Deixe vazio para não ter texto.</span></label>
      <div class="row wrap">
        <button class="btn primary" id="covApply">${icon("check")}Aplicar texto</button>
        <button class="btn" id="covNew">${icon("refresh")}Novo fundo</button>
        ${cov?.jpg ? `<a class="btn" href="${fileUrl(job, relPath(job, cov.jpg))}?download=1">${icon("download")}Baixar JPG</a>` : ""}
      </div>
      <dl class="kv small">
        <dt>Fundo</dt><dd>${bgDesc}</dd>
        ${isLong ? `<dt>Formato</dt><dd>Thumbnail 1280×720</dd>` : `<dt>No vídeo</dt><dd>Primeiros ${chCov.in_video_seconds || 0.3}s (frame usado no feed de Shorts)</dd>`}
        <dt>Thumbnail</dt><dd>${chCov.upload_thumbnail ? "Enviada junto no upload automático" : "Não enviada"}</dd>
        ${script.cover_prompt && job.kind !== "corte" ? `<dt>Prompt</dt><dd class="faint">${esc(script.cover_prompt)}</dd>` : ""}
      </dl>
      <p class="small faint">Mudar a capa refaz legendas e render e pede nova aprovação.</p>
    </div></div></div>`;
  $("#covApply").onclick = () => act(async () => { await api(`/api/jobs/${id}/cover`, { method: "POST", body: { text: $("#covText").value } }); load(true); }, "Refazendo a capa");
  $("#covNew").onclick = () => act(async () => { await api(`/api/jobs/${id}/cover`, { method: "POST", body: { text: $("#covText").value, new_image: true } }); load(true); }, "Gerando novo fundo");
}

function renderJobScenes(body, job, load) {
  const id = job.id, d = job.data, script = d.script || {};
  if (!script.scenes) { body.innerHTML = emptyTab("image", "As cenas aparecem depois do roteiro."); return; }
  body.innerHTML = `<div class="card-body"><div class="scenes ${job.kind === "long" ? "wide" : ""}">${script.scenes.map((s, i) => {
    const img = d.images?.[i];
    const src = img ? `${fileUrl(job, relPath(job, img))}?v=${job.stages.imagens.ended || ""}` : null;
    return `<div class="scene"><div class="img">${src ? `<a href="${src}" target="_blank"><img src="${src}" loading="lazy" alt=""></a>` : icon("image", "lg")}
        <span class="num">${i + 1}</span>
        ${src ? `<button class="btn icon sm regen" data-i="${i}" title="Gerar nova imagem">${icon("refresh", "sm")}</button>` : ""}</div>
      ${s.chapter ? `<div class="chapter">${esc(s.chapter)}</div>` : ""}
      <div class="txt">${esc(s.narration)}</div>
      ${s.beat || s.ambience || (s.sfx || []).length ? `<div class="sfx-list">
        ${s.beat ? `<span class="tag beat">${s.beat === "scare" ? "susto" : "revelação"}</span>` : ""}
        ${s.ambience ? `<span class="tag" title="Ambiente">${icon("wave", "sm")}${esc(s.ambience)}</span>` : ""}
        ${(s.sfx || []).map((x) => `<span class="tag" title="Efeito na palavra “${esc(x.word)}”">${icon("volume", "sm")}${esc(x.word)} → ${esc(x.sound)}</span>`).join("")}</div>` : ""}
      <div class="prompt" title="${esc(s.image_prompt || "")}">${esc(s.image_prompt || "")}</div></div>`;
  }).join("")}</div></div>`;
  $$(".regen", body).forEach((b) => b.onclick = () => {
    const i = +b.dataset.i;
    const p = prompt("Prompt da imagem (edite se quiser):", script.scenes[i].image_prompt || "");
    if (p === null) return;
    act(async () => { await api(`/api/jobs/${id}/regenerate-image/${i}`, { method: "POST", body: { image_prompt: p } }); load(true); }, `Gerando nova imagem para a cena ${i + 1}`);
  });
}

function renderJobScript(body, job, load) {
  const id = job.id, d = job.data, script = d.script || {};
  const chapters = d.chapters || [];
  body.innerHTML = `<div class="card-body stack">
    <dl class="kv">
      ${d.format ? `<dt>Formato</dt><dd>${esc(d.format)}</dd>` : ""}
      ${d.series_no ? `<dt>Série</dt><dd>#${esc(d.series_no)}</dd>` : ""}
      ${script.music ? `<dt>Música</dt><dd>${icon("volume", "sm")} ${esc(script.music)} <span class="muted small">(escolhida pelo roteiro)</span></dd>` : ""}
      ${script.rating != null ? `<dt>${esc(CFG.channels[job.channel]?.creative?.rating_label || "Nota")}</dt><dd><span class="score">${esc(script.rating)}/10</span></dd>` : ""}
      ${d.critique?.rounds?.length ? `<dt>Revisor</dt><dd>${critiqueView(d.critique)}</dd>` : ""}
      ${(script.characters || []).length ? `<dt>Personagens</dt><dd class="stack" style="gap:4px">${script.characters.map((c) => `<div><b>${esc(c.name)}</b> <span class="muted small">${esc(c.look || "")}</span></div>`).join("")}</dd>` : ""}
      <dt>Pauta</dt><dd>${esc(job.topic || "—")}${d.source?.link ? `<div><a class="small faint row" style="gap:4px;margin-top:4px" href="${esc(d.source.link)}" target="_blank" rel="noreferrer">${icon("ext", "sm")}<span class="ellipsis">${esc(d.source.link)}</span></a></div>` : ""}</dd>
      ${script.title ? `<dt>Título</dt><dd style="font-weight:550">${esc(script.title)}</dd>
      <dt>Descrição</dt><dd style="white-space:pre-wrap" class="muted">${esc(script.description || "—")}</dd>
      <dt>Tags</dt><dd><div class="tags">${(script.tags || []).map((t) => `<span class="tag">#${esc(t)}</span>`).join("") || "—"}</div></dd>` : ""}
      ${chapters.length ? `<dt>Capítulos</dt><dd class="stack" style="gap:4px">${chapters.map((c) => `<div class="row" style="gap:10px"><span class="mono faint">${fmtTime(c.start)}</span>${esc(c.title)}</div>`).join("")}</dd>` : ""}
    </dl>
    ${script.scenes ? `
      <div class="row" style="border-top:1px solid var(--border);padding-top:16px"><h3 class="grow" style="font-size:14px">Narração</h3>
        <button class="btn sm" id="editScript">${icon("edit", "sm")}Editar roteiro</button></div>
      <div id="scriptView" class="stack" style="gap:10px">${script.scenes.map((s, i) => `${s.chapter ? `<div class="chapter">${esc(s.chapter)}</div>` : ""}<div class="row" style="align-items:flex-start;gap:12px"><span class="tag" style="flex:none">${i + 1}</span><p style="line-height:1.6">${esc(s.narration)}</p></div>`).join("")}</div>
      <div id="scriptEdit" hidden><textarea id="scriptJson" style="min-height:380px">${esc(JSON.stringify(script, null, 2))}</textarea>
        <div class="row" style="margin-top:12px;justify-content:flex-end"><button class="btn" id="cancelEdit">Cancelar</button><button class="btn primary" id="saveScript">Salvar e refazer da narração</button></div></div>`
    : emptyTab("file", "O roteiro aparece aqui quando a etapa terminar.")}
  </div>`;
  $("#editScript") && ($("#editScript").onclick = () => { $("#scriptEdit").hidden = false; $("#scriptView").hidden = true; });
  $("#cancelEdit") && ($("#cancelEdit").onclick = () => { $("#scriptEdit").hidden = true; $("#scriptView").hidden = false; });
  $("#saveScript") && ($("#saveScript").onclick = () => act(async () => {
    let s;
    try { s = JSON.parse($("#scriptJson").value); } catch { throw new Error("JSON inválido no roteiro"); }
    await api(`/api/jobs/${id}/script`, { method: "PUT", body: s });
    $("#scriptEdit").hidden = true;
    load(true);
  }, "Roteiro salvo; refazendo a partir da narração"));
}

function critiqueView(cq) {
  const LBL = { hook: "Gancho", entrega: "Entrega", ritmo: "Ritmo", final: "Final", titulo: "Título" };
  return `<div class="stack" style="gap:10px">${cq.rounds.map((r, i) => `<div class="critique">
    <div class="row" style="gap:10px"><span class="score ${r.score >= cq.min_score ? "ok" : "low"}">${r.score}/10</span>
      <span class="small muted">${cq.rounds.length > 1 ? `Rodada ${i + 1}` : ""}${r.rewritten ? " · reescrito" : r.score >= cq.min_score ? " · aprovado" : ""}</span></div>
    ${Object.keys(r.scores || {}).length ? `<div class="tags" style="margin-top:6px">${Object.entries(r.scores).map(([k, v]) => `<span class="tag">${esc(LBL[k] || k)} ${esc(v)}</span>`).join("")}</div>` : ""}
    ${(r.issues || []).length ? `<ul class="small muted" style="margin:6px 0 0 18px">${r.issues.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div>`).join("")}</div>`;
}
