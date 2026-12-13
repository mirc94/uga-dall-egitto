# Fuga dall'Egitto - casa israelita di Gosen (enigmi 7 e 8), modello pilota.
# Uso:  python3 casa_israelita.py [--bake] [--samples N] [--res N]
# Unita: metri, Z in alto. Il fronte (porta) guarda verso -Y.
# Nel gioco: x_gioco = 18 + x, z_gioco = -y.
import bpy, bmesh, math, random, os, sys
from mathutils import Vector, noise, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TEX = os.path.join(REPO, 'tex')
ARGS = sys.argv
BAKE = '--bake' in ARGS
def arg(n, d):
    return int(ARGS[ARGS.index(n) + 1]) if n in ARGS else d
SAMPLES, RES = arg('--samples', 96), arg('--res', 1024)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.unit_settings.system = 'METRIC'; scn.unit_settings.scale_length = 1.0

# ---------------------------------------------------------------- misure
OX, OY = 4.0, 3.2            # meta' ingombro esterno (8 x 6,4 m)
T = 0.4                      # spessore dei muri
IX, IY = OX - T, OY - T      # meta' interno (7,2 x 5,6 m)
WH = 3.25                    # muro fino in cima al parapetto
BEAM_Z = 2.55                # asse delle travi di palma (fondo 2,45 m)
SLAB0, SLAB1 = 2.70, 2.88    # strato di fango del tetto
DOOR_W, DOOR_H = 1.30, 1.90  # vano nel muro; luce netta tra gli stipiti 1,0 m
POST = 0.17
WIN = (1.75, 2.10, 0.45)     # finestre: davanzale, sommita', larghezza
ZS = [0.0, 1.0, 1.75, 1.9, 2.1, 2.45, WH]   # livelli comuni a tutti i pezzi del kit
GRID = 0.4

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

# ---------------------------------------------------------------- KIT DI MURI
# Ogni pezzo e' lungo L lungo X, spesso T lungo Y, con origine al centro della base.
# Le teste sono aperte, cosi' i pezzi affiancati si saldano senza giunti; i livelli ZS sono comuni.
def wall_piece(L, holes=(), closed_ends=False):
    """holes: lista di (x0, x1, z0, z1) relativi al centro del pezzo."""
    P = Part()
    xs = sorted({-L / 2, L / 2, *[h[0] for h in holes], *[h[1] for h in holes]})
    zs = sorted(set(ZS) | {h[2] for h in holes} | {h[3] for h in holes})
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

KIT = bpy.data.collections.new('Kit_muri'); scn.collection.children.link(KIT)
HOUSE = bpy.data.collections.new('Casa_Gosen'); scn.collection.children.link(HOUSE)
win_hole = [(-WIN[2] / 2, WIN[2] / 2, WIN[0], WIN[1])]
door_hole = [(-DOOR_W / 2, DOOR_W / 2, 0, DOOR_H)]
KIT_PIECES = {
    'kit_muro_080': lambda: wall_piece(.8),
    'kit_muro_finestra_080': lambda: wall_piece(.8, win_hole),
    'kit_muro_porta_240': lambda: wall_piece(2.4, door_hole),
}
def corner_piece(open_sides):
    P = Part()
    zs = ZS
    for k in range(len(zs) - 1):
        sk = set(open_sides) | ({'-z'} if k == 0 else set())
        if k > 0: sk.add('-z')
        if k < len(zs) - 2: sk.add('+z')
        cell_box(P, 'mattone', -T / 2, T / 2, -T / 2, T / 2, zs[k], zs[k + 1], sk)
    return P

# pezzi del kit come oggetti di riferimento (da riusare per altre case), spostati di lato
for i, (n, f) in enumerate(KIT_PIECES.items()):
    o = f().obj(n, KIT); o.location = (-14 + i * 3.2, 12, 0)
o = corner_piece(()).obj('kit_angolo', KIT); o.location = (-4.5, 12, 0)

