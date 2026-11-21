"""Compositeur des musiques de niveaux de STARDOOM (outil de développement, hors jeu).

    python tools/musique.py            # génère toutes les musiques dans resources/music/
    python tools/musique.py nid hades  # seulement certaines

Chaque morceau est sombre, dans la même famille tonale que la musique du premier niveau
(mi bémol mineur, tempo lent, son grave), et évoque son lieu. Ils bouclent sans coupure.
La musique du premier niveau (resources/sound/theme.mp3) n'est jamais modifiée.
"""
import os
import subprocess
import sys
import wave

import numpy as np

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'resources', 'music')

# ----------------------------------------------------------------------------- outils
TAB = 4096


def _bl_table(harmonics, kind='saw'):
    x = np.arange(TAB) / TAB
    t = np.zeros(TAB)
    for k in range(1, harmonics + 1):
        if kind == 'square' and k % 2 == 0:
            continue
        t += np.sin(2 * np.pi * k * x) / k
    return t / np.abs(t).max()


TABLES = {(h, k): _bl_table(h, k) for h in (3, 6, 12, 24) for k in ('saw', 'square')}


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def osc(freq, n, table=(12, 'saw'), phase=0.0):
    """oscillateur à table d'onde (freq : nombre ou tableau)."""
    f = np.broadcast_to(np.asarray(freq, float), (n,))
    ph = (phase + np.cumsum(f) / SR) % 1.0
    return TABLES[table][(ph * TAB).astype(np.int32)]


def sine(freq, n, phase=0.0):
    f = np.broadcast_to(np.asarray(freq, float), (n,))
    return np.sin(2 * np.pi * (np.cumsum(f) / SR + phase))


def adsr(n, a=0.01, d=0.1, s=0.7, r=0.2):
    a, d, r = int(a * SR), int(d * SR), int(r * SR)
    e = np.full(n, s)
    a = min(a, n)
    e[:a] = np.linspace(0, 1, a, endpoint=False) if a else e[:a]
    d2 = min(d, max(0, n - a))
    if d2:
        e[a:a + d2] = np.linspace(1, s, d2)
    r = min(r, n)
    if r:
        e[n - r:] *= np.linspace(1, 0, r)
    return e


