"""Sons de l'ARENE DES CHAMPIONS (niveau bonus) - outil de développement, hors jeu.

    python tools/sons_arene.py          # génère les sons dans resources/sound/arene/

- foule_colere.ogg  : public de monstres en colère (boucle sans coupure) : grondements, cris, huées,
                      martèlements de pieds en rythme.
- foule_rugit.ogg   : la foule explose (quand la herse s'ouvre, quand un champion tombe).
- foule_acclame.ogg : clameur de victoire (bête) à la fin d'une vague.
- herse.ogg         : la herse se lève : cliquet du treuil, chaînes qui grincent, frottement du fer
                      dans les rainures, puis le choc final en haut.
- reine_0..4.ogg    : voix de la reine : vrais cris de monstres du jeu (mv, caco, cyber...) très graves,
                      noyés de bave (succions, bulles, gouttes) ; reine_4 = rugissement long.
- music/arene_metal.ogg : musique métal du combat (galops, double pédale, break), en boucle.
"""
import os
import subprocess
import wave

import numpy as np

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'resources', 'sound', 'arene')
RNG = np.random.default_rng(2187)


def t_(dur):
    return np.arange(int(SR * dur)) / SR


def norm(x, peak=0.9):
    return x / (np.abs(x).max() + 1e-9) * peak


def band(x, lo, hi):
    """Filtre passe-bande par FFT (doux sur les bords)."""
    n = x.size
    f = np.fft.rfftfreq(n, 1 / SR)
    X = np.fft.rfft(x)
    g = 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * g, n)


def formants(x, peaks):
    """Voyelle : somme de résonances (fréquence, largeur, gain) appliquée par FFT."""
    n = x.size
    f = np.fft.rfftfreq(n, 1 / SR)
    X = np.fft.rfft(x)
    g = np.zeros_like(f)
    for fc, bw, gain in peaks:
        g += gain / (1 + ((f - fc) / bw) ** 2)
    return np.fft.irfft(X * g, n)


def smooth_noise(n, rate, rng):
    """Bruit lent (enveloppe qui fluctue) : interpolation de points tirés au hasard."""
    k = max(2, int(n / SR * rate) + 2)
    pts = rng.uniform(0, 1, k)
    return np.interp(np.arange(n), np.linspace(0, n, k), pts)


def saw_voice(dur, f0, rng, vib=6.0, rough=0.0):
    """Voix rauque : dent de scie à hauteur qui glisse + vibrato + modulation de rugosité."""
    tt = t_(dur)
    glide = f0 * (1 + 0.25 * (smooth_noise(tt.size, 1.5, rng) - 0.5))
    f = glide * (1 + 0.03 * np.sin(2 * np.pi * vib * tt + rng.uniform(0, 6)))
    ph = np.cumsum(f) / SR
    s = 2 * (ph % 1) - 1
    if rough:
        s *= 1 + rough * np.sin(2 * np.pi * rng.uniform(25, 45) * tt)
    return s


