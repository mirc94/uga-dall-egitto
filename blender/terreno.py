# Fuga dall'Egitto - terreno modellato della zona di gioco e piante distribuite con i Geometry Nodes.
# Uso:  python3 terreno.py      -> models/env/terreno.bin  (e blender/terreno.blend)
# Coordinate del gioco: x verso est (il mare), z verso sud-nord; in Blender  X = x, Y = -z.
# Il file contiene: il dislivello da aggiungere al terreno del gioco (heightAt), tre canali di suolo
# (terra battuta, verde, bagnato) e i punti delle piante: x, z, rotazione, scala.
import bpy, bmesh, math, os, sys, json, struct
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

X0, X1, Z0, Z1, DX = -130.0, 145.0, -56.0, 56.0, 0.5
xs = np.arange(X0, X1 + 1e-6, DX); zs = np.arange(Z0, Z1 + 1e-6, DX)
NX, NZ = len(xs), len(zs)
X, Zg = np.meshgrid(xs, zs)            # [iz, ix]

def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def noise(x, z, seed=0):               # rumore morbido per bordi irregolari (solo qui, non nel gioco)
    return (np.sin(x * .31 + seed) * np.cos(z * .27 - seed * 1.7) + np.sin(x * .113 + z * .157 + seed * 3.1)) * .5

# --- terreno di base del gioco (copia di heightAt in js/env.js), per vedere il risultato in Blender
def hash_(x, z):
    s = np.sin(x * 127.1 + z * 311.7) * 43758.5453; return s - np.floor(s)
