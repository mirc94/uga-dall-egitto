# Scheletro, pesi e animazioni dei personaggi (stile Rigify, generato da script).
#
#   python3 scheletro.py NOME CARTELLA_PULITI
#
# Legge CARTELLA/<sorgente>.blend (prodotto da personaggi_pulizia.py / personaggi_ritocchi.py) e scrive
# CARTELLA/NOME_rig.glb e .blend: uno scheletro umano, i tre livelli di dettaglio pesati sullo stesso
# scheletro e le clip:
#   respiro            fermo, respira (4 s, ciclo)
#   cammina            passo sul posto (il gioco sposta il personaggio), ciclo di 32 fotogrammi
#   + clip speciali    alza_bastone (Mosè), porta_mattoni (schiavi), impasta (madre), agnello (padre)
#
# Gli oggetti rigidi (bastoni, ceste, giara, tamburello) hanno un osso proprio, figlio della mano o del
# petto: si muovono interi e si possono nascondere in una clip (scala quasi zero), per esempio il bastone
# del padre mentre tiene l'agnello in braccio.
#
# Coordinate dei punti di riferimento: frazioni dell'altezza H del lod0, rispetto al centro del suo
# riquadro (x, y) e alla pianta dei piedi (z). Fronte del personaggio verso -Y; destra del personaggio verso -X.
import bpy, bmesh, sys, os, math
import numpy as np
from mathutils import Vector, Quaternion, Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from esporta_lib import esporta

NAME, DIR = sys.argv[-2], sys.argv[-1]
FPS = 30

# ---------- punti di riferimento misurati sulle viste con griglia ----------
# R/L: (spalla, gomito, mano). T: altezza della cima della testa (minore di 1 se il bastone supera la testa).
# props: osso rigido, osso padre, riquadro (x0, x1, y0, y1, z0, z1) dei vertici che lo seguono.
CFG = {
  'mose': dict(T=1, R=((-.12, 0, .81), (-.2, -.03, .66), (-.19, -.17, .62)), L=((.12, 0, .81), (.17, .02, .6), (.15, -.07, .45)),
               props=[('bastone', 'hand.R', (-.25, -.14, -.25, -.1, 0, 1.01))], swing=(.7, .25), leg=.32),
  'aronne': dict(src='aronne_finale', T=1, R=((-.12, 0, .8), (-.19, -.03, .61), (-.13, -.22, .67)), L=((.12, 0, .8), (.18, 0, .57), (.17, -.04, .41)),
               props=[], swing=(.8, .3), leg=.36),
  'padre': dict(src='padre_finale', T=.9, R=((-.12, 0, .76), (-.15, 0, .55), (-.13, -.05, .38)), L=((.09, 0, .76), (.12, 0, .55), (.11, -.05, .38)),
               props=[('bastone', 'hand.R', None)], swing=(.8, .35), leg=.32, lamb=True),
  'madre': dict(src='madre_finale', T=.93, R=((-.1, 0, .73), (-.15, -.01, .55), (-.19, -.07, .39)), L=((.07, 0, .73), (.15, .04, .6), (.17, -.02, .77)),
               props=[], swing=(.5, .5), leg=.3, knead=True,
               cut=dict(materials=['bastone'], jar=dict(axis=(.11, -.03), z=(.655, .89), xmin=.025))),   # impasta sempre: niente giara né bastone
  'figlio': dict(T=1, kid=True, R=((-.1, 0, .7), (-.16, -.02, .57), (-.17, -.17, .56)), L=((.1, 0, .7), (.15, 0, .52), (.15, -.02, .37)),
               props=[('bastone', 'hand.R', (-.23, -.12, -.25, -.06, 0, .6))], swing=(.8, .3), leg=.45),
  'schiavo1': dict(T=1, R=((-.16, 0, .78), (-.2, 0, .58), (-.2, -.05, .43)), L=((.06, 0, .78), (.09, 0, .58), (.09, -.05, .43)),
               props=[('cesta', 'chest', (.08, .26, -.14, .14, .62, .88))], swing=(.15, .8), leg=.42, bricks=('cesta', (.17, .0, .84), 'spalla'), carry=('L', (.19, -.01, .655))),
  'schiavo2': dict(T=1, R=((-.11, 0, .77), (-.18, 0, .6), (-.18, -.05, .43)), L=((.14, 0, .77), (.21, 0, .6), (.2, -.05, .43)),
               props=[('cesta', 'chest', (-.3, -.09, -.08, .12, .76, .95))], swing=(.8, .15), leg=.42, bricks=('cesta', (-.185, .02, .875), 'spalla'), carry=('R', (-.2, .02, .76))),
  'schiavo3': dict(T=1, R=((-.14, 0, .79), (-.19, 0, .6), (-.21, -.04, .46)), L=((.15, 0, .79), (.2, 0, .6), (.22, -.04, .46)),
               props=[('cesta', 'hand.R', (-.38, -.12, -.14, .12, .18, .5)), ('cesta2', 'hand.L', (.12, .38, -.14, .12, .18, .5))], swing=(.12, .12), leg=.42,
               bricks=('cesta', (-.245, 0, .44), 'mano'), bricks2=('cesta2', (.245, 0, .44), 'mano')),
  'soprintendente': dict(T=1, R=((-.15, 0, .8), (-.2, 0, .6), (-.19, -.04, .43)), L=((.15, 0, .8), (.19, 0, .6), (.17, -.04, .44)),
               props=[('frusta', 'hand.R', (-.28, -.15, -.12, .08, 0, .41)), ('bastone', 'hand.L', (.12, .21, -.12, .08, 0, .41))], swing=(.5, .5), leg=.42,
               cut=dict(ellipsoids=[((-.22, -.02, .17), (.075, .1, .14)), ((-.215, -.02, 0), (.06, .1, .05)), ((.165, -.02, 0), (.045, .1, .06))])),   # frusta accorciata e punte che toccano i piedi
  'pastore': dict(T=1, R=((-.14, 0, .8), (-.17, 0, .63), (-.2, -.15, .64)), L=((.12, 0, .8), (.15, 0, .6), (.15, -.04, .45)),
               props=[('bastone', 'hand.R', (-.29, -.13, -.26, -.07, .55, 1.01))], swing=(.6, .25), leg=.4),
  'capofamiglia': dict(T=1, R=((-.14, 0, .79), (-.2, -.02, .6), (-.25, -.16, .63)), L=((.14, 0, .79), (.19, 0, .58), (.2, -.04, .43)),
               props=[('bastone', 'hand.R', (-.33, -.18, -.26, -.05, 0, 1.01)), ('lume', 'hand.R', (-.28, -.12, -.1, .1, .76, .87))], swing=(.7, .2), leg=.32),
  'donna': dict(T=.98, R=((-.12, 0, .77), (-.18, -.02, .6), (-.21, -.1, .44)), L=((.07, 0, .77), (.18, .04, .68), (.17, .04, .82)),
               props=[('giara', 'hand.L', (.05, .24, -.13, .14, .78, 1.01))], swing=(.15, .8), leg=.3),
  'miriam': dict(T=1, R=((-.12, 0, .79), (-.18, -.02, .67), (-.17, -.12, .8)), L=((.13, 0, .79), (.2, 0, .6), (.19, -.03, .43)),
               props=[('tamburello', 'hand.R', (-.29, -.13, -.24, .02, .78, .98))], swing=(.8, .15), leg=.3),
}
for c in ('schiavo1', 'schiavo2', 'pastore', 'capofamiglia', 'donna', 'figlio', 'miriam'):   # varianti leggere della folla
    CFG['c_' + c] = dict(CFG[c], src='c_' + c, crowd=True)
