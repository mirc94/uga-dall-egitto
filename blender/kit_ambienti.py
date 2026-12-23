# Fuga dall'Egitto - kit modulare di ambienti e varianti composte per Gosen, il cantiere e gli accampamenti.
# Uso:  python3 kit_ambienti.py [--bake] [--res 2048] [--samples 48]
# Esporta  models/env/kit_ambienti.glb (grezzo: blender/kit_ambienti_raw.glb) e l'occlusione precalcolata
# blender/bake/kit_ao.npy -> models/env/kit_ambienti_ao.webp (vedi in fondo).
import bpy, sys, os, math, random
bpy.ops.wm.read_factory_settings(use_empty=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit_lib import *
from mathutils import Vector, Matrix, noise
from esporta_lib import crea_lod, esporta

ARGS = sys.argv
def arg(n, d): return int(ARGS[ARGS.index(n) + 1]) if n in ARGS else d
BAKE, RES, SAMPLES = '--bake' in ARGS, arg('--res', 2048), arg('--samples', 48)
random.seed(11)
KIT = bpy.data.collections.new('Kit'); scn.collection.children.link(KIT)
VAR = bpy.data.collections.new('Varianti'); scn.collection.children.link(VAR)
Z = Vector((0, 0, 1))

# =============================================================== PEZZI DEL KIT
win_hole = [(-WIN[2] / 2, WIN[2] / 2, WIN[0], WIN[1])]
door_hole = [(-DOOR_W / 2, DOOR_W / 2, 0, DOOR_H)]

def shell(nx, ny, front, back=(), left=(), right=(), H=WH, heights=None):
    """Muri di una casa da moduli di 0,8 m: nx x ny moduli interni.
    front/back/left/right: dizionari {indice_modulo: 'porta'|'finestra'}; la porta occupa 3 moduli.
    heights: funzione (lato, indice) -> altezza, per muri in costruzione."""
    W = Part(); IX, IY = nx * UNIT / 2, ny * UNIT / 2; OX, OY = IX + T, IY + T
    def run(n, spec, start, d, off, rot, side):
        i = 0; pos = start
        while i < n:
            kind = spec.get(i) if isinstance(spec, dict) else None
            L = 2.4 if kind == 'porta' else UNIT
            h = heights(side, i) if heights else H
            holes = door_hole if kind == 'porta' else win_hole if kind == 'finestra' and h > WIN[1] + .2 else ()
            merge(W, wall_piece(L, holes, H=h), Matrix.Translation(pos + d * (L / 2) + off) @ Matrix.Rotation(rot, 4, 'Z'))
            pos = pos + d * L; i += 3 if kind == 'porta' else 1
    X_, Y_ = Vector((1, 0, 0)), Vector((0, 1, 0))
    run(nx, dict(front), Vector((-IX, 0, 0)), X_, Vector((0, -OY + T / 2, 0)), 0, 'f')
    run(nx, dict(back), Vector((-IX, 0, 0)), X_, Vector((0, OY - T / 2, 0)), 0, 'b')
    run(ny, dict(left), Vector((0, -IY, 0)), Y_, Vector((-OX + T / 2, 0, 0)), math.pi / 2, 'l')
    run(ny, dict(right), Vector((0, -IY, 0)), Y_, Vector((OX - T / 2, 0, 0)), math.pi / 2, 'r')
    for sx in (-1, 1):
        for sy in (-1, 1):
            h = heights('c', (sx, sy)) if heights else H
            merge(W, corner_piece(['+x' if sx < 0 else '-x', '+y' if sy < 0 else '-y'], H=h), Matrix.Translation((sx * (OX - T / 2), sy * (OY - T / 2), 0)))
    roughen(W)
    # le case del villaggio restano chiuse: le facce interne non si vedono e si tolgono
    dead = [f for f in W.bm.faces if abs(f.normal.z) < .5 and abs(f.calc_center_median().x) < IX + .01 and abs(f.calc_center_median().y) < IY + .01]
    if heights is None: bmesh.ops.delete(W.bm, geom=dead, context='FACES')
    for v in W.bm.verts:
        if v.co.z > H - .01 and heights is None: v.co.z -= .03 + .03 * max(0, noise.noise(v.co * 1.3))
    return W, IX, IY, OX, OY

def roof(P, IX, IY, OY, nbeam=None, seed=0):
    """Tetto di tronchi di palma con le teste sporgenti e strato di fango; parapetto = sommita' dei muri."""
    n = nbeam or max(4, round(2 * IX / .72))
    for i in range(n + 1):
        x = lerp(-IX + .3, IX - .3, i / n)
        log(P, 'palma', (x, -OY - .2 - .06 * random.random(), BEAM_Z), (x, OY + .2 + .06 * random.random(), BEAM_Z), .1, .09, seed=seed + i, wob=.025, rings=6, seg=8)
    cell_box(P, 'intonaco_fango', -IX, IX, -IY, IY, BEAM_Z + .1, SLAB1, skip={'-z', '-x', '+x', '-y', '+y'}, d=.8)
    log(P, 'legno', (IX - .6, -OY + .1, SLAB1 + .02), (IX - .6, -OY - .45, SLAB1 - .03), .05, .045, seg=6, rings=2, wob=0)   # grondaia

def door_frame(P, x, OY, leaf=True):
    """Soglia, due stipiti e architrave (Esodo 12:7, 22) con battente chiuso."""
    fy = -OY - .015
    box(P, 'pietra', (x, -OY + .2, .03), (DOOR_W + .1, .46, .06))
    for s in (-1, 1):
        px = x + s * (DOOR_W / 2 - POST / 2 + .005)
        cell_box(P, 'legno', px - POST / 2, px + POST / 2, fy, fy + .27, .06, DOOR_H - .01, d=.4)
    cell_box(P, 'legno', x - .9, x + .9, fy, fy + .3, DOOR_H - .01, DOOR_H + .24, d=.4)
    if leaf:
        y0 = fy + .27
        for k in range(4):
            x0 = x - .55 + k * .275
            cell_box(P, 'legno', x0 + .004, x0 + .271, y0, y0 + .05, .07, DOOR_H - .08 - .01 * (k % 2), d=.5)
        glow(P, (x - .52, x + .52), y0 + .06, (.065, .085))          # luce sotto la porta
        glow(P, (x - .5, x + .5), y0 + .06, (DOOR_H - .085, DOOR_H - .02))   # e sopra il battente, sotto l'architrave
        for k in range(1, 4): glow(P, (x - .55 + k * .275 - .003, x - .55 + k * .275 + .003), y0 + .06, (.1, DOOR_H - .12))   # fessure tra le tavole

def window_frame(P, cx, cy, rot):
    M = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(rot, 4, 'Z'); tmp = Part()
    cell_box(tmp, 'legno', -.38, .38, -.21, .21, WIN[1] - .005, WIN[1] + .1, d=.4)
    for b in (-.12, 0, .12): cell_box(tmp, 'legno', b - .018, b + .018, -.02, .02, WIN[0] - .02, WIN[1] + .02, d=.4)
    glow(tmp, (-WIN[2] / 2, WIN[2] / 2), .05, (WIN[0], WIN[1]))       # stanza illuminata dietro la grata
    merge(P, tmp, M)

def glow(P, xr, y, zr, mat='finestra_luce'):
    """Pannello luminoso a due facce nel piano y (stanza con la lampada vista attraverso un'apertura)."""
    q = [Vector((xr[0], y, zr[0])), Vector((xr[1], y, zr[0])), Vector((xr[1], y, zr[1])), Vector((xr[0], y, zr[1]))]
    P.face(q, mat, [(0, 0), (1, 0), (1, 1), (0, 1)]); P.face(q[::-1], mat, [(0, 1), (1, 1), (1, 0), (0, 0)])

def ladder(P, x, y, out=1, top=WH + .35, seed=0):
    """Scala a pioli appoggiata al muro (x = faccia del muro, out = verso l'esterno lungo X)."""
    for s in (-.24, .24):
        log(P, 'legno', (x + out * .75, y + s, 0), (x + out * .1, y + s, top), .035, .03, seg=6, rings=4, wob=.01, seed=seed)
    for k in range(1, int(top / .38)):
        t = k * .38 / top; xx = lerp(x + out * .75, x + out * .1, t); z = lerp(0, top, t)
        log(P, 'legno', (xx, y - .27, z), (xx, y + .27, z), .018, .018, seg=5, rings=2, wob=0)

def stair(P, x, y0, y1, out=1, top=SLAB1 + .02):
    """Scala esterna di mattoni crudi lungo un muro laterale: sale da y0 a y1 fino al tetto."""
    n = max(6, round(top / .24)); w = .85; rise = top / n; run_ = (y1 - y0) / n
    for k in range(n):
        ya, yb = y0 + k * run_, y0 + (k + 1) * run_
        a, b = sorted((ya, yb))
        cell_box(P, 'mattone', x if out > 0 else x - w, x + w if out > 0 else x, a, b, 0, (k + 1) * rise, skip={'-z'}, d=.4)

def straw_bundles(P, c, n=3, seed=0):
    for k in range(n):
        a = Vector(c) + Vector((k * .45 - n * .2, random.uniform(-.1, .1), .16))
        log(P, 'stuoia', a + Vector((0, -.5, 0)), a + Vector((0, .5, .02)), .15, .13, seg=10, rings=3, wob=.02, tex=1.0, seed=seed + k)

def roof_shade(P, cx, cy, w=2.2, d=1.8, h=1.7, seed=0):
    """Riparo di rami e foglie di palma sul tetto, per stare all'ombra."""
    for sx in (-1, 1):
        for sy in (-1, 1):
            log(P, 'legno', (cx + sx * w / 2, cy + sy * d / 2, SLAB1), (cx + sx * w / 2, cy + sy * d / 2, SLAB1 + h), .04, .035, seg=6, rings=3, wob=.01, seed=seed)
    for sy in (-1, 1): log(P, 'legno', (cx - w / 2 - .1, cy + sy * d / 2, SLAB1 + h), (cx + w / 2 + .1, cy + sy * d / 2, SLAB1 + h), .035, .035, seg=6, rings=2, wob=0)
    for k in range(9):
        x = cx - w / 2 + k * w / 8
        log(P, 'spine', (x, cy - d / 2 - .25, SLAB1 + h + .02), (x + random.uniform(-.1, .1), cy + d / 2 + .25, SLAB1 + h + .05), .025, .012, seg=5, rings=3, wob=.03, seed=seed + 10 + k)
    grid = Part()
    grid_face(grid, 'stuoia', Vector((0, 0, SLAB1 + h + .06)), Vector((1, 0, 0)), Vector((0, 1, 0)), splits(cx - w / 2, cx + w / 2, .6), splits(cy - d / 2, cy + d / 2, .6))
    grid_face(grid, 'stuoia', Vector((0, 0, SLAB1 + h + .055)), Vector((1, 0, 0)), Vector((0, 1, 0)), splits(cx - w / 2, cx + w / 2, .6), splits(cy - d / 2, cy + d / 2, .6), True)
    merge(P, grid)

def tannur(P, x, y):
    lathe(P, 'argilla', [(.46, 0), (.47, .15), (.43, .38), (.33, .55), (.2, .64), (.16, .66), (.13, .66), (.12, .6)], (x, y, 0), seg=16, tex=.8)
    lathe(P, 'fuoco', [(0, .5), (.13, .6)], (x, y, 0), seg=12)            # braci nella bocca del forno
    glow(P, (x - .1, x + .1), y - .47, (.04, .16), 'fuoco')               # sfiatatoio in basso

def jar(P, x, y, s=1.0):
    prof = [(0, 0), (.09, .01), (.18, .12), (.22, .32), (.2, .5), (.13, .6), (.085, .64), (.09, .7), (.1, .72), (.085, .72)]
    lathe(P, 'argilla', [(r * s, z * s) for r, z in prof], (x, y, 0), seg=14, tex=.8)

# ---------------------------------------------------------------- tenda di pelo di capra
def tent(W_, D_, H_, poles=3, seed=0):
    """Tenda nera di pelo di capra: colmo su tre pali, falde che scendono ai lati con funi e picchetti,
    parete posteriore chiusa, davanti aperta (verso -Y)."""
    P = Part(); nx, ny = 14, 10
    xs = [lerp(-W_ / 2, W_ / 2, i / nx) for i in range(nx + 1)]
    ys = [lerp(-D_ / 2, D_ / 2, j / ny) for j in range(ny + 1)]
    px = [lerp(-W_ / 2 + .4, W_ / 2 - .4, k / (poles - 1)) for k in range(poles)]
    eave = H_ * .5
    def h(x, y):
        # colmo che si abbassa tra un palo e l'altro; falde a catenaria verso le gronde
        dpole = min(abs(x - p) for p in px); ridge = H_ - .18 * min(1, dpole / ((W_ - .8) / (poles - 1) / 2)) ** 1.5
        t = abs(y) / (D_ / 2); z = lerp(ridge, eave, t ** 1.25) - .12 * math.sin(math.pi * t)
        if abs(x) > W_ / 2 - .3: z -= .25 * (abs(x) - (W_ / 2 - .3)) / .3
        return z + .03 * noise.noise(Vector((x * 1.3, y * 1.3, seed)))
    V = [[Vector((x, y, h(x, y))) for y in ys] for x in xs]
    for i in range(nx):
        for j in range(ny):
            q = [V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]]
            uv = [(xs[i] / 1.6, -ys[j] / 1.6), (xs[i + 1] / 1.6, -ys[j] / 1.6), (xs[i + 1] / 1.6, -ys[j + 1] / 1.6), (xs[i] / 1.6, -ys[j + 1] / 1.6)]
            P.face(q, 'pelo_capra', uv); P.face(q[::-1], 'pelo_capra', uv[::-1])
    # parete posteriore (lato +Y) e fianchi parziali fino a terra
    for i in range(nx):
        a, b = V[i][ny], V[i + 1][ny]
        q = [Vector((a.x, a.y + .05, .02)), Vector((b.x, b.y + .05, .02)), b, a]
        uv = [(a.x / 1.6, 0), (b.x / 1.6, 0), (b.x / 1.6, -b.z / 1.6), (a.x / 1.6, -a.z / 1.6)]
        P.face(q, 'pelo_capra', uv); P.face(q[::-1], 'pelo_capra', uv[::-1])
    for i0, s in ((0, -1), (nx, 1)):
        for j in range(ny // 2, ny):
            a, b = V[i0][j], V[i0][j + 1]
            q = [Vector((a.x + s * .05, a.y, .02)), Vector((b.x + s * .05, b.y, .02)), b, a]
            uv = [(a.y / 1.6, 0), (b.y / 1.6, 0), (b.y / 1.6, -b.z / 1.6), (a.y / 1.6, -a.z / 1.6)]
            P.face(q, 'pelo_capra', uv); P.face(q[::-1], 'pelo_capra', uv[::-1])
    for p in px: log(P, 'legno', (p, 0, 0), (p, 0, H_ - .02), .035, .03, seg=6, rings=3, wob=.01, seed=seed)
    for p in px[::max(1, poles - 1)] + [0]:
        for s in (-1, 1):   # pali corti delle gronde davanti e funi ai picchetti
            e = Vector((p, s * D_ / 2, eave - .05))
            if s < 0: log(P, 'legno', (p, s * D_ / 2, 0), tuple(e), .025, .022, seg=5, rings=2, wob=0)
            peg = Vector((p * 1.08, s * (D_ / 2 + 1.0), 0))
            log(P, 'corda', tuple(e), tuple(peg + Vector((0, 0, .1))), .008, .008, seg=4, rings=1, wob=0)
            log(P, 'legno', tuple(peg), tuple(peg + Vector((0, 0, .2))), .02, .015, seg=4, rings=1, wob=0)
    # stuoia a terra e qualche oggetto: giara e sacchi
    grid_face(P, 'stuoia', Vector((0, 0, .02)), Vector((1, 0, 0)), Vector((0, 1, 0)), splits(-W_ / 2 + .4, W_ / 2 - .4, .6), splits(-D_ / 2 + .3, D_ / 2 - .4, .6))
    jar(P, W_ / 2 - .5, D_ / 2 - .5, .8)
    for k in range(2): rock(P, 'lana', (-W_ / 2 + .7 + k * .5, D_ / 2 - .45, .18), (.22, .18, .17), seed + k, sub=1)
    return P

# ---------------------------------------------------------------- recinto di pietre a secco e rami spinosi
def stone(P, c, size, rot, seed, jit=.25):
    """Pietra grezza: parallelepipedo con spigoli spostati a caso."""
    t = Part(); sx, sy, sz = size
    cell_box(t, 'sasso', -sx / 2, sx / 2, -sy / 2, sy / 2, -sz / 2, sz / 2, d=9)
    bmesh.ops.remove_doubles(t.bm, verts=t.bm.verts, dist=1e-5)
    r = random.Random(seed)
    for v in t.bm.verts:
        v.co = Vector((v.co.x * (1 + r.uniform(-jit, jit)), v.co.y * (1 + r.uniform(-jit, jit)), v.co.z * (1 + r.uniform(-jit * .8, jit * .5))))
        v.co.z += r.uniform(-.015, .015)
    merge(P, t, Matrix.Translation(c) @ Matrix.Rotation(rot + r.uniform(-.12, .12), 4, 'Z') @ Matrix.Rotation(r.uniform(-.08, .08), 4, 'X'))

def pen(x0, x1, y0, y1, gate=(None, 1.4), seed=0):
    """Muretto di pietre a secco (due facce di pietre a corsi sfalsati, riempimento, pietre di coronamento)
    con rami di acacia spinosa sopra; gate = (x del varco sul lato -Y, larghezza)."""
    P = Part(); th, course = .55, .17; rnd = random.Random(seed)
    sides = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    for k, (a, b) in enumerate(sides):
        a, b = Vector((*a, 0)), Vector((*b, 0)); d = (b - a); L = d.length; d.normalize()
        rot = math.atan2(d.y, d.x); M = Matrix.Translation(a) @ Matrix.Rotation(rot, 4, 'Z')
        segs = [(0, L)]
        if k == 0 and gate[0] is not None:
            g0 = gate[0] - x0 - gate[1] / 2; segs = [(0, g0), (g0 + gate[1], L)]
        for s0, s1 in segs:
            loc = Part()
            # riempimento di pietrame, appena rientrato
            cell_box(loc, 'sasso', s0 + .05, s1 - .05, -th / 2 + .12, th / 2 - .12, 0, 4 * course - .02, skip={'-z'}, d=.5)
            for c in range(4):
                z = c * course + course / 2; w = th / 2 - .04 * c       # muretto rastremato verso l'alto
                for face in (-1, 1):
                    u = s0 + (rnd.uniform(.05, .2) if c % 2 else 0)
                    while u < s1 - .08:
                        ln = min(rnd.uniform(.22, .42), s1 - u)
                        stone(loc, Vector((u + ln / 2, face * (w - .1), z)), (ln - .02, .22, course * rnd.uniform(.85, 1.05)), 0, rnd.randrange(10 ** 6))
                        u += ln
            u = s0   # coronamento di pietre piatte di traverso
            while u < s1 - .1:
                ln = min(rnd.uniform(.3, .5), s1 - u)
                stone(loc, Vector((u + ln / 2, 0, 4 * course + .05)), (ln - .03, th - .14, .11), 0, rnd.randrange(10 ** 6), jit=.18)
                u += ln
            merge(P, loc, M)
            for t in range(int((s1 - s0) / .55)):      # rami spinosi sopra
                uu = s0 + (t + rnd.random()) * .55
                p0 = M @ Vector((uu, 0, 4 * course + .1))
                ang = rnd.uniform(0, 2 * math.pi); dirv = Vector((math.cos(ang), math.sin(ang), rnd.uniform(.15, .6))).normalized()
                log(P, 'spine', tuple(p0), tuple(p0 + dirv * rnd.uniform(.4, .75)), .02, .006, seg=4, rings=2, wob=.05, seed=seed + t * 3 + k)
    return P

# ---------------------------------------------------------------- impalcatura per il cantiere
def scaffold(P, x0, x1, y, h, levels=2, seed=0):
    xs = splits(x0, x1, 1.6)
    for x in xs:
        for dy in (0, 1.1):
            log(P, 'legno', (x, y - dy, 0), (x + random.uniform(-.05, .05), y - dy, h + .4), .05, .04, seg=6, rings=3, wob=.015, seed=seed)
    for k in range(1, levels + 1):
        z = h * k / levels
        for dy in (0, 1.1): log(P, 'legno', (x0 - .1, y - dy, z), (x1 + .1, y - dy, z), .04, .04, seg=6, rings=3, wob=.01)
        for x in xs: log(P, 'legno', (x, y + .1, z + .05), (x, y - 1.2, z + .05), .035, .035, seg=5, rings=2, wob=0)
        for j in range(5): cell_box(P, 'legno', x0, x1, y - 1.05 + j * .21, y - 1.05 + j * .21 + .19, z + .09, z + .13, d=.8)
        for x in xs:   # legature di corda
            log(P, 'corda', (x - .06, y, z), (x + .06, y, z + .02), .06, .06, seg=6, rings=1, wob=0)

def brick_stack(P, cx, cy, nx=4, ny=3, nz=6):
    for k in range(nz):
        for i in range(nx if k % 2 == 0 else ny):
            for j in range(ny if k % 2 == 0 else nx):
                if k % 2 == 0: c = (cx + (i - nx / 2) * .37, cy + (j - ny / 2) * .19, .05 + k * .105); s = (.35, .17, .1)
                else: c = (cx + (j - nx / 2) * .19 * 1.95, cy + (i - ny / 2) * .37 * .52, .05 + k * .105); s = (.17 * 2.1, .35 * .5, .1)
                box(P, 'mattone', c, s)

# =============================================================== VARIANTI COMPOSTE
VARIANTS = {}
def variant(name, parts, footprint, plaster=True):
    P = Part()
    for p in parts: merge(P, p)
    o = finalize(P, name, VAR); o['impronta'] = footprint; VARIANTS[name] = o
    if not plaster:   # muri appena tirati su: mattoni crudi a vista, senza intonaco
        for d in o.data.color_attributes['intonaco'].data: d.color = (0, 0, 0, 1)
    print(f'{name}: {sum(len(p.vertices) - 2 for p in o.data.polygons)} triangoli')
    return o

def gosen_house(name, nx, ny, door_at, fwin=(), bwin=(), rwin=(), extra=None, seed=0):
    W, IX, IY, OX, OY = shell(nx, ny, {door_at: 'porta', **{i: 'finestra' for i in fwin}}, {i: 'finestra' for i in bwin}, {}, {i: 'finestra' for i in rwin})
    R = Part(); roof(R, IX, IY, OY, seed=seed)
    D = Part(); door_frame(D, -IX + (door_at + 1.5) * UNIT, OY)
    for i in fwin: window_frame(D, -IX + (i + .5) * UNIT, -OY + T / 2, 0)
    for i in bwin: window_frame(D, -IX + (i + .5) * UNIT, OY - T / 2, 0)
    for i in rwin: window_frame(D, OX - T / 2, -IY + (i + .5) * UNIT, math.pi / 2)
    X = Part()
    if extra: extra(X, IX, IY, OX, OY)
    return variant(name, [W, R, D, X], (OX, OY))

# A: casa media, scala a pioli sul fianco destro, fasci di steli sul tetto
gosen_house('casa_A', 7, 5, 2, bwin=(1, 5), rwin=(2,), seed=0,
            extra=lambda X, IX, IY, OX, OY: (ladder(X, OX, -.6, 1, seed=3), straw_bundles(X, (-IX + 1.4, .3, SLAB1), 3, 5), jar(X, -IX + .3, -OY - .5)))
# B: casa lunga con scala esterna di mattoni crudi e riparo di rami sul tetto
gosen_house('casa_B', 8, 5, 4, fwin=(1,), bwin=(2, 6), seed=20,
            extra=lambda X, IX, IY, OX, OY: (stair(X, OX, -OY + .2, OY - .3, 1), roof_shade(X, -IX + 1.6, .2, seed=30), straw_bundles(X, (IX - 1.3, -.8, SLAB1), 2, 40)))
# C: casa piccola, scala a pioli a sinistra e forno davanti
gosen_house('casa_C', 5, 4, 1, bwin=(2,), seed=50,
            extra=lambda X, IX, IY, OX, OY: (ladder(X, -OX, .2, -1, seed=7), tannur(X, IX - .2, -OY - 1.0), straw_bundles(X, (.6, .4, SLAB1), 2, 60)))
variant('tenda_A', [tent(4.4, 3.2, 2.0, 3, seed=1)], (2.3, 2.6))
variant('tenda_B', [tent(3.2, 2.6, 1.7, 2, seed=2)], (1.8, 2.3))
variant('recinto', [pen(-4, 4, -2.5, 2.5, gate=(0, 1.6), seed=4)], (4.2, 2.7))

# magazzino della citta'-deposito in costruzione (Esodo 1:11): muri a gradoni, impalcatura, rampa, mattoni accatastati
def site_h(side, i):
    if side == 'c': return {(-1, -1): 2.1, (1, -1): 3.6, (-1, 1): 4.0, (1, 1): 3.0}[i]
    base = {'f': 2.1, 'b': 4.0, 'l': 3.4, 'r': 3.0}[side]
    step = {'f': .35, 'b': -.18, 'l': .12, 'r': -.1}[side]
    return max(.6, min(4.4, base + step * (i - 5) + .25 * noise.noise(Vector((i * .7, ord(side), 3)))))
Ws, IX, IY, OX, OY = shell(12, 7, {4: 'porta'}, {}, {}, {}, heights=site_h)
S = Part(); merge(S, Ws)
scaffold(S, -IX + .4, IX - 1.2, OY + 1.25, 3.2, 2, seed=5)
for k in range(10):   # rampa di terra per portare su i mattoni
    cell_box(S, 'terra', OX + .1, OX + 1.7, -IY + k * .45, -IY + (k + 1) * .45, 0, .2 + k * .19, skip={'-z'}, d=.45)
brick_stack(S, -IX + 1.4, -OY - 1.3); brick_stack(S, IX - 1.0, -OY - 1.5, 3, 3, 5); brick_stack(S, OX + 1.0, IY + .6, 4, 2, 7)
for k in range(3): jar(S, -OX - .6, -IY + k * .55, 1.0)
variant('cantiere_magazzino', [S], (OX + 1.7, OY + 1.6), plaster=False)

# =============================================================== OGGETTI SPARSI (distribuiti sul terreno da blender/terreno.py)
# ceste, stuoie, giare rotte e cocci, legna e fascine, paglia: la vita di tutti i giorni a Ràmses, a Gosen e negli
# accampamenti. Il gioco li mette dove i Geometry Nodes di terreno.py hanno lasciato i punti og_<nome>.
random.seed(23)
def ring(P, mat, c, axis, R, r=.012, seg=12, sides=5):
    """Anello di corda (toro) attorno all'asse dato."""
    c, ax = Vector(c), Vector(axis).normalized(); u = ax.orthogonal().normalized(); w = ax.cross(u)
    pt = lambda i, j: c + (u * math.cos(2 * math.pi * i / seg) + w * math.sin(2 * math.pi * i / seg)) * (R + r * math.cos(2 * math.pi * j / sides)) + ax * r * math.sin(2 * math.pi * j / sides)
    for i in range(seg):
        for j in range(sides):
            P.face([pt(i, j), pt(i + 1, j), pt(i + 1, j + 1), pt(i, j + 1)], mat, [(i * .1, j * .05), ((i + 1) * .1, j * .05), ((i + 1) * .1, (j + 1) * .05), (i * .1, (j + 1) * .05)])
def basket(P, c, r=.22, h=.3, seed=0, lid=False):
    """Cesta di foglie di palma intrecciate: pareti con spessore, bordo arrotolato, fondo; dentro grano o datteri."""
    wob = lambda p, a, rr, z: p + Vector((0, 0, 0)) * 0 + Vector((math.cos(a), math.sin(a), 0)) * .008 * noise.noise(Vector((a * 2, z * 9, seed)))
    out = [(r * .78, 0), (r * .86, .02), (r * .96, h * .4), (r, h * .85), (r * 1.02, h)]
    lathe(P, 'stuoia', out, c, seg=16, tex=.5, deform=wob)
    lathe(P, 'stuoia', [(r * .97, h), (r * .93, h * .9), (r * .9, h * .45), (r * .74, .03)], c, seg=16, tex=.5)   # parete interna
    ring(P, 'corda', Vector(c) + Vector((0, 0, h + .004)), (0, 0, 1), r * 1.0, r=.016, seg=16)
    fill = 'argilla' if seed % 3 == 0 else 'terra'
    lathe(P, fill, [(r * .9, h * .62), (r * .5, h * .7), (0, h * .74)], c, seg=12, tex=.4)
    if lid: lathe(P, 'stuoia', [(r * 1.05, h + .02), (r * .7, h + .07), (0, h + .09)], c, seg=16, tex=.5)
def mat_flat(P, c, w=1.0, d=1.6, rot=0, seed=0):
    """Stuoia stesa: un telo di fibre con i bordi appena rialzati e un capo arricciato."""
    cx, cy, cz = c; nx, ny = 6, 9; R = Matrix.Rotation(rot, 3, 'Z')
    pts = [[None] * (ny + 1) for _ in range(nx + 1)]
    for i in range(nx + 1):
        for j in range(ny + 1):
            u, v = i / nx - .5, j / ny
            z = .012 + .02 * (abs(u) > .45) + (.09 * max(0, (v - .85) / .15) ** 2) + .006 * noise.noise(Vector((i, j, seed)))
            pts[i][j] = Vector((cx, cy, cz)) + R @ Vector((u * w, (v - .5) * d, z))
    for i in range(nx):
        for j in range(ny):
            q = [pts[i][j], pts[i + 1][j], pts[i + 1][j + 1], pts[i][j + 1]]
            P.face(q, 'stuoia', [(i * w / nx / .5, j * d / ny / .5), ((i + 1) * w / nx / .5, j * d / ny / .5), ((i + 1) * w / nx / .5, (j + 1) * d / ny / .5), (i * w / nx / .5, (j + 1) * d / ny / .5)])
            P.face(q[::-1], 'stuoia', [(0, 0)] * 4)
def broken_jar(P, c, s=1.0, seed=0):
    """Giara rotta coricata: la meta' inferiore con il bordo spezzato, e i cocci attorno."""
    rnd = random.Random(seed)
    def cut(p, a, r, z):   # bordo frastagliato: le spire alte scendono di quantita' diverse attorno al giro
        if z > .2 * s: p.z = .2 * s + (p.z - .2 * s) * (.25 + .75 * (.5 + .5 * math.sin(a * 3 + seed) * math.cos(a * 5 - seed)))
        return p
    prof = [(0, 0), (.09, .01), (.18, .12), (.22, .32), (.2, .46)]
    inner = [(.185, .44), (.2, .32), (.165, .13), (.08, .03)]
    J = Part(); lathe(J, 'argilla', [(r * s, z * s) for r, z in prof], (0, 0, 0), seg=14, tex=.8, deform=cut)
    lathe(J, 'argilla', [(r * s, z * s) for r, z in inner], (0, 0, 0), seg=14, tex=.8, deform=cut)
    M = Matrix.Translation(Vector(c) + Vector((0, 0, .19 * s))) @ Matrix.Rotation(math.radians(84), 4, 'Y') @ Matrix.Translation((0, 0, -.22 * s))
    merge(P, J, M)
    shards(P, Vector(c) + Vector((.45 * s, 0, 0)), n=5, spread=.4 * s, seed=seed + 1)
def shards(P, c, n=6, spread=.5, seed=0):
    """Cocci di terracotta: pezzi curvi di parete, appoggiati in piano o di sbieco."""
    rnd = random.Random(seed)
    for k in range(n):
        sz = rnd.uniform(.05, .12); a0 = rnd.uniform(0, 6.28); da = sz / .2
        px, py = rnd.uniform(-1, 1) * spread, rnd.uniform(-1, 1) * spread
        R = Matrix.Translation(Vector(c) + Vector((px, py, .012))) @ Matrix.Rotation(rnd.uniform(0, 6.28), 4, 'Z') @ Matrix.Rotation(rnd.uniform(1.2, 1.7), 4, 'X')
        S = Part()
        for i in range(3):
            for sd in (0, 1):
                r = .2 - sd * .012
                a, b = a0 + da * i / 3, a0 + da * (i + 1) / 3
                q = [Vector((math.cos(a) * r - .2, math.sin(a) * r, 0)), Vector((math.cos(b) * r - .2, math.sin(b) * r, 0)), Vector((math.cos(b) * r - .2, math.sin(b) * r, sz * rnd.uniform(.7, 1))), Vector((math.cos(a) * r - .2, math.sin(a) * r, sz))]
                S.face(q if sd == 0 else q[::-1], 'argilla')
        merge(P, S, R)
def firewood(P, c, n=9, L=.9, seed=0):
    """Catasta di legna da ardere: rami spaccati a strati incrociati."""
    rnd = random.Random(seed); cx, cy, cz = c
    for k in range(n):
        lay = k // 3; a = (lay % 2) * math.pi / 2 + rnd.uniform(-.15, .15); off = (k % 3 - 1) * .13
        z = cz + .045 + lay * .08; d = Vector((math.cos(a), math.sin(a), 0)); o = Vector((-math.sin(a), math.cos(a), 0)) * off
        r = rnd.uniform(.03, .045); l = L * rnd.uniform(.8, 1.05)
        log(P, 'legno', Vector((cx, cy, z)) + o - d * l / 2, Vector((cx, cy, z + rnd.uniform(-.02, .02))) + o + d * l / 2, r, r * .85, seg=6, rings=3, wob=.015, tex=.8, seed=seed + k)
def faggot(P, c, rot=0, seed=0):
    """Fascina di sterpi legata con la corda, per il forno e il fuoco."""
    rnd = random.Random(seed); cx, cy, cz = c; d = Vector((math.cos(rot), math.sin(rot), 0)); o = Vector((-math.sin(rot), math.cos(rot), 0))
    for k in range(11):
        u, v = rnd.uniform(-.09, .09), rnd.uniform(0, .16)
        b = Vector((cx, cy, cz + .03 + v)) + o * u; l = rnd.uniform(1.0, 1.3)
        log(P, 'spine', b - d * l / 2, b + d * l / 2 + Vector((0, 0, rnd.uniform(-.03, .05))), .013, .006, seg=5, rings=2, wob=.03, tex=.5, seed=seed + k)
    for t in (-.25, .25): ring(P, 'corda', Vector((cx, cy, cz + .11)) + d * t, d, .1, r=.01)
def straw_heap(P, c, r=.9, h=.35, seed=0):
    """Mucchio di paglia sciolta (Esodo 5:7, 12): cupola bassa e irregolare con ciuffi che sporgono."""
    rnd = random.Random(seed)
    def lumpy(p, a, rr, z): k = 1 + .18 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, z * 4 + seed))); return Vector((p.x * k, p.y * k, p.z * (1 + .2 * noise.noise(Vector((a, seed, 1))))))
    lathe(P, 'stuoia', [(r, 0), (r * .92, h * .3), (r * .7, h * .7), (r * .35, h * .95), (0, h)], c, seg=18, tex=.7, deform=lumpy)
    for k in range(14):   # fili che sporgono e qualche manciata caduta attorno
        a = rnd.uniform(0, 6.28); rr = r * rnd.uniform(.6, 1.15); b = Vector(c) + Vector((math.cos(a) * rr, math.sin(a) * rr, .02 + .25 * max(0, 1 - rr / r) * h / .35))
        e = b + Vector((math.cos(a + rnd.uniform(-.8, .8)) * .25, math.sin(a + rnd.uniform(-.8, .8)) * .25, rnd.uniform(-.02, .06)))
        log(P, 'stuoia', b, e, .012, .006, seg=4, rings=1, wob=0, tex=.3, seed=k)

