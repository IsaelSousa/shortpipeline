// ShortPipeline — alertas locais de aprovação e falha
const ALERT_SETTINGS = "shortpipeline.alerts";
let alertContext;
let previousApprovals = null;
let deliveredAlerts = new Set();

function readPanelAlertSettings() {
  try {
    return JSON.parse(localStorage.getItem(ALERT_SETTINGS)) || {};
  } catch {
    return {};
  }
}

function savePanelAlertSettings(settings) {
  try { localStorage.setItem(ALERT_SETTINGS, JSON.stringify(settings)); } catch {}
}

function primeAlertAudio() {
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) return Promise.resolve();
  alertContext ||= new Audio();
  return alertContext.state === "running" ? Promise.resolve() : alertContext.resume().catch(() => {});
}

document.addEventListener("pointerdown", () => {
  if (readPanelAlertSettings().sound) primeAlertAudio();
}, { passive: true });

function playPanelTone(isError) {
  if (!alertContext || alertContext.state !== "running") return;
  const start = alertContext.currentTime;
  const frequencies = isError ? [392, 294] : [523, 660];
  frequencies.forEach((frequency, i) => {
    const osc = alertContext.createOscillator();
    const gain = alertContext.createGain();
    const when = start + i * 0.14;
    osc.frequency.value = frequency;
    gain.gain.setValueAtTime(0.04, when);
    gain.gain.exponentialRampToValueAtTime(0.001, when + 0.18);
    osc.connect(gain).connect(alertContext.destination);
    osc.start(when);
    osc.stop(when + 0.19);
  });
}

function handlePanelAlerts(items, failures) {
  const keyOf = (item) => `${item.id}/${item.stage}/${item.approval_started}`;
  const current = new Set(items.map(keyOf));
  const arrivals = previousApprovals ? items.filter((item) => !previousApprovals.has(keyOf(item))) : [];
  previousApprovals = current;
  const events = [
    ...arrivals.map((item) => ({ ...item, key: keyOf(item), label: "Aguardando aprovação" })),
    ...failures.map((item) => ({ ...item, key: `${item.id}/${item.status}/${item.at}`,
      label: item.status === "interrupted" ? "Processamento interrompido" : "Falha no processamento", error: true })),
  ].filter((item) => !deliveredAlerts.has(item.key));
  if (!events.length) return;
  for (const event of events) deliveredAlerts.add(event.key);
  if (deliveredAlerts.size > 300) deliveredAlerts = new Set([...deliveredAlerts].slice(-150));
  const settings = readPanelAlertSettings();
  const event = events.at(-1);
  if (settings.sound) playPanelTone(events.some((item) => item.error));
  if (!settings.browser || !("Notification" in window) || Notification.permission !== "granted") return;
  try {
    const title = events.length === 1 ? event.label : `${events.length} alertas do ShortPipeline`;
    const notice = new Notification(title, { body: event.title, icon: "/static/icon.svg", tag: "shortpipeline-panel" });
    notice.onclick = () => {
      window.focus();
      location.hash = events.length === 1 && event.error ? `#job/${event.id}` : "#aprovacoes";
      notice.close();
    };
  } catch {
    toast(event.label, event.error);
  }
}

$("#alertPrefs").onclick = () => {
  if ($("#alertDialog")) return;
  const settings = readPanelAlertSettings();
  const supported = "Notification" in window && window.isSecureContext;
  const dialog = document.createElement("dialog");
  dialog.id = "alertDialog";
  dialog.setAttribute("aria-labelledby", "alertTitle");
  dialog.innerHTML = `<form method="dialog" class="card-body stack"><h2 id="alertTitle">Alertas do painel</h2>
    <p class="small muted">Avise quando um vídeo precisar de aprovação ou o processamento falhar.</p>
    <label class="row"><input type="checkbox" id="alertBrowser" ${settings.browser && supported && Notification.permission === "granted" ? "checked" : ""} ${supported ? "" : "disabled"}> Notificações do navegador</label>
    <label class="row"><input type="checkbox" id="alertSound" ${settings.sound ? "checked" : ""}> Tocar som</label>
    <p class="small muted" data-alert-status role="status">${supported ? "Os avisos chegam enquanto o painel estiver aberto." : "Notificações do navegador precisam de localhost ou HTTPS."}</p>
    <button class="btn primary">Concluir</button></form>`;
  document.body.append(dialog);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  $("#alertBrowser", dialog).onchange = async (event) => {
    const box = event.currentTarget;
    if (box.checked) {
      let permission;
      try { permission = await Notification.requestPermission(); } catch {}
      box.checked = permission === "granted";
      $("[data-alert-status]", dialog).textContent = box.checked ? "Notificações ativadas."
        : "Permita notificações nas configurações do navegador para receber avisos.";
    }
    savePanelAlertSettings({ ...readPanelAlertSettings(), browser: box.checked });
  };
  $("#alertSound", dialog).onchange = (event) => {
    const sound = event.target.checked;
    savePanelAlertSettings({ ...readPanelAlertSettings(), sound });
    if (sound) primeAlertAudio().then(() => playPanelTone(false));
  };
  dialog.showModal();
};
