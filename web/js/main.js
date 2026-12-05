// ShortPipeline — painel: inicialização

async function loadPlugins() {
  const assets = await api("/api/plugins").catch(() => ({ scripts: [], styles: [] }));
  for (const href of assets.styles || []) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    document.head.append(link);
  }
  await Promise.all((assets.scripts || []).map((src) => new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = src;
    script.onload = resolve;
    script.onerror = () => { console.error("Falha ao carregar plugin:", src); resolve(); };
    document.head.append(script);
  })));
}

(async () => {
  try {
    [META, CFG] = await Promise.all([api("/api/meta"), api("/api/config"), loadPlugins()]);
  } catch (e) {
    $("#app").innerHTML = `<div class="card empty-state"><div class="ic">${icon("alert", "lg")}</div><h3>Servidor indisponível</h3><p>${esc(e.message)}</p></div>`;
    return;
  }
  renderWorker();
  renderSidebar();
  route();
  const updateApprovals = () => refreshApprovals().catch(() => {});
  updateApprovals();
  setInterval(updateApprovals, 3000);
  startRenderQueue();
})();
