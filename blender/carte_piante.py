# Fuga dall'Egitto - carte (immagini con trasparenza) di un ciuffo d'orzo in spiga e di un canneto,
# modellati e renderizzati in Blender:  python3 carte_piante.py  -> tex/orzo.png, tex/canne.png
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix
HERE = os.path.dirname(os.path.abspath(__file__)); TEX = os.path.join(os.path.dirname(HERE), 'tex')

def mat(name, col, rough=.7, sss=0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    if 'Subsurface Weight' in b.inputs: b.inputs['Subsurface Weight'].default_value = sss
    return m

def tube(bm, pts, r0, r1, seg=5):
    """Tubo lungo una polilinea (steli e reste)."""
    rings = []
    for k, p in enumerate(pts):
        t = k / (len(pts) - 1); r = r0 + (r1 - r0) * t
        d = (pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]).normalized()
        u = d.cross(Vector((0, 1, 0)) if abs(d.y) < .9 else Vector((1, 0, 0))).normalized(); w = d.cross(u)
        rings.append([bm.verts.new(p + (u * math.cos(2 * math.pi * i / seg) + w * math.sin(2 * math.pi * i / seg)) * r) for i in range(seg)])
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(seg): bm.faces.new([a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]])

def leaf(bm, base, direction, length, width, droop):
    """Foglia nastriforme che si piega verso il basso."""
    d = direction.normalized(); side = d.cross(Vector((0, 1, 0))).normalized(); prev = None   # larghezza verso la camera
    for k in range(7):
        t = k / 6; p = base + d * length * t + Vector((0, 0, -droop * t * t))
        w = width * math.sin(math.pi * min(.95, t * .9 + .1)) * (1 - t * .6)
        cur = [bm.verts.new(p - side * w), bm.verts.new(p + side * w)]
        if prev: bm.faces.new([prev[0], prev[1], cur[1], cur[0]])
        prev = cur

def obj(name, bm, m):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    for p in me.polygons: p.use_smooth = True
    return o

def render(path, w, h, ortho, target_z):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'; s.cycles.samples = 48; s.cycles.use_denoising = True; s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y = w, h; s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'PNG'; s.render.image_settings.color_mode = 'RGBA'
    world = bpy.data.worlds.new('w'); s.world = world; world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.75, .8, .85, 1); world.node_tree.nodes['Background'].inputs['Strength'].default_value = .65
    sun = bpy.data.objects.new('sole', bpy.data.lights.new('sole', 'SUN')); sun.data.energy = 2.2; s.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), 0, math.radians(30))
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); s.collection.objects.link(cam); s.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = ortho; cam.location = (0, -10, target_z); cam.rotation_euler = (math.radians(90), 0, 0)
    s.render.filepath = path; bpy.ops.render.render(write_still=True)

# ---------------------------------------------------------------- orzo in spiga (Esodo 9:31: «l'orzo era in spiga»)
bpy.ops.wm.read_factory_settings(use_empty=True); random.seed(3)
stem_m, ear_m, leaf_m = mat('stelo', (.62, .52, .24)), mat('spiga', (.78, .62, .28), .6), mat('foglia', (.5, .48, .2), .8)
bs, be, bl = bmesh.new(), bmesh.new(), bmesh.new()
for k in range(22):
    x0 = random.gauss(0, .07); y0 = random.gauss(0, .05); hgt = random.uniform(.72, .98); lean = random.uniform(-.25, .25)
    pts = [Vector((x0 + lean * (t / 6) ** 1.6 * hgt, y0, hgt * t / 6)) for t in range(7)]
    tube(bs, pts, .0045, .003)
    top = pts[-1]; dirv = (pts[-1] - pts[-2]).normalized()
    nod = Vector((dirv.x * 1.6 + lean * .3, 0, dirv.z)).normalized()          # la spiga matura si piega un poco
    for g in range(9):                                                          # chicchi su due file
        for s in (-1, 1):
            c = top + nod * (.012 + g * .009) + Vector((s * .006, 0, 0))
            tmp = bmesh.new(); bmesh.ops.create_uvsphere(tmp, u_segments=6, v_segments=4, radius=1)
            for v in tmp.verts: v.co = c + Vector((v.co.x * .0045, v.co.y * .0045, v.co.z * .008))
            m2 = bpy.data.meshes.new('t'); tmp.to_mesh(m2); tmp.free(); be.from_mesh(m2); bpy.data.meshes.remove(m2)
            a0 = c + Vector((s * .002, 0, .006)); a1 = a0 + (nod + Vector((s * .15, 0, .35))).normalized() * random.uniform(.09, .13)
            tube(be, [a0, (a0 + a1) / 2 + Vector((0, 0, .004)), a1], .0012, .0005, seg=3)   # reste
    for j in range(2):
        z = random.uniform(.12, .45); ang = random.uniform(0, 2 * math.pi)
        leaf(bl, pts[0] + Vector((0, 0, z)), Vector((math.cos(ang), math.sin(ang) * .4, .9)), random.uniform(.18, .3), .006, .08)
obj('steli', bs, stem_m); obj('spighe', be, ear_m); obj('foglie', bl, leaf_m)
render(os.path.join(TEX, 'orzo.png'), 512, 512, 1.15, .5)

# ---------------------------------------------------------------- canneto (Phragmites, lungo il Nilo e i canali)
bpy.ops.wm.read_factory_settings(use_empty=True); random.seed(5)
stem_m, leaf_m, plume_m = mat('culmo', (.36, .4, .17)), mat('foglia', (.24, .36, .11), .75), mat('pannocchia', (.42, .33, .28), .9)
bs, bl, bp = bmesh.new(), bmesh.new(), bmesh.new()
for k in range(18):
    x0 = random.gauss(0, .18); y0 = random.gauss(0, .1); hgt = random.uniform(2.1, 3.0); lean = random.uniform(-.3, .3)
    pts = [Vector((x0 + lean * (t / 8) ** 1.8, y0, hgt * t / 8)) for t in range(9)]
    tube(bs, pts, .012, .006)
    for j in range(9):                                                        # foglie alterne lungo il culmo
        t = .1 + j * .085; p = pts[0].lerp(pts[-1], t); ang = (j % 2) * math.pi + random.uniform(-.5, .5)
        leaf(bl, p, Vector((math.cos(ang), math.sin(ang) * .3, .55)), random.uniform(.45, .7), .045, .35)
    top = pts[-1]
    for b in range(26):                                                       # pannocchia piumosa in cima
        a = random.uniform(0, 2 * math.pi); z = random.uniform(-.28, 0)
        p0 = top + Vector((0, 0, z)); p1 = p0 + Vector((math.cos(a) * .07 + lean * .1, math.sin(a) * .05, .1 + random.uniform(0, .08)))
        tube(bp, [p0, p1, p1 + Vector((lean * .05, 0, -.04))], .006, .002, seg=3)
obj('culmi', bs, stem_m); obj('foglie', bl, leaf_m); obj('pannocchie', bp, plume_m)
render(os.path.join(TEX, 'canne.png'), 512, 1024, 3.3, 1.6)
print('fatto')