# assemblaggio della casa dai pezzi del kit (fronte -Y: porta; retro +Y: due finestre; destra +X: una finestra)
def place(P_src_fn, loc, rot, dest):
    P = P_src_fn(); M = Matrix.Translation(loc) @ Matrix.Rotation(rot, 4, 'Z')
    for v in P.bm.verts: v.co = M @ v.co
    # copia nel Part di destinazione
    for f in P.bm.faces:
        dest.face([v.co.copy() for v in f.verts], P.mats[f.material_index])
    P.bm.free()

W = Part()
unit = .8; n_x, n_y = round(2 * IX / unit), round(2 * IY / unit)   # 9 e 7 moduli
def run(seq, start, step_dir, y_off, rot):
    pos = start
    for key in seq:
        L = 2.4 if 'porta' in key else .8
        c = pos + step_dir * (L / 2)
        place(KIT_PIECES[key], c + y_off, rot, W); pos = pos + step_dir * L
# fronte: 3 moduli + porta (3 moduli) + 3 moduli
run(['kit_muro_080'] * 3 + ['kit_muro_porta_240'] + ['kit_muro_080'] * 3, Vector((-IX, 0, 0)), Vector((1, 0, 0)), Vector((0, -OY + T / 2, 0)), 0)
back = ['kit_muro_080'] * 9; back[2] = back[6] = 'kit_muro_finestra_080'
run(back, Vector((-IX, 0, 0)), Vector((1, 0, 0)), Vector((0, OY - T / 2, 0)), 0)
run(['kit_muro_080'] * 7, Vector((0, -IY, 0)), Vector((0, 1, 0)), Vector((-OX + T / 2, 0, 0)), math.pi / 2)
right = ['kit_muro_080'] * 7; right[2] = 'kit_muro_finestra_080'
run(right, Vector((0, -IY, 0)), Vector((0, 1, 0)), Vector((OX - T / 2, 0, 0)), math.pi / 2)
for sx in (-1, 1):
    for sy in (-1, 1):
        op = ['+x' if sx < 0 else '-x', '+y' if sy < 0 else '-y']
        place(lambda: corner_piece(op), Vector((sx * (OX - T / 2), sy * (OY - T / 2), 0)), 0, W)

# saldatura, materiale interno/esterno, irregolarita' del fango
bmesh.ops.remove_doubles(W.bm, verts=W.bm.verts, dist=1e-4)
iplast = W.mi('intonaco_fango')
for f in W.bm.faces:
    c, n = f.calc_center_median(), f.normal
    if abs(n.z) < .5 and abs(c.x) < IX + .01 and abs(c.y) < IY + .01: f.material_index = iplast
W.bm.normal_update()
for v in W.bm.verts:
    p = v.co
    amp = .008 * noise.noise(p * 2.7) + .013 * noise.noise(p * .55 + Vector((3, 1, 7)))
    nrm = v.normal.copy(); nrm.z *= .3
    if p.z < .01: nrm.z = 0
    v.co = p + nrm * amp
# sommita' del parapetto leggermente arrotondata e consumata
for v in W.bm.verts:
    if v.co.z > WH - .01: v.co.z -= .03 + .03 * max(0, noise.noise(v.co * 1.3))

# intonaco di fango sull'esterno, consumato in basso e a chiazze: maschera nell'attributo colore 'intonaco'
def plaster_mask(p):
    m = .74 + .45 * noise.noise(p * .8 + Vector((11, 2, 5))) + .25 * noise.noise(p * 2.2)
    m -= .6 * max(0, 1 - p.z / .8)                 # schizzi di pioggia e sfregamenti alla base
    m += .3 * max(0, (p.z - 2.3) / 1.0)            # il parapetto si rifa' spesso
    return max(0, min(1, m))

# ---------------------------------------------------------------- porta: soglia, stipiti, architrave (Esodo 12:7, 22)
D = Part()
fy = -OY - .015                                   # faccia esterna, 1,5 cm in fuori dal muro
box(D, 'pietra', (0, -OY + .2, .03), (DOOR_W + .1, .46, .06))
for s in (-1, 1):
    x = s * (DOOR_W / 2 - POST / 2 + .005)
    cell_box(D, 'legno', x - POST / 2, x + POST / 2, fy, fy + .27, .06, DOOR_H - .01, d=.4)
