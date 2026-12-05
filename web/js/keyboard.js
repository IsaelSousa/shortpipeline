// ShortPipeline — atalhos de uma tecla restritos às áreas em foco
document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const key = event.key.toLowerCase();
  if (!["a", "r", "j", "k"].includes(key) || $("dialog[open]")) return;
  const focus = document.activeElement;
  if (focus.matches("input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable], video")) return;
  const approval = focus.closest(".approval-row");
  const scene = focus.closest(".quality-scene");
  const entry = approval || scene;
  if (entry && (key === "j" || key === "k")) {
    const next = key === "j" ? entry.nextElementSibling : entry.previousElementSibling;
    if (next) {
      event.preventDefault();
      next.focus();
    }
    return;
  }
  if (approval && key === "r") {
    event.preventDefault();
    location.hash = `#job/${approval.dataset.id}/refazer`;
    return;
  }
  let action = null;
  if (approval && key === "a") action = $("[data-approve]", approval);
  else if (scene) action = $(`[data-quality-action="${key === "a" ? "accept" : "redo"}"]`, scene);
  else if (focus.closest(".detail-actions, [data-job-region=approval]")) {
    if (key === "r") action = $("#retry");
    else if (key === "a") action = $("#approveStage, #tlTopRender, #ideaApproval [type=submit], #clipApproval [type=submit]")
      || ($("#apMode")?.value === "manual" ? $("#apOk") : null);
  }
  if (action && !action.disabled) {
    event.preventDefault();
    action.click();
  }
});