def write(name, mono, stereo_spread=0.0):
    os.makedirs(OUT, exist_ok=True)
    mono = np.clip(mono, -1, 1)
    if stereo_spread:
        d = int(SR * stereo_spread)
        left, right = mono, np.concatenate([mono[-d:], mono[:-d]])
        data = np.column_stack([left, right])
    else:
        data = np.column_stack([mono, mono])
    wav = os.path.join(OUT, name + '.wav')
    with wave.open(wav, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((data * 32767).astype(np.int16).tobytes())
    ogg = os.path.join(OUT, name + '.ogg')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', 'libvorbis', '-q:a', '4', ogg], check=True)
    os.remove(wav)
    print('  ', ogg)


# ----------------------------------------------------------------------------- foule
VOWELS = [((450, 90, 1.0), (900, 140, 0.6), (2500, 300, 0.2)),     # "o" / "ou" : huées
          ((700, 110, 1.0), (1200, 160, 0.7), (2600, 300, 0.3)),   # "a" : cris
          ((350, 80, 1.0), (700, 120, 0.4), (2300, 280, 0.15))]    # "u" : grondement


def crowd_bed(dur, rng, anger=1.0):
    """Masse de la foule : bruit coloré qui respire + des dizaines de voix rauques qui crient."""
    n = int(SR * dur)
    tt = t_(dur)
    out = np.zeros(n)
    # 1. la rumeur (bruit filtré, enveloppe lente)
    hiss = band(rng.normal(0, 1, n), 160, 2200)
    out += hiss * (0.55 + 0.45 * smooth_noise(n, 0.8, rng)) * 0.9
    # 2. les voix : chaque monstre crie par moments
    for i in range(46):
        f0 = rng.uniform(70, 190) if i % 3 else rng.uniform(190, 330)
        v = saw_voice(dur, f0, rng, vib=rng.uniform(4, 8), rough=rng.uniform(0.2, 0.7))
        env = smooth_noise(n, rng.uniform(0.6, 2.2), rng)
        env = np.clip((env - (0.55 - 0.15 * anger)) * 3.0, 0, 1) ** 1.5      # par bouffées
        v = formants(v * env, VOWELS[i % 3])
        out += v * rng.uniform(0.25, 0.6)
    # 3. grondements graves (les gros monstres)
    growl = band(rng.normal(0, 1, n), 40, 220) * (1 + 0.6 * np.sin(2 * np.pi * 31 * tt))
    out += growl * smooth_noise(n, 0.5, rng) * 1.4
    return out


def stomps(dur, bpm, rng, accent=1.0):
    """Martèlement des pieds / poings sur les gradins, en rythme (la foule veut du sang)."""
    n = int(SR * dur)
    out = np.zeros(n)
    beat = 60 / bpm
    k = int(SR * 0.22)
    tt = np.arange(k) / SR
    for b in np.arange(0, dur - 0.25, beat):
        for j in range(10):                                    # chacun frappe un peu à côté
            s = int((b + rng.normal(0, 0.012)) * SR)
            if 0 <= s < n - k:
                thump = np.sin(2 * np.pi * rng.uniform(55, 85) * tt) * np.exp(-tt * 28)
                slap = rng.normal(0, 1, k) * np.exp(-tt * 70) * 0.25
                out[s:s + k] += (thump + slap) * rng.uniform(0.4, 1.0) * accent
    return band(out, 30, 1800)


_SRC = {}


def monster_cries():
    """Les vrais cris de monstres du jeu (zombie, caco, cyber, mv, douleur, mort), découpés en syllabes."""
    if _SRC:
        return _SRC['cries']
    cries = []
    for name in ('zombie.mp3', 'caco.mp3', 'cyber.mp3', 'mv.mp3', 'npc_pain.wav', 'npc_death.wav', 'npc_attack.wav'):
        x = load_src(name)
        env = np.convolve(np.abs(x), np.ones(1500) / 1500, mode='same')
        thr = env.max() * 0.18
        on = env > thr
        k = 0
        while k < x.size:                                    # chaque bouffée sonore = un cri
            if on[k]:
                e = k
                while e < x.size and on[e]:
                    e += 1
                if e - k > SR * 0.12:
                    a, b = max(0, k - 800), min(x.size, e + 2500)
                    seg = x[a:b] * np.minimum(1, np.minimum(np.arange(b - a), np.arange(b - a)[::-1]) / 600)
                    cries.append(seg)
                k = e
            k += 1
        rng = np.random.default_rng(len(cries) + 5)          # + des fragments au hasard : plus de variété
        loud = np.nonzero(env > thr)[0]
        for _ in range(14 if loud.size else 0):
            c = loud[rng.integers(loud.size)]
            L = int(SR * rng.uniform(0.25, 0.8))
            a = max(0, min(x.size - L, c - L // 3))
            seg = x[a:a + L].copy()
            seg *= np.minimum(1, np.minimum(np.arange(seg.size), np.arange(seg.size)[::-1]) / 900)
            cries.append(seg)
    _SRC['cries'] = cries
    return cries


def real_crowd(dur, rng, density=9.0, anger=1.0):
    """Foule de monstres : des centaines de cris réels, désaccordés, à des distances différentes (les
    lointains sont étouffés et réverbérés), sur une rumeur grave continue."""
    n = int(SR * dur)
    near, far = np.zeros(n), np.zeros(n)
    cries = monster_cries()
    count = int(dur * density * anger)
    for _ in range(count):
        c = cries[rng.integers(len(cries))]
        c = pitch(c, rng.uniform(0.55, 1.25))                # chaque monstre a sa voix
        if c.size >= n:
            c = c[:n // 2]
        st = rng.integers(0, n - c.size)
        d = rng.uniform(0, 1)                                # distance dans les gradins
        g = rng.uniform(0.25, 1.0) * (1.0 - 0.6 * d)
        (far if d > 0.45 else near)[st:st + c.size] += c * g
    far = band(far, 80, 1600)
    far = far + np.concatenate([np.zeros(int(SR * 0.09)), far[:-int(SR * 0.09)]]) * 0.5 \
        + np.concatenate([np.zeros(int(SR * 0.21)), far[:-int(SR * 0.21)]]) * 0.3     # écho du colisée
    near = band(near, 60, 5000)
    rumble = band(rng.normal(0, 1, n), 40, 400) * (0.7 + 0.3 * smooth_noise(n, 0.6, rng))
    return norm(far) * 0.8 + norm(near) * 0.55 + norm(rumble) * 0.35


def foule_colere():
    dur = 16.0
    rng = np.random.default_rng(11)
    mix = norm(real_crowd(dur + 2, rng, 10.0)) * 0.85 + norm(stomps(dur + 2, 96, rng, 1.0)) * 0.3
    k = int(SR * 2)                                          # boucle sans coupure
    body = mix[:-k]
    w = np.linspace(0, 1, k)
    body[:k] = body[:k] * w + mix[-k:] * (1 - w)
    write('foule_colere', norm(body, 0.85), stereo_spread=0.013)


def foule_rugit():
    dur = 4.5
    rng = np.random.default_rng(23)
    tt = t_(dur)
    x = real_crowd(dur, rng, 34.0, 1.0)
    env = np.minimum(1, tt / 0.2) * np.exp(-np.maximum(0, tt - 1.3) * 0.9)
    write('foule_rugit', norm(x * env, 0.95), stereo_spread=0.011)


def foule_acclame():
    dur = 4.0
    rng = np.random.default_rng(37)
    tt = t_(dur)
    x = norm(real_crowd(dur, rng, 26.0)) + norm(stomps(dur, 150, rng, 1.6)) * 0.45
    env = np.minimum(1, tt / 0.15) * np.exp(-np.maximum(0, tt - 1.6) * 1.1)
    write('foule_acclame', norm(x * env, 0.9), stereo_spread=0.011)


# ----------------------------------------------------------------------------- herse
def herse():
    """La herse se lève (~4,6 s) : treuil à cliquet, chaînes, frottement du fer, choc final."""
    dur = 5.4
    rng = np.random.default_rng(5)
    n = int(SR * dur)
    tt = t_(dur)
    out = np.zeros(n)
    rise = 4.6
    # 1. coup de départ : le verrou saute
    k = int(SR * 0.5)
    tk = np.arange(k) / SR
    out[:k] += (np.sin(2 * np.pi * 70 * tk) * np.exp(-tk * 14) * 1.2
                + rng.normal(0, 1, k) * np.exp(-tk * 40) * 0.6)
    # 2. cliquet du treuil : clacs métalliques réguliers (de plus en plus rapides)
    p = 0.15
    while p < rise:
        s = int(p * SR)
        L = int(SR * 0.09)
        if s + L < n:
            tl = np.arange(L) / SR
            clack = rng.normal(0, 1, L) * np.exp(-tl * 90)
            ring = sum(np.sin(2 * np.pi * f * tl) * np.exp(-tl * d) for f, d in ((1850, 55), (2730, 70), (3900, 90)))
            out[s:s + L] += clack * 0.5 + ring * 0.22
        p += 0.21 - 0.05 * min(1.0, p / rise)
    # 3. chaînes : maillons qui cliquettent en grappes
    for _ in range(260):
        s = int(rng.uniform(0.1, rise) * SR)
        L = int(SR * 0.04)
        if s + L < n:
            tl = np.arange(L) / SR
            f = rng.uniform(2400, 5200)
            out[s:s + L] += np.sin(2 * np.pi * f * tl) * np.exp(-tl * 160) * rng.uniform(0.05, 0.18)
    # 4. frottement du fer dans les rainures de pierre + grincement
    grind = band(rng.normal(0, 1, n), 120, 1400) * (0.6 + 0.4 * smooth_noise(n, 6, rng))
    squeal_f = 610 + 90 * smooth_noise(n, 1.2, rng)
    squeal = np.sin(2 * np.pi * np.cumsum(squeal_f) / SR) * (smooth_noise(n, 2.0, rng) > 0.62) * 0.16
    gate = (tt > 0.12) & (tt < rise)
    out += (grind * 0.45 + band(squeal, 300, 3000)) * gate
    # 5. moteur / treuil grave qui force
    winch = np.sin(2 * np.pi * (48 + 6 * np.sin(2 * np.pi * 0.7 * tt)) * tt) * gate * 0.35
    out += winch
    # 6. choc final en haut + poussière de pierre
    s = int(rise * SR)
    k = n - s
    tk = np.arange(k) / SR
    out[s:] += (np.sin(2 * np.pi * 58 * tk) * np.exp(-tk * 7) * 1.4
                + band(rng.normal(0, 1, k), 80, 900) * np.exp(-tk * 5) * 0.8
                + np.sin(2 * np.pi * 1450 * tk) * np.exp(-tk * 12) * 0.2)
    write('herse', norm(out, 0.92))


# ----------------------------------------------------------------------------- reine
SND = os.path.join(ROOT, 'resources', 'sound')


def load_src(name):
    """Décode un son du jeu (mp3 / wav) en mono flottant 44,1 kHz."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(SND, name), '-f', 'f32le', '-ac', '1',
                          '-ar', str(SR), '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def pitch(x, k):
    """Change la hauteur (et la durée) : k < 1 = plus grave, plus lent, plus énorme."""
    n = int(x.size / k)
    return np.interp(np.arange(n) * k, np.arange(x.size), x)


def loudest(x, dur):
    """Le passage le plus fort (le cri) de `dur` secondes."""
    L = int(SR * dur)
    if x.size <= L:
        return np.pad(x, (0, L - x.size))
    e = np.convolve(x ** 2, np.ones(2048), mode='same')
    c = int(np.argmax(e))
    a = max(0, min(x.size - L, c - L // 3))
    return x[a:a + L]


def squelch(n, rng, count):
    """Succion visqueuse : bruit passé dans une résonance qui glisse (sluuurp), par à-coups."""
    out = np.zeros(n)
    for _ in range(count):
        L = int(SR * rng.uniform(0.12, 0.3))
        s = rng.integers(0, max(1, n - L))
        noise = rng.normal(0, 1, L)
        f0, f1 = rng.uniform(180, 380), rng.uniform(700, 1500)
        t = np.arange(L) / L
        fc = f0 + (f1 - f0) * np.sin(np.pi * t) ** 2
        # résonateur à deux pôles dont la fréquence suit fc
        y = np.zeros(L)
        r = 0.985
        y1 = y2 = 0.0
        for i in range(L):
            c = 2 * r * np.cos(2 * np.pi * fc[i] / SR)
            v = noise[i] + c * y1 - r * r * y2
            y2, y1 = y1, v
            y[i] = v
        env = np.sin(np.pi * t) ** 1.5
        out[s:s + L] += norm(y * env, rng.uniform(0.4, 0.9))
    return out


def plops(n, rng, count):
    """Gouttes de bave qui tombent : petits « plop » montants."""
    out = np.zeros(n)
    for _ in range(count):
        L = int(SR * 0.05)
        s = rng.integers(0, max(1, n - L))
        t = np.arange(L) / SR
        f = rng.uniform(250, 600) * (1 + t * 30)
        out[s:s + L] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 70) * rng.uniform(0.3, 0.7)
    return out


def reine(i):
    """Voix de la Reine : vrais cris de monstres du jeu, très graves, gorge pleine de bave."""
    rng = np.random.default_rng(300 + i)
    srcs = {'mv': load_src('mv.mp3'), 'caco': load_src('caco.mp3'), 'cyber': load_src('cyber.mp3'),
            'zombie': load_src('zombie.mp3')}
    plan = [('mv', 0.62, 0.7), ('caco', 0.55, 0.65), ('mv', 0.7, 0.5), ('zombie', 0.5, 0.85),
            ('cyber', 0.5, 1.6)][i]                       # (source, hauteur, durée de l'extrait)
    name, k, dur = plan
    growl = pitch(loudest(srcs[name], dur), k)
    other = pitch(loudest(srcs['caco' if name != 'caco' else 'mv'], dur), k * 0.8)[:growl.size]
    growl = growl + np.pad(other, (0, growl.size - other.size)) * 0.45
    n = growl.size
    tt = np.arange(n) / SR
    sub = band(pitch(growl, 0.5)[:n], 30, 260) * 0.9                 # sous-octave : la masse du ver
    voice = norm(band(growl, 60, 4200)) + norm(sub) * 0.6
    voice = formants(voice, ((260, 120, 1.4), (620, 180, 0.8), (1900, 400, 0.25)))
    gurgle = np.sin(2 * np.pi * rng.uniform(18, 27) * tt)            # la gorge noyée : modulation mouillée
    voice = norm(voice) * (0.75 + 0.25 * gurgle)
    wet = squelch(n, rng, 2 + i % 3) * 0.55 + plops(n, rng, int(n / SR * 9)) * 0.35
    bub = np.zeros(n)
    for _ in range(int(n / SR * 30)):                                 # bulles dans la bave
        L = int(SR * 0.025)
        s = rng.integers(0, max(1, n - L))
        t = np.arange(L) / SR
        f = rng.uniform(150, 420) * (1 + t * 22)
        bub[s:s + L] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 110) * rng.uniform(0.2, 0.5)
    env = np.minimum(1, tt / 0.03) * np.minimum(1, (tt[-1] - tt) / 0.15)
    out = (voice + wet + bub * 0.3) * env
    out = np.tanh(norm(out) * 1.6)                                    # un peu de saturation : rauque
    write('reine_%d' % i, norm(out, 0.92))


# ----------------------------------------------------------------------------- musique métal
BPM = 168


def _env_ar(L, a, r):
    t = np.arange(L) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))


def guitar(f, L, rng, mute=True, detune=0.0):
    """Accord de quinte saturé (fondamentale + quinte + octave), étouffé (mute) ou sonnant."""
    t = np.arange(L) / SR
    x = np.zeros(L)
    for ratio, amp in ((1.0, 1.0), (1.4983, 0.8), (2.0, 0.55)):
        for d in (-detune, detune):
            ph = rng.uniform(0, 1)
            x += amp * (2 * ((f * ratio * (1 + d) * t + ph) % 1) - 1)
    env = _env_ar(L, 0.003, 0.07 if mute else 0.9)
    x = np.tanh(x * env * 7.0)                                          # distorsion
    return x


def metal():
    """Morceau métal (boucle ~46 s, mi grave) : galops étouffés, accords ouverts, double pédale, break."""
    rng = np.random.default_rng(666)
    step = 60 / BPM / 4                                                 # double-croche
    bar = 16
    E = 82.41
    semis = lambda k: E * 2 ** (k / 12)
    gallop = [1, 0, 1, 1, 1, 0, 1, 1, 1, 0, 1, 1, 1, 0, 1, 1]
    sections = [
        ('A', [0, 0, 3, 2]),                    # galop
        ('B', [0, -4, -2, -5]),                 # accords ouverts + double pédale
        ('A', [0, 0, 5, 3]),
        ('C', [0, 1, 0, -1]),                   # break lourd en demi-tempo
    ]
    total_steps = sum(len(r) for _, r in sections) * bar * 2
    n = int(total_steps * step * SR) + SR
    gl, gr = np.zeros(n), np.zeros(n)
    bass, drums = np.zeros(n), np.zeros(n)
    S = int(step * SR)

    def put(buf, s, x):
        e = min(n, s + x.size)
        buf[s:e] += x[:e - s]

    kick_t = np.arange(int(0.18 * SR)) / SR
    kick = np.sin(2 * np.pi * (45 + 75 * np.exp(-kick_t * 40)) * kick_t) * np.exp(-kick_t * 18)
    kick += rng.normal(0, 1, kick_t.size) * np.exp(-kick_t * 300) * 0.4
    sn_t = np.arange(int(0.22 * SR)) / SR
    snare = band(rng.normal(0, 1, sn_t.size), 900, 8000) * np.exp(-sn_t * 22) + \
        np.sin(2 * np.pi * 190 * sn_t) * np.exp(-sn_t * 30) * 0.8
    hh_t = np.arange(int(0.05 * SR)) / SR
    hat = band(rng.normal(0, 1, hh_t.size), 6000, 16000) * np.exp(-hh_t * 90) * 0.35
    cr_t = np.arange(int(1.6 * SR)) / SR
    crash = band(rng.normal(0, 1, cr_t.size), 3000, 15000) * np.exp(-cr_t * 2.2) * 0.6

    pos = 0
    for rep in range(2):
        for kind, roots in sections:
            for bi, root in enumerate(roots):
                f = semis(root)
                if bi == 0:
                    put(drums, pos * S, crash)
                for st in range(bar):
                    s = (pos + st) * S
                    if kind == 'A':
                        if gallop[st]:
                            put(gl, s, guitar(f, S, rng, True, 0.002) * 0.9)
                            put(gr, s, guitar(f, S, rng, True, 0.003) * 0.9)
                            put(drums, s, kick)
                        if st in (4, 12):
                            put(drums, s, snare)
                        if st % 2 == 0:
                            put(drums, s, hat)
                    elif kind == 'B':
                        if st in (0, 8):
                            L = 8 * S
                            put(gl, s, guitar(f, L, rng, False, 0.003) * 0.8)
                            put(gr, s, guitar(f * (1.0 if st == 0 else 1.0), L, rng, False, 0.004) * 0.8)
                        put(drums, s, kick * 0.85)                          # double pédale
                        if st in (4, 12):
                            put(drums, s, snare)
                        if st % 4 == 2:
                            put(drums, s, hat)
                    else:                                                     # break : demi-tempo, syncopes
                        if st in (0, 3, 6, 10, 11, 14):
                            put(gl, s, guitar(f * 0.5 * 2, 2 * S, rng, True, 0.002))
                            put(gr, s, guitar(f * 0.5 * 2, 2 * S, rng, True, 0.003))
                            put(drums, s, kick)
                        if st == 8:
                            put(drums, s, snare * 1.1)
                        if st % 4 == 0:
                            put(drums, s, hat * 1.4)
                    if (kind != 'B' and (gallop[st] if kind == 'A' else st in (0, 3, 6, 10, 11, 14))) or \
                            (kind == 'B' and st % 2 == 0):
                        bt = np.arange(S * (2 if kind == 'B' else 1)) / SR
                        b = np.sin(2 * np.pi * f / 2 * bt) + 0.4 * (2 * ((f / 2 * bt) % 1) - 1)
                        put(bass, s, np.tanh(b * 2) * _env_ar(bt.size, 0.004, 0.25))
                pos += bar
    cab = lambda x: band(x, 90, 5200)                                   # « baffle » de guitare
    gl, gr = cab(gl), cab(gr)
    bass = band(bass, 35, 900)
    mixL = norm(gl) * 0.62 + norm(bass) * 0.45 + norm(drums) * 0.7
    mixR = norm(gr) * 0.62 + norm(bass) * 0.45 + norm(drums) * 0.7
    L = pos * S
    mixL, mixR = mixL[:L], mixR[:L]
    peak = max(np.abs(mixL).max(), np.abs(mixR).max()) + 1e-9
    os.makedirs(os.path.join(ROOT, 'resources', 'music'), exist_ok=True)
    wav = os.path.join(ROOT, 'resources', 'music', 'arene_metal.wav')
    data = np.column_stack([mixL, mixR]) / peak * 0.55              # (au niveau des autres musiques)
    with wave.open(wav, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((data * 32767).astype(np.int16).tobytes())
    ogg = wav[:-4] + '.ogg'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', 'libvorbis', '-q:a', '5', ogg], check=True)
    os.remove(wav)
    print('  ', ogg, round(L / SR, 1), 's')


if __name__ == '__main__':
    print('Sons de l\'arene :')
    foule_colere()
    foule_rugit()
    foule_acclame()
    herse()
    for i in range(5):
        reine(i)
    metal()
