# Fuga dall'Egitto - luce coerente fra ambienti e personaggi.
#
#   python3 luce_ambiente.py CARTELLA [--samples 64] [--pano 256]
#
# Ingresso: CARTELLA/bake_ambiente.glb, esportato dal gioco (?esporta-luce): tutto il fisso, piante e montagne
# comprese; qui si aggiungono il mare e, per il finale, le pareti d'acqua aperte (blender/mare_diviso_raw.glb).
#
# 1. Sonde di luce: una griglia di punti a 1 m dal suolo (ogni 4 m su tutta l'area, ogni 60 cm dentro la casa della
#    famiglia). Ogni sonda e' un cubetto di sei facce: Cycles cuoce sulle facce la luce che arriva da ciascuna delle
#    sei direzioni (una «ambient cube»). Cinque luci separate, che il gioco mescola secondo l'ora:
#      cielo    il cielo (radianza 1), luce diretta e rimbalzi
#      sole     i soli rimbalzi del sole di giorno (la luce diretta col sole la calcola il gioco, con le ombre)
#      luna     i soli rimbalzi della luna piena
#      lucerna  i soli rimbalzi della lucerna della casa (anche lei e' una luce del gioco)
#      fuochi   braci, forni e finestre accese della notte di Pasqua, luce diretta e rimbalzi
#    Unita': irradianza con il sole a 1 e le luci puntiformi a 1 W/sr; il gioco moltiplica per le sue intensita'.
# 2. Immagini d'ambiente per zona: panoramiche 256 x 128 a 1,6 m d'altezza, con il cielo trasparente (lo mette il gioco,
#    che lo cambia con l'ora) e tre passate: sole, luna, cielo. Il gioco le compone con la luce del momento e le usa per
#    i riflessi e la luce d'ambiente degli oggetti fissi.
#
# Uscita: models/env/sonde.webp, models/env/ambiente_<zona>.webp, js/luce_ambiente.js (griglie, massimi, zone).
# Dentro la casa il gioco usa l'ambiente di Gosen attenuato: la luce vi arriva solo di rimbalzo dalla porta e una
# panoramica cosi' piccola resterebbe rumorosa.
# Coordinate: X Blender = x del gioco, Y Blender = -z, Z = altezza.
import bpy, bmesh, sys, os, math, time, json
import numpy as np, cv2
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); OUT = os.path.join(REPO, 'models', 'env')
SRC = next((a for a in sys.argv[1:] if os.path.isdir(a)), '/home/claude/luce_in')
def arg(n, d): return int(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
SAMPLES, PW = arg('--samples', 64), arg('--pano', 256)
SEA_X, SEA_Y = 134.0, .22
LAMP = (18.1, .78, -1.15)                                   # lucerna (come houseLamp nel gioco)
FIRES = json.loads(open(os.path.join(REPO, 'js', 'notte.js')).read().split('NOTTE = ', 1)[1].rstrip().rstrip(';'))['fuochi']
DAY = (50, 200); NIGHT = (32, 100)                          # elevazione e azimut della luce principale (PH.day, PH.night del gioco)
G1 = dict(x0=-130, z0=-56, nx=116, nz=29, step=4.0)         # griglia esterna
G2 = dict(x0=14.0, z0=-4.4, nx=14, nz=10, step=.6)          # dentro la casa della famiglia
G3 = dict(x0=-68.0, z0=-15.0, nx=17, nz=9, step=1.0)        # davanti al portico del palazzo (Mose' e Aronne): le sonde ogni 4 m cadrebbero sotto la copertura
GRIDS = (G1, G2, G3)
ZONE = {   # nome: (x, z) degli occhi; il gioco sceglie la zona come fa per «Ti trovi»
  'ramses': (-78, 18), 'gosen': (4, 0), 'succot': (55, 0), 'etham': (84, 0), 'piairot': (112, 2), 'mare': (190, 0),
}
def g2b(x, y, z): return Vector((x, -z, y))
def gdir(el, az):   # come THREE.Vector3.setFromSphericalCoords(1, 90-el, az) nel gioco
    ph, th = math.radians(90 - el), math.radians(az)
    return np.array([math.sin(ph) * math.sin(th), math.cos(ph), math.sin(ph) * math.cos(th)])

t00 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True); scn = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, 'bake_ambiente.glb'))
print('ambiente:', len(bpy.data.objects), 'oggetti', round(time.time() - t00), 's')
terr = [o for o in scn.objects if o.type == 'MESH' and o.name.startswith('TERRENO')]
casa = next((o for o in scn.objects if o.type == 'MESH' and o.name.startswith('casa|')), None)
for o in scn.objects:
    if o.name.startswith('porta'): o.hide_render = True; o.hide_viewport = True   # porta della famiglia aperta, come nella notte di Pasqua

