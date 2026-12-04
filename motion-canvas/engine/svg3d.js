// SVG → 2.5D no Three.js: cada forma do SVG vira uma peça extrudada, empilhada na ordem do desenho (como recortes
// de papel colados). O corpo tem a espessura `depth`; cada detalhe fica um pouco acima do anterior.
//
// Usado de dois jeitos: `meshFor` monta o grupo para a camada `layer_3d`, e `drawSvgObject` renderiza o objeto
// da cena num canvas fora da tela e o cola no mundo 2D (assim queda, movimento e física continuam iguais).
import {
  Box3, Color, DirectionalLight, DoubleSide, ExtrudeGeometry, Group, HemisphereLight, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  OrthographicCamera, Scene, ShapeGeometry, Vector3, WebGLRenderer,
} from 'three';
import { SVGLoader } from 'three/addons/loaders/SVGLoader.js';
import { shade } from './util.js';

const RAD = Math.PI / 180;
const DEFS = {};
const GROUPS = new Map();

export function registerSvgDefs(defs) {
  Object.assign(DEFS, defs || {});
}

export function hasSvg(id) {
  return Boolean(DEFS[id]);
}

/** O SVG com as cores de `tint` trocadas pela cor do objeto (1ª: a cor, 2ª: a sombra, 3ª: o brilho). */
export function tintedSvg(id, color) {
  const def = DEFS[id];
  if (!color || !def.tint?.length) return def.svg;
  const swaps = [color, shade(color, -0.22), shade(color, 0.22)];
  let svg = def.svg;
  def.tint.forEach((hex, i) => { if (swaps[i]) svg = svg.replace(new RegExp(hex.replace('#', '#?'), 'gi'), swaps[i]); });
  return svg;
}

function viewBox(svg) {
  const m = svg.match(/viewBox="\s*([-\d.]+)[\s,]+([-\d.]+)[\s,]+([-\d.]+)[\s,]+([-\d.]+)/);
  return m ? m.slice(1).map(Number) : [0, 0, 100, 100];
}

function material(color, opacity) {
  // translúcido = brilho/reflexo/halo: não recebe luz (senão o halo de uma vela vira um disco cinza)
  if (opacity < 0.85) {
    return new MeshBasicMaterial({ color: new Color().setStyle(color), side: DoubleSide, transparent: true, opacity,
                                   depthWrite: false });
  }
  return new MeshStandardMaterial({
    color: new Color().setStyle(color), roughness: 0.62, metalness: 0.04, side: DoubleSide,
    
  });
}

/** Grupo 3D do asset: centrado na origem, em unidades do viewBox, y para cima, frente para +z. */
function buildGroup(id, color, depth) {
  const svg = tintedSvg(id, color);
  const [vx, vy, vw, vh] = viewBox(svg);
  const S = Math.min(vw, vh);
  const body = Math.max(0.02, depth) * 0.16 * S;
  const step = 0.012 * S;
  const group = new Group();
  const { paths } = new SVGLoader().parse(svg);
  let layer = 0;
  for (const path of paths) {
    const style = path.userData?.style || {};
    const opacity = (style.opacity ?? 1);
    const add = (geometry, col, alpha, front) => {
      const mesh = new Mesh(geometry, material(col, alpha));
      // cada peça vai do fundo (um pouco atrás, para o verso não piscar) até a sua altura na pilha
      mesh.position.z = -layer * 0.002 * S;
      mesh.renderOrder = layer;
      group.add(mesh);
      return front;
    };
    const fill = style.fill;
    if (fill && fill !== 'none' && !fill.startsWith('url(')) {
      const alpha = opacity * (style.fillOpacity ?? 1);
      // halos quase transparentes não funcionam em recorte 2.5D (o efeito `light` da engine faz esse papel)
      if (alpha >= 0.3) {
        const shapes = SVGLoader.createShapes(path);
        if (shapes.length) {
          const h = body + layer * step;
          const geometry = alpha < 0.85
            ? new ShapeGeometry(shapes, 28)
            : new ExtrudeGeometry(shapes, { depth: h, bevelEnabled: false, curveSegments: 28 });
          if (alpha < 0.85) geometry.translate(0, 0, h + 0.002 * S);
          add(geometry, fill, alpha);
          layer++;
        }
      }
    }
    const stroke = style.stroke;
    if (stroke && stroke !== 'none' && !stroke.startsWith('url(')) {
      const alpha = opacity * (style.strokeOpacity ?? 1);
      for (const sub of path.subPaths) {
        const pts = sub.getPoints();
        const geometry = SVGLoader.pointsToStroke(pts, style);
        if (!geometry) continue;
        // traço com volume: duplica em camadas finas até a altura da pilha (o contorno ganha espessura)
        const h = body + layer * step;
        for (const z of alpha < 0.85 ? [h] : [0, h * 0.5, h]) {
          const g = geometry.clone(); g.translate(0, 0, z);
          add(g, stroke, alpha);
        }
      }
      layer++;
    }
  }
  // viewBox: y para baixo e origem no canto → centro na origem e y para cima
  group.scale.set(1, -1, 1);
  group.position.set(-(vx + vw / 2), vy + vh / 2, 0);
  const holder = new Group();
  holder.add(group);
  holder.userData = { vw, vh, body };
  return holder;
}

export function groupFor(id, color, depth = 0.5) {
  const key = `${id}|${color || ''}|${depth}`;
  if (!GROUPS.has(key)) GROUPS.set(key, buildGroup(id, color, depth));
  return GROUPS.get(key);
}

/** Para a camada 3D: o asset com altura `size` unidades e a frente centrada na origem. */
export function meshFor(id, color, depth, size = 2) {
  const inner = groupFor(id, color, depth).clone();
  const { vw, vh, body } = inner.userData;
  inner.position.z = -body / 2;
  const sized = new Group();
  sized.add(inner);
  sized.scale.setScalar(size / Math.max(vw, vh));
  const outer = new Group(); // a camada 3D controla escala/rotação deste
  outer.add(sized);
  return outer;
}

// ---------- objetos da cena: render fora da tela e colagem no canvas 2D ----------
let R = null;
let failed = false;
const SPRITES = new Map();

function renderer() {
  if (R || failed) return R;
  try {
    const gl = new WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true });
    gl.setClearAlpha(0);
    const scene = new Scene();
    scene.add(new HemisphereLight(0xf2f6ff, 0x5a5670, 1.7));
    const key = new DirectionalLight(0xfff1de, 2.4);
    key.position.set(-3, 4, 6);
    scene.add(key);
    const fill = new DirectionalLight(0xbcd4ff, 0.7);
    fill.position.set(4, -1, 3);
    scene.add(fill);
    R = { gl, scene, camera: new OrthographicCamera(-1, 1, 1, -1, -1e5, 1e5) };
  } catch (e) {
    failed = true;
    console.warn('WebGL indisponível: SVG desenhado plano', e);
  }
  return R;
}