cell_box(D, 'legno', -.9, .9, fy, fy + .3, DOOR_H - .01, DOOR_H + .24, d=.4)
# finestre: piccolo architrave e grata di legno
for (cx, cy, rot) in [(-1.6, OY - T / 2, 0), (1.6, OY - T / 2, 0), (OX - T / 2, -.8, math.pi / 2)]:
    M = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(rot, 4, 'Z')
    tmp = Part()
    cell_box(tmp, 'legno', -.38, .38, -.21, .21, WIN[1] - .005, WIN[1] + .1, d=.4)
    for bx_ in (-.12, 0, .12):
        cell_box(tmp, 'legno', bx_ - .018, bx_ + .018, -.02, .02, WIN[0] - .02, WIN[1] + .02, d=.4)
    for v in tmp.bm.verts: v.co = M @ v.co
    for f in tmp.bm.faces: D.face([v.co.copy() for v in f.verts], tmp.mats[f.material_index])
    tmp.bm.free()

# ---------------------------------------------------------------- tetto: travi di palma, travicelli, stuoia, fango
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

R = Part()
xs_beam = [lerp(-IX + .3, IX - .3, i / 9) for i in range(10)]
for i, x in enumerate(xs_beam):
    log(R, 'palma', (x, -OY - .22, BEAM_Z + .01 * noise.noise(Vector((i, 1, 1)))), (x, OY + .22, BEAM_Z), .105, .095, seed=i, wob=.025)
for j, y in enumerate(splits(-IY + .08, IY - .08, .16)):
    log(R, 'palma', (-IX - .05, y, BEAM_Z + .125), (IX + .05, y, BEAM_Z + .125), .026, .022, seg=5, rings=6, wob=.012, seed=40 + j)
# stuoia di canne/foglie di palma vista dal basso e strato di fango vista dall'alto
grid_face(R, 'stuoia', Vector((0, 0, SLAB0 + .002)), Vector((1, 0, 0)), Vector((0, 1, 0)), splits(-IX, IX, .8), splits(-IY, IY, .8), True)
cell_box(R, 'intonaco_fango', -IX, IX, -IY, IY, SLAB0 + .004, SLAB1, skip={'-z', '-x', '+x', '-y', '+y'}, d=.8)
# grondaia di legno sul fronte destro
log(R, 'legno', (2.9, -OY + .1, SLAB1 + .02), (2.9, -OY - .45, SLAB1 - .03), .05, .045, seg=6, rings=2, wob=0)

# ---------------------------------------------------------------- interno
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

I = Part()
# pavimento di terra battuta
grid_face(I, 'terra', Vector((0, 0, .02)), Vector((1, 0, 0)), Vector((0, 1, 0)), splits(-IX, IX, .6), splits(-IY, IY, .6))
# panca di fango (mastaba) lungo il muro sinistro, con stuoie arrotolate e coperte di lana
cell_box(I, 'intonaco_fango', -IX, -IX + .6, -.4, IY, 0, .45, skip={'-z', '-x', '+y'}, d=.4)
log(I, 'stuoia', (-IX + .3, 1.2, .58), (-IX + .3, 2.05, .58), .13, .13, seg=12, rings=3, wob=.005)
log(I, 'stuoia', (-IX + .3, 2.1, .56), (-IX + .3, 2.7, .56), .11, .11, seg=12, rings=3, wob=.005)
for k, (y, h) in enumerate([(.1, .10), (.55, .07)]):
    cell_box(I, 'lana', -IX + .05, -IX + .56, y, y + .4, .45, .45 + h, skip={'-z'}, d=.2)
# tavola bassa: piano di tavole e due cavalletti (al centro della luce della lampada)
TY = 1.6
for k in range(4):
    x0 = -.95 + k * .475
    cell_box(I, 'legno', x0 + .005, x0 + .47, TY - .5, TY + .5, .37, .42, d=.5)
for s in (-1, 1):
    cell_box(I, 'legno', s * .75 - .06, s * .75 + .06, TY - .42, TY + .42, .03, .37, d=.5)
# stuoie ai lati della tavola
for s in (-1, 1):
    cell_box(I, 'stuoia', s * 1.6 - .6, s * 1.6 + .6, TY - .4, TY + .4, .02, .035, skip={'-z'}, d=.4)
