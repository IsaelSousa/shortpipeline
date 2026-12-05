// ShortPipeline — edição e inspeção da cena selecionada

function renderTimelineInspector({ body, job, load, tl, tlPlugins, getSelectedScene, cleanupAudio, pausePlayback, playSolo }) {
  const insp = $("#tlInspector");
  if (!insp) return;
  const sc = tl.scenes[getSelectedScene()];
  if (!sc) { insp.innerHTML = ""; return; }
  const direction = [
    ["Ver", sc.direction?.visual],
    ["Ouvir", sc.direction?.audio],
    ["Descobrir", sc.direction?.reveal],
  ].filter(([, value]) => typeof value === "string" && value.trim());

  insp.innerHTML = `
    <div class="tl-insp-preview">
      ${sc.media?.kind === "video" ? `<video src="${esc(sc.media.url)}" controls muted playsinline style="width:100%;max-height:240px"></video>`
        : sc.image_url ? `<a href="${sc.image_url}" target="_blank"><img src="${sc.image_url}" alt="Cena ${sc.scene_num}"></a>` : icon("image", "lg")}
    </div>
    <div class="tl-insp-body">
      <div class="tl-insp-head">
        <div>
          <h3 style="font-size:15px">Cena ${sc.scene_num} <span class="muted small">(${fmtTimeMs(sc.start)} – ${fmtTimeMs(sc.end)} · ${sc.duration}s)</span></h3>
          ${sc.beat ? `<span class="tag beat" style="margin-top:4px">Momento de ${sc.beat === "scare" ? "susto" : "revelação"}</span>` : ""}
        </div>
        <div class="row" style="gap:8px">
          ${sc.audio_url ? `<button class="btn sm icon" id="tlPlaySolo" title="Ouvir cena">${icon("volume", "sm")}</button>` : ""}
          <button class="btn sm" id="tlAskSceneAi">${icon("wand", "sm")}Pedir correção</button>
          ${tl.scenes.length > 1 ? `<button class="btn sm danger" id="tlDeleteSceneBtn" title="Excluir esta cena do vídeo">${icon("trash", "sm")}Excluir cena</button>` : ""}
        </div>
      </div>

      ${tlPlugins.map((plugin) => plugin.inspectorHtml?.(sc) || "").join("")}

      ${direction.length ? `
        <dl class="kv" aria-label="Direção da cena">
          ${direction.map(([label, value]) => `<dt>${label}</dt><dd>${esc(value)}</dd>`).join("")}
        </dl>` : ""}

      ${sc.original_image_url ? `
        <details class="tl-visual-tools">
          <summary>Imagem e animação</summary>
          <div class="stack" style="margin-top:10px">
            <form id="tlSceneMedia" class="stack">
              ${sc.media ? `<div class="row wrap" style="gap:8px">
                <span class="small">${esc(sc.media.name)}${sc.media.credit ? ` · ${esc(sc.media.credit)}` : ""}</span>
                ${/^https?:\/\//i.test(sc.media.source_url || "") ? `<a class="small" href="${esc(sc.media.source_url)}" target="_blank" rel="noopener noreferrer">Fonte</a>` : ""}
                <button class="btn sm" type="button" id="tlRemoveMedia">Voltar à imagem gerada</button>
              </div>` : ""}
              <label class="field"><span>Foto, diagrama ou vídeo</span><input name="file" type="file" required accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.webm,.mkv"></label>
              <div class="fields two">
                <label class="field"><span>Crédito</span><input name="credit" maxlength="240" value="${esc(sc.media?.credit || "")}"></label>
                <label class="field"><span>Link da fonte</span><input name="source_url" type="url" maxlength="1000" value="${esc(sc.media?.source_url || "")}"></label>
              </div>
              <div class="row wrap" style="gap:8px">
                <button class="btn sm" type="submit">Usar mídia na cena</button>
                <span class="small muted">Até 100 MiB. Vídeos entram sem áudio.</span>
              </div>
            </form>
            <div class="row wrap" style="gap:8px">
              <button class="btn sm" id="tlUpscalePreview">Prévia Real-ESRGAN</button>
              ${sc.upscale_active ? `<button class="btn sm" id="tlUpscaleReset">Voltar à imagem original</button>` : ""}
            </div>
            <div id="tlUpscaleCompare" hidden></div>
            <form id="tlMotionForm" class="stack">
              <label class="field"><span>Motion Canvas</span>
                <select name="template">
                  <option value="highlight">Imagem com destaque</option>
                  <option value="comparison">Comparação animada</option>
                  <option value="reveal">Revelação em close</option>
                </select>
              </label>
              <div class="fields two">
                <label class="field"><span id="tlMotionTitleLabel">Texto opcional</span><input name="title" maxlength="80" value="${esc(sc.motion?.title || "")}"></label>
                <label class="field" id="tlMotionDetail"><span>Segundo valor</span><input name="detail" maxlength="80" value="${esc(sc.motion?.detail || "")}"></label>
              </div>
              <div class="fields two" id="tlMotionFocus">
                <label class="field"><span>Foco horizontal</span><input type="range" name="focus_x" min="0" max="1" step="0.01" value="${sc.motion?.focus_x ?? 0.5}"></label>
                <label class="field"><span>Foco vertical</span><input type="range" name="focus_y" min="0" max="1" step="0.01" value="${sc.motion?.focus_y ?? 0.5}"></label>
              </div>
              <div class="row wrap" style="gap:8px">
                <button type="button" class="btn sm" id="tlMotionPreview">Prévia da animação</button>
                <button class="btn sm primary" type="submit">Usar animação</button>
                ${sc.motion ? `<button type="button" class="btn sm" id="tlMotionReset">Remover animação</button>` : ""}
              </div>
              <video class="tl-motion-preview" id="tlMotionVideo" controls muted playsinline hidden></video>
            </form>
            <p class="small muted">Refaça a partir de Render para aplicar ao vídeo final.</p>
          </div>
        </details>` : ""}

      ${tl.looks?.enabled && sc.look ? `<div class="fields two">
        <label class="field"><span>Câmera da cena</span>
          <select id="tlInspLook">${[...new Set([...(tl.looks.allowed || []), sc.look])].map((id) => {
            const info = (META.looks || []).find((l) => l.id === id);
            return `<option value="${esc(id)}" ${id === sc.look ? "selected" : ""}>${esc(info?.label || id)}</option>`;
          }).join("")}</select>
          <span class="hint">${esc((META.looks || []).find((l) => l.id === sc.look)?.hint || "")} O render aplica na hora; regere a imagem para o prompt seguir a nova câmera.</span>
        </label>
        ${sc.location || sc.media?.stock ? `<div class="row wrap" style="gap:8px;align-self:center">
          ${sc.location ? `<span class="tag">${icon("image", "sm")}Lugar fixo: ${esc(sc.location)}</span>` : ""}
          ${sc.media?.stock ? `<span class="tag">${icon("image", "sm")}Material real</span>` : ""}
        </div>` : ""}
      </div>` : ""}

      <div class="fields two">
        <label class="field">
          <span>Prompt da Imagem</span>
          <textarea id="tlInspPrompt" class="prose" style="min-height:64px">${esc(sc.image_prompt || "")}</textarea>
          <div class="row" style="margin-top:4px">
            <button class="btn sm primary" id="tlRegenImg">${icon("refresh", "sm")}Regerar imagem</button>
          </div>
        </label>

        <label class="field">
          <span>Texto da Narração</span>
          <textarea id="tlInspNarration" class="prose" style="min-height:64px">${esc(sc.narration || "")}</textarea>
          <div class="row" style="margin-top:4px">
            <button class="btn sm" id="tlSaveNarration" ${sc.audio_url ? "" : "disabled"}>${icon("check", "sm")}Refazer voz da cena</button>
          </div>
        </label>
      </div>

      ${(sc.sfx || []).length || sc.ambience ? `
        <div class="row wrap" style="gap:8px;font-size:12px">
          ${sc.ambience ? `<span class="tag">${icon("wave", "sm")}Ambiente: ${esc(sc.ambience)}</span>` : ""}
          ${(sc.sfx || []).map((x) => `<span class="tag">${icon("volume", "sm")}“${esc(x.word)}” → ${esc(x.sound)}</span>`).join("")}
        </div>
      ` : ""}
    </div>
  `;

  const lookSelect = $("#tlInspLook");
  if (lookSelect) lookSelect.onchange = () => act(async () => {
    await api(`/api/jobs/${job.id}/scenes/${sc.index}/visuals`, {method: "PUT", body: {look: lookSelect.value}});
    await renderTimeline(body, job, load, sc.index);
  }, "Câmera aplicada no próximo render");

  $("#tlRegenImg").onclick = () => {
    const prompt = $("#tlInspPrompt").value;
    cleanupAudio();
    act(async () => {
      await api(`/api/jobs/${job.id}/regenerate-image/${getSelectedScene()}`, { method: "POST", body: { image_prompt: prompt } });
      load(true);
    }, `Regerando imagem da cena ${sc.scene_num}`);
  };

  $("#tlSaveNarration").onclick = () => {
    const text = $("#tlInspNarration").value;
    const button = $("#tlSaveNarration");
    button.disabled = true;
    pausePlayback();
    act(async () => {
      await api(`/api/jobs/${job.id}/scenes/${sc.index}/narration`, { method: "PUT", body: {text} });
      await load(true);
    }, "Refazendo somente a voz desta cena").finally(() => { button.disabled = false; });
  };

  $("#tlAskSceneAi").onclick = () => {
    const drawer = $("#tlAiDrawer");
    drawer.hidden = false;
    $("#tlAiInput").value = `Na cena ${sc.scene_num}: `;
    $("#tlAiInput").focus();
  };

  if ($("#tlDeleteSceneBtn")) {
    $("#tlDeleteSceneBtn").onclick = () => {
      if (confirm(`Excluir a Cena ${sc.scene_num}? O roteiro será recalculado e a narração reajustada.`)) {
        cleanupAudio();
        act(async () => {
          await api(`/api/jobs/${job.id}/delete-scene`, { method: "POST", body: { scene_num: sc.scene_num } });
          load(true);
        }, "Cena excluída com sucesso");
      }
    };
  }

  if ($("#tlPlaySolo") && sc.audio_url) {
    $("#tlPlaySolo").onclick = () => playSolo(sc.audio_url);
  }

  for (const plugin of tlPlugins) plugin.bindInspector?.(sc);

  const motionForm = $("#tlMotionForm");
  if (motionForm) {
    const base = `/api/jobs/${job.id}/scenes/${sc.index}`;
    const mediaForm = $("#tlSceneMedia");
    mediaForm.onsubmit = async (event) => {
      event.preventDefault();
      const button = mediaForm.querySelector('[type="submit"]');
      button.disabled = true;
      await act(async () => {
        await api(`${base}/media`, {method:"POST", body:new FormData(mediaForm)});
        if (mediaForm.isConnected) await renderTimeline(body, job, load, sc.index);
      }, "Mídia selecionada para o próximo render");
      button.disabled = false;
    };
    const removeMedia = $("#tlRemoveMedia");
    if (removeMedia) removeMedia.onclick = () => act(async () => {
      await api(`${base}/media`, {method:"DELETE"});
      if (mediaForm.isConnected) await renderTimeline(body, job, load, sc.index);
    }, "Imagem gerada selecionada");
    function saveVisuals(settings, message) {
      return act(async () => {
        await api(`${base}/visuals`, {method: "PUT", body: settings});
        if (motionForm.isConnected) await renderTimeline(body, job, load, sc.index);
      }, message);
    }
    const fields = motionForm.elements;
    fields.template.value = sc.motion?.template || "highlight";
    function updateMotionFields() {
      const comparison = fields.template.value === "comparison";
      $("#tlMotionTitleLabel").textContent = comparison ? "Primeiro valor" : "Texto opcional";
      $("#tlMotionDetail").hidden = !comparison;
      $("#tlMotionFocus").hidden = comparison;
      fields.title.required = fields.detail.required = comparison;
    }
    updateMotionFields();
    fields.template.onchange = updateMotionFields;
    const settings = () => ({
      template: fields.template.value, title: fields.title.value, detail: fields.detail.value,
      focus_x: Number(fields.focus_x.value), focus_y: Number(fields.focus_y.value),
    });
    motionForm.onsubmit = (e) => {
      e.preventDefault();
      saveVisuals({motion: settings()}, "Animação selecionada para o próximo render");
    };
    const motionReset = $("#tlMotionReset");
    if (motionReset) motionReset.onclick = () => saveVisuals({motion: null}, "Animação removida");
    const upscaleReset = $("#tlUpscaleReset");
    if (upscaleReset) upscaleReset.onclick = () => saveVisuals({upscale: false}, "Imagem original selecionada");

    const motionPreview = $("#tlMotionPreview"), video = $("#tlMotionVideo");
    motionPreview.onclick = async () => {
      if (!motionForm.reportValidity()) return;
      motionPreview.disabled = true;
      await act(async () => {
        const { url } = await api(`${base}/motion-preview`, {method: "POST", body: settings()});
        if (!video.isConnected) return;
        pausePlayback();
        video.src = url;
        video.hidden = false;
      });
      motionPreview.disabled = false;
    };
    const upscalePreview = $("#tlUpscalePreview"), compare = $("#tlUpscaleCompare");
    upscalePreview.onclick = async () => {
      upscalePreview.disabled = true;
      await act(async () => {
        const result = await api(`${base}/upscale-preview`, {method: "POST"});
        if (!compare.isConnected) return;
        compare.innerHTML = `<div class="tl-upscale-compare">
          <figure><a href="${esc(result.original)}" target="_blank"><img src="${esc(result.original)}" alt="Imagem original"></a><figcaption>Original</figcaption></figure>
          <figure><a href="${esc(result.url)}" target="_blank"><img src="${esc(result.url)}" alt="Imagem ampliada"></a><figcaption>Real-ESRGAN</figcaption></figure>
        </div><button class="btn sm primary" type="button">Usar imagem ampliada</button>`;
        compare.querySelector("button").onclick = () => saveVisuals({upscale: true}, "Imagem ampliada selecionada");
        compare.hidden = false;
      });
      upscalePreview.disabled = false;
    };
  }
}
