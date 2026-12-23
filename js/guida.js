// Guidare lo sguardo: punti di riferimento visibili da lontano, uno per zona, che tirano il giocatore avanti.
//   Ràmses: stendardi sui piloni e sul palazzo (aste di cedro con lunghe fiamme colorate, come nei templi egizi)
//   Gosen: il fumo del forno e le palme alte sopra la casa della famiglia, la casa del sangue sulla porta
//   deserto: la colonna di nuvola e di fuoco (fx.js)       mare: gabbiani che girano sopra la riva
// Tutto sta dentro un gruppo, cosi' non entra tra gli oggetti fissi cotti in Blender (statico.glb).
import * as THREE from 'three';

const TIME = { value: 0 };

// fiamma di stoffa che ondeggia nel vento: l'onda corre dall'asta alla punta e cresce verso la punta
function pennantMat(color) {
  const m = new THREE.MeshStandardMaterial({ color, roughness: .92, side: THREE.DoubleSide });
  m.onBeforeCompile = s => {
    s.uniforms.uT = TIME;
    s.vertexShader = 'uniform float uT;\n' + s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      float u = uv.x, ph = uT * 3.6 + float( gl_InstanceID ) * 1.7;
      transformed.z += ( sin( u * 5.5 - ph ) * .45 + sin( u * 12. - ph * 1.9 ) * .09 ) * u;
      transformed.y -= u * u * .35 + sin( u * 4. - ph * .7 ) * .1 * u;`);
  };
  m.customProgramCacheKey = () => 'pennant';
  return m;
}
function pennantGeo(len = 5.5, w = .8) {
  const g = new THREE.PlaneGeometry(len, w, 24, 2); g.translate(len / 2, -w / 2, 0);
  const p = g.attributes.position, uv = g.attributes.uv;
  for (let i = 0; i < p.count; i++) { const u = p.getX(i) / len; p.setY(i, -w / 2 + (p.getY(i) + w / 2) * (1 - .82 * u) + w / 2 * .82 * u * .5); uv.setX(i, u); }
  g.computeVertexNormals(); return g;
}

function puffTex() {
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
  for (let i = 0; i < 26; i++) {
    const a = Math.random() * 6.28, d = Math.random() * 30, x = 64 + Math.cos(a) * d, y = 64 + Math.sin(a) * d, r = 16 + Math.random() * 24;
    const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, 'rgba(255,255,255,.3)'); gr.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

export function createGuida(scene, { heightAt, woodMat }) {
  const root = new THREE.Group(); root.name = 'guida'; scene.add(root);

  /* ---- Ràmses: aste con stendardi davanti ai due piloni (x -79 e -67, fronte a z 46,4) e sul portico del palazzo ---- */
  const COLS = ['#b5372b', '#ece4cf', '#2f5f8f', '#c99a3a'];
  const poles = [];
  for (const px of [-79, -67]) for (const dx of [-1.25, 1.25]) poles.push([px + dx, 45.7, 21, 0]);
  for (const px of [-66.5, -53.5]) poles.push([px, -15.2, 12.5, 7.8]);   // sul tetto del portico (enigma 3)
  const poleG = new THREE.CylinderGeometry(.11, .19, 1, 8); poleG.translate(0, .5, 0);
  const pm = new THREE.InstancedMesh(poleG, woodMat, poles.length), M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P = new THREE.Vector3();
  const byCol = COLS.map(() => []);
  poles.forEach(([x, z, h, y0], i) => {
    const y = y0 || heightAt(x, z); M.compose(P.set(x, y, z), Q.identity(), S.set(1, h, 1)); pm.setMatrixAt(i, M);
    byCol[i % COLS.length].push([x, y + h - .25, z]);
  });
  pm.castShadow = true; root.add(pm);
  const pg = pennantGeo();
  byCol.forEach((list, c) => {
    if (!list.length) return;
    const fm = new THREE.InstancedMesh(pg, pennantMat(COLS[c]), list.length);
    list.forEach(([x, y, z], i) => { Q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -2.6 + i * .15); M.compose(P.set(x, y, z), Q, S.set(1, 1, 1)); fm.setMatrixAt(i, M); });
    fm.castShadow = true; fm.frustumCulled = false; root.add(fm);
  });

  /* ---- Gosen: il fumo del forno sopra la casa della famiglia (pani senza lievito, Esodo 12:39) ---- */
  const SMOKE = { x: 16.3, y: 3.2, z: -1.8 }, NP = 30, smoke = [];
  const stex = puffTex();
  for (let i = 0; i < NP; i++) {
    const m = new THREE.SpriteMaterial({ map: stex, color: '#f1ece2', transparent: true, depthWrite: false, opacity: 0, fog: true });
    const sp = new THREE.Sprite(m); sp.userData.ph = i / NP; sp.renderOrder = 2; root.add(sp); smoke.push(sp);
  }

  /* ---- mare: gabbiani che girano sopra la riva ---- */
  const bg = new THREE.BufferGeometry();
  bg.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, .25, -.55, .05, -.05, 0, 0, -.2, 0, 0, .25, 0, 0, -.2, .55, .05, -.05, 0, 0, .3, 0, 0, -.35, 0, .02, -.1], 3));
  bg.computeVertexNormals();
  const birdMat = new THREE.MeshBasicMaterial({ color: '#ece9e1', side: THREE.DoubleSide });   // senza luce: controsole restano chiari
  birdMat.onBeforeCompile = s => {
    s.uniforms.uT = TIME;
    s.vertexShader = 'uniform float uT;\n' + s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      transformed.y += abs( position.x ) * sin( uT * 7. + float( gl_InstanceID ) * 2.3 ) * .9;`);
  };
  birdMat.customProgramCacheKey = () => 'gabbiano';
  const NB = 11, birds = new THREE.InstancedMesh(bg, birdMat, NB); birds.frustumCulled = false; root.add(birds);
  const BR = Array.from({ length: NB }, (_, i) => ({ cx: 132 + (i % 4) * 4, cz: -14 + (i * 7.3) % 28, r: 5 + (i * 3.1) % 7, h: 7 + (i * 1.7) % 6, w: (.22 + (i % 3) * .05) * (i % 2 ? 1 : -1), p: i * 1.3, s: 1.3 + (i % 3) * .25 }));

  return {
    root,
    update(t, { night = 0, wind = new THREE.Vector2(1, .3) } = {}) {
      TIME.value = t;
      // fumo: sbuffi che salgono, si allargano e piegano col vento; di notte quasi spento
      for (const sp of smoke) {
        const u = (sp.userData.ph + t * .035) % 1, h = u * 18;
        sp.position.set(SMOKE.x + wind.x * u * u * 9 + Math.sin(t * .6 + sp.userData.ph * 9) * .4 * u, SMOKE.y + h, SMOKE.z + wind.y * u * u * 9);
        const sc = 1.8 + u * 9; sp.scale.set(sc, sc, 1);
        sp.material.opacity = Math.min(1, u * 6) * (1 - u) * .62 * (1 - .75 * night);
        sp.material.rotation = sp.userData.ph * 6 + u;
      }
      // gabbiani
      BR.forEach((b, i) => {
        const a = b.p + t * b.w, x = b.cx + Math.cos(a) * b.r, z = b.cz + Math.sin(a) * b.r, y = b.h + Math.sin(t * .5 + i) * .8;
        Q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -a + (b.w > 0 ? Math.PI : 0)); M.compose(P.set(x, y, z), Q, S.setScalar(b.s)); birds.setMatrixAt(i, M);
      });
      birds.instanceMatrix.needsUpdate = true; birds.visible = night < .7;
    },
  };
}