C = CFG[NAME]; SRC = C.get('src', NAME)

bpy.ops.wm.open_mainfile(filepath=os.path.join(DIR, SRC + '.blend')); scn = bpy.context.scene
scn.render.fps = FPS
lods = [bpy.data.objects[f'lod{i}'] for i in range(3) if f'lod{i}' in bpy.data.objects]
for o in list(bpy.data.objects):
    if o not in lods: bpy.data.objects.remove(o)
for L in lods:
    for x in bpy.data.objects: x.select_set(False)
    L.select_set(True); bpy.context.view_layer.objects.active = L; bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
o0 = lods[0]
V0 = np.array([v.co[:] for v in o0.data.vertices]); mn, mx = V0.min(0), V0.max(0); H = mx[2] - mn[2]
CX, CY, Z0 = (mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]
def W(p): return Vector((CX + p[0] * H, CY + p[1] * H, Z0 + p[2] * H))
if 'cut' in C:
    # parti tolte dal modello (dopo aver fissato le misure): oggetti per materiale e volumi ellissoidali; i buchi si chiudono
    cut = C['cut']
    for L in lods:
        bm = bmesh.new(); bm.from_mesh(L.data)
        mats = [m.name.split('.')[0] if m else '' for m in L.data.materials]
        jar = set()
        if 'jar' in cut:
            # la giara e' un solido di rotazione: il suo profilo R(z) si misura sui lati lontani da mano e testa;
            # sono giara i vertici entro quel profilo, la mano che la stringe resta fuori
            J = cut['jar']; Pn = np.array([[(v.co[i] - (CX, CY, Z0)[i]) / H for i in range(3)] for v in bm.verts])
            inb = (Pn[:, 0] > J['xmin']) & (Pn[:, 2] > J['z'][0]) & (Pn[:, 2] < J['z'][1]) & (np.abs(Pn[:, 1] - J['axis'][1]) < .13)
            r = np.hypot(Pn[:, 0] - J['axis'][0], Pn[:, 1] - J['axis'][1]); th = np.arctan2(Pn[:, 1] - J['axis'][1], Pn[:, 0] - J['axis'][0])
            far = (np.abs(th) > .6) & (np.abs(np.abs(th) - math.pi) > .6)
            for z in np.arange(J['z'][0], J['z'][1], .01):
                m = inb & (np.abs(Pn[:, 2] - z) < .006)
                if (m & far).sum() < 4: continue
                R = np.median(r[m & far])
                jar |= set(np.where(m & (r < R + .008))[0].tolist())
        bm.verts.ensure_lookup_table()
        def inside(v):
            if v.index in jar: return True
            for c, r in cut.get('ellipsoids', []):
                d = [(v.co[i] - (CX, CY, Z0)[i]) / H - c[i] for i in range(3)]
                if sum((d[i] / r[i]) ** 2 for i in range(3)) < 1: return True
            return False
        kill = [f for f in bm.faces if mats[f.material_index] in cut.get('materials', []) or all(inside(v) for v in f.verts)]
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        # frammenti rimasti staccati: via le isole piccole
        bm.faces.ensure_lookup_table(); seen = set(); small = []
        lim = max(12, int(len(bm.faces) * .012))
        for f0 in bm.faces:
            if f0.index in seen: continue
            comp, stack = [], [f0]; seen.add(f0.index)
            while stack:
                f = stack.pop(); comp.append(f)
                for e in f.edges:
                    for g in e.link_faces:
                        if g.index not in seen: seen.add(g.index); stack.append(g)
            if len(comp) < lim: small += comp
        bmesh.ops.delete(bm, geom=small, context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=10)   # solo i buchi piccoli: le aperture grandi unirebbero mano e spalla
        bm.to_mesh(L.data); bm.free()
        print(f'  {L.name}: tolte {len(kill)} facce e {len(small)} di frammenti')
        for m in L.data.materials:
            if m: m.use_backface_culling = False     # i bordi aperti del velo non lasciano vedere attraverso
    V0 = np.array([v.co[:] for v in o0.data.vertices])
