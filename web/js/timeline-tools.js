// ShortPipeline — correção assistida, efeitos, mixer e render

function bindTimelineTools({ body, job, load, tl, getTime, getSelectedScene, cleanupAudio, pausePlayback, seekTo }) {
  const checkRender = $("#tlCheckRender");
  if (checkRender) checkRender.onclick = async () => {
    checkRender.disabled = true;
    const box = $("#tlQualityReport");
    box.hidden = false;
    box.textContent = "Analisando áudio e imagem…";
    try {
      const report = await api(`/api/jobs/${job.id}/check-render`, {method: "POST"});
      if (!box.isConnected) return;
      const audio = report.lufs == null ? "" : ` · ${report.lufs} LUFS`;
      const peak = report.peak == null ? "" : ` · pico ${report.peak} dBFS`;
      box.innerHTML = `
        <strong>Checagem do render</strong>
        <div class="small muted">${report.width ?? "—"}×${report.height ?? "—"} · ${fmtTimeMs(report.duration)}${audio}${peak}</div>
        ${report.warnings.length ? report.warnings.map((item) => `
          <div class="row wrap" style="gap:8px">
            ${item.at == null ? "" : `<button class="btn sm" data-check-time="${item.at}">${fmtTimeMs(item.at)}</button>`}
            <span class="small">${esc(item.message)}</span>
          </div>`).join("") : `<span class="small muted">Nenhum alerta nos itens verificados.</span>`}`;
      $$("[data-check-time]", box).forEach((button) => {
        button.onclick = () => { pausePlayback(); seekTo(Number(button.dataset.checkTime)); };
      });
    } catch (error) {
      box.textContent = error.message;
    } finally {
      checkRender.disabled = false;
    }
  };

  $("#tlOpenAiBtn").onclick = () => {
    const d = $("#tlAiDrawer");
    d.hidden = !d.hidden;
    if (!d.hidden) $("#tlAiInput").focus();
  };
  $("#tlCloseAi").onclick = () => { $("#tlAiDrawer").hidden = true; };
  $("#tlCancelAi").onclick = () => { $("#tlAiDrawer").hidden = true; };

  $$(".ai-chip").forEach((chip) => {
    chip.onclick = () => {
      const scNum = tl.scenes[getSelectedScene()]?.scene_num || 1;
      const tpl = chip.dataset.tpl.replace("{n}", scNum);
      const input = $("#tlAiInput");
      input.value = tpl;
      input.focus();
    };
  });

  $("#tlApplyAi").onclick = () => {
    const instruction = $("#tlAiInput").value.trim();
    if (!instruction) return alert("Por favor digite o que deseja corrigir.");
    cleanupAudio();
    act(async () => {
      await api(`/api/jobs/${job.id}/ai-correct`, { method: "POST", body: { instruction } });
      load(true);
    }, "Aplicando correção com IA");
  };

  $("#tlAddSfxBtn") && ($("#tlAddSfxBtn").onclick = () => {
    const d = $("#tlSfxDrawer");
    d.hidden = !d.hidden;
    if (!d.hidden) {
      $("#sfxTimeLabel").textContent = `${getTime().toFixed(1)}s`;
    }
  });
  $("#tlCloseSfx") && ($("#tlCloseSfx").onclick = () => { $("#tlSfxDrawer").hidden = true; });

  const bindSfxButtons = (root) => $$("[data-sfx]", root).forEach((b) => {
    b.onclick = () => {
      const sfxType = b.dataset.sfx;
      cleanupAudio();
      act(async () => {
        await api(`/api/jobs/${job.id}/add-sfx`, { method: "POST", body: { at: getTime(), type: sfxType } });
        $("#tlSfxDrawer").hidden = true;
        await renderTimeline(body, job, load);
      }, `Efeito '${sfxType.replace(/^lib:/, "")}' adicionado aos ${getTime().toFixed(1)}s`);
    };
  });
  bindSfxButtons($("#tlSfxDrawer") || document);

  // sons da sua biblioteca (data/sound-packs) para o estilo do vídeo
  const libBox = $("#tlLibSounds");
  if (libBox) {
    const style = job.data?.sound?.style || "";
    api(`/api/sound-library?style=${encodeURIComponent(style)}`).then(({ sounds }) => {
      if (!sounds.length || !libBox.isConnected) return;
      libBox.innerHTML = `<div class="row" style="gap:8px;align-items:center"><span class="small muted grow">Sua biblioteca · ${sounds.length} tipos</span>
        ${sounds.length > 12 ? `<input id="tlLibFilter" placeholder="Buscar som (ex.: door, glass)" style="max-width:220px">` : ""}</div>
        <div class="row wrap" id="tlLibList" style="gap:8px;max-height:150px;overflow-y:auto">${sounds.map((x) =>
        `<button class="btn sm" data-sfx="lib:${esc(x.name)}" data-name="${esc(x.name)}" title="${x.variants > 1 ? `${x.variants} variações, uma é sorteada` : "1 arquivo"}">${icon("volume", "sm")}${esc(x.name)}${x.variants > 1 ? ` <span class="faint">×${x.variants}</span>` : ""}</button>`).join("")}</div>`;
      libBox.hidden = false;
      bindSfxButtons(libBox);
      const filter = $("#tlLibFilter", libBox);
      if (filter) filter.oninput = () => {
        const q = filter.value.trim().toLowerCase();
        $$("#tlLibList [data-name]", libBox).forEach((b) => { b.hidden = q && !b.dataset.name.includes(q); });
      };
    }).catch(() => {});
  }

  const importAudio = $("#tlImportAudio");
  if (importAudio) {
    importAudio.onsubmit = async (event) => {
      event.preventDefault();
      const button = importAudio.querySelector('button[type="submit"]');
      const at = getTime();
      const { audio, url, track } = importAudio.elements;
      button.disabled = true;
      try {
        let file = audio.files[0];
        const limit = 25 * 1024 * 1024;
        if (!file && url.value.trim()) {
          const source = new URL(url.value.trim());
          if (source.protocol !== "https:" || source.username || source.password) {
            throw new Error("Use um link HTTPS direto para um arquivo de áudio.");
          }
          const response = await fetch(source, {
            credentials: "omit", referrerPolicy: "no-referrer", signal: AbortSignal.timeout(45000),
          }).catch(() => { throw new Error("O navegador não conseguiu baixar o link. Baixe o áudio e selecione o arquivo."); });
          if (!response.ok || !response.body) throw new Error("Não foi possível baixar o áudio desse link.");
          const reader = response.body.getReader();
          const chunks = [];
          let size = 0;
          try {
            while (true) {
              const { value, done } = await reader.read();
              if (done) break;
              size += value.length;
              if (size > limit) {
                await reader.cancel();
                throw new Error("O áudio deve ter até 25 MiB.");
              }
              chunks.push(value);
            }
          } finally {
            reader.releaseLock();
          }
          const name = decodeURIComponent(source.pathname.split("/").pop() || "audio");
          file = new File(chunks, name);
        }
        if (!file?.size) throw new Error("Selecione um arquivo de áudio ou cole um link direto.");
        if (file.size > limit) throw new Error("O áudio deve ter até 25 MiB.");
        const data = new FormData();
        data.append("file", file);
        data.append("at", at);
        data.append("track", track.value);
        await api(`/api/jobs/${job.id}/import-audio`, { method: "POST", body: data });
        if (importAudio.isConnected) await renderTimeline(body, job, load);
        toast("Áudio importado na timeline");
      } catch (error) {
        toast(error.message, true);
      } finally {
        button.disabled = false;
      }
    };
  }

  $("#tlMixerBtn") && ($("#tlMixerBtn").onclick = () => {
    const d = $("#tlMixerDrawer");
    d.hidden = !d.hidden;
  });
  $("#tlCloseMixer") && ($("#tlCloseMixer").onclick = () => { $("#tlMixerDrawer").hidden = true; });

  $("#mixVoice") && ($("#mixVoice").oninput = (e) => { $("#lblMixVoice").textContent = `${Math.round(e.target.value * 100)}%`; });
  $("#mixBgm") && ($("#mixBgm").oninput = (e) => { $("#lblMixBgm").textContent = `${Math.round(e.target.value * 100)}%`; });
  $("#mixSfx") && ($("#mixSfx").oninput = (e) => { $("#lblMixSfx").textContent = `${Math.round(e.target.value * 100)}%`; });

  $("#btnSaveMixer") && ($("#btnSaveMixer").onclick = () => {
    const voice = parseFloat($("#mixVoice").value);
    const bgm = parseFloat($("#mixBgm").value);
    const sfx = parseFloat($("#mixSfx").value);
    act(async () => {
      await api(`/api/jobs/${job.id}/adjust-audio-levels`, { method: "POST", body: { voice, bgm, sfx } });
      $("#tlMixerDrawer").hidden = true;
      load(true);
    }, "Níveis de áudio salvos");
  });

  if ($("#tlDirectRender")) {
    $("#tlDirectRender").onclick = () => {
      cleanupAudio();
      act(async () => {
        await api(`/api/jobs/${job.id}/start-render`, { method: "POST" });
        load(true);
      }, "Iniciando renderização");
    };
  }
}