# lucerna d'argilla con beccuccio pizzicato, rivolto verso la porta (-Y)
def pinch(p, a, r, z):
    k = max(0, math.cos(a + math.pi / 2)) ** 6          # verso -Y
    if z > .02: p = Vector((p.x * (1 - .6 * k), p.y * (1 + .7 * k), p.z))
    return p
LAMP = Vector((.1, 1.25, .42))
lathe(I, 'argilla', [(.0, 0), (.045, .002), (.07, .018), (.078, .034), (.072, .04), (.06, .03), (.03, .022), (.0, .02)], LAMP, seg=24, deform=pinch, tex=.3)
FLAME = LAMP + Vector((0, -.1, .1))
# giare da conserva nell'angolo in fondo a destra, con anse
jar_prof = [(0, 0), (.09, .01), (.18, .12), (.22, .32), (.2, .5), (.13, .6), (.085, .64), (.09, .7), (.1, .72), (.085, .72)]
for k, (x, y, s) in enumerate([(2.75, 2.35, 1.0), (3.25, 2.3, .92), (3.25, 1.75, .85)]):
    lathe(I, 'argilla', [(r * s, z * s) for r, z in jar_prof], (x, y, .02), seg=20, tex=.8)
    handles(I, 'argilla', (x, y, .02), .55 * s, .14 * s)
# brocca dell'acqua su un anello di paglia, accanto alla porta; ciotola per attingere
log(I, 'stuoia', (-1.0 - .12, -2.35, .05), (-1.0 + .12, -2.35, .05), .035, .035, seg=8, rings=2, wob=0)
lathe(I, 'argilla', [(0, .03), (.12, .05), (.19, .2), (.18, .38), (.1, .5), (.07, .56), (.09, .6), (.075, .6)], (-1.0, -2.35, .02), seg=20, tex=.8)
handles(I, 'argilla', (-1.0, -2.35, .02), .42, .13, size=.05)
lathe(I, 'argilla', [(0, 0), (.04, .002), (.075, .03), (.085, .06), (.08, .06), (.065, .035), (0, .012)], (-.68, -2.35, .02), seg=16, tex=.3)
# mensola sul muro di fondo con ciotole e una brocchetta
cell_box(I, 'legno', -.6, .6, IY - .22, IY - .01, 1.42, 1.47, d=.4)
for s in (-.45, .45): log(I, 'legno', (s, IY + .05, 1.4), (s, IY - .2, 1.4), .025, .022, seg=6, rings=2, wob=0)
for k, x in enumerate((-.35, -.05)):
    lathe(I, 'argilla', [(0, 0), (.05, .003), (.09, .04), (.1, .07), (.093, .07), (.08, .04), (0, .015)], (x, IY - .11, 1.47), seg=16, tex=.3)
lathe(I, 'argilla', [(0, 0), (.04, .005), (.06, .06), (.05, .12), (.025, .16), (.03, .19), (.026, .19)], (.3, IY - .11, 1.47), seg=14, tex=.3)
# macina a sella in basalto (pietra inferiore concava + pestello)
q = Part()
cell_box(q, 'basalto', -.34, .34, -.17, .17, 0, .14, d=.085)
for v in q.bm.verts:
    if v.co.z > .1:
        v.co.z -= .045 * (1 - (v.co.x / .34) ** 2) * (1 - (v.co.y / .2) ** 2)
    v.co += Vector((noise.noise(v.co * 8), noise.noise(v.co * 8 + Vector((4, 4, 4))), noise.noise(v.co * 8 + Vector((9, 1, 2))))) * .012
QX, QY = IX - .45, .25
for f in q.bm.faces:
    I.face([Vector((QX + v.co.y, QY + v.co.x, v.co.z + .02)) for v in f.verts], 'basalto')
q.bm.free()
rock(I, 'basalto', (QX + .02, QY + .05, .17), (.075, .16, .045), 3)
cell_box(I, 'stuoia', QX - .9, QX - .3, QY - .35, QY + .35, .02, .033, skip={'-z'}, d=.35)
# focolare: anello di pietre, cenere, tizzoni spenti (l'agnello arrostito, Esodo 12:8, 9)
HX, HY = 2.6, -1.75
for k in range(10):
    a = 2 * math.pi * k / 10
    rock(I, 'pietra', (HX + math.cos(a) * .36, HY + math.sin(a) * .36, .07), (.09, .08, .07), 20 + k, sub=1)
