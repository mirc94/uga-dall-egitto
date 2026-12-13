# Anteprime della casa pilota:  python3 anteprima.py [day|night] [samples]
import bpy, sys, os, math
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, 'casa_israelita.blend'))
phase = sys.argv[-2] if len(sys.argv) > 2 and sys.argv[-2] in ('day', 'night') else 'day'
spp = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 24
scn = bpy.context.scene; O = bpy.data.objects
day = phase == 'day'
O['sole'].hide_render = not day; O['luna'].hide_render = day; O['lucerna'].hide_render = day
bg = scn.world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (.81, .88, .93, 1) if day else (.23, .3, .47, 1)
bg.inputs['Strength'].default_value = 1.0 if day else .05
O['porta'].rotation_euler = (0, 0, 0 if day else 1.6)
O['sangue'].hide_render = day
scn.cycles.samples = spp; scn.cycles.use_denoising = True
scn.render.resolution_x, scn.render.resolution_y = 960, 540
scn.view_settings.view_transform = 'AgX'; scn.view_settings.exposure = 0 if day else 1.5
for m in bpy.data.materials:
    if m.node_tree and 'LM' in m.node_tree.nodes: m.node_tree.nodes.remove(m.node_tree.nodes['LM'])
cam_d = bpy.data.cameras.new('cam'); cam_d.lens = 22
cam = bpy.data.objects.new('cam', cam_d); scn.collection.objects.link(cam); scn.camera = cam
shots = {'fuori': ((2.5, -9.5, 1.7), (0, -3, 1.4)), 'porta': ((.3, -5.2, 1.65), (0, -3.2, 1.3)),
         'dentro': ((-.4, -2.3, 1.68), (1.2, 1.8, .7)), 'tavola': ((-2.4, .2, 1.68), (2.2, 2.4, .6)),
         'soffitto': ((0, -1.5, 1.6), (0, 1.5, 2.6))}
for n, (p, t) in shots.items():
    cam.location = p; d = Vector(t) - Vector(p); cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    scn.render.filepath = os.path.join(HERE, 'anteprime', f'{phase}_{n}.png')
    bpy.ops.render.render(write_still=True)
print('ok')
