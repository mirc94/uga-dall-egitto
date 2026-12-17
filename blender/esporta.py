#!/usr/bin/env python3
# Fuga dall'Egitto - export automatico: da Blender al gioco senza lavoro manuale.
#
#   python3 blender/esporta.py                 rifa' solo cio' che e' cambiato (script, librerie o file d'ingresso)
#   python3 blender/esporta.py --elenco        mostra il catalogo e cosa andrebbe rifatto, senza fare nulla
#   python3 blender/esporta.py --solo kit_ambienti,personaggio:mose
#   python3 blender/esporta.py --tutto         rifa' tutto
#   python3 blender/esporta.py --bake          rifa' anche le luci cotte di kit e casa (Cycles, lento)
#   python3 blender/esporta.py --luce CARTELLA --scena scena_gioco.blend    per le fasi che partono da file del gioco
#   python3 blender/esporta.py --personaggi CARTELLA [--originali CARTELLA --da-capo]
#
# Per ogni voce del catalogo: lancia lo script Blender, che esporta con esporta_lib.esporta (misure in metri,
# nomi coerenti, livelli di dettaglio) un GLB grezzo con il suo riassunto; lo comprime con gltf-transform
# (meshopt) nella cartella del gioco; rilegge il file compresso e lo confronta con il grezzo (stesse mesh, stessi
# triangoli, stesse clip, stesso ingombro); aggiorna models/catalogo.json. Si ferma al primo errore.
#
# Strumenti: Python con il modulo bpy (Blender 4.2 o piu' recente), Node 18+ e i pacchetti di
# blender/strumenti (una volta sola:  cd blender/strumenti && npm install).
import argparse, glob, hashlib, json, os, shutil, subprocess, sys, time

QUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(QUI)
STRUMENTI = os.path.join(QUI, 'strumenti')
CACHE = os.path.join(QUI, 'esporta_cache.json'); CATALOGO = os.path.join(REPO, 'models', 'catalogo.json')
PY = sys.executable

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--solo', default=''); ap.add_argument('--tutto', action='store_true'); ap.add_argument('--elenco', action='store_true')
ap.add_argument('--bake', action='store_true'); ap.add_argument('--luce'); ap.add_argument('--scena')
ap.add_argument('--personaggi', default=os.environ.get('FUGA_PERSONAGGI', os.path.join(os.path.dirname(REPO), 'ppl_out')))
ap.add_argument('--originali', default=os.environ.get('FUGA_ORIGINALI', os.path.join(os.path.dirname(REPO), 'ppl')))
ap.add_argument('--da-capo', action='store_true', help='rifa i personaggi dagli originali (pulizia, ritocchi)')
A = ap.parse_args()


def R(*p): return os.path.join(REPO, *p)
def B(*p): return os.path.join(QUI, *p)
def P(*p): return os.path.join(A.personaggi, *p)


# ------------------------------------------------------------------ catalogo
# id, comando, dipende (file che, se cambiano, fanno rifare la voce), grezzo -> finale (GLB da comprimere),
# uscite (altri file prodotti), richiede (opzione senza la quale la voce si salta), dopo (passo finale in Python),
# altezza (metri attesi, personaggi), minuti (durata indicativa).
COMUNI = [B('esporta_lib.py')]
VOCI = []

def voce(id, **k): k['id'] = id; VOCI.append(k); return k

def ao_kit():
    """Occlusione cotta del kit (bake/kit_ao.npy, valori lineari) -> WebP sulla seconda UV."""
    import numpy as np, cv2
    a = np.load(B('bake', 'kit_ao.npy')).astype(np.float32)
    u8 = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8); u8 = cv2.medianBlur(u8, 3)
    cv2.imwrite(R('models', 'env', 'kit_ambienti_ao.webp'), u8, [cv2.IMWRITE_WEBP_QUALITY, 85])

voce('atlante', comando=[PY, B('atlante_texture.py')], dipende=[B('atlante_texture.py')] + sorted(glob.glob(R('tex', '*_albedo.jpg')) + glob.glob(R('tex', '*_normal.jpg'))),
     uscite=[R('js', 'atlante.js'), R('tex', 'atlante_colore_1k.webp')], minuti=1)