# misure in metri: ogni personaggio esce alla sua altezza vera (cima della testa, o del bastone se e' piu' alto),
# la stessa che il gioco usa come h; le misure di riferimento restano frazioni dell'altezza
ALT = {'mose': 1.76, 'aronne': 1.75, 'padre': 1.93, 'madre': 1.62, 'figlio': 1.28, 'schiavo1': 1.72, 'schiavo2': 1.70, 'schiavo3': 1.74,
       'soprintendente': 1.74, 'pastore': 1.75, 'capofamiglia': 1.76, 'donna': 1.60, 'miriam': 1.60,
       'c_schiavo1': 1.72, 'c_schiavo2': 1.70, 'c_pastore': 1.74, 'c_capofamiglia': 1.75, 'c_donna': 1.60, 'c_figlio': 1.28, 'c_miriam': 1.56}
_s = ALT[NAME] / float(V0[:, 2].max() - V0[:, 2].min())
for L in lods: L.data.transform(Matrix.Scale(_s, 4)); L.data.update()
CX, CY, Z0, H = CX * _s, CY * _s, Z0 * _s, H * _s; V0 = V0 * _s
print(f'  scala {_s:.3f}: altezza {ALT[NAME]} m')
T = C['T']; kid = C.get('kid', False)

# ---------- scheletro ----------
shR, elR, haR = [W(p) for p in C['R']]; shL, elL, haL = [W(p) for p in C['L']]
cxb = (shR.x + shL.x) / 2
band = V0[(V0[:, 2] > Z0 + .45 * T * H) & (V0[:, 2] < Z0 + .62 * T * H) & (np.abs(V0[:, 0] - cxb) < .1 * H)]
cyb = float(np.median(band[:, 1])) if len(band) else CY
fz = (.47, .55, .62, .72, .76) if kid else (.52, .6, .7, .82, .87)     # anche, schiena, petto, collo, testa
def Bz(f): return Vector((cxb, cyb, Z0 + f * T * H))

def in_box(P, box):
    x0, x1, y0, y1, z0, z1 = box; z0 = z0 - .02 if z0 <= 0 else z0
    n = (P - np.array([CX, CY, Z0])) / H
    return (n[:, 0] > x0) & (n[:, 0] < x1) & (n[:, 1] > y0) & (n[:, 1] < y1) & (n[:, 2] > z0) & (n[:, 2] < z1)

# piedi: i vertici più bassi, esclusi gli oggetti (punta del bastone)
low = V0[V0[:, 2] < Z0 + .035 * T * H]
for _, _, box in C['props']:
    if box: low = low[~in_box(low, box)]
feet = {}
for s, sg in (('L', 1), ('R', -1)):
    f = low[(low[:, 0] - cxb) * sg > 0]
    x = float(f[:, 0].mean()); y0, y1 = float(f[:, 1].min()), float(f[:, 1].max())
    feet[s] = (Vector((x, y1 - .3 * (y1 - y0), Z0 + .045 * T * H)), Vector((x, y0 + .02 * H, Z0 + .012 * H)))

arm = bpy.data.armatures.new('scheletro'); rig = bpy.data.objects.new('scheletro', arm); scn.collection.objects.link(rig)
for x in bpy.data.objects: x.select_set(False)
rig.select_set(True); bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
EB = arm.edit_bones
def bone(n, h, t, parent=None, connect=False, deform=True):
    b = EB.new(n); b.head, b.tail = h, t
    if (b.tail - b.head).length < 1e-4: b.tail = b.head + Vector((0, 0, .04 * H))
    if parent: b.parent = EB[parent]; b.use_connect = connect
    b.use_deform = deform; return b
bone('root', Vector((cxb, cyb, Z0)), Vector((cxb, cyb + .1 * H, Z0)), deform=False)
bone('hips', Bz(fz[0]), Bz(fz[1]), 'root')
bone('spine', Bz(fz[1]), Bz(fz[2]), 'hips', True)
bone('chest', Bz(fz[2]), Bz(fz[3]), 'spine', True)
bone('neck', Bz(fz[3]), Bz(fz[4]), 'chest', True)
bone('head', Bz(fz[4]), Bz(T), 'neck', True)
for s, (sh, el, ha), sg in (('L', (shL, elL, haL), 1), ('R', (shR, elR, haR), -1)):
    bone(f'shoulder.{s}', Vector((cxb + sg * .03 * H, cyb, sh.z - .01 * H)), sh, 'chest')
    bone(f'upper_arm.{s}', sh, el, f'shoulder.{s}', True)
    bone(f'forearm.{s}', el, ha, f'upper_arm.{s}', True)
    bone(f'hand.{s}', ha, ha + (ha - el).normalized() * .06 * H, f'forearm.{s}', True)
    ank, toe = feet[s]
    hip = Vector((cxb + sg * .055 * H, cyb, Z0 + (fz[0] - .02) * T * H))
    knee = hip.lerp(ank, .5); knee.y -= .012 * H
    bone(f'thigh.{s}', hip, knee, 'hips')
    bone(f'shin.{s}', knee, ank, f'thigh.{s}', True)
    bone(f'foot.{s}', ank, toe, f'shin.{s}', True)
