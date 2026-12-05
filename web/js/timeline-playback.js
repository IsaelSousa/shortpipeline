// ShortPipeline — cursor sincronizado, reprodução e escuta isolada

function createTimelinePlayback({ body, job, load, tl, tlPlugins, getScale, getSelectedScene }) {
  let currentTime = 0;
  let isPlaying = false;
  let voiceMuted = false;
  let sfxMuted = false;
  let playTimer = null;
  let audioNarration = null;
  let audioSfx = null;
  let soloAudio = null;
  let soloUrl = null;
  const videoEl = $("#mainVideo");

  // se o player não carregar o arquivo (proxy, pedido parcial), baixa inteiro e toca da memória
  function trackAudio(url) {
    const a = new Audio(url);
    a.preload = "auto";
    a.addEventListener("error", async () => {
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (res.ok) a.src = URL.createObjectURL(await res.blob());
        else console.error("Timeline: faixa não carregou", url, res.status);
      } catch (e) { console.error("Timeline: faixa não carregou", url, e); }
    }, { once: true });
    return a;
  }
  function initAudio() {
    if (tl.audio?.narration_url) audioNarration = trackAudio(tl.audio.narration_url);
    if (tl.audio?.sfx_url) audioSfx = trackAudio(tl.audio.sfx_url);
    stopTimelineAudio = cleanupAudio;
  }

  function cleanupAudio() {
    pausePlayback();
    if (audioNarration) { audioNarration.pause(); audioNarration = null; }
    if (audioSfx) { audioSfx.pause(); audioSfx = null; }
    if (playTimer) { cancelAnimationFrame(playTimer); playTimer = null; }
    for (const plugin of tlPlugins) plugin.cleanup?.();
    if (stopTimelineAudio === cleanupAudio) stopTimelineAudio = null;
  }

  function stopSolo() {
    soloAudio?.pause();
    soloAudio = null;
    soloUrl = null;
  }

  function playSolo(url) {
    if (!url) return;
    const wasPlaying = soloUrl === url;
    pausePlayback();
    if (wasPlaying) return;
    soloUrl = url;
    const mine = () => soloUrl === url;

    // toca um endereço; resolve quando o som começa de fato. O Chrome às vezes rejeita o play() com AbortError
    // e toca mesmo assim, então só conta como falha um erro de carregamento, o bloqueio de som ou a demora.
    const attempt = (src) => new Promise((resolve, reject) => {
      soloAudio?.pause();
      const clip = new Audio(src);
      soloAudio = clip;
      let settled = false;
      const done = (fn, value) => { if (!settled) { settled = true; clearTimeout(timer); fn(value); } };
      const timer = setTimeout(() => {
        clip.pause();
        done(reject, new Error("o som não começou em 10 s"));
      }, 10000);
      clip.onended = () => { if (soloAudio === clip) stopSolo(); };
      clip.onplaying = () => done(resolve);
      clip.onerror = () => done(reject, clip.error || new Error("erro de mídia"));
      clip.play().catch((e) => { if (e?.name !== "AbortError") done(reject, e); });
    });
    const describe = (e) => {
      if (typeof MediaError !== "undefined" && e instanceof MediaError) {
        return `mídia ${e.code}${e.message ? `: ${e.message}` : ""}`;
      }
      return e?.name && e.name !== "Error" ? `${e.name}: ${e.message}` : (e?.message || String(e));
    };
    const pcm = url.includes("/timeline/audio/") ? `${url}${url.includes("?") ? "&" : "?"}pcm=true` : null;

    (async () => {
      const errors = [];
      try { await attempt(url); return; } catch (e) {
        if (!mine()) return;
        if (e?.name === "NotAllowedError") {
          stopSolo();
          toast("O navegador bloqueou o som desta página. Libere o som do site e clique de novo.", true);
          return;
        }
        errors.push(e);
      }
      // plano B: baixa o arquivo inteiro e toca da memória (contorna proxy e pedidos parciais);
      // se o formato não tocar, pede a versão em WAV
      for (const src of [url, pcm].filter(Boolean)) {
        let res;
        try { res = await fetch(src, { cache: "no-store" }); } catch (e) { errors.push(e); continue; }
        if (!mine()) return;
        if (res.status === 410) {
          stopSolo();
          toast("Este som mudou desde que você abriu a página. Recarreguei a timeline.", true);
          cleanupAudio();
          renderTimeline(body, job, load, timelineScene);
          return;
        }
        if (!res.ok) { errors.push(new Error(`HTTP ${res.status}`)); continue; }
        const blobUrl = URL.createObjectURL(await res.blob());
        if (!mine()) { URL.revokeObjectURL(blobUrl); return; }
        try { await attempt(blobUrl); return; } catch (e) {
          URL.revokeObjectURL(blobUrl);
          if (!mine()) return;
          errors.push(e);
        }
      }
      if (!mine()) return;
      stopSolo();
      console.error("Timeline: som não tocou", url, errors);
      toast(`Não foi possível ouvir este item (${errors.map(describe).join(" · ")}).`, true);
    })();
  }

  function updatePlayhead() {
    const ph = $("#tlPlayhead");
    const tm = $("#tlTimer");
    if (ph) ph.style.left = `${Math.round(currentTime * getScale())}px`;
    const handle = $("#tlPlayheadHandle");
    if (handle) {
      handle.setAttribute("aria-valuenow", currentTime.toFixed(2));
      handle.setAttribute("aria-valuetext", fmtTimeMs(currentTime));
    }
    if (tm) tm.textContent = `${fmtTimeMs(currentTime)} / ${fmtTimeMs(tl.total_duration)}`;

    const plpImg = $("#plpImg");
    const plpCaption = $("#plpCaption");
    const plpMeter = $("#plpMeter");

    const covSec = tl.cover?.in_video_seconds || 0;
    if (covSec > 0 && currentTime < covSec && tl.cover?.image_url) {
      if (plpImg) plpImg.src = tl.cover.image_url;
    } else {
      const activeSc = tl.scenes.find((sc) => currentTime >= sc.start && currentTime < sc.end) || tl.scenes[getSelectedScene()];
      if (activeSc && plpImg && activeSc.image_url) {
        plpImg.src = activeSc.image_url;
      }
    }

    const activeCap = (tl.captions || []).find((c) => currentTime >= c.start && currentTime <= c.end);
    if (plpCaption) plpCaption.textContent = activeCap ? activeCap.text : "";
    for (const plugin of tlPlugins) plugin.onTimeUpdate?.(currentTime, isPlaying);

    if (plpMeter && tl.meter) {
      plpMeter.style.display = currentTime >= tl.meter.start ? "flex" : "none";
    }
  }

  function seekTo(t) {
    currentTime = Math.max(0, Math.min(tl.total_duration, t));
    if (audioNarration) audioNarration.currentTime = currentTime;
    if (audioSfx) audioSfx.currentTime = currentTime;
    if (videoEl) videoEl.currentTime = currentTime;
    updatePlayhead();
  }

  function togglePlay() {
    if (isPlaying) {
      pausePlayback();
    } else {
      startPlayback();
    }
  }

  function startPlayback() {
    stopSolo();
    if (currentTime >= tl.total_duration - 0.1) seekTo(0);
    isPlaying = true;
    body.dataset.playing = "true";
    $("#tlPlayBtn").innerHTML = icon("pause", "sm");

    if (audioNarration) {
      audioNarration.muted = voiceMuted;
      audioNarration.play().catch(() => {});
    }
    if (audioSfx) {
      audioSfx.muted = sfxMuted;
      audioSfx.play().catch(() => {});
    }
    if (videoEl) {
      videoEl.play().catch(() => {});
    }

    function loop() {
      if (!isPlaying) return;
      if (audioNarration && !audioNarration.paused) {
        currentTime = audioNarration.currentTime;
      } else if (videoEl && !videoEl.paused) {
        currentTime = videoEl.currentTime;
      } else {
        currentTime += 0.05;
      }

      if (currentTime >= tl.total_duration) {
        pausePlayback();
        seekTo(tl.total_duration);
        return;
      }
      updatePlayhead();
      playTimer = requestAnimationFrame(loop);
    }
    playTimer = requestAnimationFrame(loop);
  }

  function pausePlayback() {
    stopSolo();
    isPlaying = false;
    delete body.dataset.playing;
    if (playTimer) cancelAnimationFrame(playTimer);
    if ($("#tlPlayBtn")) $("#tlPlayBtn").innerHTML = icon("play", "sm");
    if (audioNarration) audioNarration.pause();
    if (audioSfx) audioSfx.pause();
    if (videoEl) videoEl.pause();
    for (const plugin of tlPlugins) plugin.onPause?.();
  }

  function bindPlayback() {
    $("#tlPlayBtn").onclick = togglePlay;
    $("#tlStopBtn").onclick = () => { pausePlayback(); seekTo(0); };
    if ($("#tlToggleVoice")) {
      $("#tlToggleVoice").onclick = () => {
        voiceMuted = !voiceMuted;
        if (audioNarration) audioNarration.muted = voiceMuted;
        $("#lblVoice").textContent = voiceMuted ? "Voz (Muda)" : "Voz";
      };
    }

    if ($("#tlToggleSfx")) {
      $("#tlToggleSfx").onclick = () => {
        sfxMuted = !sfxMuted;
        if (audioSfx) audioSfx.muted = sfxMuted;
        $("#lblSfx").textContent = sfxMuted ? "Som (Mudo)" : "Som";
      };
    }
  }

  return { initAudio, bindPlayback, cleanupAudio, stopSolo, playSolo, updatePlayhead, seekTo, pausePlayback,
    getTime: () => currentTime, isPlaying: () => isPlaying };
}