voce('carte_piante', comando=[PY, B('carte_piante.py')], dipende=[B('carte_piante.py')], uscite=[R('tex', 'orzo.png'), R('tex', 'canne.png')], minuti=2)
voce('terreno', comando=[PY, B('terreno.py')], dipende=[B('terreno.py')], uscite=[R('models', 'env', 'terreno.bin'), R('models', 'env', 'terreno_suolo.png'), R('tex', 'decal_suolo.webp'), R('tex', 'solchi.webp')], minuti=2)
voce('kit_ambienti', comando=[PY, B('kit_ambienti.py')], bake=['--bake'], dipende=[B('kit_ambienti.py'), B('kit_lib.py')],
     grezzo=B('kit_ambienti_raw.glb'), finale=R('models', 'env', 'kit_ambienti.glb'), uscite=[R('models', 'env', 'kit_ambienti_ao.webp')],
     dopo=ao_kit, minuti=1, minuti_bake=12)
voce('casa_israelita', comando=[PY, B('casa_israelita.py')], bake=['--bake'], dopo_bake=[PY, B('lightmap_post.py')],
     dipende=[B('casa_israelita.py'), B('kit_lib.py'), B('lightmap_post.py')],
     grezzo=B('casa_israelita_raw.glb'), finale=R('models', 'env', 'casa_israelita.glb'),
     uscite=[R('models', 'env', 'casa_israelita_giorno.webp'), R('models', 'env', 'casa_israelita_notte.webp'), R('js', 'luce_casa.js')], minuti=1, minuti_bake=25)
voce('mare_diviso', comando=[PY, B('mare_diviso.py')], dipende=[B('mare_diviso.py')], grezzo=B('mare_diviso_raw.glb'),
     finale=R('models', 'env', 'mare_diviso.glb'), uscite=[R('tex', 'mare_flusso.webp'), R('tex', 'schiuma.webp')], minuti=1,
     comprimi=['--quantize-position', '16', '--quantize-texcoord', '16'])   # 1400 m: con 14 bit i vertici si sposterebbero di 8 cm
voce('statico', comando=lambda: [PY, B('luce_cotta.py'), A.luce], richiede='luce', ingressi=lambda: [os.path.join(A.luce, 'bake_statico.glb'), os.path.join(A.luce, 'bake_occlusori.glb')],
     dipende=[B('luce_cotta.py')], grezzo=B('statico_raw.glb'), finale=R('models', 'env', 'statico.glb'),
     uscite=[R('models', 'env', 'statico_ao.webp'), R('models', 'env', 'terreno_ao.webp')], minuti=15)
voce('notte', comando=lambda: [PY, B('luce_notte.py'), A.luce], richiede='luce', ingressi=lambda: [os.path.join(A.luce, 'bake_statico.glb'), os.path.join(A.luce, 'bake_occlusori.glb')],
     dipende=[B('luce_notte.py')], uscite=[R('models', 'env', 'terreno_notte.webp'), R('js', 'notte.js')], minuti=13)
voce('luce_ambiente', comando=lambda: [PY, B('luce_ambiente.py'), A.luce], richiede='luce', ingressi=lambda: [os.path.join(A.luce, 'bake_ambiente.glb')],
     dipende=[B('luce_ambiente.py'), B('mare_diviso_raw.glb'), R('js', 'notte.js')],
     uscite=[R('models', 'env', 'sonde.webp'), R('js', 'luce_ambiente.js')] + [R('models', 'env', f'ambiente_{z}.webp') for z in ('ramses', 'gosen', 'succot', 'etham', 'piairot', 'mare')], minuti=5)
voce('color_grading', comando=lambda: [PY, B('color_grading.py')],
     dipende=[B('color_grading.py')] + sorted(glob.glob(B('riferimenti', '*_*.jpg')) + glob.glob(B('riferimenti', 'pasqua.jpg')) + glob.glob(B('riferimenti', 'tramonto.jpg'))),
     uscite=[R('tex', 'grado.png'), R('js', 'grado_lut.js')], minuti=1)
voce('regia', comando=lambda: [PY, B('regia_zone.py'), A.scena], richiede='scena', ingressi=lambda: [A.scena],
     dipende=[B('regia_zone.py')], uscite=[R('js', 'regia.js')], minuti=20)

