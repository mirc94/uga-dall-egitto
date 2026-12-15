# Fuga dall'Egitto - libreria comune di export per tutti gli script Blender.
#
# Ogni script che produce un modello per il gioco chiama  esporta(...)  invece di bpy.ops.export_scene.gltf:
# cosi' tutti i file escono con le stesse impostazioni (GLB, Y in alto, modificatori applicati, extras),
# con le misure controllate in metri e con nomi coerenti, e accanto al file grezzo resta un riassunto
# (<nome>.json: oggetti, triangoli per livello di dettaglio, ingombro in metri, clip) che esporta.py usa per
# verificare il file compresso che va nel gioco.
#
#   from esporta_lib import controlla_scena, crea_lod, esporta
#
# Regole:
#   - unita': sistema metrico, scala 1 (1 unita' Blender = 1 metro); Z in alto in Blender, Y in alto nel glTF.
#   - nomi: lettere, cifre e trattino basso, che iniziano con una lettera (niente spazi, accenti o ".001").
#     I nomi delle radici sono quelli che il gioco cerca; i livelli di dettaglio si chiamano <nome>__lod1,
#     <nome>__lod2 (oggetti) oppure lod0, lod1, lod2 (personaggi, sotto lo scheletro).
#   - misure: ogni oggetto deve stare tra 1 cm e 400 m; un personaggio tra 0,9 e 2,4 m.
import bpy, bmesh, json, os, re, time

NOME = re.compile(r'^[A-Za-z][A-Za-z0-9_]*$')
AVVISI = []


def avviso(msg):
    AVVISI.append(msg); print('  ! ' + msg)


def nome_pulito(s):
    import unicodedata
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = re.sub(r'\.\d+$', '', s)                      # suffisso di Blender .001
    s = re.sub(r'[^A-Za-z0-9_]+', '_', s).strip('_')
    return s if s and s[0].isalpha() else 'o_' + s


def controlla_scena(scn=None):
    """Unita' in metri: se la scena e' impostata diversamente la corregge e avvisa."""
    scn = scn or bpy.context.scene; u = scn.unit_settings
    if u.system != 'METRIC' or abs(u.scale_length - 1) > 1e-6:
        avviso(f'unita\' della scena {u.system} x{u.scale_length}: impostate a metri, scala 1')
        u.system = 'METRIC'; u.scale_length = 1.0
    u.length_unit = 'METERS'


def _tutti(objs):
    out = []
    for o in objs:
        out.append(o); out += [c for c in o.children_recursive]
    seen = set(); return [o for o in out if not (o.name in seen or seen.add(o.name))]


def controlla_nomi(objs, correggi_figli=True):
    """Le radici devono avere gia' un nome valido (il gioco le cerca per nome); i figli si correggono da soli."""
    for o in objs:
        if not NOME.match(o.name): avviso(f'nome non coerente: «{o.name}» (atteso {NOME.pattern})')
    for o in _tutti(objs):
        if o in objs or NOME.match(o.name): continue
        if correggi_figli:
            nuovo = nome_pulito(o.name)
            while nuovo in bpy.data.objects and bpy.data.objects[nuovo] != o: nuovo += '_'
            o.name = nuovo
        else: avviso(f'nome non coerente: «{o.name}»')


def ingombro(o, dg=None):
    """Riquadro nel mondo, in metri, della mesh valutata (con i modificatori)."""
    from mathutils import Vector
    dg = dg or bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg)
    pts = [e.matrix_world @ Vector(c) for c in e.bound_box]
    mn = [min(p[i] for p in pts) for i in range(3)]; mx = [max(p[i] for p in pts) for i in range(3)]
    return mn, mx


def controlla_misure(objs, minimo=.01, massimo=400.0, altezza=None):
    dg = bpy.context.evaluated_depsgraph_get()
    for o in _tutti(objs):
        if o.type != 'MESH': continue
        mn, mx = ingombro(o, dg); d = max(mx[i] - mn[i] for i in range(3))
        if d < minimo or d > massimo: avviso(f'{o.name}: misura {d:.3f} m fuori da {minimo}-{massimo} m (unita\' sbagliate?)')
        if any(s < 0 for s in o.scale): avviso(f'{o.name}: scala negativa {tuple(o.scale)} (normali rovesciate)')
        if not o.data.uv_layers: avviso(f'{o.name}: nessuna mappa UV')
        if not len(o.data.polygons): avviso(f'{o.name}: mesh vuota')
    if altezza:
        meshes = [o for o in _tutti(objs) if o.type == 'MESH']
        if meshes:
            z0 = min(ingombro(o, dg)[0][2] for o in meshes); z1 = max(ingombro(o, dg)[1][2] for o in meshes)
            h = z1 - z0
            if not (altezza[0] <= h <= altezza[1]): avviso(f'altezza {h:.2f} m fuori da {altezza[0]}-{altezza[1]} m')


def triangoli(o, dg=None):
    dg = dg or bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg)
    return sum(len(p.vertices) - 2 for p in e.data.polygons)