def vnoise(x, z):
    xi, zi = np.floor(x), np.floor(z); xf, zf = x - xi, z - zi
    u, v = xf * xf * (3 - 2 * xf), zf * zf * (3 - 2 * zf)
    a, b, c, d = hash_(xi, zi), hash_(xi + 1, zi), hash_(xi, zi + 1), hash_(xi + 1, zi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v
def fbm(x, z, oct=5):
    s, a, f = 0, .5, 1
    for _ in range(oct): s = s + a * vnoise(x * f, z * f); f *= 2.03; a *= .5
    return s
NILE = dict(x0=-400, x1=36, z0=-34, z1=-26); SEA_X = 134
def base_height(x, z):
    out = np.maximum(0, np.maximum(np.abs(z) - 50, -x - 125))
    h = sstep(0, 40, out) * (fbm(x * .012, z * .012) * 14 - 2 + np.sin(x * .03 + z * .01) * 2)
    d = np.abs(z - (NILE['z0'] + NILE['z1']) / 2)
    old_dip = np.where(x < NILE['x1'] + 6, sstep(NILE['x1'] + 6, NILE['x1'] - 2, x) * (1 - sstep(3.2, 6.5, d)) * .9, 0)
    h = h - old_dip + (fbm(x * .05 + 9, z * .05) - .5) * .25 * (out <= 0)
    return np.where(x > SEA_X, 0, h), old_dip

BASE, OLD_DIP = base_height(X, Zg)
OFF = np.zeros_like(X)                                  # dislivello modellato
DIRT, GREEN, WET = (np.zeros_like(X) for _ in range(3))
DENS = {k: np.zeros_like(X) for k in ('papiro', 'canne', 'orzo', 'sassi')}

# ================================================================ 1. argini del Nilo
# alveo piu' profondo (l'acqua e' a -0,18 m), riva fangosa, gradino di limo e argine rialzato verso Gosen
d = np.abs(Zg + 30) + .6 * noise(X, Zg, 1)
fade = sstep(NILE['x1'] + 6, NILE['x1'] - 2, X)
prof = (-1.25 + 1.2 * sstep(2.4, 4.4, d)          # fondo e riva fino a -0,05
        + .3 * sstep(4.2, 6.0, d)                   # gradino di limo
        + .32 * sstep(5.6, 7.0, d) - .57 * sstep(8.0, 11.0, d))  # argine (cresta +0,57) e scarpata verso i campi
OFF += OLD_DIP + fade * prof                         # toglie la vecchia conca del gioco e mette il nuovo profilo
WET = np.maximum(WET, fade * (1 - sstep(4.4, 6.4, d)))
GREEN = np.maximum(GREEN, fade * sstep(5.8, 7.0, d) * (1 - sstep(10, 13, d)) * .8)
DENS['papiro'] += fade * sstep(3.3, 3.8, d) * (1 - sstep(4.6, 5.2, d)) * 1.3
reeds_clump = np.clip(.55 + .6 * noise(X * 1.9, Zg * 1.9, 4), 0, 1)
DENS['canne'] += fade * sstep(4.4, 4.9, d) * (1 - sstep(6.0, 6.6, d)) * 1.6 * (reeds_clump > .62)   # canneti a macchie, con varchi verso il fiume

# ================================================================ 2. campi d'orzo di Gosen (Esodo 9:26, 31)
# appezzamenti di circa 4,5 x 4 m separati da arginelli di terra; un canale li porta dall'argine del Nilo
FIELDS = [(-27, -9, 24, 41), (12, 30, 22, 40), (-28, -12, -20.2, -17)]
def box_mask(x0, x1, z0, z1, soft=.3):
    return sstep(x0 - soft, x0 + soft, X) * (1 - sstep(x1 - soft, x1 + soft, X)) * sstep(z0 - soft, z0 + soft, Zg) * (1 - sstep(z1 - soft, z1 + soft, Zg))
for (x0, x1, z0, z1) in FIELDS:
    inside = box_mask(x0, x1, z0, z1)
    px = max(1, round((x1 - x0) / 4.5)); pz = max(1, round((z1 - z0) / 4.0))
    fx = (X - x0) / (x1 - x0) * px; fz = (Zg - z0) / (z1 - z0) * pz
    dbx = np.abs(fx - np.round(fx)) * (x1 - x0) / px; dbz = np.abs(fz - np.round(fz)) * (z1 - z0) / pz
    bund = np.maximum(1 - sstep(.25, .5, dbx), 1 - sstep(.25, .5, dbz)) * inside
    OFF += inside * (-.08 + .02 * noise(X * 3, Zg * 3, 7)) + bund * .24
    DIRT = np.maximum(DIRT, inside * (.55 - .25 * bund)); GREEN = np.maximum(GREEN, bund * .7)
    DENS['orzo'] += inside * (1 - bund) * 3.4
CANAL = [(-28.5, -24.5), (-28.5, -17.5), (-28.5, 22.5), (-9.5, 22.5)]    # dal Nile lungo il confine ovest di Gosen
def poly_dist(pts):
    dmin = np.full_like(X, 1e9)
    for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
        vx, vz = bx - ax, bz - az; L2 = vx * vx + vz * vz
        t = np.clip(((X - ax) * vx + (Zg - az) * vz) / L2, 0, 1)
        dmin = np.minimum(dmin, np.hypot(X - (ax + t * vx), Zg - (az + t * vz)))
    return dmin
dc = poly_dist(CANAL)
OFF += -.38 * (1 - sstep(.3, .7, dc)) + .12 * sstep(.6, .9, dc) * (1 - sstep(1.0, 1.4, dc))   # canale con i bordi rialzati
WET = np.maximum(WET, (1 - sstep(.3, .6, dc)) * .85); GREEN = np.maximum(GREEN, (1 - sstep(.8, 1.8, dc)) * .6)
DENS['canne'] += sstep(.55, .75, dc) * (1 - sstep(1.0, 1.3, dc)) * .5 * (reeds_clump > .8)   # pochi ciuffi: i campi restano visibili

# ================================================================ 3. uadi che scende dalle montagne verso il mare
WADI = [(58, -60), (66, -50), (74, -40), (82, -35), (90, -37), (96, -42), (104, -45.5), (116, -46), (128, -45), (142, -44)]
dw = poly_dist(WADI) + 1.1 * noise(X, Zg, 9)
bed = 1 - sstep(3.0, 5.5, dw)
OFF += -2.1 * bed + .12 * (noise(X * 2.2, Zg * 2.2, 11)) * (1 - sstep(2.5, 3.5, dw))      # letto con barre di ghiaia
DIRT = np.maximum(DIRT, (1 - sstep(4.0, 6.5, dw)) * .85); GREEN = np.maximum(GREEN, sstep(3.2, 4.2, dw) * (1 - sstep(4.8, 6.0, dw)) * .25)
WET = np.maximum(WET, (1 - sstep(1.0, 2.5, dw)) * .25)   # il letto resta piu' scuro e compatto
DENS['sassi'] += (1 - sstep(3.4, 5.2, dw)) * 1.1 + sstep(5.0, 6.5, dw) * (1 - sstep(6.5, 8.0, dw)) * .35

# sassi sparsi come prima nel deserto e verso Ràmses
DENS['sassi'] += ((X > 38) & (X < 133)) * .012 + ((X > -112) & (X < -42) & (Zg > -20)) * .008

# ================================================================ esclusioni (sentiero, enigmi, edifici, zone di gioco)
PUZ = [(-96, 6), (-81, 9), (-60, -12), (-44, -21), (-12, 6), (2, -4), (18, 5.2), (18, -.1), (56, 0), (84, -3), (108, 3), (127, 0)]
keep = np.ones_like(X)
keep *= sstep(2.4, 3.2, np.abs(Zg + np.sin(X * .05) * 1.2))           # sentiero
for (px, pz) in PUZ: keep *= sstep(2.5, 3.5, np.hypot(X - px, Zg - pz))
for (x0, x1, z0, z1) in [(-70, -50, -26, 99), (-95, -64, 8, 30), (-112, -92, 30, 99), (-49, -31, 25, 99), (-112, -92, -22, -4),
                         (13.5, 22.5, -3.7, 3.7), (-2.3, 6.3, -11.8, -6.2), (-79, -65, 31, 41), (-47, -37, -28, -25)]:
    keep *= 1 - box_mask(x0, x1, z0, z1, .2)
keep *= 1 - ((np.abs(X + 30) < 1.5) & (Zg > -26.5))                     # muro con portone tra Ràmses e Gosen
keep *= 1 - ((np.abs(X - 38) < 1.5) & (Zg > -26.5))
for k in DENS: DENS[k] *= keep
DENS['papiro'] *= 1 - box_mask(-47, -41, -28, -20)                       # l'approdo dell'enigma 4 resta libero


# ================================================================ 4. suolo: argilla, sabbia chiara, calpestio, fango (texture a 25 cm)
# Variazioni ampie che rompono la ripetizione della sabbia: chiazze di argilla del limo del Nilo, sabbia chiara portata
# dal vento, terra battuta dove si cammina, fango fresco attorno alla vasca dei mattoni e al pozzo.
SX = np.arange(X0, X1 + 1e-6, .25); SZ = np.arange(Z0, Z1 + 1e-6, .25); SXg, SZg = np.meshgrid(SX, SZ)
def fbm_np(x, z, seed, oct=4):
    s, a, f = 0, .5, 1
    for _ in range(oct): s = s + a * (vnoise(x * f + seed * 7.3, z * f - seed * 3.1) - .5); f *= 2.07; a *= .5
    return s * 2       # circa -1..1
def poly_dist_g(pts, Xg, Zg_):
    dmin = np.full_like(Xg, 1e9)
    for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
        vx, vz = bx - ax, bz - az; L2 = vx * vx + vz * vz + 1e-9
        t = np.clip(((Xg - ax) * vx + (Zg_ - az) * vz) / L2, 0, 1)
        dmin = np.minimum(dmin, np.hypot(Xg - (ax + t * vx), Zg_ - (az + t * vz)))
    return dmin
def bm(x0, x1, z0, z1, soft, Xg, Zg_):
    return sstep(x0 - soft, x0 + soft, Xg) * (1 - sstep(x1 - soft, x1 + soft, Xg)) * sstep(z0 - soft, z0 + soft, Zg_) * (1 - sstep(z1 - soft, z1 + soft, Zg_))
n1 = fbm_np(SXg / 22, SZg / 22, 1); n2 = fbm_np(SXg / 9, SZg / 9, 2); n3 = fbm_np(SXg / 3.5, SZg / 3.5, 3)
west = 1 - sstep(-34, -22, SXg)                    # Ràmses: piana di limo del Nilo
nile_d = np.abs(SZg + 30)
CLAY = sstep(.05, .35, n1 + .35 * n2) * (.35 + .65 * west) * (1 - sstep(38, 50, SXg))
CLAY = np.maximum(CLAY, (1 - sstep(6, 11, nile_d)) * sstep(3.5, 5, nile_d) * (SXg < 40) * sstep(-.2, .3, n2 + .3))   # limo sulle rive
CLAY = np.maximum(CLAY, bm(-100, -64, 8, 32, 2, SXg, SZg) * sstep(-.3, .2, n2) * .9)                                # cantiere dei mattoni
CLAY = np.maximum(CLAY, (1 - sstep(4, 9, np.hypot(SXg + 70, SZg - 20))) * .95)                                       # attorno alla vasca
PALE = sstep(.0, .3, -n1 + .4 * n3) * sstep(30, 46, SXg) * (SXg < 133)                                              # deserto: sabbia del vento
PALE = np.maximum(PALE, sstep(.2, .5, n2) * .5 * (1 - west) * (1 - sstep(4, 14, np.abs(SZg))) * (SXg > 38))
PALE *= 1 - CLAY * .8
# calpestio: sentiero, aie attorno al pozzo e alle case, cantiere, accampamenti, piste (piu' sotto, con le impronte)
path_d = np.abs(SZg + np.sin(SXg * .05) * 1.2)
TRAMP = (1 - sstep(1.2, 2.6, path_d + .5 * n3)) * (SXg < SEA_X)
TRAMP = np.maximum(TRAMP, (1 - sstep(3, 7, np.hypot(SXg + 12, SZg - 3) + n3)) * .9)                                  # pozzo di Gosen
HOUSES_G = [(-20, -14), (-4, 16), (10, -16), (29, -14), (31, 14), (-22, 18), (8, 16)]
for hx, hz in HOUSES_G:
    dz = hz - np.sign(hz) * 3.2                                                                                       # aia davanti alla porta
    TRAMP = np.maximum(TRAMP, (1 - sstep(1.5, 4, np.hypot((SXg - hx) * .8, SZg - dz) + n3 * .8)) * .85)
TRAMP = np.maximum(TRAMP, bm(-100, -64, 8, 32, 2, SXg, SZg) * sstep(-.4, .1, n2) * .8)
for (xa, xb, za, zb) in [(46, 66, 7, 28), (46, 66, -28, -7), (94, 126, 29, 40), (94, 126, -40, -29)]:
    TRAMP = np.maximum(TRAMP, bm(xa, xb, za, zb, 3, SXg, SZg) * sstep(-.5, .2, n2) * .7)
TRAMP = np.maximum(TRAMP, (1 - sstep(1.5, 4, np.hypot(SXg - 2, SZg + 9) + n3)) * .7)                                 # recinto delle pecore
MUDF = (1 - sstep(3.2, 6.5, np.hypot(SXg + 70, SZg - 20) + 1.3 * n2 + .6 * n3)) * sstep(-.2, .25, n3 + .25)           # schizzi e pozze attorno alla vasca
MUDF = np.maximum(MUDF, (1 - sstep(1.2, 2.6, np.hypot(SXg + 12, SZg - 3) + .6 * n3)) * sstep(1.0, 1.3, np.hypot(SXg + 12, SZg - 3)) * .8)   # acqua versata al pozzo

# ================================================================ 5. piste, impronte, solchi dei carri
# piste a mano: dal punto A al punto B con curve morbide; ogni pista e' percorsa da piu' persone
rs = np.random.RandomState(41)
def trail(a, b, wig=1.2, step=1.5):
    a, b = np.array(a, float), np.array(b, float); L = np.linalg.norm(b - a); n = max(2, int(L / step))
    t = np.linspace(0, 1, n); p = a[None] + (b - a)[None] * t[:, None]; nrm = np.array([-(b - a)[1], (b - a)[0]]) / max(L, 1e-6)
    ph = rs.uniform(0, 6.3); off = wig * (np.sin(t * np.pi * rs.uniform(1, 2.5) + ph) * np.sin(t * np.pi)) * min(1, L / 10)
    return p + nrm[None] * off[:, None]
TRAILS = []
PIT, WELL = (-70, 20), (-12, 3)
for b in [(-84, 13), (-80, 24.2), (-90, 24.5), (-76, 13), (-96.5, 19.5), (-73, 14), (-70, 8), (-64, 25)]: TRAILS.append(trail(PIT, b))
for hx, hz in HOUSES_G: TRAILS.append(trail(WELL, (hx, hz - np.sign(hz) * 3.0), wig=2.5))
TRAILS += [trail(WELL, (2, -6.8)), trail((2, -6.8), (8, -1.5)), trail((-12, 3), (-12, -1.8))]
for cx, cz in [(56, 17), (56, -17), (110, 34), (110, -34)]: TRAILS.append(trail((cx, np.sign(cz) * 2), (cx + rs.uniform(-3, 3), cz), wig=2))
for fx, fz in [(60, 5), (112, 9), (103, -9), (52, -6)]: TRAILS.append(trail((fx, fz), (fx + rs.uniform(-6, 6), np.sign(fz) * 1.5), wig=1))
for tr in TRAILS:
    d = poly_dist_g(tr, SXg, SZg); TRAMP = np.maximum(TRAMP, (1 - sstep(.35, 1.1, d)) * .75)
# solchi dei carri: dal magazzino in costruzione al cantiere e lungo la strada fino al muro di Gosen (Esodo 1:11)
RUTS = [trail((-72, 31), (-78, 24), wig=.6, step=.5), trail((-78, 24), (-90, 10), wig=.8, step=.5),
        np.array([[x, -np.sin(x * .05) * 1.2 + .9] for x in np.arange(-124, -31, .5)]), trail((-90, 10), (-96, 1.5), wig=.5, step=.5),
        trail((-64, 30), (-61, 2.2), wig=.7, step=.5)]
for rt in RUTS:
    d = poly_dist_g(rt, SXg, SZg); TRAMP = np.maximum(TRAMP, (1 - sstep(.6, 1.4, d)) * .6)
SUOLO = np.stack([CLAY, PALE, TRAMP, MUDF], -1)


# ================================================================ 6. oggetti sparsi del kit e macchie: densita' per i Geometry Nodes
def at(arr):   # dalla griglia a 25 cm a quella a 50 cm del terreno
    return arr[::2, ::2][:NZ, :NX]
keepO = np.ones_like(X)
keepO *= sstep(2.2, 3.0, np.abs(Zg + np.sin(X * .05) * 1.2))
for (px, pz) in PUZ: keepO *= sstep(3.0, 4.5, np.hypot(X - px, Zg - pz))
for (x0, x1, z0, z1) in [(-112, -92, 30, 99), (-49, -31, 25, 99), (-112, -92, -22, -4), (13.5, 22.5, -3.7, 3.7), (-2.3, 6.3, -11.8, -6.2),
                         (-79, -65, 31, 41), (-47, -37, -28, -25), (-92.6, -75, 13.4, 23.6), (-73.6, -66.4, 16.4, 23.6)]:
    keepO *= 1 - box_mask(x0, x1, z0, z1, .3)
keepO *= (np.abs(X + 30) > 2) * (np.abs(X - 38) > 2) * (np.abs(Zg + 30) > 8) * (X < 132)
ramses = box_mask(-104, -60, 6, 34, 2); gos = box_mask(-28, 36, -24, 24, 2) * (1 - box_mask(-27, -9, 24, 41)) * (1 - box_mask(12, 30, 22, 40))
camps = sum(box_mask(xa, xb, za, zb, 2) for (xa, xb, za, zb) in [(46, 66, 7, 28), (46, 66, -28, -7), (94, 126, 29, 40), (94, 126, -40, -29)])
near_house = np.zeros_like(X)
for hx, hz in HOUSES_G:
    d = np.hypot((X - hx) * .7, Zg - hz); near_house = np.maximum(near_house, sstep(2.8, 3.6, d) * (1 - sstep(5.5, 8, d)))
near_fire = np.zeros_like(X)
for fx, fz in [(60, 5), (112, 9), (103, -9), (52, -6), (-12, 3)]: d = np.hypot(X - fx, Zg - fz); near_fire = np.maximum(near_fire, sstep(1.2, 1.8, d) * (1 - sstep(3, 5, d)))
pitd = np.hypot(X + 70, Zg - 20)
OGD = {
  'og_paglia':        ramses * box_mask(-101, -93, 12, 30, 1) * .05 + gos * near_house * .004,
  'og_covoni':        ramses * box_mask(-101, -92, 10, 30, 1) * .05 + gos * near_house * .012 + gos * box_mask(-30, 32, 19, 24, 1) * .03,
  'og_cesta':         ramses * .008 + (sstep(3.4, 4, pitd) * (1 - sstep(5, 7, pitd))) * .12 + gos * near_house * .03 + camps * .006,
  'og_ceste':         gos * near_house * .025 + camps * .005 + ramses * .002,
  'og_giara_rotta':   ramses * .01 + gos * near_house * .025 + camps * .005,
  'og_cocci':         ramses * .03 + gos * .006 + camps * .005 + (np.abs(Zg + np.sin(X * .05) * 1.2) < 5) * (X > -125) * (X < 132) * .002,
  'og_stuoia':        camps * .01 + gos * near_house * .015,
  'og_stuoia_rotolo': camps * .008 + gos * near_house * .01,
  'og_legna':         near_fire * .09 + gos * near_house * .012 + camps * .002,
  'og_fascine':       near_fire * .05 + gos * near_house * .018 + camps * .003,
}
for k, v in OGD.items(): DENS[k] = v * keepO * 3.5
# macchie di fango attorno alla vasca e al pozzo
DENS['fango'] = at(MUDF) * 1.6 + (1 - sstep(3.0, 3.6, pitd)) * sstep(2.7, 3.0, pitd) * 3
# impronte sparse sul sentiero e sulle aie (oltre a quelle lungo le piste), zoccoli delle greggi verso est (Esodo 12:38)
DENS['impronte'] = at(TRAMP) * 1.2
DENS['zoccoli'] = ((1 - sstep(1.5, 3.2, np.abs(Zg + np.sin(X * .05) * 1.2))) * sstep(-34, -20, X) * (X < 132) * 1.6
                   + (1 - sstep(2, 6, np.hypot(X - 2, Zg + 9))) * 3 + camps * .4)

# ================================================================ 7. dune ai lati del cammino nel deserto
# Da Succot a Piairot il sentiero corre in un corridoio libero; ai lati la sabbia sale in dune oblique (sopravento
# dolce, sottovento ripido) fino a 3-4 m: fanno da quinte, chiudono lo sguardo ai lati e lo spingono avanti.
CAMP_BOX = [(46, 66, 7, 28), (46, 66, -28, -7), (94, 126, 29, 40), (94, 126, -40, -29)]
def dunes(Xg, Zg_):
    zz = np.abs(Zg_ + np.sin(Xg * .05) * 1.2)
    A = sstep(9, 20, zz) * sstep(40, 47, Xg) * (1 - sstep(123, 129, Xg)) * (1 - sstep(44, 50, zz))
    for (xa, xb, za, zb) in CAMP_BOX: A *= 1 - bm(xa - 3, xb + 3, za - 3, zb + 3, 3, Xg, Zg_)
    for (px, pz) in PUZ: A *= sstep(6, 10, np.hypot(Xg - px, Zg_ - pz))
    A *= sstep(8, 14, np.hypot(Xg - 118, Zg_ + 12))          # dove sta la colonna di nuvola
    ph = Xg * .055 + Zg_ * .022 + fbm_np(Xg / 30, Zg_ / 30, 7) * 1.2
    r = ph - np.floor(ph)
    prof = np.where(r < .72, sstep(0, .72, r) ** 1.3, 1 - sstep(.72, 1, r))
    return A * (2.2 + 1.6 * (fbm_np(Xg / 18, Zg_ / 18, 8) + .5)) * prof
DUNE = dunes(X, Zg); OFF += DUNE
DUNE_S = dunes(SXg, SZg)
SUOLO[..., 1] = np.maximum(SUOLO[..., 1], np.clip(DUNE_S / 3, 0, 1) * .8)      # creste di sabbia chiara
SUOLO[..., 2] *= 1 - np.clip(DUNE_S / 1.5, 0, 1)                                  # nessun calpestio sulle dune
# speroni di roccia sparsi sui fianchi delle dune (Geometry Nodes, come le piante)
slope = sstep(.4, 1.5, DUNE) * (1 - sstep(2.6, 3.6, DUNE))
DENS['og_roccia'] = slope * .7 * (X > 70); DENS['og_roccia_grande'] = slope * .6 * (X > 74) * (np.abs(Zg) > 18)   # Poisson: la distanza minima comanda, il fattore sfoltisce

# ================================================================ mesh in Blender e Geometry Nodes
H = BASE + OFF
me = bpy.data.meshes.new('terreno')
verts = np.stack([X.ravel(), -Zg.ravel(), H.ravel()], 1).astype(np.float32)
ii = np.arange(NX * NZ).reshape(NZ, NX)
quads = np.stack([ii[:-1, :-1].ravel(), ii[:-1, 1:].ravel(), ii[1:, 1:].ravel(), ii[1:, :-1].ravel()], 1)
me.vertices.add(len(verts)); me.vertices.foreach_set('co', verts.ravel())
me.loops.add(quads.size); me.loops.foreach_set('vertex_index', quads[:, ::-1].ravel().astype(np.int32))
me.polygons.add(len(quads)); me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32))
me.update(calc_edges=True)
for k, arr in DENS.items():
    a = me.attributes.new(f'dens_{k}', 'FLOAT', 'POINT'); a.data.foreach_set('value', arr.ravel().astype(np.float32))
