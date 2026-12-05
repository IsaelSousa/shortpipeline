// ShortPipeline — caixa de entrada de aprovações
const APPROVAL_LABELS = { idea: "Escolher pauta", render: "Iniciar render", stage: "Aprovar etapa", review: "Aprovar para baixar" };
let approvalItems = [];
let approvalRequest = null;
let approvalCursor = null;

function refreshApprovals() {
  if (approvalRequest) return approvalRequest;
  const query = approvalCursor == null ? "" : `?errors_since=${approvalCursor}`;
  approvalRequest = api(`/api/approvals${query}`).then(({ items, count, failures, cursor }) => {
    handlePanelAlerts(items, failures);
    approvalCursor = cursor;
    approvalItems = items;
    const badge = $("#approvalCount");
    badge.textContent = count || "";
    badge.classList.toggle("live", count > 0);
    const rows = $("#approvalRows");
    if (rows) updateApprovalRows(rows, items);
  }).finally(() => { approvalRequest = null; });
  return approvalRequest;
}

function approvalRow(item) {
  const title = esc(item.title);
  const label = META.stage_labels[item.stage] || item.stage;
  return `<div class="row wrap"><h2 class="grow"><a href="#job/${item.id}">${title}</a></h2>${chanChip(item.channel)}</div>
    <p class="small muted">${esc(label)}${item.detail ? " · " + esc(item.detail) : ""}</p>
    ${item.video ? `<details><summary>Assistir ao ${item.action === "review" ? "vídeo final" : "preview"}</summary>
      <video controls playsinline preload="none" src="${fileUrl(item, item.video)}"></video></details>` : ""}
    ${item.ideas?.length ? `<label class="field"><span>Pauta candidata</span><select data-candidate>
      ${item.ideas.map((idea, index) => `<option value="${index}">${esc(idea.topic)}</option>`).join("")}</select></label>` : ""}
    <div class="row wrap">
      ${item.action && (item.action !== "idea" || item.ideas?.length) ? `<label class="row">
        <input type="checkbox" data-select aria-label="Selecionar ${title}"> Selecionar</label>
        <button class="btn sm" data-approve aria-keyshortcuts="A">${icon("check", "sm")}${APPROVAL_LABELS[item.action]}</button>` : ""}
      <a class="btn ghost sm" href="#job/${item.id}">Abrir ${item.stage === "qualidade" ? "revisão de qualidade" : "job"}</a>
    </div><p class="small" data-approval-error role="status" hidden></p>`;
}

function updateApprovalRows(rows, items) {
  const active = new Set(items.map((item) => item.id));
  for (const row of [...rows.children]) {
    if (!active.has(row.dataset.id)) {
      if (row.contains(document.activeElement)) {
        const next = [row.nextElementSibling, row.previousElementSibling].find((node) => node && active.has(node.dataset.id));
        (next || $("#approvalSelectAll")).focus({ preventScroll: true });
      }
      row.remove();
    }
  }
  for (const item of items) {
    let row = rows.querySelector(`[data-id="${item.id}"]`);
    if (row?.dataset.revision === String(item.revision)) continue;
    if (row && (row.contains(document.activeElement) || $$("video", row).some((video) => !video.paused))) continue;
    const sameStage = row?.dataset.stage === item.stage;
    const wasSelected = sameStage && $("[data-select]", row)?.checked;
    const oldSelect = sameStage && $("[data-candidate]", row);
    const selectedTopic = oldSelect?.selectedOptions?.[0]?.textContent;
    const wasOpen = sameStage && $("details", row)?.open;
    if (!row) {
      row = document.createElement("article");
      row.className = "card stack approval-row";
      row.tabIndex = 0;
      row.dataset.id = item.id;
      rows.append(row);
    }
    row.dataset.revision = item.revision;
    row.dataset.stage = item.stage || "";
    row.innerHTML = approvalRow(item);
    if (wasSelected && $("[data-select]", row)) $("[data-select]", row).checked = true;
    if (wasOpen && $("details", row)) $("details", row).open = true;
    if (selectedTopic) {
      const select = $("[data-candidate]", row);
      const option = select && [...select.options].find((node) => node.textContent === selectedTopic);
      if (option) select.value = option.value;
    }
  }
  $("#approvalEmpty").hidden = items.length > 0;
  syncApprovalSelection(rows);
}

function syncApprovalSelection(rows) {
  const selected = $$("[data-select]:checked", rows).length;
  $("#approveSelected").disabled = !selected;
  $("#approveSelected").textContent = selected ? `Aprovar selecionados (${selected})` : "Aprovar selecionados";
}

function pageApprovals() {
  $("#app").innerHTML = `<div class="page-head"><h1>Aprovações</h1><p class="muted">Pendências de todos os canais. A revisão final libera o vídeo para baixar.</p></div>
    <div class="row wrap"><button class="btn primary" id="approveSelected" disabled>Aprovar selecionados</button>
    <button class="btn" id="approvalSelectAll">Selecionar todos</button></div>
    <p class="small muted shortcut-hint" id="approvalShortcuts">Na lista, use J / K para navegar, A para aprovar e R para abrir a refação.</p>
    <p id="approvalEmpty" class="muted" hidden>Nenhuma aprovação pendente.</p>
    <div id="approvalRows" class="stack" aria-describedby="approvalShortcuts"></div>`;
  const rows = $("#approvalRows");
  let submitting = false;
  async function submit(selected) {
    if (submitting) return;
    submitting = true;
    try {
      const batch = selected.flatMap((row) => {
        const item = approvalItems.find(({ id }) => id === row.dataset.id);
        if (!item) return [];
        const index = Number($("[data-candidate]", row)?.value || 0);
        return [{ id: item.id, revision: Number(row.dataset.revision), action: item.action, stage: row.dataset.stage,
          index, topic: item.ideas?.[index]?.topic }];
      });
      while (batch.length) {
        const actions = batch.splice(0, 100);
        const { results } = await api("/api/approvals/batch", { method: "POST", body: { actions } });
        for (const result of results) {
          const row = rows.querySelector(`[data-id="${result.id}"]`);
          if (!row) continue;
          if (result.ok) {
            if (row.contains(document.activeElement)) {
              (row.nextElementSibling || row.previousElementSibling || $("#approvalSelectAll"))?.focus({ preventScroll: true });
            }
            row.remove();
          }
          else {
            const error = $("[data-approval-error]", row);
            error.hidden = false;
            error.textContent = result.error;
            toast(result.error, true);
          }
        }
      }
      await refreshApprovals();
    } catch (error) {
      toast(error.message, true);
    } finally {
      submitting = false;
    }
  }
  rows.onchange = () => syncApprovalSelection(rows);
  rows.onclick = (event) => {
    if (event.target.closest("[data-approve]")) submit([event.target.closest("article")]);
  };
  $("#approveSelected").onclick = () => submit($$("[data-select]:checked", rows).map((box) => box.closest("article")));
  $("#approvalSelectAll").onclick = () => {
    const boxes = $$("[data-select]", rows);
    const select = boxes.some((box) => !box.checked);
    boxes.forEach((box) => { box.checked = select; });
    syncApprovalSelection(rows);
  };
  updateApprovalRows(rows, approvalItems);
  refreshApprovals().catch((error) => toast(error.message, true));
}
