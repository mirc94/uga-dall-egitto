# Fuga dall'Egitto - luce cotta: occlusione e ombre morbide precalcolate in Cycles.
# Ingresso (esportati dal gioco stesso, vedi la nota in fondo): bake_statico.glb = gli oggetti fissi costruiti dal codice
# (mura, piloni, palazzo, portoni, pozzo, mattoni...), bake_occlusori.glb = kit, case egiziane, casa della famiglia, terreno.
# Uscita: models/env/statico.glb + statico_ao.webp (oggetti fissi con seconda UV) e models/env/terreno_ao.webp
# (occlusione del terreno vista dall'alto, x -128..143, z -54..54).
# Uso:  python3 luce_cotta.py CARTELLA_DEI_GLB [--samples 64] [--res 4096]
import bpy, sys, os, math, time
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(os.path.dirname(HERE), 'models', 'env')
SRC = next((a for a in sys.argv[1:] if os.path.isdir(a)), '/home/claude')
def arg(n, d): return int(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
SAMPLES, RES = arg('--samples', 64), arg('--res', 4096)
AX0, AZ0, AW, AH = -128, -54, 271, 108

bpy.ops.wm.read_factory_settings(use_empty=True); scn = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, 'bake_statico.glb'))
stat = [o for o in scn.objects if o.type == 'MESH' and o.name.startswith('S|')]
n_obj = len(stat); print('oggetti fissi', n_obj)
bpy.ops.object.select_all(action='DESELECT')
for o in stat: o.select_set(True)
bpy.context.view_layer.objects.active = stat[0]; bpy.ops.object.join()
st = bpy.context.view_layer.objects.active; st.name = 'statico'; st['oggetti'] = n_obj
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
st.data.uv_layers.new(name='lightmap'); st.data.uv_layers.active = st.data.uv_layers['lightmap']
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=.002, area_weight=0, scale_to_bounds=False)
bpy.ops.uv.pack_islands(margin=.001, rotate=True); bpy.ops.object.mode_set(mode='OBJECT')
st.data.uv_layers[0].active_render = True

bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, 'bake_occlusori.glb'))
terr = next(o for o in scn.objects if o.name.startswith('TERRENO') and o.type == 'MESH')
bpy.ops.object.select_all(action='DESELECT'); terr.select_set(True); bpy.context.view_layer.objects.active = terr
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
me = terr.data; uvl = me.uv_layers.new(name='lightmap'); me.uv_layers.active = uvl   # il bake scrive sulla UV attiva
co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
li = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', li)
u = (co[li, 0] - AX0) / AW; v = 1 - ((-co[li, 1]) - AZ0) / AH          # Blender Y = -z del gioco
uvl.data.foreach_set('uv', np.stack([u, v], 1).ravel().astype(np.float32))
for o in scn.objects:                                                     # tutto opaco e senza trasparenze per Cycles
    if o.type == 'MESH':
        for s in o.material_slots:
            if s.material: s.material.blend_method = 'OPAQUE' if hasattr(s.material, 'blend_method') else None

scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = SAMPLES
w = bpy.data.worlds.new('cielo'); scn.world = w; w.use_nodes = True

def bake(obj, w_, h_, dist, name):
    im = bpy.data.images.new(name, w_, h_, float_buffer=True, alpha=False)
    for s in obj.material_slots:
        if not s.material: s.material = bpy.data.materials.new('vuoto')
        m = s.material; m.use_nodes = True; nt = m.node_tree
        n = nt.nodes.new('ShaderNodeTexImage'); n.image = im; uvn = nt.nodes.new('ShaderNodeUVMap'); uvn.uv_map = 'lightmap'
        nt.links.new(uvn.outputs['UV'], n.inputs['Vector']); nt.nodes.active = n
    w.light_settings.distance = dist
    bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True); bpy.context.view_layer.objects.active = obj
    t0 = time.time(); bpy.ops.object.bake(type='AO', margin=4, use_clear=True); print('bake', name, round(time.time() - t0), 's')
    a = np.array(im.pixels[:], dtype=np.float32).reshape(h_, w_, 4)[::-1, :, 0]
    for s in obj.material_slots:
        nt = s.material.node_tree
        for k in [k for k in nt.nodes if (k.type == 'TEX_IMAGE' and k.image == im) or (k.type == 'UVMAP' and k.uv_map == 'lightmap')]: nt.nodes.remove(k)
    return a

def save(a, path, lift=.0):
    u8 = (np.clip(lift + (1 - lift) * a, 0, 1) * 255 + .5).astype(np.uint8)
    u8 = cv2.medianBlur(u8, 3); u8 = cv2.fastNlMeansDenoising(u8, None, 5, 5, 13)
    cv2.imwrite(path, u8, [cv2.IMWRITE_WEBP_QUALITY, 88]); print(os.path.basename(path), os.path.getsize(path) // 1024, 'kB')

# 1. oggetti fissi: atlante quadrato, occlusione entro 1,5 m (angoli, basi dei muri, stipiti)
if '--solo-terreno' not in sys.argv: save(bake(st, RES, RES, 1.5, 'statico_ao'), os.path.join(OUT, 'statico_ao.webp'))
# 2. terreno: mappa vista dall'alto, ombre morbide fino a 3 m attorno a case, muri, tende e oggetti
TW = RES; TH = int(RES * AH / AW) // 4 * 4
save(bake(terr, TW, TH, 3.0, 'terreno_ao'), os.path.join(OUT, 'terreno_ao.webp'), lift=.05)

bpy.ops.object.select_all(action='DESELECT'); st.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, 'statico_raw.glb'), use_selection=True, export_format='GLB', export_image_format='NONE',
                          export_texcoords=True, export_normals=True, export_materials='EXPORT', export_extras=True, export_yup=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'luce_cotta.blend'))
print('fatto')
# Nota: i due GLB d'ingresso si ottengono dal gioco in un browser, con la funzione di esportazione descritta in blender/LEGGIMI_luce_cotta.txt