for k, arr in (('terra', DIRT), ('verde', GREEN), ('bagnato', WET)):
    a = me.attributes.new(k, 'FLOAT', 'POINT'); a.data.foreach_set('value', np.clip(arr, 0, 1).ravel().astype(np.float32))
terr = bpy.data.objects.new('terreno', me); scn.collection.objects.link(terr)
for p in me.polygons: p.use_smooth = True

def scatter_group(name, dmin, dmax, seed):
    """Geometry Nodes: punti di Poisson con densita' dall'attributo dens_<nome>, rotazione e scala casuali."""
    ng = bpy.data.node_groups.new(f'distribuisci_{name}', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N = ng.nodes; L = ng.links.new
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
    att = N.new('GeometryNodeInputNamedAttribute'); att.data_type = 'FLOAT'; att.inputs['Name'].default_value = f'dens_{name}'
    dist = N.new('GeometryNodeDistributePointsOnFaces'); dist.distribute_method = 'POISSON'
    dist.inputs['Distance Min'].default_value = dmin; dist.inputs['Density Max'].default_value = dmax; dist.inputs['Seed'].default_value = seed
    rot = N.new('FunctionNodeRandomValue'); rot.data_type = 'FLOAT'; rot.inputs['Min'].default_value = 0; rot.inputs['Max'].default_value = 6.2832; rot.inputs['Seed'].default_value = seed + 1
    sca = N.new('FunctionNodeRandomValue'); sca.data_type = 'FLOAT'; sca.inputs['Min'].default_value = .75; sca.inputs['Max'].default_value = 1.3; sca.inputs['Seed'].default_value = seed + 2
    p2v = N.new('GeometryNodePointsToVertices')
    st1 = N.new('GeometryNodeStoreNamedAttribute'); st1.data_type = 'FLOAT'; st1.inputs['Name'].default_value = 'rot'
    st2 = N.new('GeometryNodeStoreNamedAttribute'); st2.data_type = 'FLOAT'; st2.inputs['Name'].default_value = 'scala'
    L(gi.outputs[0], dist.inputs['Mesh']); L(att.outputs['Attribute'], dist.inputs['Density Factor'])
    L(dist.outputs['Points'], p2v.inputs['Points'])
    L(p2v.outputs['Mesh'], st1.inputs['Geometry']); L(rot.outputs['Value'], st1.inputs['Value'])
    L(st1.outputs['Geometry'], st2.inputs['Geometry']); L(sca.outputs['Value'], st2.inputs['Value'])
    L(st2.outputs['Geometry'], go.inputs[0])
    return ng

SPEC = {'papiro': (.42, 1.6, 3), 'canne': (.32, 3.2, 5), 'orzo': (.36, 4.0, 7), 'sassi': (.45, 1.4, 9),
        # oggetti del kit: la densita' e' gia' in punti per m2 (OGD), la distanza minima li tiene separati
        'og_paglia': (4.0, 1, 21), 'og_covoni': (2.5, 1, 22), 'og_cesta': (1.4, 1, 23), 'og_ceste': (3.0, 1, 24), 'og_giara_rotta': (2.5, 1, 25),
        'og_cocci': (1.5, 1, 26), 'og_stuoia': (2.4, 1, 27), 'og_stuoia_rotolo': (2.4, 1, 28), 'og_legna': (2.0, 1, 29), 'og_fascine': (1.8, 1, 30),
        # decal: macchie di fango, impronte sparse, zoccoli
        'og_roccia': (6.5, 1, 34), 'og_roccia_grande': (9.0, 1, 35),
        'fango': (.35, 1, 31), 'impronte': (.45, 1, 32), 'zoccoli': (.3, 1, 33)}
POINTS = {}
for name, (dmin, dmax, seed) in SPEC.items():
    o = bpy.data.objects.new(f'piante_{name}', me); scn.collection.objects.link(o)
    mod = o.modifiers.new('distribuisci', 'NODES'); mod.node_group = scatter_group(name, dmin, dmax, seed)
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg); em = ev.to_mesh()
    n = len(em.vertices); co = np.empty(n * 3, np.float32); em.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    r = np.empty(n, np.float32); s = np.empty(n, np.float32)
    if n: em.attributes['rot'].data.foreach_get('value', r); em.attributes['scala'].data.foreach_get('value', s)
    POINTS[name] = np.stack([co[:, 0], -co[:, 1], r, s], 1).astype(np.float32)
    ev.to_mesh_clear(); print(name, n, 'punti')


