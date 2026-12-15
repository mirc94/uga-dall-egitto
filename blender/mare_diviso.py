# Fuga dall'Egitto - le pareti d'acqua del Mar Rosso (Esodo 14:21, 22) modellate e animate in Blender.
#
#   python3 mare_diviso.py      -> blender/mare_diviso_raw.glb (+ .json, .blend) e tex/mare_flusso.webp, tex/schiuma.webp
#
# Una parete sola (quella a nord, z > 0 nel gioco); il gioco la specchia per l'altra. La mesh e' una griglia:
# colonne lungo il passaggio (x da 0, la riva, fino a 1400 m; fitte nei primi 300 m) e righe lungo il profilo
# (piede sotto il fondale, parete, labbro, cresta, superficie che scende fino al mare aperto, poi piatto).
# Tre forme della stessa griglia:
#   base    mare chiuso: tutto al livello del mare, le due pareti si toccano al centro
#   meta    l'acqua indietreggia e si ammucchia: varco di 7 m, cumulo arrotondato di 6,5 m
#   aperto  parete di 15 m a 14 m dal centro, con rigonfiamenti, labbro sporgente e cresta, testata in pendio
#           verso la riva
# La clip «apertura» (10 s) porta da chiuso ad aperto passando per meta: e' la stessa curva del finale (8-18 s).
#
# Flussi di schiuma calcolati qui una volta sola, sulla forma aperta:
#   - direzione di scorrimento: la gravita' proiettata sulla superficie, in coordinate della texture;
#   - scie: migliaia di gocce partono dalla cresta e scendono seguendo il flusso (con un po' di caso),
#     la loro traccia accumulata e' la densita' della schiuma; piu' una fascia di ribollio al piede e la cresta.
# tex/mare_flusso.webp: R = schiuma, G e B = direzione di scorrimento (0,5 = fermo), sulla seconda UV (griglia).
# tex/schiuma.webp: trama di bolle ripetibile, sulla prima UV (in metri: 1 ripetizione ogni 6 m), fatta scorrere
# dal gioco lungo il flusso.
#
# Coordinate: X Blender = x del gioco (dalla riva verso est), Y Blender = -z del gioco, Z = altezza.
import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from esporta_lib import esporta, controlla_scena

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); TEX = os.path.join(REPO, 'tex')
SEA = .22            # livello del mare nel gioco
G, HTOP = 14.0, 15.2  # mezzo varco e altezza della parete aperta (come nel finale)
DFAR = 450.0          # fin dove arriva la parete nel mare aperto
FPS = 30

rs = np.random.default_rng(14)

# ---------------- rumore ripetibile lungo x (valore liscio)
def vnoise(x, scale, seed):
    r = np.random.default_rng(seed); n = int(1600 / scale) + 4; v = r.uniform(-1, 1, n)
    t = x / scale; i = np.floor(t).astype(int); f = t - i; f = f * f * (3 - 2 * f)
    return v[i] * (1 - f) + v[i + 1] * f
def fbm(x, scale, seed, oct=3):
    s, a, tot = 0, 1, 0
    for o in range(oct): s += a * vnoise(x, scale / 2 ** o, seed + o); tot += a; a *= .5
    return s / tot

# ---------------- colonne (x) e righe (profilo)
xs = np.concatenate([np.arange(0, 300, 1.5), 300 * (1400 / 300) ** np.linspace(0, 1, 41)[1:]])
NF, NCR, NT, NFL = 42, 9, 26, 4            # righe: parete, cresta, superficie, piatto
NR = NF + NCR + NT + NFL; NC = len(xs)
print(f'griglia {NC} x {NR} = {NC * NR} vertici')

