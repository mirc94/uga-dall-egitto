# Fuga dall'Egitto - atlante delle texture dei materiali (mattoni, intonaco, fango, terra, legno, paglia,
# calcare, pelo di capra, roccia, sabbia, tronco di palma).
# Ogni texture diventa uno strato di 1024 x 1024 px in un'unica colonna; i colori medi vengono avvicinati
# a quelli della palette della guida di stile (stessa luminosita', tinta e saturazione corrette a meta').
# Uso:  python3 atlante_texture.py      -> tex/atlante_colore.webp, tex/atlante_rilievo.webp, js/atlante.js
import cv2, numpy as np, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); TEX = os.path.join(REPO, 'tex')
S = 1024
# nome della texture -> (colore della palette, quanto avvicinarlo: 0 = com'e', 1 = tutta la tinta della palette)
LAYERS = {
    'mudbrick':  ('#9C6B45', .5),   # Mattone crudo
    'plaster':   ('#EFE6D4', .5),   # Intonaco di calce
    'mud':       ('#5E4A36', .5),   # Fango del Nilo
    'dirt':      ('#C49A5C', .4),   # Ocra
    'beam':      ('#7A5A3E', .5),   # Lana marrone (legno stagionato)
    'straw':     ('#C9B26B', .5),   # Orzo maturo
    'limestone': ('#E6DCC8', .55),  # Calcare
    'tent':      ('#3E342B', .3),   # Pelo di capra (il gioco la scurisce con il colore del materiale)
    'rock':      ('#8E4A2F', .25),  # Ruggine naturale
    'sand':      ('#D8C3A0', .5),   # Sabbia del deserto
    'palmtrunk': ('#7A5A3E', .4),
}
def lab_of_hex(h):
    c = np.array([[[int(h[5:7], 16), int(h[3:5], 16), int(h[1:3], 16)]]], np.uint8)
    return cv2.cvtColor(c, cv2.COLOR_BGR2LAB).astype(np.float32)[0, 0]

def harmonize(img, target, w):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    m = lab.reshape(-1, 3).mean(0); t = lab_of_hex(target)
    lab[..., 1] += (t[1] - m[1]) * w; lab[..., 2] += (t[2] - m[2]) * w     # solo tinta e saturazione, non la luminosita'
    return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)

def fit(img):
    return cv2.resize(img, (S, S), interpolation=cv2.INTER_AREA if img.shape[0] >= S else cv2.INTER_CUBIC)

col, nor, index = [], [], {'size': S, 'colore': {}, 'rilievo': {}}
for name, (target, w) in LAYERS.items():
    a = cv2.imread(os.path.join(TEX, f'{name}_albedo.jpg'))
    index['colore'][name] = len(col); col.append(harmonize(fit(a), target, w))
    n = cv2.imread(os.path.join(TEX, f'{name}_normal.jpg'))
    if n is not None: index['rilievo'][name] = len(nor); nor.append(fit(n))
    print(name, 'media prima', a.reshape(-1, 3).mean(0)[::-1].round(), 'dopo', col[-1].reshape(-1, 3).mean(0)[::-1].round())
cv2.imwrite(os.path.join(TEX, 'atlante_colore.webp'), np.vstack(col), [cv2.IMWRITE_WEBP_QUALITY, 86])
cv2.imwrite(os.path.join(TEX, 'atlante_rilievo.webp'), np.vstack(nor), [cv2.IMWRITE_WEBP_QUALITY, 80])
with open(os.path.join(REPO, 'js', 'atlante.js'), 'w') as f:
    f.write('// generato da blender/atlante_texture.py: strati dell\'atlante delle texture\nexport const ATLANTE = ' + json.dumps(index) + ';\n')
for k in ('colore', 'rilievo'):
    print(k, os.path.getsize(os.path.join(TEX, f'atlante_{k}.webp')) // 1024, 'kB')
orig = sum(os.path.getsize(os.path.join(TEX, f'{n}_{s}.jpg')) for n in LAYERS for s in ('albedo', 'normal') if os.path.exists(os.path.join(TEX, f'{n}_{s}.jpg')))
print('file originali:', orig // 1024, 'kB')
# campionario prima/dopo per il controllo visivo
sw = [np.hstack([cv2.resize(fit(cv2.imread(os.path.join(TEX, f'{n}_albedo.jpg'))), (160, 160)), cv2.resize(col[i], (160, 160))]) for i, n in enumerate(LAYERS)]
cv2.imwrite('/tmp/atlante_confronto.jpg', np.vstack([np.hstack(sw[i:i + 4] + [np.zeros((160, 320, 3), np.uint8)] * (4 - len(sw[i:i + 4]))) for i in range(0, len(sw), 4)]))
