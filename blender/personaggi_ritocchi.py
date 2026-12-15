# Fuga dall'Egitto - ritocchi dei personaggi puliti (dopo personaggi_pulizia.py):
#  aronne : la veste diventa di lino (niente cappotto scuro), cintura di stoffa annodata al posto della fibbia di metallo
#  padre  : sandali al posto delle scarpe chiuse, bastone in mano (Esodo 12:11)
#  madre  : nuova, dalla donna di Gosen: veste di lana tinta di robbia, la giara dell'acqua per il viaggio,
#           bastone in mano (Esodo 12:11)
# Uso:  python3 personaggi_ritocchi.py NOME CARTELLA_PULITI      (scrive CARTELLA/NOME_finale.glb e .blend)
import bpy, bmesh, sys, os, math
import numpy as np
NAME, DIR = sys.argv[-2], sys.argv[-1]
SRC = {'aronne': 'aronne', 'padre': 'padre', 'madre': 'donna'}[NAME]
bpy.ops.wm.open_mainfile(filepath=os.path.join(DIR, SRC + '.blend')); scn = bpy.context.scene
lods = [bpy.data.objects[f'lod{i}'] for i in range(3)]; o = lods[0]
mat = o.data.materials[0]; nt = mat.node_tree
alb = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.startswith('DIFFUSE')][0].image
W = alb.size[0]

# posizione 3D di ogni texel (bake POSITION), per dipingere per zone del corpo
im = bpy.data.images.new('pos', W, W, float_buffer=True); n = nt.nodes.new('ShaderNodeTexImage'); n.image = im; nt.nodes.active = n
for x in bpy.data.objects: x.select_set(False)
o.select_set(True); bpy.context.view_layer.objects.active = o
scn.render.engine = 'CYCLES'; scn.cycles.samples = 1
bpy.ops.object.bake(type='POSITION', margin=6, use_clear=True)
P = np.array(im.pixels[:], np.float32).reshape(W, W, 4)[..., :3]; nt.nodes.remove(n); bpy.data.images.remove(im)
A = np.array(alb.pixels[:], np.float32).reshape(W, W, 4)
V = np.array([v.co[:] for v in o.data.vertices]); mn, mx = V.min(0), V.max(0); H = mx[2] - mn[2]
valid = np.abs(P).sum(2) > 1e-6
S = np.clip(A[..., :3], 0, 1) ** (1 / 2.2)                       # colore in sRGB per le soglie
X, Y, Zn = P[..., 0], P[..., 1], (P[..., 2] - mn[2]) / H
lum = S @ np.array([.299, .587, .114]); sat = S.max(2) - S.min(2)
r, g, b = S[..., 0], S[..., 1], S[..., 2]
rng = np.random.default_rng(3)
def hexc(h): return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
def paint(mask, hexcol, keep=.85, noise=0.0, lo=.6, hi=1.25):
    """Nuovo colore che conserva le pieghe: la luminosita' relativa dell'originale modula il colore nuovo."""
    if mask.sum() == 0: return
    ref = np.median(lum[mask]); k = np.clip(lum / max(ref, 1e-3), lo, hi) ** keep
    c = hexc(hexcol)[None, None, :] * k[..., None]
    if noise: c = c * (1 + noise * (rng.random(c.shape[:2])[..., None] - .5))
    S[mask] = np.clip(c[mask], 0, 1)
    print(f'  dipinti {mask.mean() * 100:.1f}% dei texel in {hexcol}')

staff = None   # (x, y, z della mano, altezza del bastone)
SANDALS = False
if NAME == 'aronne':
    body = valid & (Zn > .04) & (Zn < .86)
    band = valid & (Zn > .552) & (Zn < .59)                                # altezza della cintura (misurata sul modello)
    belt = (band & (r > b + .06)) | (valid & (Zn > .54) & (Zn < .6) & (np.abs(X) < .055 * H) & (Y < 0) & (lum < .8))   # cuoio e fibbia
    coat = body & (sat < .06) & (lum > .2) & (lum < .66) & ~belt          # cappotto grigio scuro
    robe = body & (b > r + .03) & (lum > .5) & ~belt                       # tunica azzurra
    paint(coat, '#D6CCB8', keep=.7)                                        # lino naturale, non tinto
    paint(robe, '#EEE6D6', keep=.7)                                        # tunica di lino chiaro
    paint(belt, '#9C7A55', keep=0, noise=.18)                             # fascia di stoffa al posto della cintura con fibbia
    knot = belt & (np.abs(X) < .02 * H) & (Y < 0)
    paint(knot, '#7E6246', keep=0, noise=.25)                              # nodo della fascia, senza fibbia
    FLAT = belt
elif NAME == 'padre':
    shoe = valid & (((Zn < .1) & (lum < .55)) | ((Zn < .27) & (lum < .38) & (np.abs(X) < .2 * H)))                                 # scarpe chiuse e fasce scure alle caviglie
    paint(shoe, '#B88A68', keep=.15, lo=.85, hi=1.1)                                       # piede e caviglia nudi; i sandali si aggiungono sotto
    SANDALS = True; FLAT = shoe
    staff = (-.271, .003 - .035, .848, 1.12)