def fft_filter(x, lo=0.0, hi=20000.0):
    """filtre passe-bande doux appliqué au signal entier (domaine fréquentiel)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if hi < 20000:
        g *= 1 / (1 + (f / hi) ** 4)
    if lo > 0:
        g *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 4)
    return np.fft.irfft(X * g, len(x))


def conv(a, b):
    n = len(a) + len(b) - 1
    size = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(a, size) * np.fft.rfft(b, size), size)[:n]


class Mix:
    """Piste stéréo : on y place des sons (avec panoramique), puis réverbération et mastering."""

    def __init__(self, seconds, seed=0):
        self.n = int(seconds * SR)
        self.tail = int(6 * SR)                          # place pour les queues de réverbération
        self.dry = np.zeros((self.n + self.tail, 2))
        self.wet = np.zeros((self.n + self.tail, 2))
        self.rng = np.random.RandomState(seed)

    def add(self, sig, t, pan=0.0, gain=1.0, verb=0.3):
        i = int(t * SR) % self.n
        sig = np.asarray(sig) * gain
        if sig.ndim == 1:
            l, r = np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)
            sig = np.stack([sig * l, sig * r], axis=1)
        end = min(len(self.dry), i + len(sig))
        k = end - i
        self.dry[i:end] += sig[:k] * (1 - verb * 0.5)
        self.wet[i:end] += sig[:k] * verb
        if k < len(sig):                                 # dépasse la fin : revient au début (boucle)
            rest = sig[k:]
            self.dry[:len(rest)] += rest * (1 - verb * 0.5)
            self.wet[:len(rest)] += rest * verb

    def render(self, room=3.5, dark=6000, level=0.13):
        rng = self.rng
        m = int(room * SR)
        out = self.dry.copy()
        for c in range(2):                               # réverbération longue, décorrélée G/D
            ir = rng.uniform(-1, 1, m) * np.exp(-np.linspace(0, 7, m))
            ir = fft_filter(ir, 80, 5000)
            w = conv(self.wet[:, c], ir)[:len(out)]
            out[:, c] += w / (np.abs(ir).sum() ** 0.5 + 1e-9) * 0.9
        for c in range(2):
            out[:, c] = fft_filter(out[:, c], 30, dark)  # son grave et sombre, comme le thème
        loop = out[:self.n].copy()
        loop[:self.tail] += out[self.n:self.n + self.tail]   # la queue revient au début : boucle sans coupure
        rms = np.sqrt((loop ** 2).mean()) + 1e-9
        loop *= level / rms
        loop = np.tanh(loop * 1.2) / 1.2                 # limiteur doux
        loop *= 0.125 / (np.sqrt((loop ** 2).mean()) + 1e-9)   # même volume que la musique du 1er niveau
        loop = np.clip(loop, -0.95, 0.95)
        f = int(0.02 * SR)                               # micro-fondus : pas de clic au bouclage
        loop[:f] *= np.linspace(0, 1, f)[:, None]
        loop[-f:] *= np.linspace(1, 0, f)[:, None]
        return loop


# ----------------------------------------------------------------------------- instruments
def pad(notes, dur, bright=12, detune=0.12, attack=1.5, release=2.0, kind='saw', rng=None):
    n = int(dur * SR)
    out = np.zeros((n, 2))
    rng = rng or np.random
    for m in notes:
        f = mtof(m)
        for c, d in ((0, -detune), (1, detune)):
            for k in (-1, 1):
                ff = f * 2 ** ((d * k + rng.uniform(-0.02, 0.02)) / 12)
                vib = 1 + 0.002 * np.sin(2 * np.pi * rng.uniform(0.15, 0.4) * np.arange(n) / SR)
                out[:, c] += osc(ff * vib, n, (bright, kind), rng.uniform(0, 1))
    out *= adsr(n, attack, 0.5, 0.8, release)[:, None] / (len(notes) * 2)
    return out


def bass(m, dur, drive=1.5, bright=6):
    n = int(dur * SR)
    f = mtof(m)
    s = sine(f, n) + 0.5 * osc(f, n, (bright, 'saw'))
    return np.tanh(s * drive) * adsr(n, 0.005, 0.25, 0.55, 0.08)


def bell(m, dur, decay=2.5, detune=0.0):
    n = int(dur * SR)
    f = mtof(m) * 2 ** (detune / 12)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for ratio, amp, dk in ((1, 1, 1), (2.76, 0.5, 1.6), (5.40, 0.25, 2.4), (8.93, 0.12, 3.5), (0.5, 0.3, 0.7)):
        s += np.sin(2 * np.pi * f * ratio * t) * amp * np.exp(-t * dk * 3 / decay)
    return s * np.minimum(t / 0.004, 1) * 0.5


def choir(notes, dur, vowel='o', breath=0.15, rng=None):
    """nappe de voix : harmoniques filtrées par des formants (aaah / oooh)."""
    rng = rng or np.random
    form = {'a': [(800, 120, 1.0), (1150, 140, 0.5), (2900, 300, 0.2)],
            'o': [(450, 90, 1.0), (800, 120, 0.4), (2830, 300, 0.1)],
            'u': [(325, 80, 1.0), (700, 110, 0.3), (2530, 300, 0.05)]}[vowel]
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for m in notes:
        for voice in range(3):
            f0 = mtof(m) * 2 ** (rng.uniform(-0.1, 0.1) / 12) * (1 + 0.004 * np.sin(2 * np.pi * rng.uniform(4.5, 6) * t))
            ph = 2 * np.pi * np.cumsum(f0) / SR
            for k in range(1, 24):
                fk = mtof(m) * k
                g = sum(a * np.exp(-((fk - fc) / bw) ** 2) for fc, bw, a in form)
                if g > 0.01:
                    out += np.sin(k * ph + rng.uniform(0, 6)) * g
    out /= np.abs(out).max() + 1e-9
    out += fft_filter(rng.uniform(-1, 1, n), 300, 3000) * breath
    return out * adsr(n, dur * 0.3, 0.5, 0.85, dur * 0.35)


def kick(dur=0.6, f0=60, punch=110):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 + punch * np.exp(-t * 30)
    return np.tanh(sine(f, n) * np.exp(-t * 7) * 1.8)


def tom(m=40, dur=0.8):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m) * (1 + 0.5 * np.exp(-t * 25))
    noise = np.random.uniform(-1, 1, n) * np.exp(-t * 40) * 0.3
    return np.tanh((sine(f, n) + noise) * np.exp(-t * 5) * 1.5)


def metal(dur=1.5, base=180, rng=None):
    """coup métallique (tuyau, cuve) : partiels inharmoniques."""
    rng = rng or np.random
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for _ in range(7):
        f = base * rng.uniform(1, 9)
        s += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * np.exp(-t * rng.uniform(2, 7)) * rng.uniform(0.2, 1)
    s += rng.uniform(-1, 1, n) * np.exp(-t * 80) * 0.5
    return s / 4


def hat(dur=0.08, rng=None):
    rng = rng or np.random
    n = int(dur * SR)
    t = np.arange(n) / SR
    return fft_filter(rng.uniform(-1, 1, n), 6000) * np.exp(-t * 60) * 0.6


def noise_bed(dur, lo, hi, gust=0.2, rate=0.1, rng=None):
    rng = rng or np.random
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = fft_filter(rng.uniform(-1, 1, n), lo, hi)
    x /= np.abs(x).max() + 1e-9
    return x * (1 - gust + gust * np.sin(2 * np.pi * rate * t + rng.uniform(0, 6)) ** 2)


def heartbeat(dur=0.9):
    n = int(dur * SR)
    t = np.arange(n) / SR
    b = lambda t0: np.sin(2 * np.pi * 50 * np.clip(t - t0, 0, None)) * np.exp(-np.clip(t - t0, 0, None) * 25) * (t >= t0)
    return np.tanh((b(0) + 0.75 * b(0.24)) * 1.6)


def glide(f0, f1, dur, shape=1.0):
    n = int(round(dur * SR))
    k = np.linspace(0, 1, n) ** shape
    f = f0 * (f1 / f0) ** k
    return sine(f, n) * np.sin(np.pi * np.linspace(0, 1, n)) ** 0.7


def ping(dur=3.0, f=1250):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * f * t) * np.exp(-t * 3.5) * np.minimum(t / 0.002, 1)


# ----------------------------------------------------------------------------- morceaux
# accords dans la famille de mi bémol mineur (Eb = 51), voicings graves
EB, CB, BBM, AB, GB, D, F, C = 51, 47, 46, 44, 42, 50, 53, 48


def track_controle(seed=2):
    """SALLE DE CONTROLE : ostinato de basse pulsé, nappes, motif d'alarme, frappes industrielles."""
    bpm, bars = 80, 24
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    prog = [(39, [51, 54, 58]), (35, [47, 51, 54]), (37, [49, 53, 56]), (34, [46, 50, 53])]
    for bar in range(bars):
        root, chord = prog[(bar // 2) % 4]
        t0 = bar * 4 * beat
        if bar % 2 == 0:
            mx.add(pad(chord, 8 * beat + 2, bright=6, rng=rng), t0, gain=0.5, verb=0.5)
        for e in range(8):                               # croches de basse
            accent = 1.0 if e % 4 == 0 else 0.6
            mx.add(bass(root + (12 if e % 4 == 3 else 0), beat * 0.45, 2.2), t0 + e * beat / 2, gain=0.35 * accent,
                   verb=0.1)
        if bar >= 4:
            for b in (0, 2):
                mx.add(kick(0.7, 48), t0 + b * beat, gain=0.7, verb=0.15)
            mx.add(metal(1.8, 120, rng), t0 + 3 * beat, pan=rng.uniform(-0.6, 0.6), gain=0.35, verb=0.6)
        if bar % 4 == 3 and bar >= 8:                    # motif d'alarme à deux tons
            for i, m in enumerate((75, 70, 75, 70)):
                mx.add(bell(m, 1.5, 1.2), t0 + i * beat, pan=0.4, gain=0.18, verb=0.7)
    mx.add(noise_bed(bars * 4 * beat, 40, 300, 0.4, 0.05, rng), 0, gain=0.12, verb=0.2)
    return mx.render(3.0, 4500)


def track_soussol(seed=3):
    """SOUS-SOL TECHNIQUE : drone, coups sur les tuyaux, gouttes, basse lente, gargouillis."""
    dur = 84
    mx = Mix(dur, seed)
    rng = mx.rng
    for c in (36, 43):
        mx.add(pad([c], dur + 4, bright=3, attack=4, release=4, rng=rng), 0, gain=0.45, verb=0.4)
    t = 0.0
    while t < dur:
        mx.add(metal(2.5, rng.uniform(70, 160), rng), t, pan=rng.uniform(-0.9, 0.9), gain=rng.uniform(0.2, 0.45),
               verb=0.8)
        t += rng.uniform(2.0, 6.0)
    for i in range(int(dur / 5.25)):                     # basse lente
        mx.add(bass((36, 36, 39, 34)[i % 4], 4.5, 1.2, 3), i * 5.25, gain=0.35, verb=0.3)
    for _ in range(60):                                  # gouttes
        mx.add(ping(0.6, rng.uniform(1400, 2600)) * 0.3, rng.uniform(0, dur), pan=rng.uniform(-1, 1), verb=0.9)
    for _ in range(14):                                  # gargouillis dans les canalisations
        mx.add(noise_bed(rng.uniform(1.5, 3), 60, 400, 0.8, 3, rng) * 0.4, rng.uniform(0, dur), pan=rng.uniform(-1, 1),
               verb=0.6)
    for i in range(6):                                   # motif de cloche grave, lointain
        mx.add(bell((60, 63, 62, 58)[i % 4], 5, 3), 7 + i * 13, pan=-0.3, gain=0.12, verb=0.9)
    return mx.render(4.0, 4000)


def track_reacteur(seed=4):
    """REACTEUR : rythme de machine lourde, basse distordue phrygienne, jets de vapeur, tension qui monte."""
    bpm, bars = 92, 32
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    riff = [41, 41, 42, 41, 41, 44, 42, 39]              # fa phrygien
    for bar in range(bars):
        t0 = bar * 4 * beat
        for b in range(4):
            mx.add(kick(0.5, 45, 140), t0 + b * beat, gain=0.75, verb=0.1)
        for s in range(16):
            mx.add(hat(0.06, rng), t0 + s * beat / 4, pan=0.3 if s % 2 else -0.3, gain=0.25 if s % 4 == 2 else 0.12,
                   verb=0.1)
        for i, m in enumerate(riff):
            mx.add(bass(m, beat * 0.42, 3.0, 12), t0 + i * beat / 2, gain=0.32, verb=0.15)
        if bar % 4 == 0:
            lift = 0 if bar < 16 else 1
            mx.add(pad([53 + lift, 56 + lift, 60 + lift], 16 * beat, bright=12, attack=4, rng=rng), t0, gain=0.35,
                   verb=0.5)
        if bar % 2 == 1:
            mx.add(noise_bed(1.2, 2000, 9000, 0, 1, rng) * np.linspace(1, 0, int(1.2 * SR)), t0 + 2 * beat,
                   pan=rng.uniform(-0.8, 0.8), gain=0.18, verb=0.4)   # vapeur
        if bar % 8 == 7:
            mx.add(metal(2.5, 90, rng), t0 + 3.5 * beat, gain=0.5, verb=0.7)
    return mx.render(2.5, 5500, 0.14)


def track_labo(seed=5):
    """LABORATOIRE BIOLOGIQUE : cloches de verre dissonantes, cordes aiguës en grappe, battement de coeur."""
    dur = 80
    mx = Mix(dur, seed)
    rng = mx.rng
    mx.add(pad([75, 76, 81], dur + 4, bright=6, detune=0.25, attack=6, release=6, rng=rng), 0, gain=0.22, verb=0.8)
    mx.add(pad([39, 46], dur + 4, bright=3, attack=5, release=5, rng=rng), 0, gain=0.4, verb=0.4)
    for i in range(int(dur / 1.0)):                      # coeur
        if i % 8 < 6:
            mx.add(heartbeat(), i * 1.0, gain=0.4, verb=0.2)
    motif = [75, 81, 74, 80, 78, 72]                     # tritons
    t = 3.0
    i = 0
    while t < dur:
        mx.add(bell(motif[i % len(motif)], 4, 3, detune=rng.uniform(-0.3, 0.3)), t, pan=rng.uniform(-0.8, 0.8),
               gain=0.2, verb=0.85)
        t += rng.choice([1.5, 2.25, 3.0])
        i += 1
    return mx.render(4.5, 5000, 0.11)


def track_infirmerie(seed=6):
    """INFIRMERIE : boîte à musique désaccordée et lente sur un drone, respirations."""
    dur = 78
    mx = Mix(dur, seed)
    rng = mx.rng
    mx.add(pad([39, 46, 51], dur + 4, bright=3, attack=5, release=5, rng=rng), 0, gain=0.38, verb=0.5)
    melody = [75, 78, 77, 75, 73, 70, 72, 73, 75, 70, 66, 70]   # comptine en mi bémol mineur
    step = 0.62
    for rep in range(int(dur / (len(melody) * step + 2))):
        t0 = rep * (len(melody) * step + 2) + 1
        slow = 1 + rep * 0.04                               # la boîte à musique ralentit, se désaccorde
        for i, m in enumerate(melody):
            mx.add(bell(m + 12, 2.2, 1.5, detune=rng.uniform(-0.25, 0.25) * (1 + rep * 0.3)),
                   t0 + i * step * slow, pan=0.2, gain=0.22, verb=0.7)
    for _ in range(10):                                  # respirations
        n = int(2.2 * SR)
        br = fft_filter(rng.uniform(-1, 1, n), 400, 2500) * np.sin(np.pi * np.linspace(0, 1, n)) ** 2
        mx.add(br * 0.25, rng.uniform(0, dur), pan=rng.uniform(-1, 1), verb=0.6)
    return mx.render(4.0, 4500, 0.11)


def track_observatoire(seed=7):
    """OBSERVATOIRE : immenses nappes froides, arpèges lents de cloches, choeur lointain, tonnerre."""
    dur = 96
    mx = Mix(dur, seed)
    rng = mx.rng
    chords = [[51, 58, 63, 66], [47, 54, 61, 63], [49, 56, 61, 65], [46, 53, 58, 61]]
    for i in range(4):
        mx.add(pad(chords[i], 26, bright=6, detune=0.2, attack=6, release=6, rng=rng), i * 24, gain=0.4, verb=0.8)
        mx.add(choir([c + 12 for c in chords[i][:2]], 22, 'u', rng=rng), i * 24 + 2, gain=0.18, verb=0.9)
        for k in range(16):
            m = chords[i][k % 4] + 24
            mx.add(bell(m, 4, 3), i * 24 + k * 1.5, pan=np.sin(k) * 0.8, gain=0.08, verb=0.9)
    for _ in range(4):
        mx.add(noise_bed(4, 30, 200, 0.9, 0.5, rng) * np.exp(-np.linspace(0, 3, int(4 * SR))), rng.uniform(0, dur),
               gain=0.35, verb=0.7)
    return mx.render(5.0, 5000, 0.11)


def track_surface(seed=10):
    """SURFACE : tambours de guerre, nappes cuivrées, vent, ostinato de tension (fuite)."""
    bpm, bars = 100, 32
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    mx.add(noise_bed(bars * 4 * beat, 150, 1200, 0.6, 0.12, rng), 0, gain=0.15, verb=0.3)
    prog = [[38, 45, 50], [34, 41, 46], [36, 43, 48], [33, 40, 45]]
    for bar in range(bars):
        t0 = bar * 4 * beat
        if bar % 2 == 0:
            mx.add(pad(prog[(bar // 2) % 4], 8 * beat + 1, bright=12, attack=0.6, rng=rng), t0, gain=0.38, verb=0.5)
        pattern = [0, 0.75, 1.5, 2, 3, 3.5] if bar >= 8 else [0, 2]
        for b in pattern:
            mx.add(tom(36 if b in (0, 2) else 43), t0 + b * beat, pan=-0.2 if b % 1 else 0.2, gain=0.55, verb=0.35)
        for e in range(8):
            mx.add(bass(prog[(bar // 2) % 4][0], beat * 0.4, 1.8, 6), t0 + e * beat / 2, gain=0.22, verb=0.1)
        if bar >= 16 and bar % 2:
            mx.add(bell(62 + (bar % 4), 2, 1), t0 + 3 * beat, pan=0.5, gain=0.14, verb=0.6)
    return mx.render(2.8, 5000, 0.14)


def track_evasion(seed=11):
    """L'EVASION (vaisseau) : arpège de basse en doubles croches, batterie, nappe épique sombre."""
    bpm, bars = 122, 40
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    prog = [[39, 46, 51, 54], [35, 42, 47, 51], [37, 44, 49, 53], [34, 41, 46, 50]]
    for bar in range(bars):
        t0 = bar * 4 * beat
        ch = prog[(bar // 2) % 4]
        for s in range(16):
            mx.add(bass(ch[s % 4] + (12 if s % 8 >= 4 else 0), beat * 0.22, 1.6, 12), t0 + s * beat / 4,
                   pan=0.3 * np.sin(s), gain=0.2, verb=0.15)
        if bar >= 4:
            for b in range(4):
                mx.add(kick(0.4, 50, 150), t0 + b * beat, gain=0.6, verb=0.1)
            for b in (1, 3):
                sn = noise_bed(0.25, 400, 6000, 0, 1, rng) * np.exp(-np.linspace(0, 6, int(0.25 * SR)))
                mx.add(sn, t0 + b * beat, gain=0.35, verb=0.4)
        if bar % 2 == 0:
            mx.add(pad([c + 12 for c in ch[:3]], 8 * beat + 1, bright=24, attack=0.3, rng=rng), t0, gain=0.3, verb=0.5)
    return mx.render(2.2, 7000, 0.14)


def track_thalassa(seed=20):
    """THALASSA : pings de sonar en écho, chants de baleine, sub-basse qui ondule, eau."""
    dur = 88
    mx = Mix(dur, seed)
    rng = mx.rng
    mx.add(pad([27, 34], dur + 4, bright=3, attack=6, release=6, rng=rng), 0, gain=0.5, verb=0.3)
    mx.add(noise_bed(dur, 80, 900, 0.7, 0.07, rng), 0, gain=0.13, verb=0.4)
    for i in range(int(dur / 6)):                        # sonar
        t0 = 2 + i * 6
        for e, g in ((0, 0.3), (0.45, 0.12), (0.9, 0.05)):
            mx.add(ping(3, 1240), t0 + e, pan=0.5 - e, gain=g, verb=0.8)
    for _ in range(7):                                   # baleines / créatures
        f0 = rng.uniform(90, 160)
        mx.add(glide(f0, f0 * rng.uniform(0.5, 1.8), rng.uniform(3, 5), 1.5) * 0.5, rng.uniform(0, dur),
               pan=rng.uniform(-1, 1), verb=0.9)
    for i in range(4):
        mx.add(pad([51, 54, 58] if i % 2 == 0 else [47, 51, 54], 24, bright=6, attack=8, release=8, rng=rng),
               i * 22, gain=0.25, verb=0.8)
    return mx.render(5.0, 3500, 0.11)


def track_profondeurs(seed=21):
    """LABORATOIRES DES PROFONDEURS : la coque craque, harmoniques de verre, pulsation lente, pression."""
    dur = 84
    mx = Mix(dur, seed)
    rng = mx.rng
    mx.add(pad([31, 32], dur + 4, bright=6, attack=5, release=5, rng=rng), 0, gain=0.4, verb=0.4)
    for i in range(int(dur / 1.6)):
        mx.add(kick(1.2, 34, 30), i * 1.6, gain=0.35, verb=0.3)
    for _ in range(20):
        mx.add(metal(3, rng.uniform(40, 80), rng) * 0.7, rng.uniform(0, dur), pan=rng.uniform(-1, 1), verb=0.9)
    for _ in range(18):
        m = rng.choice([82, 83, 88, 89, 76])
        mx.add(bell(m, 6, 5, detune=rng.uniform(-0.4, 0.4)), rng.uniform(0, dur), pan=rng.uniform(-1, 1),
               gain=0.1, verb=0.9)
    mx.add(choir([39, 40], dur, 'u', 0.05, rng=rng), 0, gain=0.15, verb=0.8)
    return mx.render(4.5, 3800, 0.11)


def track_nid(seed=22):
    """LE NID : coeur organique, choeurs murmurés, grappes de voix graves, crissements d'effroi."""
    dur = 90
    mx = Mix(dur, seed)
    rng = mx.rng
    for i in range(int(dur / 0.82)):
        mx.add(heartbeat(), i * 0.82, gain=0.45, verb=0.25)
    mx.add(choir([27, 28, 34], dur, 'o', 0.3, rng=rng), 0, gain=0.4, verb=0.6)
    mx.add(choir([51, 52, 57], dur, 'u', 0.6, rng=rng), 0, gain=0.15, verb=0.9)
    for _ in range(9):                                   # crissements (cordes qui grincent)
        f0 = rng.uniform(900, 1500)
        n = int(rng.uniform(1.5, 3) * SR)
        scr = np.zeros(n)
        for k in range(6):
            scr += glide(f0 * (1 + k * 0.013), f0 * (1.3 + k * 0.01), n / SR, 2)[:n]
        mx.add(scr * 0.12, rng.uniform(0, dur), pan=rng.uniform(-1, 1), verb=0.8)
    for _ in range(14):                                  # murmures
        n = int(rng.uniform(1.5, 3) * SR)
        t = np.arange(n) / SR
        w = fft_filter(rng.uniform(-1, 1, n), 500, 4000) * np.clip(np.sin(2 * np.pi * rng.uniform(4, 6) * t), 0, 1) ** 2
        mx.add(w * np.sin(np.pi * t / t[-1]) * 0.3, rng.uniform(0, dur), pan=rng.uniform(-1, 1), verb=0.7)
    return mx.render(4.5, 3500, 0.12)


def track_kepler(seed=30):
    """STATION KEPLER : nappe froide de science-fiction, alarme feutrée, cliquetis mécaniques, cloches."""
    bpm, bars = 72, 24
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    for bar in range(0, bars, 4):
        mx.add(pad([51, 58, 62, 65] if (bar // 4) % 2 == 0 else [49, 56, 60, 63], 16 * beat + 2, bright=6,
                   detune=0.18, attack=4, rng=rng), bar * 4 * beat, gain=0.38, verb=0.7)
    for bar in range(bars):
        t0 = bar * 4 * beat
        for s in range(8):
            mx.add(hat(0.03, rng) * 0.6, t0 + s * beat / 2, pan=0.6 if s % 2 else -0.6, gain=0.18, verb=0.3)
        mx.add(bass(39, beat * 1.8, 1.4, 3), t0, gain=0.3, verb=0.2)
        if bar % 4 == 2:
            for i, m in enumerate((70, 66)):             # alarme feutrée
                mx.add(bell(m, 2.5, 2), t0 + i * beat * 2, pan=-0.4, gain=0.15, verb=0.8)
        if bar % 3 == 0:
            mx.add(bell(rng.choice([82, 86, 87]), 5, 4, detune=0.3), t0 + 1.5 * beat, pan=0.6, gain=0.08, verb=0.9)
    return mx.render(3.8, 5500, 0.12)


def track_hades(seed=31):
    """HADES : carillons de glace, vent hurlant, notes graves et espacées, drone gelé."""
    dur = 92
    mx = Mix(dur, seed)
    rng = mx.rng
    mx.add(noise_bed(dur, 300, 3000, 0.8, 0.09, rng), 0, gain=0.18, verb=0.4)
    mx.add(pad([39, 46, 53], dur + 4, bright=3, detune=0.25, attack=8, release=8, rng=rng), 0, gain=0.35, verb=0.6)
    for i in range(int(dur / 7)):                        # notes graves type piano, espacées
        m = (27, 30, 32, 26)[i % 4]
        mx.add(bell(m + 12, 7, 6) * 1.2, i * 7, pan=-0.2, gain=0.3, verb=0.8)
    for _ in range(40):                                  # carillons de glace
        mx.add(bell(rng.choice([87, 90, 94, 97, 99]), 3, 2, detune=rng.uniform(-0.2, 0.2)), rng.uniform(0, dur),
               pan=rng.uniform(-1, 1), gain=0.07, verb=0.9)
    return mx.render(5.0, 6000, 0.11)


def track_vaisseau(seed=32):
    """LE VAISSEAU INCONNU : percussions rituelles (3 contre 4), choeurs désaccordés, basse qui palpite."""
    bpm, bars = 84, 32
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    for bar in range(bars):
        t0 = bar * 4 * beat
        for k in range(4):
            mx.add(tom(31), t0 + k * beat, pan=-0.3, gain=0.5, verb=0.4)
        if bar >= 4:
            for k in range(3):
                mx.add(tom(38, 0.5), t0 + k * beat * 4 / 3, pan=0.4, gain=0.35, verb=0.5)
        for e in range(8):
            mx.add(bass(32 + (1 if e % 4 == 3 else 0), beat * 0.4, 2.5, 6), t0 + e * beat / 2, gain=0.25, verb=0.1)
        if bar % 4 == 0:
            mx.add(choir([44, 45, 51] if (bar // 4) % 2 == 0 else [43, 44, 50], 16 * beat + 2, 'a', 0.2, rng=rng),
                   t0, gain=0.3, verb=0.7)
        if bar >= 16 and bar % 2 == 0:
            mx.add(metal(2.0, 200, rng), t0 + 2.5 * beat, pan=rng.uniform(-0.8, 0.8), gain=0.3, verb=0.7)
    return mx.render(3.5, 4500, 0.13)


def track_desert(seed=60):
    """LES DUNES DE SEL : drone chaud, gamme orientale (seconde augmentée), percussions sourdes, vent."""
    bpm, bars = 76, 28
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    mx.add(noise_bed(bars * 4 * beat, 200, 2500, 0.8, 0.06, rng), 0, gain=0.14, verb=0.3)
    mx.add(pad([39, 46], bars * 4 * beat + 4, bright=3, attack=6, release=6, rng=rng), 0, gain=0.4, verb=0.4)
    scale = [63, 64, 67, 68, 70, 71, 74, 75]                 # mi bémol phrygien dominant (oriental)
    for bar in range(bars):
        t0 = bar * 4 * beat
        for b in (0, 1.5, 2.5):
            mx.add(tom(34, 0.9), t0 + b * beat, pan=-0.2, gain=0.45, verb=0.4)
        if bar >= 4 and bar % 2 == 0:
            for i in range(6):
                m = scale[rng.randint(0, len(scale))]
                mx.add(bell(m, 1.6, 1.1, detune=rng.uniform(-0.15, 0.15)), t0 + i * beat * 0.66, pan=0.4,
                       gain=0.13, verb=0.6)
        if bar % 8 == 7:
            mx.add(choir([51, 58], 6 * beat, 'a', 0.3, rng=rng), t0, gain=0.18, verb=0.8)
    return mx.render(3.5, 5000, 0.12)


def track_neant(seed=70):
    """LE LEVIATHAN : immensité vide, nappes glaciales, pulsations lentes, signaux radio fantômes."""
    dur = 96
    mx = Mix(dur, seed)
    rng = mx.rng
    for i in range(4):
        ch = [[39, 46, 53, 58], [37, 44, 51, 56], [40, 47, 52, 59], [35, 42, 49, 54]][i]
        mx.add(pad(ch, 26, bright=6, detune=0.3, attack=8, release=8, rng=rng), i * 24, gain=0.36, verb=0.9)
    for i in range(int(dur / 2.4)):
        mx.add(kick(1.4, 30, 20), i * 2.4, gain=0.22, verb=0.6)
    for _ in range(16):
        t = rng.uniform(0, dur)
        for k in range(rng.randint(3, 7)):                   # bips radio fantômes
            mx.add(ping(0.25, rng.choice([980, 1170, 1470])) * 0.5, t + k * 0.13, pan=rng.uniform(-1, 1),
                   gain=0.18, verb=0.9)
    mx.add(choir([27, 34], dur, 'u', 0.05, rng=rng), 0, gain=0.12, verb=0.9)
    return mx.render(6.0, 4500, 0.11)


def track_asile(seed=80):
    """L'ASILE KRONOS : piano désaccordé qui hésite, comptine d'enfant lointaine, souffles, coups dans les murs."""
    dur = 84
    mx = Mix(dur, seed)
    rng = mx.rng
    mx.add(pad([39, 40], dur + 4, bright=3, detune=0.4, attack=6, release=6, rng=rng), 0, gain=0.32, verb=0.6)
    lullaby = [70, 70, 75, 73, 70, 68, 66, 68, 70]
    t = 4.0
    while t < dur - 6:                                        # comptine, trop lente, qui se désaccorde
        for i, m in enumerate(lullaby):
            mx.add(bell(m + 12, 2.5, 2, detune=rng.uniform(-0.35, 0.35)), t + i * 0.9 + rng.uniform(0, 0.15),
                   pan=-0.5, gain=0.14, verb=0.85)
        t += len(lullaby) * 0.9 + rng.uniform(6, 12)
    for _ in range(14):                                       # accords de piano isolés, dissonants
        base = rng.choice([39, 40, 42, 45])
        mx.add(bell(base + 12, 6, 5) + bell(base + 18, 6, 5) * 0.6, rng.uniform(0, dur), pan=rng.uniform(-0.6, 0.6),
               gain=0.2, verb=0.8)
    for _ in range(12):                                       # coups dans les murs
        mx.add(tom(30, 0.7), rng.uniform(0, dur), pan=rng.uniform(-1, 1), gain=0.35, verb=0.7)
    return mx.render(5.0, 4000, 0.11)


def track_ruche(seed=90):
    """LA RUCHE : battement organique rapide, bourdonnement d'insectes, choeurs en grappe, tension constante."""
    bpm, bars = 104, 32
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    n = int(bars * 4 * beat * SR)
    t = np.arange(n) / SR
    buzz = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) for f in (220, 223.5, 331, 336)) / 4
    buzz *= 0.5 + 0.5 * np.sin(2 * np.pi * 0.3 * t) ** 2
    mx.add(buzz * 0.25, 0, gain=0.5, verb=0.3)
    for bar in range(bars):
        t0 = bar * 4 * beat
        for b in range(4):
            mx.add(heartbeat(0.7), t0 + b * beat, gain=0.4, verb=0.2)
        for e in range(8):
            mx.add(bass(32 + (6 if e % 8 == 6 else 0), beat * 0.4, 2.8, 6), t0 + e * beat / 2, gain=0.22, verb=0.1)
        if bar % 4 == 0:
            mx.add(choir([44, 45, 50, 51], 16 * beat, 'a', 0.4, rng=rng), t0, gain=0.22, verb=0.7)
    return mx.render(3.0, 4500, 0.13)


def track_devoreur(seed=100):
    """LE DEVOREUR : combat final — choeur massif, percussions de guerre, cuivres sombres, montée sans fin."""
    bpm, bars = 132, 48
    beat = 60 / bpm
    mx = Mix(bars * 4 * beat, seed)
    rng = mx.rng
    prog = [[39, 46, 51], [35, 42, 47], [37, 44, 49], [34, 41, 46]]
    for bar in range(bars):
        t0 = bar * 4 * beat
        ch = prog[(bar // 2) % 4]
        lift = 12 if bar >= 32 else 0
        for b in range(4):
            mx.add(kick(0.5, 44, 160), t0 + b * beat, gain=0.7, verb=0.15)
        for b in (0.5, 1.5, 2.5, 3.25, 3.5, 3.75):
            mx.add(tom(40 if b < 3 else 45, 0.4), t0 + b * beat, pan=-0.3 if b % 1 else 0.3, gain=0.4, verb=0.3)
        for e in range(8):
            mx.add(bass(ch[0] - 12 + (12 if e % 4 == 3 else 0), beat * 0.4, 3.0, 12), t0 + e * beat / 2, gain=0.25,
                   verb=0.1)
        if bar % 2 == 0:
            mx.add(pad([c + lift for c in ch], 8 * beat + 1, bright=24, attack=0.2, rng=rng), t0, gain=0.3, verb=0.5)
            mx.add(choir([c + 12 + lift for c in ch[:2]], 8 * beat, 'a', 0.2, rng=rng), t0, gain=0.25, verb=0.6)
        if bar % 8 == 7:
            mx.add(metal(2.5, 70, rng), t0 + 3 * beat, gain=0.5, verb=0.6)
    return mx.render(2.8, 6000, 0.15)


def track_fin(seed=110):
    """FIN DU JEU : le silence apres la bataille. Nappe grave qui s'eclaircit, melodie de carillon lente et
    nostalgique, choeurs qui montent, timbales lointaines, puis lumiere : la derniere progression passe en
    majeur et tout s'eteint sur un accord tenu (de la tragedie vers l'espoir)."""
    bpm = 58
    beat = 60 / bpm
    prog = [([38, 45, 50], 'dark'), ([34, 41, 46], 'dark'), ([36, 43, 48], 'dark'), ([33, 40, 45], 'dark'),
            ([38, 45, 50], 'mid'), ([34, 41, 46], 'mid'), ([31, 38, 43], 'mid'), ([33, 40, 45], 'mid'),
            ([34, 41, 46], 'light'), ([36, 43, 48], 'light'), ([38, 45, 50], 'light'), ([41, 48, 53], 'light'),
            ([34, 41, 46], 'light'), ([36, 43, 48], 'light'), ([29, 36, 41], 'end'), ([29, 36, 41], 'end')]
    bar_len = 4 * beat
    dur = len(prog) * bar_len + 8
    mx = Mix(dur, seed)
    rng = mx.rng
    melody = {                                            # phrases de carillon (re mineur -> fa majeur)
        'dark': [62, 65, 64, 62],
        'mid': [69, 67, 65, 64, 65, 62],
        'light': [69, 72, 70, 69, 67, 69, 65],
        'end': [72, 69],
    }
    for i, (ch, part) in enumerate(prog):
        t0 = i * bar_len
        bright = {'dark': 3, 'mid': 6, 'light': 12, 'end': 12}[part]
        mx.add(pad(ch + [ch[0] + 12], bar_len + 3, bright=bright, detune=0.2, attack=2.5, release=4, rng=rng),
               t0, gain=0.34, verb=0.8)
        mx.add(bass(ch[0] - 12, bar_len * 0.9, 1.5, 3), t0, gain=0.22, verb=0.4)
        notes = melody[part]
        step = bar_len / len(notes)
        for k, m in enumerate(notes):
            mx.add(bell(m + (12 if part == 'end' else 0), 4.0, 3.0, detune=rng.uniform(-0.04, 0.04)),
                   t0 + k * step + rng.uniform(0, 0.03), pan=-0.25 + 0.5 * (k % 2), gain=0.16, verb=0.85)
        if part in ('mid', 'light', 'end'):
            mx.add(choir([c + 12 for c in ch[:2]], bar_len + 1, 'a' if part != 'mid' else 'u',
                         0.25 if part == 'mid' else 0.45, rng=rng), t0, gain=0.2, verb=0.9)
        if part == 'light' and i % 2 == 0:
            mx.add(tom(30, 1.4), t0, gain=0.35, verb=0.8)
            mx.add(tom(30, 1.4), t0 + 2.5 * beat, gain=0.25, verb=0.8)
    end = len(prog) * bar_len
    mx.add(pad([41, 48, 53, 57, 60], 9, bright=12, attack=1, release=7, rng=rng), end - 2, gain=0.36, verb=0.95)
    mx.add(bell(77, 7, 6), end - 1.5, gain=0.15, verb=0.95)
    return mx.render(5.0, 5500, 0.12)


TRACKS = {
    'controle': track_controle, 'soussol': track_soussol, 'reacteur': track_reacteur, 'labo': track_labo,
    'infirmerie': track_infirmerie, 'observatoire': track_observatoire, 'surface': track_surface,
    'evasion': track_evasion, 'thalassa': track_thalassa, 'profondeurs': track_profondeurs, 'nid': track_nid,
    'kepler': track_kepler, 'hades': track_hades, 'vaisseau': track_vaisseau,
    'desert': track_desert, 'neant': track_neant, 'asile': track_asile, 'ruche': track_ruche,
    'devoreur': track_devoreur, 'fin': track_fin,
}


def save(name, stereo):
    os.makedirs(OUT, exist_ok=True)
    wav = os.path.join(OUT, name + '.wav')
    data = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    w = wave.open(wav, 'wb')
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(data.tobytes())
    w.close()
    ogg = os.path.join(OUT, name + '.ogg')
    try:
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', wav, '-c:a', 'libvorbis', '-q:a', '4', ogg],
                       check=True)
        os.remove(wav)
        return ogg
    except (OSError, subprocess.CalledProcessError):
        return wav                                       # sans ffmpeg : on garde le .wav


if __name__ == '__main__':
    names = sys.argv[1:] or list(TRACKS)
    for name in names:
        out = TRACKS[name]()
        path = save(name, out)
        print(f"{name:13s} {len(out) / SR:5.1f} s  ->  {os.path.relpath(path, ROOT)}")