# --------------------------------------------------------------- pezzi per comporre gli spazi (guidare lo sguardo)
# carri a due ruote, muretti di mattoni crudi e di pietre a secco, speroni di roccia: danno quinte e scorci lungo il cammino
def cart(P, load=None, seed=0):
    """Carro egiziano a due ruote piene con il timone appoggiato a terra (Genesi 45:19). Il pianale e' a 0,75 m."""
    rnd = random.Random(seed)
    box(P, 'legno', (0, -.1, .76), (1.3, 2.0, .08))
    for sx in (-1, 1): box(P, 'legno', (sx * .62, -.1, .97), (.05, 2.0, .34))
    box(P, 'legno', (0, -1.08, .97), (1.3, .05, .34)); box(P, 'legno', (0, .88, .9), (1.3, .05, .2))
    for sx in (-1, 1):
        for y in (-.95, -.1, .75): box(P, 'legno', (sx * .62, y, 1.0), (.07, .07, .42))
    to_x = lambda p, a, r, z: Vector((p.z, p.x, p.y))
    prof = [(0, -.07), (.13, -.07), (.13, -.045), (.5, -.045), (.56, -.055), (.56, .055), (.5, .045), (.13, .045), (.13, .07), (0, .07)]
    for sx in (-1, 1): lathe(P, 'legno', prof, (sx * .8, -.25, .56), seg=22, tex=.6, deform=to_x)
    log(P, 'legno', (-.92, -.25, .56), (.92, -.25, .56), .045, .045, seg=8, rings=2, wob=0, tex=.5)
    for sx in (-1, 1): log(P, 'legno', (sx * .32, .7, .74), (sx * .12, 3.3, .14), .055, .045, seg=7, rings=4, wob=.008, tex=.8, seed=sx + seed)
    log(P, 'legno', (-.55, 3.15, .2), (.55, 3.15, .2), .05, .05, seg=7, rings=2, wob=.01, tex=.5)   # giogo
    if load == 'mattoni':
        for i in range(3):
            for j in range(4):
                for k in range(2): box(P, 'mattone', (-.34 + i * .34, -.85 + j * .5, .86 + k * .11), (.3, .44, .1))
    elif load == 'masserizie':   # fagotti, giare e ceste: la partenza (Esodo 12:34, 38)
        for k in range(5): rock(P, 'stuoia' if k % 2 else 'lana', (rnd.uniform(-.35, .35), -.85 + k * .38, 1.0), (.26, .2, .17), seed + k, sub=1)
        jar(P, .3, .55, .9); jar(P, -.32, .5, .75)
        for t in (-.3, .3): ring(P, 'corda', (0, t - .3, 1.12), (0, 1, 0), .62, r=.012, seg=14)
