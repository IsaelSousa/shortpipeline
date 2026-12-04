// Câmera da cena: começa em `camera.start` e cada movimento parte do estado em que a anterior terminou.
// Tipos: pan, zoom, focus (centra num alvo e aproxima), follow (acompanha um alvo), shake (tremor), roll.
import { clamp, lerp, noise1, window01 } from './util.js';

export const DESIGN = { W: 1080, H: 1920 };

/** Câmera padrão: chão a 78% da altura da tela. */
export function defaultStart() {
  return { x: 0, y: -0.28 * DESIGN.H, zoom: 1 };
}

/**
 * `resolve(id, t)` devolve a posição {x, y} de um personagem ou objeto no tempo t (para follow/focus).
 * `frame_x` e `frame_y` posicionam o alvo na tela (0–1).
 */
export function cameraAt(camera, t, resolve, W, focusDistance = 0) {
  const start = { ...defaultStart(), ...(camera?.start || {}) };
  let st = { x: start.x, y: start.y, zoom: start.zoom };
  let shakeX = 0, shakeY = 0, roll = 0;
  const center = (move, zoom, time) => {
    const target = resolve(move.target, time);
    if (!target) return null;
    let { x, y } = target;
    const damping = move.type === 'follow' ? move.damping || 0 : 0;
    const span = Math.min(Math.max(0, time - move.start), 4 * damping);
    if (span > 0) {
      // Amostragem do passado, sem estado entre quadros.
      let total = 0;
      x = 0; y = 0;
      for (let step = 0; step <= 8; step++) {
        const age = span * step / 8;
        const point = resolve(move.target, time - age);
        if (!point) continue;
        const weight = Math.exp(-age / damping) * (step === 0 || step === 8 ? 0.5 : 1);
        x += point.x * weight; y += point.y * weight; total += weight;
      }
      x /= total; y /= total;
    }
    const scale = (target.perspective ?? 1) * zoom;
    const sx = ((move.frame_x ?? 0.5) - 0.5) * DESIGN.W;
    const sy = ((move.frame_y ?? 0.45) - 0.5) * DESIGN.H;
    const c = Math.cos(roll), s = Math.sin(roll);
    const dx = x - st.x, dy = y - st.y;
    const errorX = (c * dx - s * dy) * scale - sx;
    const errorY = (s * dx + c * dy) * scale - sy;
    const [zoneX, zoneY] = move.type === 'follow' ? move.dead_zone || [0, 0] : [0, 0];
    const mx = errorX - clamp(errorX, -zoneX * DESIGN.W, zoneX * DESIGN.W);
    const my = errorY - clamp(errorY, -zoneY * DESIGN.H, zoneY * DESIGN.H);
    return { x: st.x + (c * mx + s * my) / scale, y: st.y + (-s * mx + c * my) / scale,
             distance: target.distance ?? 0 };
  };
  for (const m of [...(camera?.moves || [])].sort((a, b) => a.start - b.start)) {
    if (t < m.start) continue;
    const dur = Math.max(0.01, (m.end ?? m.start + (m.dur ?? 1)) - m.start);
    const p = window01(t, m.start, dur, m.ease || 'inOut');
    if (m.type === 'shake') {
      const k = t - m.start;
      if (k < dur) {
        const amp = (m.intensity ?? 18) * (1 - k / dur);
        shakeX += noise1('shx' + m.start, k * 28) * amp;
        shakeY += noise1('shy' + m.start, k * 28) * amp;
      }
      continue;
    }
    if (m.type === 'roll') { roll = lerp(roll, m.angle ?? 0.05, p); continue; }
    const zoom = m.zoom ?? st.zoom;
    if (m.type === 'cut') {
      const target = center(m, zoom, m.start);
      st = { x: m.x ?? target?.x ?? st.x, y: m.y ?? target?.y ?? st.y, zoom };
      if (m.autofocus && target) focusDistance = target.distance;
      shakeX = 0;
      shakeY = 0;
      roll = 0;
      continue;
    }
    let to;
    if (m.type === 'follow' || m.type === 'focus') {
      // follow: acompanha o alvo enquanto dura e para onde ele estava no fim
      const time = m.type === 'follow' ? Math.min(t, m.start + dur) : m.start + dur;
      to = center(m, zoom, time) || st;
      if (m.autofocus && to.distance != null) focusDistance = lerp(focusDistance, to.distance, p);
      const blend = m.type === 'follow' ? window01(t, m.start, Math.min(0.6, dur), 'inOut') : p;
      st = { x: lerp(st.x, to.x + (m.offset_x || 0), blend), y: lerp(st.y, to.y + (m.offset_y || 0), blend),
             zoom: lerp(st.zoom, zoom, p) };
    } else {
      to = { x: m.x ?? st.x, y: m.y ?? st.y };
      st = { x: lerp(st.x, to.x, p), y: lerp(st.y, to.y, p), zoom: lerp(st.zoom, zoom, p) };
    }
  }
  return { ...st, shakeX, shakeY, roll, focusDistance, base: W / DESIGN.W };
}
