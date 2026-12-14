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

SPEC = {'papiro': (.42, 1.6, 3), 'canne': (.32, 3.2, 5), 'orzo': (.36, 4.0, 7), 'sassi': (.45, 1.4, 9)}
POINTS = {}
for name, (dmin, dmax, seed) in SPEC.items():
    o = bpy.data.objects.new(f'piante_{name}', me); scn.collection.objects.link(o)
    mod = o.modifiers.new('distribuisci', 'NODES'); mod.node_group = scatter_group(name, dmin, dmax, seed)
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg); em = ev.to_mesh()
    n = len(em.vertices); co = np.empty(n * 3, np.float32); em.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    r = np.empty(n, np.float32); s = np.empty(n, np.float32)
    em.attributes['rot'].data.foreach_get('value', r); em.attributes['scala'].data.foreach_get('value', s)
    POINTS[name] = np.stack([co[:, 0], -co[:, 1], r, s], 1).astype(np.float32)
    ev.to_mesh_clear(); print(name, n, 'punti')

# ================================================================ esportazione
hdr = {'x0': X0, 'z0': Z0, 'dx': DX, 'nx': NX, 'nz': NZ, 'piante': {k: len(v) for k, v in POINTS.items()}}
off_mm = np.clip(np.round(OFF * 1000), -32000, 32000).astype(np.int16)
spl = (np.clip(np.stack([DIRT, GREEN, WET], -1), 0, 1) * 255 + .5).astype(np.uint8)
js = json.dumps(hdr).encode(); js += b' ' * ((4 - (len(js) + 8) % 4) % 4)
body = off_mm.tobytes() + spl.tobytes(); body += b'\0' * ((4 - len(body) % 4) % 4)
for k in hdr['piante']: body += POINTS[k].tobytes()
out = os.path.join(REPO, 'models', 'env', 'terreno.bin')
with open(out, 'wb') as f: f.write(b'TERR' + struct.pack('<I', len(js)) + js + body)
print('terreno.bin', os.path.getsize(out) // 1024, 'kB', hdr['piante'])
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'terreno.blend'))
