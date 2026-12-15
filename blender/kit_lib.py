# Fuga dall'Egitto - libreria del kit di ambienti (muri, tetti, porte, scale, tende, recinti).
# Usata da kit_ambienti.py. Unita: metri, Z in alto, fronte verso -Y (nel gioco: z = -y).
import bpy, bmesh, math, random, os, sys
from mathutils import Vector, noise, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TEX = os.path.join(REPO, 'tex')
scn = bpy.context.scene

T = 0.4                      # spessore dei muri
WH = 3.25                    # muro fino in cima al parapetto
BEAM_Z = 2.55                # asse delle travi di palma
SLAB1 = 2.88                 # sommita' del tetto di fango
DOOR_W, DOOR_H = 1.30, 1.90  # vano nel muro; luce netta tra gli stipiti 1,0 m
POST = 0.17
WIN = (1.75, 2.10, 0.45)
ZS = [0.0, 1.0, 1.75, 1.9, 2.1, 2.45, WH]
GRID = 0.4
UNIT = 0.8

# ---------------------------------------------------------------- materiali
def img(name):
    p = os.path.join(TEX, name)
    return bpy.data.images.load(p, check_existing=True) if os.path.exists(p) else None

MATS = {}
def material(name, tex=None, tint=(1, 1, 1), rough=.92, scale=1.0, normal=True, emis=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = rough
    b.inputs['Base Color'].default_value = (*tint, 1)
    if tex:
        uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = img(f'{tex}_albedo.jpg') or img(f'{tex}.png')
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
        mix.inputs['Factor'].default_value = 1; mix.inputs['B'].default_value = (*tint, 1)
        nt.links.new(uv.outputs['UV'], t.inputs['Vector']); nt.links.new(t.outputs['Color'], mix.inputs['A'])
        nt.links.new(mix.outputs['Result'], b.inputs['Base Color'])
        nimg = img(f'{tex}_normal.jpg') if normal else None
        if nimg:
            nimg.colorspace_settings.name = 'Non-Color'
            tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = nimg
            nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = .8
            nt.links.new(uv.outputs['UV'], tn.inputs['Vector']); nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
            nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    if emis:
        b.inputs['Emission Color'].default_value = (*emis, 1); b.inputs['Emission Strength'].default_value = 1
    m['uv_scale'] = scale
    MATS[name] = m
    return m

# nomi = materiali del gioco (vedi js/game.js, CASA_MATS); colori dalla palette della guida di stile
material('mattone', 'mudbrick', scale=1.6)
def plaster_over_brick(m):
    nt = m.node_tree; b = nt.nodes['Principled BSDF']; mixb = b.inputs['Base Color'].links[0].from_node
    uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'
    sc = nt.nodes.new('ShaderNodeVectorMath'); sc.operation = 'SCALE'; sc.inputs['Scale'].default_value = 1.6 / 3.0
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img('plaster_albedo.jpg')
    tb = nt.nodes.new('ShaderNodeTexImage'); tb.image = img('mudbrick_albedo.jpg')
    attr = nt.nodes.new('ShaderNodeAttribute'); attr.attribute_name = 'intonaco'
    # fattore = smoothstep(.46, .52, maschera + (luminanza lineare del mattone - .18) * 1.2): l'intonaco cade seguendo i mattoni
    bw = nt.nodes.new('ShaderNodeRGBToBW')
    add = nt.nodes.new('ShaderNodeMath'); add.operation = 'MULTIPLY_ADD'; add.inputs[1].default_value = 1.2; add.inputs[2].default_value = -.22
    add2 = nt.nodes.new('ShaderNodeMath'); add2.operation = 'ADD'
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.interpolation_type = 'SMOOTHSTEP'; mr.inputs['From Min'].default_value = .46; mr.inputs['From Max'].default_value = .52
    tint = nt.nodes.new('ShaderNodeMix'); tint.data_type = 'RGBA'; tint.blend_type = 'MULTIPLY'; tint.inputs['Factor'].default_value = 1
    tint.inputs['B'].default_value = (1.2, .98, .68, 1)
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    L = nt.links.new
    L(uv.outputs['UV'], sc.inputs[0]); L(sc.outputs['Vector'], t.inputs['Vector'])
    L(uv.outputs['UV'], tb.inputs['Vector']); L(tb.outputs['Color'], bw.inputs['Color']); L(bw.outputs['Val'], add.inputs[0])
    L(add.outputs['Value'], add2.inputs[0]); L(attr.outputs['Fac'], add2.inputs[1]); L(add2.outputs['Value'], mr.inputs['Value'])
    L(t.outputs['Color'], tint.inputs['A'])
    L(mr.outputs['Result'], mix.inputs['Factor']); L(mixb.outputs['Result'], mix.inputs['A']); L(tint.outputs['Result'], mix.inputs['B'])
    L(mix.outputs['Result'], b.inputs['Base Color'])
    nmap = [n for n in nt.nodes if n.type == 'NORMAL_MAP'][0]
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'MULTIPLY_ADD'; inv.inputs[1].default_value = -.75; inv.inputs[2].default_value = .85
    L(mr.outputs['Result'], inv.inputs[0]); L(inv.outputs['Value'], nmap.inputs['Strength'])
plaster_over_brick(MATS['mattone'])
material('intonaco_fango', 'mud', tint=(.95, .88, .76), scale=2.0)
material('terra', 'dirt', scale=2.5)
material('legno', 'beam', rough=.8, scale=1.2)
material('palma', 'beam', tint=(.82, .74, .62), rough=.9, scale=1.2)
material('stuoia', 'straw', rough=1, scale=1.5)
material('argilla', 'plaster', tint=(.76, .48, .31), rough=.85, scale=1.0, normal=False)
material('basalto', 'rock', tint=(.42, .40, .38), rough=.8, scale=.8)
material('pietra', 'limestone', tint=(.94, .89, .78), rough=.85, scale=1.5)
material('lana', 'tent', tint=(.9, .8, .7), rough=1, scale=1.0, normal=False)
material('cenere', None, tint=(.22, .2, .19), rough=1)
material('sangue', None, tint=(.10, .01, .008), rough=.35)
material('pelo_capra', 'tent', tint=(.34, .29, .25), rough=1, scale=1.6, normal=False)
material('corda', None, tint=(.42, .33, .2), rough=1)
material('spine', 'beam', tint=(.38, .33, .27), rough=1, scale=.6)
material('sasso', 'rock', tint=(.78, .7, .58), rough=.9, scale=1.2)
# luce delle lampade dietro finestre e fessure, e fuoco del forno: di giorno scuri, di notte accesi (il gioco li accende con la notte)
material('finestra_luce', None, tint=(.08, .06, .045), rough=1, emis=(1, .62, .3))
material('fuoco', None, tint=(.06, .03, .02), rough=1, emis=(1, .42, .12))

# ---------------------------------------------------------------- utilita' bmesh
class Part:
    """Raccoglie geometria con materiale per faccia e UV per faccia (in metri)."""
    def __init__(self): self.bm = bmesh.new(); self.uvl = self.bm.loops.layers.uv.new('UVMap'); self.mats = []
    def mi(self, name):
        if name not in self.mats: self.mats.append(name)
        return self.mats.index(name)
    def face(self, vs, mat, uvs=None):
        f = self.bm.faces.new([self.bm.verts.new(v) for v in vs]); f.material_index = self.mi(mat)
        if uvs:
            for l, uv in zip(f.loops, uvs): l[self.uvl].uv = uv
        return f
    def obj(self, name, coll=None, weld=True):
        bm = self.bm
        if weld: bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for n in self.mats: me.materials.append(MATS[n])
        o = bpy.data.objects.new(name, me); (coll or scn.collection).objects.link(o)
        return o

def lerp(a, b, t): return a + (b - a) * t
def splits(a, b, d=GRID):
    n = max(1, round(abs(b - a) / d)); return [lerp(a, b, i / n) for i in range(n + 1)]

def grid_face(P, mat, o, u, v, us, vs, flip=False):
    """Griglia di quad sul piano o + u*s + v*t (us, vs = liste di coordinate)."""
    for i in range(len(us) - 1):
        for j in range(len(vs) - 1):
            q = [o + u * us[i] + v * vs[j], o + u * us[i + 1] + v * vs[j], o + u * us[i + 1] + v * vs[j + 1], o + u * us[i] + v * vs[j + 1]]
            if flip: q.reverse()
            P.face(q, mat)

def cell_box(P, mat, x0, x1, y0, y1, z0, z1, skip=(), d=GRID):
    X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
    xs, ys, zs = splits(x0, x1, d), splits(y0, y1, d), splits(z0, z1, d)
    O = Vector((0, 0, 0))
    if '-y' not in skip: grid_face(P, mat, O + Y * y0, X, Z, xs, zs)
    if '+y' not in skip: grid_face(P, mat, O + Y * y1, X, Z, xs, zs, True)
    if '-x' not in skip: grid_face(P, mat, O + X * x0, Y, Z, ys, zs, True)
    if '+x' not in skip: grid_face(P, mat, O + X * x1, Y, Z, ys, zs)
    if '-z' not in skip: grid_face(P, mat, O + Z * z0, X, Y, xs, ys, True)
    if '+z' not in skip: grid_face(P, mat, O + Z * z1, X, Y, xs, ys)

def box(P, mat, c, s, d=10.0):
    cell_box(P, mat, c[0] - s[0] / 2, c[0] + s[0] / 2, c[1] - s[1] / 2, c[1] + s[1] / 2, c[2] - s[2] / 2, c[2] + s[2] / 2, d=d)

def wall_piece(L, holes=(), H=WH, closed_ends=False):
    """Pezzo di muro lungo L (asse X), spesso T, alto H; holes = (x0, x1, z0, z1). Teste aperte per saldarsi ai vicini."""
    P = Part()
    xs = sorted({-L / 2, L / 2, *[h[0] for h in holes], *[h[1] for h in holes]})
    zs = sorted({z for z in ZS if z < H - .05} | {H} | {h[2] for h in holes} | {h[3] for h in holes})
    def solid(i, k):
        cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[k] + zs[k + 1]) / 2
        return not any(h[0] < cx < h[1] and h[2] < cz < h[3] for h in holes)
    for i in range(len(xs) - 1):
        for k in range(len(zs) - 1):
            if not solid(i, k): continue
            sk = set()
            if i > 0 and solid(i - 1, k): sk.add('-x')
            if i < len(xs) - 2 and solid(i + 1, k): sk.add('+x')
            if k > 0 and solid(i, k - 1): sk.add('-z')
            if k < len(zs) - 2 and solid(i, k + 1): sk.add('+z')
            if k == 0: sk.add('-z')
            if not closed_ends and i == 0: sk.add('-x')
            if not closed_ends and i == len(xs) - 2: sk.add('+x')
            cell_box(P, 'mattone', xs[i], xs[i + 1], -T / 2, T / 2, zs[k], zs[k + 1], sk)
    return P