# impronte in fila lungo le piste: Geometry Nodes su curve (ricampiona a passo d'uomo, punti con tangente),
# poi piede sinistro e destro alternati di lato. Ogni pista e' percorsa da due o tre persone.
def walkers():
    out = []
    for tr in TRAILS:
        for w in range(rs.randint(2, 4)):
            tang = np.gradient(tr, axis=0); tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
            nrm = np.stack([-tang[:, 1], tang[:, 0]], 1); off = rs.uniform(-.45, .45) + .15 * np.sin(np.arange(len(tr)) * rs.uniform(.3, .8))
            p = tr + nrm * off[:, None]; out.append(p if rs.rand() < .5 else p[::-1])
    return out
def curve_points(name, polylines, step, seed):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    for pl in polylines:
        sp = cu.splines.new('POLY'); sp.points.add(len(pl) - 1)
        for i, (x, z) in enumerate(pl): sp.points[i].co = (x, -z, 0, 1)
    o = bpy.data.objects.new(name, cu); scn.collection.objects.link(o)
    ng = bpy.data.node_groups.new(f'passi_{name}', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N = ng.nodes; L = ng.links.new; gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
    rsm = N.new('GeometryNodeResampleCurve'); rsm.inputs['Mode'].default_value = 'Length'; rsm.inputs['Length'].default_value = step
    c2p = N.new('GeometryNodeCurveToPoints'); c2p.mode = 'EVALUATED'
    tan = N.new('GeometryNodeInputTangent'); idx = N.new('GeometryNodeInputIndex')
    st = N.new('GeometryNodeStoreNamedAttribute'); st.data_type = 'FLOAT_VECTOR'; st.domain = 'POINT'; st.inputs['Name'].default_value = 'tan'
    st2 = N.new('GeometryNodeStoreNamedAttribute'); st2.data_type = 'INT'; st2.domain = 'POINT'; st2.inputs['Name'].default_value = 'passo'
    p2v = N.new('GeometryNodePointsToVertices')
    L(gi.outputs[0], rsm.inputs['Curve']); L(rsm.outputs['Curve'], st.inputs['Geometry']); L(tan.outputs['Tangent'], st.inputs['Value'])
    L(st.outputs['Geometry'], c2p.inputs['Curve']); L(c2p.outputs['Points'], st2.inputs['Geometry']); L(idx.outputs['Index'], st2.inputs['Value'])
    L(st2.outputs['Geometry'], p2v.inputs['Points']); L(p2v.outputs['Mesh'], go.inputs[0])
    mod = o.modifiers.new('passi', 'NODES'); mod.node_group = ng
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg); em = ev.to_mesh()
    n = len(em.vertices); co = np.empty(n * 3, np.float32); em.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    tn = np.empty(n * 3, np.float32); em.attributes['tan'].data.foreach_get('vector', tn); tn = tn.reshape(-1, 3)
    ix = np.empty(n, np.int32); em.attributes['passo'].data.foreach_get('value', ix); ev.to_mesh_clear()
    return co[:, 0], -co[:, 1], tn[:, 0], -tn[:, 1], ix
