// ShortPipeline — régua, faixas e ações sobre os clipes

const TIMELINE_SFX_ICONS = {
  whoosh: "💨",
  impact: "⚡",
  riser: "📈",
  sfx: "🔔",
  blip: "⭐",
  sonic_logo: "🎵"
};

function drawTimelineRuler(tl, pxPerSec) {
  const ruler = $("#tlRuler");
  if (!ruler) return;
  let html = "";
  const step = pxPerSec < 15 ? 10 : pxPerSec < 35 ? 5 : 2;
  for (let s = 0; s <= tl.total_duration; s += 1) {
    const x = Math.round(s * pxPerSec);
    if (s % step === 0) {
      html += `<div class="tl-mark" style="left:${x}px">${fmtTime(s)}</div>`;
    } else {
      html += `<div class="tl-submark" style="left:${x}px"></div>`;
    }
  }
  ruler.innerHTML = html;
}

function drawTimelineTracks({ body, job, load, tl, pxPerSec, selectedIdx, seekTo, selectScene, playSolo, stopSolo }) {
  const trVideo = $("#tlTrackVideo");
  let vidHtml = "";
  const covSec = tl.cover?.in_video_seconds || 0;
  if (covSec > 0) {
    const covW = Math.max(16, Math.round(covSec * pxPerSec));
    vidHtml += `<div class="tl-block tl-cover-blk" style="left:0px;width:${covW}px" title="Capa (${covSec}s)">CAPA</div>`;
  }
  tl.scenes.forEach((sc, i) => {
    const left = Math.round((sc.start + covSec) * pxPerSec);
    const width = Math.max(24, Math.round(sc.duration * pxPerSec));
    const bg = sc.image_url ? `background-image:url('${sc.image_url}')` : "";
    vidHtml += `
      <div class="tl-block tl-scene-blk ${i === selectedIdx ? "selected" : ""}" data-idx="${i}" style="left:${left}px;width:${width}px;${bg}" title="Cena ${sc.scene_num}: ${esc(sc.narration)}">
        <div class="tl-scene-top">
          <span class="tl-scene-num">${sc.scene_num}</span>
          <span class="tl-scene-dur">${sc.duration}s</span>
        </div>
        <div class="tl-scene-txt">${esc(sc.narration)}</div>
        ${(sc.shots || []).slice(0, -1).map((sDur, sIdx) => {
          const cutPct = (sc.shots.slice(0, sIdx + 1).reduce((a, b) => a + b, 0) / sc.duration) * 100;
          return `<div class="tl-cut-line" style="left:${cutPct.toFixed(1)}%" title="Corte de plano (${cutPct.toFixed(0)}%)"></div>`;
        }).join("")}
      </div>
    `;
  });
  if (tl.meter) {
    const mLeft = Math.round(tl.meter.start * pxPerSec);
    vidHtml += `<div class="tl-meter-badge" style="left:${mLeft}px">${esc(tl.meter.label)} ${esc(tl.meter.score)}/10</div>`;
  }
  trVideo.innerHTML = vidHtml;

  const trCaptions = $("#tlTrackCaptions");
  let capHtml = "";
  (tl.captions || []).forEach((c) => {
    const left = Math.round(c.start * pxPerSec);
    const width = Math.max(16, Math.round((c.end - c.start) * pxPerSec));
    capHtml += `
      <button type="button" class="tl-block tl-cap-blk" style="left:${left}px;width:${width}px" title="[${c.start.toFixed(1)}s - ${c.end.toFixed(1)}s] ${esc(c.text)}">
        <span class="ellipsis">${esc(c.text)}</span>
      </button>
    `;
  });
  trCaptions.innerHTML = capHtml;
  $$(".tl-cap-blk", trCaptions).forEach((block, index) => {
    block.onclick = () => {
      const caption = tl.captions[index];
      const scene = tl.scenes.findIndex((item) => item.start <= caption.start && caption.start <= item.end);
      if (scene < 0) return;
      selectScene(scene);
      seekTo(caption.start);
      const input = $("#tlInspNarration");
      if (!input || job.kind === "corte") return;
      input.focus();
      const start = input.value.toLocaleLowerCase().indexOf(caption.text.toLocaleLowerCase());
      if (start >= 0) input.setSelectionRange(start, start + caption.text.length);
    };
  });

  const trNarr = $("#tlTrackNarration");
  let narrHtml = "";
  tl.scenes.forEach((sc, i) => {
    const left = Math.round((sc.start + covSec) * pxPerSec);
    const width = Math.max(20, Math.round(sc.duration * pxPerSec));
    narrHtml += `
      <button type="button" class="tl-block tl-speech-blk" data-idx="${i}" style="left:${left}px;width:${width}px" title="${sc.audio_url ? "Ouvir" : "Selecionar"} narração da cena ${sc.scene_num}">
        <span class="ellipsis" style="max-width:85%">${esc(sc.narration)}</span>
        <div class="wave"><span></span><span></span><span></span></div>
      </button>
    `;
  });
  trNarr.innerHTML = narrHtml;

  // --- FAIXA DE EFEITOS (SFX) ---
  const hdrSfx = $("#tlHdrSfx");
  const trSfx = $("#tlTrackSfx");
  const sfxEvents = [...(tl.sound_events || [])].sort((a, b) => a.at - b.at);

  function formatEventLabel(ev) {
    const raw = (ev.label || ev.text || ev.sound || "Som").trim();
    if (ev.type === "whoosh") return "Whoosh";
    if (ev.type === "sonic_logo") return "Assinatura";
    if (ev.type === "blip") return "Selo de nota";
    if (ev.type === "impact") {
      if (/susto/i.test(raw)) return "Susto";
      if (/revela/i.test(raw)) return "Revelação";
      return "Impacto";
    }
    let s = raw.replace(/^[\(\[\"\'\s]+|[\)\]\"\'\s]+$/g, "");
    if (s.length > 15) return s.slice(0, 13) + "…";
    return s;
  }

  function getPillWidth(label) {
    return Math.max(54, Math.min(94, Math.round((label || "").length * 5.8 + 24)));
  }

  const sfxLanes = [];
  const placedSfx = sfxEvents.map((ev) => {
    const left = Math.round(ev.at * pxPerSec);
    const label = formatEventLabel(ev);
    const width = getPillWidth(label);
    const right = left + width;

    let laneIdx = -1;
    for (let i = 0; i < sfxLanes.length; i++) {
      if (left >= sfxLanes[i] + 4) {
        laneIdx = i;
        break;
      }
    }
    if (laneIdx === -1) {
      laneIdx = sfxLanes.length;
      sfxLanes.push(right);
    } else {
      sfxLanes[laneIdx] = right;
    }
    return { ev, label, left, width, lane: laneIdx };
  });

  const numSfxLanes = Math.max(1, sfxLanes.length);
  const SFX_LANE_H = 24;
  const SFX_GAP = 4;
  const totalSfxH = numSfxLanes * SFX_LANE_H + (numSfxLanes - 1) * SFX_GAP + 10;

  if (hdrSfx) hdrSfx.style.height = `${totalSfxH}px`;
  if (trSfx) {
    trSfx.style.height = `${totalSfxH}px`;
    let sfxHtml = "";
    if (!placedSfx.length) {
      sfxHtml = `<div class="tl-empty-hint">Nenhum efeito sonoro cadastrado</div>`;
    } else {
      placedSfx.forEach(({ ev, label, left, width, lane }) => {
        const top = 5 + lane * (SFX_LANE_H + SFX_GAP);
        const ic = TIMELINE_SFX_ICONS[ev.type] || "🔔";
        const fullDesc = ev.label || ev.text || ev.sound || "Som";
        const scIdx = ev.scene ? ev.scene - 1 : -1;
        sfxHtml += `
          <button type="button" class="tl-sfx-pill tl-sfx-${ev.type || "sfx"}"
               data-at="${ev.at}" data-scene="${scIdx}"
               data-audio="${esc(ev.audio_url || "")}"
               data-label="${esc(fullDesc)}" data-type="${ev.type || "sfx"}"
               style="left:${left}px;top:${top}px;width:${width}px"
               title="${ev.audio_url ? "Ouvir · " : ""}[${ev.at}s] ${esc(fullDesc)}">
            <span class="sfx-ic">${ic}</span>
            <span class="sfx-txt">${esc(label)}</span>
          </button>
        `;
      });
    }
    trSfx.innerHTML = sfxHtml;
  }

  // --- FAIXA DE AMBIÊNCIA ---
  const hdrAmb = $("#tlHdrAmbience");
  const trAmb = $("#tlTrackAmbience");
  const beds = (tl.sound_beds || []).slice().sort((a, b) => a.start - b.start);

  if (beds.length === 0) {
    if (hdrAmb) hdrAmb.style.display = "none";
    if (trAmb) trAmb.style.display = "none";
  } else {
    if (hdrAmb) hdrAmb.style.display = "";
    if (trAmb) trAmb.style.display = "";

    const ambLanes = [];
    const placedBeds = beds.map((b) => {
      const left = Math.round(b.start * pxPerSec);
      const width = Math.max(30, Math.round(b.dur * pxPerSec));
      const right = left + width;
      let laneIdx = -1;
      for (let i = 0; i < ambLanes.length; i++) {
        if (left >= ambLanes[i]) {
          laneIdx = i;
          break;
        }
      }
      if (laneIdx === -1) {
        laneIdx = ambLanes.length;
        ambLanes.push(right);
      } else {
        ambLanes[laneIdx] = right;
      }
      return { b, left, width, lane: laneIdx };
    });

    const numAmbLanes = Math.max(1, ambLanes.length);
    const AMB_LANE_H = 24;
    const AMB_GAP = 4;
    const totalAmbH = numAmbLanes * AMB_LANE_H + (numAmbLanes - 1) * AMB_GAP + 8;

    if (hdrAmb) hdrAmb.style.height = `${totalAmbH}px`;
    if (trAmb) {
      trAmb.style.height = `${totalAmbH}px`;
      let ambHtml = "";
      placedBeds.forEach(({ b, left, width, lane }) => {
        const top = 4 + lane * (AMB_LANE_H + AMB_GAP);
        const scIdx = b.scene ? b.scene - 1 : -1;
        ambHtml += `
          <button type="button" class="tl-bed-bar" data-start="${b.start}" data-scene="${scIdx}" data-sound="${esc(b.sound)}" data-audio="${esc(b.audio_url || "")}"
               style="left:${left}px;top:${top}px;width:${width}px"
               title="${b.audio_url ? "Ouvir · " : ""}Ambiente: ${esc(b.sound)} (${b.dur}s)">
            <span class="ellipsis">🌊 ${esc(b.sound)}</span>
          </button>
        `;
      });
      trAmb.innerHTML = ambHtml;
    }
  }

  $$(".tl-scene-blk, .tl-speech-blk", $("#tlInner")).forEach((el) => {
    el.onclick = (e) => {
      e.stopPropagation();
      const idx = +el.dataset.idx;
      selectScene(idx);
      seekTo(tl.scenes[idx].start);
      if (el.classList.contains("tl-speech-blk")) playSolo(tl.scenes[idx].audio_url);
    };
  });

  function hideItemAction() {
    stopSolo();
    const el = $("#tlItemAction");
    if (el) el.hidden = true;
  }

  function showItemAction(kind, item) {
    const box = $("#tlItemAction");
    if (!box) return;
    if (kind === "sfx") {
      const ic = TIMELINE_SFX_ICONS[item.type] || "🔔";
      box.innerHTML = `
        <div class="row" style="gap:10px">
          <span style="font-size:18px">${ic}</span>
          <div>
            <div style="font-weight:600;font-size:13px">${esc(item.label || "Efeito sonoro")}</div>
            <div class="small muted">Efeito pontual aos ${item.at}s</div>
          </div>
        </div>
        <div class="row" style="gap:8px">
          <button class="btn sm ghost" id="tlItemClose">${icon("x", "sm")}</button>
          <button class="btn sm danger" id="tlDelSfxBtn">${icon("trash", "sm")}Remover este efeito</button>
        </div>
      `;
      box.hidden = false;
      $("#tlItemClose").onclick = hideItemAction;
      $("#tlDelSfxBtn").onclick = () => {
        if (confirm(`Remover o efeito "${item.label}" aos ${item.at}s? A trilha de som será remixada.`)) {
          act(async () => {
            await api(`/api/jobs/${job.id}/delete-sfx`, { method: "POST", body: { at: item.at, label: item.label } });
            await renderTimeline(body, job, load);
          }, "Efeito sonoro removido");
        }
      };
    } else if (kind === "ambience") {
      box.innerHTML = `
        <div class="row" style="gap:10px">
          <span style="font-size:18px">🌊</span>
          <div>
            <div style="font-weight:600;font-size:13px">Ambiente: ${esc(item.sound || "Fundo")}</div>
            <div class="small muted">Inicia aos ${item.start}s</div>
          </div>
        </div>
        <div class="row" style="gap:8px">
          <button class="btn sm ghost" id="tlItemClose">${icon("x", "sm")}</button>
          <button class="btn sm danger" id="tlDelAmbBtn">${icon("trash", "sm")}Remover ambiente</button>
        </div>
      `;
      box.hidden = false;
      $("#tlItemClose").onclick = hideItemAction;
      $("#tlDelAmbBtn").onclick = () => {
        if (confirm(`Remover o som ambiente "${item.sound}"? A trilha será remixada.`)) {
          act(async () => {
            await api(`/api/jobs/${job.id}/delete-ambience`, { method: "POST", body: { start: item.start, sound: item.sound } });
            await renderTimeline(body, job, load);
          }, "Som ambiente removido");
        }
      };
    }
  }

  if (trSfx) {
    $$(".tl-sfx-pill", trSfx).forEach((el) => {
      el.onclick = (e) => {
        e.stopPropagation();
        const at = parseFloat(el.dataset.at);
        seekTo(at);
        const scIdx = +el.dataset.scene;
        if (!isNaN(scIdx) && scIdx >= 0) selectScene(scIdx, false);
        showItemAction("sfx", { at, label: el.dataset.label, type: el.dataset.type });
        playSolo(el.dataset.audio);
      };
    });
  }

  if (trAmb) {
    $$(".tl-bed-bar", trAmb).forEach((el) => {
      el.onclick = (e) => {
        e.stopPropagation();
        const start = parseFloat(el.dataset.start);
        seekTo(start);
        const scIdx = +el.dataset.scene;
        if (!isNaN(scIdx) && scIdx >= 0) selectScene(scIdx, false);
        showItemAction("ambience", { start, sound: el.dataset.sound });
        playSolo(el.dataset.audio);
      };
    });
  }
}
