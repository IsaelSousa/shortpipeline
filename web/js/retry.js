// ShortPipeline — ações guiadas de refação
const RETRY_RECIPES = [
  { key: "idea", stage: "ideia", title: "Trocar ideia", keep: "Configurações do canal e catálogo de assets",
    redo: "Pauta, roteiro, narração, visual e vídeo" },
  { key: "script", stage: "roteiro", title: "Novo roteiro", keep: "Pauta e pesquisa já feitas",
    redo: "Roteiro, narração, visual e vídeo" },
  { key: "direction", stage: "storyboard", title: "Nova direção", keep: "Pauta, roteiro, voz e assets",
    redo: "Storyboard, som, prévia, avaliação e vídeo" },
  { key: "render", stage: "render", title: "Re-renderizar", keep: "Roteiro, áudio, direção visual e cache de cenas",
    redo: "Montagem do MP4 e revisão final" },
];

const RETRY_MINUTES = { ideia: 2, roteiro: 3, pesquisa: 1, assets: 2, narracao: 2, storyboard: 3, imagens: 3,
  capa: 1, legendas: 1, som: 1, preview: 4, qualidade: 2, render: 5, download: 3, transcricao: 3, selecao: 1,
  recorte: 1, revisao: 0 };

function retryEstimate(job, stages) {
  const multiplier = job.kind === "long" ? 3 : job.kind === "animado" ? 2 : 1;
  let historical = false;
  const seconds = stages.reduce((total, name) => {
    const { started, ended, status } = job.stages[name] || {};
    if (status === "done" && ended > started) {
      historical = true;
      return total + ended - started;
    }
    return total + (RETRY_MINUTES[name] ?? 1) * 60 * multiplier;
  }, 0);
  if (seconds < 60) return "Menos de 1 min";
  const minutes = Math.ceil(seconds / 60);
  return `~${minutes} min${historical ? " com base nas etapas já feitas" : " (estimativa inicial)"}`;
}

function openRetryDialog(job, reload) {
  if ($("#retryDialog")) return;
  const order = stagesOf(job).filter((stage) => stage !== "upload");
  const recipes = RETRY_RECIPES.filter(({ stage }) => order.includes(stage));
  const extra = order.filter((stage) => !recipes.some((recipe) => recipe.stage === stage)).map((stage) => ({
    key: "stage", stage, title: `Refazer ${META.stage_labels[stage].toLowerCase()}`,
    keep: order.slice(0, order.indexOf(stage)).map((key) => META.stage_labels[key]).join(", ") || "Dados de origem",
    redo: order.slice(order.indexOf(stage)).map((key) => META.stage_labels[key]).join(", "),
  }));
  const dialog = document.createElement("dialog");
  dialog.id = "retryDialog";
  dialog.setAttribute("aria-labelledby", "retryTitle");
  const card = (option) => `<label class="card retry-option">
    <input type="radio" name="recipe" value="${option.key}/${option.stage}" required>
    <span><strong>${esc(option.title)}</strong><span class="small">Mantém · ${esc(option.keep)}</span>
    <span class="small">Refaz · ${esc(option.redo)}</span>
    <span class="small muted">${esc(retryEstimate(job, order.slice(order.indexOf(option.stage))))}</span></span></label>`;
  dialog.innerHTML = `<form class="stack retry-form">
    <div class="row"><h2 id="retryTitle" class="grow">Refazer vídeo</h2>
      <button type="button" class="btn icon" data-close aria-label="Fechar">${icon("x")}</button></div>
    <p class="small muted">Tempo de execução estimado. Fila e espera por aprovações ficam fora da conta.</p>
    ${recipes.map(card).join("")}
    ${extra.length ? `<details><summary>Mais etapas</summary><div class="stack">${extra.map(card).join("")}</div></details>` : ""}
    <button class="btn primary" type="submit" disabled>${icon("refresh")}Confirmar refação</button>
  </form>`;
  document.body.append(dialog);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  $("[data-close]", dialog).onclick = () => dialog.close();
  const submit = $("[type=submit]", dialog);
  dialog.onchange = () => { submit.disabled = false; };
  $("form", dialog).onsubmit = (event) => {
    event.preventDefault();
    const [recipe, from_stage] = new FormData(event.currentTarget).get("recipe").split("/");
    submit.disabled = true;
    act(async () => {
      try {
        await api(`/api/jobs/${job.id}/retry`, { method: "POST", body: { recipe, from_stage } });
        dialog.close();
        await reload();
      } finally {
        submit.disabled = false;
      }
    }, "Refação adicionada à fila");
  };
  dialog.showModal();
}