def corner_piece(open_sides, H=WH):
    P = Part(); zs = sorted({z for z in ZS if z < H - .05} | {H})
    for k in range(len(zs) - 1):
        sk = set(open_sides)
        if k > 0: sk.add('-z')
        if k == 0: sk.add('-z')
        if k < len(zs) - 2: sk.add('+z')
        cell_box(P, 'mattone', -T / 2, T / 2, -T / 2, T / 2, zs[k], zs[k + 1], sk)
    return P

def merge(dest, src, M=Matrix()):
    for f in src.bm.faces:
        uvs = [tuple(l[src.uvl].uv) for l in f.loops]
        dest.face([M @ v.co for v in f.verts], src.mats[f.material_index], uvs if any(u != (0, 0) for u in uvs) else None)
    src.bm.free()

def log(P, mat, a, b, r0, r1, seg=10, rings=8, wob=.03, tex=1.2, seed=0):
    a, b = Vector(a), Vector(b); ax = (b - a); L = ax.length; ax.normalize()
    up = Vector((0, 0, 1)) if abs(ax.z) < .9 else Vector((1, 0, 0))
    u = ax.cross(up).normalized(); w = ax.cross(u).normalized()
    ring = []
    for k in range(rings + 1):
        t = k / rings; r = lerp(r0, r1, t)
        off = (u * noise.noise(Vector((t * 2, seed, 0))) + w * noise.noise(Vector((t * 2, seed, 5)))) * wob
        c = a + ax * (L * t) + off
        ring.append([c + (u * math.cos(2 * math.pi * i / seg) + w * math.sin(2 * math.pi * i / seg)) * r * (1 + .06 * noise.noise(Vector((i, k, seed)))) for i in range(seg)])
    circ = 2 * math.pi * (r0 + r1) / 2
    for k in range(rings):
        for i in range(seg):
            j = (i + 1) % seg
            q = [ring[k][i], ring[k][j], ring[k + 1][j], ring[k + 1][i]]
            uvs = [(i / seg * circ / tex, -k / rings * L / tex), ((i + 1) / seg * circ / tex, -k / rings * L / tex),
                   ((i + 1) / seg * circ / tex, -(k + 1) / rings * L / tex), (i / seg * circ / tex, -(k + 1) / rings * L / tex)]
            P.face(q, mat, uvs)
    for k, rev in ((0, True), (rings, False)):
        vs = ring[k][::-1] if rev else ring[k]
        P.face(vs, mat, [(.5 + .4 * math.cos(2 * math.pi * i / seg), .5 + .4 * math.sin(2 * math.pi * i / seg)) for i in range(seg)][::(-1 if rev else 1)])

