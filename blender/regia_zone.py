# Fuga dall'Egitto - regia degli ingressi nelle zone.
# Apre la scena esportata dal gioco (scena_gioco.blend: terreno, edifici, persone, piante come sono nel gioco),
# crea per ogni zona una camera animata dall'inquadratura d'apertura fino agli occhi del giocatore,
# renderizza lo storyboard (inizio, meta', fine, con la griglia dei terzi) e scrive js/regia.js per il gioco.
# Uso:  python3 regia_zone.py /percorso/scena_gioco.blend
import bpy, sys, os, math, json
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
SCENA = sys.argv[-1] if sys.argv[-1].endswith('.blend') else '/home/claude/scena_gioco.blend'
OUT = os.path.join(HERE, 'storyboard'); os.makedirs(OUT, exist_ok=True)

# Coordinate del gioco (x, y, z). 'da' = camera d'apertura e punto guardato; 'a' = dove arriva (occhi del giocatore).
# Ogni inquadratura ha un soggetto su un terzo dell'immagine e una linea (sentiero, muro, riva) che porta all'obiettivo.
SHOTS = [
    dict(id='ramses', zona='Il cantiere di Ràmses', durata=6.0,
         riga='Resero amara la loro vita con il duro lavoro, usandoli nella preparazione della malta d’argilla e dei mattoni.', rif='Esodo 1:14',
         da=((-118, 11, -3), (-84, 2.5, 18)), a=((-105, 1.68, 0), (-95, 1.5, 2.5)),
         nota='Dall\'alto, alle spalle: i mattoni ad asciugare formano righe che portano alle mura e ai piloni; la stele dell\'enigma 1 entra sul terzo sinistro.'),
    dict(id='gosen', zona='Il paese di Gosen', durata=5.5,
         riga='Nel paese di Gosen abitava il popolo di Dio.', rif='vedi Esodo 8:22',
         da=((-40, 10, 3), (-8, .5, 2)), a=((-27.5, 1.68, 0), (-14, 1.3, 4.5)),
         nota='Da dietro il muro di confine, che fa da cornice in basso: il paese si apre oltre il portone, il pozzo dell\'enigma 5 sul terzo destro.'),
    dict(id='succot', zona='Succòt', durata=5.5,
         riga='Gli israeliti partirono da Ràmses per Succòt, circa 600.000 uomini a piedi.', rif='vedi Esodo 12:37',
         da=((37, 6.5, 14), (60, .8, -8)), a=((40.5, 1.68, 0), (54, 1.3, -1.2)),
         nota='Le tende nere a destra e a sinistra fanno da quinta; il fuoco e la colonna dell\'enigma 9 al centro del sentiero.'),
    dict(id='etham', zona='Ètham, ai margini del deserto', durata=6.0,
         riga='Geova andava davanti a loro di giorno in una colonna di nuvola.', rif='Esodo 13:21',
         da=((72.5, .7, 6), (102, 22, -10)), a=((73, 1.68, 0), (84, 1.6, -3)),
         nota='Dal basso: la colonna di nuvola domina il cielo sul terzo destro, il deserto si apre davanti; poi la camera si alza fino agli occhi.'),
    dict(id='piairot', zona='Piairòt, presso il mare', durata=6.0,
         riga='Accamparsi davanti a Piairòt, fra Mìgdol e il mare.', rif='Esodo 14:2',
         da=((78, 14, 10), (128, 2, 18)), a=((97.5, 1.68, 0), (108, 1.4, 2.5)),
         nota='Alta, da ovest come il cammino del popolo: Mìgdol sul bordo destro, la colonna di nuvola sul sinistro, il mare al centro dell\'orizzonte e l\'accampamento in mezzo.'),
]
def g2b(p): return Vector((p[0], -p[2], p[1]))     # gioco -> Blender

bpy.ops.wm.open_mainfile(filepath=SCENA)
scn = bpy.context.scene; fps = 24; scn.render.fps = fps
scn.render.engine = 'BLENDER_WORKBENCH'
sh = scn.display.shading; sh.light = 'STUDIO'; sh.color_type = 'TEXTURE'; sh.show_shadows = True; sh.shadow_intensity = .55
sh.show_cavity = True; sh.cavity_type = 'WORLD'
scn.display.shadow_focus = .2; scn.display.light_direction = (.35, -.45, .82)
sh.background_type = 'VIEWPORT'; sh.background_color = (.62, .74, .86)
scn.render.resolution_x, scn.render.resolution_y = 960, 540
scn.view_settings.view_transform = 'Standard'
coll = bpy.data.collections.new('Regia_ingressi'); scn.collection.children.link(coll)

def ease(t): return t * t * (3 - 2 * t)
def pose(s, t):
    """Posizione e punto guardato al tempo t (0..1): arco morbido che scende sugli occhi del giocatore."""
    (p0, l0), (p1, l1) = s['da'], s['a']; e = ease(t)
    p0, p1, l0, l1 = map(Vector, (p0, p1, l0, l1))
    mid = (p0 + p1) / 2 + Vector((0, max(0, (p0.y - p1.y)) * .25, 0))
    p = (1 - e) ** 2 * p0 + 2 * (1 - e) * e * mid + e * e * p1
    return p, l0.lerp(l1, ease(min(1, t * 1.15)))

frame0 = 1
ONLY = [a.split('=')[1] for a in sys.argv if a.startswith('--solo=')]
for s in SHOTS:
    cd = bpy.data.cameras.new(f'cam_{s["id"]}'); cd.sensor_fit = 'VERTICAL'; cd.angle = math.radians(60); cd.clip_end = 4000
    cam = bpy.data.objects.new(f'cam_{s["id"]}', cd); coll.objects.link(cam)
    n = int(s['durata'] * fps)
    for k in range(n + 1):                                         # animazione completa, da rivedere o ritoccare in Blender
        p, l = pose(s, k / n); cam.location = g2b(p)
        cam.rotation_euler = (g2b(l) - g2b(p)).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=frame0 + k); cam.keyframe_insert('rotation_euler', frame=frame0 + k)
    m = scn.timeline_markers.new(s['zona'], frame=frame0); m.camera = cam
    scn.camera = cam
    for tag, t in [] if '--senza-storyboard' in sys.argv or (ONLY and s['id'] not in ONLY) else (('1_inizio', 0), ('2_meta', .5), ('3_fine', 1)):
        scn.frame_set(frame0 + int(t * n)); scn.render.filepath = os.path.join(OUT, f'{s["id"]}_{tag}.png'); bpy.ops.render.render(write_still=True)
    frame0 += n + fps
scn.frame_end = frame0

# per il gioco: le inquadrature (l'ultima posa la da' il giocatore stesso, cosi' il passaggio e' senza stacco)
with open(os.path.join(REPO, 'js', 'regia.js'), 'w', encoding='utf-8') as f:
    data = [{k: s[k] for k in ('id', 'zona', 'durata', 'riga', 'rif', 'da', 'a')} for s in SHOTS]
    f.write('// generato da blender/regia_zone.py: inquadrature d\'ingresso nelle zone (coordinate del gioco)\nexport const REGIA = ' + json.dumps(data, ensure_ascii=False, indent=1) + ';\n')
with open(os.path.join(OUT, 'note.json'), 'w', encoding='utf-8') as f: json.dump({s['id']: s['nota'] for s in SHOTS}, f, ensure_ascii=False, indent=1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'regia_zone.blend'))
print('fatto')