# materiali: opachi col loro colore; finestre e braci luminose solo nella passata dei fuochi
EMIT = []
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = m.node_tree.nodes.get('Principled BSDF')
    if not b: continue
    if m.name.startswith('finestra_luce'): EMIT.append((b, (1, .62, .3, 1), 9))
    elif m.name.startswith('fuoco'): EMIT.append((b, (1, .42, .12, 1), 14))
    b.inputs['Emission Strength'].default_value = 0
def emissive(on):
    for b, c, s in EMIT: b.inputs['Emission Color'].default_value = c; b.inputs['Emission Strength'].default_value = s if on else 0

# il mare (nel gioco e' uno shader a parte e non viene esportato) e le pareti d'acqua del finale
def mat(name, col, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough; return m
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=.5)
me = bpy.data.meshes.new('mare'); bm.to_mesh(me); bm.free(); me.materials.append(mat('mare', (.02, .09, .11), .08))
sea = bpy.data.objects.new('mare', me); scn.collection.objects.link(sea); sea.scale = (1600, 2000, 1); sea.location = (SEA_X + 800, 0, SEA_Y)
walls = []
bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, 'mare_diviso_raw.glb'))
wsrc = next(o for o in scn.objects if o.name.startswith('mare_parete'))
wsrc.data.shape_keys.animation_data_clear()        # la clip «apertura» importata riporterebbe il mare chiuso al fotogramma 0
for kb in wsrc.data.shape_keys.key_blocks: kb.value = 0
wsrc.data.shape_keys.key_blocks['aperto'].value = 1
wsrc.data.materials.clear(); wsrc.data.materials.append(mat('parete', (.03, .2, .24), .1))
wsrc.location = (SEA_X, 0, 0); w2 = wsrc.copy(); scn.collection.objects.link(w2); w2.scale = (1, -1, 1); walls = [wsrc, w2]
def walls_on(on):
    for o in walls: o.hide_render = not on
    sea.hide_render = on          # con le pareti aperte il passaggio e' asciutto

scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.max_bounces = 3; scn.cycles.diffuse_bounces = 3
scn.cycles.use_denoising = False
world = bpy.data.worlds.new('luce'); scn.world = world; world.use_nodes = True; BG = world.node_tree.nodes['Background']
def sky(strength): BG.inputs['Color'].default_value = (1, 1, 1, 1); BG.inputs['Strength'].default_value = strength
LIGHTS = []
def light(kind, name, **k):
    l = bpy.data.lights.new(name, kind)
    for a, v in k.items(): setattr(l, a, v)
    o = bpy.data.objects.new(name, l); scn.collection.objects.link(o); LIGHTS.append(o); return o
def sun_at(el, az):
    d = gdir(el, az); o = light('SUN', 'sole', energy=1.0, angle=math.radians(.6))
    v = Vector(g2b(*d)); o.rotation_euler = (-v).to_track_quat('-Z', 'Y').to_euler(); return o
def clear_lights():
    for o in LIGHTS: bpy.data.objects.remove(o)
    LIGHTS.clear()
# luce puntiforme da 4*pi W = 1 W/sr: a d metri da' irradianza 1/d^2, come una PointLight del gioco d'intensita' 1
def lamp(p, name, col=(1, 1, 1), I=1.0): o = light('POINT', name, energy=4 * math.pi * I, color=col, shadow_soft_size=.05); o.location = g2b(*p); return o

# ------------------------------------------------------------------ 1. sonde
SOLO_PANO = '--solo-ambiente' in sys.argv
dg = bpy.context.evaluated_depsgraph_get()
def bvh_of(objs):
    bm = bmesh.new()
    for o in objs:
        e = o.evaluated_get(dg); m = e.to_mesh(); m.transform(o.matrix_world); bm.from_mesh(m); e.to_mesh_clear()
    t = BVHTree.FromBMesh(bm); bm.free(); return t
