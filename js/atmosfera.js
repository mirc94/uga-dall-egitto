// Atmosfera e profondita': nebbia bassa e foschia lontana, ombre a cascata, ombre di contatto, fasci di luce dalle porte.
import * as THREE from 'three';

const mobile = matchMedia('(pointer:coarse)').matches || Math.min(screen.width, screen.height) < 700;

/* =====================================================================
   NEBBIA: foschia lontana (prospettiva aerea) + nebbia che si addensa verso il basso
   ---------------------------------------------------------------------
   Sostituisce il pezzo di shader della nebbia di three.js per tutti i materiali.
   La foschia cresce con la distanza; la nebbia bassa ha densita' che cala con l'altezza (exp(-y/spessore)) ed e'
   integrata lungo il raggio dalla camera al punto, cosi' la valle del Nilo e il mare si riempiono e i tetti emergono.
   I due parametri della nebbia bassa viaggiano nelle parti decimali di fog.near (densita') e fog.far (spessore / 10),
   cosi' arrivano a ogni materiale, anche a quelli degli addon (acqua), senza uniformi in piu'.
   ===================================================================== */
THREE.ShaderChunk.fog_pars_vertex = `
#ifdef USE_FOG
	varying float vFogDepth;
	varying vec3 vFogW;
#endif`;
THREE.ShaderChunk.fog_vertex = `
#ifdef USE_FOG
	vFogDepth = - mvPosition.z;
	vFogW = ( mvPosition.xyz - viewMatrix[ 3 ].xyz ) * mat3( viewMatrix );
#endif`;
THREE.ShaderChunk.fog_pars_fragment = `
#ifdef USE_FOG
	uniform vec3 fogColor;
	varying float vFogDepth;
	varying vec3 vFogW;
	#ifdef FOG_EXP2
		uniform float fogDensity;
	#else
		uniform float fogNear;
		uniform float fogFar;
	#endif
#endif`;
THREE.ShaderChunk.fog_fragment = `
#ifdef USE_FOG
	#ifdef FOG_EXP2
		float fogFactor = 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth );
		gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
	#else
	{
		vec3 fRay = vFogW - cameraPosition; float fD = length( fRay );
		float fN = floor( fogNear ), fF = floor( fogFar ), fDen = fract( fogNear ), fTh = max( .25, fract( fogFar ) * 10.0 );
		// foschia: dolce vicino, piena verso l'orizzonte
		float fx = max( 0.0, fD - fN ) / max( 1.0, fF - fN );
		float haze = 1.0 - exp( - fx * fx * 2.4 - fx * .55 );
		// nebbia bassa: densita' fDen * exp( -y / fTh ), integrata lungo il raggio
		float y0 = max( cameraPosition.y, -3.0 ), y1 = max( vFogW.y, -3.0 ), dy = y1 - y0;
		float e0 = exp( - y0 / fTh ), e1 = exp( - y1 / fTh );
		float od = abs( dy ) > .02 ? ( e0 - e1 ) * fTh / dy : e0;
		float low = 1.0 - exp( - fDen * .11 * fD * od );
		// la nebbia bassa e' piu' chiara e fredda della foschia: goccioline che diffondono la luce del cielo
		vec3 mistC = mix( fogColor, vec3( dot( fogColor, vec3( .3, .4, .3 ) ) ) * vec3( .97, 1.0, 1.05 ) * 1.22, .6 );
		vec3 c = mix( gl_FragColor.rgb, mistC, low );
		gl_FragColor.rgb = mix( c, fogColor, haze );
	}
	#endif
#endif`;

/* densita' della nebbia bassa, spessore (m) e scala della distanza della foschia per zona e ora (chiavi di gradeKey) */
const NEBBIA = {
  ramses_giorno: [.6, 1.0, .92],     // la riva del Nilo al mattino
  gosen_giorno: [.3, 1.0, .94],
  succot_giorno: [.05, 1.0, .8],     // deserto: poca nebbia, foschia calda piu' vicina
  etham_giorno: [.04, 1.0, .76],
  piairot_giorno: [.16, 1.6, .8],     // l'aria del mare
  casa_giorno: [0, 1, 1], casa_notte: [0, 1, 1],
  tramonto: [.16, 1.2, .9],
  pasqua: [.34, 1.0, 1],              // velo basso sotto la luna
  mare_notte: [.3, 2.2, .9],
  mare_alba: [.75, 3.2, .8],          // il mare all'alba
};
const cur = { d: .2, th: 1.2, fk: 1 };
const NO_MIST = location.search.includes('nonebbia');   // per confronto: ?nonebbia
export const MIST = { value: .2 };    // per i fasci di luce: piu' nebbia, piu' si vedono
export function stepNebbia(fog, key, near, far, dt, first = false) {
  const [d, th, fk] = NEBBIA[key] || NEBBIA.gosen_giorno, k = first ? 1 : 1 - Math.exp(-dt * .8);
  cur.d += ((NO_MIST || window.__nonebbia ? 0 : d) - cur.d) * (window.__nonebbia ? 1 : k); cur.th += (th - cur.th) * k; cur.fk += (fk - cur.fk) * k;
  const n = Math.max(1, Math.floor(near * cur.fk)), f = Math.max(n + 10, Math.floor(far * cur.fk));
  fog.near = n + Math.min(.999, Math.max(0, cur.d));
  fog.far = f + Math.min(.999, cur.th / 10);
  MIST.value = cur.d;
}

