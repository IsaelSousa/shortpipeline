// ShortPipeline — fila de render na sidebar
function renderEta(seconds) {
  if (seconds == null) return "Estimativa indisponível";
  if (seconds < 60) return "< 1 min";
  const minutes = Math.ceil(seconds / 60);
  return minutes < 60 ? `~${minutes} min` : `~${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function startRenderQueue() {
  const card = $("#renderQueue");
  const count = $("[data-render-count]", card);
  const items = $("[data-render-jobs]", card);
  let previous = "";
  async function poll() {
    try {
      const { active, queue } = await api("/api/render-queue");
      const jobs = [...active, ...queue];
      const total = jobs.length;
      const states = { rendering: "Renderizando", waiting_gpu: "Aguardando GPU", queued: "Na fila" };
      const summary = total ? `· ${active.length} em execução · ${queue.length} na fila` : "· Livre";
      const html = total ? jobs.map((job) => `<div class="render-queue-item">
        <a href="#job/${job.id}" class="ellipsis">${esc(job.title)}</a>
        <p class="small muted">${states[job.state]} · ${esc(renderEta(job.eta_seconds))}</p>
      </div>`).join("") : '<p class="small muted">Nenhum render pendente.</p>';
      if (previous !== html) {
        if (!previous && total && matchMedia("(min-width: 861px)").matches) card.open = true;
        count.textContent = summary;
        items.innerHTML = html;
        previous = html;
      }
    } catch {
      if (!previous) count.textContent = "· Indisponível";
    } finally {
      setTimeout(poll, 7000);
    }
  }
  poll();
}