def lathe(P, mat, prof, c, seg=20, tex=1.0, sx=1, sy=1, deform=None, cap_top=False):
    c = Vector(c); rings = []
    for (r, z) in prof:
        rr = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            p = Vector((math.cos(a) * r * sx, math.sin(a) * r * sy, z))
            if deform: p = deform(p, a, r, z)
            rr.append(c + p)
        rings.append(rr)
    lens = [0]
    for k in range(1, len(prof)): lens.append(lens[-1] + math.hypot(prof[k][0] - prof[k - 1][0], prof[k][1] - prof[k - 1][1]))
    circ = 2 * math.pi * max(p[0] for p in prof)
    for k in range(len(prof) - 1):
        for i in range(seg):
            j = (i + 1) % seg; ui, uj = i / seg * circ / tex, (i + 1) / seg * circ / tex
            P.face([rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]], mat,
                   [(ui, -lens[k] / tex), (uj, -lens[k] / tex), (uj, -lens[k + 1] / tex), (ui, -lens[k + 1] / tex)])
    if prof[0][0] > 1e-3: P.face(rings[0][::-1], mat, [(.5, .5)] * seg)
    if cap_top and prof[-1][0] > 1e-3: P.face(rings[-1], mat, [(.5, .5)] * seg)

def handles(P, mat, c, z, r, size=.06, thick=.018):
    for s in (-1, 1):
        a = Vector(c) + Vector((s * r, 0, z))
        log(P, mat, a + Vector((0, 0, size)), a + Vector((s * size, 0, size * .3)), thick, thick, seg=6, rings=3, wob=0)
        log(P, mat, a + Vector((s * size, 0, size * .3)), a + Vector((0, 0, -size * .4)), thick, thick, seg=6, rings=3, wob=0)