x_, z_, tx, tz, ix = curve_points('piste', walkers(), .36, 41)
side = np.where(ix % 2 == 0, 1.0, -1.0)          # destro, sinistro
nx_, nz_ = -tz, tx; nn = np.hypot(nx_, nz_) + 1e-9
px, pz = x_ + nx_ / nn * side * .09, z_ + nz_ / nn * side * .09
yaw = np.arctan2(tx, tz) + rs.normal(0, .12, len(px))
keepT = rs.rand(len(px)) > .25                     # qualche impronta e' gia' stata cancellata dal vento
POINTS['impronte_pista'] = np.stack([px, pz, yaw, side * rs.uniform(.92, 1.08, len(px))], 1)[keepT].astype(np.float32)
print('impronte lungo le piste', int(keepT.sum()))

# ================================================================ texture delle macchie (decal) e dei solchi
import cv2
def decal_atlas():
    C = 256; A = np.ones((C * 2, C * 4, 4), np.float32); A[..., 3] = 0
    yy, xx = np.mgrid[0:C, 0:C].astype(np.float32) / C
    def put(i, rgb, a):
        r, c = divmod(i, 4); A[r * C:(r + 1) * C, c * C:(c + 1) * C, :3] = rgb; A[r * C:(r + 1) * C, c * C:(c + 1) * C, 3] = np.clip(a, 0, 1)
    def foot(sandal=False):
        # pianta del piede destro (lunghezza lungo y): tallone, arco, avampiede e dita; dentro piu' scura, bordo un po' chiaro
        u, v = (xx - .5) * 2.4, (yy - .5) * 1.2
        heel = ((u - .02) / .24) ** 2 + ((v + .34) / .13) ** 2; ball = ((u + .03) / .33) ** 2 + ((v - .12) / .2) ** 2
        arch = np.where((v > -.3) & (v < .05), np.abs(u + .05 * (v + .3)) / (.16 + .12 * (v + .3) / .35), 9)
        f = np.minimum(np.minimum(heel, ball), arch ** 2)
        if not sandal:
            for k, (tu, tv, tr) in enumerate([(-.18, .38, .09), (-.05, .41, .07), (.06, .4, .065), (.15, .37, .06), (.23, .32, .055)]):
                f = np.minimum(f, ((u - tu) ** 2 + (v - tv) ** 2) / tr ** 2)
        else: f = np.minimum(f, ((u + .02) / .3) ** 2 + ((v - .3) / .14) ** 2)
        core = 1 - sstep(.7, 1.0, f); rim = sstep(.9, 1.2, f) * (1 - sstep(1.2, 1.8, f))
        rgb = np.ones((C, C, 3)) * (1 - .32 * core[..., None]) * np.array([1, .98, .96]) + rim[..., None] * .07
        return rgb, np.maximum(core, rim * .8)
    def hoof():
        u, v = (xx - .5) * 2, (yy - .5) * 2; a = np.zeros_like(u)
        for (cu, cv) in [(-.3, .35), (.3, .35), (-.32, -.4), (.28, -.42)]:   # due coppie di unghie divise (pecore e capre)
            for s in (-1, 1): a = np.maximum(a, 1 - sstep(.6, 1, ((u - cu - s * .07) / .065) ** 2 + ((v - cv) / .14) ** 2))
        return np.ones((C, C, 3)) * (1 - .38 * a[..., None]), a
    def splat(seed):
        r = np.random.RandomState(seed); u, v = (xx - .5) * 2, (yy - .5) * 2; ang = np.arctan2(v, u); rad = np.hypot(u, v)
        edge = .55 + sum(r.uniform(.03, .1) * np.sin(ang * k + r.uniform(0, 6)) for k in range(2, 9))
        a = 1 - sstep(edge - .12, edge, rad)
        for k in range(10):                     # schizzi attorno
            cu, cv, cr = r.uniform(-.9, .9), r.uniform(-.9, .9), r.uniform(.03, .09); a = np.maximum(a, 1 - sstep(cr * .6, cr, np.hypot(u - cu, v - cv)))
        wet = .5 + .5 * (1 - sstep(.0, edge, rad))
        rgb = np.ones((C, C, 3)) * (1 - .55 * a[..., None] * wet[..., None]) * np.array([1, .93, .86])
        return rgb, a * .95
    def blob():
        rad = np.hypot(xx - .5, yy - .5) * 2; a = np.exp(-rad ** 2 * 3.5) * (1 - sstep(.85, 1, rad))
        return np.ones((C, C, 3)) * .45, a * .8
    for i, (rgb, a) in enumerate([foot(), foot(True), hoof(), splat(3), splat(8), splat(13), blob(), blob()]): put(i, rgb, a)
    A = (np.clip(A, 0, 1) * 255 + .5).astype(np.uint8)
    cv2.imwrite(os.path.join(REPO, 'tex', 'decal_suolo.webp'), cv2.cvtColor(A, cv2.COLOR_RGBA2BGRA), [cv2.IMWRITE_WEBP_QUALITY, 101])