def crea_lod(o, rapporti=(.4, .15), min_tri=300):
    """Livelli di dettaglio di un oggetto: copie <nome>__lod1, __lod2 semplificate (collasso degli spigoli,
    UV, seconde UV e colori dei vertici conservati), nella stessa posizione e con lo stesso genitore.
    Gli oggetti sotto min_tri triangoli non ne hanno bisogno."""
    if o.type != 'MESH' or triangoli(o) < min_tri: return []
    out = []
    for i, r in enumerate(rapporti, 1):
        nome = f'{o.name}__lod{i}'
        if nome in bpy.data.objects: bpy.data.objects.remove(bpy.data.objects[nome])
        c = o.copy(); c.data = o.data.copy(); c.name = nome
        for col in o.users_collection: col.objects.link(c)
        for m in list(c.modifiers):          # i modificatori dell'originale vanno applicati prima di semplificare
            with bpy.context.temp_override(object=c, active_object=c): bpy.ops.object.modifier_apply(modifier=m.name)
        d = c.modifiers.new('lod', 'DECIMATE'); d.decimate_type = 'COLLAPSE'; d.ratio = r; d.use_collapse_triangulate = True
        with bpy.context.temp_override(object=c, active_object=c): bpy.ops.object.modifier_apply(modifier='lod')
        c.parent = o.parent; c.matrix_world = o.matrix_world.copy()
        out.append(c)
    return out


def riassunto(objs, extra=None):
    dg = bpy.context.evaluated_depsgraph_get(); R = {'oggetti': {}, 'clip': {}, 'avvisi': list(AVVISI)}
    for o in _tutti(objs):
        if o.type == 'MESH':
            mn, mx = ingombro(o, dg)
            R['oggetti'][o.name] = dict(triangoli=triangoli(o, dg), vertici=len(o.data.vertices),
                                       materiali=[m.name if m else None for m in o.data.materials],
                                       ingombro_m=[[round(v, 3) for v in mn], [round(v, 3) for v in mx]],
                                       uv=[u.name for u in o.data.uv_layers], pelle=any(m.type == 'ARMATURE' for m in o.modifiers))
        elif o.type == 'ARMATURE':
            R['ossa'] = len(o.data.bones)
    for a in bpy.data.actions:
        if a.users or a.use_fake_user:   # anche le clip delle forme
            r = a.frame_range; R['clip'][a.name] = round((r[1] - r[0]) / bpy.context.scene.render.fps, 3)
    if extra: R.update(extra)
    return R


def esporta(percorso, objs, *, texture='NONE', qualita=86, pelli=False, animazioni=False, colori='ACTIVE', extras=True,
            altezza=None, extra=None, applica=None, massimo=400.0):
    """Esporta gli oggetti (con i figli) in un GLB con le impostazioni comuni e scrive il riassunto accanto.
    texture: 'NONE' (le fornisce il gioco) o 'WEBP' (dentro il file). pelli: scheletro e clip.
    altezza: intervallo atteso in metri per i personaggi."""
    t0 = time.time()
    controlla_scena(); controlla_nomi(objs); controlla_misure(objs, massimo=massimo, altezza=altezza)
    for x in bpy.context.view_layer.objects: x.select_set(False)
    for o in _tutti(objs):
        if o.name in bpy.context.view_layer.objects: o.select_set(True)
    opts = dict(filepath=percorso, export_format='GLB', use_selection=True, export_yup=True,
                export_apply=(not pelli) if applica is None else applica, export_texcoords=True, export_normals=True,
                export_materials='EXPORT', export_extras=extras, export_vertex_color=colori)
    if texture == 'NONE': opts['export_image_format'] = 'NONE'
    else: opts.update(export_image_format=texture, export_image_quality=qualita)
    if pelli or animazioni:      # scheletri e clip; animazioni: anche le forme (shape key) animate
        opts.update(export_skins=pelli, export_animations=True, export_animation_mode='ACTIONS', export_force_sampling=True,
                    export_frame_step=1, export_def_bones=False, export_morph=True, export_morph_normal=True)
    else: opts.update(export_animations=False, export_skins=False)
    bpy.ops.export_scene.gltf(**opts)
    R = riassunto(objs, extra); R['file'] = os.path.basename(percorso); R['kB'] = os.path.getsize(percorso) // 1024
    R['secondi'] = round(time.time() - t0, 1)
    with open(os.path.splitext(percorso)[0] + '.json', 'w', encoding='utf-8') as f: json.dump(R, f, ensure_ascii=False, indent=1)
    tot = sum(v['triangoli'] for k, v in R['oggetti'].items() if '__lod' not in k and not k.startswith('lod') or k == 'lod0')
    print(f'  esportato {R["file"]}: {len(R["oggetti"])} mesh, {tot} triangoli, {R["kB"]} kB, {len(R["clip"])} clip, {len(AVVISI)} avvisi')
    return R