# personaggi: originale ripulito (pulizia) -> eventuali ritocchi -> scheletro e clip -> gioco
PRINCIPALI = ['mose', 'aronne', 'padre', 'madre', 'figlio', 'schiavo1', 'schiavo2', 'schiavo3', 'soprintendente', 'pastore', 'capofamiglia', 'donna', 'miriam']
FOLLA = ['c_schiavo1', 'c_schiavo2', 'c_pastore', 'c_capofamiglia', 'c_donna', 'c_figlio', 'c_miriam']
RITOCCATI = {'aronne': 'aronne', 'padre': 'padre', 'madre': 'donna'}         # nome -> modello ripulito di partenza
ALTEZZA = {'figlio': (1.0, 1.6), 'c_figlio': (1.0, 1.6)}
if A.da_capo:
    for n in sorted(set([x for x in PRINCIPALI if x != 'madre'] + FOLLA)):
        orig = n[2:] if n.startswith('c_') else n
        q, t = ('2500', '1024') if n.startswith('c_') else ('8000', '2048')
        voce(f'pulizia:{n}', comando=[PY, B('personaggi_pulizia.py'), os.path.join(A.originali, orig + '.glb'), P(n + '.glb'), '--quads', q, '--tex', t],
             dipende=[B('personaggi_pulizia.py')], ingressi=[os.path.join(A.originali, orig + '.glb')], uscite=[P(n + '.blend')], minuti=8)
    for n in RITOCCATI:
        voce(f'ritocchi:{n}', comando=[PY, B('personaggi_ritocchi.py'), n, A.personaggi], dipende=[B('personaggi_ritocchi.py')],
             ingressi=[P(RITOCCATI[n] + '.blend')], uscite=[P(n + '_finale.blend')], minuti=3)
for n in PRINCIPALI + FOLLA:
    src = n + '_finale' if n in RITOCCATI else n
    voce(f'personaggio:{n}', comando=[PY, B('scheletro.py'), n, A.personaggi], dipende=[B('scheletro.py')], ingressi=[P(src + '.blend')],
         grezzo=P(n + '_rig.glb'), finale=R('models', 'people', n + '.glb'), altezza=ALTEZZA.get(n, (1.4, 2.4)), minuti=2)


# ------------------------------------------------------------------ strumenti
def chiave(v):
    h = hashlib.sha1()
    ing = v.get('ingressi', []); ing = ing() if callable(ing) else ing
    for f in COMUNI + v.get('dipende', []) + ing:
        h.update(f.encode())
        if os.path.exists(f):
            with open(f, 'rb') as fh:
                for blk in iter(lambda: fh.read(1 << 20), b''): h.update(blk)
        else: h.update(b'<manca>')
    h.update(json.dumps([A.bake if 'bake' in v else 0]).encode())
    return h.hexdigest()


def cmd(v):
    c = v['comando']; c = c() if callable(c) else list(c)
    if A.bake and 'bake' in v: c += v['bake']
    return c


def node(script, *args):
    s = os.path.join(STRUMENTI, script)
    r = subprocess.run(['node', s, *args], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f'{script}: {r.stderr.strip()[-400:]}')
    return r.stdout


def gltf_transform():
    for c in (os.path.join(STRUMENTI, 'node_modules', '.bin', 'gltf-transform'), shutil.which('gltf-transform')):
        if c and os.path.exists(c): return c
    raise RuntimeError('gltf-transform non trovato: cd blender/strumenti && npm install')


def comprimi(grezzo, finale, extra=()):
    os.makedirs(os.path.dirname(finale), exist_ok=True)
    r = subprocess.run([gltf_transform(), 'meshopt', grezzo, finale, '--level', 'medium', *extra], capture_output=True, text=True)
    if r.returncode: raise RuntimeError('compressione: ' + (r.stderr or r.stdout).strip()[-400:])


def verifica(v):
    """Il file compresso deve avere le stesse mesh, gli stessi triangoli, le stesse clip e lo stesso ingombro del grezzo."""
    g = json.loads(node('verifica_glb.mjs', v['grezzo'])); f = json.loads(node('verifica_glb.mjs', v['finale']))
    err = []
    if set(g['mesh']) != set(f['mesh']): err.append(f'mesh diverse: {sorted(set(g["mesh"]) ^ set(f["mesh"]))}')
    for k, t in g['mesh'].items():
        if k in f['mesh'] and abs(f['mesh'][k] - t) > 0: err.append(f'{k}: {t} -> {f["mesh"][k]} triangoli')
    if set(g['clip']) != set(f['clip']): err.append(f'clip diverse: {sorted(set(g["clip"]) ^ set(f["clip"]))}')
    for k, (a, b) in g['ingombro'].items():
        c = f['ingombro'].get(k)
        if c and max(abs(x - y) for x, y in zip(a + b, c[0] + c[1])) > .02: err.append(f'{k}: ingombro cambiato di oltre 2 cm')
    # riassunto dell'export (misure in metri, avvisi)
    js = os.path.splitext(v['grezzo'])[0] + '.json'; info = json.load(open(js)) if os.path.exists(js) else {}
    if 'altezza' in v and info.get('oggetti'):
        o = info['oggetti'].get('lod0') or next(iter(info['oggetti'].values()))
        h = o['ingombro_m'][1][2] - o['ingombro_m'][0][2]
        if not (v['altezza'][0] <= h <= v['altezza'][1]): err.append(f'altezza {h:.2f} m fuori da {v["altezza"]}')
    return err, g, f, info