PROPS = {}
for pn, par, box in C['props']:
    grip = EB[par].head.copy() if par.startswith('hand') or box is None else W(((box[0] + box[1]) / 2, (box[2] + box[3]) / 2, box[4]))
    bone(pn, grip, grip + Vector((0, 0, .05 * H)), par, deform=False); PROPS[pn] = (par, box)
if C.get('lamb'):
    g = W((.0, -.15, .5 * T)); bone('agnello', g, g + Vector((0, 0, .05 * H)), 'chest', deform=False); PROPS['agnello'] = ('chest', None)
bpy.ops.object.mode_set(mode='OBJECT')

# ---------- pesi ----------
# calore calcolato solo sul corpo (materiale 0): i pezzi aggiunti a parte (bastone, sandali) lo farebbero fallire;
# poi i pesi passano a tutti i livelli per vicinanza
body = o0.copy(); body.data = o0.data.copy(); scn.collection.objects.link(body)
bm = bmesh.new(); bm.from_mesh(body.data)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != 0], context='FACES')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bm.to_mesh(body.data); bm.free()
for x in bpy.data.objects: x.select_set(False)
body.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
deform_names = [b.name for b in arm.bones if b.use_deform]
def unweighted(o):
    return sum(1 for v in o.data.vertices if not any(g.weight > 1e-3 for g in v.groups))
print(f'  vertici senza peso dopo il calore: {unweighted(body)} su {len(body.data.vertices)}')

def seg_weights(o):
    """Pesi di riserva: inverso della distanza dai segmenti delle ossa, per i vertici che il calore non ha raggiunto."""
    segs = [(n, rig.matrix_world @ arm.bones[n].head_local, rig.matrix_world @ arm.bones[n].tail_local) for n in deform_names]
    for v in o.data.vertices:
        if any(g.weight > 1e-3 for g in v.groups): continue
        p = v.co; ds = []
        for n, a, b in segs:
            ab = b - a; t = max(0, min(1, (p - a).dot(ab) / ab.length_squared)); ds.append(((p - (a + ab * t)).length, n))
        ds.sort(); best = ds[:2]; w = [1 / (d + 1e-4) ** 4 for d, _ in best]; s = sum(w)
        for (d, n), wi in zip(best, w):
            (o.vertex_groups.get(n) or o.vertex_groups.new(name=n)).add([v.index], wi / s, 'REPLACE')
seg_weights(body)

for L in lods:
    for x in bpy.data.objects: x.select_set(False)
    L.select_set(True); bpy.context.view_layer.objects.active = L
    m = L.modifiers.new('dt', 'DATA_TRANSFER'); m.object = body; m.use_vert_data = True; m.data_types_verts = {'VGROUP_WEIGHTS'}
    m.vert_mapping = 'POLYINTERP_NEAREST'; m.layers_vgroup_select_src = 'ALL'; m.layers_vgroup_select_dst = 'NAME'
    bpy.ops.object.datalayout_transfer(modifier='dt'); bpy.ops.object.modifier_apply(modifier='dt')
    L.parent = rig; am = L.modifiers.new('scheletro', 'ARMATURE'); am.object = rig
bpy.data.objects.remove(body)

def rigid(o):
    """I vertici dentro il riquadro di un oggetto seguono solo il suo osso."""
    P = np.array([v.co[:] for v in o.data.vertices])
    for pn, (par, box) in PROPS.items():
        if box is None: continue
        sel = np.where(in_box(P, box))[0].tolist()
        if not sel: continue
        for g in o.vertex_groups: g.remove(sel)
        (o.vertex_groups.get(pn) or o.vertex_groups.new(name=pn)).add(sel, 1.0, 'REPLACE')
        print(f'  {o.name}: {len(sel)} vertici rigidi su {pn}')
        # vicino a terra la punta dell'oggetto puo' essere fusa col piede: le facce a cavallo si stirerebbero camminando
        ss = set(sel); bm = bmesh.new(); bm.from_mesh(o.data)
        bridge = [f for f in bm.faces if any(v.index in ss for v in f.verts) and not all(v.index in ss for v in f.verts)
                  and min(v.co.z for v in f.verts) < Z0 + .08 * H]
        if bridge:
            bmesh.ops.delete(bm, geom=bridge, context='FACES'); bm.to_mesh(o.data); print(f'    tolte {len(bridge)} facce di ponte col piede')
        bm.free()
def by_material(o):
    """Pezzi aggiunti in personaggi_ritocchi.py: il bastone segue tutto la mano, ogni sandalo il suo piede."""
    names = [m.name.split('.')[0] if m else '' for m in o.data.materials]
    vs = {}
    for f in o.data.polygons:
        for vi in f.vertices: vs.setdefault(names[f.material_index], set()).add(vi)
    def put(sel, g):
        sel = list(sel)
        if not sel: return
        for vg in o.vertex_groups: vg.remove(sel)
        (o.vertex_groups.get(g) or o.vertex_groups.new(name=g)).add(sel, 1.0, 'REPLACE')
    if 'bastone' in vs and 'bastone' in PROPS: put(vs['bastone'], 'bastone')
    if 'cuoio' in vs:
        for s, sg in (('L', 1), ('R', -1)): put([v for v in vs['cuoio'] if (o.data.vertices[v].co.x - cxb) * sg > 0], f'foot.{s}')
for L in lods: rigid(L); by_material(L)
for pn in PROPS: arm.bones[pn].use_deform = True

