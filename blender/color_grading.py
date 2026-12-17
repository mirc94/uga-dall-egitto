# Fuga dall'Egitto - color grading per zona e per ora, nel compositor di Blender.
#
#   python3 color_grading.py
#
# Per ogni chiave (zona_fase) una ricetta di nodi colore: bilanciamento lift/gamma/gain (ombre, toni medi, luci, con
# il loro colore), saturazione, contrasto. La stessa catena di nodi si applica:
#   - al render di riferimento del gioco (blender/riferimenti/<chiave>.jpg, scattato con ?nogrado) per giudicarla;
#   - a una tabella identita' 32 x 32 x 32 (32 fette affiancate), che diventa la tabella colore usata dal gioco.
# Il gioco applica la tabella per ultima, dopo il tone mapping: quello che si vede nell'anteprima e' quello che si vede
# nel gioco.
#
# Uscite: tex/grado.png (una striscia di 32 righe per chiave), js/grado_lut.js, blender/riferimenti/anteprima.jpg
import bpy, os, sys, warnings
import numpy as np, cv2
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); RIF = os.path.join(HERE, 'riferimenti')
N = 32

# lift / gamma / gain: 1 = neutro. Lift sopra 1 alza e colora le ombre, gain colora le luci.
# sat: saturazione (1 = neutra). con: contrasto (0 = neutro). val: luminosita' complessiva (1 = neutra).
R = {
  # giorno: piu' colore e profondita', toni medi un po' piu' scuri; ombre appena fresche, luci calde: il cielo pallido
  # torna azzurro, la sabbia prende rilievo tra luce e ombra
  'ramses_giorno':  dict(lift=(.985, .99, 1.03), gamma=(.975, .965, .955), gain=(1.035, 1.02, .985), sat=1.22, con=12),     # cantiere: polvere calda, luce dura
  'gosen_giorno':   dict(lift=(.985, .995, 1.025), gamma=(.97, .965, .96), gain=(1.025, 1.025, .99), sat=1.28, con=10),  # Gosen: verde e fertile
  'succot_giorno':  dict(lift=(.985, .99, 1.03), gamma=(.975, .965, .955), gain=(1.035, 1.02, .985), sat=1.2, con=12),
  'etham_giorno':   dict(lift=(.98, .99, 1.035), gamma=(.98, .965, .95), gain=(1.045, 1.015, .97), sat=1.15, con=13),  # ai margini del deserto: piu' asciutto
  'piairot_giorno': dict(lift=(.985, .995, 1.035), gamma=(.97, .965, .965), gain=(1.02, 1.02, 1.0), sat=1.22, con=11),    # vicino al mare: aria piu' fresca
  'casa_giorno':    dict(lift=(1.0, .995, 1.0), gamma=(.99, .985, .975), gain=(1.03, 1.0, .96), sat=1.06, con=6),
  'casa_notte':     dict(lift=(.995, 1.0, 1.03), gamma=(1.01, .99, .975), gain=(1.03, 1.0, .94), sat=1.0, con=5),       # lucerna calda, ombre appena blu
  'tramonto':       dict(lift=(1.0, .98, 1.04), gamma=(1.0, .98, .97), gain=(1.08, .99, .9), sat=1.2, con=8),           # luci arancio, ombre viola
  # notte: le ombre si alzano e virano al blu, cosi' le figure non sono sagome nere; le luci restano calde
  'pasqua':         dict(lift=(1.025, 1.045, 1.1), gamma=(1.08, 1.09, 1.12), gain=(1.03, 1.0, .96), sat=.95, con=2),
  'mare_notte':     dict(lift=(1.005, 1.03, 1.07), gamma=(1.04, 1.06, 1.08), gain=(1.0, 1.01, 1.02), sat=.95, con=5),
  'mare_alba':      dict(lift=(1.0, .985, 1.04), gamma=(.985, .975, .97), gain=(1.07, 1.0, .92), sat=1.18, con=9),     # oro e rosa sulle acque
}
RISERVA = 'gosen_giorno'