/** Desenha o objeto SVG em 2.5D centrado na origem do ctx, ocupando w×h (a frente). false se não deu (sem WebGL). */
export function drawSvgObject(ctx, id, w, h, { color, yaw = -22, pitch = 8, depth = 0.5, turn = 0 } = {}) {
  const r = renderer();
  if (!r) return false;
  const m = ctx.getTransform();
  const px = Math.hypot(m.a, m.b) * w; // largura da frente em pixels reais
  if (px < 2) return true;
  const yawDeg = yaw + turn;
  const bucket = Math.min(1400, Math.max(16, Math.ceil(px / 24) * 24));
  const key = `${id}|${color || ''}|${depth}|${Math.round(yawDeg * 2)}|${Math.round(pitch * 2)}|${bucket}`;
  let sprite = SPRITES.get(key);
  if (!sprite) {
    const holder = groupFor(id, color, depth);
    const { vw, vh, body } = holder.userData;
    holder.position.z = -body / 2;
    const pivot = new Group();
    pivot.add(holder);
    pivot.rotation.set(pitch * RAD, yawDeg * RAD, 0);
    r.scene.add(pivot);
    pivot.updateMatrixWorld(true);
    const box = new Box3().setFromObject(pivot);
    const pad = 0.02 * Math.max(vw, vh);
    box.expandByVector(new Vector3(pad, pad, 0));
    const ppu = bucket / vw; // pixels por unidade do viewBox
    const cw = Math.max(1, Math.round((box.max.x - box.min.x) * ppu));
    const ch = Math.max(1, Math.round((box.max.y - box.min.y) * ppu));
    const scale = Math.min(1, 2048 / Math.max(cw, ch));
    r.gl.setSize(Math.round(cw * scale), Math.round(ch * scale), false);
    Object.assign(r.camera, { left: box.min.x, right: box.max.x, top: box.max.y, bottom: box.min.y });
    r.camera.position.set(0, 0, 1e4);
    r.camera.lookAt(0, 0, 0);
    r.camera.updateProjectionMatrix();
    r.gl.render(r.scene, r.camera);
    r.scene.remove(pivot);
    pivot.remove(holder);
    const canvas = document.createElement('canvas');
    canvas.width = r.gl.domElement.width; canvas.height = r.gl.domElement.height;
    canvas.getContext('2d').drawImage(r.gl.domElement, 0, 0);
    sprite = { canvas, box: { x0: box.min.x, x1: box.max.x, y0: box.min.y, y1: box.max.y }, vw, vh };
    if (SPRITES.size > 160) SPRITES.delete(SPRITES.keys().next().value);
    SPRITES.set(key, sprite);
  }
  const k = w / sprite.vw;
  const kh = h / sprite.vh;
  const { x0, x1, y0, y1 } = sprite.box;
  // y do Three é para cima; no canvas é para baixo
  ctx.drawImage(sprite.canvas, x0 * k, -y1 * kh, (x1 - x0) * k, (y1 - y0) * kh);
  return true;
}