# ---------- oggetti aggiunti: mattoni nelle ceste, agnello in braccio ----------
def add_part(me_obj, group):
    for L in lods:
        c = me_obj.copy(); c.data = me_obj.data.copy(); scn.collection.objects.link(c)
        vg = c.vertex_groups.new(name=group); vg.add(list(range(len(c.data.vertices))), 1.0, 'REPLACE')
        for x in bpy.data.objects: x.select_set(False)
        c.select_set(True); L.select_set(True); bpy.context.view_layer.objects.active = L; bpy.ops.object.join()
    bpy.data.objects.remove(me_obj)

def bricks(group, top, kind):
    """Mattoni crudi (Esodo 1:14; 5:7, 8) che spuntano dalla cesta: impilati di traverso, un po' storti."""
    mat = bpy.data.materials.new('mattone'); mat.use_nodes = True; bs = mat.node_tree.nodes['Principled BSDF']
    bs.inputs['Base Color'].default_value = (.30, .19, .10, 1); bs.inputs['Roughness'].default_value = .95
    bm = bmesh.new(); rng = np.random.default_rng(7)
    c = W(top); w, l, h = .1 * H, .05 * H, .03 * H     # un mattone di circa 36 x 18 x 10 cm su un uomo di 1,72 m
    lay = [(-.5, 0, 0), (.5, 0, 0), (0, 0, 1)] if kind == 'spalla' else [(-.5, 0, 0), (.5, 0, 0)]
    for i, (dx, dy, row) in enumerate(lay):
        v = bmesh.ops.create_cube(bm, size=1)['verts']
        a = rng.uniform(-.25, .25) + (math.pi / 2 if row else 0)
        for q in v:
            x, y, z = q.co.x * w * (.55 if kind == 'mano' else 1), q.co.y * l, q.co.z * h
            q.co = (c.x + dx * l * 1.05 + x * math.cos(a) - y * math.sin(a), c.y + dy + x * math.sin(a) + y * math.cos(a), c.z + row * h + z)
    me = bpy.data.meshes.new('mattoni'); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    ob = bpy.data.objects.new('mattoni', me); scn.collection.objects.link(ob); add_part(ob, group)
for key in ('bricks', 'bricks2'):
    if key in C: bricks(*C[key])

if C.get('lamb'):
    # l'agnello di un anno (Esodo 12:5) tenuto in braccio, di traverso davanti al petto, la testa verso la destra del padre
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath='/tmp/lamb/pecora.gltf')
    sheep = [x for x in bpy.data.objects if x not in before and x.type == 'MESH'][0]
    for x in set(bpy.data.objects) - before:
        if x != sheep: bpy.data.objects.remove(x)
    sheep.parent = None; dec = sheep.modifiers.new('d', 'DECIMATE'); dec.ratio = .22
    for x in bpy.data.objects: x.select_set(False)
    sheep.select_set(True); bpy.context.view_layer.objects.active = sheep; bpy.ops.object.modifier_apply(modifier='d')
    k = .27 * H / sheep.dimensions.z
    sheep.scale = (k, k, k); sheep.rotation_mode = 'XYZ'; sheep.rotation_euler = (0, 0, -math.pi / 2)   # testa da -Y a -X
    g = W((.0, -.15, .395 * T)); sheep.location = (cxb - .01 * H, g.y, g.z)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    add_part(sheep, 'agnello')

# ---------- pose: rotazioni espresse negli assi di riposo (X: piega avanti/indietro, Y: rollio, Z: torsione) ----------
B = arm.bones
REST = {b.name: b.matrix_local.to_quaternion() for b in B}
HEAD = {b.name: b.head_local.copy() for b in B}
ORDER = [b.name for b in B]                 # i genitori vengono prima dei figli
PAR = {b.name: (b.parent.name if b.parent else None) for b in B}
def qx(a): return Quaternion((1, 0, 0), a)
def qy(a): return Quaternion((0, 1, 0), a)
def qz(a): return Quaternion((0, 0, 1), a)
ID = Quaternion()

def solve(rel, off=Vector(), ik=None, aim=None):
    """rel: rotazioni relative al genitore. ik: {'L'/'R': (bersaglio, polo)}. aim: {osso: (asse locale di riposo, direzione voluta)}.
    Restituisce rotazioni del mondo (D) e posizioni delle teste in posa."""
    D, Ph = {}, {}
    def pt(b, p): return Ph[b] + D[b] @ (p - HEAD[b])
    for n in ORDER:
        p = PAR[n]
        Ph[n] = (pt(p, HEAD[n]) if p else HEAD[n].copy()) + (off if n == 'hips' else Vector())
        D[n] = (D[p] if p else ID) @ rel.get(n, ID)
        side = n.split('.')[-1]
        if ik and side in ik and n.startswith('upper_arm'):
            tgt, pole = ik[side]; S = Ph[n]; E0, H0 = HEAD[f'forearm.{side}'], HEAD[f'hand.{side}']
            l1, l2 = (E0 - HEAD[n]).length, (H0 - E0).length
            d = tgt - S; dl = min(max(d.length, abs(l1 - l2) + 1e-4), (l1 + l2) * .999); dn = d.normalized()
            a = (l1 * l1 - l2 * l2 + dl * dl) / (2 * dl); h = math.sqrt(max(0, l1 * l1 - a * a))
            pv = (pole - S); pv = (pv - dn * pv.dot(dn)).normalized()
            E = S + dn * a + pv * h
            D[n] = (E0 - HEAD[n]).rotation_difference(E - S)
            rel[f'__ik_fa.{side}'] = (E, S + dn * dl)
        if n.startswith('forearm') and f'__ik_fa.{side}' in rel:
            E, Tg = rel[f'__ik_fa.{side}']
            r0 = D[PAR[n]] @ (HEAD[f'hand.{side}'] - HEAD[n])
            D[n] = r0.rotation_difference(Tg - E) @ D[PAR[n]]
        if aim and n in aim:
            ax, want = aim[n]; cur = D[n] @ ax
            D[n] = cur.rotation_difference(want) @ D[n]
    return D, Ph