def mud_wall(P, L=4.0, H=.95, broken=False, seed=0):
    """Muretto di mattoni crudi intonacato di fango, con la cresta consumata."""
    n = int(L / .4); rnd = random.Random(seed)
    for i in range(n):
        h = H * (1 - (.45 * max(0, (i - n * .55) / (n * .45)) if broken else 0)) * rnd.uniform(.95, 1.03)
        cell_box(P, 'mattone' if (broken and i > n * .6) or rnd.random() < .2 else 'intonaco_fango', -L / 2 + i * .4, -L / 2 + (i + 1) * .4, -.22, .22, 0, h, d=.4)
    if broken:
        for k in range(6): box(P, 'mattone', (L / 2 - rnd.uniform(0, 1.2), rnd.uniform(.3, .7) * (1 if k % 2 else -1), .05), (.36, .18, .1))
def stone_wall(P, L=4.0, H=.8, seed=0):
    """Muretto di pietre a secco, come i recinti delle greggi."""
    rnd = random.Random(seed); z = 0
    for row in range(3):
        x = -L / 2 + rnd.uniform(0, .25); top = H * (1 - .15 * row / 2)
        while x < L / 2 - .2:
            w = rnd.uniform(.35, .6); hh = (top / 3) * rnd.uniform(.55, .7)
            rock(P, 'sasso', (x + w / 2, rnd.uniform(-.04, .04), z + hh), (w / 2, .24 - row * .03, hh), seed * 31 + row * 7 + int(x * 10), sub=2); x += w * .92
        z += top / 3
