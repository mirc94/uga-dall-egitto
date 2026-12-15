# Fuga dall'Egitto - pulizia dei personaggi: maglia nuova e ordinata (quadrilateri, QuadriFlow), UV pulite,
# colore e rilievo trasferiti dal modello originale con un bake di Cycles, e tre livelli di dettaglio.
# Uso:  python3 personaggi_pulizia.py ORIGINALE.glb USCITA.glb [--quads 8000] [--tex 2048]
# Il file d'uscita ha tre oggetti: lod0 (da vicino), lod1 (media distanza), lod2 (lontano), stesso materiale.
import bpy, bmesh, sys, os, math, time
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
SRC, DST = [a for a in argv if a.endswith('.glb')][:2]
def arg(n, d): return int(argv[argv.index(n) + 1]) if n in argv else d
QUADS, TEX = arg('--quads', 8000), arg('--tex', 2048)
LODS = [1.0, .32, .1]                             # frazione dei triangoli del lod0

bpy.ops.wm.read_factory_settings(use_empty=True); scn = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
meshes = [o for o in scn.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1: bpy.ops.object.join()
hi = bpy.context.view_layer.objects.active; hi.name = 'originale'
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM'); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
H = hi.dimensions.z
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
t_in = tris(hi)

# 1. pulizia dell'originale: vertici doppi, pezzi staccati minuscoli, normali coerenti
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=H * 2e-4); bpy.ops.mesh.delete_loose()
bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode='OBJECT')

# 2. maglia nuova: rete chiusa con il voxel remesh, poi quadrilateri ordinati con QuadriFlow
lo = hi.copy(); lo.data = hi.data.copy(); lo.name = 'lod0'; scn.collection.objects.link(lo)
for m in list(lo.data.materials): pass
bpy.ops.object.select_all(action='DESELECT'); lo.select_set(True); bpy.context.view_layer.objects.active = lo
lo.data.remesh_voxel_size = H / 230; lo.data.use_remesh_preserve_volume = True
bpy.ops.object.voxel_remesh()
# QuadriFlow vuole una rete chiusa: si tolgono bordi e lembi non chiusi rimasti dal voxel e si orientano le normali
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.remove_doubles(threshold=H * 1e-4)
for _ in range(3):
    bpy.ops.mesh.select_all(action='DESELECT'); bpy.ops.mesh.select_non_manifold(extend=False, use_wire=True, use_boundary=True, use_multi_face=True, use_non_contiguous=True, use_verts=True)
    bpy.ops.mesh.delete(type='VERT')
    bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.fill_holes(sides=0)
bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.delete_loose(); bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode='OBJECT')
t0 = time.time()
try:
    n0 = len(lo.data.polygons)
    r = bpy.ops.object.quadriflow_remesh(target_faces=QUADS, use_mesh_symmetry=False, use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=False, seed=3)
    print('quadriflow', r, n0, '->', len(lo.data.polygons))
    if len(lo.data.polygons) > QUADS * 3: raise RuntimeError('QuadriFlow non ha ridotto la maglia')
    method = 'QuadriFlow'
except Exception as e:
    print('QuadriFlow non riuscito:', e); method = 'voxel + decimazione'
    d = lo.modifiers.new('dec', 'DECIMATE'); d.ratio = QUADS * 2 / max(1, tris(lo)); bpy.ops.object.modifier_apply(modifier='dec')
print(method, round(time.time() - t0), 's', tris(lo), 'triangoli')
for p in lo.data.polygons: p.use_smooth = True
lo.data.materials.clear()

# 3. UV nuove
for uv in list(lo.data.uv_layers): lo.data.uv_layers.remove(uv)
lo.data.uv_layers.new(name='UVMap')
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=.004, area_weight=0, scale_to_bounds=False)
bpy.ops.uv.pack_islands(margin=.003, rotate=True); bpy.ops.object.mode_set(mode='OBJECT')