def profile(x, gap, H, lean, bulgeA, lipA, rc, reach, seed=0):
    """Profilo (d, y) di una colonna: d = distanza dal centro del passaggio, y = altezza."""
    tap = np.clip(x / 12.0, 0, 1) ** .7                      # testata: verso la riva l'acqua scende in pendio
    Hx = SEA + (H * (1 + .1 * fbm(np.array([x]), 45, 3 + seed)[0]) - SEA) * tap
    b1 = fbm(np.array([x]), 24, 11 + seed)[0]; b2 = fbm(np.array([x]), 9, 21 + seed)[0]
    s = np.linspace(0, 1, NF)
    fy = -.5 + s * (Hx + .5)
    sway = fbm(np.array([x]), 55, 31 + seed)[0] * bulgeA * 1.1          # la parete ondeggia in pianta, a tratti piu' vicina al passaggio
    fd = (gap + lean * s + bulgeA * np.sin(np.pi * s) * (b1 * 1.6 + b2 * .7) + sway * np.sin(np.pi * s * .5 + .3)
          - lipA * np.clip((s - .78) / .22, 0, 1) ** 1.6 * (1 + .5 * b2))
    d_top, y_top = fd[-1], fy[-1]
    th = np.linspace(0, np.pi / 2, NCR + 1)[1:]
    cd = d_top + rc * (1 - np.cos(th)) + lipA * .4 * np.sin(th); cy = y_top + rc * .55 * np.sin(th) * min(1, Hx / 4)
    w = (np.linspace(0, 1, NT + 1)[1:]) ** 1.8
    td = cd[-1] + (gap + reach - cd[-1]) * w
    swell = .35 * np.sin(td * .21 + x * .05) * (1 - w)
    ty = SEA + (cy[-1] - SEA) * (.5 + .5 * np.cos(np.pi * w)) + swell * min(1, Hx / 6)
    ld = np.linspace(td[-1], DFAR, NFL + 1)[1:]; ly = np.full(NFL, SEA)
    return np.concatenate([fd, cd, td, ld]), np.concatenate([fy, cy, ty, ly])

def shape(kind):
    P = np.zeros((NC, NR, 3))
    for ci, x in enumerate(xs):
        if kind == 'aperto': d, y = profile(x, G, HTOP, 1.0, .9, 1.6, 1.4, 170)
        elif kind == 'meta': d, y = profile(x, G / 2, 6.5, 3.2, .6, 0, 2.6, 120, seed=40)
        P[ci, :, 0] = x; P[ci, :, 1] = d; P[ci, :, 2] = y
    return P