def outcrop(P, seed=0, s=1.0):
    """Sperone di roccia del deserto: tre o quattro blocchi stratificati e massi caduti."""
    rnd = random.Random(seed)
    # blocchi a strati, sfaccettati (poche suddivisioni) e schiacciati: arenaria spaccata, non ciottoli lisci
    for k in range(rnd.randint(4, 5)):
        c = (rnd.uniform(-1.3, 1.3) * s, rnd.uniform(-.9, .9) * s, (-.1 + k * .42) * s)
        sz = (rnd.uniform(1.1, 1.9) * s * (1 - .12 * k), rnd.uniform(.8, 1.3) * s * (1 - .12 * k), rnd.uniform(.38, .55) * s)
        rock(P, 'sasso', c, sz, seed * 13 + k, sub=1)
    for k in range(6):
        a = rnd.uniform(0, 6.28); d = rnd.uniform(1.8, 2.8) * s
        rock(P, 'sasso', (math.cos(a) * d, math.sin(a) * d, .1 * s), (rnd.uniform(.2, .45) * s,) * 2 + (rnd.uniform(.15, .3) * s,), seed * 7 + k, sub=1)

OG = {}
P = Part(); basket(P, (0, 0, 0), seed=1); OG['og_cesta'] = P
P = Part(); basket(P, (-.25, 0, 0), r=.2, h=.26, seed=3); basket(P, (.22, .12, 0), r=.3, h=.14, seed=6); basket(P, (.05, -.32, 0), r=.17, h=.34, seed=4, lid=True); OG['og_ceste'] = P
P = Part(); mat_flat(P, (0, 0, 0), seed=2); OG['og_stuoia'] = P
P = Part(); log(P, 'stuoia', (-.5, 0, .1), (.5, 0, .11), .1, .1, seg=12, rings=4, wob=.01, tex=.5, seed=5)
for t in (-.3, .3): ring(P, 'corda', (t, 0, .1), (1, 0, 0), .102, r=.009)
mat_flat(P, (.0, .55, 0), w=.8, d=.7, rot=.3, seed=8); OG['og_stuoia_rotolo'] = P
P = Part(); broken_jar(P, (0, 0, 0), seed=3); OG['og_giara_rotta'] = P
P = Part(); shards(P, (0, 0, 0), n=8, spread=.45, seed=9); OG['og_cocci'] = P
P = Part(); firewood(P, (0, 0, 0), seed=4); OG['og_legna'] = P
P = Part(); faggot(P, (0, 0, 0), seed=7); faggot(P, (.05, .32, 0), rot=.2, seed=17); OG['og_fascine'] = P
P = Part(); straw_heap(P, (0, 0, 0), seed=5); OG['og_paglia'] = P
P = Part(); straw_bundles(P, (0, 0, 0), n=2, seed=9); OG['og_covoni'] = P
P = Part(); cart(P, seed=1); OG['og_carro'] = P
P = Part(); cart(P, 'mattoni', seed=2); OG['og_carro_mattoni'] = P
P = Part(); cart(P, 'masserizie', seed=3); OG['og_carro_carico'] = P
P = Part(); mud_wall(P, seed=4); OG['og_muretto'] = P
P = Part(); mud_wall(P, broken=True, seed=5); OG['og_muretto_rotto'] = P
P = Part(); stone_wall(P, seed=6); OG['og_muretto_pietra'] = P
P = Part(); outcrop(P, seed=7); OG['og_roccia'] = P
P = Part(); outcrop(P, seed=11, s=1.4); OG['og_roccia_grande'] = P
for n, P in OG.items():
    variant(n, [P], (.8, .8))