def rock(P, mat, c, s, seed, sub=2):
    tmp = bmesh.new(); bmesh.ops.create_icosphere(tmp, subdivisions=sub, radius=1)
    for v in tmp.verts:
        p = v.co.copy(); k = 1 + .22 * noise.noise(p * 1.6 + Vector((seed, seed * 2, 0)))
        v.co = Vector(c) + Vector((p.x * s[0], p.y * s[1], p.z * s[2])) * k
    for f in tmp.faces: P.face([v.co.copy() for v in f.verts], mat)
    tmp.free()

def plaster_mask(p):
    m = .74 + .45 * noise.noise(p * .8 + Vector((11, 2, 5))) + .25 * noise.noise(p * 2.2)
    m -= .6 * max(0, 1 - p.z / .8)                 # schizzi di pioggia e sfregamenti alla base
    m += .3 * max(0, (p.z - 2.3) / 1.0)            # il parapetto si rifa' spesso
    return max(0, min(1, m))

def box_uv(o):
    """UV0 a scala reale (proiezione a cubo) per le facce senza UV proprie. V invertita per il gioco."""
    me = o.data; bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv['UVMap']; boxl = bm.faces.layers.int.get('box')
    for f in bm.faces:
        sc = MATS[o.material_slots[f.material_index].material.name]['uv_scale']
        if boxl is None or f[boxl]:
            n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                p = l.vert.co
                u, v = ((p.y, p.z), (p.x, p.z), (p.x, p.y))[ax]
                l[uvl].uv = (u / sc, -v / sc)
    bm.to_mesh(me); bm.free()

def finalize(P, name, coll=None, weld=True):
    boxl = P.bm.faces.layers.int.get('box') or P.bm.faces.layers.int.new('box')
    for f in P.bm.faces:
        f[boxl] = 1 if all(l[P.uvl].uv.length == 0 for l in f.loops) else 0
    o = P.obj(name, coll, weld=weld)
    box_uv(o)
    ca = o.data.color_attributes.new('intonaco', 'FLOAT_COLOR', 'POINT')
    for i, v in enumerate(o.data.vertices):
        m = plaster_mask(v.co); ca.data[i].color = (m, m, m, 1)
    for p in o.data.polygons: p.use_smooth = True
    if hasattr(o.data, 'set_sharp_from_angle'): o.data.set_sharp_from_angle(angle=math.radians(40))
    return o

def roughen(P, amp=(.008, .013), top=WH):
    """Irregolarita' del fango (rumore in coordinate del mondo, cosi' i pezzi saldati restano continui)."""
    bmesh.ops.remove_doubles(P.bm, verts=P.bm.verts, dist=1e-4); P.bm.normal_update()
    for v in P.bm.verts:
        p = v.co; a = amp[0] * noise.noise(p * 2.7) + amp[1] * noise.noise(p * .55 + Vector((3, 1, 7)))
        n = v.normal.copy(); n.z *= .3
        if p.z < .01: n.z = 0
        v.co = p + n * a
