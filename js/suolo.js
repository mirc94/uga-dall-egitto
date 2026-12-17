// Segni sul terreno: impronte, zoccoli, macchie di fango, ombre sotto gli oggetti, solchi dei carri.
// Le posizioni vengono da blender/terreno.py (Geometry Nodes); le texture sono disegnate dallo stesso script.
// Sono "decal" che moltiplicano il colore del suolo: scuriscono dove la sabbia e' compressa, non hanno luce propria,
// e svaniscono con la distanza.
import * as THREE from 'three';

const VS = `
  attribute vec4 aCell; varying vec2 vUv; varying float vK, vD;
  void main(){
    #ifdef USE_INSTANCING
      vec2 u = uv; if ( aCell.z < 0. ) u.x = 1. - u.x;
      vUv = aCell.xy + u * vec2( .25, .5 ); vK = aCell.w;
      vec4 wp = modelMatrix * instanceMatrix * vec4( position, 1. );
    #else
      vUv = uv; vK = 1.; vec4 wp = modelMatrix * vec4( position, 1. );
    #endif
    vD = distance( wp.xyz, cameraPosition ); gl_Position = projectionMatrix * viewMatrix * wp;
  }`;
const FS = `
  uniform sampler2D map; uniform vec2 uFade; varying vec2 vUv; varying float vK, vD;
  void main(){
    vec4 t = texture2D( map, vUv ); float a = t.a * vK * ( 1. - smoothstep( uFade.x, uFade.y, vD ) );
    gl_FragColor = vec4( mix( vec3( 1. ), t.rgb, a ), 1. );
  }`;
function mat(tex, fade) {
  return new THREE.ShaderMaterial({
    uniforms: { map: { value: tex }, uFade: { value: new THREE.Vector2(...fade) } }, vertexShader: VS, fragmentShader: FS,
    blending: THREE.MultiplyBlending, transparent: true, depthWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -6, fog: false,
  });
}
// celle dell'atlante tex/decal_suolo.webp (4 x 2)
const CELL = { piede: 0, sandalo: 1, zoccoli: 2, fango: [3, 4, 5], ombra: 6 };
const cellUv = i => [(i % 4) / 4, 1 - (Math.floor(i / 4) + 1) / 2];

export function createSuolo(scene, TERR, heightAt, extra = []) {
  if (!TERR) return null;
  const L = new THREE.TextureLoader();
  const atlas = L.load('tex/decal_suolo.webp'); atlas.colorSpace = THREE.NoColorSpace; atlas.anisotropy = 4;
  const rnd = (() => { let s = 1234567; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
  const list = [];   // x, z, yaw, w, l, cella, flip, k
  const P = TERR.piante, each = (a, f) => { if (a) for (let i = 0; i < a.length; i += 4) f(a[i], a[i + 1], a[i + 2], a[i + 3]); };
  each(P.impronte_pista, (x, z, yaw, s) => list.push([x, z, yaw, .34 * Math.abs(s), .34 * Math.abs(s), rnd() < .3 ? CELL.sandalo : CELL.piede, Math.sign(s), .55 + rnd() * .35]));
  each(P.impronte, (x, z, yaw, s) => list.push([x, z, yaw, .33 * s, .33 * s, rnd() < .3 ? CELL.sandalo : CELL.piede, rnd() < .5 ? 1 : -1, .35 + rnd() * .35]));
  each(P.zoccoli, (x, z, yaw, s) => list.push([x, z, yaw, .22 * s, .22 * s, CELL.zoccoli, 1, .45 + rnd() * .35]));
  each(P.fango, (x, z, yaw, s) => list.push([x, z, yaw, .9 * s, .9 * s, CELL.fango[(rnd() * 3) | 0], 1, .8]));
  for (const [x, z, r, k] of extra) list.push([x, z, rnd() * 6.3, r * 2, r * 2, CELL.ombra, 1, k]);

  // quadrato orizzontale: +z (v = 0) e' la punta del piede
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute([-.5, 0, -.5, .5, 0, -.5, .5, 0, .5, -.5, 0, .5], 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute([0, 1, 1, 1, 1, 0, 0, 0], 2)); g.setIndex([0, 2, 1, 0, 3, 2]);
  const cell = new Float32Array(list.length * 4);
  const im = new THREE.InstancedMesh(g, mat(atlas, [22, 40]), list.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), n = new THREE.Vector3(), Y = new THREE.Vector3(0, 1, 0), p = new THREE.Vector3(), sc = new THREE.Vector3();
  list.forEach(([x, z, yaw, w, l, c, flip, k], i) => {
    const e = .25, hx = heightAt(x + e, z) - heightAt(x - e, z), hz = heightAt(x, z + e) - heightAt(x, z - e);
    n.set(-hx, 2 * e, -hz).normalize(); q.setFromUnitVectors(Y, n).multiply(q2.setFromAxisAngle(Y, yaw));
    m.compose(p.set(x, heightAt(x, z) + .015, z), q, sc.set(w, 1, l)); im.setMatrixAt(i, m);
    const [u0, v0] = cellUv(c); cell.set([u0, v0, flip, k], i * 4);
  });
  g.setAttribute('aCell', new THREE.InstancedBufferAttribute(cell, 4));
  im.frustumCulled = false; im.renderOrder = -1; im.name = 'segni_suolo'; scene.add(im);

  // solchi dei carri: strisce larghe 1,7 m che seguono il terreno, la texture si ripete ogni 3,4 m
  const rt = L.load('tex/solchi.webp'); rt.colorSpace = THREE.NoColorSpace; rt.wrapT = THREE.RepeatWrapping; rt.anisotropy = 8;
  const pos = [], uv = [], idx = [];
  for (const flat of TERR.solchi || []) {
    const pts = []; for (let i = 0; i < flat.length; i += 2) pts.push([flat[i], flat[i + 1]]);
    let acc = 0; const base = pos.length / 3;
    pts.forEach(([x, z], i) => {
      const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)];
      let tx = b[0] - a[0], tz = b[1] - a[1]; const tl = Math.hypot(tx, tz) || 1; tx /= tl; tz /= tl;
      if (i) acc += Math.hypot(x - pts[i - 1][0], z - pts[i - 1][1]);
      for (const s of [-1, 1]) { const px = x - tz * s * .85, pz = z + tx * s * .85; pos.push(px, heightAt(px, pz) + .02, pz); uv.push(s < 0 ? 0 : 1, acc / 3.4); }
      if (i) { const o = base + (i - 1) * 2; idx.push(o, o + 2, o + 1, o + 1, o + 2, o + 3); }
    });
  }
  const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); rg.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); rg.setIndex(idx);
  const ruts = new THREE.Mesh(rg, mat(rt, [35, 70])); ruts.frustumCulled = false; ruts.renderOrder = -1; ruts.name = 'solchi'; scene.add(ruts);
  return { decals: im, ruts, count: list.length };
}