def rut_tex():
    # striscia di 1,7 m (x) per 3,4 m (y), ripetibile lungo il solco: due solchi con fondo compatto e cordoli di terra smossa
    W, H = 128, 256; u = (np.arange(W) + .5) / W * 1.7 - .85; v = np.arange(H) / H
    r = np.random.RandomState(5); g = np.zeros((H, W))
    for s in (-1, 1):
        c = s * .55 + .02 * np.sin(v * 2 * np.pi * 2 + s)[:, None]
        d = np.abs(u[None] - c)
        g += (1 - sstep(.04, .09, d)) * 1.0 - (sstep(.08, .11, d) * (1 - sstep(.13, .2, d))) * .6
    g += .15 * (r.rand(H, W) - .5); g = cv2.GaussianBlur(g.astype(np.float32), (0, 0), 1.2)
    edge = 1 - sstep(.7, .85, np.abs(u))[None]
    rgb = np.ones((H, W, 3)) * (1 - .3 * np.clip(g, 0, 1)[..., None]) + .06 * np.clip(-g, 0, 1)[..., None]
    a = np.clip(np.abs(g) * 1.4, 0, 1) * edge
    A = (np.clip(np.dstack([rgb, a]), 0, 1) * 255 + .5).astype(np.uint8)
    cv2.imwrite(os.path.join(REPO, 'tex', 'solchi.webp'), cv2.cvtColor(A, cv2.COLOR_RGBA2BGRA), [cv2.IMWRITE_WEBP_QUALITY, 101])