/* =====================================================================
   OMBRE A CASCATA
   ---------------------------------------------------------------------
   Due mappe d'ombra dalla stessa luce: una stretta e nitida davanti al giocatore, una larga e morbida per il resto.
   La seconda luce ha intensita' zero: serve solo per la sua mappa. Ogni pixel usa la mappa giusta per la sua
   distanza dalla camera, con una dissolvenza tra le due (pezzo di shader delle luci sostituito per tutti i materiali).
   ===================================================================== */
const CASC_A = 9.5, CASC_B = 13.5;
{
  const ORIG = 'directionalLightShadow = directionalLightShadows[ i ];\n\t\tdirectLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( directionalShadowMap[ i ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;';
  const src = THREE.ShaderChunk.lights_fragment_begin;
  if (!src.includes(ORIG)) console.warn('ombre a cascata: pezzo di shader non trovato');
  const sh = j => `getShadow( directionalShadowMap[ ${j} ], directionalLightShadows[ ${j} ].shadowMapSize, directionalLightShadows[ ${j} ].shadowIntensity, directionalLightShadows[ ${j} ].shadowBias, directionalLightShadows[ ${j} ].shadowRadius, vDirectionalShadowCoord[ ${j} ] )`;
  THREE.ShaderChunk.lights_fragment_begin = src.replace(ORIG, `
		#if UNROLLED_LOOP_INDEX == 0 && NUM_DIR_LIGHT_SHADOWS > 1
		{
			float cw = smoothstep( ${CASC_A.toFixed(2)}, ${CASC_B.toFixed(2)}, - geometryPosition.z ), s0 = 1.0, s1 = 1.0;
			if ( cw < .999 ) s0 = ${sh(0)};
			if ( cw > .001 ) s1 = ${sh(1)};
			directLight.color *= ( directLight.visible && receiveShadow ) ? mix( s0, s1, cw ) : 1.0;
		}
		#elif UNROLLED_LOOP_INDEX != 1 || NUM_DIR_LIGHT_SHADOWS < 2
		${ORIG}
		#endif`);
}
export function createCascades(scene, sun) {
  const far = new THREE.DirectionalLight(0xffffff, 0);
  far.castShadow = true; far.shadow.mapSize.setScalar(mobile ? 1024 : 2048);
  far.shadow.bias = -.0006; far.shadow.normalBias = .09; far.shadow.radius = 2;
  far.shadow.autoUpdate = false; scene.add(far, far.target);
  sun.shadow.mapSize.setScalar(mobile ? 1024 : 2048); sun.shadow.bias = -.0003; sun.shadow.normalBias = .025;
  if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; }
  const fw = new THREE.Vector3(), c = new THREE.Vector3(), r = new THREE.Vector3(), u = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  let frame = 0;
  // centro, mezza larghezza, texel agganciati alla griglia della mappa: l'ombra non "trema" quando ci si muove
  function fit(light, cam, dir, ahead, half) {
    cam.getWorldDirection(fw); fw.y = 0; if (fw.lengthSq() < 1e-4) fw.set(0, 0, -1); fw.normalize();
    c.copy(cam.position).addScaledVector(fw, ahead);
    r.crossVectors(dir, Math.abs(dir.y) > .99 ? fw : up).normalize(); u.crossVectors(r, dir);
    const tex = 2 * half / light.shadow.mapSize.x;
    const a = Math.round(c.dot(r) / tex) * tex, b = Math.round(c.dot(u) / tex) * tex, d = c.dot(dir);
    light.target.position.copy(r).multiplyScalar(a).addScaledVector(u, b).addScaledVector(dir, d);
    light.position.copy(light.target.position).addScaledVector(dir, 300);
    const sc = light.shadow.camera;
    if (sc.right !== half) { Object.assign(sc, { left: -half, right: half, top: half, bottom: -half, near: 1, far: 700 }); sc.updateProjectionMatrix(); }
  }
  return {
    far,
    update(cam, dir) {
      // la cascata vicina deve coprire tutto cio' che si vede fino a CASC_B, anche sugli schermi larghi
      const tanH = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2)) * cam.aspect;
      fit(sun, cam, dir, CASC_B * .45, 1.5 + CASC_B * Math.max(1, tanH) * .85);
      // la lontana si aggiorna un fotogramma si' e uno no: mappa e posizione restano sempre in accordo
      if ((frame++ & 1) === 0 || !mobile) { fit(far, cam, dir, 55, 85); far.shadow.needsUpdate = true; }
    },
  };
}

