// ShortPipeline — estados de interrupção e publicação

function publishedBanner(job, children) {
  const p = job.data.publish;
  if (job.kind === "fonte" && job.status === "done") return `<div class="banner ok" style="margin-top:16px"><span class="ic">${icon("scissors")}</span><div><b>${children.length} cortes criados</b>
    <div class="small muted">Cada corte segue pelo pipeline como um short. Veja a aba Cortes.</div></div></div>`;
  if (!p || job.status !== "done") return "";
  const igInfo = p.instagram ? `<div class="small muted" style="margin-top:4px"><b>Instagram:</b> <a href="${esc(p.instagram.permalink)}" target="_blank" rel="noreferrer">Ver Reel</a></div>` : (p.instagram_error ? `<div class="small" style="color:var(--err);margin-top:4px">Aviso Instagram: ${esc(p.instagram_error)}</div>` : "");
  const igBtn = `<button class="btn sm" id="btnPublishIg" title="Publicar no Instagram Reels">${icon("play", "sm")}Publicar no Reels</button>`;
  if (p.mode === "draft" && p.video_id) return `<div class="banner ok" style="margin-top:16px"><span class="ic">${icon("yt")}</span><div class="grow"><b>Rascunho no YouTube</b>
    <div class="small muted">Subiu como privado, sem avisar os inscritos. Termine e publique pelo YouTube Studio.</div>
    ${p.thumbnail_error ? `<div class="small" style="color:var(--err);margin-top:4px">Aviso na capa: ${esc(p.thumbnail_error)}</div>` : ""}
    ${igInfo}</div>
    <div class="row" style="gap:8px">
      ${igBtn}
      <button class="btn sm" id="reuploadThumb" title="Reenviar thumbnail para o YouTube">${icon("upload", "sm")}Reenviar capa</button>
      <a class="btn sm primary" href="${esc(p.studio_url || `https://studio.youtube.com/video/${p.video_id}/edit`)}" target="_blank" rel="noreferrer">${icon("ext", "sm")}Abrir no Studio</a>
    </div></div>`;
  if (p.mode === "auto" && p.url) return `<div class="banner ok" style="margin-top:16px"><span class="ic">${icon("yt")}</span><div class="grow"><b>Publicado no YouTube</b>
    <div class="small muted">${esc(p.privacy)}${p.publish_at ? ` · agendado para ${new Date(p.publish_at).toLocaleString()}` : ""}</div>
    ${p.thumbnail_error ? `<div class="small" style="color:var(--err);margin-top:4px">Aviso na capa: ${esc(p.thumbnail_error)}</div>` : ""}
    ${igInfo}</div>
    <div class="row" style="gap:8px">
      ${igBtn}
      <button class="btn sm" id="reuploadThumb" title="Reenviar thumbnail para o YouTube">${icon("upload", "sm")}Reenviar capa</button>
      <a class="btn sm" href="${esc(p.url)}" target="_blank" rel="noreferrer">${icon("ext", "sm")}Abrir</a>
    </div></div>`;
  if (p.mode === "manual") return `<div class="banner ok" style="margin-top:16px"><span class="ic">${icon("check")}</span><div class="grow"><b>Pronto para postar</b>
    <div class="small muted">Baixe o MP4 e use o título e a descrição do roteiro.</div>
    ${igInfo}</div>
    <div class="row" style="gap:8px">
      ${igBtn}
    </div></div>`;
  return "";
}

function jobErrorBanner(job) {
  if (!job.error) return "";
  const short = job.error.split("\n")[0];
  const detail = job.data.error_details || (job.error.length > 220 || job.error.includes("\n") ? job.error : "");
  const interrupted = job.status === "interrupted";
  const label = META.stage_labels[job.stage];
  return `<div class="banner ${interrupted ? "" : "err"} job-error"><span class="ic">${icon("alert")}</span>
    <div><b>${interrupted ? "Processamento interrompido" : label ? `Falha em ${esc(label)}` : "Falha no processamento"}</b>
      <p class="small">${esc(short.length > 220 ? short.slice(0, 217) + "…" : short)}</p>
      ${interrupted && job.stage === "upload" ? '<p class="small">Confira a publicação no destino antes de reenviar.</p>' : ""}
      ${detail ? `<details><summary>Detalhes</summary><pre>${esc(detail)}</pre></details>` : ""}
    </div></div>`;
}