T_TERR = bvh_of(terr)
solid = [o for o in scn.objects if o.type == 'MESH' and o not in walls and o is not sea and not o.hide_render]
T_ALL = bvh_of(solid + walls)
def ground(x, z):
    hit = T_TERR.ray_cast(g2b(x, 200, z), Vector((0, 0, -1)))
    return hit[0].z if hit[0] else 0.0

FACES = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]    # +x -x +y -y +z -z del gioco
order = ['cielo', 'sole', 'luna', 'lucerna', 'fuochi']
if SOLO_PANO: MAXS = json.loads(open(os.path.join(REPO, 'js', 'luce_ambiente.js')).read().split('LUCE_AMBIENTE = ', 1)[1].rstrip().rstrip(';'))['massimi']
probes = []   # (griglia, i, j, posizione nel gioco)
if SOLO_PANO: G_ITER = ()
else: G_ITER = GRIDS
for gi, G in enumerate(G_ITER):
    for j in range(G['nz']):
        for i in range(G['nx']):
            x, z = G['x0'] + i * G['step'], G['z0'] + j * G['step']
            probes.append((gi, i, j, (x, ground(x, z) + 1.0, z)))
if not SOLO_PANO:
    # sonda di taratura: alta sopra il terreno, vede solo cielo sopra
    probes.append((-1, 0, 0, (0.0, 600.0, 0.0)))
    N = len(probes); NC = N * 6; CELL = 4; PER = int(math.ceil(math.sqrt(NC))); ATL = PER * CELL
    print(f'sonde: {N - 1} in {len(GRIDS)} griglie, atlante {ATL} px')
    # una sonda dentro un muro o una roccia vede facce rovesciate da vicino: si segna e si riempie dai vicini
    inside = np.zeros(N, bool)
    for k, (_, _, _, p) in enumerate(probes):
        c = g2b(*p); back = 0
        for f in FACES:
            d = g2b(*f); hit = T_ALL.ray_cast(c, d, 1.5)
            if hit[0] is not None and hit[1].dot(d) > 0: back += 1
        inside[k] = back >= 2
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new('UVMap'); S = .03
    for k, (_, _, _, p) in enumerate(probes):
        c = g2b(*p)
        for fi, f in enumerate(FACES):
            n = g2b(*f); t = Vector((0, 0, 1)) if abs(n.z) < .9 else Vector((1, 0, 0)); a = n.cross(t).normalized() * S; b = n.cross(a).normalized() * S
            q = c + n * S
            vs = [bm.verts.new(q + sa * a + sb * b) for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            fc = bm.faces.new(vs)
            if fc.normal.dot(n) < 0: fc.normal_flip()
            cell = k * 6 + fi; cu, cv = (cell % PER) * CELL, (cell // PER) * CELL
            for l, (du, dv) in zip(fc.loops, ((.5, .5), (3.5, .5), (3.5, 3.5), (.5, 3.5))): l[uvl].uv = ((cu + du) / ATL, (cv + dv) / ATL)
    pm = bpy.data.meshes.new('sonde'); bm.to_mesh(pm); bm.free()
    pmat = bpy.data.materials.new('sonda'); pmat.use_nodes = True; pb = pmat.node_tree.nodes['Principled BSDF']
    pb.inputs['Base Color'].default_value = (1, 1, 1, 1); pb.inputs['Roughness'].default_value = 1; pm.materials.append(pmat)
    PO = bpy.data.objects.new('sonde', pm); scn.collection.objects.link(PO)
    img = bpy.data.images.new('sonde', ATL, ATL, float_buffer=True, alpha=False)
    tn = pmat.node_tree.nodes.new('ShaderNodeTexImage'); tn.image = img; pmat.node_tree.nodes.active = tn
    PO.visible_shadow = False   # i cubetti non fanno ombra ne' rimbalzi sul resto

    def bake(name, passes):
        scn.cycles.samples = SAMPLES
        bpy.ops.object.select_all(action='DESELECT'); PO.select_set(True); bpy.context.view_layer.objects.active = PO
        scn.render.bake.use_pass_color = False
        t0 = time.time(); bpy.ops.object.bake(type='DIFFUSE', pass_filter=passes, margin=0, use_clear=True)
        a = np.array(img.pixels[:], np.float32).reshape(ATL, ATL, 4)[..., :3]
        cells = a.reshape(PER, CELL, PER, CELL, 3)[:, 1:3, :, 1:3].mean((1, 3)).reshape(-1, 3)[:NC].reshape(N, 6, 3)
        print(f'  {name}: {time.time() - t0:.0f} s'); return cells

    SETS = {}
    emissive(False); walls_on(True)
    sky(1.0); SETS['cielo'] = bake('cielo', {'DIRECT', 'INDIRECT'})
    K = float(SETS['cielo'][-1, 2].mean()) / math.pi        # faccia in alto della sonda di taratura: irradianza pi del cielo
    print(f'taratura: k = {K:.4f}')
    sky(0); sun_at(*DAY); SETS['sole'] = bake('sole', {'INDIRECT'}); clear_lights()
    sun_at(*NIGHT); SETS['luna'] = bake('luna', {'INDIRECT'}); clear_lights()
    lamp(LAMP, 'lucerna'); SETS['lucerna'] = bake('lucerna', {'INDIRECT'}); clear_lights()
    emissive(True)
    for i, (x, z) in enumerate(FIRES): lamp((x, heightAt := ground(x, z) + .6, z), f'brace_{i}', col=(1, .6, .32), I=2.8)
    SETS['fuochi'] = bake('fuochi', {'DIRECT', 'INDIRECT'}); clear_lights(); emissive(False)

    # unita' di irradianza; sonde dentro i solidi riempite con la media dei vicini validi
    order = ['cielo', 'sole', 'luna', 'lucerna', 'fuochi']
    for nm in order: SETS[nm] = SETS[nm] / K
    def fill(gi, G):
        idx = np.array([k for k, pr in enumerate(probes) if pr[0] == gi]).reshape(G['nz'], G['nx'])
        bad = inside[idx]
        for nm in order:
            A = SETS[nm][idx]                       # nz, nx, 6, 3
            for _ in range(6):
                if not bad.any(): break
                pad = np.pad(A, ((1, 1), (1, 1), (0, 0), (0, 0)), mode='edge'); okp = np.pad(~bad, 1, mode='edge').astype(np.float32)
                acc = sum(pad[1 + dy:pad.shape[0] - 1 + dy, 1 + dx:pad.shape[1] - 1 + dx] * okp[1 + dy:okp.shape[0] - 1 + dy, 1 + dx:okp.shape[1] - 1 + dx, None, None]
                          for dy in (-1, 0, 1) for dx in (-1, 0, 1))
                cnt = sum(okp[1 + dy:okp.shape[0] - 1 + dy, 1 + dx:okp.shape[1] - 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))
                nb = bad & (cnt > 0); A[nb] = acc[nb] / cnt[nb][:, None, None]
                if nm == order[-1]: bad = bad & ~nb
            SETS[nm][idx] = A
        return idx
    IDX = [fill(gi, G) for gi, G in enumerate(GRIDS)]
    print(f'sonde dentro i solidi riempite: {int(inside.sum())}')

    # immagine: per ogni luce un blocco; riga = z, colonna = x * 6 facce; valori sqrt(E / massimo)
    MAXS = {nm: float(np.percentile(SETS[nm][:-1], 99.9)) * 1.05 + 1e-6 for nm in order}
    def block(idx, nm): return np.sqrt(np.clip(SETS[nm][idx] / MAXS[nm], 0, 1)).reshape(idx.shape[0], idx.shape[1] * 6, 3)
    W = G1['nx'] * 6
    rows = []
    for nm in order:
        for idx in IDX:
            b = block(idx, nm); rows.append(np.pad(b, ((0, 0), (0, W - b.shape[1]), (0, 0))))
    pix = np.concatenate(rows, 0)
    cv2.imwrite(os.path.join(OUT, 'sonde.webp'), (pix[..., ::-1] * 255 + .5).astype(np.uint8), [cv2.IMWRITE_WEBP_QUALITY, 101])
    print('sonde.webp', pix.shape[1], 'x', pix.shape[0], os.path.getsize(os.path.join(OUT, 'sonde.webp')) // 1024, 'kB')
    bpy.data.objects.remove(PO)

# ------------------------------------------------------------------ 2. immagini d'ambiente per zona
cam = bpy.data.cameras.new('pano'); cam.type = 'PANO'
try: cam.panorama_type = 'EQUIRECTANGULAR'
except Exception: cam.cycles.panorama_type = 'EQUIRECTANGULAR'
cam.clip_start = .05; cam.clip_end = 5000
CO = bpy.data.objects.new('pano', cam); scn.collection.objects.link(CO); scn.camera = CO
CO.rotation_euler = (math.pi / 2, 0, -math.pi / 2)          # con questa rotazione la panoramica e' gia' nella convenzione di three.js
scn.render.resolution_x, scn.render.resolution_y = PW, PW // 2; scn.render.film_transparent = True
scn.render.image_settings.file_format = 'OPEN_EXR'; scn.render.image_settings.color_mode = 'RGBA'; scn.render.image_settings.color_depth = '32'
scn.view_settings.view_transform = 'Standard'
def render(name):
    scn.cycles.samples = SAMPLES * 6 if name.startswith('casa') else max(16, SAMPLES // 2); p = f'/tmp/pano_{name}.exr'; scn.render.filepath = p
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(p); a = np.array(im.pixels[:], np.float32).reshape(PW // 2, PW, 4)[::-1].copy(); bpy.data.images.remove(im)
    return a
PANO = {}
for z, (x, zz) in ZONE.items():
    t0 = time.time(); walls_on(z == 'mare')
    CO.location = g2b(x, ground(x, zz) + (1.5 if z == 'casa' else 1.6), zz)
    sky(0); sun_at(*DAY); a_sun = render(z + '_sole'); clear_lights()
    sun_at(*NIGHT); a_moon = render(z + '_luna'); clear_lights()
    sky(1); a_sky = render(z + '_cielo'); sky(0)
    alpha = np.maximum.reduce([a_sun[..., 3], a_moon[..., 3], a_sky[..., 3]])
    mx = float(np.percentile(np.concatenate([a_sun[..., :3].ravel(), a_moon[..., :3].ravel() * 6, a_sky[..., :3].ravel()]), 99.5)) * 1.1 + 1e-6
    enc = lambda a, s=1: np.sqrt(np.clip(a[..., :3] * s / mx, 0, 1))
    img4 = np.concatenate([np.concatenate([enc(a), alpha[..., None]], -1) for a in (a_sun, a_moon, a_sky)], 0)   # tre passate impilate
    img4[PW // 2:PW, :, :3] = np.sqrt(np.clip(a_moon[..., :3] * 6 / mx, 0, 1))                                   # la luna e' 6 volte piu' debole: piu' precisione
    u8 = (img4[..., [2, 1, 0, 3]] * 255 + .5).astype(np.uint8)
    if z == 'casa':   # dentro casa la luce arriva solo di rimbalzo dalla porta: tanto rumore, si pulisce
        for k in range(3):
            blk = u8[k * (PW // 2):(k + 1) * (PW // 2), :, :3]
            blk[:] = cv2.fastNlMeansDenoisingColored(cv2.medianBlur(blk, 5), None, 9, 9, 5, 15)
    cv2.imwrite(os.path.join(OUT, f'ambiente_{z}.webp'), u8, [cv2.IMWRITE_WEBP_QUALITY, 92])
    PANO[z] = dict(max=round(mx, 5), luna=6)
    print(f'  ambiente_{z}.webp: {time.time() - t0:.0f} s, {os.path.getsize(os.path.join(OUT, f"ambiente_{z}.webp")) // 1024} kB')

meta = dict(griglie=list(GRIDS), luci=order, massimi={k: round(v, 5) for k, v in MAXS.items()}, facce='+x -x +y -y +z -z',
            altezza=1.0, giorno=DAY, notte=NIGHT, zone={k: dict(centro=v, **PANO[k]) for k, v in ZONE.items()}, pano=[PW, PW // 2])
with open(os.path.join(REPO, 'js', 'luce_ambiente.js'), 'w', encoding='utf-8') as f:
    f.write('// generato da blender/luce_ambiente.py: sonde di luce per i personaggi e immagini d\'ambiente per zona\n')
    f.write('export const LUCE_AMBIENTE = ' + json.dumps(meta, ensure_ascii=False) + ';\n')
print(f'fatto in {time.time() - t00:.0f} s')