/* =====================================================================
   OMBRE DI CONTATTO: macchie morbide sotto i piedi di persone, folla e animali
   ===================================================================== */
function blobTex() {
  const n = 64, c = document.createElement('canvas'); c.width = c.height = n; const g = c.getContext('2d'), im = g.createImageData(n, n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const dx = (x + .5) / n * 2 - 1, dy = (y + .5) / n * 2 - 1, r2 = dx * dx + dy * dy, a = r2 >= 1 ? 0 : Math.exp(-r2 * 3.2) * (1 - r2);
    const i = (y * n + x) * 4; im.data[i] = im.data[i + 1] = im.data[i + 2] = 255; im.data[i + 3] = Math.round(a * 255);
  }
  g.putImageData(im, 0, 0); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.NoColorSpace; return t;
}
export function createContatti(scene, heightAt, max = 640) {
  const g = new THREE.PlaneGeometry(1, 1); g.rotateX(-Math.PI / 2);
  const mat = new THREE.MeshBasicMaterial({ color: 0x000000, alphaMap: blobTex(), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4 });
  mat.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <color_fragment>', '#include <color_fragment>\n#ifdef USE_INSTANCING_COLOR\n diffuseColor.a *= vColor.r;\n#endif\n diffuseColor.rgb = vec3( 0.0 );'); };
  mat.customProgramCacheKey = () => 'contatto';
  const im = new THREE.InstancedMesh(g, mat, max); im.frustumCulled = false; im.renderOrder = 1; im.count = 0;
  im.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(max * 3), 3);
  scene.add(im);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3(), Y = new THREE.Vector3(0, 1, 0), col = new THREE.Color();
  let cam = null, base = mobile ? .85 : .7;
  const api = {
    mesh: im,
    begin(camera) { cam = camera; im.count = 0; },
    // x, z: centro; w, l: larghezza e lunghezza (m); yaw; k: intensita' (0-1); y: altezza dell'oggetto (si schiarisce se e' sollevato)
    add(x, z, w, l, yaw, k, y = null) {
      if (im.count >= max) return;
      const gy = heightAt(x, z), dc = Math.hypot(x - cam.position.x, z - cam.position.z);
      let a = k * base * (1 - THREE.MathUtils.smoothstep(dc, 28, 55));
      if (y !== null) { const lift = Math.max(0, y - gy); a *= 1 - THREE.MathUtils.smoothstep(lift, .02, .22); const g2 = 1 + lift * 1.5; w *= g2; l *= g2; }
      if (a < .01) return;
      q.setFromAxisAngle(Y, yaw); m.compose(p.set(x, gy + .02, z), q, s.set(w, 1, l));
      im.setMatrixAt(im.count, m); im.setColorAt(im.count, col.setRGB(a, 0, 0)); im.count++;
    },
    end() { im.instanceMatrix.needsUpdate = true; im.instanceColor.needsUpdate = true; },
  };
  return api;
}

/* =====================================================================
   FASCI DI LUCE DALLE PORTE
   ---------------------------------------------------------------------
   Volume davanti a un'apertura (porta aperta, fessure di una porta chiusa) illuminato da una lampada dentro casa.
   Lo shader percorre il raggio di vista dentro il volume e somma la luce che una lampada di raggio R fa passare per
   l'apertura, con penombra che si allarga, calo con la distanza e pulviscolo. Riferimento locale: apertura nel piano
   z = 0, x di lato, y in alto dal suolo, z verso l'esterno.
   ===================================================================== */
const SHAFT_VS = `
  varying vec3 vL; varying vec3 vC;
  void main(){ vL = position; vC = ( inverse( modelMatrix ) * vec4( cameraPosition, 1.0 ) ).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }`;
