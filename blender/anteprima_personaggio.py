# confronto: originale e i tre livelli puliti, affiancati:  python3 anteprima_personaggio.py PULITO.blend OUT.png
import bpy, sys, math
src, out = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=src); scn = bpy.context.scene
objs = [bpy.data.objects[n] for n in ('originale', 'lod0', 'lod1', 'lod2')]
H = objs[0].dimensions.z
for i, o in enumerate(objs):
    o.hide_set(False); o.hide_render = False; o.location.x += i * H * .6
scn.render.engine = 'CYCLES'; scn.cycles.samples = 24; scn.cycles.use_denoising = True
scn.render.resolution_x, scn.render.resolution_y = 1400, 700
w = bpy.data.worlds.new('w'); scn.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Strength'].default_value = .8
s = bpy.data.objects.new('s', bpy.data.lights.new('s', 'SUN')); s.data.energy = 3; s.rotation_euler = (math.radians(50), 0, math.radians(30)); scn.collection.objects.link(s)
c = bpy.data.objects.new('c', bpy.data.cameras.new('c')); scn.collection.objects.link(c); scn.camera = c
c.data.type = 'ORTHO'; c.data.ortho_scale = H * 2.6; c.location = (H * .9, -H * 4, H * .55); c.rotation_euler = (math.radians(90), 0, 0)
scn.render.filepath = out; bpy.ops.render.render(write_still=True)
