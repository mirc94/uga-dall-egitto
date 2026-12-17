// Luce coerente fra ambienti e personaggi (dati di blender/luce_ambiente.py).
//
// Sonde: una griglia di «ambient cube» (sei colori, uno per direzione) cotta in Cycles con cinque luci separate.
// Il gioco le mescola con le intensita' del momento e le passa ai personaggi e alla folla al posto della semisfera
// cielo-terra e della luce diffusa del cielo generico: caldo vicino alla lucerna e ai fuochi, piu' scuro sotto i
// portici e dentro casa, la luce rimbalzata dalla sabbia da sotto.
// Ambiente: per ogni zona una panoramica di quello che sta intorno (cielo trasparente), con tre passate (sole, luna,
// cielo); il gioco la compone con la luce del momento sotto il suo cielo vero e la usa per i riflessi.
import * as THREE from 'three';
import { LUCE_AMBIENTE as LA } from './luce_ambiente.js';

const KSKY = 5.2;            // il cielo del gioco: semisfera + luce diffusa della mappa d'ambiente (taratura a occhio)
const AMB_GAIN = 1.45;       // schiarita delle ombre sui personaggi (come un pannello riflettente): si devono leggere anche in ombra
const PANO_K = 1.8;          // le panoramiche nella mappa d'ambiente (taratura sulla luminosita' del cielo di prima)
const SETS = LA.luci, NS = SETS.length;
// luce di contorno della luna sui personaggi, di notte: si leggono le sagome senza schiarire la scena
export const RIM = { color: { value: new THREE.Color(0, 0, 0) }, dir: { value: new THREE.Vector3(0, 1, 0) } };
export function setRim(moonDir, night, k = 1) {
  RIM.dir.value.copy(moonDir).normalize();
  RIM.color.value.setRGB(.5, .66, 1.0).multiplyScalar(.55 * THREE.MathUtils.clamp(night, 0, 1) * k);
}
const RIM_GLSL = `
  uniform vec3 uRimC; uniform vec3 uRimD;
  vec3 rimLight(vec3 n, vec3 vpos, vec3 albedo) {
    float fr = pow(1.0 - clamp(dot(n, normalize(vpos)), 0.0, 1.0), 3.0);
    vec3 ld = normalize((viewMatrix * vec4(uRimD, 0.0)).xyz);
    float side = clamp(dot(n, ld) * .6 + .55, 0.0, 1.0);   // piu' forte dal lato della luna, ma presente tutto intorno
    return uRimC * fr * side * (.45 + .55 * albedo);
  }`;
const grids = LA.griglie.map(g => ({ ...g, data: SETS.map(() => new Float32Array(g.nx * g.nz * 18)) }));
let ready = false;

function decode(img) {
  const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
  const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0); return g.getImageData(0, 0, c.width, c.height);
}
export function loadLuce(manager) {
  const il = new THREE.ImageLoader(manager);
  const pS = il.loadAsync('models/env/sonde.webp').then(img => {
    const d = decode(img), W = d.width, rowsPer = grids.reduce((s, g) => s + g.nz, 0);
    SETS.forEach((nm, si) => {
      let r0 = si * rowsPer; const mx = LA.massimi[nm];
      for (const g of grids) {
        const A = g.data[si];
        for (let j = 0; j < g.nz; j++) for (let i = 0; i < g.nx * 6; i++) {
          const p = ((r0 + j) * W + i) * 4, o = (j * g.nx * 6 + i) * 3;
          for (let c = 0; c < 3; c++) { const v = d.data[p + c] / 255; A[o + c] = v * v * mx; }
        }
        r0 += g.nz;
      }
    });
    ready = true;
  });
  const pZ = Promise.all(Object.keys(LA.zone).map(z => il.loadAsync(`models/env/ambiente_${z}.webp`).then(img => {
    const d = decode(img), W = d.width, H = d.height / 3, Z = LA.zone[z];
    const pass = k => { const a = new Float32Array(W * H * 4), s = k === 1 ? Z.max / Z.luna : Z.max;
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
        const p = ((k * H + y) * W + x) * 4, o = ((H - 1 - y) * W + x) * 4;   // righe dal basso, come vuole la DataTexture
        for (let c = 0; c < 3; c++) { const v = d.data[p + c] / 255; a[o + c] = v * v * s; }
        a[o + 3] = d.data[p + 3] / 255;
      }
      return a; };
    PANO[z] = { W, H, sun: pass(0), moon: pass(1), sky: pass(2) };
  }))).catch(e => console.warn('immagini d\'ambiente non caricate', e));
  return Promise.all([pS, pZ]);
}
const PANO = {};