const SHAFT_FS = `
  uniform vec4 uOpen; uniform vec4 uLamp; uniform float uLen, uK, uTime, uMist; uniform vec3 uCol, uBmin, uBmax;
  varying vec3 vL; varying vec3 vC;
  float h3(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float n3(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.-2.*f);
    return mix(mix(mix(h3(i), h3(i+vec3(1,0,0)), f.x), mix(h3(i+vec3(0,1,0)), h3(i+vec3(1,1,0)), f.x), f.y),
               mix(mix(h3(i+vec3(0,0,1)), h3(i+vec3(1,0,1)), f.x), mix(h3(i+vec3(0,1,1)), h3(i+vec3(1,1,1)), f.x), f.y), f.z); }
  float dens(vec3 p){
    float s = p.z, g = ( uLamp.z + s ) / uLamp.z, pen = uLamp.w * s / uLamp.z + .012;
    float xa = uLamp.x + ( uOpen.x - uLamp.x ) * g, xb = uLamp.x + ( uOpen.y - uLamp.x ) * g;
    float ya = uLamp.y + ( uOpen.z - uLamp.y ) * g, yb = uLamp.y + ( uOpen.w - uLamp.y ) * g;
    float fx = smoothstep( xa - pen, xa + pen, p.x ) * ( 1. - smoothstep( xb - pen, xb + pen, p.x ) );
    float fy = smoothstep( ya - pen, ya + pen, p.y ) * ( 1. - smoothstep( yb - pen, yb + pen, p.y ) ) * smoothstep( 0., .06, p.y );
    // luce della lampada: cala col quadrato della distanza e si spegne in fondo al volume
    return fx * fy / ( g * g ) * ( 1. - smoothstep( uLen * .5, uLen, s ) ) * smoothstep( 0., .05, s );
  }
  void main(){
    vec3 d = normalize( vL - vC ), inv = 1. / d;
    vec3 ta = ( uBmin - vC ) * inv, tb = ( uBmax - vC ) * inv, tn = min( ta, tb ), tf = max( ta, tb );
    float t0 = max( max( tn.x, tn.y ), tn.z ), t1 = min( min( tf.x, tf.y ), tf.z );
    // da fuori si disegna solo la faccia d'ingresso, da dentro solo quella d'uscita: il volume si somma una volta
    if ( gl_FrontFacing != ( t0 > 0. ) ) discard;
    float a = max( t0, 0. ), len = max( 0., t1 - a );
    float jit = fract( 52.9829189 * fract( dot( gl_FragCoord.xy, vec2( .06711056, .00583715 ) ) ) );
    float sum = 0., dt = len / float( STEPS );
    for ( int i = 0; i < STEPS; i++ ) {
      vec3 p = vC + d * ( a + ( float( i ) + jit ) * dt );
      float dn = dens( p );
      if ( dn > .001 ) dn *= .55 + .9 * n3( p * vec3( 3.2, 2.4, 3.2 ) + vec3( 0., uTime * .12, uTime * .05 ) );
      sum += dn * dt;
    }
    // vicino alla camera il volume sparisce dolcemente (niente bagliore pieno schermo se ci si entra)
    float near = smoothstep( .3, 1.6, length( vL - vC ) );
    gl_FragColor = vec4( uCol * sum * uK * ( .35 + uMist * 2.2 ) * near, 1. );
  }`;
export function createShaft({ open, lamp, len = 4, color = '#ffb062', k = 1 }) {
  const [x0, x1, y0, y1] = open, [lx, ly, ld, R] = lamp, g = (ld + len) / ld, pe = R * len / ld + .05;
  const xs = [x0, x1, lx + (x0 - lx) * g - pe, lx + (x1 - lx) * g + pe], ys = [y0, y1, ly + (y0 - ly) * g - pe, ly + (y1 - ly) * g + pe];
  const bmin = new THREE.Vector3(Math.min(...xs), Math.max(0, Math.min(...ys)), 0), bmax = new THREE.Vector3(Math.max(...xs), Math.max(...ys), len);
  const geo = new THREE.BoxGeometry(bmax.x - bmin.x, bmax.y - bmin.y, bmax.z - bmin.z);
  geo.translate((bmin.x + bmax.x) / 2, (bmin.y + bmax.y) / 2, (bmin.z + bmax.z) / 2);
  const mat = new THREE.ShaderMaterial({
    uniforms: { uOpen: { value: new THREE.Vector4(x0, x1, y0, y1) }, uLamp: { value: new THREE.Vector4(lx, ly, ld, R) }, uLen: { value: len }, uK: { value: 0 },
      uTime: SHAFT_TIME, uMist: MIST, uCol: { value: new THREE.Color(color) }, uBmin: { value: bmin.clone().addScalar(-.001) }, uBmax: { value: bmax.clone().addScalar(.001) } },
    defines: { STEPS: mobile ? 8 : 14 }, vertexShader: SHAFT_VS, fragmentShader: SHAFT_FS,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, fog: false,
  });
  const mesh = new THREE.Mesh(geo, mat); mesh.userData.k = k; mesh.renderOrder = 3; mesh.visible = false;
  return mesh;
}
export const SHAFT_TIME = { value: 0 };
