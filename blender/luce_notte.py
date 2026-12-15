# Fuga dall'Egitto - luce cotta della notte di Pasqua (Esodo 12:8, 22): lampade dietro finestre e porte,
# la lucerna della casa della famiglia (porta aperta), il forno e le braci dei fuochi su cui si e' arrostito l'agnello.
# Ingresso: bake_statico.glb e bake_occlusori.glb esportati dal gioco (vedi LEGGIMI_luce_cotta.txt).
# Uscita: models/env/terreno_notte.webp (luce calda sul terreno vista dall'alto) e js/notte.js (posizione dei fuochi, scala).
# Uso:  python3 luce_notte.py CARTELLA_DEI_GLB [--samples 96] [--res 4096]
import bpy, sys, os, math, time, json
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); OUT = os.path.join(REPO, 'models', 'env')
SRC = next((a for a in sys.argv[1:] if os.path.isdir(a)), '/home/claude')
def arg(n, d): return int(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
SAMPLES, RES = arg('--samples', 96), arg('--res', 4096)
AX0, AZ0, AW, AH = -128, -54, 271, 108

# braci davanti alle case di Gosen (casa A e B: accanto alla porta, verso il centro del villaggio; la casa C ha il forno)
HOUSES = [(-20, -14, 'A'), (-4, 16, 'A'), (10, -16, 'B'), (29, -14, 'A'), (31, 14, 'B')]
DOOR_X = {'A': 0.0, 'B': 1.2}; OY = 2.4
FIRES = []
for cx, cz, v in HOUSES:
    lx, ly = DOOR_X[v] + 1.9, -OY - 2.0
    FIRES.append((round(cx + lx, 2), round(cz - ly, 2)) if cz < 0 else (round(cx - lx, 2), round(cz + ly, 2)))
LAMP = (18.1, .55, -1.15)                     # lucerna sulla tavola della casa della famiglia (coordinate del gioco)
def g2b(x, y, z): return (x, -z, y)

bpy.ops.wm.read_factory_settings(use_empty=True); scn = bpy.context.scene
for f in ('bake_statico.glb', 'bake_occlusori.glb'): bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, f))
terr = next(o for o in scn.objects if o.name.startswith('TERRENO') and o.type == 'MESH')
for o in scn.objects:
    if o.name.startswith('porta'): o.hide_render = True          # di notte la porta della famiglia e' aperta
bpy.ops.object.select_all(action='DESELECT'); terr.select_set(True); bpy.context.view_layer.objects.active = terr
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
me = terr.data; uvl = me.uv_layers.new(name='lightmap'); me.uv_layers.active = uvl
co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
li = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', li)
uvl.data.foreach_set('uv', np.stack([(co[li, 0] - AX0) / AW, 1 - ((-co[li, 1]) - AZ0) / AH], 1).ravel().astype(np.float32))

# materiali: finestre e fessure luminose, braci del forno; il resto opaco con il suo colore (per i rimbalzi caldi)
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = m.node_tree.nodes.get('Principled BSDF')
    if not b: continue
    if m.name.startswith('finestra_luce'): b.inputs['Emission Color'].default_value = (1, .62, .3, 1); b.inputs['Emission Strength'].default_value = 9
    elif m.name.startswith('fuoco'): b.inputs['Emission Color'].default_value = (1, .42, .12, 1); b.inputs['Emission Strength'].default_value = 14
    else: b.inputs['Emission Strength'].default_value = 0
def point(name, p, W, col, r=.08):
    l = bpy.data.lights.new(name, 'POINT'); l.energy = W; l.color = col; l.shadow_soft_size = r
    o = bpy.data.objects.new(name, l); o.location = p; scn.collection.objects.link(o)
point('lucerna', g2b(*LAMP), 300, (1, .69, .38), .03)
for i, (x, z) in enumerate(FIRES): point(f'brace_{i}', g2b(x, .35, z), 120, (1, .5, .2), .3)

scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = SAMPLES; scn.cycles.max_bounces = 4
w = bpy.data.worlds.new('notte'); scn.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0
TW, TH = RES, int(RES * AH / AW) // 4 * 4
im = bpy.data.images.new('terreno_notte', TW, TH, float_buffer=True, alpha=False)
for s in terr.material_slots:
    nt = s.material.node_tree; n = nt.nodes.new('ShaderNodeTexImage'); n.image = im; nt.nodes.active = n
bpy.ops.object.select_all(action='DESELECT'); terr.select_set(True); bpy.context.view_layer.objects.active = terr
scn.render.bake.use_pass_direct = True; scn.render.bake.use_pass_indirect = True; scn.render.bake.use_pass_color = False
t0 = time.time(); bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=4, use_clear=True); print('bake notte', round(time.time() - t0), 's')
a = np.array(im.pixels[:], dtype=np.float32).reshape(TH, TW, 4)[::-1, :, :3]
MAX = float(np.percentile(a.max(2), 99.95)) * 1.1
u8 = (np.sqrt(np.clip(a / MAX, 0, 1)) * 255 + .5).astype(np.uint8)[..., ::-1]
u8 = cv2.medianBlur(u8, 3); u8 = cv2.fastNlMeansDenoisingColored(u8, None, 4, 4, 5, 13)
cv2.imwrite(os.path.join(OUT, 'terreno_notte.webp'), u8, [cv2.IMWRITE_WEBP_QUALITY, 88])
print('terreno_notte.webp', os.path.getsize(os.path.join(OUT, 'terreno_notte.webp')) // 1024, 'kB  MAX', round(MAX, 3))
with open(os.path.join(REPO, 'js', 'notte.js'), 'w') as f:
    f.write('// generato da blender/luce_notte.py: fuochi della notte di Pasqua a Gosen e scala della luce cotta notturna\n'
            f'export const NOTTE = {json.dumps({"max": round(MAX * math.pi, 4), "fuochi": FIRES})};\n')
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'luce_notte.blend'))
print('fatto', FIRES)