lathe(I, 'cenere', [(0, .045), (.3, .035), (.33, .02)], (HX, HY, 0), seg=16, cap_top=False)
for k in range(4):
    a = k * 1.3
    log(I, 'cenere', (HX + math.cos(a) * .25, HY + math.sin(a) * .25, .06), (HX - math.cos(a) * .05, HY - math.sin(a) * .05, .09), .022, .016, seg=6, rings=2, wob=.005)

# ---------------------------------------------------------------- esterno: scala a pioli sul fianco destro
for s in (-.24, .24):
    log(I, 'legno', (OX + .75, -1.3 + s, 0), (OX + .1, -1.3 + s, WH + .35), .035, .03, seg=6, rings=4, wob=.01)
for k in range(1, 9):
    t = k / 9.3; x = lerp(OX + .75, OX + .1, t); z = lerp(0, WH + .35, t)
    log(I, 'legno', (x, -1.3 - .27, z), (x, -1.3 + .27, z), .018, .018, seg=5, rings=2, wob=0)

# forno di argilla (tannur) accanto all'angolo sinistro del fronte, e una catasta di legna
TX, TY_ = -OX + .9, -OY - 1.3
lathe(I, 'argilla', [(.46, 0), (.47, .15), (.43, .38), (.33, .55), (.2, .64), (.16, .66), (.13, .66), (.12, .6)], (TX, TY_, 0), seg=18, tex=.8)
cell_box(I, 'cenere', TX - .02, TX + .02, TY_ - .47, TY_ - .44, .05, .3, d=.4)
for k in range(9):
    z = .06 + (k // 3) * .1; y = -.5 + (k % 3) * .22 + (k // 3) * .05
    log(I, 'legno', (OX + .25, y - .15, z), (OX + .85, y - .25, z + .02), .045, .04, seg=6, rings=2, wob=.01, seed=60 + k)

# ---------------------------------------------------------------- battente della porta (oggetto a parte, perno sul lato sinistro)
DP = Part()
clear = DOOR_W - 2 * POST                      # luce netta 1,0 m
leaf_w, leaf_h = clear + .1, DOOR_H - .08
py0 = fy + .27                                  # dietro agli stipiti
for k in range(4):
    x0 = k * leaf_w / 4
    cell_box(DP, 'legno', x0 + .004, x0 + leaf_w / 4 - .004, 0, .05, .07, .07 + leaf_h - .01 * (k % 2), d=.5)
for z in (.45, leaf_h - .25):
    cell_box(DP, 'legno', .05, leaf_w - .05, .05, .085, z, z + .12, d=.5)
log(DP, 'legno', (.03, .025, .02), (.03, .025, leaf_h + .1), .03, .03, seg=6, rings=2, wob=0)   # perno di legno
HINGE = Vector((-clear / 2 - .05, py0, 0))

# ---------------------------------------------------------------- sangue sull'architrave e sugli stipiti (nascosto finche' l'enigma 7 non e' risolto)
S = Part()
def smear(c, rx, rz, seed, n=14):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        k = .75 + .35 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, seed)))
        pts.append(Vector((c[0] + math.cos(a) * rx * k, fy - .004, c[1] + math.sin(a) * rz * k)))
    S.face(pts[::-1], 'sangue', [(0, 0)] * n)
xl = DOOR_W / 2 - POST / 2 + .005
for (x, z, rx, rz, sd) in [(-.45, 2.02, .16, .07, 1), (.05, 2.0, .2, .08, 2), (.5, 2.03, .13, .06, 3),
                           (-xl, 1.55, .055, .22, 4), (-xl, .95, .05, .12, 5), (xl, 1.35, .055, .2, 6), (xl, 1.75, .05, .1, 7)]:
    smear((x, z), rx, rz, sd)

# ---------------------------------------------------------------- oggetti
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

for P in (W, D, R, I, DP, S):
    P.bm.faces.layers.int.verify()
