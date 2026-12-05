// ShortPipeline — folha da revisão de qualidade
async function renderQualityReview(body, job, reload) {
  body.innerHTML = '<p class="muted small">Carregando revisão por cena…</p>';
  let review;
  try {
    review = await api(`/api/jobs/${job.id}/quality`);
  } catch (error) {
    if (body.isConnected) body.textContent = error.message;
    return;
  }
  if (!body.isConnected) return;
  const note = review.score != null ? `Nota ${review.score}/10`
    : review.previous_score != null ? `Nota anterior à refação · ${review.previous_score}/10` : "Sem nota visual disponível";
  const issues = (items) => items.map(({ scene, problem, fix, source }) => `<li>
    ${scene ? `<b>Cena ${esc(scene)}</b> · ` : ""}${source ? `<span class="muted">${esc(source)}</span> · ` : ""}
    ${esc(problem)}${fix ? `<br><strong>Correção sugerida</strong> · ${esc(fix)}` : ""}</li>`).join("");
  body.innerHTML = `<p class="quality-score"><strong>${esc(note)}</strong></p>
    ${review.editable ? '<p class="small muted shortcut-hint">Nas cenas, J / K navega, A aceita e R refaz.</p>' : ""}
    ${review.unmatched.length ? `<ul class="quality-issues">${issues(review.unmatched)}</ul>` : ""}
    ${review.scenes.length ? `<div class="quality-sheet">${review.scenes.map((scene) => {
      const number = scene.index + 1;
      const state = { accepted: "Aceita", pending: "Refação pendente", redone: "Prévia refeita" }[scene.state];
      const instruction = scene.instruction ?? scene.issues.find((item) => item.fix)?.fix ?? "";
      return `<article class="quality-scene card" data-scene="${scene.index}" tabindex="0">
        <div class="row wrap"><h3 class="grow">Cena ${number}</h3>${state ? `<span class="tag">${state}</span>` : ""}</div>
        <div class="quality-frames">${scene.frames.length ? scene.frames.map((url, i) =>
          `<img src="${esc(url)}" loading="lazy" alt="Cena ${number}, quadro ${i + 1}">`).join("")
          : '<p class="muted small">Quadros indisponíveis</p>'}</div>
        ${scene.issues.length ? `<ul class="quality-issues">${issues(scene.issues)}</ul>` : '<p class="muted small">Sem problemas registrados.</p>'}
        ${scene.fixed ? '<p class="small">A IA já aplicou uma correção nesta cena.</p>' : ""}
        ${review.editable ? `<div class="row wrap quality-actions">
          <button type="button" class="btn sm" data-quality-action="accept" aria-keyshortcuts="A" ${scene.state === "accepted" ? "disabled" : ""}>${icon("check", "sm")}Aceitar</button>
          <button type="button" class="btn sm" data-quality-action="redo" aria-keyshortcuts="R">${icon("refresh", "sm")}Refazer só esta cena</button>
        </div><details><summary>Editar instrução</summary>
          <form class="stack"><label class="field"><span>Instrução de direção</span>
          <textarea maxlength="2000" name="instruction">${esc(instruction)}</textarea></label>
          <button type="submit" class="btn sm">Salvar instrução</button></form>
        </details>` : ""}</article>`;
    }).join("")}</div>` : '<p class="muted small">As cenas aparecem após a primeira prévia.</p>'}`;
  const busy = new Set();
  async function submit(card, action, instruction) {
    const index = card.dataset.scene;
    if (busy.has(index)) return;
    busy.add(index);
    const controls = $$("button:not([disabled])", card);
    controls.forEach((button) => { button.disabled = true; });
    try {
      await api(`/api/jobs/${job.id}/quality/scenes/${index}`, { method: "POST", body: { action, instruction } });
      toast({ accept: "Cena aceita", instruction: "Instrução salva", redo: "Cena adicionada à fila" }[action]);
      if (action === "redo") {
        await reload(true);
      } else if (body.isConnected) {
        await renderQualityReview(body, job, reload);
        $(`[data-scene="${index}"]`, body)?.focus({ preventScroll: true });
      }
    } catch (error) {
      toast(error.message, true);
    } finally {
      busy.delete(index);
      controls.forEach((button) => { button.disabled = false; });
    }
  }
  body.onclick = (event) => {
    const button = event.target.closest("[data-quality-action]");
    if (button) submit(button.closest("[data-scene]"), button.dataset.qualityAction);
  };
  body.onsubmit = (event) => {
    event.preventDefault();
    submit(event.target.closest("[data-scene]"), "instruction", new FormData(event.target).get("instruction"));
  };
}