scn = bpy.context.scene; scn.render.engine = 'BLENDER_WORKBENCH'; scn.render.resolution_percentage = 100
# i nodi lavorano sui valori dello schermo (sRGB), come nel grading video: immagini «Non-Color» e uscita «Raw»
scn.view_settings.view_transform = 'Raw'; scn.view_settings.look = 'None'; scn.render.image_settings.file_format = 'PNG'
scn.render.image_settings.color_mode = 'RGB'

def grade(src, dst, r):
    """Applica la ricetta r all'immagine src (con la catena di nodi del compositor) e salva in dst."""
    img = bpy.data.images.load(src, check_existing=False); img.colorspace_settings.name = 'Non-Color'
    scn.render.resolution_x, scn.render.resolution_y = img.size
    ng = bpy.data.node_groups.new('grado', 'CompositorNodeTree'); scn.compositing_node_group = ng
    ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    n_img = ng.nodes.new('CompositorNodeImage'); n_img.image = img
    cb = ng.nodes.new('CompositorNodeColorBalance')
    rgba = [s for s in cb.inputs if s.type == 'RGBA'][1:]       # Lift, Gamma, Gain, Offset, Power, Slope (dopo Image)
    for sock, v in zip(rgba[:3], (r.get('lift', (1, 1, 1)), r.get('gamma', (1, 1, 1)), r.get('gain', (1, 1, 1)))): sock.default_value = (*v, 1)
    hs = ng.nodes.new('CompositorNodeHueSat'); hs.inputs['Saturation'].default_value = r.get('sat', 1); hs.inputs['Value'].default_value = r.get('val', 1)
    bc = ng.nodes.new('CompositorNodeBrightContrast'); bc.inputs['Contrast'].default_value = r.get('con', 0)
    out = ng.nodes.new('NodeGroupOutput')
    L = ng.links; L.new(n_img.outputs['Image'], cb.inputs['Image']); L.new(cb.outputs[0], hs.inputs['Image'])
    L.new(hs.outputs[0], bc.inputs['Image']); L.new(bc.outputs[0], out.inputs[0])
    scn.render.filepath = dst; bpy.ops.render.render(write_still=True)
    bpy.data.node_groups.remove(ng); bpy.data.images.remove(img)
    return cv2.imread(dst)

# tabella identita': r lungo x dentro la fetta, g lungo y, b = numero della fetta
ident = np.zeros((N, N * N, 3), np.uint8)
ident[..., 2] = np.round(np.tile(np.arange(N), N)[None, :] * 255 / (N - 1))
ident[..., 1] = np.round(np.arange(N)[:, None] * 255 / (N - 1))
ident[..., 0] = np.round(np.repeat(np.arange(N), N)[None, :] * 255 / (N - 1))   # BGR per OpenCV
cv2.imwrite('/tmp/grado_id.png', ident)

strips, previews = [], []
for k, r in R.items():
    strips.append(grade('/tmp/grado_id.png', f'/tmp/grado_{k}.png', r))
    rp = os.path.join(RIF, k + '.jpg')
    if os.path.exists(rp):
        a = cv2.resize(cv2.imread(rp), (480, 270)); b = cv2.resize(grade(rp, f'/tmp/grado_rif_{k}.png', r), (480, 270))
        cv2.putText(a, k + ' prima', (8, 262), 0, .55, (255, 255, 255), 2); cv2.putText(b, 'dopo', (8, 262), 0, .55, (255, 255, 255), 2)
        previews.append(np.hstack([a, b]))
    print('  ', k)
cv2.imwrite(os.path.join(REPO, 'tex', 'grado.png'), np.vstack(strips))
if previews:
    while len(previews) % 2: previews.append(np.zeros_like(previews[0]))
    cv2.imwrite(os.path.join(RIF, 'anteprima.jpg'), np.vstack([np.hstack(previews[i:i + 2]) for i in range(0, len(previews), 2)]), [cv2.IMWRITE_JPEG_QUALITY, 82])
with open(os.path.join(REPO, 'js', 'grado_lut.js'), 'w') as f:
    import json
    f.write('// generato da blender/color_grading.py: tabelle colore 32x32x32 in tex/grado.png, una striscia di 32 righe per chiave\n')
    f.write(f"export const GRADO = {json.dumps(dict(n=N, chiavi=list(R), riserva=RISERVA))};\n")
print('fatto:', len(R), 'tabelle')
