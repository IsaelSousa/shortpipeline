// ShortPipeline — estrutura da timeline e dos painéis de edição

function timelineMarkup(tl, job) {
  return `
    <div class="card-body stack" style="gap:16px">
      <div class="ai-correct-drawer" id="tlAiDrawer" hidden>
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <div class="row" style="gap:8px">
            <span style="color:var(--accent)">${icon("wand")}</span>
            <b style="font-size:13.5px">Assistente de Correção com IA</b>
          </div>
          <button class="btn ghost icon sm" id="tlCloseAi" title="Fechar">${icon("x", "sm")}</button>
        </div>
        <p class="small muted" style="margin-bottom:10px">
          Peça qualquer correção antes de renderizar (ex.: mudar imagem de uma cena, reescrever fala, alterar efeitos ou capa). A IA aplica e refaz o que for necessário.
        </p>
        <div class="ai-chips">
          <span class="ai-chip" data-tpl="A imagem da cena {n} não ficou boa, troque por ">🎨 Mudar imagem da cena...</span>
          <span class="ai-chip" data-tpl="Reescreva a narração da cena {n} para: ">✍️ Ajustar narração...</span>
          <span class="ai-chip" data-tpl="Remova o efeito de susto/impacto da cena {n}">🔊 Tirar susto/impacto...</span>
          <span class="ai-chip" data-tpl="Mude o texto da capa para: ">🖼️ Trocar texto da capa...</span>
        </div>
        <textarea id="tlAiInput" class="prose" style="min-height:76px;margin-bottom:10px" placeholder="Ex.: A imagem da cena 2 não combinou, troque por um laboratório escuro e chuvoso..."></textarea>
        <div class="row" style="justify-content:flex-end;gap:10px">
          <button class="btn sm" id="tlCancelAi">Cancelar</button>
          <button class="btn sm primary" id="tlApplyAi">${icon("check", "sm")}Aplicar correção e refazer</button>
        </div>
      </div>

      <div class="ai-correct-drawer" id="tlSfxDrawer" hidden style="border-color:#38bdf8;background:color-mix(in srgb, #0284c7 15%, var(--surface-2))">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <div class="row" style="gap:8px">
            <span style="color:#38bdf8">${icon("volume")}</span>
            <b style="font-size:13.5px">Adicionar Efeito Sonoro no Cursor (<span id="sfxTimeLabel">0.0s</span>)</b>
          </div>
          <button class="btn ghost icon sm" id="tlCloseSfx" title="Fechar">${icon("x", "sm")}</button>
        </div>
        <p class="small muted" style="margin-bottom:10px">
          Escolha o tipo de efeito para inserir no momento exato da agulha. O áudio é remixado na hora.
        </p>
        <div class="row wrap" style="gap:8px">
          <button class="btn sm" data-sfx="whoosh">💨 Whoosh (Transição)</button>
          <button class="btn sm" data-sfx="impact">⚡ Impacto / Susto</button>
          <button class="btn sm" data-sfx="riser">📈 Riser (Tensão)</button>
          <button class="btn sm" data-sfx="blip">⭐ Blip / Pop</button>
          <button class="btn sm" data-sfx="sfx">🔔 Efeito geral</button>
        </div>
        <div id="tlLibSounds" class="stack" style="gap:6px;margin-top:10px" hidden></div>
        ${job.kind === "short" || job.kind === "long" ? `
        <form id="tlImportAudio" class="stack" style="gap:8px;margin-top:12px">
          <div class="fields">
            <label class="field"><span>Arquivo de áudio</span><input name="audio" type="file" accept=".mp3,.wav,.ogg,.opus,.flac,.m4a,.aac"></label>
            <label class="field"><span>Ou link direto HTTPS</span><input name="url" type="url" placeholder="https://…/som.mp3"></label>
            <label class="field"><span>Faixa</span><select name="track"><option value="events">Efeito sonoro</option><option value="beds">Ambiência em loop</option></select></label>
          </div>
          <div class="row wrap" style="justify-content:space-between;gap:8px">
            <span class="small muted">Até 25 MiB. Links precisam permitir download pelo navegador.</span>
            <button class="btn sm" type="submit">${icon("plus", "sm")}Importar áudio</button>
          </div>
        </form>` : ""}
      </div>

      <div class="ai-correct-drawer" id="tlMixerDrawer" hidden style="border-color:var(--warn);background:color-mix(in srgb, var(--warn-soft) 25%, var(--surface-2))">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <div class="row" style="gap:8px">
            <span style="color:var(--warn)">${icon("sliders")}</span>
            <b style="font-size:13.5px">Mixer de Níveis de Áudio</b>
          </div>
          <button class="btn ghost icon sm" id="tlCloseMixer" title="Fechar">${icon("x", "sm")}</button>
        </div>
        <p class="small muted" style="margin-bottom:12px">
          Ajuste o equilíbrio entre a voz da narração, a trilha sonora de fundo e os efeitos sonoros.
        </p>
        <div class="fields mixer-fields">
          <label class="field"><span>🎤 Narração (Voz)</span>
            <input type="range" id="mixVoice" min="0" max="2" step="0.05" value="${job.data?.audio_levels?.voice ?? 1.0}">
            <div class="small faint text-right" id="lblMixVoice">${Math.round((job.data?.audio_levels?.voice ?? 1.0) * 100)}%</div>
          </label>
          <label class="field"><span>🎵 Trilha / Ambiência</span>
            <input type="range" id="mixBgm" min="0" max="2" step="0.05" value="${job.data?.audio_levels?.bgm ?? 1.0}">
            <div class="small faint text-right" id="lblMixBgm">${Math.round((job.data?.audio_levels?.bgm ?? 1.0) * 100)}%</div>
          </label>
          <label class="field"><span>🔔 Efeitos (SFX)</span>
            <input type="range" id="mixSfx" min="0" max="2" step="0.05" value="${job.data?.audio_levels?.sfx ?? 1.0}">
            <div class="small faint text-right" id="lblMixSfx">${Math.round((job.data?.audio_levels?.sfx ?? 1.0) * 100)}%</div>
          </label>
        </div>
        <div class="row" style="justify-content:flex-end;margin-top:10px">
          <button class="btn sm primary" id="btnSaveMixer">${icon("check", "sm")}Salvar Níveis</button>
        </div>
      </div>

      <div class="timeline-card">
        <div class="tl-toolbar">
          <div class="tl-controls">
            <button class="btn icon sm" id="tlPlayBtn" title="Play/Pause (Espaço)">${icon("play", "sm")}</button>
            <button class="btn icon sm" id="tlStopBtn" title="Voltar ao início">${icon("back", "sm")}</button>
            <div class="tl-timer" id="tlTimer">00:00.0 / ${fmtTimeMs(tl.total_duration)}</div>
            ${tl.audio?.narration_url ? `<button class="btn sm ghost" id="tlToggleVoice">${icon("mic", "sm")} <span id="lblVoice">Voz</span></button>` : ""}
            ${tl.audio?.sfx_url ? `<button class="btn sm ghost" id="tlToggleSfx">${icon("volume", "sm")} <span id="lblSfx">Som</span></button>` : ""}
          </div>

          <div class="row" style="gap:8px">
            <button class="btn sm icon" id="tlZoomOut" title="Diminuir escala">${icon("down", "sm")}</button>
            <button class="btn sm" id="tlZoomFit" title="Ajustar à tela">Ajustar</button>
            <button class="btn sm icon" id="tlZoomIn" title="Aumentar escala">${icon("up", "sm")}</button>
            <button class="btn sm" id="tlAddSfxBtn">${icon("plus", "sm")}Adicionar SFX</button>
            <button class="btn sm" id="tlMixerBtn">${icon("sliders", "sm")}Mixer de Áudio</button>
            ${tl.status?.is_rendered ? `<button class="btn sm" id="tlCheckRender">${icon("check", "sm")}Checar render</button>` : ""}
            <button class="btn sm" id="tlOpenAiBtn">${icon("wand", "sm")}Pedir correção</button>
            ${tl.status.is_waiting_render ? `<button class="btn sm primary" id="tlDirectRender">${icon("play", "sm")}Aprovar e Renderizar</button>` : ""}
            ${tl.status.is_rendered && !tl.status.is_waiting_render && !["running", "queued"].includes(job.status) ? `<button class="btn sm ${tl.status.needs_render ? "primary" : ""}" id="tlDirectRender">${icon("refresh", "sm")}Renderizar de novo</button>` : ""}
          </div>
        </div>
        ${tl.status.needs_render && !["running", "queued"].includes(job.status) ? `<p class="small" style="color:var(--warn);margin:8px 0 0">Você mudou a timeline depois do último render. As mudanças só entram no vídeo quando você clicar em <b>Renderizar de novo</b>.</p>` : ""}

        <div class="tl-workspace">
          <div class="tl-headers">
            <div class="tl-hdr-ruler">TEMPO</div>
            <div class="tl-hdr-track tl-hdr-video">${icon("film", "sm")}Vídeo / Cenas</div>
            <div class="tl-hdr-track tl-hdr-captions">${icon("cc", "sm")}Legendas</div>
            <div class="tl-hdr-track tl-hdr-narration">${icon("mic", "sm")}Narração</div>
            <div class="tl-hdr-track tl-hdr-sfx" id="tlHdrSfx">${icon("volume", "sm")}Efeitos (SFX)</div>
            <div class="tl-hdr-track tl-hdr-ambience" id="tlHdrAmbience">🌊 Ambiência</div>
          </div>

          <div class="tl-body" id="tlBody">
            <div class="tl-inner" id="tlInner">
              <div class="tl-ruler" id="tlRuler"></div>
              <div class="tl-playhead" id="tlPlayhead">
                <div class="tl-playhead-handle" id="tlPlayheadHandle" role="slider" tabindex="0"
                     aria-label="Posição na timeline" aria-valuemin="0" aria-valuemax="${tl.total_duration}"
                     aria-valuenow="0" title="Arraste para mover o cursor"></div>
              </div>
              <div class="tl-tracks">
                <div class="tl-track tl-track-video" id="tlTrackVideo"></div>
                <div class="tl-track tl-track-captions" id="tlTrackCaptions"></div>
                <div class="tl-track tl-track-narration" id="tlTrackNarration"></div>
                <div class="tl-track tl-track-sfx" id="tlTrackSfx"></div>
                <div class="tl-track tl-track-ambience" id="tlTrackAmbience"></div>
              </div>
            </div>
          </div>
        </div>

        <div class="card-body stack" id="tlQualityReport" hidden></div>
        <div class="tl-item-action" id="tlItemAction" hidden></div>
        <div class="tl-inspector" id="tlInspector"></div>
      </div>
    </div>
  `;
}