decal_atlas(); rut_tex()
SU = (np.clip(SUOLO, 0, 1) * 255 + .5).astype(np.uint8)
cv2.imwrite(os.path.join(REPO, 'models', 'env', 'terreno_suolo.png'), cv2.cvtColor(SU, cv2.COLOR_RGBA2BGRA), [cv2.IMWRITE_PNG_COMPRESSION, 9])   # PNG: i quattro canali restano indipendenti (WebP mescola i colori e azzera quelli sotto l'alfa nulla)

# ================================================================ esportazione
hdr = {'x0': X0, 'z0': Z0, 'dx': DX, 'nx': NX, 'nz': NZ, 'piante': {k: len(v) for k, v in POINTS.items()},
       'suolo': [X0 - .125, Z0 - .125, len(SX) * .25, len(SZ) * .25], 'solchi': [[round(float(c), 2) for p in rt for c in p] for rt in RUTS]}
off_mm = np.clip(np.round(OFF * 1000), -32000, 32000).astype(np.int16)
spl = (np.clip(np.stack([DIRT, GREEN, WET], -1), 0, 1) * 255 + .5).astype(np.uint8)
js = json.dumps(hdr).encode(); js += b' ' * ((4 - (len(js) + 8) % 4) % 4)
body = off_mm.tobytes() + spl.tobytes(); body += b'\0' * ((4 - len(body) % 4) % 4)
for k in hdr['piante']: body += POINTS[k].tobytes()
out = os.path.join(REPO, 'models', 'env', 'terreno.bin')
with open(out, 'wb') as f: f.write(b'TERR' + struct.pack('<I', len(js)) + js + body)
print('terreno.bin', os.path.getsize(out) // 1024, 'kB', hdr['piante'])
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'terreno.blend'))