# 4. bake dall'originale: colore, rilievo (normali in spazio tangente) e ruvidita'
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = 4
mat = bpy.data.materials.new('personaggio'); mat.use_nodes = True; lo.data.materials.append(mat)
nt = mat.node_tree; bsdf = nt.nodes['Principled BSDF']
def bake(kind, size, colorspace, **kw):
    im = bpy.data.images.new(kind, size, size, alpha=False); im.colorspace_settings.name = colorspace
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = im; nt.nodes.active = n
    bpy.ops.object.select_all(action='DESELECT'); hi.select_set(True); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=H * .02, max_ray_distance=H * .06, margin=8, use_clear=True, **kw)
    fill_misses(im)       # i raggi che non trovano l'originale lasciano punti neri: si ricostruiscono dai vicini
    im.pack()             # senza questo il file .blend perderebbe il risultato
    return n

def fill_misses(im):
    import numpy as np, cv2
    w, h = im.size; a = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)
    miss = (a[..., :3].sum(2) < .015).astype(np.uint8)
    if miss.mean() > .6: return                     # immagine quasi vuota: niente da ricostruire
    u8 = (np.clip(a[..., :3], 0, 1) * 255).astype(np.uint8)
    u8 = cv2.inpaint(u8, cv2.dilate(miss, np.ones((3, 3), np.uint8)), 6, cv2.INPAINT_TELEA)
    a[..., :3] = u8.astype(np.float32) / 255; im.pixels.foreach_set(a.ravel())
t0 = time.time()
nc = bake('DIFFUSE', TEX, 'sRGB', pass_filter={'COLOR'})
nn = bake('NORMAL', TEX // 2, 'Non-Color', normal_space='TANGENT')
def fix_normals(im):
    """Dove il raggio ha colpito il retro dell'originale la normale si ribalta e da' macchie nere: si torna a piatto."""
    import numpy as np, cv2
    w, h = im.size; a = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bad = a[..., 2] < .62
    a[bad, 0] = .5; a[bad, 1] = .5; a[bad, 2] = 1.0
    sm = cv2.GaussianBlur(a[..., :3], (0, 0), 1.2); m = cv2.dilate(bad.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    a[m, :3] = sm[m]; im.pixels.foreach_set(a.ravel()); im.pack()
    print('rilievo: corretti', round(bad.mean() * 100, 2), '% dei texel')
fix_normals(nn.image)
nr = bake('ROUGHNESS', TEX // 4, 'Non-Color')
print('bake', round(time.time() - t0), 's')
nm = nt.nodes.new('ShaderNodeNormalMap'); L = nt.links.new
L(nc.outputs['Color'], bsdf.inputs['Base Color']); L(nr.outputs['Color'], bsdf.inputs['Roughness'])
L(nn.outputs['Color'], nm.inputs['Color']); L(nm.outputs['Normal'], bsdf.inputs['Normal'])
bsdf.inputs['Metallic'].default_value = 0

# 5. livelli di dettaglio dalla maglia pulita (le UV e le texture restano le stesse)
objs = [lo]; base = tris(lo)
for i, f in enumerate(LODS[1:], 1):
    o = lo.copy(); o.data = lo.data.copy(); o.name = f'lod{i}'; scn.collection.objects.link(o)
    d = o.modifiers.new('dec', 'DECIMATE'); d.ratio = f; d.use_collapse_triangulate = True
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier='dec'); objs.append(o)
hi.hide_set(True); hi.hide_render = True
counts = [tris(o) for o in objs]
print('RISULTATO', os.path.basename(SRC), 'originale', t_in, '->', counts, method)

bpy.ops.object.select_all(action='DESELECT')
for o in objs: o.select_set(True)
bpy.ops.export_scene.gltf(filepath=DST, use_selection=True, export_format='GLB', export_image_format='WEBP', export_image_quality=86,
                          export_texcoords=True, export_normals=True, export_materials='EXPORT', export_yup=True, export_extras=True)
bpy.ops.wm.save_as_mainfile(filepath=DST.replace('.glb', '.blend'))