def apply(D, off, scales, frame):
    for n in ORDER:
        pb = rig.pose.bones[n]; p = PAR[n]
        Q = (D[p] if p else ID).inverted() @ D[n]
        pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = REST[n].inverted() @ Q @ REST[n]
        pb.keyframe_insert('rotation_quaternion', frame=frame)
        if n == 'hips': pb.location = REST[n].inverted() @ off; pb.keyframe_insert('location', frame=frame)
        if n in PROPS:
            pb.scale = Vector((1, 1, 1)) * scales.get(n, 1.0); pb.keyframe_insert('scale', frame=frame)

def clip(name, frames, pose_fn):
    act = bpy.data.actions.new(name); act.use_fake_user = True
    rig.animation_data_create(); rig.animation_data.action = act
    for f in range(frames + 1):
        D, off, sc = pose_fn(f / frames)
        apply(D, off, sc, f)
    for fc in getattr(act, 'fcurves', []):
        for k in fc.keyframe_points: k.interpolation = 'LINEAR'
    print(f'  clip {name}: {frames} fotogrammi')
    return act

HIDE = 1e-3
base_scales = {pn: 1.0 for pn in PROPS}
if C.get('lamb'): base_scales['agnello'] = HIDE      # l'agnello compare solo nella sua clip

def breathe(t, amp=1.0):
    s = math.sin(2 * math.pi * t); s2 = math.sin(2 * math.pi * t + 1.1)
    rel = {'spine': qx(-.008 * s * amp), 'chest': qx(-.018 * s * amp), 'neck': qx(.012 * s * amp),
           'head': qz(.035 * math.sin(2 * math.pi * t + .7)) @ qx(.012 * s2),
           'shoulder.L': qy(-.02 * s * amp), 'shoulder.R': qy(.02 * s * amp),
           'upper_arm.L': qx(-.015 * s2), 'upper_arm.R': qx(-.015 * s2),
           'hips': qy(.008 * math.sin(2 * math.pi * t))}
    return rel

def p_respiro(t):
    D, _ = solve(breathe(t)); return D, Vector((0, 0, .002 * H * math.sin(2 * math.pi * t))), base_scales

LEG = C.get('leg', .4); SW = C.get('swing', (.6, .6))
def walk_rel(t, lean=.04, legk=1.0, armk=(1, 1)):
    ph = 2 * math.pi * t
    rel = {}
    for s, sg in (('L', 0), ('R', math.pi)):
        p = ph + sg
        th = -LEG * legk * math.sin(p)                                  # coscia: avanti quando sin > 0
        kn = (.12 + .62 * max(0, math.sin(p - 1.2))) * legk * (LEG / .42)  # ginocchio piegato durante il passo in aria
        ft = -.5 * kn + .15 * max(0, -math.sin(p))                         # piede che si stacca dietro
        rel[f'thigh.{s}'] = qx(th); rel[f'shin.{s}'] = qx(kn); rel[f'foot.{s}'] = qx(ft)
        ka = SW[0 if s == 'L' else 1] * armk[0 if s == 'L' else 1]
        rel[f'upper_arm.{s}'] = qx(.32 * ka * math.sin(p)); rel[f'forearm.{s}'] = qx(-.12 * ka - .1 * ka * max(0, -math.sin(p)))
    rel['hips'] = qz(.07 * math.sin(ph)) @ qy(.03 * math.sin(ph))
    rel['spine'] = qz(-.05 * math.sin(ph)) @ qx(lean)
    rel['chest'] = qz(-.04 * math.sin(ph))
    rel['neck'] = qz(.04 * math.sin(ph)); rel['head'] = qx(-lean * .6)
    off = Vector((.008 * H * math.sin(ph), 0, -.014 * H * abs(math.cos(ph)) + .006 * H))
    return rel, off

def p_cammina(t):
    rel, off = walk_rel(t); D, _ = solve(rel, off); return D, off, base_scales

clips = []
clips.append(clip('respiro', 120, p_respiro))
clips.append(clip('cammina', 32, p_cammina))

if C.get('crowd'):
    # folla: due clip in piu' da condividere, perche' 252 persone non si muovano tutte uguali
    def p_carico(t):
        # camminata col carico: busto curvo, passo piu' corto, braccia quasi ferme (le madie avvolte nei mantelli
        # sulle spalle, Esodo 12:34)
        rel, off = walk_rel(t, lean=.13, legk=.85, armk=(.35, .35))
        for s_, sg in (('L', 1), ('R', -1)): rel[f'shoulder.{s_}'] = qy(sg * -.04)
        D, _ = solve(rel, off); return D, off, base_scales
    clips.append(clip('cammina_carico', 32, p_carico))
    def p_guarda(t):
        # fermo, si guarda intorno e sposta il peso da un piede all'altro
        ph = 2 * math.pi * t
        rel = breathe(t)
        rel['head'] = qz(.55 * math.sin(ph)) @ qx(-.05 * math.sin(2 * ph))
        rel['neck'] = qz(.15 * math.sin(ph)); rel['chest'] = qz(.12 * math.sin(ph)) @ rel['chest']
        rel['hips'] = qy(.035 * math.sin(ph + .8)) @ qz(-.05 * math.sin(ph))
        rel['thigh.L'] = qy(-.03 * math.sin(ph + .8)); rel['thigh.R'] = qy(-.03 * math.sin(ph + .8))
        off = Vector((.012 * H * math.sin(ph + .8), 0, -.004 * H * abs(math.sin(ph + .8))))
        D, _ = solve(rel, off); return D, off, base_scales
    clips.append(clip('guarda', 120, p_guarda))

