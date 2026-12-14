# Anteprime delle varianti del kit:  python3 anteprima_kit.py [campioni]
import bpy, sys, os, math
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, 'kit_ambienti.blend'))
spp = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 12
scn = bpy.context.scene; scn.cycles.samples = spp; scn.cycles.use_denoising = True
scn.render.resolution_x, scn.render.resolution_y = 640, 400; scn.view_settings.view_transform = 'AgX'
bg = scn.world.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (.81, .88, .93, 1); bg.inputs['Strength'].default_value = 1
g = bpy.data.objects['terreno_bake']; g.hide_render = False
gm = bpy.data.materials.new('sabbia'); gm.use_nodes = True; gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.55, .45, .32, 1); g.data.materials.append(gm)
l = bpy.data.lights.new('sole', 'SUN'); l.energy = 4.5; l.angle = .03
so = bpy.data.objects.new('sole', l); scn.collection.objects.link(so); so.rotation_euler = (math.radians(40), 0, math.radians(35))
cd = bpy.data.cameras.new('c'); cd.lens = 28; cam = bpy.data.objects.new('c', cd); scn.collection.objects.link(cam); scn.camera = cam
os.makedirs(os.path.join(HERE, 'anteprime'), exist_ok=True)
for o in bpy.data.collections['Varianti'].objects:
    ox, oy = o.get('impronta', (4, 3)); r = max(ox, oy) * 2.6 + 3
    c = o.location; cam.location = c + Vector((r * .55, -r * .85, r * .38)); t = c + Vector((0, 0, 1.2))
    cam.rotation_euler = (t - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scn.render.filepath = os.path.join(HERE, 'anteprime', f'kit_{o.name}.png'); bpy.ops.render.render(write_still=True)
