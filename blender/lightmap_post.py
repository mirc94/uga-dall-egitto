# Dalla luce precalcolata (lm_*.npy, valori lineari) alle mappe del gioco:
# radice quadrata su 8 bit (piu' precisione nelle ombre), pulizia del rumore, WebP.
# Il gioco decodifica con  valore = texel^2 * MAX  (MAX stampato qui sotto, da copiare in LM.max).
import numpy as np, cv2, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'models', 'env')
names = {'day': 'giorno', 'night': 'notte'}
for ph, nm in names.items():
    a = np.load(os.path.join(HERE, 'bake', f'lm_{ph}.npy')).astype(np.float32)
    lum = a.mean(2)
    MAX = float(np.percentile(lum, 99.7)) * 1.15
    enc = np.sqrt(np.clip(a / MAX, 0, 1))
    u8 = (enc[..., ::-1] * 255 + .5).astype(np.uint8)            # BGR per OpenCV
    u8 = cv2.medianBlur(u8, 3)                                     # lucciole del campionamento
    u8 = cv2.fastNlMeansDenoisingColored(u8, None, 7, 7, 5, 17)    # grana residua, conserva i bordi delle ombre
    cv2.imwrite(os.path.join(OUT, f'casa_israelita_{nm}.webp'), u8, [cv2.IMWRITE_WEBP_QUALITY, 92])
    print(ph, 'MAX =', round(MAX, 4), 'kB =', os.path.getsize(os.path.join(OUT, f'casa_israelita_{nm}.webp')) // 1024)