if NAME == 'mose':
    # Esodo 14:16, 21: alza il bastone e stende la mano sul mare. Due secondi, poi resta in posa.
    def p_alza(t):
        k = t * t * (3 - 2 * t)
        rel = breathe(t * .5); rel['chest'] = qx(-.08 * k) @ rel['chest']; rel['head'] = qx(-.16 * k)
        D0, Ph = solve(rel)
        S = Ph['upper_arm.R']; L_ = (HEAD['hand.R'] - HEAD['upper_arm.R']).length
        up = S + Vector((-.38, -.62, .68)).normalized() * L_ * .97
        tgt = HEAD['hand.R'].lerp(up, k)
        SL = Ph['upper_arm.L']; LL = (HEAD['hand.L'] - HEAD['upper_arm.L']).length
        outL = SL + Vector((.3, -.62, -.45)).normalized() * LL * .95
        ik = {'R': (tgt, S + Vector((-.3, .4, -.3)) * H), 'L': (HEAD['hand.L'].lerp(outL, k), SL + Vector((.4, .3, -.3)) * H)}
        want = Vector((0, 0, 1)).lerp(Vector((-.2, -.45, .87)).normalized(), k).normalized()
        D, _ = solve(rel, ik=ik, aim={'hand.R': (Vector((0, 0, 1)), want)})
        return D, Vector(), base_scales
    clips.append(clip('alza_bastone', 60, p_alza))

if 'carry' in C:
    # schiavi: camminano curvi sotto il carico, una mano tiene la cesta sulla spalla
    side, hold = C['carry']
    def p_porta(t):
        rel, off = walk_rel(t, lean=.12, legk=.85)
        D0, Ph = solve(rel, off)
        tgt = Ph['chest'] + D0['chest'] @ (W(hold) - HEAD['chest'])
        sg = 1 if side == 'L' else -1
        pole = Ph[f'upper_arm.{side}'] + D0['chest'] @ Vector((sg * .3, .1, -.25)) * H
        D, _ = solve(rel, off, ik={side: (tgt, pole)})
        return D, off, base_scales
    clips.append(clip('porta_mattoni', 36, p_porta))
elif NAME.startswith('schiavo3') or NAME == 'schiavo3':
    def p_porta(t):
        rel, off = walk_rel(t, lean=.1, legk=.8)
        for s in 'LR': rel[f'shoulder.{s}'] = qy((1 if s == 'L' else -1) * -.05)   # spalle tirate giù dal peso
        D, _ = solve(rel, off); return D, off, base_scales
    clips.append(clip('porta_mattoni', 36, p_porta))

if C.get('knead'):
    # Esodo 12:34, 39: la pasta senza lievito nella madia. Busto chino, le mani spingono e ripiegano la pasta.
    sc_k = dict(base_scales, bastone=HIDE, giara=HIDE)
    def p_impasta(t):
        ph = 2 * math.pi * t
        rel = breathe(t * 2, .5)
        rel['hips'] = qx(.14); rel['spine'] = qx(.2 + .05 * math.sin(ph)); rel['chest'] = qx(.16 + .04 * math.sin(ph)); rel['head'] = qx(.05)
        rel['thigh.L'] = qx(-.1); rel['thigh.R'] = qx(-.06); rel['shin.L'] = qx(.12); rel['shin.R'] = qx(.08)
        D0, Ph = solve(rel)
        dough = Vector((cxb, cyb - .26 * H, Z0 + .385 * T * H))   # la pasta nella madia, sul bordo della tavola
        push = math.sin(ph); fold = math.sin(ph + math.pi / 2)
        tR = dough + Vector((-.06 * H, -.05 * H * push, .015 * H * max(0, fold)))
        tL = dough + Vector((.06 * H, -.05 * H * math.sin(ph + .5), .015 * H * max(0, -fold)))
        ik = {'R': (tR, Ph['upper_arm.R'] + Vector((-.3, .3, -.2)) * H), 'L': (tL, Ph['upper_arm.L'] + Vector((.3, .3, -.2)) * H)}
        D, _ = solve(rel, ik=ik, aim={'hand.R': (Vector((0, 0, -1)), Vector((-.1, -.4, -.9)).normalized()), 'hand.L': (Vector((0, 0, -1)), Vector((.1, -.4, -.9)).normalized())})
        return D, Vector((0, .01 * H, -.012 * H)), sc_k
    clips.append(clip('impasta', 48, p_impasta))

if C.get('lamb'):
    # il padre tiene in braccio l'agnello scelto (Esodo 12:3-5): il bastone è appoggiato altrove
    sc_l = dict(base_scales, bastone=HIDE, agnello=1.0)
    def p_agnello(t):
        rel = breathe(t)
        rel['spine'] = qx(-.03) @ rel['spine']
        rel['agnello'] = qx(.015 * math.sin(2 * math.pi * t * 2)) @ qz(.03 * math.sin(2 * math.pi * t))
        D0, Ph = solve(rel)
        lb = Ph['agnello']
        tR = lb + D0['chest'] @ Vector((-.085 * H, .005 * H, .045 * H))
        tL = lb + D0['chest'] @ Vector((.08 * H, .01 * H, .04 * H))
        ik = {'R': (tR, Ph['upper_arm.R'] + Vector((-.4, .2, -.3)) * H), 'L': (tL, Ph['upper_arm.L'] + Vector((.4, .2, -.3)) * H)}
        D, _ = solve(rel, ik=ik, aim={'hand.R': (Vector((0, 0, 1)), Vector((.3, -.2, .9)).normalized()), 'hand.L': (Vector((0, 0, 1)), Vector((-.3, -.2, .9)).normalized())})
        return D, Vector(), sc_l
    clips.append(clip('agnello', 120, p_agnello))

