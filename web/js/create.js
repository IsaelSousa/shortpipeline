// ShortPipeline — painel: diálogo de novo vídeo

// ------------------------------------------------------------------ criar
let newKind = "short";
function openNewDialog(channel, kind) {
  $("#nChan").innerHTML = chanIds().map((id) => `<option value="${id}">${esc(chanName(id))}</option>`).join("");
  if (channel && CFG.channels[channel]) $("#nChan").value = channel;
  setNewKind(kind || newKind);
  $("#nFileInfo").textContent = "";
  $("#nProgress").hidden = true;
  setTrendsOpen(false);
  $("#newDialog").showModal();
}
const CREATE_TYPES = {
  short: { button: "Criar Short", hint: "Vídeo vertical curto a partir de uma pauta.", placeholder: "Tema ou pergunta para o Short" },
  long: { button: "Criar vídeo longo", hint: "Vídeo horizontal com roteiro para a duração escolhida.", placeholder: "Tema e recorte do vídeo" },
  animado: { button: "Criar Short animado", hint: "Vídeo vertical animado, com storyboard e prévia antes do render.", placeholder: "Cena, personagem ou ideia para a animação" },
  cortes: { button: "Criar cortes", hint: "Extraia trechos de um vídeo existente. Envie um arquivo ou cole um link." },
};

function setTrendsOpen(open) {
  $("#trendsDrawer").hidden = !open;
  $("#btnOpenTrends").setAttribute("aria-expanded", String(open));
}

function setNewKind(k) {
  if (k !== newKind) setTrendsOpen(false);
  newKind = k;
  const type = CREATE_TYPES[k];
  $$("#nKind button").forEach((button) => {
    const selected = button.dataset.k === k;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  $$("#newDialog [data-for]").forEach((el) => {
    el.hidden = !el.dataset.for.split(" ").includes(k);
  });
  $$("#newDialog input, #newDialog textarea").forEach((input) => {
    input.disabled = Boolean(input.closest("[data-for][hidden]"));
  });
  const ch = CFG.channels[$("#nChan").value] || {};
  const duration = ch.video?.target_seconds;
  const engine = META.animated_engines?.[ch.animated?.engine];
  const context = k === "short" && duration ? ` Duração do canal: ~${duration} s.`
    : k === "animado" && engine ? ` Motor do canal: ${engine}.` : "";
  $("#newKindHint").textContent = type.hint + context;
  $("#nTopic").placeholder = type.placeholder || "";
  $("#nMinutes").placeholder = `${ch.long?.target_minutes ?? 8} (padrão do canal)`;
  const cl = ch.clips || {};
  $("#nClipCount").placeholder = cl.count ?? 5;
  $("#nClipMin").placeholder = cl.min_seconds ?? 25;
  $("#nClipMax").placeholder = cl.max_seconds ?? 60;
  $("#nGoLabel").textContent = type.button;
}
$$("#nKind button").forEach((b) => b.onclick = () => setNewKind(b.dataset.k));
$("#nChan").addEventListener("change", () => setNewKind(newKind));

const btnTrends = $("#btnOpenTrends");
if (btnTrends) {
  btnTrends.onclick = async () => {
    const drawer = $("#trendsDrawer");
    if (!drawer.hidden) {
      setTrendsOpen(false);
      return;
    }
    setTrendsOpen(true);
    drawer.innerHTML = `<span class="small faint">Buscando pautas quentes no Google Trends...</span>`;
    try {
      const list = await api("/api/trends?geo=BR");
      if (!list?.length) {
        drawer.innerHTML = `<span class="small faint">Nenhuma tendência encontrada.</span>`;
        return;
      }
      drawer.innerHTML = list.map((t) => `
        <button type="button" class="ai-chip" data-trend="${esc(t.query)}" title="${esc(t.news_title || t.query)}">
          ${icon("up", "sm")} <b>${esc(t.query)}</b> <span class="faint">(${esc(t.traffic || 'alta')})</span>
        </button>
      `).join("");
      $$("[data-trend]", drawer).forEach((chip) => {
        chip.onclick = () => {
          $("#nTopic").value = chip.dataset.trend;
          setTrendsOpen(false);
          $("#nTopic").focus();
        };
      });
    } catch (e) {
      drawer.innerHTML = `<span class="small err">Falha ao buscar tendências: ${esc(e.message)}</span>`;
    }
  };
}

$("#nFile").addEventListener("change", () => {
  const f = $("#nFile").files[0];
  $("#nFileInfo").textContent = f ? `${f.name} · ${(f.size / 1e6).toFixed(0)} MB` : "";
  if (f) $("#nUrl").value = "";
});

function uploadFile(file) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const fd = new FormData();
    fd.append("file", file);
    xhr.open("POST", "/api/uploads");
    const progress = $("#nProgress");
    progress.removeAttribute("value");
    progress.hidden = false;
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) progress.value = e.loaded / e.total * 100; };
    xhr.onload = () => (xhr.status < 300 ? resolve(JSON.parse(xhr.responseText)) : reject(new Error(JSON.parse(xhr.responseText || "{}").detail || "Falha no envio")));
    xhr.onerror = () => reject(new Error("Falha no envio"));
    xhr.send(fd);
  });
}

$("#newForm").addEventListener("submit", (e) => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  const btn = $("#nGo");
  btn.disabled = true;
  const kind = newKind;
  act(async () => {
    const body = { channel: $("#nChan").value, kind };
    if (kind === "cortes") {
      const file = $("#nFile").files[0];
      body.url = $("#nUrl").value.trim();
      if (file) { const up = await uploadFile(file); body.upload_id = up.id; body.file_name = up.name; }
      if (!body.url && !body.upload_id) throw new Error("Cole um link ou escolha um arquivo");
      body.count = +$("#nClipCount").value || null;
      body.min_seconds = +$("#nClipMin").value || null;
      body.max_seconds = +$("#nClipMax").value || null;
      body.instructions = $("#nInstr").value;
    } else {
      body.topic = $("#nTopic").value;
      body.count = +$("#nCount").value || 1;
      if (kind === "long") body.minutes = +$("#nMinutes").value || null;
    }
    const r = await api("/api/jobs", { method: "POST", body });
    $("#newDialog").close();
    $("#newForm").reset();
    if (r.created.length === 1) location.hash = `#job/${r.created[0]}`;
    else if (location.hash.startsWith("#painel") || !location.hash) route();
    else location.hash = "#painel";
  }, kind === "cortes" ? "Fonte enviada; os cortes aparecem quando a seleção terminar" : "Adicionado à fila").finally(() => { btn.disabled = false; });
});