OPEN, HALF = shape('aperto'), shape('meta')
# mare chiuso: stesse righe, tutte al livello del mare; la parete scivola fino al centro
CLOSED = OPEN.copy(); wrow = np.linspace(0, 1, NR) ** .5
CLOSED[:, :, 1] = np.maximum.accumulate(np.clip(OPEN[:, :, 1] - G * (1 - wrow)[None, :], 0, None), axis=1)
CLOSED[:, :, 2] = SEA
# ripiegature del cumulo a meta': il piede sotto il fondale anche li'
HALF[:, :NF // 6, 2] = np.minimum(HALF[:, :NF // 6, 2], HALF[:, NF // 6:NF // 6 + 1, 2])

# ---------------- mesh
def to_blender(P):   # (x, d, y) -> Blender (X, Y = -z = -d, Z)
    return np.stack([P[..., 0], -P[..., 1], P[..., 2]], -1).reshape(-1, 3)
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
controlla_scena(); scn = bpy.context.scene; scn.render.fps = FPS
me = bpy.data.meshes.new('mare_parete')
V = to_blender(CLOSED)
# verso dei quadrati: la normale della parete guarda il passaggio (e la superficie guarda in alto)
faces = [(ci * NR + r, ci * NR + r + 1, (ci + 1) * NR + r + 1, (ci + 1) * NR + r) for ci in range(NC - 1) for r in range(NR - 1)]
me.from_pydata(V.tolist(), [], faces); me.update()
# UV0 in metri (trama della schiuma), UV1 sulla griglia (texture del flusso)
arc = np.concatenate([np.zeros((NC, 1)), np.cumsum(np.linalg.norm(np.diff(OPEN[:, :, 1:], axis=1), axis=2), axis=1)], 1)
uv0 = np.stack([np.repeat(xs[:, None], NR, 1) / 6.0, arc / 6.0], -1).reshape(-1, 2)
gu, gv = np.meshgrid(np.linspace(0, 1, NC), np.linspace(0, 1, NR), indexing='ij'); uv1 = np.stack([gu, gv], -1).reshape(-1, 2)
for nm, uv in (('UVMap', uv0), ('griglia', uv1)):
    lay = me.uv_layers.new(name=nm); li = np.array([l.vertex_index for l in me.loops])
    lay.data.foreach_set('uv', uv[li].ravel())
for p in me.polygons: p.use_smooth = True
mat = bpy.data.materials.new('parete_acqua'); me.materials.append(mat)
ob = bpy.data.objects.new('mare_parete', me); scn.collection.objects.link(ob)
ob.shape_key_add(name='base', from_mix=False)
for nm, P in (('meta', HALF), ('aperto', OPEN)):
    k = ob.shape_key_add(name=nm, from_mix=False); k.data.foreach_set('co', to_blender(P).ravel())
# clip «apertura»: 10 s, chiuso -> meta' -> aperto con la curva morbida del finale (smoothstep 8-18 s)
keys = me.shape_keys; keys.use_relative = True
keys.animation_data_create(); act = bpy.data.actions.new('apertura'); act.use_fake_user = True; keys.animation_data.action = act
N = 10 * FPS
for f in range(0, N + 1, 3):
    t = f / N; k = t * t * (3 - 2 * t)
    a = max(0.0, 2 * k - 1); m = 1 - abs(2 * k - 1)
    m = m * m * (3 - 2 * m)
    keys.key_blocks['meta'].value = m; keys.key_blocks['aperto'].value = a
    keys.key_blocks['meta'].keyframe_insert('value', frame=f); keys.key_blocks['aperto'].keyframe_insert('value', frame=f)
keys.key_blocks['meta'].value = 0; keys.key_blocks['aperto'].value = 1
scn.frame_start, scn.frame_end = 0, N

# ---------------- flussi di schiuma sulla forma aperta
Tu = np.gradient(OPEN, axis=0); Tv = np.gradient(OPEN, axis=1)
lu = np.linalg.norm(Tu, axis=2) + 1e-6; lv = np.linalg.norm(Tv, axis=2) + 1e-6
g = np.array([0, 0, -1.0])
fu = (Tu @ g) / lu; fv = (Tv @ g) / lv                     # componenti della gravita' lungo x e lungo il profilo (metri)
mag = np.hypot(fu, fv); ok = mag > .05
fun = np.where(ok, fu / np.maximum(mag, 1e-6), 0); fvn = np.where(ok, fv / np.maximum(mag, 1e-6), 0)
speed = np.clip(mag, 0, 1)                                  # in verticale scorre di piu', sulla superficie quasi piatta poco
TW, TH = 2048, 512
dens = np.zeros((TH, TW), np.float32)
def bil(A, c, r):
    c = np.clip(c, 0, NC - 1.001); r = np.clip(r, 0, NR - 1.001); i, j = c.astype(int), r.astype(int); fc, fr = c - i, r - j
    return (A[i, j] * (1 - fc) * (1 - fr) + A[i + 1, j] * fc * (1 - fr) + A[i, j + 1] * (1 - fc) * fr + A[i + 1, j + 1] * fc * fr)
NP = 5200
c = rs.uniform(1, NC - 2, NP) ** 1.0; c = np.where(rs.random(NP) < .8, rs.uniform(8, 200, NP), c)   # piu' gocce dove si guarda
r = np.full(NP, NF - 1 + rs.uniform(-2.5, .5, NP)); alive = np.ones(NP, bool)
w0 = rs.uniform(.4, 1.0, NP)                                # quanta schiuma porta ogni scia
STEPS = 900
for step in range(STEPS):
    # un passo di circa un quarto di riga: la scia resta continua nella texture
    a_u = bil(fu, c, r) / bil(lu, c, r); a_v = bil(fv, c, r) / bil(lv, c, r)
    sp = .1
    c += (a_u * 2.5 + rs.normal(0, .025, NP)) * sp; r += a_v * sp
    alive &= (r > 0) & (c > 0) & (c < NC - 1)
    if not alive.any(): break
    tx = (c[alive] / (NC - 1) * (TW - 1)).astype(int); ty = (r[alive] / (NR - 1) * (TH - 1)).astype(int)
    np.add.at(dens, (ty, tx), w0[alive] * (1 - .6 * step / STEPS))
import cv2
dens = cv2.GaussianBlur(dens, (0, 0), sigmaX=1.1, sigmaY=4.0)
dens = dens / max(np.percentile(dens[dens > 0], 99), 1e-6)
streak = np.clip(dens * 1.2, 0, 1) ** 1.25            # scie separate da acqua scura, non un velo uniforme
rowpix = (np.arange(TH) / (TH - 1)) * (NR - 1)
foot = np.clip(1 - rowpix / 5.0, 0, 1) ** 1.5                         # ribollio al piede
crest = np.exp(-((rowpix - (NF - 1 + NCR * .5)) / (NCR * .55)) ** 2)  # cresta che si rompe
lip = np.exp(-((rowpix - (NF + NCR + 3)) / 3.5) ** 2) * .55           # orlo di schiuma sulla superficie, dietro la cresta
bands = np.maximum.reduce([foot, crest, lip])[:, None] * np.ones((1, TW))
colpix = np.arange(TW) / (TW - 1) * (NC - 1)
varx = .7 + .3 * cv2.resize(rs.random((1, 96)).astype(np.float32), (TW, 1), interpolation=cv2.INTER_CUBIC)
foam = np.clip(np.maximum(streak * .85, bands * varx), 0, 1)
# direzione di scorrimento (unitaria) e velocita' sulla griglia della texture
def to_tex(A): return cv2.resize(A.T.astype(np.float32), (TW, TH), interpolation=cv2.INTER_LINEAR)
FU = to_tex(fun * speed); FV = to_tex(fvn * speed)
img = np.stack([np.clip(FV * .5 + .5, 0, 1), np.clip(FU * .5 + .5, 0, 1), foam], -1)   # BGR per OpenCV: R schiuma, G flusso x, B flusso profilo
cv2.imwrite(os.path.join(TEX, 'mare_flusso.webp'), (img * 255 + .5).astype(np.uint8), [cv2.IMWRITE_WEBP_QUALITY, 92])

# trama di bolle ripetibile (celle di Worley su un toro), 512 x 512
S = 512; yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / S
bub = np.zeros((S, S), np.float32)
for scale, npts, amp in ((1, 90, .55), (1, 260, .3), (1, 700, .15)):
    pts = rs.random((npts, 2)).astype(np.float32); dmin = np.full((S, S), 9.0, np.float32)
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            for p in pts: dmin = np.minimum(dmin, (xx - p[0] - ox) ** 2 + (yy - p[1] - oy) ** 2)
    dmin = np.sqrt(dmin) * math.sqrt(npts)
    bub += amp * np.clip(1 - np.abs(dmin - .42) / .16, 0, 1)        # anelli delle bolle
bub = cv2.GaussianBlur(bub, (0, 0), .8); bub = np.clip(bub / bub.max() * 1.15, 0, 1)
cv2.imwrite(os.path.join(TEX, 'schiuma.webp'), (bub * 255).astype(np.uint8), [cv2.IMWRITE_WEBP_QUALITY, 88])
print(f'schiuma: {int((foam > .3).mean() * 100)}% della parete; flusso massimo {float(speed.max()):.2f}')

# ---------------- export
esporta(os.path.join(HERE, 'mare_diviso_raw.glb'), [ob], texture='NONE', colori='NONE', animazioni=True, applica=False, massimo=1500,
        extra=dict(griglia=[NC, NR], righe=dict(parete=NF, cresta=NCR, superficie=NT, piatto=NFL), mezzo_varco=G, altezza=HTOP))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'mare_diviso.blend'))
print('fatto')