# posa di riposo come prima clip attiva
rig.animation_data.action = clips[0]
for pb in rig.pose.bones: pb.rotation_quaternion = Quaternion(); pb.location = Vector(); pb.scale = Vector((1, 1, 1))

if C.get('crowd'):
    # maschera delle vesti nel colore dei vertici (rosso): 1 = stoffa da tingere, 0 = pelle, capelli, oggetti.
    # Pelle = colore da pelle sulle ossa di testa, mani, avambracci e piedi; gli oggetti hanno il loro osso.
    SKIN = None
    skin_bones = {'head', 'neck', 'hand.L', 'hand.R', 'forearm.L', 'forearm.R', 'upper_arm.L', 'upper_arm.R', 'foot.L', 'foot.R', 'shin.L', 'shin.R', 'thigh.L', 'thigh.R'}
    for L in lods:
        me = L.data; nv = len(me.vertices)
        mat = me.materials[0]; img = None
        for nd in mat.node_tree.nodes:
            if nd.type == 'TEX_IMAGE' and nd.image and nd.outputs[0].links and any(l.to_socket.name == 'Base Color' for l in nd.outputs[0].links): img = nd.image
        if img is None: continue
        Wd, Hd = img.size; A = np.array(img.pixels[:], np.float32).reshape(Hd, Wd, 4)[..., :3]
        if img.is_float: A = A ** (1 / 2.2)          # le immagini a byte sono gia' in sRGB
        uv = me.uv_layers.active.data; col = np.zeros((nv, 3)); cnt = np.zeros(nv)
        li = np.array([l.vertex_index for l in me.loops]); uvs = np.array([d.uv[:] for d in uv])
        px = A[np.clip((uvs[:, 1] * Hd).astype(int), 0, Hd - 1), np.clip((uvs[:, 0] * Wd).astype(int), 0, Wd - 1)]
        np.add.at(col, li, px); np.add.at(cnt, li, 1); col /= np.maximum(cnt, 1)[:, None]
        names = {g.index: g.name for g in L.vertex_groups}
        dom = []
        for v in me.vertices:
            g = max(v.groups, key=lambda g: g.weight) if len(v.groups) else None
            dom.append(names[g.group] if g else '')
        lum = col @ np.array([.3, .59, .11])
        # colore della pelle di questo modello: mani e centro del viso
        P = np.array([v.co[:] for v in me.vertices]); Nn = np.array([v.normal[:] for v in me.vertices])
        # riferimento: il centro del viso (guance e naso, sopra la barba)
        zf = (P[:, 2] - Z0) / (T * H)
        face = np.array([d == 'head' for d in dom]) & (Nn[:, 1] < -.5) & (np.abs(P[:, 0] - cxb) < .03 * H) & (zf > (.81 if kid else .875)) & (zf < (.9 if kid else .94))
        ref = col[face]
        if L is lods[0] or SKIN is None: SKIN = np.median(ref, 0) if len(ref) > 5 else np.array([.6, .42, .32])   # i livelli piu' leggeri usano la pelle del lod0
        sk = SKIN
        # confronto sulla cromaticita' (r, g normalizzati): luce e occlusione cotte nel colore non contano
        def chrom(c): c = np.atleast_2d(c); return c[:, :2] / np.maximum(c.sum(1, keepdims=True), .02)
        dist = np.linalg.norm(chrom(col) - chrom(sk), axis=1)
        m = np.clip((dist - .025) / .03, 0, 1)
        m[lum < .06] = 0
        for i, d in enumerate(dom):
            if d in PROPS or d in ('hand.L', 'hand.R', 'foot.L', 'foot.R'): m[i] = 0
        print(f'  {L.name}: pelle di riferimento {np.round(sk, 2)} da {len(ref)} vertici')
        m[lum < .1] = 0                                     # capelli, barbe, ombre scure
        # una passata di media coi vicini, per non avere bordi a scalini
        adj = [[] for _ in range(nv)]
        for e in me.edges: a_, b2 = e.vertices; adj[a_].append(b2); adj[b2].append(a_)
        m = np.array([(m[i] * 2 + sum(m[j] for j in adj[i])) / (2 + len(adj[i])) for i in range(nv)])
        ca = me.color_attributes.new('tinta', 'BYTE_COLOR', 'POINT')
        ca.data.foreach_set('color', np.repeat(m[:, None], 4, 1).astype(np.float32).ravel())
        me.color_attributes.active_color = ca; me.color_attributes.render_color_index = me.color_attributes.find('tinta')
        print(f'  {L.name}: stoffa da tingere {m.mean() * 100:.0f}% dei vertici')

out = os.path.join(DIR, NAME + '_rig')
bpy.ops.wm.save_as_mainfile(filepath=out + '.blend')
esporta(out + '.glb', [rig] + lods, texture='WEBP', qualita=75, pelli=True, colori='ACTIVE' if C.get('crowd') else 'NONE',
        altezza=(ALT[NAME] * .97, ALT[NAME] * 1.03))
print('FATTO', NAME, 'ossa', len(B), 'clip', [a.name for a in clips])