// pesi delle cinque luci (colori), aggiornati ogni fotogramma dalla luce della scena
const W = SETS.map(() => new THREE.Color(0, 0, 0));
export function setLuce({ sunColor, sunI, night, skyColor, hemiI, lampColor, lampI }) {
  const n = THREE.MathUtils.clamp(night, 0, 1);
  W[0].copy(skyColor).multiplyScalar(hemiI * KSKY / Math.PI);         // cielo: con il cielo aperto la faccia in alto vale pi
  W[1].copy(sunColor).multiplyScalar(sunI * (1 - n));                  // rimbalzi del sole
  W[2].copy(sunColor).multiplyScalar(sunI * n);                        // rimbalzi della luna
  W[3].copy(lampColor).multiplyScalar(lampI);                          // lucerna
  W[4].setRGB(n, n, n);                                                // fuochi della notte (gia' con le loro intensita')
}

const tmp = new Float32Array(18);
function sampleGrid(g, x, z, out) {
  const fx = THREE.MathUtils.clamp((x - g.x0) / g.step, 0, g.nx - 1.001), fz = THREE.MathUtils.clamp((z - g.z0) / g.step, 0, g.nz - 1.001);
  const i = fx | 0, j = fz | 0, u = fx - i, v = fz - j;
  const w = [(1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v], at = [(j * g.nx + i), (j * g.nx + i + 1), ((j + 1) * g.nx + i), ((j + 1) * g.nx + i + 1)];
  out.fill(0);
  for (let s = 0; s < NS; s++) {
    const A = g.data[s], c = W[s]; if (c.r + c.g + c.b < 1e-5) continue;
    for (let q = 0; q < 4; q++) { const b = at[q] * 18, wq = w[q];
      for (let f = 0; f < 6; f++) { const o = b + f * 3, t = f * 3;
        out[t] += A[o] * wq * c.r; out[t + 1] += A[o + 1] * wq * c.g; out[t + 2] += A[o + 2] * wq * c.b; } }
  }
}
// luce d'ambiente in (x, z): sei colori (+x -x +y -y +z -z)
export function sampleLuce(x, z, out) {
  if (!ready) return false;
  // griglie fini (casa, palazzo) dove ci sono, altrimenti quella ogni 4 m
  let g = grids[0];
  for (let k = 1; k < grids.length; k++) { const q = grids[k]; if (x >= q.x0 && x <= q.x0 + (q.nx - 1) * q.step && z >= q.z0 && z <= q.z0 + (q.nz - 1) * q.step) { g = q; break; } }
  sampleGrid(g, x, z, out);
  for (let k = 0; k < 18; k++) out[k] *= AMB_GAIN;
  return true;
}
export const luceReady = () => ready;

// shader: la luce d'ambiente dei personaggi viene dalle sonde (uniforme, per i personaggi) o da attributi (folla)
const AMB_GLSL = `
  vec3 ambCube(vec3 nw, vec3 px, vec3 nx, vec3 py, vec3 ny, vec3 pz, vec3 nz) {
    vec3 n2 = nw * nw;
    return n2.x * (nw.x > 0.0 ? px : nx) + n2.y * (nw.y > 0.0 ? py : ny) + n2.z * (nw.z > 0.0 ? pz : nz);
  }\n`;
export function probeMaterial(mat, uAmb) {
  const prev = mat.onBeforeCompile;
  mat.onBeforeCompile = (sh, r) => {
    if (prev) prev(sh, r);
    sh.uniforms.uAmb = uAmb; sh.uniforms.uAmbOn = uAmb.on; sh.uniforms.uRimC = RIM.color; sh.uniforms.uRimD = RIM.dir;
    sh.fragmentShader = 'uniform vec3 uAmb[6]; uniform float uAmbOn;\n' + AMB_GLSL + RIM_GLSL + '\n' + sh.fragmentShader
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += rimLight(normal, vViewPosition, diffuseColor.rgb);')
      .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
      {
        vec3 nw = inverseTransformDirection(normal, viewMatrix);
        vec3 amb = ambCube(nw, uAmb[0], uAmb[1], uAmb[2], uAmb[3], uAmb[4], uAmb[5]);
        irradiance = mix(irradiance, vec3(0.0), uAmbOn);
        iblIrradiance = mix(iblIrradiance, amb, uAmbOn);
      }`);
  };
  mat.customProgramCacheKey = () => 'sonde';
  return mat;
}
export function makeAmbUniform() {
  const u = { value: Array.from({ length: 6 }, () => new THREE.Vector3()) }; u.on = { value: 0 }; return u;
}
export function fillAmbUniform(u, x, z) {
  if (!sampleLuce(x, z, tmp)) { u.on.value = 0; return; }
  for (let f = 0; f < 6; f++) u.value[f].set(tmp[f * 3], tmp[f * 3 + 1], tmp[f * 3 + 2]);
  u.on.value = 1;
}
// folla: tre colori per istanza (sopra, sotto, lati)
export function sampleLuce3(x, z, out9) {
  if (!sampleLuce(x, z, tmp)) return false;
  for (let c = 0; c < 3; c++) {
    out9[c] = tmp[6 + c]; out9[3 + c] = tmp[9 + c];
    out9[6 + c] = (tmp[c] + tmp[3 + c] + tmp[12 + c] + tmp[15 + c]) / 4;
  }
  return true;
}
export const AMB3_VERTEX = 'attribute vec3 aAmbU; attribute vec3 aAmbD; attribute vec3 aAmbS; varying vec3 vAmbU; varying vec3 vAmbD; varying vec3 vAmbS;';
export const AMB3_FRAGMENT_HEAD = 'varying vec3 vAmbU; varying vec3 vAmbD; varying vec3 vAmbS;\n' + AMB_GLSL + RIM_GLSL + '\n';
export const RIM_FRAGMENT = 'totalEmissiveRadiance += rimLight(normal, vViewPosition, diffuseColor.rgb);';
export const AMB3_FRAGMENT = `
      {
        vec3 nw = inverseTransformDirection(normal, viewMatrix);
        if (dot(vAmbU + vAmbD + vAmbS, vec3(1.0)) > 0.0) {
          irradiance = vec3(0.0);
          iblIrradiance = ambCube(nw, vAmbS, vAmbS, vAmbU, vAmbD, vAmbS, vAmbS);
        }
      }`;

// immagine d'ambiente della zona, composta con la luce del momento: una sfera dentro il cielo della scena d'ambiente
let sphere = null, curZone = null;
export function zoneEnv(envScene) {
  const W0 = 256, H0 = 128, data = new Float32Array(W0 * H0 * 4);
  const tex = new THREE.DataTexture(data, W0, H0, THREE.RGBAFormat, THREE.FloatType);
  tex.colorSpace = THREE.LinearSRGBColorSpace; tex.minFilter = THREE.LinearFilter; tex.magFilter = THREE.LinearFilter; tex.needsUpdate = true;
  const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, premultipliedAlpha: true, side: THREE.DoubleSide, depthWrite: false, fog: false, toneMapped: false });
  sphere = new THREE.Mesh(new THREE.SphereGeometry(40, 64, 32), mat); sphere.scale.z = -1;   // stessa convenzione della panoramica equirettangolare
  sphere.visible = false; envScene.add(sphere);
  // compone e dice se e' cambiato abbastanza da rifare la mappa d'ambiente
  let last = '';
  return function compose(zone, { sunColor, sunI, night, skyColor, hemiI, dim = 1 }) {
    const P = PANO[zone]; if (!P) { sphere.visible = false; return false; }
    const key = [zone, sunI.toFixed(2), hemiI.toFixed(2), night.toFixed(2), dim.toFixed(2), sunColor.getHexString(), skyColor.getHexString()].join('|');
    if (key === last) return false; last = key;
    const n = THREE.MathUtils.clamp(night, 0, 1);
    dim *= PANO_K;
    const sr = sunColor.r * sunI * (1 - n) * dim, sg = sunColor.g * sunI * (1 - n) * dim, sb = sunColor.b * sunI * (1 - n) * dim;
    const mr = sunColor.r * sunI * n * dim, mg = sunColor.g * sunI * n * dim, mb = sunColor.b * sunI * n * dim;
    const kk = hemiI * KSKY / Math.PI * dim, kr = skyColor.r * kk, kg = skyColor.g * kk, kb = skyColor.b * kk;
    for (let i = 0; i < W0 * H0; i++) {
      const o = i * 4;
      data[o] = P.sun[o] * sr + P.moon[o] * mr + P.sky[o] * kr;
      data[o + 1] = P.sun[o + 1] * sg + P.moon[o + 1] * mg + P.sky[o + 1] * kg;
      data[o + 2] = P.sun[o + 2] * sb + P.moon[o + 2] * mb + P.sky[o + 2] * kb;
      data[o + 3] = Math.max(P.sun[o + 3], P.sky[o + 3]);
    }
    tex.needsUpdate = true; sphere.visible = true; curZone = zone;
    return true;
  };
}