# pezzi del kit da soli, come riferimento per comporre altro in Blender
kit = [('kit_muro_080', wall_piece(.8)), ('kit_muro_finestra_080', wall_piece(.8, win_hole)), ('kit_muro_porta_240', wall_piece(2.4, door_hole)),
       ('kit_angolo', corner_piece(()))]
P = Part(); door_frame(P, 0, .2); kit.append(('kit_porta_architrave_stipiti', P))
P = Part(); ladder(P, 0, 0); kit.append(('kit_scala_pioli', P))
P = Part(); stair(P, 0, -1.5, 1.5); kit.append(('kit_scala_esterna', P))
P = Part(); roof(P, 2.0, 1.6, 2.0); kit.append(('kit_tetto_palma_4x3', P))
P = Part(); roof_shade(P, 0, 0); kit.append(('kit_riparo_tetto', P))
for i, (n, p) in enumerate(kit):
    o = finalize(p, n, KIT); o.location = (-30 + i * 5.5, 40, 0)

# =============================================================== LUCE PRECALCOLATA (occlusione ambientale, 1 atlante)
# Le varianti si ripetono con rotazioni diverse: si precalcola solo l'occlusione del cielo, che non dipende dal sole.
names = list(VARIANTS)
for i, n in enumerate(names): VARIANTS[n].location = ((i % 4) * 30, (i // 4) * 30, 0)
bpy.ops.object.select_all(action='DESELECT')
for n in names:
    o = VARIANTS[n]; o.data.uv_layers.new(name='lightmap'); o.data.uv_layers.active = o.data.uv_layers['lightmap']; o.select_set(True)
bpy.context.view_layer.objects.active = VARIANTS[names[0]]
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=.003, area_weight=0, scale_to_bounds=False)
bpy.ops.uv.pack_islands(margin=.002, rotate=True)
bpy.ops.object.mode_set(mode='OBJECT')
for n in names: VARIANTS[n].data.uv_layers['UVMap'].active_render = True

bpy.ops.mesh.primitive_plane_add(size=200, location=(45, 15, 0)); ground = bpy.context.active_object; ground.name = 'terreno_bake'
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = SAMPLES
world = bpy.data.worlds.new('cielo'); scn.world = world; world.use_nodes = True
world.light_settings.distance = 2.0
out = os.path.join(HERE, 'bake'); os.makedirs(out, exist_ok=True)
if BAKE:
    import numpy as np, time
    im = bpy.data.images.new('kit_ao', RES, RES, float_buffer=True, alpha=False)
    for m in MATS.values():
        nt = m.node_tree; nimg = nt.nodes.new('ShaderNodeTexImage'); nimg.name = 'AO'; nimg.image = im
        u = nt.nodes.new('ShaderNodeUVMap'); u.uv_map = 'lightmap'; nt.links.new(u.outputs['UV'], nimg.inputs['Vector']); nt.nodes.active = nimg
    bpy.ops.object.select_all(action='DESELECT')
    for n in names: VARIANTS[n].select_set(True)
    bpy.context.view_layer.objects.active = VARIANTS[names[0]]
    t0 = time.time(); bpy.ops.object.bake(type='AO', margin=4, use_clear=True); print('bake AO', round(time.time() - t0), 's')
    np.save(os.path.join(out, 'kit_ao.npy'), np.array(im.pixels[:], dtype=np.float32).reshape(RES, RES, 4)[::-1, :, 0])
    for m in MATS.values():
        nt = m.node_tree
        for k in [n for n in nt.nodes if n.name == 'AO' or (n.type == 'UVMAP' and n.uv_map == 'lightmap')]: nt.nodes.remove(k)

# =============================================================== EXPORT
for n in names: VARIANTS[n].location = (0, 0, 0)
# livello di dettaglio <variante>__lod1 (30 % dei triangoli) solo per case e tende, ripetute e viste da lontano:
# recinto e magazzino sono pezzi unici e un secondo livello costerebbe piu' da scaricare di quanto fa risparmiare
lods = [l for n in names if n.startswith(('casa_', 'tenda_', 'og_')) for l in crea_lod(VARIANTS[n], rapporti=(.3,))]
esporta(os.path.join(HERE, 'kit_ambienti_raw.glb'), [VARIANTS[n] for n in names] + lods, texture='NONE', colori='ACTIVE')
for l in lods: bpy.data.objects.remove(l)
for i, n in enumerate(names): VARIANTS[n].location = ((i % 4) * 30, (i // 4) * 30, 0)
ground.hide_viewport = ground.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'kit_ambienti.blend'), relative_remap=True)
print('fatto')
