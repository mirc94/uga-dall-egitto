// Color grading per zona e per ora: tabelle colore 3D (32 x 32 x 32) preparate in Blender (blender/color_grading.py)
// sui render di riferimento del gioco, applicate per ultime, dopo il tone mapping. Costa una lettura di texture per pixel.
// Quando cambiano zona o fase la tabella in uso scivola verso la nuova in un paio di secondi.
import * as THREE from 'three';
import { LUTPass } from 'three/addons/postprocessing/LUTPass.js';
import { GRADO } from './grado_lut.js';

const N = GRADO.n, TABS = {};
const cur = new Float32Array(N * N * N * 3), data = new Uint8Array(N * N * N * 4);
let target = null, tex = null, pass = null, started = false;

export function createGrading(manager) {
  tex = new THREE.Data3DTexture(data, N, N, N);
  tex.format = THREE.RGBAFormat; tex.type = THREE.UnsignedByteType;
  tex.minFilter = tex.magFilter = THREE.LinearFilter; tex.wrapS = tex.wrapT = tex.wrapR = THREE.ClampToEdgeWrapping; tex.unpackAlignment = 1;
  // identita' finche' le tabelle non arrivano
  for (let b = 0; b < N; b++) for (let g = 0; g < N; g++) for (let r = 0; r < N; r++) {
    const i = (b * N * N + g * N + r); cur[i * 3] = r / (N - 1); cur[i * 3 + 1] = g / (N - 1); cur[i * 3 + 2] = b / (N - 1);
  }
  upload();
  pass = new LUTPass({ lut: tex, intensity: location.search.includes('nogrado') ? 0 : 1 });
  new THREE.ImageLoader(manager).loadAsync('tex/grado.png').then(img => {
    // una riga di N pixel d'altezza per tabella: N fette N x N affiancate (r lungo x, g lungo y, b = fetta)
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const ctx = c.getContext('2d', { willReadFrequently: true }); ctx.drawImage(img, 0, 0);
    const px = ctx.getImageData(0, 0, c.width, c.height).data;
    GRADO.chiavi.forEach((k, ti) => {
      const A = new Float32Array(N * N * N * 3);
      for (let b = 0; b < N; b++) for (let g = 0; g < N; g++) for (let r = 0; r < N; r++) {
        const p = ((ti * N + g) * c.width + b * N + r) * 4, i = (b * N * N + g * N + r) * 3;
        A[i] = px[p] / 255; A[i + 1] = px[p + 1] / 255; A[i + 2] = px[p + 2] / 255;
      }
      TABS[k] = A;
    });
  }).catch(e => console.warn('tabelle colore non caricate', e));
  return pass;
}
function upload() {
  for (let i = 0, n = N * N * N; i < n; i++) {
    data[i * 4] = Math.round(cur[i * 3] * 255); data[i * 4 + 1] = Math.round(cur[i * 3 + 1] * 255); data[i * 4 + 2] = Math.round(cur[i * 3 + 2] * 255); data[i * 4 + 3] = 255;
  }
  tex.needsUpdate = true;
}
let lastKey = null, acc = 0;
// chiamata ogni fotogramma con la chiave voluta (zona_fase); k = quanto avanzare verso la nuova tabella
export function stepGrading(key, dt) {
  const T = TABS[key] || TABS[GRADO.riserva]; if (!T) return;
  if (!started) { cur.set(T); upload(); started = true; lastKey = key; return; }
  if (key !== lastKey) { target = T; lastKey = key; }
  if (!target) return;
  acc += dt; if (acc < 1 / 15) return;                      // la fusione si aggiorna 15 volte al secondo: basta e costa poco
  const k = 1 - Math.exp(-acc * 1.6); acc = 0;
  let d = 0;
  for (let i = 0; i < cur.length; i++) { const v = cur[i] + (target[i] - cur[i]) * k; d = Math.max(d, Math.abs(target[i] - v)); cur[i] = v; }
  if (d < 1 / 512) { cur.set(target); target = null; }
  upload();
}
export const gradingKeys = () => GRADO.chiavi;
export function setGradingIntensity(v) { if (pass) pass.intensity = v; }