def lod_tri(meshes):
    lv = {}
    for k, t in meshes.items():
        i = int(k[-1]) if k.startswith('lod') and k[-1].isdigit() else int(k.rsplit('__lod', 1)[1]) if '__lod' in k else 0
        lv[i] = lv.get(i, 0) + t
    return [lv[i] for i in sorted(lv)]


# ------------------------------------------------------------------ esecuzione
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
catalogo = json.load(open(CATALOGO)) if os.path.exists(CATALOGO) else {}
solo = [s for s in A.solo.split(',') if s]
def scelta(v): return not solo or v['id'] in solo or any(v['id'].startswith(s + ':') or v['id'].endswith(':' + s) for s in solo)

piano = []
for v in VOCI:
    if not scelta(v): continue
    if v.get('richiede') and not getattr(A, v['richiede']): piano.append((v, 'salta', f'serve --{v["richiede"]}')); continue
    k = chiave(v); out = ([v['finale']] if 'finale' in v else []) + v.get('uscite', [])
    manca = [o for o in out if not os.path.exists(o)]
    if A.tutto or cache.get(v['id']) != k or manca: piano.append((v, 'rifai', 'mancano file' if manca else 'cambiato' if v['id'] in cache else 'nuovo'))
    else: piano.append((v, 'ok', 'aggiornato'))

tot = sum((v.get('minuti_bake', v.get('minuti', 1)) if A.bake and 'bake' in v else v.get('minuti', 1)) for v, s, _ in piano if s == 'rifai')
print(f'{len(VOCI)} voci nel catalogo; da rifare {sum(s == "rifai" for _, s, _ in piano)} (circa {tot} min)')
for v, s, why in piano: print(f'  {"*" if s == "rifai" else "-" if s == "salta" else " "} {v["id"]:<28} {why}')
if A.elenco: sys.exit(0)

errori = 0
for v, s, _ in piano:
    if s != 'rifai': continue
    t0 = time.time(); print(f'\n== {v["id"]}')
    r = subprocess.run(cmd(v), cwd=QUI, capture_output=True, text=True)
    log = (r.stdout + r.stderr).splitlines()
    for l in log:
        if l.startswith('  ') or 'FATTO' in l or 'fatto' == l.strip() or l.startswith('Error') or 'Traceback' in l: print('   ' + l.strip())
    if r.returncode:
        print('\n'.join('   ' + l for l in log[-25:])); print(f'!! {v["id"]}: lo script e\' terminato con errore'); errori += 1; break
    if A.bake and v.get('dopo_bake'):
        subprocess.run(v['dopo_bake'], cwd=QUI, check=True)
    if v.get('dopo'): v['dopo']()
    voce_cat = dict(sorgente=os.path.relpath(cmd(v)[1], REPO), aggiornato=time.strftime('%Y-%m-%d %H:%M'))
    if 'finale' in v:
        comprimi(v['grezzo'], v['finale'], v.get('comprimi', ()))
        err, g, f, info = verifica(v)
        if err:
            for e in err: print('!! ' + e)
            errori += 1; break
        voce_cat.update(file=os.path.relpath(v['finale'], REPO), kB=f['kB'], kB_grezzo=g['kB'], triangoli_per_lod=lod_tri(f['mesh']),
                        clip=f['clip'], avvisi=info.get('avvisi', []))
        if info.get('oggetti', {}).get('lod0'):
            o = info['oggetti']['lod0']['ingombro_m']; voce_cat['altezza_m'] = round(o[1][2] - o[0][2], 3)
        print(f'   -> {voce_cat["file"]}: {g["kB"]} kB -> {f["kB"]} kB, triangoli per livello {voce_cat["triangoli_per_lod"]}' + (f', clip {list(f["clip"])}' if f['clip'] else ''))
    voce_cat['uscite'] = [os.path.relpath(o, REPO) for o in v.get('uscite', []) if o.startswith(REPO)]
    catalogo[v['id']] = voce_cat; cache[v['id']] = chiave(v)
    json.dump(cache, open(CACHE, 'w'), indent=1)
    json.dump(dict(sorted(catalogo.items())), open(CATALOGO, 'w'), ensure_ascii=False, indent=1)
    print(f'   ok in {time.time() - t0:.0f} s')
print('\nfinito' + (f' con {errori} errori' if errori else ''))
sys.exit(1 if errori else 0)
