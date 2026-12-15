// Riassunto di un GLB (grezzo o compresso) per blender/esporta.py:
//   node verifica_glb.mjs file.glb  ->  JSON su stdout
// nodi, triangoli per mesh, clip e durate, scheletri, texture, estensioni, ingombro in metri delle mesh senza scheletro.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { getBounds } from '@gltf-transform/functions';
import { MeshoptDecoder } from 'meshoptimizer';
import { statSync } from 'node:fs';

const file = process.argv[2];
await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const doc = await io.read(file), root = doc.getRoot();
const out = { file, kB: Math.round(statSync(file).size / 1024), mesh: {}, clip: {}, scheletri: root.listSkins().length,
  texture: root.listTextures().map(t => ({ nome: t.getName(), tipo: t.getMimeType(), kB: Math.round((t.getImage()?.byteLength ?? 0) / 1024), px: t.getSize() })),
  estensioni: root.listExtensionsUsed().map(e => e.extensionName), ingombro: {} };
for (const n of root.listNodes()) {
  const m = n.getMesh(); if (!m) continue;
  let tri = 0;
  for (const p of m.listPrimitives()) { const ix = p.getIndices(); tri += (ix ? ix.getCount() : p.getAttribute('POSITION').getCount()) / 3; }
  out.mesh[n.getName()] = Math.round(tri);
  if (!n.getSkin()) { const b = getBounds(n); out.ingombro[n.getName()] = [b.min.map(v => +v.toFixed(3)), b.max.map(v => +v.toFixed(3))]; }
}
for (const a of root.listAnimations()) {
  let d = 0; for (const s of a.listSamplers()) { const i = s.getInput(); if (i) d = Math.max(d, i.getMax([])[0]); }
  out.clip[a.getName()] = +d.toFixed(3);
}
console.log(JSON.stringify(out));