# il layer 'box' va creato prima di scrivere: ricostruiamo i flag
def finalize(P, name, coll):
    boxl = P.bm.faces.layers.int.get('box') or P.bm.faces.layers.int.new('box')
    uvl = P.uvl
    for f in P.bm.faces:
        f[boxl] = 1 if all(l[uvl].uv.length == 0 for l in f.loops) else 0
    o = P.obj(name, coll, weld=(name != 'sangue'))
    box_uv(o)
    ca = o.data.color_attributes.new('intonaco', 'FLOAT_COLOR', 'POINT')
    for i, v in enumerate(o.data.vertices):
        m = plaster_mask(v.co); ca.data[i].color = (m, m, m, 1)
    for p in o.data.polygons: p.use_smooth = True
    return o

# Part.face con uvs=None segna 'box' tramite UV nulle; correggiamo la funzione face
objs = {}
objs['muri'] = finalize(W, 'casa_muri', HOUSE)
objs['porta_telaio'] = finalize(D, 'casa_porta_telaio', HOUSE)
objs['tetto'] = finalize(R, 'casa_tetto', HOUSE)
objs['interno'] = finalize(I, 'casa_interno', HOUSE)
door = finalize(DP, 'porta', HOUSE)
blood = finalize(S, 'sangue', HOUSE)
# ombreggiatura morbida con spigoli netti oltre 40 gradi
for o in [*objs.values(), door]:
    if hasattr(o.data, 'set_sharp_from_angle'): o.data.set_sharp_from_angle(angle=math.radians(40))
# porta: la geometria e' gia' costruita attorno al perno
door.location = HINGE

fl = bpy.data.objects.new('fiamma', None); fl.location = FLAME; HOUSE.objects.link(fl)

# unione delle parti fisse in un solo oggetto con un'unica lightmap
bpy.ops.object.select_all(action='DESELECT')
for o in objs.values(): o.select_set(True)
bpy.context.view_layer.objects.active = objs['muri']
bpy.ops.object.join()
casa = bpy.context.view_layer.objects.active; casa.name = 'casa'
casa.data.name = 'casa'

# seconda UV per la luce precalcolata
uv2 = casa.data.uv_layers.new(name='lightmap'); casa.data.uv_layers.active = uv2
bpy.ops.object.select_all(action='DESELECT'); casa.select_set(True); bpy.context.view_layer.objects.active = casa
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=.004, area_weight=0, scale_to_bounds=False)
bpy.ops.uv.pack_islands(margin=.003, rotate=True)
bpy.ops.object.mode_set(mode='OBJECT')
casa.data.uv_layers['UVMap'].active_render = True

tris = sum(len(p.vertices) - 2 for p in casa.data.polygons)
print('triangoli casa:', tris, ' porta:', sum(len(p.vertices) - 2 for p in door.data.polygons))

# ---------------------------------------------------------------- manichino di riferimento 1,70 m (guida di stile)
bpy.ops.mesh.primitive_cylinder_add(radius=.22, depth=1.70, location=(-1.6, -.4, .85))
man = bpy.context.active_object; man.name = 'manichino_170'; man.display_type = 'WIRE'
man.hide_render = True

# ---------------------------------------------------------------- luce: giorno e notte
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'
scn.cycles.samples = SAMPLES; scn.cycles.max_bounces = 6; scn.cycles.diffuse_bounces = 4
scn.cycles.use_denoising = False
world = bpy.data.worlds.new('cielo'); scn.world = world; world.use_nodes = True
bg = world.node_tree.nodes['Background']

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0)); ground = bpy.context.active_object; ground.name = 'terreno_bake'
gm = bpy.data.materials.new('sabbia_bake'); gm.use_nodes = True
gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.55, .45, .32, 1)
gm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1
ground.data.materials.append(gm)