elif NAME == 'madre':
    skin = (r > g + .06) & (r > .45) & (sat > .12) & (Zn < .97)
    jar = valid & (X > .055 * H) & (Zn > .79) & (r > g + .08)
    robe = valid & (Zn > .05) & (Zn < .8) & (sat < .12) & (lum > .25) & (lum < .72) & ~skin
    paint(robe, '#8A4F3C', keep=.6, noise=.04, lo=.7, hi=1.15)             # veste di lana tinta di robbia
    staff = (-.19, -.03 - .02, .472, 1.14)
A[..., :3] = S ** 2.2; alb.pixels.foreach_set(A.ravel()); alb.pack()

FLAT = globals().get('FLAT')   # zone dove il rilievo originale (fibbia, scarpe) va spianato nella normal map
if FLAT is not None and FLAT.any():
    nim = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.startswith('NORMAL')][0].image
    Nw = nim.size[0]; N = np.array(nim.pixels[:], np.float32).reshape(Nw, Nw, 4)
    import cv2
    f = cv2.resize(FLAT.astype(np.uint8), (Nw, Nw), interpolation=cv2.INTER_NEAREST).astype(bool)
    f = cv2.dilate(f.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    N[f, 0], N[f, 1], N[f, 2] = .5, .5, 1.
    nim.pixels.foreach_set(N.ravel()); nim.pack(); print('  normal map spianata su', f.mean() * 100, '%')

if staff:
    hx, hy, hz, k = staff; top = H * k
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=H * .011, radius2=H * .009, depth=top)
    for v in bm.verts: v.co.z += top / 2; v.co.x += hx + .004 * math.sin(v.co.z * 7); v.co.y += hy
    me = bpy.data.meshes.new('bastone'); bm.to_mesh(me); bm.free()
    wm = bpy.data.materials.new('bastone'); wm.use_nodes = True
    wb = wm.node_tree.nodes['Principled BSDF']; wb.inputs['Base Color'].default_value = (.22, .13, .07, 1); wb.inputs['Roughness'].default_value = .75
    me.materials.append(wm); staff_mesh = me

def add_to_lods(me):
    for L in lods:
        so = bpy.data.objects.new('p', me.copy()); scn.collection.objects.link(so)
        for x in bpy.data.objects: x.select_set(False)
        so.select_set(True); L.select_set(True); bpy.context.view_layer.objects.active = L; bpy.ops.object.join()

if staff: add_to_lods(staff_mesh)
if SANDALS:
    # sandali (Esodo 12:11): suola di cuoio sotto ogni piede e due lacci che passano sul collo del piede
    lm = bpy.data.materials.new('cuoio'); lm.use_nodes = True
    lb = lm.node_tree.nodes['Principled BSDF']; lb.inputs['Base Color'].default_value = (.09, .055, .035, 1); lb.inputs['Roughness'].default_value = .8
    feet = V[V[:, 2] < mn[2] + .045 * H]
    bm = bmesh.new()
    for side in (-1, 1):
        f = feet[feet[:, 0] * side > 0]
        if len(f) < 10: continue
        x0, y0 = f[:, 0].min(), f[:, 1].min(); x1, y1 = f[:, 0].max(), f[:, 1].max(); top = np.percentile(f[:, 2], 90)
        cx, cy, w, l = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) + .012, (y1 - y0) + .015
        r_ = bmesh.ops.create_cube(bm, size=1)['verts']
        for v in r_: v.co = np.array([cx + v.co.x * w, cy + v.co.y * l, mn[2] + .006 + v.co.z * .012]).tolist()
        for t in (.3, .62):                              # lacci ad arco sul piede
            yy = y0 + (y1 - y0) * t; hh = top * .9 + (1 - t) * .01
            seg = 9; prev = None
            for k in range(seg + 1):
                a_ = math.pi * k / seg; px = cx - math.cos(a_) * w / 2; pz = mn[2] + .01 + math.sin(a_) * (hh - mn[2])
                if prev is not None:
                    c = bmesh.ops.create_cube(bm, size=1)['verts']; mx_ = (px + prev[0]) / 2; mz = (pz + prev[1]) / 2
                    dx, dz = px - prev[0], pz - prev[1]; L_ = math.hypot(dx, dz); ang = math.atan2(dz, dx)
                    for v in c:
                        lx, ly, lz = v.co.x * (L_ + .004), v.co.y * .012, v.co.z * .005
                        v.co = (mx_ + lx * math.cos(ang) - lz * math.sin(ang), yy + ly, mz + lx * math.sin(ang) + lz * math.cos(ang))
                prev = (px, pz)
    me = bpy.data.meshes.new('sandali'); bm.to_mesh(me); bm.free(); me.materials.append(lm); add_to_lods(me)

for x in bpy.data.objects: x.select_set(False)
for L in lods: L.select_set(True)
out = os.path.join(DIR, NAME + '_finale.glb')
bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_format='GLB', export_image_format='WEBP', export_image_quality=86,
                          export_texcoords=True, export_normals=True, export_materials='EXPORT', export_yup=True)
bpy.ops.wm.save_as_mainfile(filepath=out.replace('.glb', '.blend'))
print('FATTO', NAME)
