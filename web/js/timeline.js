// ShortPipeline — painel: timeline de faixas antes do render

// cena selecionada na timeline; volta a 0 ao abrir outro job (pageJob)
let timelineScene = 0;

async function renderTimeline(body, job, load, initialScene = timelineScene, seekTime = null) {
  stopTimelineAudio?.();
  body.innerHTML = `<div class="card-body"><div class="skeleton" style="height:260px"></div></div>`;
  const loading = body.firstElementChild;
  let tl;
  try {
    tl = await api(`/api/jobs/${job.id}/timeline`);
  } catch (e) {
    if (!loading.isConnected) return;
    body.innerHTML = emptyTab("alert", `Falha ao carregar timeline: ${e.message}`);
    return;
  }
  if (!loading.isConnected) return;

  if (!tl.scenes?.length && !tl.total_duration) {
    body.innerHTML = emptyTab("sliders", "A timeline de faixas estará disponível assim que o roteiro e a narração forem gerados.");
    return;
  }

  let pxPerSec = 24;
  let selectedIdx = 0;
  const getSelectedScene = () => selectedIdx;
  const tlPlugins = [];
  const playback = createTimelinePlayback({ body, job, load, tl, tlPlugins, getScale: () => pxPerSec, getSelectedScene });
  const { cleanupAudio, stopSolo, playSolo, updatePlayhead, seekTo, pausePlayback, getTime, isPlaying } = playback;
  tlPlugins.push(...PLUGINS.call("createTimelinePlugin", {
    tl,
    job,
    body,
    getTime,
    isPlaying,
    pause: pausePlayback,
    seekTo,
    rerender: (idx, t = null) => renderTimeline(body, job, load, idx, t),
  }).filter(Boolean));
  playback.initAudio();
  body.innerHTML = timelineMarkup(tl, job);

  function updateScale() {
    const w = Math.max(700, Math.round(tl.total_duration * pxPerSec));
    $("#tlInner").style.width = `${w}px`;
    drawTimelineRuler(tl, pxPerSec);
    drawTimelineTracks({ body, job, load, tl, pxPerSec, selectedIdx, seekTo, selectScene, playSolo, stopSolo });
    updatePlayhead();
  }

  function selectScene(idx, clearAction = true) {
    if (idx < 0 || idx >= tl.scenes.length) return;
    selectedIdx = idx;
    timelineScene = idx;
    if (clearAction) {
      const box = $("#tlItemAction");
      if (box) box.hidden = true;
    }
    $$(".tl-scene-blk").forEach((el) => el.classList.toggle("selected", +el.dataset.idx === selectedIdx));
    renderTimelineInspector({ body, job, load, tl, tlPlugins, getSelectedScene, cleanupAudio, pausePlayback, playSolo });
  }

  updateScale();
  selectScene(Math.min(initialScene, tl.scenes.length - 1));
  if (seekTime != null) seekTo(seekTime);
  else for (const plugin of tlPlugins) plugin.onTimeUpdate?.(getTime(), isPlaying());

  playback.bindPlayback();
  $("#tlZoomIn").onclick = () => { pxPerSec = Math.min(70, Math.round(pxPerSec * 1.3)); updateScale(); };
  $("#tlZoomOut").onclick = () => { pxPerSec = Math.max(10, Math.round(pxPerSec / 1.3)); updateScale(); };
  $("#tlZoomFit").onclick = () => {
    const bodyW = $("#tlBody").clientWidth;
    pxPerSec = Math.max(10, Math.round((bodyW - 40) / tl.total_duration));
    updateScale();
  };

  const ruler = $("#tlRuler");
  const handle = $("#tlPlayheadHandle");
  const timeline = $("#tlInner");
  let drag = null;
  const pointerX = (event) => event.clientX - ruler.getBoundingClientRect().left;

  timeline.onpointerdown = (event) => {
    if (drag || event.button !== 0 || (event.target !== handle && !ruler.contains(event.target))) return;
    const fromHandle = event.target === handle;
    drag = { id: event.pointerId, offset: fromHandle ? pointerX(event) - getTime() * pxPerSec : 0 };
    timeline.setPointerCapture(event.pointerId);
    if (!fromHandle) seekTo(pointerX(event) / pxPerSec);
  };
  timeline.onpointermove = (event) => {
    if (drag?.id === event.pointerId) seekTo((pointerX(event) - drag.offset) / pxPerSec);
  };
  timeline.onpointerup = (event) => {
    if (drag?.id === event.pointerId) drag = null;
  };
  timeline.onlostpointercapture = timeline.onpointerup;
  handle.onkeydown = (event) => {
    const step = event.shiftKey ? 5 : 1;
    const positions = {
      ArrowLeft: getTime() - step, ArrowDown: getTime() - step,
      ArrowRight: getTime() + step, ArrowUp: getTime() + step,
      Home: 0, End: tl.total_duration,
    };
    if (!Object.hasOwn(positions, event.key)) return;
    event.preventDefault();
    seekTo(positions[event.key]);
  };

  bindTimelineTools({ body, job, load, tl, getTime, getSelectedScene, cleanupAudio, pausePlayback, seekTo });
}