def sun_obj(name, el, az, strength, color):
    l = bpy.data.lights.new(name, 'SUN'); l.energy = strength; l.color = color; l.angle = math.radians(1.2)
    o = bpy.data.objects.new(name, l); scn.collection.objects.link(o)
    # stesse direzioni del gioco: azimut misurato come in game.js (lAz), convertito in assi Blender
    e, a = math.radians(el), math.radians(az)
    d_game = Vector((math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)))
    d = Vector((d_game.x, -d_game.z, d_game.y))
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    return o
SUN_DAY = sun_obj('sole', 50, 200, 11.0, (1, .95, .87))
MOON = sun_obj('luna', 32, 100, .35, (.66, .74, .9))
lampL = bpy.data.lights.new('lucerna', 'POINT'); lampL.energy = 300; lampL.color = (1, .69, .38); lampL.shadow_soft_size = .02
LAMPO = bpy.data.objects.new('lucerna', lampL); LAMPO.location = FLAME; scn.collection.objects.link(LAMPO)

def setup(phase):
    day = phase == 'day'
    SUN_DAY.hide_render = not day; MOON.hide_render = day; LAMPO.hide_render = day
    bg.inputs['Color'].default_value = (.81, .88, .93, 1) if day else (.23, .3, .47, 1)
    bg.inputs['Strength'].default_value = 1.0 if day else .05
    door.rotation_euler = (0, 0, 0 if day else 1.6)
    blood.hide_render = True

out_dir = os.path.join(HERE, 'bake'); os.makedirs(out_dir, exist_ok=True)
def bake_pass(name, filt):
    im = bpy.data.images.new(name, RES, RES, float_buffer=True, alpha=False)
    for slot in casa.material_slots:
        nt = slot.material.node_tree
        n = nt.nodes.get('LM') or nt.nodes.new('ShaderNodeTexImage'); n.name = 'LM'; n.image = im
        u = nt.nodes.get('LMUV') or nt.nodes.new('ShaderNodeUVMap'); u.name = 'LMUV'; u.uv_map = 'lightmap'
        nt.links.new(u.outputs['UV'], n.inputs['Vector'])
        nt.nodes.active = n
    bpy.ops.object.select_all(action='DESELECT'); casa.select_set(True); bpy.context.view_layer.objects.active = casa
    import time; t0 = time.time()
    bpy.ops.object.bake(type='DIFFUSE', pass_filter=filt, margin=6, use_clear=True)
    print('bake', name, round(time.time() - t0, 1), 's')
    import numpy as np
    return np.array(im.pixels[:], dtype=np.float32).reshape(RES, RES, 4)[::-1, :, :3]

def bake(phase):
    """Luce che il gioco non calcola da solo: cielo (diretto + rimbalzi) e rimbalzi di sole, luna e lucerna.
    Il sole/luna e la lucerna in diretta restano luci dinamiche del gioco, con le loro ombre."""
    import numpy as np
    setup(phase)
    strength = bg.inputs['Strength'].default_value
    lights = [o for o in (SUN_DAY, MOON, LAMPO) if not o.hide_render]
    for o in lights: o.hide_render = True
    sky = bake_pass(f'lm_{phase}_cielo', {'DIRECT', 'INDIRECT'})
    for o in lights: o.hide_render = False
    bg.inputs['Strength'].default_value = 0
    scn.cycles.samples = SAMPLES * (4 if phase == 'night' else 1)   # i rimbalzi della lucerna sono i piu' rumorosi
    bounce = bake_pass(f'lm_{phase}_rimbalzi', {'INDIRECT'})
    scn.cycles.samples = SAMPLES
    bg.inputs['Strength'].default_value = strength
    np.save(os.path.join(out_dir, f'lm_{phase}.npy'), sky + bounce)

if BAKE:
    bake('day'); bake('night')
setup('day')

# ---------------------------------------------------------------- export glTF (geometria + UV; le texture le fornisce il gioco)
bpy.ops.object.select_all(action='DESELECT')
for o in (casa, door, blood, fl): o.select_set(True)
blood.hide_render = False
glb = os.path.join(HERE, 'casa_israelita_raw.glb')
bpy.ops.export_scene.gltf(filepath=glb, use_selection=True, export_format='GLB', export_image_format='NONE',
                          export_texcoords=True, export_normals=True, export_apply=True, export_yup=True,
                          export_materials='EXPORT', export_extras=False, export_vertex_color='ACTIVE')
# stato finale del file .blend
door.rotation_euler = (0, 0, 0)
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'casa_israelita.blend'), relative_remap=True)
print('fatto')
