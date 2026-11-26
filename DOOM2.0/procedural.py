"""Génération procédurale des nouveaux éléments graphiques et sonores.

Tout est créé au lancement du jeu : aucun nouveau fichier image/son n'est nécessaire.
"""
import math
import random
import numpy as np
import pygame as pg
from settings import *

T = TEXTURE_SIZE


# ---------------------------------------------------------------------------
# OUTILS
# ---------------------------------------------------------------------------
def darken(surf, factor):
    s = surf.copy()
    v = int(255 * factor)
    s.fill((v, v, v), special_flags=pg.BLEND_RGB_MULT)
    return s


def vertical_gradient(w, h, top, bottom, alpha=False):
    flags = pg.SRCALPHA if alpha else 0
    surf = pg.Surface((w, h), flags)
    for y in range(h):
        t = y / max(1, h - 1)
        c = [int(top[i] + (bottom[i] - top[i]) * t) for i in range(len(top))]
        pg.draw.line(surf, c, (0, y), (w, y))
    return surf


def radial_alpha(w, h, color, inner=0.45, power=2.0, strength=255):
    """Surface transparente au centre et colorée sur les bords (vignette)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w / 2) / (w / 2)
    ny = (yy - h / 2) / (h / 2)
    r = np.sqrt(nx * nx * 0.85 + ny * ny)
    a = np.clip((r - inner) / (1.25 - inner), 0, 1) ** power * strength
    surf = pg.Surface((w, h), pg.SRCALPHA)
    surf.fill(color)
    alpha = pg.surfarray.pixels_alpha(surf)
    alpha[:, :] = a.T.astype(np.uint8)
    del alpha
    return surf


def glow(radius, color):
    """Halo lumineux (à blitter en BLEND_ADD)."""
    size = radius * 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.sqrt((xx - radius) ** 2 + (yy - radius) ** 2) / radius
    k = np.clip(1 - d, 0, 1) ** 2
    rgb = np.zeros((size, size, 3), np.float32)
    for i in range(3):
        rgb[:, :, i] = k * color[i]
    surf = pg.surfarray.make_surface(rgb.transpose(1, 0, 2).astype(np.uint8))
    return surf


# ---------------------------------------------------------------------------
# TEXTURES DE MUR
# ---------------------------------------------------------------------------
def _hazard_band(surf, rect, stripe=18):
    x, y, w, h = rect
    band = pg.Surface((w, h))
    band.fill((25, 25, 25))
    for i in range(-h, w + h, stripe * 2):
        pg.draw.polygon(band, (210, 170, 20), [(i, h), (i + stripe, h), (i + stripe + h, 0), (i + h, 0)])
    surf.blit(band, (x, y))
    pg.draw.rect(surf, (10, 10, 10), rect, 2)


def _bevel_rect(surf, rect, base, light=40, dark=40, width=4):
    pg.draw.rect(surf, base, rect)
    x, y, w, h = rect
    lc = tuple(min(255, c + light) for c in base)
    dc = tuple(max(0, c - dark) for c in base)
    pg.draw.line(surf, lc, (x, y), (x + w, y), width)
    pg.draw.line(surf, lc, (x, y), (x, y + h), width)
    pg.draw.line(surf, dc, (x, y + h), (x + w, y + h), width)
    pg.draw.line(surf, dc, (x + w, y), (x + w, y + h), width)


def make_lever(base, on):
    """Sectionneur haute tension : armoire d'acier rivetée, grosse poignée en T à deux bras, contacts de
    cuivre, voltmètre à aiguille, voyants, gaines de câbles. ON : poignée levée, contacts fermés (arc bleu)."""
    rng = random.Random(7)
    surf = darken(pg.transform.scale(base, (T, T)), 0.5)
    k = T / 256
    def R(x, y, w, h):
        return pg.Rect(int(x * k), int(y * k), int(w * k), int(h * k))
    def P(x, y):
        return int(x * k), int(y * k)
    # gaines de câbles qui montent vers le plafond
    for x in (88, 108, 150):
        pg.draw.rect(surf, (24, 24, 26), R(x, 0, 12, 40))
        pg.draw.rect(surf, (58, 58, 62), R(x + 2, 0, 3, 40))
        for y in range(4, 40, 9):
            pg.draw.rect(surf, (40, 40, 44), R(x - 1, y, 14, 3))
    # armoire
    pg.draw.rect(surf, (10, 10, 12), R(56, 40, 150, 196))
    _bevel_rect(surf, R(52, 36, 150, 196), (70, 74, 78), light=38, dark=40, width=max(3, int(5 * k)))
    inner = R(62, 46, 130, 176)
    for y in range(inner.top, inner.bottom):                         # tôle brossée, un peu rouillée
        v = 62 + int(8 * math.sin(y * 0.9)) + rng.randint(-3, 3)
        pg.draw.line(surf, (v, v + 2, v + 5), (inner.left, y), (inner.right - 1, y))
    for _ in range(14):
        x, y = rng.randint(inner.left, inner.right - 10), rng.randint(inner.top, inner.bottom - 8)
        pg.draw.ellipse(surf, (92, 50, 26), (x, y, rng.randint(4, 12), rng.randint(3, 9)))
    for p in ((58, 42), (196, 42), (58, 226), (196, 226), (58, 134), (196, 134)):   # rivets
        pg.draw.circle(surf, (30, 30, 32), P(p[0] + 1, p[1] + 1), max(2, int(4 * k)))
        pg.draw.circle(surf, (128, 130, 136), P(*p), max(2, int(4 * k)))
    # plaque "HAUTE TENSION"
    _hazard_band(surf, R(66, 50, 122, 14), stripe=max(6, int(12 * k)))
    tri = [P(127, 70), P(115, 92), P(139, 92)]
    pg.draw.polygon(surf, (230, 190, 30), tri)
    pg.draw.polygon(surf, (20, 20, 20), tri, 2)
    pg.draw.lines(surf, (20, 20, 20), False, [P(129, 75), P(124, 83), P(130, 83), P(125, 90)], 2)
    # voltmètre
    c, r = P(92, 86), int(16 * k)
    pg.draw.circle(surf, (18, 18, 20), c, r + 3)
    pg.draw.circle(surf, (220, 214, 190), c, r)
    for i in range(7):
        a = math.radians(210 - i * 40)
        pg.draw.line(surf, (40, 40, 40), (c[0] + math.cos(a) * r * 0.7, c[1] - math.sin(a) * r * 0.7),
                     (c[0] + math.cos(a) * r * 0.95, c[1] - math.sin(a) * r * 0.95), 1)
    pg.draw.arc(surf, (200, 30, 30), (c[0] - r * 0.85, c[1] - r * 0.85, r * 1.7, r * 1.7), math.radians(-30), math.radians(20), 2)
    a = math.radians(-10 if on else 200)
    pg.draw.line(surf, (190, 20, 20), c, (c[0] + math.cos(a) * r * 0.85, c[1] - math.sin(a) * r * 0.85), 2)
    pg.draw.circle(surf, (30, 30, 30), c, 2)
    # voyants : rouge / ambre / vert
    for i, (col_on, lit) in enumerate((((255, 40, 30), not on), ((255, 170, 30), True), ((40, 255, 90), on))):
        cc = P(150 + i * 14, 86)
        pg.draw.circle(surf, (15, 15, 15), cc, max(3, int(7 * k)))
        col = col_on if lit else tuple(v // 5 for v in col_on)
        pg.draw.circle(surf, col, cc, max(2, int(5 * k)))
        if lit:
            pg.draw.circle(surf, (255, 255, 255), (cc[0] - 1, cc[1] - 1), max(1, int(2 * k)))
    # contacts de cuivre (mâchoires en haut) et rail du sectionneur
    for x in (98, 146):
        pg.draw.rect(surf, (22, 22, 24), R(x - 8, 104, 20, 22))
        pg.draw.rect(surf, (184, 110, 50), R(x - 5, 106, 6, 18))
        pg.draw.rect(surf, (184, 110, 50), R(x + 5, 106, 6, 18))
        pg.draw.rect(surf, (240, 170, 100), R(x - 4, 107, 2, 16))
    pg.draw.rect(surf, (16, 16, 18), R(84, 176, 82, 16))                  # palier du pivot
    pg.draw.rect(surf, (90, 92, 98), R(84, 176, 82, 4))
    # poignée en T : deux bras + barre de préhension jaune et noire
    pivots = (P(100, 184), P(150, 184))
    tips = (P(100, 122), P(150, 122)) if on else (P(100, 224), P(150, 224))
    for pv, tp in zip(pivots, tips):
        pg.draw.line(surf, (20, 20, 20), (pv[0] + 3, pv[1] + 3), (tp[0] + 3, tp[1] + 3), max(5, int(10 * k)))
        pg.draw.line(surf, (176, 120, 70), pv, tp, max(4, int(8 * k)))            # lame de cuivre
        pg.draw.line(surf, (236, 186, 130), (pv[0] - 2, pv[1]), (tp[0] - 2, tp[1]), max(1, int(2 * k)))
        pg.draw.circle(surf, (70, 72, 78), pv, max(4, int(8 * k)))
        pg.draw.circle(surf, (150, 152, 160), pv, max(2, int(4 * k)))
    gy = tips[0][1] + (int(-10 * k) if on else int(6 * k))
    bar = pg.Rect(tips[0][0] - int(10 * k), gy - int(7 * k), tips[1][0] - tips[0][0] + int(20 * k), int(14 * k))
    pg.draw.rect(surf, (10, 10, 10), bar.move(3, 3), border_radius=5)
    pg.draw.rect(surf, (240, 200, 30), bar, border_radius=5)
    for i in range(0, bar.w, max(6, int(12 * k))):
        pg.draw.polygon(surf, (25, 25, 25), [(bar.x + i, bar.bottom - 1), (bar.x + i + int(6 * k), bar.y),
                                              (bar.x + i + int(12 * k), bar.y), (bar.x + i + int(6 * k), bar.bottom - 1)])
    pg.draw.rect(surf, (255, 240, 160), (bar.x + 3, bar.y + 2, bar.w - 6, 2))
    if on:                                                              # arc électrique bleu aux contacts
        glow = pg.Surface((T, T), pg.SRCALPHA)
        for x in (98, 146):
            pg.draw.circle(glow, (80, 170, 255, 70), P(x + 2, 112), int(16 * k))
            pg.draw.circle(glow, (190, 230, 255, 140), P(x + 2, 112), int(6 * k))
        surf.blit(glow, (0, 0))
    # étiquette
    pg.draw.rect(surf, (200, 196, 180), R(98, 200 if on else 150, 50, 12))
    pg.draw.rect(surf, (30, 30, 30), R(98, 200 if on else 150, 50, 12), 1)
    for i in range(5):
        pg.draw.line(surf, (60, 60, 60), P(102 + i * 9, 206 if on else 156), P(108 + i * 9, 206 if on else 156), 1)
    return surf.convert()


def make_mirror(base):
    """Miroir mural à mi-hauteur : cadre métallique + vitre sombre avec reflets.

    Le reflet du joueur est dessiné par-dessus la vitre par le raycaster.
    """
    from map import MIRROR_Z, MIRROR_U
    surf = darken(pg.transform.scale(base, (T, T)), 0.8)
    gx0, gx1 = int(MIRROR_U[0] * T), int(MIRROR_U[1] * T)
    gy0, gy1 = int((1 - MIRROR_Z[1]) * T), int((1 - MIRROR_Z[0]) * T)
    f = 9
    # ombre portée + cadre biseauté
    pg.draw.rect(surf, (12, 12, 14), (gx0 - f + 4, gy0 - f + 5, gx1 - gx0 + 2 * f, gy1 - gy0 + 2 * f))
    _bevel_rect(surf, (gx0 - f, gy0 - f, gx1 - gx0 + 2 * f, gy1 - gy0 + 2 * f), (92, 94, 100), light=55, dark=45, width=3)
    # vitre : dégradé froid
    glass = vertical_gradient(gx1 - gx0, gy1 - gy0, (58, 70, 82), (22, 26, 34))
    # reflets diagonaux
    hl = pg.Surface(glass.get_size(), pg.SRCALPHA)
    w, h = glass.get_size()
    for off, width, a in ((0.18, 14, 34), (0.30, 5, 46), (0.70, 9, 22)):
        x = int(off * w)
        pg.draw.polygon(hl, (220, 235, 255, a), [(x, 0), (x + width, 0), (x + width - h // 2, h), (x - h // 2, h)])
    glass.blit(hl, (0, 0))
    surf.blit(glass, (gx0, gy0))
    pg.draw.rect(surf, (150, 155, 165), (gx0, gy0, gx1 - gx0, gy1 - gy0), 1)
    # vis du cadre
    for p in ((gx0 - 4, gy0 - 4), (gx1 + 3, gy0 - 4), (gx0 - 4, gy1 + 3), (gx1 + 3, gy1 + 3)):
        pg.draw.circle(surf, (60, 60, 64), p, 3)
    return surf.convert()


def make_gate():
    """Herse métallique : barreaux + bandes de danger."""
    surf = vertical_gradient(T, T, (8, 8, 12), (22, 18, 18))
    # cadre
    pg.draw.rect(surf, (60, 62, 70), (0, 0, T, T), 14)
    pg.draw.rect(surf, (30, 30, 34), (0, 0, T, T), 3)
    # barreaux cylindriques
    for i in range(7):
        x = 26 + i * 34
        for k in range(14):
            v = int(70 + 110 * math.sin(k / 13 * math.pi))
            pg.draw.line(surf, (v, v, v + 8), (x + k - 7, 14), (x + k - 7, T - 14))
    for y in (70, 170):
        _bevel_rect(surf, (10, y, T - 20, 16), (85, 85, 92), width=3)
    _hazard_band(surf, (14, T - 44, T - 28, 30), stripe=20)
    pg.draw.circle(surf, (200, 20, 20), (T // 2, 30), 9)
    return surf.convert()


def make_stairs(base, down):
    """Cage d'escalier : encadrement métallique, marches et panneau lumineux."""
    surf = darken(pg.transform.scale(base, (T, T)), 0.6)
    ox, oy, ow, oh = 40, 58, 176, 198
    pg.draw.rect(surf, (5, 5, 8), (ox, oy, ow, oh))
    steps = 9
    for i in range(steps):
        t = i / (steps - 1)
        if down:
            # les marches descendent dans l'obscurité
            y = oy + oh - 18 - i * 15
            shade = int(150 * (1 - t) ** 1.6) + 8
            inset = int(t * 30)
        else:
            # les marches montent vers la lumière
            y = oy + oh - 18 - i * 20
            shade = int(40 + 130 * t)
            inset = int(t * 34)
        if y < oy:
            break
        pg.draw.rect(surf, (shade, shade, shade + 6), (ox + inset, y, ow - 2 * inset, 10))
        pg.draw.line(surf, (min(255, shade + 50),) * 3, (ox + inset, y), (ox + ow - inset, y), 2)
    if not down:
        glow_s = glow(70, (90, 110, 80))
        surf.blit(glow_s, (T // 2 - 70, oy - 40), special_flags=pg.BLEND_ADD)
    _bevel_rect(surf, (ox - 14, oy - 8, 14, oh + 8), (70, 72, 80), width=3)
    _bevel_rect(surf, (ox + ow, oy - 8, 14, oh + 8), (70, 72, 80), width=3)
    # panneau
    _bevel_rect(surf, (60, 8, 136, 42), (25, 25, 28), width=3)
    col = (255, 150, 30) if down else (60, 230, 90)
    if down:
        pts = [(84, 18), (108, 18), (96, 40)]
    else:
        pts = [(84, 40), (108, 40), (96, 18)]
    pg.draw.polygon(surf, col, pts)
    font = pg.font.SysFont('Arial', 22, bold=True)
    txt = font.render('DOWN' if down else 'UP', True, col)
    surf.blit(txt, (118, 16))
    return surf.convert()


# ---------------------------------------------------------------------------
# SPRITES
# ---------------------------------------------------------------------------
def _fire_palette():
    keys = [(0, (0, 0, 0)), (6, (90, 10, 5)), (12, (200, 40, 5)), (20, (240, 110, 10)),
            (28, (255, 200, 40)), (36, (255, 255, 210))]
    pal = []
    for i in range(37):
        for k in range(len(keys) - 1):
            a, ca = keys[k]
            b, cb = keys[k + 1]
            if a <= i <= b:
                t = (i - a) / (b - a)
                pal.append([int(ca[j] + (cb[j] - ca[j]) * t) for j in range(3)])
                break
    return np.array(pal, np.uint8)


def make_fire_frames(n=10, w=56, h=88, upscale=2, seed=None):
    """Feu animé façon 'Doom fire' (simulation par propagation), adouci par un masque."""
    rng = np.random.default_rng(seed)
    fire = np.zeros((h, w), np.int32)
    xs = np.arange(w)
    pal = _fire_palette()
    # silhouette : base arrondie, côtés et pied qui s'estompent
    nx = (xs - w / 2) / (w / 2)
    side_mask = np.clip(1.0 - np.abs(nx) ** 2.2, 0, 1)
    ys = np.arange(h)
    foot = np.clip((h - 1 - ys) / 6.0, 0, 1) * 0.6 + 0.4
    mask = (side_mask[None, :] * foot[:, None])
    frames = []
    phase = rng.uniform(0, 6.28, 3)

    def step(t):
        # plusieurs "langues" de flamme qui ondulent
        tongues = (0.8 + 0.15 * np.sin(xs * 0.35 + phase[0] + t * 0.9)
                   + 0.1 * np.sin(xs * 0.17 + phase[1] - t * 0.6))
        profile = np.clip(1.25 - np.abs(nx) ** 1.4, 0, 1) * np.clip(tongues, 0.5, 1.0)
        fire[h - 1, :] = (36 * profile * rng.uniform(0.8, 1.0, w)).astype(np.int32)
        for y in range(1, h):
            src = fire[y]
            dst = np.clip(xs + rng.integers(-1, 2, w), 0, w - 1)   # dérive symétrique
            val = np.maximum(src - (rng.random(w) < 0.42), 0)
            row = fire[y - 1]
            row[dst] = val
            fire[y - 1] = row

    t = 0
    for _ in range(h * 2):
        step(t)
        t += 1
    for _ in range(n):
        for _ in range(2):
            step(t)
            t += 1
        rgb = pal[np.clip(fire, 0, 36)]
        surf = pg.surfarray.make_surface(rgb.transpose(1, 0, 2)).convert_alpha()
        alpha = pg.surfarray.pixels_alpha(surf)
        alpha[:, :] = (np.clip(fire * 12, 0, 255) * mask).T.astype(np.uint8)
        del alpha
        frames.append(pg.transform.smoothscale(surf, (w * upscale, h * upscale)))
    return frames


def make_medkit():
    w, h = 120, 92
    surf = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.rect(surf, (0, 0, 0, 90), (6, 10, w - 6, h - 10), border_radius=10)
    pg.draw.rect(surf, (225, 225, 220), (0, 4, w - 8, h - 12), border_radius=10)
    pg.draw.rect(surf, (170, 170, 165), (0, h - 26, w - 8, 18), border_bottom_left_radius=10,
                 border_bottom_right_radius=10)
    pg.draw.rect(surf, (90, 90, 90), (36, 0, 40, 10), border_radius=4)
    cx, cy = (w - 8) // 2, (h - 12) // 2 + 2
    pg.draw.rect(surf, (200, 20, 25), (cx - 9, cy - 26, 18, 52))
    pg.draw.rect(surf, (200, 20, 25), (cx - 26, cy - 9, 52, 18))
    pg.draw.rect(surf, (255, 255, 255), (0, 4, w - 8, h - 12), 3, border_radius=10)
    return surf


# ---------------------------------------------------------------------------
# SONS
# ---------------------------------------------------------------------------
def _to_sound(mono):
    init = pg.mixer.get_init()
    if not init:
        return None
    freq, size, channels = init
    data = np.clip(mono, -1, 1)
    data = (data * 32767).astype(np.int16)
    if channels == 2:
        data = np.column_stack([data, data])
    return pg.sndarray.make_sound(np.ascontiguousarray(data))


def _freq():
    init = pg.mixer.get_init()
    return init[0] if init else 44100


def sound_clunk():
    sr = _freq()
    t = np.linspace(0, 0.35, int(sr * 0.35), False)
    thump = np.sin(2 * np.pi * 70 * t) * np.exp(-t * 18)
    click = np.random.uniform(-1, 1, t.size) * np.exp(-t * 90)
    ring = np.sin(2 * np.pi * 820 * t) * np.exp(-t * 25) * 0.25
    return _to_sound((thump * 0.9 + click * 0.5 + ring) * 0.8)


def sound_hiss():
    sr = _freq()
    dur = 1.4
    t = np.linspace(0, dur, int(sr * dur), False)
    noise = np.random.uniform(-1, 1, t.size)
    # passe-haut grossier => sifflement de vapeur
    noise = noise - np.convolve(noise, np.ones(8) / 8, mode='same')
    env = np.minimum(t * 12, 1) * np.exp(-t * 2.2)
    return _to_sound(noise * env * 0.9)


def sound_drone():
    """Boucle d'ambiance grave (ronronnement de la base)."""
    sr = _freq()
    dur = 8.0
    t = np.linspace(0, dur, int(sr * dur), False)
    hum = (np.sin(2 * np.pi * 50 * t) * 0.35 + np.sin(2 * np.pi * 50.5 * t) * 0.3 +
           np.sin(2 * np.pi * 101 * t) * 0.12)
    brown = np.cumsum(np.random.uniform(-1, 1, t.size))
    brown -= np.convolve(brown, np.ones(2000) / 2000, mode='same')
    brown /= (np.abs(brown).max() + 1e-6)
    swell = 0.75 + 0.25 * np.sin(2 * np.pi * t / dur)
    mono = (hum + brown * 0.35) * swell * 0.5
    fade = int(sr * 0.05)
    mono[:fade] *= np.linspace(0, 1, fade)
    mono[-fade:] *= np.linspace(1, 0, fade)
    return _to_sound(mono)


def sound_crackle():
    """Boucle de crépitement de feu."""
    sr = _freq()
    dur = 3.0
    n = int(sr * dur)
    mono = np.random.uniform(-1, 1, n) * 0.08
    mono = np.convolve(mono, np.ones(30) / 30, mode='same') * 4  # grondement
    for _ in range(140):
        p = random.randrange(0, n - 800)
        L = random.randint(80, 600)
        mono[p:p + L] += np.random.uniform(-1, 1, L) * np.exp(-np.linspace(0, 8, L)) * random.uniform(0.2, 0.9)
    return _to_sound(mono * 0.7)


def sound_heartbeat():
    sr = _freq()
    dur = 0.9
    t = np.linspace(0, dur, int(sr * dur), False)

    def beat(t0):
        tt = np.clip(t - t0, 0, None)
        return np.sin(2 * np.pi * 55 * tt) * np.exp(-tt * 30) * (t >= t0)
    return _to_sound((beat(0.0) + beat(0.22) * 0.7) * 0.9)


# ---------------------------------------------------------------------------
# DÉCORS / GORE
# ---------------------------------------------------------------------------
def make_barrel():
    """Baril toxique explosif."""
    w, h = 96, 132
    surf = pg.Surface((w, h), pg.SRCALPHA)
    body = pg.Rect(8, 14, w - 16, h - 20)
    # cylindre : bandes verticales ombrées
    for x in range(body.left, body.right):
        t = (x - body.left) / body.width
        k = 0.35 + 0.65 * math.sin(t * math.pi) ** 0.8
        col = (int(60 * k), int(120 * k), int(55 * k))
        pg.draw.line(surf, col, (x, body.top), (x, body.bottom))
    for y in (body.top + 10, body.centery, body.bottom - 12):
        for x in range(body.left, body.right):
            t = (x - body.left) / body.width
            k = 0.4 + 0.6 * math.sin(t * math.pi)
            surf.set_at((x, y), (int(150 * k), int(150 * k), int(140 * k)))
            surf.set_at((x, y + 1), (int(90 * k), int(90 * k), int(85 * k)))
    # couvercle + liquide toxique qui déborde
    pg.draw.ellipse(surf, (40, 60, 38), (body.left, 4, body.width, 22))
    pg.draw.ellipse(surf, (120, 255, 90), (body.left + 8, 8, body.width - 16, 13))
    pg.draw.ellipse(surf, (220, 255, 180), (body.left + 22, 10, body.width - 44, 6))
    for x, L in ((24, 30), (52, 46), (66, 22)):
        pg.draw.line(surf, (110, 240, 80), (x, 18), (x, 18 + L), 4)
        pg.draw.circle(surf, (110, 240, 80), (x, 18 + L), 3)
    # symbole de danger
    cx, cy = w // 2, body.centery + 14
    pg.draw.polygon(surf, (230, 200, 20), [(cx, cy - 18), (cx - 18, cy + 13), (cx + 18, cy + 13)])
    pg.draw.polygon(surf, (20, 20, 20), [(cx, cy - 18), (cx - 18, cy + 13), (cx + 18, cy + 13)], 2)
    pg.draw.line(surf, (20, 20, 20), (cx, cy - 7), (cx, cy + 3), 3)
    pg.draw.circle(surf, (20, 20, 20), (cx, cy + 8), 2)
    pg.draw.ellipse(surf, (0, 0, 0, 90), (4, h - 12, w - 8, 12))
    return surf


def make_blood_pool(seed=None, w=220, h=60, color=(110, 0, 0)):
    """Flaque de sang irrégulière (vue de biais)."""
    rng = random.Random(seed)
    surf = pg.Surface((w, h), pg.SRCALPHA)
    cx, cy = w // 2, h // 2
    for _ in range(14):
        rw = rng.randint(w // 5, w // 2)
        rh = int(rw * rng.uniform(0.18, 0.32))
        x = cx + rng.randint(-w // 4, w // 4) - rw // 2
        y = cy + rng.randint(-h // 6, h // 6) - rh // 2
        c = tuple(max(0, min(255, int(v * rng.uniform(0.7, 1.15)))) for v in color)
        pg.draw.ellipse(surf, c + (235,), (x, y, rw, rh))
    for _ in range(26):  # éclaboussures
        r = rng.randint(2, 6)
        x = rng.randint(r, w - r)
        y = rng.randint(h // 4, h - h // 4)
        pg.draw.ellipse(surf, color + (220,), (x, y, r * 2, r))
    # reflet
    pg.draw.ellipse(surf, (190, 60, 60, 90), (cx - w // 6, cy - 6, w // 4, 5))
    return surf


def make_bones(seed=None):
    rng = random.Random(seed)
    w, h = 140, 80
    surf = pg.Surface((w, h), pg.SRCALPHA)
    bone = (205, 195, 170)
    dark = (120, 110, 90)
    for _ in range(5):
        x1, y1 = rng.randint(10, w - 10), rng.randint(40, h - 8)
        a = rng.uniform(0, math.pi)
        L = rng.randint(22, 44)
        x2, y2 = x1 + math.cos(a) * L, y1 + math.sin(a) * L * 0.3
        pg.draw.line(surf, dark, (x1, y1 + 2), (x2, y2 + 2), 6)
        pg.draw.line(surf, bone, (x1, y1), (x2, y2), 5)
        for p in ((x1, y1), (x2, y2)):
            pg.draw.circle(surf, bone, (int(p[0]), int(p[1])), 5)
    # crâne
    sx, sy = rng.randint(40, w - 40), 34
    pg.draw.ellipse(surf, dark, (sx - 21, sy - 18, 44, 40))
    pg.draw.ellipse(surf, bone, (sx - 22, sy - 20, 44, 38))
    pg.draw.rect(surf, bone, (sx - 12, sy + 8, 24, 14), border_radius=4)
    pg.draw.ellipse(surf, (20, 10, 10), (sx - 15, sy - 6, 12, 13))
    pg.draw.ellipse(surf, (20, 10, 10), (sx + 3, sy - 6, 12, 13))
    pg.draw.polygon(surf, (30, 20, 20), [(sx, sy + 5), (sx - 4, sy + 12), (sx + 4, sy + 12)])
    for i in range(4):
        pg.draw.line(surf, (60, 50, 40), (sx - 9 + i * 6, sy + 15), (sx - 9 + i * 6, sy + 21), 2)
    return surf


def make_armor():
    w, h = 110, 96
    surf = pg.Surface((w, h), pg.SRCALPHA)
    pts = [(20, 6), (40, 14), (70, 14), (90, 6), (104, 30), (90, 40), (88, 90), (22, 90), (20, 40), (6, 30)]
    pg.draw.polygon(surf, (30, 90, 40), pts)
    pg.draw.polygon(surf, (90, 200, 110), pts, 4)
    pg.draw.line(surf, (70, 170, 90), (55, 18), (55, 86), 3)
    for y in (40, 58, 74):
        pg.draw.line(surf, (60, 140, 75), (28, y), (82, y), 3)
    pg.draw.circle(surf, (230, 230, 230), (55, 30), 7)
    return surf


def make_explosion_frames(n=12, size=160, seed=3):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = size / 2
    d = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / c
    noise_small = rng.random((10, 10)).astype(np.float32)
    noise = pg.transform.smoothscale(
        pg.surfarray.make_surface((np.stack([noise_small] * 3, -1) * 255).astype(np.uint8)), (size, size))
    noise = pg.surfarray.array3d(noise)[:, :, 0].T.astype(np.float32) / 255
    frames = []
    for i in range(n):
        t = i / (n - 1)
        radius = 0.35 + 0.65 * t ** 0.5
        edge = d / radius + (noise - 0.5) * 0.45
        heat = np.clip(1 - edge, 0, 1) * (1 - t) ** 0.8
        smoke = np.clip(1 - edge, 0, 1) * t
        r = np.clip(heat * 700 + smoke * 70, 0, 255)
        g = np.clip(heat * 380 - 40 + smoke * 60, 0, 255)
        b = np.clip(heat * 160 - 80 + smoke * 55, 0, 255)
        a = np.clip((heat * 3 + smoke * 1.4) * 255, 0, 255) * (1 - t ** 3)
        rgb = np.stack([r, g, b], -1).astype(np.uint8)
        surf = pg.surfarray.make_surface(rgb.transpose(1, 0, 2)).convert_alpha()
        al = pg.surfarray.pixels_alpha(surf)
        al[:, :] = a.T.astype(np.uint8)
        del al
        frames.append(surf)
    return frames


def sound_boom():
    sr = _freq()
    dur = 1.6
    t = np.linspace(0, dur, int(sr * dur), False)
    noise = np.random.uniform(-1, 1, t.size)
    low = np.convolve(noise, np.ones(60) / 60, mode='same') * 6
    thump = np.sin(2 * np.pi * (55 - 25 * t) * t) * np.exp(-t * 4)
    crack = noise * np.exp(-t * 30)
    mono = (low * np.exp(-t * 2.5) + thump * 1.2 + crack * 0.6)
    mono /= np.abs(mono).max() + 1e-6
    return _to_sound(mono * 0.95)


def sound_splat():
    sr = _freq()
    dur = 0.35
    t = np.linspace(0, dur, int(sr * dur), False)
    noise = np.random.uniform(-1, 1, t.size)
    wet = np.convolve(noise, np.ones(12) / 12, mode='same') * 3
    return _to_sound(wet * np.exp(-t * 14) * 0.9)


def make_bloody(base, seed=0):
    """Version d'une texture de mur éclaboussée de sang (coulures comprises)."""
    rng = random.Random(seed)
    surf = base.copy()
    layer = pg.Surface((T, T), pg.SRCALPHA)
    for _ in range(rng.randint(3, 5)):
        cx, cy = rng.randint(30, T - 30), rng.randint(60, T - 60)
        for _ in range(rng.randint(15, 30)):
            r = rng.randint(3, 14)
            ox, oy = int(rng.gauss(0, 22)), int(rng.gauss(0, 16))
            pg.draw.circle(layer, (rng.randint(90, 140), 0, 0, rng.randint(170, 235)), (cx + ox, cy + oy), r)
        for _ in range(rng.randint(3, 7)):       # coulures
            x = cx + rng.randint(-25, 25)
            L = rng.randint(30, 110)
            w = rng.randint(2, 5)
            pg.draw.line(layer, (110, 0, 0, 220), (x, cy), (x, min(T - 1, cy + L)), w)
            pg.draw.circle(layer, (110, 0, 0, 220), (x, min(T - 1, cy + L)), w + 1)
    surf.blit(layer, (0, 0))
    return surf.convert()


def make_helmet_overlay(w, h):
    """Bords de la visière du casque : coins sombres + traits holographiques."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w / 2) / (w / 2)
    ny = (yy - h / 2) / (h / 2)
    r = (np.abs(nx) ** 3.2 + np.abs(ny) ** 3.2) ** (1 / 3.2)
    a = np.clip((r - 0.86) / 0.22, 0, 1) ** 1.4 * 245
    surf = pg.Surface((w, h), pg.SRCALPHA)
    surf.fill((4, 8, 12))
    al = pg.surfarray.pixels_alpha(surf)
    al[:, :] = a.T.astype(np.uint8)
    del al
    cyan = (70, 220, 255)
    m = 26
    for (x, y, dx, dy) in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
        pg.draw.line(surf, cyan + (200,), (x, y), (x + dx * 60, y), 2)
        pg.draw.line(surf, cyan + (200,), (x, y), (x, y + dy * 40), 2)
        pg.draw.line(surf, cyan + (90,), (x + dx * 8, y + dy * 8), (x + dx * 30, y + dy * 8), 1)
    for i in range(9):
        x = w // 2 - 120 + i * 30
        pg.draw.line(surf, cyan + (110,), (x, 6), (x, 12 if i % 2 else 16), 1)
    return surf


def make_helmet_object():
    """Casque de combat vu de face (pour l'animation où le soldat l'enfile)."""
    w, h = 460, 420
    s = pg.Surface((w, h), pg.SRCALPHA)
    cx = w // 2
    # coque : dégradé métal
    for i in range(60):
        t = i / 59
        r = int(210 * (1 - t * 0.35))
        col = (int(48 + 70 * (1 - t)), int(52 + 72 * (1 - t)), int(58 + 78 * (1 - t)))
        pg.draw.ellipse(s, col, (cx - r + int(t * 10), 20 + int(t * 14), 2 * r - int(t * 20), int(330 - t * 40)))
    # crête et rainures
    pg.draw.line(s, (150, 155, 165), (cx, 26), (cx, 120), 5)
    for dx in (-90, 90):
        pg.draw.arc(s, (30, 32, 36), (cx - 170 + (dx > 0) * 40, 40, 300, 260), 2.0 if dx < 0 else 0.3,
                    2.8 if dx < 0 else 1.1, 4)
    # modules latéraux (oreilles) avec voyants
    for side in (-1, 1):
        ex = cx + side * 205
        pg.draw.rect(s, (40, 43, 48), (ex - 34, 170, 68, 120), border_radius=16)
        pg.draw.rect(s, (110, 115, 125), (ex - 34, 170, 68, 120), 3, border_radius=16)
        pg.draw.circle(s, (60, 220, 255), (ex, 200), 7)
        pg.draw.circle(s, (220, 40, 40), (ex, 262), 5)
    # visière : verre sombre avec reflets
    visor = [(cx - 160, 160), (cx + 160, 160), (cx + 140, 270), (cx + 60, 300), (cx - 60, 300), (cx - 140, 270)]
    pg.draw.polygon(s, (8, 22, 30), visor)
    pg.draw.polygon(s, (140, 150, 160), visor, 6)
    pg.draw.line(s, (90, 230, 255), (cx - 130, 182), (cx - 30, 172), 4)
    pg.draw.line(s, (60, 160, 200), (cx - 120, 200), (cx + 40, 186), 2)
    pg.draw.polygon(s, (30, 70, 90), [(cx + 40, 190), (cx + 120, 180), (cx + 100, 230), (cx + 30, 240)])
    # protège-menton
    pg.draw.polygon(s, (55, 58, 64), [(cx - 110, 300), (cx + 110, 300), (cx + 70, 385), (cx - 70, 385)])
    pg.draw.polygon(s, (120, 125, 135), [(cx - 110, 300), (cx + 110, 300), (cx + 70, 385), (cx - 70, 385)], 4)
    for i in range(5):
        pg.draw.line(s, (25, 27, 30), (cx - 50 + i * 25, 320), (cx - 40 + i * 20, 370), 4)
    # rayures et sang séché
    rng = random.Random(7)
    for _ in range(18):
        x, y = rng.randint(cx - 170, cx + 170), rng.randint(40, 160)
        pg.draw.line(s, (170, 175, 180), (x, y), (x + rng.randint(-25, 25), y + rng.randint(-6, 6)), 1)
    for _ in range(14):
        pg.draw.circle(s, (90, 0, 0), (cx + 90 + rng.randint(-30, 40), 90 + rng.randint(-30, 50)), rng.randint(3, 9))
    pg.draw.line(s, (90, 0, 0), (cx + 110, 120), (cx + 104, 190), 5)
    return s


def make_helmet_overlay(w, h):
    """Contour intérieur du casque vu par le soldat : bandeau, montants, protège-joues, reflets."""
    surf = pg.Surface((w, h), pg.SRCALPHA)
    shell = (10, 12, 15, 255)
    edge = (95, 102, 112, 255)
    # bandeau supérieur bombé
    pg.draw.ellipse(surf, shell, (-w * 0.25, -h * 0.62, w * 1.5, h * 0.74))
    pg.draw.arc(surf, edge, (-w * 0.25, -h * 0.62, w * 1.5, h * 0.74), math.pi * 1.08, math.pi * 1.92, 4)
    pg.draw.rect(surf, (0, 0, 0, 0), (0, 0, 0, 0))
    # montants latéraux
    for side in (0, 1):
        x0 = 0 if side == 0 else w
        sgn = 1 if side == 0 else -1
        pts = [(x0, 0), (x0 + sgn * 70, 0), (x0 + sgn * 34, h * 0.45), (x0 + sgn * 58, h), (x0, h)]
        pg.draw.polygon(surf, shell, pts)
        pg.draw.lines(surf, edge, False, pts[1:4], 3)
    # protège-joues en bas
    for side in (0, 1):
        x0 = 0 if side == 0 else w
        sgn = 1 if side == 0 else -1
        pts = [(x0, h), (x0, h * 0.72), (x0 + sgn * 120, h * 0.84), (x0 + sgn * 240, h)]
        pg.draw.polygon(surf, shell, pts)
        pg.draw.lines(surf, edge, False, pts[1:], 3)
        pg.draw.line(surf, (60, 200, 255, 160), (x0 + sgn * 30, h * 0.8), (x0 + sgn * 110, h * 0.87), 2)
    # reflets sur la visière
    for i, (x, y, L) in enumerate(((w * 0.12, h * 0.18, 140), (w * 0.17, h * 0.21, 70), (w * 0.8, h * 0.82, 90))):
        pg.draw.line(surf, (200, 240, 255, 26 if i < 2 else 18), (x, y), (x + L, y - L * 0.25), 6)
    # graduations holographiques
    cyan = (70, 220, 255)
    for i in range(9):
        x = w // 2 - 120 + i * 30
        pg.draw.line(surf, cyan + (110,), (x, 6), (x, 12 if i % 2 else 16), 1)
    m = 30
    for (x, y, dx, dy) in ((m + 60, m + 30, 1, 1), (w - m - 60, m + 30, -1, 1)):
        pg.draw.line(surf, cyan + (170,), (x, y), (x + dx * 50, y), 2)
        pg.draw.line(surf, cyan + (170,), (x, y), (x, y + dy * 30), 2)
    return surf


def make_gib_pile(seed=0):
    """Restes déchiquetés : chair, os, viscères."""
    rng = random.Random(seed)
    w, h = 170, 80
    s = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.ellipse(s, (80, 0, 0, 230), (0, 40, w, 38))
    for _ in range(16):
        x, y = rng.randint(20, w - 20), rng.randint(30, 66)
        r = rng.randint(6, 16)
        c = rng.choice([(150, 20, 20), (110, 0, 0), (170, 60, 60), (90, 10, 15)])
        pg.draw.ellipse(s, c, (x - r, y - r // 2, r * 2, r))
        pg.draw.ellipse(s, (210, 120, 120), (x - r // 2, y - r // 3, r // 2 + 1, r // 3 + 1))
    for _ in range(4):                         # côtes et os
        x, y = rng.randint(30, w - 40), rng.randint(28, 55)
        pg.draw.arc(s, (225, 215, 190), (x, y, 34, 26), 0.2, 2.9, 3)
    for _ in range(3):                         # boyaux
        x, y = rng.randint(20, w - 60), rng.randint(45, 66)
        pts = [(x + i * 8, y + int(5 * math.sin(i * 1.3))) for i in range(7)]
        pg.draw.lines(s, (190, 90, 100), False, pts, 5)
    return s


def make_gib_chunk(seed=0):
    rng = random.Random(seed)
    s = pg.Surface((60, 40), pg.SRCALPHA)
    for _ in range(5):
        r = rng.randint(5, 11)
        pg.draw.ellipse(s, rng.choice([(140, 15, 15), (100, 0, 0), (175, 70, 70)]),
                        (rng.randint(5, 35), rng.randint(10, 25), r * 2, r))
    if rng.random() < 0.6:
        pg.draw.line(s, (225, 215, 190), (10, 20), (48, 14), 4)
    return s


def sound_steps():
    """Trois bruits de pas métalliques légèrement différents."""
    out = []
    sr = _freq()
    for k in range(3):
        dur = 0.18
        t = np.linspace(0, dur, int(sr * dur), False)
        f = 70 + k * 12
        thud = np.sin(2 * np.pi * f * t) * np.exp(-t * 35)
        tick = np.random.uniform(-1, 1, t.size) * np.exp(-t * 120) * 0.35
        out.append(_to_sound((thud + tick) * 0.7))
    return out


def sound_splash():
    sr = _freq()
    dur = 0.35
    t = np.linspace(0, dur, int(sr * dur), False)
    n = np.random.uniform(-1, 1, t.size)
    n = n - np.convolve(n, np.ones(5) / 5, mode='same')
    return _to_sound(n * np.exp(-t * 9) * 0.6)


# ---------------------------------------------------------------------------
# SOLS / PLAFONDS TEXTURÉS
# ---------------------------------------------------------------------------
def _noise(size, cells, rng):
    small = (rng.random((cells, cells)) * 255).astype(np.uint8)
    surf = pg.surfarray.make_surface(np.stack([small] * 3, -1))
    big = pg.transform.smoothscale(surf, (size, size))
    return pg.surfarray.array3d(big)[:, :, 0].astype(np.float32) / 255


def make_floor_texture(tint, seed=1):
    """Plaques de sol métalliques : joints, rivets, motif antidérapant, salissures. -> array (T, T, 3)"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:T, 0:T]
    base = 0.62 + 0.22 * (_noise(T, 6, rng) - 0.5) + 0.12 * (_noise(T, 24, rng) - 0.5) \
        + 0.07 * (rng.random((T, T)) - 0.5)
    # motif antidérapant (losanges) sur une plaque sur deux
    tread = (((xx + yy) % 22) < 3) | (((xx - yy) % 22) < 3)
    alt = ((xx // 128) + (yy // 128)) % 2 == 0
    base = np.where(tread & alt, base * 1.18, base)
    # joints entre plaques (rainure sombre + arête claire)
    for c in (0, 128):
        for arr, lo in ((xx, c), (yy, c)):
            d = np.abs(((arr - lo + 128) % 256) - 128)
            base = np.where(d < 2, base * 0.35, base)
            base = np.where((d >= 2) & (d < 4), base * 1.25, base)
    # rivets aux coins des plaques
    for cx in (10, 118, 138, 246):
        for cy in (10, 118, 138, 246):
            r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
            base = np.where(r < 4, 1.1 - r * 0.08, base)
            base = np.where((r >= 4) & (r < 5.5), base * 0.5, base)
    # salissures / huile
    dirt = _noise(T, 10, rng)
    base = base * (0.75 + 0.35 * np.clip(dirt * 1.4 - 0.2, 0, 1))
    tint = np.array(tint, np.float32) / max(1.0, float(np.mean(tint)))
    rgb = np.clip(base[:, :, None] * tint[None, None, :] * 105, 0, 255)
    return rgb.astype(np.uint8)


def make_ceiling_texture(tint, seed=2):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:T, 0:T]
    base = 0.55 + 0.15 * (_noise(T, 8, rng) - 0.5) + 0.06 * (rng.random((T, T)) - 0.5)
    seam = (xx % 64 < 3) | (yy % 64 < 3)
    base = np.where(seam, base * 0.4, base)
    # dalles lumineuses (une sur huit)
    panel = ((xx // 64) == 1) & ((yy // 64) == 2)          # une seule dalle lumineuse sur 16
    inner = (xx % 64 > 14) & (xx % 64 < 50) & (yy % 64 > 14) & (yy % 64 < 50)
    tint = np.array(tint, np.float32) / max(1.0, float(np.mean(tint)))
    tint = 0.6 + 0.4 * tint                                 # teinte adoucie
    rgb = np.clip(base[:, :, None] * tint[None, None, :] * 62, 0, 255)
    rgb = np.where((panel & inner)[:, :, None], np.array([150, 148, 135], np.float32), rgb)
    return rgb.astype(np.uint8)


# ---------------------------------------------------------------------------
# CASQUE RÉALISTE (ombrage calculé, sur-échantillonné puis lissé)
# ---------------------------------------------------------------------------
def _blur(a, k):
    """Flou rapide d'un tableau 2D (réduction + agrandissement lissé)."""
    h, w = a.shape
    img = np.clip(a * 255, 0, 255).astype(np.uint8)
    s = pg.surfarray.make_surface(np.stack([img.T] * 3, -1))
    s = pg.transform.smoothscale(s, (max(1, w // k), max(1, h // k)))
    s = pg.transform.smoothscale(s, (w, h))
    return pg.surfarray.array3d(s)[:, :, 0].T.astype(np.float32) / 255


def _mask(w, h, draw):
    s = pg.Surface((w, h))
    s.fill((0, 0, 0))
    draw(s)
    return pg.surfarray.array3d(s)[:, :, 0].T.astype(np.float32) / 255


def _rgba(rgb, alpha):
    h, w = alpha.shape
    surf = pg.Surface((w, h), pg.SRCALPHA)
    pg.surfarray.blit_array(surf, np.clip(rgb, 0, 255).astype(np.uint8).transpose(1, 0, 2))
    al = pg.surfarray.pixels_alpha(surf)
    al[:, :] = np.clip(alpha * 255, 0, 255).astype(np.uint8).T
    del al
    return surf


def make_helmet_object(out_w=460, out_h=420):
    S = 2                                           # sur-échantillonnage
    w, h = out_w * S, out_h * S
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rng = np.random.default_rng(5)
    cx, cy = w / 2, h * 0.47
    ax, ay = w * 0.43, h * 0.42
    nx, ny = (xx - cx) / ax, (yy - cy) / ay
    r2 = nx * nx + ny * ny
    shell = np.clip((1 - r2) * 40, 0, 1)           # bord adouci
    nz = np.sqrt(np.clip(1 - r2, 0, 1))
    L = np.array([-0.45, -0.6, 0.66])
    L /= np.linalg.norm(L)
    diff = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    # reflet spéculaire (Blinn-Phong)
    H = L + np.array([0, 0, 1.0])
    H /= np.linalg.norm(H)
    spec = np.clip(nx * H[0] + ny * H[1] + nz * H[2], 0, 1) ** 90
    rim = np.clip(1 - nz, 0, 1) ** 3
    grain = (rng.random((h, w)) - 0.5) * 0.05 + (_noise(max(w, h), 40, rng)[:h, :w] - 0.5) * 0.08
    metal = np.array([92, 98, 108], np.float32)
    col = metal[None, None, :] * (0.25 + 0.85 * diff + grain)[:, :, None] + 255 * spec[:, :, None] * 0.45 \
        + np.array([40, 70, 90], np.float32)[None, None, :] * rim[:, :, None]
    # rainures de la coque
    grooves = _mask(w, h, lambda s: [pg.draw.line(s, (255, 255, 255), (int(cx), int(h * 0.07)), (int(cx), int(h * 0.36)), 7),
                                      pg.draw.arc(s, (255, 255, 255), (int(w * 0.14), int(h * 0.1), int(w * 0.72), int(h * 0.6)), 0.45, 2.7, 6)])
    col *= (1 - 0.55 * grooves)[:, :, None]
    col += (np.roll(grooves, 3, axis=0) * 40)[:, :, None]  # arête éclairée sous la rainure
    # visière : verre fumé qui reflète un ciel orangé et un trait de lumière
    vis = _mask(w, h, lambda s: pg.draw.polygon(s, (255, 255, 255), [
        (cx - w * 0.33, h * 0.38), (cx + w * 0.33, h * 0.38), (cx + w * 0.29, h * 0.63),
        (cx + w * 0.12, h * 0.71), (cx - w * 0.12, h * 0.71), (cx - w * 0.29, h * 0.63)]))
    vis = _blur(vis, 3) ** 0.7 * vis + vis * 0
    vy = np.clip((yy - h * 0.38) / (h * 0.33), 0, 1)
    glass = np.stack([18 + 110 * (1 - vy) ** 3, 26 + 60 * (1 - vy) ** 3, 34 + 20 * (1 - vy) ** 3], -1)
    streak = np.exp(-((yy - h * 0.44 - (xx - cx) * 0.18) / (h * 0.012)) ** 2) * (xx < cx + w * 0.1)
    glass += 210 * streak[:, :, None] * np.array([0.8, 0.95, 1.0])
    glass += 60 * spec[:, :, None]
    col = col * (1 - vis[:, :, None]) + glass * vis[:, :, None]
    frame = _blur(vis, 2) - _blur(vis, 6)
    col += np.clip(frame, 0, 1)[:, :, None] * 120
    # modules latéraux
    mods = _mask(w, h, lambda s: [pg.draw.rect(s, (255, 255, 255), (int(cx + sd * w * 0.44 - w * 0.07), int(h * 0.4),
                                                                     int(w * 0.14), int(h * 0.29)), border_radius=int(w * 0.04))
                                   for sd in (-1, 1)])
    mshade = 0.35 + 0.65 * np.clip(1 - (yy - h * 0.4) / (h * 0.29), 0, 1)
    col = col * (1 - mods[:, :, None]) + (np.array([50, 54, 60]) * mshade[:, :, None] + 18) * mods[:, :, None]
    # mentonnière
    chin = _mask(w, h, lambda s: pg.draw.polygon(s, (255, 255, 255), [(cx - w * 0.24, h * 0.7), (cx + w * 0.24, h * 0.7),
                                                                     (cx + w * 0.15, h * 0.92), (cx - w * 0.15, h * 0.92)]))
    cshade = 0.9 - 0.6 * np.clip((yy - h * 0.7) / (h * 0.22), 0, 1)
    vents = ((xx.astype(np.int32) // 22) % 2 == 0) & (yy > h * 0.75) & (yy < h * 0.88)
    chin_col = np.array([70, 74, 82])[None, None, :] * cshade[:, :, None] * np.where(vents, 0.45, 1.0)[:, :, None]
    col = col * (1 - chin[:, :, None]) + chin_col * chin[:, :, None]
    alpha = np.clip(shell + mods + chin, 0, 1)
    # rayures et sang séché
    surf = _rgba(col, alpha)
    for _ in range(40):
        x, y = rng.integers(int(w * 0.15), int(w * 0.85)), rng.integers(int(h * 0.1), int(h * 0.36))
        pg.draw.line(surf, (190, 195, 200, 110), (x, y), (x + rng.integers(-40, 40), y + rng.integers(-8, 8)), 2)
    for _ in range(26):
        pg.draw.circle(surf, (70, 0, 0, 200), (int(cx + w * 0.17 + rng.normal(0, 30)), int(h * 0.24 + rng.normal(0, 35))),
                       int(rng.integers(3, 12)))
    pg.draw.line(surf, (70, 0, 0, 200), (int(cx + w * 0.2), int(h * 0.27)), (int(cx + w * 0.19), int(h * 0.42)), 8)
    # ombre portée douce sous le casque
    out = pg.Surface((w, h + 40 * S), pg.SRCALPHA)
    sh = _blur(alpha, 10) * 0.55
    out.blit(_rgba(np.zeros((h, w, 3)), sh), (12 * S, 30 * S))
    out.blit(surf, (0, 0))
    return pg.transform.smoothscale(out, (out_w, out_h + 40))


def make_helmet_overlay(w, h):
    """Intérieur du casque vu par le soldat : coque ombrée, arêtes, ombres douces sur la visière."""
    S = 2
    W, H = w * S, h * S
    rng = np.random.default_rng(9)

    def shapes(s):
        white = (255, 255, 255)
        pg.draw.ellipse(s, white, (-W * 0.25, -H * 0.64, W * 1.5, H * 0.74))
        for side in (0, 1):
            x0 = 0 if side == 0 else W
            g = 1 if side == 0 else -1
            pg.draw.polygon(s, white, [(x0, 0), (x0 + g * 72 * S, 0), (x0 + g * 34 * S, H * 0.45),
                                       (x0 + g * 58 * S, H), (x0, H)])
            pg.draw.polygon(s, white, [(x0, H), (x0, H * 0.72), (x0 + g * 125 * S, H * 0.85), (x0 + g * 250 * S, H)])
    m = _mask(W, H, shapes)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # éclairage : la coque est plus claire près de l'arête intérieure (lumière de la scène)
    inner = np.clip(m - _blur(m, 14), 0, 1)
    edge = np.clip(m - _blur(m, 4), 0, 1)
    grain = (rng.random((H, W)) - 0.5) * 0.06 + (_noise(max(W, H), 60, rng)[:H, :W] - 0.5) * 0.1
    base = np.array([20, 22, 27], np.float32)
    shade = 0.75 + grain + inner * 1.8
    col = base[None, None, :] * shade[:, :, None] + edge[:, :, None] * np.array([110, 120, 135]) \
        + inner[:, :, None] * np.array([10, 30, 40])
    # ombre douce projetée sur la vitre autour du cadre
    shadow = np.clip(_blur(m, 18) * 1.6 - m, 0, 1) * 0.7
    alpha = np.clip(m + shadow, 0, 1)
    col = col * m[:, :, None]
    # reflets diffus sur la visière (traits flous)
    refl = _mask(W, H, lambda s: [pg.draw.line(s, (255, 255, 255), (W * 0.1, H * 0.2), (W * 0.27, H * 0.15), 10 * S),
                                   pg.draw.line(s, (255, 255, 255), (W * 0.13, H * 0.24), (W * 0.2, H * 0.22), 5 * S),
                                   pg.draw.line(s, (255, 255, 255), (W * 0.78, H * 0.8), (W * 0.9, H * 0.77), 6 * S)])
    refl = _blur(refl, 6) * 0.12 * (1 - m)
    col += refl[:, :, None] * np.array([210, 240, 255])
    alpha = np.clip(alpha + refl, 0, 1)
    surf = pg.transform.smoothscale(_rgba(col, alpha), (w, h))
    cyan = (70, 220, 255)
    for i in range(9):
        x = w // 2 - 120 + i * 30
        pg.draw.line(surf, cyan + (110,), (x, 6), (x, 12 if i % 2 else 16), 1)
    for (x, y, dx, dy) in ((90, 60, 1, 1), (w - 90, 60, -1, 1)):
        pg.draw.line(surf, cyan + (150,), (x, y), (x + dx * 50, y), 2)
        pg.draw.line(surf, cyan + (150,), (x, y), (x, y + dy * 30), 2)
    return surf


# ---------------------------------------------------------------------------
# AMBIANCE LOINTAINE : cris humains, hurlements, monstres qui dévorent
# (avec écho de couloir + réverbération : on les entend "au loin, quelque part dans la base")
# ---------------------------------------------------------------------------
def _fft_convolve(a, b):
    n = a.size + b.size - 1
    size = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(a, size) * np.fft.rfft(b, size), size)[:n]


def _lowpass(x, k):
    return np.convolve(x, np.ones(k) / k, mode='same')


def _distant(dry, sr, echo_gap=0.21, reverb=1.6, muffle=7, rng=None):
    """Rend un son lointain : étouffé, écho de couloir répété, longue queue de réverbération."""
    rng = rng or np.random
    dry = _lowpass(dry, muffle)                       # les murs filtrent les aigus
    tail = int(sr * (reverb + echo_gap * 4))
    out = np.zeros(dry.size + tail)
    out[:dry.size] += dry
    for i, g in enumerate((0.55, 0.34, 0.2, 0.11)):  # échos de couloir
        d = int(sr * echo_gap * (i + 1) * rng.uniform(0.9, 1.1))
        out[d:d + dry.size] += _lowpass(dry, muffle + 4 * (i + 1)) * g
    n = int(sr * reverb)
    ir = rng.uniform(-1, 1, n) * np.exp(-np.linspace(0, 7, n))
    ir = _lowpass(ir, 6)
    wet = _fft_convolve(dry, ir)[:out.size]
    wet /= (np.abs(wet).max() + 1e-9)
    out[:wet.size] += wet * 0.45
    fade = int(sr * 0.3)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / (np.abs(out).max() + 1e-9)


def _voice(f0, sr, formants, harmonics=28, breath=0.15, rng=None):
    """Voix synthétique : harmoniques de f0(t) filtrées par des formants (voyelle)."""
    rng = rng or np.random
    phase = 2 * np.pi * np.cumsum(f0) / sr
    out = np.zeros(f0.size)
    for k in range(1, harmonics + 1):
        fk = f0 * k
        gain = sum(a * np.exp(-((fk - fc) / bw) ** 2) for fc, bw, a in formants)
        gain *= (fk < sr * 0.45)
        out += np.sin(k * phase) * gain / k ** 0.3
    noise = _lowpass(rng.uniform(-1, 1, f0.size), 3) * breath
    return out / (np.abs(out).max() + 1e-9) + noise


def sound_scream(seed=0):
    """Cri humain de terreur, au loin."""
    rng = np.random.RandomState(seed)
    sr = _freq()
    dur = rng.uniform(1.1, 1.8)
    t = np.linspace(0, dur, int(sr * dur), False)
    base = rng.uniform(380, 620) if seed % 2 == 0 else rng.uniform(240, 360)   # voix aiguë / grave
    glide = 1 + 0.45 * np.sin(np.pi * np.minimum(t / (dur * 0.7), 1)) - 0.25 * (t / dur) ** 2
    vib = 1 + 0.035 * np.sin(2 * np.pi * rng.uniform(5, 8) * t) + 0.02 * rng.uniform(-1, 1, t.size)
    f0 = base * glide * vib
    vowel = [(850, 180, 1.0), (1250, 220, 0.6), (2700, 400, 0.35)]          # "aaah"
    v = _voice(f0, sr, vowel, rng=rng)
    env = np.minimum(t / 0.06, 1) * np.clip((dur - t) / (dur * 0.35), 0, 1) ** 1.5
    v = np.tanh(v * env * 1.6)
    return _to_sound(_distant(v, sr, echo_gap=rng.uniform(0.16, 0.26), rng=rng) * 0.85)


def sound_howl(seed=0):
    """Hurlement rauque de monstre qui résonne dans la base."""
    rng = np.random.RandomState(100 + seed)
    sr = _freq()
    dur = rng.uniform(1.8, 2.6)
    t = np.linspace(0, dur, int(sr * dur), False)
    base = rng.uniform(85, 130)
    f0 = base * (1 + 0.9 * np.sin(np.pi * np.minimum(t / (dur * 0.6), 1)) ** 1.3) * \
        (1 + 0.06 * np.sin(2 * np.pi * 3.5 * t))
    vowel = [(420, 150, 1.0), (850, 200, 0.5), (2300, 500, 0.2)]           # "ooouh"
    v = _voice(f0, sr, vowel, harmonics=40, breath=0.5, rng=rng)
    growl = np.sin(2 * np.pi * np.cumsum(np.full(t.size, rng.uniform(28, 40))) / sr)
    v = np.tanh(v * (2.5 + 1.5 * growl))                                    # voix déchirée
    env = np.minimum(t / 0.25, 1) * np.clip((dur - t) / (dur * 0.4), 0, 1)
    return _to_sound(_distant(v * env, sr, echo_gap=0.38, reverb=3.2, muffle=16, rng=rng) * 0.9)


def sound_eating(seed=0):
    """Un monstre qui dévore quelque chose : mastication humide, os qui craquent, grognements."""
    rng = np.random.RandomState(200 + seed)
    sr = _freq()
    dur = 3.2
    n = int(sr * dur)
    out = np.zeros(n)
    t = 0.05
    while t < dur - 0.3:
        L = int(sr * rng.uniform(0.08, 0.2))
        p = int(sr * t)
        tt = np.linspace(0, 1, L)
        squelch = _lowpass(rng.uniform(-1, 1, L), rng.randint(4, 12)) * np.sin(np.pi * tt) ** 0.7
        out[p:p + L] += squelch * rng.uniform(0.5, 1.0)
        if rng.rand() < 0.35:                                               # os qui craque
            c = int(sr * 0.025)
            q = p + rng.randint(0, L)
            out[q:q + c] += rng.uniform(-1, 1, min(c, n - q)) * np.exp(-np.linspace(0, 9, min(c, n - q))) * 1.4
        t += rng.uniform(0.16, 0.38)
    tt = np.linspace(0, dur, n, False)
    grunt_f = 55 + 15 * np.sin(2 * np.pi * 0.7 * tt)
    grunt = np.tanh(np.sin(2 * np.pi * np.cumsum(grunt_f) / sr) * 3) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.45 * tt))
    out += grunt * 0.35
    out *= np.minimum(tt / 0.3, 1) * np.minimum((dur - tt) / 0.4, 1)
    return _to_sound(_distant(out, sr, echo_gap=0.22, reverb=2.2, muffle=12, rng=rng) * 0.8)


# ---------------------------------------------------------------------------
# NOUVEAUX MONDES : extérieur (roche, vaisseau) et base sous-marine
# ---------------------------------------------------------------------------
def _surf_from_rgb(arr):
    return pg.surfarray.make_surface(np.clip(arr, 0, 255).astype(np.uint8).transpose(1, 0, 2)).convert()


def make_rock(seed=81, tint=(150, 82, 58)):
    """Falaise de roche rouge (monde extérieur)."""
    rng = np.random.RandomState(seed)
    n = _noise(T, 6, rng) * 0.5 + _noise(T, 16, rng) * 0.3 + _noise(T, 48, rng) * 0.2
    strata = 0.85 + 0.15 * np.sin(np.linspace(0, 9 * np.pi, T))[:, None]       # couches horizontales
    v = (0.55 + 0.6 * n) * strata
    cracks = (np.abs(_noise(T, 10, rng) - 0.5) < 0.015)
    v = np.where(cracks, v * 0.45, v)
    arr = np.stack([v * tint[0], v * tint[1], v * tint[2]], axis=-1)
    return _surf_from_rgb(arr)


def make_hull(seed=82):
    """Coque métallique du vaisseau : plaques, rivets, bandes d'identification."""
    rng = np.random.RandomState(seed)
    base = 0.75 + 0.25 * _noise(T, 20, rng)
    arr = np.stack([base * 120, base * 128, base * 140], axis=-1)
    surf = _surf_from_rgb(arr)
    for y in range(0, T, 64):
        pg.draw.line(surf, (60, 64, 72), (0, y), (T, y), 3)
        for x in range(8, T, 32):
            pg.draw.circle(surf, (170, 176, 185), (x, y + 8), 3)
    for x in (0, 128):
        pg.draw.line(surf, (60, 64, 72), (x, 0), (x, T), 3)
    pg.draw.rect(surf, (200, 150, 30), (0, 150, T, 22))
    _hazard_band(surf, pg.Rect(0, 150, T, 22))
    return surf


def make_ramp(hull):
    """Rampe d'embarquement ouverte, éclairée de l'intérieur."""
    surf = hull.copy()
    pg.draw.rect(surf, (20, 22, 26), (40, 40, 176, 216))
    for i in range(10):
        c = 80 + i * 14
        pg.draw.rect(surf, (c, c, min(255, c + 30)), (48 + i * 2, 60 + i * 18, 160 - i * 4, 10))
    pg.draw.rect(surf, (90, 220, 255), (40, 40, 176, 216), 4)
    for x in (52, 196):
        pg.draw.circle(surf, (120, 255, 160), (x, 52), 6)
    return surf


def make_aqua_wall(seed=84):
    """Panneaux de la base sous-marine : métal bleu, joints, condensation."""
    rng = np.random.RandomState(seed)
    base = 0.7 + 0.3 * _noise(T, 24, rng)
    drip = (_noise(T, 64, rng) > 0.78) * 0.15
    arr = np.stack([base * 50 + drip * 40, base * 92 + drip * 60, base * 112 + drip * 80], axis=-1)
    surf = _surf_from_rgb(arr)
    for y in (0, 85, 170):
        pg.draw.line(surf, (20, 40, 52), (0, y), (T, y), 4)
        pg.draw.line(surf, (110, 160, 180), (0, y + 4), (T, y + 4), 1)
    for x in (0, 128):
        pg.draw.line(surf, (20, 40, 52), (x, 0), (x, T), 4)
    for x, y in ((14, 14), (242, 14), (14, 242), (242, 242), (114, 100), (142, 100)):
        pg.draw.circle(surf, (140, 180, 195), (x, y), 4)
    return surf


def make_porthole(wall):
    """Grand hublot donnant sur l'océan (poissons d'ombre, rayons de lumière)."""
    surf = wall.copy()
    c = (128, 118)
    for r in range(92, 0, -2):
        k = r / 92
        pg.draw.circle(surf, (int(8 + 20 * (1 - k)), int(40 + 70 * (1 - k)), int(70 + 90 * (1 - k))), c, r)
    rng = random.Random(85)
    for _ in range(5):
        x, y = rng.randint(70, 186), rng.randint(70, 170)
        pg.draw.ellipse(surf, (6, 20, 34), (x, y, 26, 9))
        pg.draw.polygon(surf, (6, 20, 34), [(x + 24, y + 4), (x + 34, y - 2), (x + 34, y + 10)])
    for i in range(4):
        pg.draw.line(surf, (90, 160, 190), (90 + i * 22, 30), (70 + i * 30, 200), 2)
    pg.draw.circle(surf, (150, 170, 180), c, 96, 10)
    for a in range(0, 360, 30):
        x = int(c[0] + math.cos(math.radians(a)) * 96)
        y = int(c[1] + math.sin(math.radians(a)) * 96)
        pg.draw.circle(surf, (200, 210, 215), (x, y), 4)
    return surf


def sound_plasma():
    """Tir du fusil à plasma : décharge électrique descendante."""
    sr = _freq()
    dur = 0.32
    t = np.linspace(0, dur, int(sr * dur), False)
    f = 1400 * np.exp(-t * 9) + 180
    zap = np.sign(np.sin(2 * np.pi * np.cumsum(f) / sr)) * 0.5
    buzz = np.random.uniform(-1, 1, t.size) * np.exp(-t * 25) * 0.6
    return _to_sound((zap + buzz) * np.exp(-t * 7) * 0.55)


def sound_laser():
    """Canon laser du vaisseau."""
    sr = _freq()
    dur = 0.18
    t = np.linspace(0, dur, int(sr * dur), False)
    f = 2200 * np.exp(-t * 18) + 300
    return _to_sound(np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 14) * 0.5)


def sound_engine():
    """Boucle de réacteurs (pilotage)."""
    sr = _freq()
    dur = 4.0
    t = np.linspace(0, dur, int(sr * dur), False)
    rumble = np.cumsum(np.random.uniform(-1, 1, t.size))
    rumble -= np.convolve(rumble, np.ones(400) / 400, mode='same')
    rumble /= (np.abs(rumble).max() + 1e-6)
    hum = np.sin(2 * np.pi * 62 * t) * 0.3 + np.sin(2 * np.pi * 124.5 * t) * 0.15
    mono = rumble * 0.6 + hum
    fade = int(sr * 0.05)
    mono[:fade] *= np.linspace(0, 1, fade)
    mono[-fade:] *= np.linspace(1, 0, fade)
    return _to_sound(mono * 0.6)


# ---------------------------------------------------------------------------
# SONS "RÉALISTES" (v2) : pas lourds, phaser, ambiance spatiale, coque sous pression
# ---------------------------------------------------------------------------
def _bandpass(x, lo_k, hi_k):
    """passe-bande grossier (différence de deux moyennes glissantes)."""
    return _lowpass(x, lo_k) - _lowpass(x, hi_k)


def _reverb(x, sr, length=1.2, mix=0.35, seed=1, damp=6):
    rng = np.random.RandomState(seed)
    n = int(sr * length)
    ir = _lowpass(rng.uniform(-1, 1, n), damp) * np.exp(-np.linspace(0, 6, n))
    wet = _fft_convolve(x, ir)
    wet /= (np.abs(wet).max() + 1e-9)
    out = np.zeros(wet.size)
    out[:x.size] += x
    return out + wet * mix * (np.abs(x).max() + 1e-9)


def _loopable(mono, sr, fade=0.08):
    """boucle sans clic : la fin est fondue dans le début."""
    f = int(sr * fade)
    head = mono[:f].copy()
    mono = mono[f:]
    mono[-f:] = mono[-f:] * np.linspace(1, 0, f) + head * np.linspace(0, 1, f)
    return mono


def sound_heavy_steps():
    """Pas de bottes d'armure sur caillebotis : impact grave, corps sourd, léger tintement métallique."""
    out = []
    sr = _freq()
    for k in range(4):
        rng = np.random.RandomState(300 + k)
        dur = 0.42
        t = np.linspace(0, dur, int(sr * dur), False)
        f = (46 + k * 4) * (1 + 0.6 * np.exp(-t * 40))                 # l'impact "tombe" en fréquence
        thud = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 20)
        body = _lowpass(rng.uniform(-1, 1, t.size), 28) * np.exp(-t * 26) * 3.0
        grit = _bandpass(rng.uniform(-1, 1, t.size), 3, 9) * np.exp(-t * 70) * 0.35   # gravier / semelle
        ring = (np.sin(2 * np.pi * (170 + 23 * k) * t) + 0.5 * np.sin(2 * np.pi * (311 + 17 * k) * t)) \
            * np.exp(-t * 16) * 0.10
        mono = np.tanh((thud * 1.1 + body + grit + ring) * 1.3)
        out.append(_to_sound(_reverb(mono, sr, 0.35, 0.18, seed=k) * 0.85))
    return out


def sound_phaser_loop():
    """Rayon phaser continu (canons du vaisseau) : tonalités désaccordées, modulation en anneau, souffle."""
    sr = _freq()
    rng = np.random.RandomState(42)
    dur = 1.6
    t = np.linspace(0, dur, int(sr * dur), False)
    tones = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * a
                for f, a in ((612, 0.5), (618.5, 0.45), (924, 0.3), (931, 0.28), (1236, 0.12)))
    ring = 0.65 + 0.35 * np.sin(2 * np.pi * 47 * t)
    trem = 0.8 + 0.2 * np.sin(2 * np.pi * 31 * t + np.sin(2 * np.pi * 3 * t))
    hiss = _bandpass(rng.uniform(-1, 1, t.size), 2, 6) * 0.35
    mono = np.tanh((tones * ring * trem + hiss) * 0.9)
    mono = _reverb(mono, sr, 0.5, 0.25)[:t.size]
    return _to_sound(_loopable(mono, sr) * 0.6)


def sound_phaser_tail():
    """Fin du tir : le rayon s'éteint en décroissant dans l'espace."""
    sr = _freq()
    dur = 0.6
    t = np.linspace(0, dur, int(sr * dur), False)
    f = 615 * (1 - 0.35 * t / dur)
    mono = (np.sin(2 * np.pi * np.cumsum(f) / sr) + 0.6 * np.sin(2 * np.pi * np.cumsum(f * 1.507) / sr)) \
        * np.exp(-t * 7) * (0.7 + 0.3 * np.sin(2 * np.pi * 47 * t))
    return _to_sound(_reverb(mono, sr, 0.8, 0.4) * 0.45)


def sound_space_ambience():
    """Ronronnement grave de la passerelle et des moteurs (boucle)."""
    sr = _freq()
    rng = np.random.RandomState(9)
    dur = 6.0
    t = np.linspace(0, dur, int(sr * dur), False)
    hum = (np.sin(2 * np.pi * 41 * t) * 0.5 + np.sin(2 * np.pi * 55 * t) * 0.35 + np.sin(2 * np.pi * 82.3 * t) * 0.15)
    brown = np.cumsum(rng.uniform(-1, 1, t.size))
    brown -= _lowpass(brown, 3000)
    brown /= (np.abs(brown).max() + 1e-9)
    air = _lowpass(rng.uniform(-1, 1, t.size), 3) * 0.05
    swell = 0.8 + 0.2 * np.sin(2 * np.pi * t / dur * 2)
    pulse = 0.9 + 0.1 * np.sin(2 * np.pi * 1.5 * t)                  # pulsation du coeur de distorsion
    mono = (hum * pulse + brown * 0.55 + air) * swell
    return _to_sound(_loopable(mono, sr, 0.3) * 0.6)


def sound_warp():
    """Saut hyperespace : montée en puissance, déchirure, onde de choc."""
    sr = _freq()
    rng = np.random.RandomState(5)
    dur = 3.4
    t = np.linspace(0, dur, int(sr * dur), False)
    rise = np.clip(t / 2.4, 0, 1)
    f = 60 + 700 * rise ** 2.5
    tone = np.sin(2 * np.pi * np.cumsum(f) / sr) * rise
    noise = rng.uniform(-1, 1, t.size)
    sweep = np.zeros_like(t)
    for i, k in enumerate((40, 20, 10, 5, 3)):                         # souffle qui s'éclaircit
        w = np.clip(1 - np.abs(rise - i / 4) * 3, 0, 1)
        sweep += _lowpass(noise, k) * w
    boom_t = np.clip(t - 2.4, 0, None)
    boom = np.sin(2 * np.pi * 38 * boom_t) * np.exp(-boom_t * 2.5) * (t >= 2.4) * 2.0
    mono = np.tanh(tone * 0.6 + sweep * 0.8 + boom)
    return _to_sound(_reverb(mono, sr, 1.5, 0.4) * 0.75)


def sound_space_explosion():
    sr = _freq()
    rng = np.random.RandomState(11)
    dur = 1.8
    t = np.linspace(0, dur, int(sr * dur), False)
    low = np.sin(2 * np.pi * (52 * np.exp(-t * 1.5) + 24) * t) * np.exp(-t * 2.2)
    body = _lowpass(rng.uniform(-1, 1, t.size), 12) * np.exp(-t * 3.5) * 2.2
    crack = rng.uniform(-1, 1, t.size) * np.exp(-t * 25) * 0.8
    return _to_sound(np.tanh((low * 1.4 + body + crack) * 1.2) * 0.85)


def sound_hull_groan(seed=0):
    """Gémissement de la coque sous la pression de l'océan (base sous-marine)."""
    rng = np.random.RandomState(400 + seed)
    sr = _freq()
    dur = rng.uniform(2.5, 3.6)
    t = np.linspace(0, dur, int(sr * dur), False)
    f = rng.uniform(38, 60) * (1 + 0.25 * np.sin(np.pi * t / dur) + 0.05 * _lowpass(rng.uniform(-1, 1, t.size), 4000))
    groan = np.sign(np.sin(2 * np.pi * np.cumsum(f) / sr)) * 0.5
    groan = _lowpass(groan, 30)
    creak = np.zeros_like(t)                                          # grincements de métal (impulsions résonantes)
    p = 0.0
    while p < dur - 0.2:
        i = int(p * sr)
        L = int(sr * 0.06)
        ft = rng.uniform(300, 900)
        tt = np.arange(L) / sr
        creak[i:i + L] += np.sin(2 * np.pi * ft * tt) * np.exp(-tt * 60) * rng.uniform(0.2, 0.6)
        p += rng.uniform(0.03, 0.25)
    env = np.sin(np.pi * t / dur) ** 0.8
    mono = (groan * 1.2 + creak * 0.5) * env
    return _to_sound(_distant(mono, sr, echo_gap=0.35, reverb=2.8, muffle=10, rng=rng) * 0.8)


def sound_drip(seed=0):
    rng = np.random.RandomState(500 + seed)
    sr = _freq()
    dur = 0.25
    t = np.linspace(0, dur, int(sr * dur), False)
    f0 = rng.uniform(900, 1600)
    plip = np.sin(2 * np.pi * np.cumsum(f0 * (1 + 1.5 * t / dur)) / sr) * np.exp(-t * 40)
    return _to_sound(_reverb(plip, sr, 0.9, 0.5, seed=seed) * 0.5)


def sound_leak_loop():
    """Fuite d'eau sous pression (boucle, volume selon la distance)."""
    sr = _freq()
    rng = np.random.RandomState(77)
    dur = 3.0
    n = int(sr * dur)
    spray = _bandpass(rng.uniform(-1, 1, n), 2, 7) * 0.5
    splash = _lowpass(rng.uniform(-1, 1, n), 14) * (0.6 + 0.4 * np.abs(np.sin(np.linspace(0, 40, n)))) * 0.6
    return _to_sound(_loopable(spray + splash, sr, 0.2) * 0.6)


# ---------------------------------------------------------------------------
# BASE SOUS-MARINE (v2) : moisissures, fuites, flaques, vrai hublot
# ---------------------------------------------------------------------------
def make_mold_wall(base, seed=86):
    """Mur rongé par l'humidité : moisissure noire-verte qui monte du sol, coulures de rouille, auréoles."""
    rng = np.random.RandomState(seed)
    arr = pg.surfarray.array3d(base).astype(np.float32)          # (x, y, 3)
    n1 = _noise(T, 10, rng)
    n2 = _noise(T, 40, rng)
    y = np.linspace(0, 1, T)[None, :]                            # 0 = haut, 1 = bas
    mold = np.clip((n1 * 0.7 + n2 * 0.5) + (y - 0.55) * 1.6 - 0.45, 0, 1)
    mold = np.where(n2 > 0.72, np.maximum(mold, 0.7), mold)       # taches éparses
    tint = np.array([28, 46, 18], np.float32)
    arr = arr * (1 - mold[..., None] * 0.9) + tint * mold[..., None] * 0.9
    # bord des colonies : vert-jaune pâle, bien visible ; spores blanchâtres
    edge = np.clip(1 - np.abs(mold - 0.45) * 6, 0, 1)[..., None]
    arr = arr * (1 - edge * 0.6) + np.array([92, 118, 52], np.float32) * edge * 0.6
    spores = (_noise(T, 90, rng) > 0.83) & (mold > 0.3)
    arr[spores] = arr[spores] * 0.4 + np.array([170, 180, 140]) * 0.6
    # coulures de rouille verticales
    for _ in range(9):
        x = rng.randint(0, T)
        w = rng.randint(2, 6)
        y0 = rng.randint(0, 90)
        L = min(rng.randint(60, 200), T - y0)
        fade = np.linspace(0.55, 0, L)[None, :, None]
        arr[x:x + w, y0:y0 + L] = arr[x:x + w, y0:y0 + L] * (1 - fade) + np.array([150, 72, 30]) * fade
    # auréoles d'humidité
    stain = np.clip(_noise(T, 6, rng) - 0.6, 0, 1)[..., None] * 1.3
    arr = arr * (1 - stain * 0.4)
    return _surf_from_rgb(arr.transpose(1, 0, 2))


def make_porthole_image(wall, path='resources/textures/hublot.png'):
    """Hublot (image du jeu) incrusté dans le mur de la base."""
    surf = wall.copy()
    try:
        img = pg.image.load(path).convert_alpha()
        img = img.subsurface(img.get_bounding_rect()).copy()
        s = int(T * 0.86)
        w = int(img.get_width() * s / img.get_height())
        img = pg.transform.smoothscale(img, (w, s))
        surf.blit(img, ((T - w) // 2, (T - s) // 2 - 6))
    except (pg.error, FileNotFoundError):
        return make_porthole(wall)
    return surf


def make_leak_frames(n=6, w=64, h=256, seed=12):
    """Fuite au plafond : filets d'eau qui tombent et éclaboussent le sol (sprite animé)."""
    rng = random.Random(seed)
    frames = []
    streams = [(rng.randint(22, 42), rng.randint(2, 4), rng.uniform(0.5, 1.0)) for _ in range(3)]
    for f in range(n):
        s = pg.Surface((w, h), pg.SRCALPHA)
        for x, sw, a in streams:
            for y in range(0, h - 24, 3):
                k = (y + f * 11 + x * 7) % 37
                alpha = int((90 + 60 * (k < 18)) * a)
                wob = int(math.sin((y + f * 9) * 0.15 + x) * 1.5)
                s.fill((170, 200, 215, alpha), (x + wob, y, sw, 3))
        for i in range(10):                                       # éclaboussures au sol
            ex = 32 + rng.randint(-22, 22)
            ey = h - rng.randint(2, 20)
            r = rng.randint(1, 3)
            pg.draw.circle(s, (190, 215, 230, rng.randint(80, 170)), (ex, ey), r)
        pg.draw.ellipse(s, (120, 150, 170, 90), (6, h - 12, w - 12, 10))
        frames.append(s)
    return frames


def make_puddle(seed=0, w=220, h=50):
    """Flaque d'eau sale au sol (reflets)."""
    rng = random.Random(300 + seed)
    s = pg.Surface((w, h), pg.SRCALPHA)
    for i in range(7):
        rw = rng.randint(w // 3, w - 10)
        rh = rng.randint(h // 3, h - 6)
        pg.draw.ellipse(s, (40, 60, 70, 120), (rng.randint(0, w - rw), rng.randint(0, h - rh), rw, rh))
    for i in range(5):
        x = rng.randint(20, w - 60)
        pg.draw.line(s, (150, 180, 195, 110), (x, h // 2 + rng.randint(-6, 6)), (x + rng.randint(15, 45), h // 2), 2)
    return s


# ---------------------------------------------------------------------------
# v3 : verrières sur l'océan, fissures, décombres, câbles électriques, LE NID (chair)
# ---------------------------------------------------------------------------
def make_ocean_view():
    """Ce qu'on voit à travers une verrière du toit : les profondeurs, des bulles, des rayons pâles."""
    rng = np.random.RandomState(31)
    n = _noise(T, 8, rng) * 0.6 + _noise(T, 24, rng) * 0.4
    caust = np.abs(np.sin(_noise(T, 12, rng) * 14)) ** 6 * 0.35        # reflets de surface très lointains
    v = 0.25 + 0.35 * n + caust
    arr = np.stack([v * 18, v * 70 + 8, v * 110 + 18], axis=-1)
    surf = _surf_from_rgb(arr)
    r = random.Random(32)
    for _ in range(70):                                                 # bulles
        x, y, rad = r.randint(0, T - 1), r.randint(0, T - 1), r.choice([1, 1, 2, 2, 3, 4])
        pg.draw.circle(surf, (120, 190, 220), (x, y), rad, 1)
        surf.fill((200, 235, 250), (x - rad // 2, y - rad // 2, 1, 1))
    for _ in range(3):                                                  # silhouettes de créatures, très loin
        x, y = r.randint(20, 220), r.randint(20, 220)
        pg.draw.ellipse(surf, (4, 22, 38), (x, y, r.randint(30, 60), r.randint(8, 14)))
    return pg.surfarray.array3d(surf).transpose(1, 0, 2).copy()        # tableau (y, x, 3) pour cast_plane


def make_cracked_wall(base, seed=87):
    """Paroi fissurée : l'eau de mer suinte par la fissure et coule jusqu'au sol."""
    rng = random.Random(seed)
    surf = base.copy()
    x, y = rng.randint(90, 160), rng.randint(10, 40)
    pts = [(x, y)]
    while y < 200:
        x += rng.randint(-14, 14)
        y += rng.randint(8, 22)
        pts.append((x, y))
    for i in range(len(pts) - 1):                                       # traînées humides sous la fissure
        a, b = pts[i], pts[i + 1]
        for k in range(3):
            pg.draw.line(surf, (60, 95, 110), (a[0] + k * 3 - 3, a[1]), (a[0] + k * 3 - 3, T), 1)
    pg.draw.lines(surf, (6, 10, 14), False, pts, 5)
    pg.draw.lines(surf, (140, 200, 220), False, [(p[0] + 2, p[1]) for p in pts], 1)
    for p in pts[1::2]:                                                 # ramifications
        q = (p[0] + rng.randint(-30, 30), p[1] + rng.randint(-10, 20))
        pg.draw.line(surf, (8, 12, 16), p, q, 2)
    for _ in range(40):
        px = rng.randint(x - 30, x + 30)
        pg.draw.circle(surf, (110, 160, 180), (px % T, rng.randint(150, 250)), 1)
    return surf


def make_flesh(seed=88, eyes=False):
    """Paroi organique du Nid : chair humide, veines noires, membranes."""
    rng = np.random.RandomState(seed)
    n = _noise(T, 7, rng) * 0.55 + _noise(T, 22, rng) * 0.3 + _noise(T, 64, rng) * 0.15
    folds = np.abs(np.sin(_noise(T, 5, rng) * 18)) ** 0.5
    v = 0.35 + 0.55 * n * (0.6 + 0.4 * folds)
    veins = np.abs(_noise(T, 14, rng) - 0.5) < 0.02
    veins |= np.abs(_noise(T, 30, rng) - 0.5) < 0.012
    arr = np.stack([v * 120, v * 34, v * 36], axis=-1)
    arr[veins] = arr[veins] * 0.25 + np.array([20, 4, 10]) * 0.75
    wet = _noise(T, 40, rng) > 0.8
    arr[wet] = np.minimum(255, arr[wet] * 1.6 + 20)
    surf = _surf_from_rgb(arr)
    if eyes:                                                            # yeux à moitié fermés dans la chair
        r = random.Random(seed)
        for _ in range(3):
            x, y = r.randint(40, 216), r.randint(40, 200)
            w = r.randint(22, 34)
            pg.draw.ellipse(surf, (40, 8, 10), (x - w // 2, y - 8, w, 16))
            pg.draw.ellipse(surf, (210, 200, 150), (x - w // 2 + 3, y - 5, w - 6, 10))
            pg.draw.circle(surf, (120, 10, 10), (x, y), 5)
            pg.draw.circle(surf, (0, 0, 0), (x, y), 2)
    return surf


def make_debris(seed=0):
    """Décombres : plaques de coque arrachées, tuyaux tordus, gravats."""
    rng = random.Random(600 + seed)
    w, h = 220, 150
    s = pg.Surface((w, h), pg.SRCALPHA)
    for _ in range(14):                                                 # gravats
        x, y = rng.randint(10, w - 30), rng.randint(h - 50, h - 12)
        r = rng.randint(6, 18)
        c = rng.randint(40, 75)
        pg.draw.circle(s, (c, c + 8, c + 12), (x, y), r)
    for _ in range(4):                                                  # plaques de métal
        x, y = rng.randint(10, w - 90), rng.randint(30, h - 60)
        pts = [(x, y + rng.randint(0, 20)), (x + rng.randint(50, 90), y), (x + rng.randint(60, 100), y + rng.randint(30, 50)),
               (x + rng.randint(0, 20), y + rng.randint(40, 60))]
        pg.draw.polygon(s, (60, 88, 104), pts)
        pg.draw.polygon(s, (24, 34, 40), pts, 3)
        pg.draw.line(s, (130, 70, 30), pts[0], pts[2], 2)
    for _ in range(2):                                                  # tuyaux tordus
        x = rng.randint(20, w - 40)
        pg.draw.lines(s, (90, 96, 100), False, [(x, h - 10), (x + 20, h - 60), (x + 50, h - 70), (x + 60, h - 110)], 7)
    return s


def make_wire_frames(n=6, w=96, h=256, seed=5):
    """Câble électrique arraché qui pend du plafond et crache des étincelles."""
    rng = random.Random(seed)
    frames = []
    for f in range(n):
        s = pg.Surface((w, h), pg.SRCALPHA)
        sway = math.sin(f / n * math.tau) * 6
        pts = [(48 + math.sin(t * 2.3) * 10 + sway * t, t * (h - 40)) for t in np.linspace(0, 1, 12)]
        pg.draw.lines(s, (10, 10, 12), False, pts, 6)
        pg.draw.lines(s, (60, 60, 64), False, pts, 2)
        tip = pts[-1]
        if f % 2 == 0 or rng.random() < 0.5:                            # arc électrique
            for _ in range(rng.randint(4, 8)):
                a = rng.uniform(0, math.tau)
                L = rng.randint(8, 34)
                q = (tip[0] + math.cos(a) * L, tip[1] + math.sin(a) * L)
                m = ((tip[0] + q[0]) / 2 + rng.randint(-6, 6), (tip[1] + q[1]) / 2 + rng.randint(-6, 6))
                pg.draw.lines(s, (150, 210, 255), False, [tip, m, q], 2)
                pg.draw.lines(s, (240, 250, 255), False, [tip, m, q], 1)
            pg.draw.circle(s, (220, 240, 255), (int(tip[0]), int(tip[1])), 6)
        for _ in range(rng.randint(2, 6)):                              # étincelles qui tombent
            pg.draw.circle(s, (255, 230, 150), (int(tip[0] + rng.randint(-20, 20)), int(tip[1] + rng.randint(5, 40))), 1)
        frames.append(s)
    return frames


def make_cocoon(seed=0):
    """Cocon de chair accroché au sol du Nid (quelqu'un est dedans)."""
    rng = random.Random(700 + seed)
    w, h = 110, 200
    s = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.ellipse(s, (70, 18, 22), (10, 20, w - 20, h - 30))
    pg.draw.ellipse(s, (120, 40, 40), (22, 34, w - 44, h - 70))
    for _ in range(18):                                                 # filaments
        x = rng.randint(14, w - 14)
        pg.draw.line(s, (40, 8, 12), (x, 20), (x + rng.randint(-20, 20), h - 12), 2)
    pg.draw.ellipse(s, (180, 150, 120), (w // 2 - 14, 60, 28, 34))     # visage écrasé contre la membrane
    pg.draw.ellipse(s, (60, 10, 10), (w // 2 - 7, 80, 14, 9))
    for _ in range(8):
        pg.draw.circle(s, (160, 60, 60), (rng.randint(15, w - 15), rng.randint(30, h - 20)), rng.randint(2, 5))
    pg.draw.ellipse(s, (50, 10, 12), (0, h - 22, w, 22))
    return s


def sound_zap():
    """Décharge d'un câble électrique."""
    sr = _freq()
    rng = np.random.RandomState(13)
    dur = 0.35
    t = np.linspace(0, dur, int(sr * dur), False)
    buzz = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.4 + np.sign(np.sin(2 * np.pi * 360 * t)) * 0.2
    crack = rng.uniform(-1, 1, t.size) * (rng.uniform(0, 1, t.size) > 0.7)
    mono = np.tanh((buzz + crack * 0.8) * np.exp(-t * 6) * 1.5)
    return _to_sound(_reverb(mono, sr, 0.4, 0.3) * 0.6)


def sound_whisper(seed=0):
    """Murmures inintelligibles qui semblent venir des murs du Nid."""
    rng = np.random.RandomState(800 + seed)
    sr = _freq()
    dur = rng.uniform(2.2, 3.4)
    n = int(sr * dur)
    t = np.linspace(0, dur, n, False)
    breath = _bandpass(rng.uniform(-1, 1, n), 2, 9)
    syll = np.clip(np.sin(2 * np.pi * rng.uniform(3.5, 6) * t + 2 * np.sin(2 * np.pi * 0.7 * t)), 0, 1) ** 2
    form = 0.6 + 0.4 * np.sin(2 * np.pi * rng.uniform(1.5, 3) * t)
    mono = breath * syll * form * np.sin(np.pi * t / dur)
    return _to_sound(_distant(mono, sr, echo_gap=0.18, reverb=2.6, muffle=3, rng=rng) * 0.7)


# ---------------------------------------------------------------------------
# CHAPITRE 5 : station orbitale, mine de glace, vaisseau extraterrestre
# ---------------------------------------------------------------------------
def make_station_wall(seed=90):
    """Panneaux blancs/gris d'une station orbitale, bandeaux lumineux, grilles d'aération."""
    rng = np.random.RandomState(seed)
    base = 0.82 + 0.18 * _noise(T, 30, rng)
    arr = np.stack([base * 150, base * 156, base * 162], axis=-1)
    surf = _surf_from_rgb(arr)
    for y in (0, 128):
        pg.draw.line(surf, (70, 74, 80), (0, y), (T, y), 4)
    for x in (0, 128):
        pg.draw.line(surf, (70, 74, 80), (x, 0), (x, T), 4)
    pg.draw.rect(surf, (40, 44, 50), (20, 150, 88, 60))                  # grille d'aération
    for y in range(154, 208, 6):
        pg.draw.line(surf, (90, 96, 104), (24, y), (104, y), 2)
    pg.draw.rect(surf, (150, 230, 255), (140, 96, 100, 6))               # bandeau lumineux
    pg.draw.rect(surf, (230, 120, 30), (140, 220, 100, 10))
    _hazard_band(surf, pg.Rect(140, 220, 100, 10), stripe=10)
    for _ in range(25):                                                  # rayures, traces de suie
        x, y = rng.randint(0, T), rng.randint(0, T)
        pg.draw.line(surf, (110, 112, 116), (x, y), (x + rng.randint(-20, 20), y + rng.randint(-4, 4)), 1)
    return surf


def _space_scene(w, h, planet=True, seed=3):
    s = pg.Surface((w, h))
    s.fill((2, 3, 10))
    r = random.Random(seed)
    for _ in range(w * h // 300):
        c = r.randint(80, 255)
        s.fill((c, c, min(255, c + 30)), (r.randrange(w), r.randrange(h), 1, 1))
    if planet:
        try:
            img = pg.image.load('resources/sprites/planetes/planete_eau.png').convert_alpha()
            img = img.subsurface(img.get_bounding_rect())
            k = int(h * 0.9)
            s.blit(pg.transform.smoothscale(img, (k, k)), (w - k // 2 - 20, h // 3))
        except (pg.error, FileNotFoundError):
            pg.draw.circle(s, (30, 80, 150), (w - 40, h), h // 2)
    return s


def make_space_window(wall):
    """Baie vitrée sur l'espace (la planète bleue, les étoiles)."""
    surf = wall.copy()
    view = _space_scene(200, 150)
    surf.blit(view, (28, 40))
    pg.draw.rect(surf, (50, 54, 60), (28, 40, 200, 150), 8)
    pg.draw.line(surf, (50, 54, 60), (128, 40), (128, 190), 5)
    for i in range(3):
        pg.draw.line(surf, (200, 220, 240), (40 + i * 18, 48), (60 + i * 18, 80), 1)    # reflet sur la vitre
    return surf


def make_breach(wall):
    """Brèche dans la coque : métal arraché vers l'extérieur, le vide spatial derrière."""
    surf = wall.copy()
    rng = random.Random(92)
    pts = []
    for i in range(14):
        a = i / 14 * math.tau
        r = rng.randint(55, 95)
        pts.append((128 + math.cos(a) * r, 120 + math.sin(a) * r * 0.9))
    hole = pg.Surface((T, T), pg.SRCALPHA)
    hole.blit(_space_scene(T, T, planet=False, seed=9), (0, 0))
    mask = pg.Surface((T, T), pg.SRCALPHA)
    pg.draw.polygon(mask, (255, 255, 255, 255), pts)
    hole.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    surf.blit(hole, (0, 0))
    for p in pts:                                                        # bords de tôle déchirée
        q = (p[0] + (p[0] - 128) * 0.25, p[1] + (p[1] - 120) * 0.25)
        pg.draw.line(surf, (120, 124, 130), p, q, 6)
        pg.draw.line(surf, (60, 62, 66), p, q, 2)
    pg.draw.polygon(surf, (30, 30, 34), pts, 4)
    return surf


def make_space_view():
    """Vue de l'espace à travers les verrières du toit (tableau pour cast_plane)."""
    s = _space_scene(T, T, planet=False, seed=21)
    return pg.surfarray.array3d(s).transpose(1, 0, 2).copy()


def make_ice_wall(seed=93):
    """Paroi de glace bleutée, translucide, avec bulles prises dans la glace."""
    rng = np.random.RandomState(seed)
    n = _noise(T, 6, rng) * 0.5 + _noise(T, 20, rng) * 0.35 + _noise(T, 70, rng) * 0.15
    v = 0.55 + 0.5 * n
    cracks = np.abs(_noise(T, 12, rng) - 0.5) < 0.012
    arr = np.stack([v * 150, v * 200, v * 235], axis=-1)
    arr[cracks] = np.array([235, 250, 255])
    surf = _surf_from_rgb(arr)
    r = random.Random(seed)
    for _ in range(40):
        pg.draw.circle(surf, (220, 240, 255), (r.randrange(T), r.randrange(T)), r.choice([1, 1, 2]), 1)
    return surf


def make_frozen_metal(seed=94):
    """Galerie de mine : poutres et tôles couvertes de givre."""
    rng = np.random.RandomState(seed)
    base = 0.6 + 0.3 * _noise(T, 18, rng)
    arr = np.stack([base * 92, base * 86, base * 80], axis=-1)
    surf = _surf_from_rgb(arr)
    pg.draw.rect(surf, (60, 52, 44), (0, 0, 34, T))                     # poutres
    pg.draw.rect(surf, (60, 52, 44), (T - 34, 0, 34, T))
    pg.draw.rect(surf, (70, 60, 50), (0, 0, T, 26))
    for y in range(40, T, 48):
        pg.draw.circle(surf, (150, 140, 120), (17, y), 4)
        pg.draw.circle(surf, (150, 140, 120), (T - 17, y), 4)
    frost = pg.surfarray.pixels3d(surf)
    fr = (_noise(T, 50, rng) > 0.55)
    fr2 = np.linspace(1, 0, T)[None, :] > rng.uniform(0.5, 0.8)
    frost[fr & fr2] = (frost[fr & fr2] * 0.3 + np.array([200, 225, 240]) * 0.7).astype(np.uint8)
    del frost
    return surf


def make_biomech(seed=95, glow=False):
    """Paroi du vaisseau inconnu : côtes d'os et de métal noir, tissus, veines lumineuses."""
    rng = np.random.RandomState(seed)
    n = _noise(T, 8, rng) * 0.6 + _noise(T, 30, rng) * 0.4
    ribs = (np.sin(np.linspace(0, 6 * np.pi, T))[None, :] * 0.5 + 0.5) ** 3
    v = 0.25 + 0.45 * n + 0.35 * ribs
    arr = np.stack([v * 70, v * 66, v * 74], axis=-1)
    veins = np.abs(_noise(T, 16, rng) - 0.5) < 0.018
    arr[veins] = (np.array([90, 255, 140]) if glow else np.array([30, 60, 40]))
    if glow:
        halo = np.abs(_noise(T, 16, rng) - 0.5) < 0.05
        arr[halo & ~veins] = arr[halo & ~veins] * 0.5 + np.array([20, 120, 60]) * 0.5
    surf = _surf_from_rgb(arr)
    for x in range(16, T, 64):                                           # vertèbres
        for y in range(10, T, 40):
            pg.draw.ellipse(surf, (110, 104, 96), (x, y, 30, 16))
            pg.draw.ellipse(surf, (40, 36, 40), (x, y, 30, 16), 2)
    return surf


# --- objets de mission (sprites) ---------------------------------------------
def make_seal_panel(done=False):
    """Plaque de colmatage magnétique (brèche) : rouge = fuite, vert = colmatée."""
    s = pg.Surface((120, 160), pg.SRCALPHA)
    pg.draw.rect(s, (90, 96, 104), (10, 10, 100, 140), border_radius=6)
    pg.draw.rect(s, (40, 44, 50), (10, 10, 100, 140), 4, border_radius=6)
    _hazard_band(s, pg.Rect(14, 120, 92, 18), stripe=10)
    col = (60, 255, 120) if done else (255, 50, 40)
    pg.draw.circle(s, col, (60, 50), 14)
    pg.draw.circle(s, (255, 255, 255), (55, 45), 4)
    for y in (80, 92, 104):
        pg.draw.line(s, (60, 64, 70), (24, y), (96, y), 3)
    return s


def make_charge(armed=False):
    """Charge explosive à poser sur un coeur du vaisseau."""
    s = pg.Surface((100, 90), pg.SRCALPHA)
    for i in range(3):
        pg.draw.rect(s, (150, 120, 70), (12 + i * 26, 30, 22, 54), border_radius=4)
        pg.draw.rect(s, (90, 70, 40), (12 + i * 26, 30, 22, 54), 2, border_radius=4)
    pg.draw.rect(s, (40, 44, 48), (20, 14, 60, 22), border_radius=3)
    pg.draw.rect(s, (255, 40, 30) if armed else (60, 20, 20), (28, 18, 44, 14))
    pg.draw.line(s, (200, 30, 30), (16, 50), (84, 70), 2)
    return s


def make_console(on=False):
    """Pupitre de commande (ascenseur, générateur...)."""
    s = pg.Surface((130, 150), pg.SRCALPHA)
    pg.draw.polygon(s, (70, 76, 84), [(10, 60), (120, 60), (110, 150), (20, 150)])
    pg.draw.rect(s, (30, 34, 40), (14, 10, 102, 60), border_radius=5)
    pg.draw.rect(s, (40, 200, 120) if on else (200, 60, 40), (22, 18, 86, 44))
    for i in range(6):
        pg.draw.circle(s, ((255, 200, 60), (60, 200, 255), (255, 60, 60))[i % 3], (30 + i * 14, 80), 4)
    return s


def make_power_cell():
    """Cellule d'énergie (batterie lumineuse à ramasser)."""
    s = pg.Surface((60, 110), pg.SRCALPHA)
    pg.draw.rect(s, (60, 66, 74), (8, 8, 44, 94), border_radius=8)
    pg.draw.rect(s, (80, 230, 255), (16, 20, 28, 70), border_radius=5)
    pg.draw.rect(s, (220, 250, 255), (22, 26, 8, 58), border_radius=3)
    pg.draw.rect(s, (40, 44, 50), (20, 2, 20, 10))
    return s


def make_o2_station():
    """Borne à oxygène : bouteilles vertes et voyant."""
    s = pg.Surface((110, 180), pg.SRCALPHA)
    pg.draw.rect(s, (80, 86, 94), (6, 30, 98, 150), border_radius=6)
    for x in (18, 58):
        pg.draw.rect(s, (40, 150, 80), (x, 44, 34, 110), border_radius=14)
        pg.draw.rect(s, (90, 200, 120), (x + 6, 52, 8, 90), border_radius=4)
    pg.draw.rect(s, (30, 34, 40), (20, 6, 70, 30), border_radius=4)
    f = pg.font.SysFont('Arial', 20, bold=True)
    s.blit(f.render('O2', True, (90, 255, 140)), (40, 9))
    return s


def make_brazier_bowl():
    s = pg.Surface((90, 60), pg.SRCALPHA)
    pg.draw.polygon(s, (60, 54, 50), [(5, 10), (85, 10), (70, 40), (20, 40)])
    pg.draw.rect(s, (40, 36, 34), (40, 40, 10, 20))
    pg.draw.ellipse(s, (255, 120, 30), (12, 4, 66, 14))
    return s


# --- sons du chapitre 5 --------------------------------------------------------
def sound_alarm_loop():
    """Klaxon d'évacuation à deux tons."""
    sr = _freq()
    dur = 1.6
    t = np.linspace(0, dur, int(sr * dur), False)
    f = np.where((t % 0.8) < 0.4, 640, 480)
    tone = np.sign(np.sin(2 * np.pi * np.cumsum(f) / sr)) * 0.35 + np.sin(2 * np.pi * np.cumsum(f * 2) / sr) * 0.15
    mono = _lowpass(tone, 4)
    return _to_sound(_loopable(_reverb(mono, sr, 0.6, 0.4)[:t.size], sr, 0.05) * 0.5)


def sound_wind_loop():
    """Blizzard : vent glacé qui siffle et gronde."""
    sr = _freq()
    rng = np.random.RandomState(66)
    dur = 6.0
    n = int(sr * dur)
    t = np.linspace(0, dur, n, False)
    noise = rng.uniform(-1, 1, n)
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * 0.23 * t) * np.sin(2 * np.pi * 0.11 * t + 1)
    low = _lowpass(noise, 40) * 3.0
    whistle = _bandpass(noise, 3, 6) * (0.4 + 0.6 * gust)
    mono = (low * gust + whistle * 0.6)
    return _to_sound(_loopable(mono / (np.abs(mono).max() + 1e-9), sr, 0.4) * 0.6)


def sound_vacuum_loop():
    """Air qui s'échappe par une brèche (sifflement violent)."""
    sr = _freq()
    rng = np.random.RandomState(67)
    dur = 3.0
    n = int(sr * dur)
    mono = _bandpass(rng.uniform(-1, 1, n), 1, 4) * (0.8 + 0.2 * np.sin(np.linspace(0, 30, n)))
    return _to_sound(_loopable(mono, sr, 0.2) * 0.6)


def sound_beep():
    sr = _freq()
    t = np.linspace(0, 0.12, int(sr * 0.12), False)
    return _to_sound(np.sin(2 * np.pi * 1300 * t) * np.exp(-t * 20) * 0.5)


def make_alien_core(frame=0, n=6):
    """Coeur du vaisseau inconnu : organe géant qui palpite, veines lumineuses."""
    k = 1 + 0.06 * math.sin(frame / n * math.tau)
    w, h = 160, 200
    s = pg.Surface((w, h), pg.SRCALPHA)
    cx, cy = w // 2, int(h * 0.48)
    rx, ry = int(58 * k), int(70 * k)
    for i in range(6, 0, -1):                                           # halo vert
        pg.draw.ellipse(s, (40, 255, 120, 18), (cx - rx - i * 6, cy - ry - i * 6, 2 * (rx + i * 6), 2 * (ry + i * 6)))
    pg.draw.ellipse(s, (90, 20, 30), (cx - rx, cy - ry, 2 * rx, 2 * ry))
    pg.draw.ellipse(s, (150, 40, 50), (cx - rx + 12, cy - ry + 10, 2 * rx - 30, 2 * ry - 40))
    r = random.Random(3)
    for _ in range(9):
        a = r.uniform(0, math.tau)
        pts = [(cx + math.cos(a) * rx * t + r.randint(-6, 6), cy + math.sin(a) * ry * t + r.randint(-6, 6))
               for t in (0.1, 0.4, 0.7, 1.0)]
        pg.draw.lines(s, (120, 255, 160), False, pts, 3)
    for x in (cx - 30, cx, cx + 30):                                    # tubes qui le relient au vaisseau
        pg.draw.line(s, (50, 56, 54), (x, cy + ry - 10), (x + r.randint(-20, 20), h), 9)
    return s


# ---------------------------------------------------------------------------
# BANDE-SON DE LA CINÉMATIQUE "arrivée sur Thalassa" (10 s, stéréo, calée sur les images)
#   0-1 s espace | 1 s allumage | 1-4.5 s poussée | 4.5-6 s entrée atmosphérique
#   6-8 s cockpit dans les nuages (turbulences) | 8-10 s survol de l'océan
# ---------------------------------------------------------------------------
def thalassa_arrival_track(sr=44100, dur=10.0):
    rng = np.random.RandomState(2024)
    n = int(sr * dur)
    t = np.arange(n) / sr
    L = np.zeros(n)
    R = np.zeros(n)

    def seg(a, b, fade=0.15):
        """enveloppe 0..1 active entre a et b (secondes), fondus doux."""
        e = np.clip((t - a) / fade, 0, 1) * np.clip((b - t) / fade, 0, 1)
        return e

    def add(sig, pan=0.0, gain=1.0):
        """pan : -1 gauche ... +1 droite (peut être un tableau qui varie)."""
        nonlocal L, R
        l = np.sqrt(np.clip((1 - pan) / 2, 0, 1))
        r = np.sqrt(np.clip((1 + pan) / 2, 0, 1))
        L += sig * l * gain
        R += sig * r * gain

    noise = rng.uniform(-1, 1, n)
    brown = np.cumsum(rng.uniform(-1, 1, n))
    brown -= _lowpass(brown, 4000)
    brown /= np.abs(brown).max() + 1e-9

    # 1. le silence de l'espace : drone très grave
    drone = np.sin(2 * np.pi * 38 * t) * 0.5 + np.sin(2 * np.pi * 57 * t) * 0.25 + brown * 0.3
    add(drone * seg(0, 6.0, 0.6) * 0.35)

    # 2. allumage des réacteurs (1.0 s) : choc sourd + montée en sifflement
    it = np.clip(t - 1.0, 0, None)
    thump = np.sin(2 * np.pi * (60 * np.exp(-it * 6) + 30) * it) * np.exp(-it * 5) * (t >= 1.0)
    whine = np.sin(2 * np.pi * np.cumsum(300 + 900 * np.clip(it / 1.2, 0, 1)) / sr) * seg(1.0, 2.6, 0.3) * 0.12
    add(thump * 1.1, pan=-0.5)
    add(whine, pan=-0.4)

    # 3. poussée : grondement des réacteurs qui enfle, le vaisseau glisse de la gauche vers le centre
    push = seg(1.05, 6.05, 0.25) * np.clip((t - 1.0) / 3.0, 0.35, 1.0)
    roar = _lowpass(noise, 18) * 2.4 + _lowpass(noise, 6) * 0.5
    hum = np.sin(2 * np.pi * 55 * t) * 0.35 + np.sin(2 * np.pi * 110.5 * t) * 0.2 + np.sin(2 * np.pi * 165 * t) * 0.08
    add(np.tanh((roar + hum) * 1.3) * push * 0.55, pan=np.clip(-0.7 + (t - 1) * 0.2, -0.7, 0.1))

    # 4. entrée dans l'atmosphère : rugissement de plasma, crépitements, souffle qui monte
    entry = seg(4.4, 6.02, 0.2) * np.clip((t - 4.4) / 1.4, 0, 1) ** 1.5
    plasma = np.tanh(_lowpass(noise, 4) * 2.5 + brown * 1.5)
    crackle = np.zeros(n)
    for _ in range(260):
        p = rng.randint(int(4.5 * sr), int(6.0 * sr))
        k = rng.randint(60, 500)
        crackle[p:p + k] += rng.uniform(-1, 1, k) * np.exp(-np.linspace(0, 7, k)) * rng.uniform(0.3, 1.0)
    rise = np.sin(2 * np.pi * np.cumsum(120 + 500 * np.clip((t - 4.4) / 1.6, 0, 1) ** 2) / sr) * 0.25
    add((plasma * 0.7 + crackle * 0.5 + rise) * entry * 0.9, pan=0.1)

    # 5. cockpit (6-8 s) : tout est étouffé, le vent hurle contre la verrière, la cabine tremble
    cab = seg(6.0, 8.0, 0.05)
    muffled = _lowpass(np.tanh(roar * 1.5), 60) * 1.6
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * 1.3 * t) * np.sin(2 * np.pi * 0.7 * t + 1.0)
    wind_l = _bandpass(noise, 3, 10) * gust
    wind_r = _bandpass(np.roll(noise, 9000), 3, 10) * (1.1 - gust)
    rattle = np.zeros(n)
    for _ in range(70):                                     # vibrations, rivets qui cliquettent
        p = rng.randint(int(6.0 * sr), int(7.95 * sr))
        k = int(sr * 0.012)
        f = rng.uniform(900, 2400)
        tt = np.arange(k) / sr
        rattle[p:p + k] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 300) * rng.uniform(0.2, 0.7)
    beep = np.zeros(n)
    for b0 in (6.35, 6.6, 7.25):                            # alarmes du tableau de bord
        k = int(sr * 0.11)
        p = int(b0 * sr)
        tt = np.arange(k) / sr
        beep[p:p + k] += np.sin(2 * np.pi * 1450 * tt) * np.minimum(1, (k - np.arange(k)) / 300) * 0.25
    add((muffled * 0.6 + rattle * 0.5 + beep) * cab)
    L += wind_l * cab * 0.35
    R += wind_r * cab * 0.35

    # 6. survol de l'océan (8-10 s) : vagues, embruns, réacteurs qui passent de gauche à droite
    sea = seg(8.0, 10.0, 0.05)
    swell = 0.5 + 0.5 * np.sin(2 * np.pi * 0.45 * t) ** 2
    waves = _lowpass(noise, 40) * 3.0 * swell + _bandpass(np.roll(noise, 30000), 2, 6) * 0.35 * swell
    crash = np.zeros(n)
    for c0 in (8.25, 9.2):                                  # vague qui se brise
        p = int(c0 * sr)
        k = min(int(sr * 0.9), n - p)
        tt = np.arange(k) / sr
        crash[p:p + k] += _lowpass(rng.uniform(-1, 1, k), 8) * np.exp(-tt * 3.5) * np.minimum(tt / 0.05, 1) * 2.0
    flyby = np.tanh(roar * 1.2 + np.sin(2 * np.pi * np.cumsum(70 - 18 * np.clip(t - 8, 0, 2) / 2) / sr) * 0.4)
    add((waves * 0.5 + crash * 0.45) * sea)
    add(flyby * sea * 0.55, pan=np.clip(-0.8 + (t - 8.0) * 0.9, -0.8, 0.9))

    # coupes nettes entre les plans (6 s et 8 s), légère réverbération d'ensemble, fondu final
    out = np.stack([L, R], axis=1)
    k = int(sr * 0.9)
    ir = _lowpass(rng.uniform(-1, 1, k), 6) * np.exp(-np.linspace(0, 6, k))
    for c in range(2):
        wet = _fft_convolve(out[:, c], ir)[:n]
        out[:, c] = out[:, c] + wet / (np.abs(wet).max() + 1e-9) * np.abs(out[:, c]).max() * 0.18
    out *= np.minimum(1, (dur - t) / 0.6)[:, None] * np.minimum(1, t / 0.3)[:, None]
    return out / (np.abs(out).max() + 1e-9) * 0.9


# ---------------------------------------------------------------------------
# FUSIL A PLASMA (v2) : arme énergétique dessinée sur la base du canon tenu à deux mains
# ---------------------------------------------------------------------------
def _glow_ellipse(surf, color, rect, layers=6, spread=6, alpha=60):
    x, y, w, h = rect
    for i in range(layers, 0, -1):
        g = pg.Surface((w + 2 * i * spread, h + 2 * i * spread), pg.SRCALPHA)
        pg.draw.ellipse(g, (*color, max(4, alpha // i)), g.get_rect())
        surf.blit(g, (x - i * spread, y - i * spread))


def make_plasma_rifle_frames(base, heat_color=(70, 210, 255)):
    """Construit les images du fusil à plasma à partir de l'image 'canon + mains' (970 x 1050).

    Renvoie [repos, tir 1, tir 2, refroidissement 1, refroidissement 2].
    heat_color : couleur des bagues (cyan = froid, orange/rouge = surchauffe).
    """
    W, H = base.get_size()
    sx, sy = W / 970, H / 1050
    S = lambda x, y: (int(x * sx), int(y * sy))
    gun = base.copy()
    # métal gris-bleu (acier traité) au lieu du bois/acier du fusil à pompe
    gun.fill((150, 165, 190, 255), special_flags=pg.BLEND_RGBA_MULT)
    gun.fill((8, 12, 22, 0), special_flags=pg.BLEND_RGB_ADD)
    over = pg.Surface((W, H), pg.SRCALPHA)
    dark, mid, edge = (26, 30, 38, 255), (58, 66, 80, 255), (120, 135, 155, 255)
    # carénage supérieur (masque l'ancien guidon) et rail
    pg.draw.polygon(over, mid, [S(420, 380), S(550, 380), S(590, 470), S(380, 470)])
    pg.draw.polygon(over, edge, [S(420, 380), S(550, 380), S(590, 470), S(380, 470)], 3)
    pg.draw.rect(over, dark, (*S(455, 350), int(60 * sx), int(36 * sy)), border_radius=6)
    # émetteur annulaire à la bouche du canon
    ex, ey, ew, eh = *S(405, 330), int(160 * sx), int(52 * sy)
    pg.draw.ellipse(over, dark, (ex, ey, ew, eh))
    pg.draw.ellipse(over, edge, (ex, ey, ew, eh), 5)
    pg.draw.ellipse(over, (*heat_color, 255), (ex + 22, ey + 10, ew - 44, eh - 20), 4)
    # bagues d'induction le long du canon (elles s'élargissent vers le bas : perspective)
    rings = [(500, 395, 610), (560, 360, 650), (640, 330, 690)]
    for y, x0, x1 in rings:
        r = pg.Rect(*S(x0, y), int((x1 - x0) * sx), int(30 * sy))
        pg.draw.rect(over, dark, r, border_radius=10)
        pg.draw.rect(over, edge, r, 3, border_radius=10)
        pg.draw.rect(over, (*heat_color, 255), r.inflate(-int(30 * sx), -int(18 * sy)), border_radius=4)
    # tubes d'énergie latéraux
    for a, b in (((392, 470), (300, 1000)), ((578, 470), (668, 1000))):
        pg.draw.line(over, dark, S(*a), S(*b), int(16 * sx))
        pg.draw.line(over, (*heat_color, 255), S(*a), S(*b), max(2, int(5 * sx)))
    # cellule d'énergie (côté droit) avec jauge
    cell = pg.Rect(*S(600, 720), int(70 * sx), int(150 * sy))
    pg.draw.rect(over, dark, cell, border_radius=8)
    pg.draw.rect(over, edge, cell, 3, border_radius=8)
    pg.draw.rect(over, (*heat_color, 255), cell.inflate(-int(26 * sx), -int(30 * sy)), border_radius=5)
    # --- détails : ailettes de refroidissement, bobinages cuivre, viseur holographique, écran latéral
    for side in (-1, 1):
        x0 = 330 if side < 0 else 600
        for i in range(7):                                   # ailettes du radiateur
            y = 485 + i * 17
            pg.draw.rect(over, dark, (*S(x0, y), int(52 * sx), max(2, int(9 * sy))))
            pg.draw.line(over, edge, S(x0, y), S(x0 + 52, y), 1)
    for y, x0, x1 in rings:                                  # bobinage cuivré autour des bagues
        for xx in range(x0 + 14, x1 - 10, 9):
            pg.draw.line(over, (176, 104, 48, 255), S(xx, y + 2), S(xx + 3, y + 28), max(1, int(2 * sx)))
    for bx, by in ((428, 392), (542, 392), (392, 462), (578, 462), (470, 455), (500, 455)):
        pg.draw.circle(over, (150, 160, 175, 255), S(bx, by), max(2, int(5 * sx)))     # vis
        pg.draw.circle(over, dark, S(bx, by), max(2, int(5 * sx)), 1)
    hs = [S(445, 300), S(525, 300), S(535, 345), S(435, 345)]                       # viseur holographique
    pg.draw.lines(over, (*heat_color, 200), True, hs, max(1, int(3 * sx)))
    pg.draw.line(over, (*heat_color, 200), S(485, 312), S(485, 334), max(1, int(2 * sx)))
    pg.draw.line(over, (*heat_color, 200), S(474, 323), S(496, 323), max(1, int(2 * sx)))
    scr = pg.Rect(*S(292, 712), int(74 * sx), int(96 * sy))                         # écran (munitions / chaleur)
    pg.draw.rect(over, (8, 14, 20, 255), scr, border_radius=6)
    pg.draw.rect(over, edge, scr, max(1, int(3 * sx)), border_radius=6)
    stripe = pg.Rect(*S(410, 905), int(150 * sx), int(26 * sy))                     # bande de danger
    pg.draw.rect(over, (210, 160, 30, 255), stripe)
    for i in range(0, stripe.width, max(4, int(18 * sx))):
        pg.draw.line(over, (20, 20, 20, 255), (stripe.x + i, stripe.bottom), (stripe.x + i + int(12 * sx), stripe.y),
                     max(2, int(6 * sx)))
    gun.blit(over, (0, 0))
    # halos lumineux (additifs)
    glow = pg.Surface((W, H), pg.SRCALPHA)
    _glow_ellipse(glow, heat_color, (ex + 20, ey + 6, ew - 40, eh - 12), 6, int(7 * sx), 70)
    for y, x0, x1 in rings:
        _glow_ellipse(glow, heat_color, (*S(x0 + 10, y), int((x1 - x0 - 20) * sx), int(30 * sy)), 4, int(5 * sx), 40)
    rest = gun.copy()
    rest.blit(glow, (0, 0))

    def flash(power):
        """éclair plasma bleu-violet + arcs électriques à la bouche du canon."""
        f = rest.copy()
        cx, cy = ex + ew // 2, ey + eh // 2
        r = int((120 + 120 * power) * sx)
        burst = pg.Surface((W, H), pg.SRCALPHA)
        for i in range(10, 0, -1):
            k = i / 10
            col = (int(120 + 100 * (1 - k)), int(90 + 150 * (1 - k)), 255, int(18 + 30 * (1 - k)))
            pg.draw.circle(burst, col, (cx, cy - int(40 * sy * power)), int(r * k))
        rr = random.Random(int(power * 10))
        for _ in range(int(7 + 6 * power)):                      # arcs électriques
            a = rr.uniform(math.pi * 1.05, math.pi * 1.95)
            pts = [(cx, cy)]
            L = rr.uniform(0.5, 1.0) * r * 1.3
            for s in range(1, 6):
                d = L * s / 5
                pts.append((cx + math.cos(a) * d + rr.randint(-14, 14), cy + math.sin(a) * d + rr.randint(-14, 14)))
            pg.draw.lines(burst, (190, 220, 255, 230), False, pts, max(2, int(4 * sx)))
            pg.draw.lines(burst, (255, 255, 255, 255), False, pts, max(1, int(1.5 * sx)))
        pg.draw.circle(burst, (240, 248, 255, 255), (cx, cy - int(30 * sy * power)), int(40 * sx * (0.6 + power)))
        f.blit(burst, (0, 0))
        return f

    def cooling(k):
        """refroidissement : les bagues pâlissent, un filet de vapeur s'échappe."""
        f = gun.copy()
        g2 = glow.copy()
        g2.fill((255, 255, 255, int(255 * k)), special_flags=pg.BLEND_RGBA_MULT)   # lueur atténuée
        f.blit(g2, (0, 0))
        steam = pg.Surface((W, H), pg.SRCALPHA)
        rr = random.Random(int(k * 100))
        for _ in range(14):
            x = ex + ew // 2 + rr.randint(-40, 40)
            y = ey - rr.randint(0, int(160 * sy))
            pg.draw.circle(steam, (200, 210, 225, rr.randint(25, 60)), (x, y), rr.randint(int(14 * sx), int(34 * sx)))
        f.blit(steam, (0, 0))
        return f

    return [rest, flash(0.6), flash(1.0), cooling(0.4), cooling(0.75)]


def sound_plasma_v2(seed=0):
    """Tir du fusil à plasma : déchirure électrique, impulsion grave, sifflement de plasma, queue réverbérée.
    (aucune onde carrée : son plus naturel, à la fois sourd et cristallin)"""
    rng = np.random.RandomState(900 + seed)
    sr = _freq()
    dur = 0.55
    n = int(sr * dur)
    t = np.arange(n) / sr
    pitch = 1 + seed * 0.04
    # 1. impulsion grave (le "coup" dans les mains)
    f = (95 * np.exp(-t * 18) + 42) * pitch
    thump = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 16)
    # 2. déchirure électrique : bruit très bref, filtré, + crépitement
    snap = _bandpass(rng.uniform(-1, 1, n), 1, 4) * np.exp(-t * 90)
    crack = rng.uniform(-1, 1, n) * (rng.uniform(0, 1, n) > 0.93) * np.exp(-t * 22) * 0.6
    # 3. sifflement de plasma : deux sinus désaccordés qui plongent, modulés en anneau
    sweep = (2400 * np.exp(-t * 11) + 260) * pitch
    tone = (np.sin(2 * np.pi * np.cumsum(sweep) / sr) + 0.6 * np.sin(2 * np.pi * np.cumsum(sweep * 1.505) / sr))
    tone *= (0.7 + 0.3 * np.sin(2 * np.pi * 63 * t)) * np.exp(-t * 9)
    # 4. bourdonnement résiduel des bobines
    hum = np.sin(2 * np.pi * 120 * t) * np.exp(-t * 5) * 0.12
    mono = np.tanh(thump * 1.4 + snap * 0.9 + crack + tone * 0.45 + hum)
    mono = _reverb(mono, sr, 0.45, 0.25, seed=seed)[:n]
    mono[-400:] *= np.linspace(1, 0, 400)
    return _to_sound(mono * 0.8)


def sound_plasma_hum():
    """Ronronnement du fusil à plasma au repos (boucle, très discret)."""
    sr = _freq()
    rng = np.random.RandomState(950)
    dur = 2.0
    t = np.arange(int(sr * dur)) / sr
    hum = np.sin(2 * np.pi * 60 * t) * 0.5 + np.sin(2 * np.pi * 120 * t) * 0.3 + np.sin(2 * np.pi * 241 * t) * 0.08
    fizz = _bandpass(rng.uniform(-1, 1, t.size), 1, 3) * 0.05 * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
    return _to_sound(_loopable(hum * 0.6 + fizz, sr, 0.1) * 0.35)


def sound_overheat():
    """Surchauffe : claquement des volets de refroidissement + jet de vapeur."""
    sr = _freq()
    rng = np.random.RandomState(960)
    dur = 1.6
    n = int(sr * dur)
    t = np.arange(n) / sr
    clack = np.zeros(n)
    for c0 in (0.0, 0.06):
        k = int(sr * 0.05)
        p = int(c0 * sr)
        tt = np.arange(k) / sr
        clack[p:p + k] += (np.sin(2 * np.pi * 900 * tt) + np.sin(2 * np.pi * 1370 * tt)) * np.exp(-tt * 120)
    steam = _bandpass(rng.uniform(-1, 1, n), 1, 5) * np.minimum(t / 0.05, 1) * np.exp(-t * 1.6)
    return _to_sound(np.tanh(clack * 0.8 + steam * 0.9) * 0.7)


# ---------------------------------------------------------------------------
# GRENADES, COUTEAU, effets cinéma
# ---------------------------------------------------------------------------
def make_grenade():
    s = pg.Surface((60, 70), pg.SRCALPHA)
    pg.draw.ellipse(s, (52, 70, 44), (8, 14, 44, 52))
    for y in (26, 38, 50):
        pg.draw.line(s, (34, 46, 30), (10, y), (50, y), 2)
    for x in (20, 30, 40):
        pg.draw.line(s, (34, 46, 30), (x, 16), (x, 64), 2)
    pg.draw.ellipse(s, (110, 140, 90), (16, 20, 12, 10))
    pg.draw.rect(s, (90, 92, 96), (22, 4, 16, 12), border_radius=3)     # tête + cuillère
    pg.draw.line(s, (150, 152, 156), (36, 8), (52, 30), 3)
    return s


def make_grenade_pickup():
    s = pg.Surface((120, 70), pg.SRCALPHA)
    g = make_grenade()
    s.blit(g, (4, 0))
    s.blit(g, (56, 0))
    return s


def make_knife():
    """Couteau de combat vu à la première personne (lame + poignée + gant)."""
    s = pg.Surface((420, 200), pg.SRCALPHA)
    blade = [(10, 92), (250, 70), (290, 92), (250, 114), (10, 100)]
    pg.draw.polygon(s, (190, 196, 204), blade)
    pg.draw.line(s, (240, 245, 250), (20, 93), (270, 84), 3)               # fil de la lame
    pg.draw.polygon(s, (120, 124, 130), blade, 2)
    pg.draw.rect(s, (60, 60, 64), (250, 70, 22, 50), border_radius=4)       # garde
    pg.draw.rect(s, (40, 36, 34), (270, 80, 110, 34), border_radius=10)     # poignée
    for x in range(282, 372, 14):
        pg.draw.line(s, (25, 22, 20), (x, 82), (x, 112), 3)
    pg.draw.ellipse(s, (110, 74, 48), (300, 60, 120, 90))                   # gant
    pg.draw.ellipse(s, (80, 52, 34), (300, 60, 120, 90), 4)
    return s


def sound_throw():
    sr = _freq()
    rng = np.random.RandomState(70)
    dur = 0.35
    t = np.arange(int(sr * dur)) / sr
    pin = np.sin(2 * np.pi * 2600 * t) * np.exp(-t * 80) * 0.4
    whoosh = _bandpass(rng.uniform(-1, 1, t.size), 2, 10) * np.sin(np.pi * np.clip((t - 0.05) / 0.28, 0, 1)) ** 2
    return _to_sound((pin + whoosh * 0.8) * 0.7)


def sound_clink(seed=0):
    sr = _freq()
    dur = 0.25
    t = np.arange(int(sr * dur)) / sr
    f = 1800 + seed * 230
    s = (np.sin(2 * np.pi * f * t) + 0.6 * np.sin(2 * np.pi * f * 2.7 * t)) * np.exp(-t * 30)
    return _to_sound(s * 0.4)


def sound_slash():
    """Coup de couteau : sifflement de lame."""
    sr = _freq()
    rng = np.random.RandomState(71)
    dur = 0.25
    t = np.arange(int(sr * dur)) / sr
    w = _bandpass(rng.uniform(-1, 1, t.size), 1, 4) * np.sin(np.pi * np.clip(t / 0.2, 0, 1)) ** 3
    ring = np.sin(2 * np.pi * 3100 * t) * np.exp(-t * 25) * 0.15
    return _to_sound((w + ring) * 0.7)


def sound_stab():
    """La lame touche : impact humide et sourd."""
    sr = _freq()
    rng = np.random.RandomState(72)
    dur = 0.3
    t = np.arange(int(sr * dur)) / sr
    thud = np.sin(2 * np.pi * (90 * np.exp(-t * 20) + 50) * t) * np.exp(-t * 18)
    wet = _lowpass(rng.uniform(-1, 1, t.size), 6) * np.exp(-t * 22) * 1.5
    return _to_sound(np.tanh((thud + wet) * 1.4) * 0.75)


# ---------------------------------------------------------------------------
# MISE EN SERVICE DU CASQUE : respiration, verrouillage, pressurisation, démarrage électronique
# ---------------------------------------------------------------------------
def sound_helmet_breath():
    """Deux respirations étouffées à l'intérieur du casque (boucle de 3,4 s)."""
    sr = _freq()
    rng = np.random.RandomState(1200)
    dur = 3.4
    n = int(sr * dur)
    t = np.arange(n) / sr
    noise = rng.uniform(-1, 1, n)
    inhale = _bandpass(noise, 3, 12) * np.clip(np.sin(np.pi * np.clip(t / 1.1, 0, 1)), 0, 1) ** 2
    ex = np.clip((t - 1.4) / 1.5, 0, 1)
    exhale = _bandpass(np.roll(noise, 5000), 5, 20) * np.sin(np.pi * ex) ** 1.5 * (t > 1.4) * 1.3
    mono = _lowpass(inhale * 0.7 + exhale, 4)
    return _to_sound(_reverb(_loopable(mono, sr, 0.15), sr, 0.25, 0.4)[:n] * 0.55)


def sound_mag_click():
    """Claquement d'un verrou magnétique du casque."""
    sr = _freq()
    dur = 0.18
    t = np.arange(int(sr * dur)) / sr
    k = (np.sin(2 * np.pi * 1700 * t) + 0.7 * np.sin(2 * np.pi * 2900 * t)) * np.exp(-t * 60)
    thump = np.sin(2 * np.pi * 120 * t) * np.exp(-t * 35) * 0.8
    return _to_sound(np.tanh((k + thump) * 1.2) * 0.6)


def sound_pressurize():
    """Pressurisation : sifflement qui monte puis se stabilise, petit 'pop' final."""
    sr = _freq()
    rng = np.random.RandomState(1201)
    dur = 1.3
    n = int(sr * dur)
    t = np.arange(n) / sr
    base = rng.uniform(-1, 1, n)
    hiss = _bandpass(base, 1, 3) * (0.4 + 0.6 * np.clip(t / 0.8, 0, 1))
    env = np.minimum(t / 0.1, 1) * np.clip((dur - t) / 0.35, 0, 1)
    pop = np.sin(2 * np.pi * 220 * np.clip(t - 1.05, 0, None)) * np.exp(-np.clip(t - 1.05, 0, None) * 40) * (t > 1.05)
    return _to_sound((hiss * env * 0.6 + pop * 0.5) * 0.7)


def sound_powerup():
    """Démarrage électronique de la visière : montée en fréquence, harmoniques, souffle."""
    sr = _freq()
    rng = np.random.RandomState(1202)
    dur = 1.4
    n = int(sr * dur)
    t = np.arange(n) / sr
    f = 90 + 1100 * (t / dur) ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / sr) + 0.35 * np.sin(2 * np.pi * np.cumsum(f * 2.01) / sr)
    air = _bandpass(rng.uniform(-1, 1, n), 2, 8) * 0.15
    env = np.minimum(t / 0.2, 1) * np.clip((dur - t) / 0.25, 0, 1)
    return _to_sound(_reverb((tone * 0.4 + air) * env, sr, 0.5, 0.3)[:n] * 0.5)


def sound_ui_blip(seed=0):
    """Bip d'interface (une ligne du journal de démarrage)."""
    sr = _freq()
    dur = 0.07
    t = np.arange(int(sr * dur)) / sr
    f = (1500, 1750, 2000, 1300)[seed % 4]
    return _to_sound(np.sin(2 * np.pi * f * t) * np.minimum(1, (dur - t) / 0.02) * np.minimum(1, t / 0.004) * 0.3)


def sound_hud_tick():
    sr = _freq()
    dur = 0.05
    t = np.arange(int(sr * dur)) / sr
    return _to_sound((np.sin(2 * np.pi * 3200 * t) + 0.5 * np.sin(2 * np.pi * 4700 * t)) * np.exp(-t * 90) * 0.35)


def sound_online_chime():
    """'SYSTEMES EN LIGNE' : arpège doux montant (mi bémol majeur), réverbéré."""
    sr = _freq()
    dur = 1.6
    n = int(sr * dur)
    t = np.arange(n) / sr
    out = np.zeros(n)
    for i, f in enumerate((622.3, 784.0, 932.3, 1244.5)):
        t0 = i * 0.11
        tt = np.clip(t - t0, 0, None)
        out += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2 * tt)) * np.exp(-tt * 3.5) * (t >= t0)
    return _to_sound(_reverb(out * 0.3, sr, 0.9, 0.4)[:n] * 0.6)


# ---------------------------------------------------------------------------
# COLMATAGE DES BRÈCHES (soudure)
# ---------------------------------------------------------------------------
BREACH_STAGES = 12


def _breach_outline():
    rng = random.Random(92)                       # même contour que make_breach
    pts = []
    for i in range(14):
        a = i / 14 * math.tau
        r = rng.randint(55, 95)
        pts.append((128 + math.cos(a) * r, 120 + math.sin(a) * r * 0.9))
    return pts


def make_breach_stages(wall, n=BREACH_STAGES):
    """Brèche qui se rebouche : une plaque soudée avance des bords vers le centre.
    Renvoie n+1 textures (0 = ouverte ... n = colmatée, cordon de soudure refroidi)."""
    base = make_breach(wall)
    pts = _breach_outline()
    cx, cy = 128, 120
    rng = np.random.RandomState(95)
    m = 0.62 + 0.18 * _noise(T, 18, rng)                                 # tôle de réparation
    plate = _surf_from_rgb(np.stack([m * 128, m * 132, m * 140], axis=-1))
    for x, y in ((40, 40), (210, 40), (40, 200), (210, 200)):
        pg.draw.circle(plate, (170, 176, 184), (x, y), 4)
    plate = plate.convert_alpha()
    out = []
    for k in range(n + 1):
        p = k / n
        surf = base.copy()
        if p > 0:
            inner = [(cx + (x - cx) * (1 - p), cy + (y - cy) * (1 - p)) for x, y in pts]
            mask = pg.Surface((T, T), pg.SRCALPHA)
            pg.draw.polygon(mask, (255, 255, 255, 255), pts)
            if p < 1:
                pg.draw.polygon(mask, (0, 0, 0, 0), inner)
            piece = plate.copy()
            piece.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
            surf.blit(piece, (0, 0))
            for j in range(1, k + 1):                                     # cordons de soudure déjà refroidis
                q = j / n
                ring = [(cx + (x - cx) * (1 - q), cy + (y - cy) * (1 - q)) for x, y in pts]
                if (j < k or p >= 1) and j % 3 == 0:
                    pg.draw.polygon(surf, (70, 66, 62), ring, 3)
                    pg.draw.polygon(surf, (120, 112, 100), ring, 1)
            pg.draw.polygon(surf, (60, 58, 56), pts, 5)                   # soudure du pourtour
            if p < 1:                                                     # front de soudure incandescent
                pg.draw.polygon(surf, (255, 120, 30), inner, 5)
                pg.draw.polygon(surf, (255, 230, 150), inner, 2)
        out.append(surf)
    return out


def sound_weld_loop():
    """Chalumeau / soudeuse à arc : grésillement crépitant + souffle de flamme + bourdonnement (boucle)."""
    sr = _freq()
    rng = np.random.RandomState(1300)
    dur = 2.0
    n = int(sr * dur)
    t = np.arange(n) / sr
    roar = _bandpass(rng.uniform(-1, 1, n), 2, 12) * (0.8 + 0.2 * np.sin(2 * np.pi * 7 * t))
    crackle = rng.uniform(-1, 1, n) * (rng.uniform(0, 1, n) > 0.985) * 1.2
    crackle = _lowpass(crackle, 2)
    buzz = (np.sin(2 * np.pi * 100 * t) * 0.3 + np.sin(2 * np.pi * 200 * t) * 0.15) * \
        (0.6 + 0.4 * (rng.uniform(0, 1, n) > 0.5))
    mono = np.tanh((roar * 0.7 + crackle + _lowpass(buzz, 3) * 0.5) * 1.2)
    return _to_sound(_loopable(mono, sr, 0.1) * 0.55)


# ---------------------------------------------------------------------------
# PORTAIL BLINDÉ, CHARGE DE DÉMOLITION, ASCENSEUR, GLACE
# ---------------------------------------------------------------------------
def make_blast_gate(lamps_on=False):
    """Portail blindé : lames d'acier épaisses, vérins hydrauliques, rivets, gyrophares, bande de danger."""
    rng = np.random.RandomState(61)
    base = 0.55 + 0.25 * _noise(T, 26, rng)
    surf = _surf_from_rgb(np.stack([base * 92, base * 96, base * 104], axis=-1))
    for i, y in enumerate(range(22, T - 50, 30)):                       # lames horizontales biseautées
        _bevel_rect(surf, (18, y, T - 36, 26), (78 + (i % 2) * 10, 82 + (i % 2) * 10, 92), light=50, dark=55, width=3)
        for x in range(30, T - 30, 26):
            pg.draw.circle(surf, (150, 156, 166), (x, y + 13), 3)
            pg.draw.circle(surf, (40, 42, 46), (x, y + 13), 3, 1)
    for x0 in (2, T - 18):                                              # vérins hydrauliques latéraux
        pg.draw.rect(surf, (40, 42, 48), (x0, 0, 16, T))
        pg.draw.rect(surf, (175, 180, 188), (x0 + 4, 30, 8, T - 90))
        pg.draw.rect(surf, (90, 94, 100), (x0 + 2, 18, 12, 16))
    for x in range(40, T - 40, 22):                                     # traces de rouille / suie
        L = rng.randint(10, 60)
        pg.draw.line(surf, (96, 62, 40), (x, 30 + rng.randint(0, 120)), (x + rng.randint(-3, 3), 30 + rng.randint(120, 190)), 2)
    _hazard_band(surf, (18, T - 46, T - 36, 30), stripe=22)
    pg.draw.rect(surf, (20, 20, 22), (18, T - 14, T - 36, 10))          # joint au sol
    for cx in (40, T - 40):                                             # gyrophares
        pg.draw.rect(surf, (30, 30, 34), (cx - 14, 2, 28, 18), border_radius=4)
        col = (255, 170, 30) if lamps_on else (110, 60, 20)
        pg.draw.ellipse(surf, col, (cx - 10, 4, 20, 14))
        if lamps_on:
            pg.draw.ellipse(surf, (255, 240, 180), (cx - 5, 6, 10, 7))
    pg.draw.rect(surf, (12, 14, 18), (T // 2 - 34, T // 2 - 18, 68, 30), border_radius=4)   # panneau d'état
    f = pg.font.SysFont('dejavusansmono,consolas,monospace', 15, bold=True)
    txt = f.render('OUVERTURE' if lamps_on else 'VERROUILLE', True, (255, 170, 40) if lamps_on else (255, 60, 50))
    surf.blit(txt, txt.get_rect(center=(T // 2, T // 2 - 3)))
    return surf.convert()


def make_demo_charge(frame=0, text='ARMEE', led=True):
    """Charge de démolition : 3 pains d'explosif, pinces magnétiques, câbles, écran, voyant, antenne."""
    s = pg.Surface((150, 120), pg.SRCALPHA)
    pg.draw.rect(s, (52, 56, 50), (8, 34, 134, 80), border_radius=8)                # plaque de fixation
    for x in (14, 128):                                                             # pinces magnétiques
        pg.draw.rect(s, (90, 96, 104), (x, 40, 10, 68), border_radius=3)
        pg.draw.rect(s, (200, 40, 30), (x + 2, 44, 6, 10))
    for i in range(3):                                                              # pains d'explosif
        x = 30 + i * 32
        pg.draw.rect(s, (176, 150, 96), (x, 46, 28, 62), border_radius=5)
        pg.draw.rect(s, (120, 100, 60), (x, 46, 28, 62), 2, border_radius=5)
        pg.draw.line(s, (90, 74, 44), (x + 3, 70), (x + 25, 70), 2)
        pg.draw.rect(s, (40, 40, 40), (x + 2, 82, 24, 6))                          # sangle
    for i, col in enumerate(((220, 40, 30), (40, 120, 220), (230, 200, 40))):        # câbles
        pts = [(46 + i * 18, 40), (40 + i * 22, 28 + i * 2), (75, 22)]
        pg.draw.lines(s, col, False, pts, 3)
    pg.draw.rect(s, (24, 26, 30), (44, 2, 62, 30), border_radius=5)                 # boîtier + écran
    pg.draw.rect(s, (6, 10, 8), (49, 7, 52, 18), border_radius=3)
    f = pg.font.SysFont('dejavusansmono,consolas,monospace', 13, bold=True)
    t = f.render(text, True, (255, 60, 40))
    s.blit(t, t.get_rect(center=(75, 16)))
    pg.draw.line(s, (60, 60, 64), (112, 10), (130, -10 + 6), 2)                     # antenne
    pg.draw.circle(s, (255, 40, 30) if led else (70, 16, 14), (128, 6), 5)          # voyant clignotant
    if led:
        g = pg.Surface((30, 30), pg.SRCALPHA)
        pg.draw.circle(g, (255, 60, 40, 90), (15, 15), 14)
        s.blit(g, (113, -9))
    return s


def make_elevator_wall(offset=0, light=0.0):
    """Paroi de la cabine d'ascenseur : cadre d'acier, grande grille, et derrière, la paroi du puits
    (roche gelée, rails, lampes) qui défile vers le haut pendant la descente."""
    if not hasattr(make_elevator_wall, 'shaft'):
        rng = np.random.RandomState(98)
        v = 0.35 + 0.4 * _noise(T, 10, rng) + 0.25 * _noise(T, 40, rng)
        shaft = _surf_from_rgb(np.stack([v * 70, v * 84, v * 100], axis=-1))
        for y in range(0, T, 64):                                         # anneaux de soutènement
            pg.draw.rect(shaft, (40, 44, 50), (0, y, T, 10))
            pg.draw.rect(shaft, (110, 116, 126), (0, y + 2, T, 2))
        for x in (40, T - 52):                                            # rails de guidage
            pg.draw.rect(shaft, (60, 64, 70), (x, 0, 12, T))
            pg.draw.rect(shaft, (150, 156, 166), (x + 3, 0, 3, T))
        pg.draw.rect(shaft, (255, 200, 120), (T // 2 - 14, 30, 28, 10))     # lampe de puits
        make_elevator_wall.shaft = shaft
    surf = pg.Surface((T, T))
    surf.fill((70, 74, 82))
    win = pg.Rect(24, 24, T - 48, 150)
    sh = make_elevator_wall.shaft
    off = int(offset) % T
    surf.blit(sh, win.topleft, (0, off, win.width, min(win.height, T - off)))
    if T - off < win.height:
        surf.blit(sh, (win.x, win.y + T - off), (0, 0, win.width, win.height - (T - off)))
    if light > 0:                                                         # lampe qui passe : éclair dans la cabine
        g = pg.Surface(win.size)
        v = int(120 * light)
        g.fill((v, int(v * 0.85), int(v * 0.6)))
        surf.blit(g, win.topleft, special_flags=pg.BLEND_ADD)
    for x in range(win.x, win.right, 18):                                # grille
        pg.draw.line(surf, (30, 32, 36), (x, win.y), (x, win.bottom), 3)
    for y in range(win.y, win.bottom, 18):
        pg.draw.line(surf, (30, 32, 36), (win.x, y), (win.right, y), 3)
    pg.draw.rect(surf, (46, 50, 56), win, 6)
    _bevel_rect(surf, (8, 186, T - 16, 60), (84, 88, 96), width=4)          # soubassement
    _hazard_band(surf, (8, 186, T - 16, 12), stripe=14)
    for x in (30, T - 30):
        pg.draw.circle(surf, (150, 156, 166), (x, 220), 4)
    return surf


def make_icicles(seed=0):
    """Stalactites de glace qui pendent du plafond."""
    rng = random.Random(900 + seed)
    w, h = 200, 180
    s = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.rect(s, (200, 225, 245, 200), (0, 0, w, 14))
    for _ in range(14):
        x = rng.randint(4, w - 12)
        L = rng.randint(30, h - 10)
        bw = rng.randint(6, 16)
        pts = [(x, 8), (x + bw, 8), (x + bw // 2 + rng.randint(-2, 2), L)]
        pg.draw.polygon(s, (190, 222, 245, 220), pts)
        pg.draw.line(s, (245, 252, 255, 240), (x + 2, 10), (x + bw // 2, L - 6), 1)
    return s


def make_ice_floor(tint, seed=31):
    """Sol gelé : glace bleutée, fissures, reflets."""
    rng = np.random.RandomState(seed)
    v = 0.7 + 0.2 * _noise(T, 8, rng) + 0.1 * _noise(T, 40, rng)
    arr = np.stack([v * 170, v * 196, v * 220], axis=-1)
    cracks = (np.abs(_noise(T, 14, rng) - 0.5) < 0.012) | (np.abs(_noise(T, 6, rng) - 0.5) < 0.008)
    arr[cracks] = np.array([235, 248, 255])
    glint = _noise(T, 60, rng) > 0.9
    arr[glint] = np.minimum(255, arr[glint] * 1.25)
    return np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8).transpose(1, 0, 2))


def sound_gate_open():
    """Portail blindé : déverrouillage, sifflement hydraulique, grondement des lames, choc final."""
    sr = _freq()
    rng = np.random.RandomState(1400)
    dur = 2.4
    n = int(sr * dur)
    t = np.arange(n) / sr
    clank = np.zeros(n)
    for c0, f in ((0.0, 160), (0.08, 240), (2.15, 90)):
        tt = np.clip(t - c0, 0, None)
        clank += (np.sin(2 * np.pi * f * tt) + 0.5 * np.sin(2 * np.pi * f * 2.7 * tt)) * np.exp(-tt * 18) * (t >= c0)
    hiss = _bandpass(rng.uniform(-1, 1, n), 1, 4) * np.clip((t - 0.1) / 0.2, 0, 1) * np.clip((2.1 - t) / 0.4, 0, 1)
    rumble = _lowpass(rng.uniform(-1, 1, n), 40) * 3 * np.clip((t - 0.2) / 0.3, 0, 1) * np.clip((2.15 - t) / 0.2, 0, 1)
    motor = np.sin(2 * np.pi * np.cumsum(70 + 20 * np.clip(t / 2, 0, 1)) / sr) * 0.3 * (t > 0.2) * (t < 2.15)
    return _to_sound(np.tanh((clank * 0.9 + hiss * 0.35 + rumble * 0.6 + motor) * 1.1) * 0.8)


def sound_elevator_loop():
    """Ascenseur de mine en descente : moteur, câbles qui grincent, cliquetis des guides (boucle)."""
    sr = _freq()
    rng = np.random.RandomState(1401)
    dur = 2.4
    n = int(sr * dur)
    t = np.arange(n) / sr
    motor = np.sin(2 * np.pi * 58 * t) * 0.4 + np.sin(2 * np.pi * 116.5 * t) * 0.2
    rattle = np.zeros(n)
    for c in np.arange(0, dur, 0.3):                                   # passage des guides
        tt = np.clip(t - c, 0, None)
        rattle += np.sin(2 * np.pi * 900 * tt) * np.exp(-tt * 70) * (t >= c) * 0.5
    creak = np.sin(2 * np.pi * np.cumsum(420 + 60 * np.sin(2 * np.pi * 0.4 * t)) / sr) * 0.06
    rumble = _lowpass(rng.uniform(-1, 1, n), 30) * 2
    return _to_sound(_loopable(np.tanh(motor + rattle + creak + rumble * 0.5) * 0.6, sr, 0.1))


def sound_gust():
    """Rafale de vent glacé : souffle qui enfle puis retombe, sifflement."""
    sr = _freq()
    rng = np.random.RandomState(1402)
    dur = 3.2
    n = int(sr * dur)
    t = np.arange(n) / sr
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.5
    roar = _lowpass(rng.uniform(-1, 1, n), 18) * 3
    whistle = _bandpass(rng.uniform(-1, 1, n), 2, 4) * (0.4 + 0.6 * env)
    return _to_sound(np.tanh((roar * 0.6 + whistle * 0.7) * env * 1.3) * 0.75)


# ---------------------------------------------------------------------------
# BOMBE (images du jeu) : écran et voyant animés
# ---------------------------------------------------------------------------
BOMB_SCREEN = (304, 115, 72, 61)          # écran noir dans les images (669 x 373)
BOMB_LED = (315, 240)
_BOMB_IMGS = {}


def bomb_image(name):
    img = _BOMB_IMGS.get(name)
    if img is None:
        try:
            img = pg.image.load(f'resources/sprites/weapon/bombe/{name}.png').convert_alpha()
        except (pg.error, FileNotFoundError):
            img = None
        _BOMB_IMGS[name] = img
    return img


def bomb_overlay(surf, scale, origin, text, led, color=(255, 60, 40)):
    """Dessine l'affichage de l'écran (texte rouge lumineux) et le voyant sur une image de bombe
    déjà mise à l'échelle (scale) et placée à 'origin' (coin haut-gauche de l'image source)."""
    ox, oy = origin
    sx, sy, sw, sh = BOMB_SCREEN
    r = pg.Rect(ox + sx * scale, oy + sy * scale, sw * scale, sh * scale)
    if r.width >= 6:
        g = pg.Surface(r.size, pg.SRCALPHA)
        g.fill((60, 8, 6, 90))
        surf.blit(g, r.topleft)
        size = max(8, int(r.height * 0.42))
        f = pg.font.SysFont('dejavusansmono,consolas,monospace', size, bold=True)
        t = f.render(text, True, color)
        if t.get_width() > r.width - 4:
            t = pg.transform.smoothscale(t, (r.width - 4, int(t.get_height() * (r.width - 4) / t.get_width())))
        surf.blit(t, t.get_rect(center=r.center))
        for y in range(r.y, r.bottom, max(2, int(3 * scale))):         # lignes de balayage
            pg.draw.line(surf, (0, 0, 0), (r.x, y), (r.right, y), 1)
    if led:
        lx, ly = ox + BOMB_LED[0] * scale, oy + BOMB_LED[1] * scale
        rad = max(2, int(14 * scale))
        g = pg.Surface((rad * 6, rad * 6), pg.SRCALPHA)
        for i in range(rad * 3, 0, -1):
            pg.draw.circle(g, (255, 120, 40, int(150 * (1 - i / (rad * 3)) ** 2)), (rad * 3, rad * 3), i)
        surf.blit(g, (lx - rad * 3, ly - rad * 3))
        pg.draw.circle(surf, (255, 210, 120), (int(lx), int(ly)), max(1, rad // 2))


# ---------------------------------------------------------------------------
# ASCENSEUR : toit de la cabine + cadran d'étage usé
# ---------------------------------------------------------------------------
def make_elevator_roof():
    """Toit de cabine (vu d'en dessous) : tôles rivetées, trappe de secours, lampe grillagée. Tableau (y, x, 3)."""
    rng = np.random.RandomState(99)
    v = 0.55 + 0.25 * _noise(T, 20, rng)
    surf = _surf_from_rgb(np.stack([v * 96, v * 100, v * 108], axis=-1))
    for c in (0, 128):
        pg.draw.line(surf, (40, 42, 48), (c, 0), (c, T), 5)
        pg.draw.line(surf, (40, 42, 48), (0, c), (T, c), 5)
    for x in range(10, T, 32):
        for y in (8, 120, 136, 248):
            pg.draw.circle(surf, (150, 156, 166), (x, y), 3)
    hatch = pg.Rect(150, 150, 90, 90)                                    # trappe de secours
    pg.draw.rect(surf, (60, 62, 68), hatch)
    _hazard_band(surf, (hatch.x, hatch.y, hatch.width, 12), stripe=12)
    pg.draw.rect(surf, (30, 30, 34), hatch, 3)
    pg.draw.rect(surf, (170, 40, 30), (hatch.centerx - 14, hatch.centery + 6, 28, 8))
    for r, col in ((40, (60, 56, 50)), (30, (255, 236, 190)), (14, (255, 255, 240))):   # lampe
        pg.draw.circle(surf, col, (64, 64), r)
    for a in range(0, 180, 30):                                          # grille de protection
        dx, dy = math.cos(math.radians(a)) * 40, math.sin(math.radians(a)) * 40
        pg.draw.line(surf, (40, 40, 44), (64 - dx, 64 - dy), (64 + dx, 64 + dy), 3)
    pg.draw.circle(surf, (40, 40, 44), (64, 64), 40, 4)
    for _ in range(12):                                                  # coulures de rouille
        x = rng.randint(0, T)
        pg.draw.line(surf, (110, 66, 36), (x, rng.randint(0, T)), (x + rng.randint(-6, 6), rng.randint(0, T)), 2)
    return np.ascontiguousarray(pg.surfarray.array3d(surf).transpose(1, 0, 2))


_DIAL = {}


def _dial_static():
    if _DIAL:
        return _DIAL
    rng = np.random.RandomState(77)
    v = 0.45 + 0.3 * _noise(T, 16, rng)
    bg = _surf_from_rgb(np.stack([v * 90, v * 84, v * 76], axis=-1))   # plaque d'acier sale
    rust = _noise(T, 9, rng)
    px = pg.surfarray.pixels3d(bg)
    m = rust > 0.62
    px[m] = (px[m] * 0.45 + np.array([120, 62, 30]) * 0.55).astype(np.uint8)
    del px
    for x, y in ((14, 14), (242, 14), (14, 242), (242, 242)):
        pg.draw.circle(bg, (140, 132, 120), (x, y), 6)
        pg.draw.line(bg, (60, 56, 50), (x - 4, y), (x + 4, y), 2)
    cx, cy, R = 128, 128, 96
    pg.draw.circle(bg, (40, 36, 32), (cx, cy), R + 10)                  # boîtier
    pg.draw.circle(bg, (196, 186, 160), (cx, cy), R)                    # cadran jauni
    stain = pg.Surface((T, T), pg.SRCALPHA)
    for _ in range(9):
        pg.draw.circle(stain, (120, 90, 50, rng.randint(30, 70)), (cx + rng.randint(-70, 70), cy + rng.randint(-70, 70)),
                       rng.randint(8, 30))
    bg.blit(stain, (0, 0))
    f = pg.font.SysFont('dejavusansmono,consolas,monospace', 15, bold=True)
    for i in range(11):                                                 # graduations : niveaux 0 à -10
        a = math.radians(210 - i * 24)
        x0, y0 = cx + math.cos(a) * (R - 6), cy - math.sin(a) * (R - 6)
        x1, y1 = cx + math.cos(a) * (R - 20), cy - math.sin(a) * (R - 20)
        if i != 7:                                                      # (une graduation arrachée)
            pg.draw.line(bg, (30, 26, 22), (x0, y0), (x1, y1), 4)
        t = f.render('0' if i == 0 else f'-{i}', True, (180, 30, 24) if i >= 8 else (34, 30, 26))
        bg.blit(t, t.get_rect(center=(cx + math.cos(a) * (R - 34), cy - math.sin(a) * (R - 34))))
        for k in range(1, 4):
            if i < 10:
                a2 = math.radians(210 - i * 24 - k * 6)
                pg.draw.line(bg, (60, 54, 46), (cx + math.cos(a2) * (R - 6), cy - math.sin(a2) * (R - 6)),
                             (cx + math.cos(a2) * (R - 13), cy - math.sin(a2) * (R - 13)), 1)
    lab = pg.font.SysFont('arial', 14, bold=True).render('NIVEAU', True, (40, 34, 28))
    bg.blit(lab, lab.get_rect(center=(cx, cy + 34)))
    pg.draw.rect(bg, (24, 22, 20), (cx - 52, cy + 48, 104, 30), border_radius=3)   # compteur mécanique
    _DIAL['bg'] = bg.convert()
    cr = pg.Surface((T, T), pg.SRCALPHA)                               # verre fissuré et sale
    pg.draw.circle(cr, (200, 220, 230, 26), (cx, cy), R)
    pts = [(cx + 30, cy - 40)]
    r2 = random.Random(5)
    for _ in range(9):
        a = r2.uniform(0, math.tau)
        L = r2.uniform(30, 95)
        x, y = pts[0]
        for s in range(4):
            a += r2.uniform(-0.4, 0.4)
            nx, ny = x + math.cos(a) * L / 4, y + math.sin(a) * L / 4
            pg.draw.line(cr, (235, 245, 250, 170), (x, y), (nx, ny), 1)
            x, y = nx, ny
    pg.draw.circle(cr, (235, 245, 250, 140), pts[0], 8, 1)
    pg.draw.line(cr, (255, 255, 255, 60), (cx - 60, cy - 60), (cx - 20, cy - 80), 6)   # reflet
    _DIAL['cracks'] = cr
    _DIAL['font'] = pg.font.SysFont('dejavusansmono,consolas,monospace', 22, bold=True)
    return _DIAL


def make_elevator_dial(depth, t, moving):
    """Cadran d'étage en mauvais état : aiguille qui tremble et accroche, compteur dont un chiffre est décalé,
    voyant qui grésille. depth en mètres (positif = vers le bas)."""
    st = _dial_static()
    surf = st['bg'].copy()
    cx, cy, R = 128, 128, 96
    level = min(10.0, depth / 110.0)
    jitter = math.sin(t * 0.031) * 0.9 + math.sin(t * 0.0137) * 1.6        # l'aiguille vibre
    if moving and int(t / 700) % 5 == 0:
        jitter -= 4                                                     # ... et accroche par moments
    a = math.radians(210 - level * 24 + jitter)
    tip = (cx + math.cos(a) * (R - 22), cy - math.sin(a) * (R - 22))
    tail = (cx - math.cos(a) * 16, cy + math.sin(a) * 16)
    pg.draw.line(surf, (20, 18, 16), tail, tip, 5)
    pg.draw.line(surf, (190, 30, 24), (cx, cy), tip, 3)
    pg.draw.circle(surf, (50, 46, 40), (cx, cy), 9)
    pg.draw.circle(surf, (150, 140, 120), (cx, cy), 4)
    d = f"{int(depth):04d}"                                           # compteur mécanique (mètres)
    f = st['font']
    for i, ch in enumerate(d):
        x = cx - 50 + i * 25
        off = 0
        if i == 2:                                                      # le chiffre abîmé roule de travers
            off = int(6 * math.sin(t * 0.01)) if moving else 4
        pg.draw.rect(surf, (230, 222, 200), (x + 2, cy + 50, 21, 26))
        g = f.render(ch, True, (24, 20, 18))
        surf.blit(g, g.get_rect(center=(x + 12, cy + 63 + off)))
    pg.draw.rect(surf, (20, 18, 16), (cx - 52, cy + 48, 104, 30), 3, border_radius=3)
    m = pg.font.SysFont('arial', 12, bold=True).render('m', True, (220, 210, 190))
    surf.blit(m, (cx + 54, cy + 64))
    lit = moving and (int(t / 120) % 4 != 0)                            # voyant "EN MOUVEMENT" qui grésille
    pg.draw.circle(surf, (255, 60, 30) if lit else (80, 20, 14), (cx + 72, cy - 74), 8)
    if lit:
        pg.draw.circle(surf, (255, 200, 160), (cx + 70, cy - 76), 3)
    surf.blit(st['cracks'], (0, 0))
    return surf


# ---------------------------------------------------------------------------
# PLAFOND GRILLAGÉ DE LA CABINE (abîmé, rouillé) + vue du puits au-dessus
# ---------------------------------------------------------------------------
def make_roof_grating():
    """Renvoie (fil (T*T,) bool, couleur du métal (T*T,3) float32, profondeur du puits (T*T,) float32).
    Grillage en losanges, poutres croisées, boulons, zones arrachées, rouille ; le centre (vu d'en dessous)
    est le haut du puits."""
    rng = np.random.RandomState(1500)
    yy, xx = np.mgrid[0:T, 0:T].astype(np.float32)
    a = (xx + yy) % 22
    b = (xx - yy) % 22
    wire = (a < 3.2) | (b < 3.2)                                         # mailles en losange
    torn = np.zeros((T, T), bool)                                        # trous arrachés dans le grillage
    for cx, cy, r in ((70, 180, 34), (190, 70, 26), (160, 200, 18)):
        d = np.hypot(xx - cx, yy - cy) + _noise(T, 12, rng).T * 14
        torn |= d < r
    wire &= ~torn
    for cx, cy, r in ((70, 180, 34), (190, 70, 26), (160, 200, 18)):   # bouts de fil tordus au bord des trous
        d = np.hypot(xx - cx, yy - cy)
        wire |= (np.abs(d - r) < 1.6) & ((a < 5) | (b < 5))
    beam = (np.abs(xx - 128) < 9) | (np.abs(yy - 128) < 9) | (xx < 10) | (xx > T - 11) | (yy < 10) | (yy > T - 11)
    solid = wire | beam
    n = _noise(T, 18, rng).T
    rust = _noise(T, 7, rng).T
    base = np.stack([np.full((T, T), 92.0), np.full((T, T), 94.0), np.full((T, T), 100.0)], -1) * (0.7 + 0.5 * n[..., None])
    rusty = np.array([128, 66, 30], np.float32) * (0.6 + 0.6 * n[..., None])
    k = np.clip((rust - 0.45) * 3, 0, 1)[..., None]
    col = base * (1 - k) + rusty * k
    col[beam] = col[beam] * 0.75 + np.array([20, 18, 16]) * 0.25
    for bx, by in ((128, 128), (10, 10), (T - 11, 10), (10, T - 11), (T - 11, T - 11), (128, 10), (128, T - 11),
                   (10, 128), (T - 11, 128)):                            # boulons
        m = np.hypot(xx - bx, yy - by) < 5
        col[m] = (160, 154, 140)
    drip = (rust > 0.7) & beam                                           # coulures sombres
    col[drip] *= 0.55
    r = np.hypot(xx - 128, yy - 128) / 128.0
    depth = (1.0 / (r + 0.06)).astype(np.float32)
    return solid.reshape(-1), col.reshape(-1, 3).astype(np.float32), depth.reshape(-1), r.reshape(-1).astype(np.float32)


def compose_shaft_roof(grating, offset, t):
    """Plafond de la cabine : grillage + puits au-dessus. offset croît pendant la descente :
    les anneaux et les lampes du puits s'éloignent vers le centre (vers le haut)."""
    solid, col, depth, r = grating
    q = depth * 0.22 + offset * 0.012
    p = q % 1.0
    ring = p < 0.2                                                      # anneaux de soutènement (larges)
    edge = (p >= 0.2) & (p < 0.26)                                      # arête éclairée de l'anneau
    lamp = (q % 3.0) < 0.14                                             # une lampe tous les 3 anneaux
    shade = np.clip(r * 2.2, 0.18, 1.0)                                 # le haut du puits se perd dans le noir
    sh = np.empty_like(col)
    sh[:] = (22, 26, 32)
    sh[ring] = (120, 128, 142)
    sh[edge] = (175, 182, 195)
    sh[lamp] = (255, 235, 175)
    sh *= shade[:, None]
    sh[lamp] = np.maximum(sh[lamp], (200, 170, 110))                    # les lampes restent vives au loin
    cable = r < 0.05                                                    # câble de traction au centre
    sh[cable] = (24, 22, 20)
    return np.where(solid[:, None], col, sh)


# ---------------------------------------------------------------------------
# SANG RÉALISTE, IMPACTS, FUMÉE, VANNES ROUILLÉES, EAU, TRÉSORS
# ---------------------------------------------------------------------------
def make_blood_splat(seed=0, size=120):
    """Éclaboussure de sang sur la visière : tache centrale irrégulière, gouttelettes projetées en étoile,
    bords plus sombres (sang qui sèche), reflet humide."""
    rng = random.Random(1700 + seed)
    s = pg.Surface((size, size), pg.SRCALPHA)
    c = size // 2
    base = rng.randint(70, 110)
    for _ in range(18):                                                # masse centrale
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, size * 0.14)
        r = rng.uniform(size * 0.08, size * 0.17)
        pg.draw.circle(s, (base + 40, 0, 4, 230), (int(c + math.cos(a) * d), int(c + math.sin(a) * d)), int(r))
    for _ in range(rng.randint(7, 12)):                                # jets en étoile
        a = rng.uniform(0, math.tau)
        L = rng.uniform(size * 0.2, size * 0.48)
        w = rng.uniform(2, 6)
        for k in range(10):
            t = k / 9
            x, y = c + math.cos(a) * L * t, c + math.sin(a) * L * t
            pg.draw.circle(s, (base + 30, 0, 3, 220), (int(x), int(y)), max(1, int(w * (1 - t * 0.7))))
        pg.draw.circle(s, (base + 30, 0, 3, 220), (int(c + math.cos(a) * L), int(c + math.sin(a) * L)), int(w * 0.9))
    for _ in range(30):                                                # gouttelettes
        a = rng.uniform(0, math.tau)
        d = rng.uniform(size * 0.2, size * 0.5)
        pg.draw.circle(s, (base + 20, 0, 2, 210), (int(c + math.cos(a) * d), int(c + math.sin(a) * d)), rng.choice((1, 1, 2, 3)))
    arr = pg.surfarray.pixels_alpha(s)                                 # bords plus sombres
    rgb = pg.surfarray.pixels3d(s)
    edge = (arr > 0) & (arr < 240)
    rgb[edge] = (rgb[edge] * 0.55).astype(np.uint8)
    del arr, rgb
    pg.draw.ellipse(s, (210, 70, 70, 120), (c - size * 0.1, c - size * 0.1, size * 0.09, size * 0.05))   # reflet
    return s


def make_bullet_hole(kind='bullet', seed=0):
    """Impact sur un mur (image compacte, bien contrastée pour rester lisible de loin) :
    métal éraflé clair, suie, lèvre arrachée, trou noir, fissures ; ou brûlure bleutée du plasma."""
    rng = random.Random(1800 + seed)
    size = 32
    s = pg.Surface((size, size), pg.SRCALPHA)
    c = size // 2
    if kind == 'plasma':
        for r in range(15, 0, -1):
            k = r / 15
            pg.draw.circle(s, (int(40 + 60 * (1 - k)), int(50 + 90 * (1 - k)), int(70 + 150 * (1 - k)), int(230 * (1 - k ** 3))), (c, c), r)
        pg.draw.circle(s, (10, 8, 12, 255), (c, c), 4)
        return s
    pg.draw.circle(s, (176, 172, 162, 200), (c, c), 14)                # métal éraflé, clair
    pg.draw.circle(s, (120, 116, 108, 230), (c, c), 10)
    pg.draw.circle(s, (36, 32, 28, 255), (c, c), 8)                    # suie
    for _ in range(rng.randint(4, 7)):                                 # fissures
        a = rng.uniform(0, math.tau)
        L = rng.uniform(8, 15)
        pg.draw.line(s, (16, 14, 12, 255), (c, c), (c + math.cos(a) * L, c + math.sin(a) * L), 1)
    pg.draw.circle(s, (220, 216, 206, 255), (c, c), 6, 2)              # lèvre de métal arrachée
    pg.draw.circle(s, (6, 5, 5, 255), (c, c), 4)                       # trou
    return s


def make_smoke_puff(size=96, seed=0, color=(150, 148, 146)):
    """Volute de fumée douce et irrégulière (plusieurs nuages superposés), pour les flammes éteintes,
    les portes, les impacts."""
    rng = random.Random(1900 + seed)
    s = pg.Surface((size, size), pg.SRCALPHA)
    for _ in range(9):
        r = rng.uniform(size * 0.15, size * 0.32)
        x = size / 2 + rng.uniform(-size * 0.18, size * 0.18)
        y = size / 2 + rng.uniform(-size * 0.18, size * 0.18)
        blob = pg.Surface((size, size), pg.SRCALPHA)
        for i in range(int(r), 0, -2):
            a = int(34 * (1 - i / r) ** 1.2)
            sh = rng.uniform(0.85, 1.05)
            pg.draw.circle(blob, (min(255, int(color[0] * sh)), min(255, int(color[1] * sh)), min(255, int(color[2] * sh)), a),
                           (int(x), int(y)), i)
        s.blit(blob, (0, 0))
    return s


def make_valve(angle=0.0, on=False, base=None):
    """Vanne à volant rouillée sur une canalisation (texture murale 256x256), le volant tourné de `angle`."""
    surf = base.copy() if base is not None else pg.Surface((T, T))
    if base is None:
        surf.fill((70, 66, 60))
    rng = random.Random(77)
    pg.draw.rect(surf, (60, 46, 34), (0, 150, T, 46))                  # canalisation horizontale rouillée
    pg.draw.rect(surf, (110, 70, 40), (0, 154, T, 8))
    pg.draw.rect(surf, (40, 30, 22), (0, 188, T, 6))
    for x in (20, T - 32):                                             # brides boulonnées
        pg.draw.rect(surf, (80, 62, 44), (x, 140, 14, 66))
        for y in (146, 196):
            pg.draw.circle(surf, (150, 120, 90), (x + 7, y), 3)
    pg.draw.rect(surf, (90, 60, 36), (T // 2 - 16, 100, 32, 60))       # tige de la vanne
    cx, cy, R = T // 2, 104, 62
    rust = (122, 70, 36)
    pg.draw.circle(surf, (40, 30, 24), (cx, cy), R + 4, 10)            # volant (jante)
    pg.draw.circle(surf, rust, (cx, cy), R, 9)
    for k in range(5):                                                 # rayons du volant
        a = angle + k * math.tau / 5
        pg.draw.line(surf, (96, 56, 30), (cx, cy), (cx + math.cos(a) * R, cy + math.sin(a) * R), 7)
        pg.draw.circle(surf, (140, 90, 50), (int(cx + math.cos(a) * R), int(cy + math.sin(a) * R)), 6)
    pg.draw.circle(surf, (70, 44, 26), (cx, cy), 14)
    pg.draw.circle(surf, (170, 130, 90), (cx, cy), 5)
    for _ in range(40):                                                # écailles de rouille, trous
        a = rng.uniform(0, math.tau)
        d = rng.uniform(R - 6, R + 4)
        pg.draw.circle(surf, rng.choice([(150, 84, 40), (70, 40, 22), (180, 110, 60)]),
                       (int(cx + math.cos(a) * d), int(cy + math.sin(a) * d)), rng.choice((1, 2, 2, 3)))
    pg.draw.rect(surf, (30, 30, 32), (cx - 30, 222, 60, 22))           # plaque d'état
    col = (60, 200, 255) if on else (255, 60, 40)
    pg.draw.circle(surf, col, (cx, 233), 6)
    for x0 in range(rng.randint(0, 40), T, 46):                        # coulures de rouille sous le tuyau
        pg.draw.line(surf, (100, 58, 30), (x0, 194), (x0 + rng.randint(-3, 3), 194 + rng.randint(10, 50)), 2)
    return surf


def make_pipe_nozzle():
    """Tuyau rouillé qui descend du plafond, terminé par une pomme d'arrosage (au-dessus du feu)."""
    s = pg.Surface((90, 180), pg.SRCALPHA)
    pg.draw.rect(s, (70, 46, 30), (36, 0, 18, 130))
    pg.draw.rect(s, (120, 76, 44), (39, 0, 5, 130))
    for y in (40, 100):
        pg.draw.rect(s, (90, 64, 44), (30, y, 30, 10))
    pg.draw.polygon(s, (80, 56, 38), [(28, 130), (62, 130), (74, 158), (16, 158)])
    pg.draw.rect(s, (50, 36, 26), (16, 156, 58, 8))
    for x in range(22, 70, 8):
        pg.draw.circle(s, (20, 16, 14), (x, 160), 2)
    return s


def make_water_frames(n=6, w=120, h=256, seed=3):
    """Jet d'eau qui tombe du tuyau et éclabousse au sol (sprite animé)."""
    rng = random.Random(seed)
    frames = []
    for f in range(n):
        s = pg.Surface((w, h), pg.SRCALPHA)
        for i in range(14):                                            # filets d'eau
            x = w // 2 + rng.randint(-26, 26)
            for y in range(6, h - 30, 4):
                k = (y + f * 13 + i * 7) % 29
                spread = (y / h) * 18
                xx = x + int(math.sin(y * 0.08 + i) * spread * 0.3)
                pg.draw.line(s, (150, 190, 220, 120 if k < 18 else 60), (xx, y), (xx, y + 3), 2)
        for _ in range(26):                                            # éclaboussures au sol
            x = w // 2 + rng.randint(-50, 50)
            y = h - rng.randint(4, 34)
            pg.draw.circle(s, (190, 220, 240, rng.randint(90, 200)), (x, y), rng.randint(1, 4))
        pg.draw.ellipse(s, (170, 200, 225, 110), (6, h - 18, w - 12, 14))
        frames.append(s)
    return frames


def sound_rusty_crank():
    """Volant rouillé qu'on force : roulement dur, crissements métalliques irréguliers, à-coups (boucle)."""
    sr = _freq()
    rng = np.random.RandomState(2000)
    dur = 1.8
    n = int(sr * dur)
    t = np.arange(n) / sr
    grind = _bandpass(rng.uniform(-1, 1, n), 3, 30) * (0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 2.2 * t)))
    squeal = np.zeros(n)
    for c0 in rng.uniform(0, dur - 0.3, 6):
        L = int(sr * rng.uniform(0.08, 0.25))
        p = int(c0 * sr)
        tt = np.arange(L) / sr
        f = rng.uniform(900, 2200) * (1 + 0.15 * np.sin(2 * np.pi * 9 * tt))
        squeal[p:p + L] += np.sin(2 * np.pi * np.cumsum(f) / sr) * np.sin(np.pi * tt / tt[-1]) * 0.35
    clunk = np.zeros(n)
    for c0 in np.arange(0.05, dur, 0.45):                              # à-coups du filetage grippé
        tt = np.clip(t - c0, 0, None)
        clunk += np.sin(2 * np.pi * 90 * tt) * np.exp(-tt * 40) * (t >= c0) * 0.8
    return _to_sound(_loopable(np.tanh((grind * 0.8 + squeal + clunk) * 1.2) * 0.7, sr, 0.08))


def sound_water_gush():
    """Eau qui jaillit du tuyau et s'écrase sur les braises (sifflement de vapeur)."""
    sr = _freq()
    rng = np.random.RandomState(2001)
    dur = 3.5
    n = int(sr * dur)
    t = np.arange(n) / sr
    gush = _lowpass(rng.uniform(-1, 1, n), 6) * 2.5 * np.clip(t / 0.2, 0, 1) * np.clip((dur - t) / 0.8, 0, 1)
    sizzle = _bandpass(rng.uniform(-1, 1, n), 1, 3) * np.exp(-t * 0.9) * 0.8
    return _to_sound(np.tanh((gush * 0.5 + sizzle) * 1.1) * 0.7)


def sound_secret():
    """Paroi secrète qui coulisse : grondement de pierre et de métal + petit carillon de découverte."""
    sr = _freq()
    rng = np.random.RandomState(2002)
    dur = 2.2
    n = int(sr * dur)
    t = np.arange(n) / sr
    grind = _lowpass(rng.uniform(-1, 1, n), 25) * 3 * np.clip((1.4 - t) / 0.3, 0, 1)
    chime = np.zeros(n)
    for i, f in enumerate((523.3, 659.3, 784.0, 1046.5)):
        t0 = 1.2 + i * 0.09
        tt = np.clip(t - t0, 0, None)
        chime += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 4) * (t >= t0) * 0.3
    return _to_sound(np.tanh(grind * 0.5 + chime) * 0.7)


# --- trésors : objets de collection dessinés -----------------------------------------------------
TREASURES = {
    'plaque':    ("PLAQUE D'IDENTITE", "Plaque du sergent L. Moreau, colonie Aethelred. Encore tiede."),
    'figurine':  ("FIGURINE DE CRISTAL MARTIEN", "Sculptee dans un cristal qui pulse doucement dans le noir."),
    'journal':   ("JOURNAL DU DR TRAC", "\"Jour 41 : les echantillons ont bouge pendant la nuit.\""),
    'medaille':  ("MEDAILLE DE LA STELLAR CORP", "Decernee pour 20 ans de service. Le ruban est tache de sang."),
    'fossile':   ("FOSSILE EXTRATERRESTRE", "Une spirale de vertebres, plus ancienne que la planete elle-meme."),
    'montre':    ("MONTRE A GOUSSET", "Gravee : \"Pour Elena, reviens-moi.\" Arretee a 3 h 14."),
    'holo':      ("HOLO-PHOTO DE FAMILLE", "Une famille sourit devant un dome. Un visage a ete rayé."),
    'crane':     ("CRANE DE CREATURE", "Trois orbites. Les dents sont encore plantees dans un casque."),
    'disque':    ("DISQUE DE DONNEES CRYPTE", "Etiquete \"PROJET OKAFOR - NE PAS OUVRIR\"."),
    'idole':     ("IDOLE DES PROFONDEURS", "Retrouvee dans la glace. Elle est froide meme pres du feu."),
    'insigne':   ("INSIGNE DE PILOTE", "Ailes d'or cabossees. Un nom presque efface : CAPT. ROSS."),
    'oeuf':      ("OEUF FOSSILISE", "Lourd, tiede, et quelque chose bouge a l'interieur."),
    'harmonica': ("HARMONICA CABOSSE", "Il joue encore une note, toujours la meme."),
    'carte':     ("CARTE STELLAIRE ANCIENNE", "Gravee sur metal. Elle montre des mondes qui n'existent pas."),
    'boussole':  ("BOUSSOLE DU CARAVANIER", "L'aiguille ne montre pas le nord. Elle montre le bunker."),
    'masque':    ("MASQUE A GAZ DU LEVIATHAN", "Le filtre est plein de dents. Humaines."),
    'poupee':    ("POUPEE DE CHIFFON", "Elle a des yeux cousus. Quelqu'un les a recousus... de l'interieur."),
    'cle':       ("CLE DU DIRECTEUR", "Chambre 13. Il n'y a jamais eu de chambre 13 dans cet asile."),
    'dent':      ("CROC DE LA REINE", "Long comme un avant-bras. Il est encore chaud."),
    'coeur':     ("COEUR DE CRISTAL", "Arrache au Devoreur. Il bat toujours, une fois par minute."),
}


def make_treasure(kind):
    """Icône 3D d'un trésor (sprite) : chaque objet a sa forme, ses couleurs et un éclat lumineux."""
    s = pg.Surface((96, 96), pg.SRCALPHA)
    c = 48
    for r in range(44, 0, -2):                                         # halo doré
        pg.draw.circle(s, (255, 210, 120, int(40 * (1 - r / 44) ** 2)), (c, c), r)
    gold, dark = (220, 180, 70), (110, 80, 30)
    if kind == 'plaque':
        pg.draw.rect(s, (190, 196, 204), (28, 30, 40, 26), border_radius=8)
        pg.draw.rect(s, (90, 96, 104), (28, 30, 40, 26), 2, border_radius=8)
        for y in (38, 44, 50):
            pg.draw.line(s, (90, 96, 104), (34, y), (60, y), 1)
        pg.draw.lines(s, (150, 156, 164), False, [(32, 30), (40, 14), (56, 14), (64, 30)], 2)
    elif kind == 'figurine':
        pg.draw.polygon(s, (120, 220, 255), [(48, 14), (64, 46), (56, 78), (40, 78), (32, 46)])
        pg.draw.polygon(s, (220, 250, 255), [(48, 14), (52, 46), (48, 74), (40, 46)])
    elif kind == 'journal':
        pg.draw.rect(s, (110, 60, 40), (26, 22, 44, 54), border_radius=3)
        pg.draw.rect(s, (230, 220, 190), (30, 26, 36, 46))
        for y in range(32, 70, 6):
            pg.draw.line(s, (80, 70, 60), (34, y), (62, y), 1)
        pg.draw.line(s, (140, 20, 20), (36, 54), (60, 64), 3)
    elif kind == 'medaille':
        pg.draw.polygon(s, (40, 60, 160), [(36, 10), (60, 10), (54, 40), (42, 40)])
        pg.draw.circle(s, gold, (48, 56), 20)
        pg.draw.circle(s, dark, (48, 56), 20, 3)
        pg.draw.polygon(s, dark, [(48, 42), (52, 54), (64, 54), (54, 61), (58, 72), (48, 65), (38, 72), (42, 61), (32, 54), (44, 54)])
    elif kind == 'fossile':
        pg.draw.ellipse(s, (150, 130, 100), (18, 26, 60, 46))
        for i in range(6):
            a = i * 1.1
            r = 18 - i * 2.6
            pg.draw.circle(s, (90, 74, 54), (int(48 + math.cos(a) * (18 - r) * 0.6), int(49 + math.sin(a) * (18 - r) * 0.5)), int(max(2, r * 0.45)), 2)
    elif kind == 'montre':
        pg.draw.circle(s, gold, (48, 54), 24)
        pg.draw.circle(s, (240, 236, 220), (48, 54), 19)
        pg.draw.line(s, (20, 20, 20), (48, 54), (48, 40), 2)
        pg.draw.line(s, (20, 20, 20), (48, 54), (58, 58), 2)
        pg.draw.circle(s, gold, (48, 26), 5, 2)
        pg.draw.line(s, (200, 220, 230), (36, 46), (44, 62), 1)         # verre fêlé
    elif kind == 'holo':
        pg.draw.rect(s, (40, 44, 50), (26, 64, 44, 10), border_radius=3)
        g = pg.Surface((40, 40), pg.SRCALPHA)
        g.fill((90, 220, 255, 90))
        for i in range(3):
            pg.draw.circle(g, (200, 250, 255, 160), (10 + i * 10, 18), 5)
        pg.draw.line(g, (255, 60, 60, 220), (24, 10), (36, 26), 2)
        s.blit(g, (28, 22))
    elif kind == 'crane':
        pg.draw.ellipse(s, (220, 210, 180), (22, 18, 52, 44))
        for x in (34, 48, 62):
            pg.draw.circle(s, (30, 20, 16), (x, 38), 6)
        pg.draw.rect(s, (220, 210, 180), (32, 56, 32, 16))
        for x in range(34, 64, 6):
            pg.draw.line(s, (60, 50, 40), (x, 58), (x, 72), 2)
    elif kind == 'disque':
        pg.draw.circle(s, (40, 44, 52), (48, 50), 26)
        pg.draw.circle(s, (160, 170, 190), (48, 50), 22, 2)
        pg.draw.circle(s, (20, 22, 26), (48, 50), 6)
        pg.draw.rect(s, (200, 40, 30), (34, 18, 28, 8))
    elif kind == 'idole':
        pg.draw.polygon(s, (60, 90, 110), [(48, 12), (66, 30), (60, 80), (36, 80), (30, 30)])
        for y in (34, 50):
            pg.draw.circle(s, (120, 255, 200), (42, y), 3)
            pg.draw.circle(s, (120, 255, 200), (54, y), 3)
        pg.draw.line(s, (180, 220, 240), (40, 64), (56, 64), 2)
    elif kind == 'insigne':
        pg.draw.polygon(s, gold, [(48, 40), (14, 30), (24, 46), (48, 52), (72, 46), (82, 30)])
        pg.draw.circle(s, (180, 40, 30), (48, 46), 8)
        pg.draw.line(s, dark, (20, 34), (44, 44), 2)
    elif kind == 'oeuf':
        pg.draw.ellipse(s, (150, 120, 90), (28, 16, 40, 60))
        pg.draw.lines(s, (90, 70, 50), False, [(36, 40), (44, 46), (40, 54), (50, 60)], 2)
        pg.draw.ellipse(s, (255, 140, 60, 140), (42, 30, 12, 18))
    elif kind == 'harmonica':
        pg.draw.rect(s, (180, 186, 194), (16, 40, 64, 20), border_radius=4)
        pg.draw.rect(s, (110, 70, 40), (16, 46, 64, 8))
        for x in range(20, 78, 6):
            pg.draw.rect(s, (30, 26, 22), (x, 48, 3, 4))
    elif kind == 'boussole':
        pg.draw.circle(s, gold, (48, 50), 24)
        pg.draw.circle(s, (230, 220, 190), (48, 50), 19)
        pg.draw.polygon(s, (200, 30, 30), [(48, 32), (53, 50), (48, 54), (43, 50)])
        pg.draw.polygon(s, (60, 60, 70), [(48, 68), (53, 50), (48, 46), (43, 50)])
    elif kind == 'masque':
        pg.draw.ellipse(s, (60, 64, 60), (22, 18, 52, 58))
        for x in (34, 62):
            pg.draw.circle(s, (150, 190, 200), (x, 40), 9)
            pg.draw.circle(s, (40, 40, 40), (x, 40), 9, 2)
        pg.draw.circle(s, (40, 42, 40), (48, 70), 12)
        for k in range(6):
            pg.draw.line(s, (230, 220, 200), (42 + k * 2, 66), (42 + k * 2, 74), 1)
    elif kind == 'poupee':
        pg.draw.circle(s, (210, 190, 160), (48, 30), 15)
        pg.draw.rect(s, (150, 60, 60), (34, 44, 28, 34), border_radius=6)
        for x in (42, 54):
            pg.draw.line(s, (20, 20, 20), (x - 4, 28), (x + 4, 32), 2)
            pg.draw.line(s, (20, 20, 20), (x - 4, 32), (x + 4, 28), 2)
        pg.draw.line(s, (110, 20, 20), (42, 38), (54, 38), 2)
    elif kind == 'cle':
        pg.draw.circle(s, (170, 120, 60), (34, 48), 13, 5)
        pg.draw.line(s, (170, 120, 60), (46, 48), (78, 48), 6)
        for x in (66, 74):
            pg.draw.line(s, (170, 120, 60), (x, 48), (x, 58), 5)
        f = pg.font.SysFont('arial', 12, bold=True)
        s.blit(f.render('13', True, (60, 30, 20)), (27, 42))
    elif kind == 'dent':
        pg.draw.polygon(s, (230, 220, 190), [(40, 12), (58, 14), (54, 50), (48, 86), (40, 50)])
        pg.draw.polygon(s, (150, 30, 30), [(40, 12), (58, 14), (56, 24), (42, 24)])
    elif kind == 'coeur':
        pg.draw.polygon(s, (200, 40, 80), [(48, 80), (20, 46), (26, 26), (40, 22), (48, 32), (56, 22), (70, 26), (76, 46)])
        pg.draw.polygon(s, (255, 150, 190), [(48, 80), (20, 46), (26, 26), (40, 22), (48, 32), (56, 22), (70, 26), (76, 46)], 2)
        pg.draw.line(s, (255, 220, 240), (32, 34), (40, 52), 2)
    else:                                                              # carte
        pg.draw.rect(s, (150, 140, 120), (18, 26, 60, 44), border_radius=3)
        for _ in range(9):
            x, y = random.randint(24, 72), random.randint(30, 66)
            pg.draw.circle(s, (240, 230, 160), (x, y), 2)
        pg.draw.lines(s, (90, 70, 40), False, [(26, 60), (40, 40), (56, 50), (70, 32)], 1)
    pg.draw.line(s, (255, 255, 255, 200), (60, 20), (66, 14), 2)          # éclat
    pg.draw.line(s, (255, 255, 255, 200), (60, 14), (66, 20), 2)
    return s


def make_secret_wall(base, seed=0):
    """Paroi d'aspect normal, mais avec d'infimes indices : joints plus marqués, éraflures, une trace de main."""
    s = base.copy()
    rng = random.Random(2100 + seed)
    pg.draw.rect(s, (20, 18, 16), (36, 16, T - 72, T - 32), 2)        # joints d'un panneau
    for _ in range(6):
        x = rng.randint(40, T - 40)
        y = rng.randint(40, T - 40)
        pg.draw.line(s, (150, 146, 140), (x, y), (x + rng.randint(-14, 14), y + rng.randint(-4, 4)), 1)
    hx, hy = T // 2 + 30, T // 2 + 10                                  # trace de main sale
    for dx, dy, r in ((0, 0, 9), (-10, -14, 3), (-4, -17, 3), (3, -17, 3), (9, -14, 3), (13, -4, 3)):
        pg.draw.circle(s, (40, 34, 28), (hx + dx, hy + dy), r)
    return s


# ---------------------------------------------------------------------------
# EXTINCTEUR, MONTRE HOLOGRAPHIQUE, SANG v3
# ---------------------------------------------------------------------------
def sound_extinguisher_loop():
    """Extincteur à poudre / CO2 : souffle puissant et sifflant, bouillonnement de détente (boucle)."""
    sr = _freq()
    rng = np.random.RandomState(2200)
    dur = 2.0
    n = int(sr * dur)
    t = np.arange(n) / sr
    noise = rng.uniform(-1, 1, n)
    blast = _bandpass(noise, 1, 5) * (0.85 + 0.15 * np.sin(2 * np.pi * 11 * t))
    rumble = _lowpass(noise, 30) * 2.2
    hiss = _bandpass(np.roll(noise, 7000), 1, 2) * 0.4
    return _to_sound(_loopable(np.tanh((blast * 0.8 + rumble * 0.5 + hiss) * 1.1) * 0.6, sr, 0.1))


def sound_extinguisher_start():
    """Gâchette : déclic + coup de pression initial."""
    sr = _freq()
    rng = np.random.RandomState(2201)
    dur = 0.35
    t = np.arange(int(sr * dur)) / sr
    click = (np.sin(2 * np.pi * 1900 * t) + np.sin(2 * np.pi * 2700 * t)) * np.exp(-t * 90) * 0.5
    puff = _bandpass(rng.uniform(-1, 1, t.size), 1, 6) * np.exp(-t * 7) * np.minimum(t / 0.01, 1)
    return _to_sound(np.tanh(click + puff * 1.2) * 0.7)


def sound_fire_out():
    """Le feu s'éteint : chuintement de vapeur qui retombe."""
    sr = _freq()
    rng = np.random.RandomState(2202)
    dur = 1.6
    t = np.arange(int(sr * dur)) / sr
    s = _bandpass(rng.uniform(-1, 1, t.size), 1, 4) * np.exp(-t * 2.2) * np.minimum(t / 0.05, 1)
    return _to_sound(s * 0.7)


def sound_holo_open():
    """Montre : déclic, servo, montée de projection holographique scintillante."""
    sr = _freq()
    dur = 1.2
    n = int(sr * dur)
    t = np.arange(n) / sr
    click = np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 120) * 0.5
    f = 300 + 1500 * np.clip((t - 0.15) / 0.8, 0, 1) ** 1.5
    sweep = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.clip((t - 0.15) / 0.1, 0, 1) * np.clip((dur - t) / 0.3, 0, 1)
    shimmer = sum(np.sin(2 * np.pi * fr * t) for fr in (1760, 2217, 2637)) * np.exp(-np.clip(t - 0.8, 0, None) * 4) \
        * (t > 0.8) * 0.15
    return _to_sound(_reverb((click + sweep * 0.25 + shimmer) * 0.8, sr, 0.6, 0.35)[:n] * 0.7)


def sound_holo_close():
    sr = _freq()
    dur = 0.6
    n = int(sr * dur)
    t = np.arange(n) / sr
    f = 1600 * np.exp(-t * 5) + 200
    s = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 4) * 0.3
    click = np.sin(2 * np.pi * 2000 * np.clip(t - 0.45, 0, None)) * np.exp(-np.clip(t - 0.45, 0, None) * 120) * (t > 0.45)
    return _to_sound((s + click * 0.4) * 0.7)


def sound_holo_hum():
    """Bourdonnement électrique de la projection (boucle discrète)."""
    sr = _freq()
    rng = np.random.RandomState(2203)
    dur = 2.0
    t = np.arange(int(sr * dur)) / sr
    hum = np.sin(2 * np.pi * 120 * t) * 0.3 + np.sin(2 * np.pi * 240 * t) * 0.15 + np.sin(2 * np.pi * 3520 * t) * 0.02
    crackle = rng.uniform(-1, 1, t.size) * (rng.uniform(0, 1, t.size) > 0.997) * 0.5
    return _to_sound(_loopable((hum + crackle) * 0.35, sr, 0.1))


def make_blood_burst(seed=0, size=128):
    """Gerbe de sang qui jaillit d'une blessure (vue de face) : masse humide et gouttes projetées, sans traits."""
    rng = random.Random(2300 + seed)
    s = pg.Surface((size, size), pg.SRCALPHA)
    c = size // 2
    for _ in range(22):                                                # masse centrale, bosselée
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, size * 0.16)
        r = rng.uniform(size * 0.06, size * 0.14)
        sh = rng.uniform(0.7, 1.0)
        pg.draw.circle(s, (int(120 * sh), 0, int(6 * sh), 235), (int(c + math.cos(a) * d), int(c + math.sin(a) * d)), int(r))
    for _ in range(46):                                                # gouttes projetées (rondes)
        a = rng.uniform(0, math.tau)
        d = rng.uniform(size * 0.18, size * 0.48)
        r = max(1, int(rng.uniform(1, 5) * (1 - d / size)))
        pg.draw.circle(s, (rng.randint(80, 130), 0, 4, 220), (int(c + math.cos(a) * d), int(c + math.sin(a) * d)), r)
    for _ in range(8):                                                 # reflets humides
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, size * 0.12)
        pg.draw.circle(s, (200, 60, 60, 140), (int(c + math.cos(a) * d - 3), int(c + math.sin(a) * d - 3)), 2)
    return s


# =============================================================================
# CHAPITRES 6 À 10 : vortex, jeep, désert, espace, asile, ruche, boss
# =============================================================================
def make_vortex_frames(color=(120, 80, 255), n=12, size=180, seed=5):
    """Portail : vortex tournoyant (bras spiralés, coeur aveuglant, halo, étincelles), animation bouclée."""
    rng = random.Random(seed)
    frames = []
    cx = cy = size // 2
    R = size * 0.46
    sparks = [(rng.uniform(0, math.tau), rng.uniform(0.3, 1.0), rng.uniform(0.6, 1.4)) for _ in range(40)]
    for f in range(n):
        s = pg.Surface((size, size), pg.SRCALPHA)
        rot = f / n * math.tau
        for r in range(int(R), 0, -2):                                      # halo
            k = r / R
            pg.draw.circle(s, (*color, int(60 * (1 - k) ** 1.5)), (cx, cy), r)
        for arm in range(5):                                               # bras de la spirale
            base = rot + arm * math.tau / 5
            pts = []
            for i in range(40):
                t = i / 39
                a = base + t * 4.2
                rr = R * (0.08 + 0.92 * t)
                pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.92))
            for i in range(len(pts) - 1):
                t = i / 39
                w = max(2, int(14 * (1 - t)))
                c = tuple(min(255, int(v * (0.6 + 0.8 * (1 - t)) + 90 * (1 - t))) for v in color)
                pg.draw.line(s, (*c, int(230 * (1 - t * 0.7))), pts[i], pts[i + 1], w)
        for r, a in ((R * 0.32, 120), (R * 0.2, 200), (R * 0.1, 255)):    # coeur
            pg.draw.circle(s, (min(255, color[0] + 120), min(255, color[1] + 140), 255, a), (cx, cy), int(r))
        for a0, d, sp in sparks:                                           # étincelles aspirées
            a = a0 - rot * sp * 2
            rr = R * ((d - f / n * 0.5) % 1.0)
            pg.draw.circle(s, (230, 230, 255, 220), (int(cx + math.cos(a) * rr), int(cy + math.sin(a) * rr)), 2)
        frames.append(s)
    return frames


def make_sandstone_wall(seed=124):
    """Grès stratifié érodé par le vent (falaises, ruines du désert)."""
    rng = np.random.RandomState(seed)
    n = _noise(T, 8, rng) * 0.5 + _noise(T, 30, rng) * 0.3 + _noise(T, 90, rng) * 0.2
    strata = 0.82 + 0.18 * np.sin(np.linspace(0, 11 * np.pi, T) + _noise(T, 4, rng)[:, 0] * 3)[None, :]
    v = (0.62 + 0.5 * n) * strata
    arr = np.stack([v * 196, v * 150, v * 102], axis=-1)
    holes = _noise(T, 40, rng) > 0.86                                      # alvéoles d'érosion
    arr[holes] *= 0.55
    return _surf_from_rgb(arr)


def make_dune_flank(seed=129):
    """Flanc de dune : sable lisse assorti au sol, rides horizontales du vent, ombre au pied."""
    rng = np.random.RandomState(seed)
    y = np.linspace(0, 1, T)[None, :]
    rip = 0.5 + 0.5 * np.sin(y * 2 * np.pi * 9 + _noise(T, 5, rng) * 2.5)
    v = (0.86 + 0.08 * rip + 0.1 * _noise(T, 26, rng)) * (1.0 - 0.28 * y ** 1.6)
    arr = np.stack([v * 200, v * 160, v * 110], axis=-1)
    arr[_noise(T, 70, rng) > 0.93] *= 0.7                                  # graviers
    return _surf_from_rgb(arr)


def make_shed_wall(seed=125):
    """Tôle ondulée décapée par le sable, rouille, rivets (bâtiments du désert)."""
    rng = np.random.RandomState(seed)
    x = np.arange(T)[:, None]
    wave = 0.75 + 0.25 * np.sin(x / T * 2 * np.pi * 14)
    n = _noise(T, 20, rng)
    v = wave * (0.75 + 0.35 * n)
    arr = np.stack([v * 150, v * 140, v * 120], axis=-1)
    rust = _noise(T, 9, rng) > 0.6
    arr[rust] = arr[rust] * 0.5 + np.array([140, 76, 36]) * 0.5
    sand = np.linspace(0, 1, T)[None, :] > 0.82                            # sable accumulé en bas
    arr[:, :][np.broadcast_to(sand, (T, T))] = arr[np.broadcast_to(sand, (T, T))] * 0.4 + np.array([196, 160, 110]) * 0.6
    surf = _surf_from_rgb(arr)
    for y in (12, 128, 244):
        for xx in range(8, T, 24):
            pg.draw.circle(surf, (170, 160, 140), (xx, y), 3)
    return surf


def make_asylum_tile(seed=126):
    """Faïence d'asile : carreaux blancs jaunis, joints noircis, fissures, traînées de crasse."""
    rng = np.random.RandomState(seed)
    v = 0.82 + 0.1 * _noise(T, 30, rng)
    arr = np.stack([v * 214, v * 206, v * 186], axis=-1)
    grime = np.clip(_noise(T, 6, rng) * 1.4 - 0.4, 0, 1) * np.linspace(0.3, 1, T)[None, :]
    arr = arr * (1 - grime[..., None] * 0.55) + np.array([60, 56, 40]) * grime[..., None] * 0.55
    surf = _surf_from_rgb(arr)
    for c in range(0, T, 32):
        pg.draw.line(surf, (70, 66, 56), (c, 0), (c, T), 2)
        pg.draw.line(surf, (70, 66, 56), (0, c), (T, c), 2)
    r = random.Random(seed)
    for _ in range(5):
        x, y = r.randint(0, T), r.randint(0, T)
        pg.draw.lines(surf, (50, 46, 40), False, [(x, y), (x + r.randint(-20, 20), y + r.randint(5, 30)),
                                                  (x + r.randint(-30, 30), y + r.randint(30, 60))], 1)
    for _ in range(3):                                                     # coulures sombres
        x = r.randint(0, T)
        pg.draw.line(surf, (90, 30, 26), (x, r.randint(0, 80)), (x + r.randint(-4, 4), r.randint(120, T)), 3)
    return surf


def make_padded_wall(seed=127):
    """Cellule capitonnée : coussins de toile sale, boutons, déchirures et taches."""
    surf = pg.Surface((T, T))
    surf.fill((160, 154, 136))
    rng = random.Random(seed)
    for gy in range(0, T, 64):
        for gx in range(0, T, 64):
            for r in range(30, 0, -3):
                c = int(150 + 40 * (1 - r / 30))
                pg.draw.ellipse(surf, (c, c - 6, c - 22), (gx + 32 - r, gy + 32 - r, r * 2, r * 2))
            pg.draw.circle(surf, (90, 84, 70), (gx, gy), 4)
    for _ in range(4):
        x, y = rng.randint(20, T - 20), rng.randint(20, T - 20)
        pg.draw.ellipse(surf, (110, 40, 30), (x, y, rng.randint(12, 40), rng.randint(8, 30)))
    pg.draw.line(surf, (60, 50, 40), (70, 90), (110, 160), 4)              # déchirure
    pg.draw.line(surf, (230, 226, 210), (72, 92), (108, 158), 1)
    return surf


def make_bone_wall(seed=128):
    """Paroi d'ossements fusionnés dans la chair (antre du Dévoreur)."""
    rng = random.Random(seed)
    surf = make_flesh(seed=128).copy()
    for _ in range(26):
        x, y = rng.randint(0, T), rng.randint(0, T)
        L = rng.randint(30, 90)
        a = rng.uniform(0, math.tau)
        ex, ey = x + math.cos(a) * L, y + math.sin(a) * L
        pg.draw.line(surf, (214, 204, 176), (x, y), (ex, ey), 9)
        pg.draw.line(surf, (240, 232, 210), (x, y), (ex, ey), 3)
        pg.draw.circle(surf, (214, 204, 176), (int(x), int(y)), 8)
        pg.draw.circle(surf, (214, 204, 176), (int(ex), int(ey)), 8)
    for _ in range(5):                                                     # crânes
        x, y = rng.randint(30, T - 30), rng.randint(30, T - 30)
        pg.draw.ellipse(surf, (220, 210, 184), (x - 16, y - 14, 32, 28))
        pg.draw.circle(surf, (30, 16, 14), (x - 6, y - 2), 5)
        pg.draw.circle(surf, (30, 16, 14), (x + 6, y - 2), 5)
    return surf


def make_sand_floor(tint=(200, 160, 110), seed=60):
    """Sol de sable : rides du vent, petites pierres. Tableau (y, x, 3)."""
    rng = np.random.RandomState(seed)
    yy, xx = np.mgrid[0:T, 0:T].astype(np.float32)
    ripples = 0.5 + 0.5 * np.sin((xx * 0.9 + yy * 0.35 + _noise(T, 6, rng).T * 40) * 0.12)
    v = 0.78 + 0.14 * ripples + 0.12 * _noise(T, 24, rng).T
    arr = np.stack([v * tint[0], v * tint[1], v * tint[2]], axis=-1)
    stones = _noise(T, 80, rng).T > 0.9
    arr[stones] *= 0.6
    return np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))


def make_tile_floor(seed=61):
    """Carrelage d'asile en damier, crasseux et taché de sang. Tableau (y, x, 3)."""
    rng = np.random.RandomState(seed)
    yy, xx = np.mgrid[0:T, 0:T]
    check = ((xx // 64) + (yy // 64)) % 2
    v = np.where(check, 0.75, 0.35) * (0.8 + 0.25 * _noise(T, 30, rng).T)
    arr = np.stack([v * 180, v * 174, v * 160], axis=-1)
    blood = _noise(T, 7, rng).T > 0.72
    arr[blood] = arr[blood] * 0.3 + np.array([90, 8, 6]) * 0.7
    grout = (xx % 64 < 2) | (yy % 64 < 2)
    arr[grout] *= 0.4
    return np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))


def make_desert_sky(w, h, seed=62):
    """Ciel du désert de sel : dégradé brûlant, soleil voilé, dunes lointaines sur 3 plans, nuages de sable.
    Largeur = w (raccordable horizontalement)."""
    s = pg.Surface((w, h))
    for y in range(h):
        k = y / h
        s.fill((int(120 + 120 * k), int(70 + 110 * k), int(60 + 70 * k)), (0, y, w, 1))
    sun = pg.Surface((300, 300), pg.SRCALPHA)
    for r in range(150, 0, -3):
        pg.draw.circle(sun, (255, 236, 200, int(120 * (1 - r / 150) ** 2)), (150, 150), r)
    pg.draw.circle(sun, (255, 248, 230), (150, 150), 22)
    s.blit(sun, (int(w * 0.7) - 150, int(h * 0.45) - 150))
    rng = random.Random(seed)
    for layer, (col, base, amp) in enumerate((((168, 122, 86), 0.70, 0.12), ((186, 138, 96), 0.80, 0.09),
                                               ((204, 156, 108), 0.90, 0.06))):
        pts = [(0, h)]
        phase = rng.uniform(0, 6)
        for x in range(0, w + 1, 8):
            t = x / w * math.tau
            y = h * (base - amp * (0.6 * math.sin(t * (2 + layer) + phase) + 0.4 * math.sin(t * (5 + layer) + phase * 2)))
            pts.append((x, y))
        pts.append((w, h))
        pg.draw.polygon(s, col, pts)
    haze = pg.Surface((w, h), pg.SRCALPHA)                                 # voile de sable en suspension
    for y in range(h):
        haze.fill((220, 170, 120, int(70 * (y / h) ** 2)), (0, y, w, 1))
    s.blit(haze, (0, 0))
    return s.convert()


def make_space_sky(w, h, seed=63):
    """Ciel de l'espace : étoiles, nébuleuse douce violette et bleue, géante gazeuse à bandes et anneau."""
    rng = np.random.RandomState(seed)
    small = (rng.rand(max(2, w // 140), max(2, h // 140), 3) * 255).astype(np.uint8)
    a = pg.surfarray.array3d(pg.transform.smoothscale(pg.surfarray.make_surface(small), (w, h))).astype(np.float32) / 255
    small2 = (rng.rand(max(2, w // 50), max(2, h // 50)) * 255).astype(np.uint8)
    b = pg.surfarray.array3d(pg.transform.smoothscale(pg.surfarray.make_surface(np.stack([small2] * 3, -1)), (w, h)))[..., 0] / 255.0
    neb = np.zeros((w, h, 3), np.float32)
    neb[..., 0] = np.clip(a[..., 0] - 0.5, 0, 1) * 110 * (0.6 + 0.4 * b)
    neb[..., 1] = np.clip(a[..., 1] - 0.62, 0, 1) * 50 * (0.6 + 0.4 * b)
    neb[..., 2] = np.clip(a[..., 2] - 0.4, 0, 1) * 150 * (0.6 + 0.4 * b)
    s = pg.surfarray.make_surface(np.clip(neb + 3, 0, 255).astype(np.uint8))
    r = random.Random(seed)
    for _ in range(w * h // 160):
        c = r.randint(80, 255)
        s.fill((c, c, min(255, c + 30)), (r.randrange(w), r.randrange(h), 1, 1))
    for _ in range(30):
        pg.draw.circle(s, (235, 235, 255), (r.randrange(w), r.randrange(h)), 1)
    gx, gy, gr = int(w * 0.3), int(h * 0.58), int(h * 0.34)                # géante gazeuse à bandes horizontales
    planet = pg.Surface((gr * 2, gr * 2), pg.SRCALPHA)
    for y in range(gr * 2):
        k = y / (gr * 2)
        band = 0.5 + 0.3 * math.sin(k * 26) + 0.2 * math.sin(k * 61 + 1)
        planet.fill((int(120 + 90 * band), int(80 + 60 * band), int(60 + 40 * band)), (0, y, gr * 2, 1))
    mask = pg.Surface((gr * 2, gr * 2), pg.SRCALPHA)
    pg.draw.circle(mask, (255, 255, 255, 255), (gr, gr), gr)
    planet.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    shade = pg.Surface((gr * 2, gr * 2), pg.SRCALPHA)                      # terminateur (côté nuit)
    for i in range(gr * 2):
        shade.fill((0, 0, 0, int(200 * max(0, (i / (gr * 2)) - 0.45) / 0.55)), (i, 0, 1, gr * 2))
    shade.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    planet.blit(shade, (0, 0))
    s.blit(planet, (gx - gr, gy - gr))
    pg.draw.ellipse(s, (200, 180, 150), (gx - gr * 1.8, gy - gr * 0.2, gr * 3.6, gr * 0.4), 2)
    return s.convert()


def make_jeep_view(view, wheel_a=0.0, susp=0.0, steer=0.0, lights=True):
    """Jeep militaire (vue 'back', 'front', 'left', 'right') : carrosserie sable cabossée, arceau, roue de
    secours, phares ; roues avec pneus crantés qui TOURNENT (wheel_a) et SUSPENSION (susp : la caisse monte
    et descend par rapport aux roues ; ressorts visibles), roues avant braquées (steer)."""
    body, dark, metal = (176, 150, 96), (98, 82, 52), (64, 66, 70)
    tire, rim = (26, 24, 22), (120, 118, 110)
    if view in ('left', 'right'):
        W, H = 300, 150
        s = pg.Surface((W, H), pg.SRCALPHA)
        flip = view == 'right'
        dy = int(susp * 10)
        wheels = [(64, 112), (236, 112)]
        for wx, wy in wheels:                                              # ressorts / amortisseurs
            for k in range(6):
                y0 = 70 + dy + k * (wy - 70 - dy) / 6
                pg.draw.line(s, (150, 150, 140), (wx - 8, y0), (wx + 8, y0 + (wy - 70 - dy) / 12), 3)
            pg.draw.line(s, metal, (wx, 66 + dy), (wx, wy), 4)
        pg.draw.polygon(s, body, [(18, 62 + dy), (282, 62 + dy), (290, 92 + dy), (10, 96 + dy)])   # caisse
        pg.draw.polygon(s, dark, [(18, 62 + dy), (282, 62 + dy), (290, 92 + dy), (10, 96 + dy)], 3)
        pg.draw.polygon(s, body, [(150, 30 + dy), (250, 30 + dy), (282, 62 + dy), (120, 62 + dy)])   # capot / pare-brise
        pg.draw.polygon(s, (120, 150, 170), [(126, 34 + dy), (150, 34 + dy), (138, 60 + dy), (120, 60 + dy)])
        pg.draw.lines(s, metal, False, [(70, 64 + dy), (78, 14 + dy), (150, 14 + dy), (156, 30 + dy)], 5)   # arceau
        pg.draw.rect(s, dark, (40, 70 + dy, 80, 6))
        for x in range(30, 280, 40):
            pg.draw.circle(s, (130, 112, 72), (x, 80 + dy), 3)
        for _ in range(6):                                                 # bosses / éraflures
            x = 30 + _ * 42
            pg.draw.line(s, (130, 110, 70), (x, 68 + dy), (x + 14, 72 + dy), 2)
        pg.draw.circle(s, (255, 230, 150) if lights else (90, 80, 60), (284, 70 + dy), 6)
        for wx, wy in wheels:                                              # roues
            pg.draw.circle(s, tire, (wx, wy), 34)
            for k in range(14):                                            # crampons qui défilent
                a = wheel_a + k * math.tau / 14
                pg.draw.line(s, (56, 52, 46), (wx + math.cos(a) * 26, wy + math.sin(a) * 26),
                             (wx + math.cos(a) * 34, wy + math.sin(a) * 34), 4)
            pg.draw.circle(s, rim, (wx, wy), 17)
            pg.draw.circle(s, (70, 68, 62), (wx, wy), 17, 3)
            for k in range(5):                                             # rayons de la jante
                a = wheel_a + k * math.tau / 5
                pg.draw.line(s, (60, 58, 52), (wx, wy), (wx + math.cos(a) * 15, wy + math.sin(a) * 15), 3)
            pg.draw.circle(s, (40, 40, 38), (wx, wy), 5)
        return pg.transform.flip(s, True, False) if flip else s
    W, H = 230, 160                                                        # vues de face / de dos
    s = pg.Surface((W, H), pg.SRCALPHA)
    dy = int(susp * 10)
    roll = steer * 6
    for wx in (40, 190):                                                   # roues vues de face (ellipses)
        off = int(steer * 10) if view == 'front' else 0
        pg.draw.ellipse(s, tire, (wx - 22 + off, 92, 44, 66))
        ph = (wheel_a % (math.tau / 8)) / (math.tau / 8)
        for k in range(5):                                                 # crampons de la bande de roulement
            y = 96 + ((k + ph) / 5) * 58
            pg.draw.line(s, (60, 56, 50), (wx - 16 + off, y), (wx + 16 + off, y), 3)
        pg.draw.line(s, (150, 150, 140), (wx, 72 + dy), (wx, 100), 4)       # amortisseur
    pts = [(14, 60 + dy - roll), (216, 60 + dy + roll), (222, 112 + dy + roll), (8, 112 + dy - roll)]
    pg.draw.polygon(s, body, pts)
    pg.draw.polygon(s, dark, pts, 3)
    if view == 'back':
        pg.draw.lines(s, metal, False, [(40, 62 + dy), (48, 10 + dy), (182, 10 + dy), (190, 62 + dy)], 6)   # arceau
        pg.draw.circle(s, tire, (115, 84 + dy), 24)                        # roue de secours
        pg.draw.circle(s, rim, (115, 84 + dy), 11)
        for x in (24, 206):
            pg.draw.rect(s, (200, 30, 24), (x - 8, 70 + dy, 16, 10))       # feux arrière
        pg.draw.rect(s, (60, 54, 40), (70, 104 + dy, 90, 8))
    else:
        pg.draw.polygon(s, (110, 140, 160), [(40, 20 + dy), (190, 20 + dy), (196, 58 + dy), (34, 58 + dy)])   # pare-brise
        pg.draw.rect(s, metal, (36, 16 + dy, 158, 6))
        for x in range(70, 165, 12):
            pg.draw.rect(s, dark, (x, 72 + dy, 6, 26))                     # calandre
        for x in (34, 196):
            pg.draw.circle(s, (255, 236, 170) if lights else (90, 80, 60), (x, 80 + dy), 13)
            pg.draw.circle(s, metal, (x, 80 + dy), 13, 3)
    return s


def make_ribcage(seed=0):
    """Squelette fossile d'une créature colossale : côtes arquées qui sortent du sable."""
    s = pg.Surface((320, 220), pg.SRCALPHA)
    rng = random.Random(800 + seed)
    for i in range(6):
        x = 30 + i * 52
        h = 200 - abs(i - 2.5) * 30
        pts = [(x, 218), (x - 10, 218 - h * 0.6), (x + 20, 218 - h), (x + 46, 218 - h * 0.7)]
        pg.draw.lines(s, (196, 184, 152), False, pts, 12)
        pg.draw.lines(s, (232, 224, 198), False, pts, 4)
    pg.draw.line(s, (196, 184, 152), (20, 214), (300, 214), 14)            # colonne vertébrale
    for x in range(26, 300, 18):
        pg.draw.circle(s, (220, 210, 180), (x, 212), 8)
    return s


def make_alien_cactus(seed=0):
    rng = random.Random(810 + seed)
    s = pg.Surface((120, 220), pg.SRCALPHA)
    pg.draw.rect(s, (60, 96, 70), (48, 30, 26, 190), border_radius=12)
    for side in (-1, 1):
        y = rng.randint(70, 130)
        x0 = 60 + side * 13
        pg.draw.line(s, (60, 96, 70), (x0, y), (x0 + side * 34, y), 16)
        pg.draw.line(s, (60, 96, 70), (x0 + side * 34, y), (x0 + side * 34, y - 46), 16)
    for _ in range(40):
        x, y = rng.randint(40, 80), rng.randint(30, 210)
        pg.draw.line(s, (220, 220, 190), (x, y), (x + rng.choice((-6, 6)), y - 3), 1)
    for _ in range(4):                                                     # fleurs pulpeuses (yeux ?)
        x, y = rng.randint(46, 76), rng.randint(26, 60)
        pg.draw.circle(s, (180, 30, 60), (x, y), 6)
        pg.draw.circle(s, (250, 220, 120), (x, y), 2)
    return s


def make_wreck(seed=0):
    """Carcasse de camion ensablée, rouillée, criblée d'impacts."""
    s = pg.Surface((300, 170), pg.SRCALPHA)
    rng = random.Random(820 + seed)
    pg.draw.polygon(s, (110, 70, 40), [(10, 150), (40, 70), (190, 64), (200, 30), (280, 34), (290, 150)])
    pg.draw.polygon(s, (60, 36, 20), [(10, 150), (40, 70), (190, 64), (200, 30), (280, 34), (290, 150)], 4)
    pg.draw.polygon(s, (30, 26, 24), [(210, 40), (270, 42), (272, 80), (206, 80)])
    for _ in range(30):
        pg.draw.circle(s, (40, 26, 18), (rng.randint(30, 280), rng.randint(70, 140)), rng.randint(2, 4))
    pg.draw.ellipse(s, (200, 160, 110), (0, 130, 300, 40))                 # sable qui recouvre le bas
    pg.draw.circle(s, (30, 28, 26), (240, 140), 26)
    return s


def make_bed(seed=0):
    """Lit d'hôpital rouillé avec sangles de contention et drap taché."""
    s = pg.Surface((260, 150), pg.SRCALPHA)
    pg.draw.rect(s, (90, 86, 80), (10, 70, 240, 12))
    for x in (16, 236):
        pg.draw.line(s, (80, 76, 70), (x, 70), (x, 146), 6)
        pg.draw.line(s, (80, 76, 70), (x, 70), (x, 20), 6)
    pg.draw.rect(s, (200, 194, 176), (14, 50, 232, 26), border_radius=6)
    pg.draw.ellipse(s, (130, 20, 16), (90, 52, 70, 20))
    for x in (70, 150, 210):
        pg.draw.rect(s, (70, 50, 30), (x, 46, 12, 34))
        pg.draw.rect(s, (160, 160, 150), (x + 2, 58, 8, 8))
    return s


def make_burrow(open_=True, frame=0, seed=0):
    """Nid / terrier : butte de chair veinée qui palpite, gueule béante à double rangée de crocs, gorge qui
    luit (lueur verdâtre au fond), bave qui coule, tentacules à ventouses qui ondulent, pustules.
    open_=False : cratère carbonisé (chair calcinée noire et craquelée, braises qui rougeoient selon frame)."""
    W, H = 260, 170
    s = pg.Surface((W, H), pg.SRCALPHA)
    rng = random.Random(830 + seed)
    t = frame / 8.0 * math.tau
    cx, cy = W // 2, 118
    if not open_:
        # cratère calciné
        pg.draw.ellipse(s, (20, 16, 14), (8, 92, W - 16, 74))
        pg.draw.ellipse(s, (34, 26, 22), (20, 96, W - 40, 62))
        pg.draw.ellipse(s, (8, 6, 6), (60, 108, W - 120, 40))
        for _ in range(26):                                               # chair calcinée, écailles noires
            x, y = rng.randint(24, W - 24), rng.randint(98, 156)
            r = rng.randint(4, 12)
            pg.draw.circle(s, rng.choice(((26, 20, 18), (44, 34, 28), (16, 12, 12))), (x, y), r)
        for _ in range(9):                                                # crocs brisés, noircis
            x, y = rng.randint(40, W - 40), rng.randint(100, 150)
            pg.draw.polygon(s, (70, 62, 52), [(x - 4, y), (x + 4, y), (x + rng.randint(-3, 3), y - rng.randint(8, 16))])
        for _ in range(14):                                               # fissures de braise
            x0, y0 = rng.randint(40, W - 40), rng.randint(104, 152)
            pts = [(x0, y0)]
            for _ in range(4):
                x0 += rng.randint(-14, 14)
                y0 += rng.randint(-5, 5)
                pts.append((x0, y0))
            heat = 0.55 + 0.45 * math.sin(t + rng.random() * 6)
            pg.draw.lines(s, (int(120 + 135 * heat), int(30 + 80 * heat), 10), False, pts, 2)
        glow = pg.Surface((W, H), pg.SRCALPHA)
        for _ in range(8):                                                # braises
            x, y = rng.randint(50, W - 50), rng.randint(106, 150)
            heat = 0.5 + 0.5 * math.sin(t * 1.3 + rng.random() * 6)
            pg.draw.circle(glow, (255, 120, 30, int(60 * heat)), (x, y), 9)
            pg.draw.circle(s, (255, int(150 + 80 * heat), 60), (x, y), 2)
        s.blit(glow, (0, 0))
        for _ in range(3):                                                # tentacules calcinés, recroquevillés
            bx = rng.randint(50, W - 50)
            pts = [(bx, 128), (bx + rng.randint(-10, 10), 112), (bx + rng.randint(-20, 20), 104)]
            pg.draw.lines(s, (24, 18, 16), False, pts, 6)
        return s
    puls = 1.0 + 0.05 * math.sin(t)
    # butte de chair
    mw, mh = int(232 * puls), int(84 * puls)
    pg.draw.ellipse(s, (40, 14, 16), (cx - mw // 2, cy - mh // 2 + 6, mw, mh))
    pg.draw.ellipse(s, (96, 36, 40), (cx - mw // 2 + 6, cy - mh // 2, mw - 12, mh - 6))
    pg.draw.ellipse(s, (130, 56, 58), (cx - mw // 2 + 26, cy - mh // 2 + 4, mw - 120, 18))
    for _ in range(16):                                                   # veines
        a = rng.uniform(0, math.tau)
        r0, r1 = 40, rng.uniform(80, 110)
        pts = []
        for k in range(5):
            r = r0 + (r1 - r0) * k / 4
            pts.append((cx + math.cos(a + 0.12 * math.sin(k * 2 + seed)) * r, cy + math.sin(a) * r * 0.34))
        pg.draw.lines(s, (60, 10, 30), False, pts, 3)
        pg.draw.lines(s, (150, 40, 80), False, pts, 1)
    for _ in range(7):                                                    # pustules jaunâtres
        a = rng.uniform(0, math.tau)
        r = rng.uniform(70, 100)
        x, y = cx + math.cos(a) * r, cy + math.sin(a) * r * 0.32
        rr = rng.randint(5, 9) + int(2 * math.sin(t + a))
        pg.draw.circle(s, (150, 140, 60), (int(x), int(y)), rr)
        pg.draw.circle(s, (230, 220, 130), (int(x) - 2, int(y) - 2), max(1, rr // 3))
    # gueule : lèvres, gorge lumineuse
    gw, gh = int(150 * puls), int(50 * puls)
    pg.draw.ellipse(s, (60, 16, 22), (cx - gw // 2 - 8, cy - gh // 2 - 4, gw + 16, gh + 8))
    pg.draw.ellipse(s, (6, 2, 4), (cx - gw // 2, cy - gh // 2, gw, gh))
    glow = pg.Surface((W, H), pg.SRCALPHA)
    gk = 0.6 + 0.4 * math.sin(t * 1.5)
    for r, a in ((40, 50), (26, 90), (14, 150)):
        pg.draw.ellipse(glow, (120, 255, 90, int(a * gk)), (cx - r, cy - r * 0.4 + 6, 2 * r, r * 0.8))
    s.blit(glow, (0, 0))
    for row, (rw, rh, ln, col) in enumerate(((gw * 0.5, gh * 0.5, 16, (232, 222, 190)), (gw * 0.36, gh * 0.34, 12, (200, 186, 150)))):
        n = 16 if row == 0 else 12
        for k in range(n):
            a = k / n * math.tau
            x, y = cx + math.cos(a) * rw, cy + math.sin(a) * rh
            tx, ty = cx + math.cos(a) * (rw - ln * 0.9), cy + math.sin(a) * (rh - ln * 0.35)
            nx, ny = -math.sin(a) * 4, math.cos(a) * 2
            pg.draw.polygon(s, col, [(x - nx, y - ny), (x + nx, y + ny), (tx, ty)])
    for k in range(5):                                                    # bave qui coule
        x = cx - gw * 0.35 + k * gw * 0.18
        ln = 8 + int(10 * (0.5 + 0.5 * math.sin(t + k * 1.7)))
        pg.draw.line(s, (170, 200, 120), (x, cy + gh * 0.36), (x, cy + gh * 0.36 + ln), 3)
        pg.draw.circle(s, (190, 220, 140), (int(x), int(cy + gh * 0.36 + ln)), 3)
    # tentacules à ventouses
    for k in range(5):
        a = math.pi + (k + 0.5) / 5 * math.pi
        bx, by = cx + math.cos(a) * gw * 0.42, cy + math.sin(a) * gh * 0.4
        sway = math.sin(t + k * 1.3) * 22
        pts = []
        for j in range(7):
            u = j / 6
            pts.append((bx + sway * u * u + math.cos(a) * 18 * u, by - 88 * u + math.sin(t * 2 + k + u * 4) * 4 * u))
        for j in range(len(pts) - 1):
            w = int(12 - j * 1.5)
            pg.draw.line(s, (90, 24, 40), pts[j], pts[j + 1], w + 3)
            pg.draw.line(s, (170, 60, 80), pts[j], pts[j + 1], max(2, w))
            if j % 2 == 0:
                pg.draw.circle(s, (230, 160, 160), (int(pts[j][0] + 3), int(pts[j][1])), max(1, w // 3))
    return s


def make_egg_frames(n=6):
    """Oeuf de la ruche : membrane translucide, embryon qui remue, veines qui pulsent."""
    frames = []
    for f in range(n):
        k = 1 + 0.05 * math.sin(f / n * math.tau)
        s = pg.Surface((110, 150), pg.SRCALPHA)
        w, h = int(80 * k), int(120 * k)
        pg.draw.ellipse(s, (120, 150, 80, 230), (55 - w // 2, 145 - h, w, h))
        pg.draw.ellipse(s, (200, 220, 140, 120), (55 - w // 3, 150 - h, w // 2, h // 3))
        cx = 55 + int(4 * math.sin(f))
        pg.draw.ellipse(s, (60, 30, 40), (cx - 20, 80, 40, 44))             # embryon
        pg.draw.circle(s, (255, 200, 80), (cx + 6, 94), 3)
        for v in range(5):
            pg.draw.line(s, (70, 110, 50), (55, 145), (55 + (v - 2) * 18, 145 - h + 20), 2)
        pg.draw.ellipse(s, (60, 40, 30), (10, 136, 90, 14))
        frames.append(s)
    return frames


def sound_jeep_loop():
    """Moteur de jeep (boucle) : gros bicylindre qui tourne, échappement, cliquetis."""
    sr = _freq()
    rng = np.random.RandomState(2400)
    dur = 1.0
    n = int(sr * dur)
    t = np.arange(n) / sr
    f = 46.0
    pulses = np.sin(2 * np.pi * f * t) ** 7
    rumble = _lowpass(rng.uniform(-1, 1, n), 20) * 1.5
    body = np.sin(2 * np.pi * f * 2 * t) * 0.25 + np.sin(2 * np.pi * f * 3.02 * t) * 0.12
    return _to_sound(_loopable(np.tanh((pulses * 1.2 + rumble * 0.5 + body) * 1.3) * 0.6, sr, 0.05))


def sound_portal_whoosh():
    """Traversée d'un vortex : aspiration montante, déchirure, écho."""
    sr = _freq()
    rng = np.random.RandomState(2401)
    dur = 1.2
    n = int(sr * dur)
    t = np.arange(n) / sr
    f = 120 + 1600 * (t / dur) ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.sin(np.pi * t / dur) * 0.4
    wind = _bandpass(rng.uniform(-1, 1, n), 1, 6) * np.sin(np.pi * np.clip(t / 0.9, 0, 1)) ** 2
    return _to_sound(_reverb(tone + wind * 0.8, sr, 1.0, 0.4)[:n] * 0.7)


def sound_portal_hum():
    """Grondement grave et tournoyant d'un vortex (boucle, volume selon la distance)."""
    sr = _freq()
    rng = np.random.RandomState(2402)
    dur = 2.0
    t = np.arange(int(sr * dur)) / sr
    hum = np.sin(2 * np.pi * 55 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 2 * t)) + np.sin(2 * np.pi * 110.7 * t) * 0.3
    sh = _bandpass(rng.uniform(-1, 1, t.size), 2, 8) * (0.5 + 0.5 * np.sin(2 * np.pi * 4 * t)) * 0.3
    return _to_sound(_loopable((hum + sh) * 0.4, sr, 0.1))


def sound_boss_roar():
    """Rugissement du Dévoreur : très grave, déchiré, avec infrasons et réverbération de caverne."""
    sr = _freq()
    rng = np.random.RandomState(2403)
    dur = 3.0
    n = int(sr * dur)
    t = np.arange(n) / sr
    f0 = 48 * (1 + 0.5 * np.sin(np.pi * np.clip(t / 2.2, 0, 1)))
    v = _voice(f0, sr, [(300, 120, 1.0), (620, 180, 0.6), (1900, 400, 0.2)], harmonics=40, breath=0.8, rng=rng)
    growl = np.sin(2 * np.pi * np.cumsum(np.full(n, 23.0)) / sr)
    v = np.tanh(v * (3 + 2 * growl))
    env = np.minimum(t / 0.3, 1) * np.clip((dur - t) / 0.8, 0, 1)
    sub = np.sin(2 * np.pi * 28 * t) * env * 0.8
    return _to_sound(_reverb(v * env * 0.7 + sub, sr, 2.5, 0.5)[:n] * 0.9)


def make_seal_fragment():
    """Fragment du sceau (asile) : éclat d'obsidienne gravé d'une rune rouge qui luit."""
    s = pg.Surface((70, 110), pg.SRCALPHA)
    for r in range(34, 0, -2):
        pg.draw.circle(s, (255, 40, 30, int(50 * (1 - r / 34) ** 2)), (35, 55), r)
    pts = [(35, 6), (58, 40), (50, 100), (20, 104), (12, 44)]
    pg.draw.polygon(s, (24, 18, 26), pts)
    pg.draw.polygon(s, (90, 60, 90), pts, 2)
    rune = [(35, 30), (35, 80), (24, 52), (46, 52), (35, 30), (26, 72), (44, 72)]
    pg.draw.lines(s, (255, 70, 40), False, rune, 3)
    pg.draw.lines(s, (255, 200, 150), False, rune, 1)
    return s


def make_nav_core():
    """Noyau de navigation (épave) : sphère de données dans une cage, anneaux lumineux."""
    s = pg.Surface((90, 110), pg.SRCALPHA)
    for r in range(40, 0, -2):
        pg.draw.circle(s, (80, 200, 255, int(50 * (1 - r / 40) ** 2)), (45, 50), r)
    pg.draw.circle(s, (40, 120, 200), (45, 50), 22)
    pg.draw.circle(s, (180, 240, 255), (40, 44), 8)
    pg.draw.ellipse(s, (120, 220, 255), (14, 42, 62, 16), 2)
    pg.draw.ellipse(s, (120, 220, 255), (37, 20, 16, 60), 2)
    for x in (18, 72):
        pg.draw.line(s, (90, 96, 104), (x, 18), (x, 96), 4)
    pg.draw.rect(s, (60, 64, 70), (14, 94, 62, 12), border_radius=3)
    return s


# =============================================================================
#  GÉNÉRATEUR À TUBES (centrales du désert) : éteint / démarrage / en marche
# =============================================================================
def make_generator_frame(on, frame=0, fill=1.0, w=180, h=250):
    """Générateur : socle à bandes de danger, carter de turbine cylindrique, 3 tubes de verre.
    Éteint : tubes sombres, fond de liquide croupi, voyant rouge.
    En marche : liquide bleu lumineux, anneaux de lumière et bulles qui MONTENT dans les tubes
    (frame = position de l'animation), fentes du carter bleues, halo. fill = remplissage au démarrage."""
    rng = random.Random(31)
    s = pg.Surface((w, h), pg.SRCALPHA)
    t = frame / 12.0
    tubes = [(30, 26), (77, 26), (124, 26)]          # x, largeur
    ty0, ty1 = 26, 128                                 # haut / bas des tubes
    # halo bleu derrière (en marche)
    if on:
        halo = pg.Surface((w, h), pg.SRCALPHA)
        for r, a in ((95, 18), (70, 26), (48, 34)):
            pg.draw.ellipse(halo, (60, 140, 255, int(a * fill)), (w / 2 - r, 80 - r * 0.8, 2 * r, 1.6 * r))
        s.blit(halo, (0, 0))
    # chapeau supérieur
    pg.draw.rect(s, (36, 38, 42), (18, 10, w - 36, 18), border_radius=4)
    pg.draw.rect(s, (86, 90, 98), (18, 10, w - 36, 4), border_radius=4)
    for x in range(26, w - 26, 16):
        pg.draw.circle(s, (120, 124, 130), (x, 20), 2)
    # tubes
    for x, tw in tubes:
        glass = pg.Surface((tw, ty1 - ty0), pg.SRCALPHA)
        gh = ty1 - ty0
        if on:
            lvl = int(gh * (1 - fill))
            for y in range(lvl, gh):
                k = y / gh
                c = (int(40 + 60 * (1 - k)), int(120 + 80 * (1 - k)), 255, 235)
                pg.draw.line(glass, c, (0, y), (tw - 1, y))
            # anneaux de lumière qui montent
            for i in range(3):
                yy = int(gh - ((t + i / 3 + x * 0.01) % 1.0) * gh)
                if yy >= lvl:
                    band = pg.Surface((tw, 9), pg.SRCALPHA)
                    for j in range(9):
                        a = int(230 * (1 - abs(j - 4) / 4.5))
                        pg.draw.line(band, (200, 240, 255, a), (0, j), (tw - 1, j))
                    glass.blit(band, (0, yy - 4))
            # bulles qui montent
            for i in range(7):
                bx = 4 + (i * 7 + x) % (tw - 8)
                by = int(gh - ((t * (1.3 + (i % 3) * 0.4) + i * 0.17) % 1.0) * gh)
                if by > lvl + 2:
                    pg.draw.circle(glass, (225, 245, 255, 220), (bx, by), 1 + i % 3)
        else:
            for y in range(gh):
                k = y / gh
                c = (20, 28 + int(10 * k), 36 + int(12 * k), 210)
                pg.draw.line(glass, c, (0, y), (tw - 1, y))
            murk = int(gh * 0.78)                       # fond de liquide croupi
            pg.draw.rect(glass, (18, 50, 46, 230), (0, murk, tw, gh - murk))
            pg.draw.line(glass, (40, 90, 80, 230), (0, murk), (tw, murk))
        # reflets du verre
        pg.draw.line(glass, (255, 255, 255, 90), (4, 2), (4, gh - 3), 2)
        pg.draw.line(glass, (255, 255, 255, 40), (tw - 6, 2), (tw - 6, gh - 3), 1)
        s.blit(glass, (x, ty0))
        pg.draw.rect(s, (60, 64, 70), (x - 2, ty0, tw + 4, ty1 - ty0), 2)
        for yy in (ty0 + 30, ty0 + 66):                 # colliers de serrage
            pg.draw.rect(s, (70, 72, 80), (x - 3, yy, tw + 6, 5))
            pg.draw.rect(s, (130, 132, 140), (x - 3, yy, tw + 6, 1))
    # carter de turbine (cylindre horizontal ombré)
    by0, by1 = 128, 206
    for y in range(by0, by1):
        k = (y - by0) / (by1 - by0)
        v = int(40 + 70 * math.sin(k * math.pi) ** 1.5)
        pg.draw.line(s, (v, v + 3, v + 8), (10, y), (w - 11, y))
    for x in range(18, w - 14, 12):                     # nervures
        pg.draw.line(s, (26, 28, 32), (x, by0 + 3), (x, by1 - 3), 2)
    for i in range(4):                                  # fentes de refroidissement
        yy = by0 + 16 + i * 14
        col = (90, 190, 255) if on else (24, 26, 30)
        if on:
            a = 0.6 + 0.4 * math.sin(t * math.tau + i)
            col = (int(70 + 60 * a), int(150 + 70 * a), 255)
        pg.draw.rect(s, (12, 12, 14), (34, yy - 1, w - 68, 6), border_radius=2)
        pg.draw.rect(s, col, (36, yy, w - 72, 4), border_radius=2)
    pg.draw.rect(s, (20, 20, 22), (10, by0, w - 20, by1 - by0), 2)
    # rouille
    for _ in range(10):
        pg.draw.ellipse(s, (96, 52, 26, 160), (rng.randint(14, w - 30), rng.randint(by0 + 4, by1 - 12),
                                               rng.randint(5, 14), rng.randint(3, 8)))
    # panneau de commande
    pg.draw.rect(s, (24, 26, 30), (w - 54, by0 + 8, 38, 28), border_radius=3)
    for i in range(3):
        lit = (on and i > 0) or (not on and i == 0)
        col = [(255, 50, 40), (255, 170, 40), (60, 255, 120)][i]
        pg.draw.circle(s, col if lit else tuple(c // 5 for c in col), (w - 46 + i * 11, by0 + 16), 3)
    pg.draw.rect(s, (12, 40, 60) if on else (10, 12, 14), (w - 50, by0 + 24, 30, 8))
    if on:
        for i in range(5):
            hh = 2 + int(5 * abs(math.sin(t * math.tau * 2 + i)))
            pg.draw.rect(s, (110, 220, 255), (w - 48 + i * 6, by0 + 32 - hh, 4, hh))
    # socle à bandes de danger
    pg.draw.rect(s, (30, 30, 32), (4, 206, w - 8, 40))
    _hazard_band(s, pg.Rect(8, 210, w - 16, 12), stripe=12)
    for x in range(16, w - 16, 22):                     # grilles d'aération
        pg.draw.rect(s, (14, 14, 16), (x, 228, 14, 12))
        for yy in range(230, 240, 3):
            pg.draw.line(s, (60, 62, 66), (x + 1, yy), (x + 12, yy))
    # câbles qui partent au sol
    for x0, x1 in ((20, 2), (w - 22, w - 2)):
        pg.draw.line(s, (16, 16, 18), (x0, 236), (x1, h - 2), 6)
    return s


def make_generator_frames():
    """Images du générateur : 'off', 'start' (remplissage 0..1 en 6 étapes), 'on' (12 images animées)."""
    return {'off': make_generator_frame(False),
            'start': [make_generator_frame(True, i, (i + 1) / 6) for i in range(6)],
            'on': [make_generator_frame(True, i) for i in range(12)]}


def make_lift_side(seed=130):
    """Flanc de plateforme d'ascenseur : acier épais, bande de danger en haut, rivets, coulures d'huile."""
    rng = random.Random(seed)
    s = pg.Surface((T, T))
    for y in range(T):
        v = 66 + int(10 * math.sin(y * 0.4)) + rng.randint(-4, 4)
        pg.draw.line(s, (v, v + 2, v + 6), (0, y), (T, y))
    _hazard_band(s, pg.Rect(0, 0, T, T // 6), stripe=T // 10)
    pg.draw.rect(s, (24, 24, 26), (0, T // 6, T, 6))
    for x in range(T // 16, T, T // 8):
        for y in (T // 3, T - T // 8):
            pg.draw.circle(s, (30, 30, 32), (x + 1, y + 1), 5)
            pg.draw.circle(s, (140, 142, 150), (x, y), 5)
    for _ in range(6):
        x = rng.randint(0, T - 8)
        pg.draw.line(s, (36, 32, 26), (x, T // 6 + 6), (x + rng.randint(-3, 3), T // 6 + rng.randint(30, 120)), 3)
    pg.draw.rect(s, (20, 20, 22), (0, T - 10, T, 10))
    return s.convert()


def make_starfield(w, h, seed=77):
    """Champ d'étoiles (sous l'épave, dans le vide) : fond noir bleuté, voile de nébuleuse très doux,
    étoiles de tailles et de couleurs variées (raccordable horizontalement)."""
    rng = random.Random(seed)
    s = pg.Surface((w, h))
    for y in range(h):
        k = y / h
        s.fill((int(3 + 5 * (1 - k)), int(3 + 4 * (1 - k)), int(10 + 14 * (1 - k))), (0, y, w, 1))
    neb = pg.Surface((w, h), pg.SRCALPHA)
    for _ in range(22):
        x, y = rng.uniform(0, w), rng.uniform(0, h * 0.7)
        r = rng.uniform(40, 130)
        col = rng.choice(((70, 40, 120), (30, 60, 120), (100, 40, 70)))
        for i in range(4):
            rr = r * (1 - i * 0.22)
            for dx in (-w, 0, w):
                pg.draw.ellipse(neb, (*col, 6), (x + dx - rr, y - rr * 0.5, 2 * rr, rr))
    s.blit(neb, (0, 0))
    for _ in range(int(w * h / 260)):
        x, y = rng.randrange(w), rng.randrange(h)
        b = rng.random()
        col = rng.choice(((255, 255, 255), (200, 220, 255), (255, 230, 200), (180, 200, 255)))
        v = 0.25 + 0.75 * b * b
        c = tuple(int(cc * v) for cc in col)
        if b > 0.93:
            pg.draw.circle(s, c, (x, y), 2)
            pg.draw.line(s, tuple(cc // 3 for cc in c), (x - 4, y), (x + 4, y))
            pg.draw.line(s, tuple(cc // 3 for cc in c), (x, y - 4), (x, y + 4))
        else:
            s.set_at((x, y), c)
    return s


# =============================================================================
#  BORNE O2 DÉTAILLÉE + ACCESSOIRES DE DÉCOR (caisses, terminaux, tuyauteries)
# =============================================================================
def _cylinder(s, rect, base, hl=60, sh=55):
    """Cylindre vertical ombré (reflet à gauche, ombre à droite)."""
    x, y, w, h = rect
    for i in range(w):
        k = i / max(1, w - 1)
        f = 0.55 + 0.75 * math.sin(k * math.pi) ** 0.8 - 0.35 * k
        c = tuple(max(0, min(255, int(v * f))) for v in base)
        pg.draw.line(s, c, (x + i, y), (x + i, y + h - 1))
    pg.draw.line(s, (min(255, base[0] + hl), min(255, base[1] + hl), min(255, base[2] + hl)),
                 (x + int(w * 0.28), y + 3), (x + int(w * 0.28), y + h - 4), 2)


def make_o2_frames(n=8):
    """Borne O2 : bâti d'acier, 3 bouteilles vertes (bande O2, robinet de laiton à volant), manomètre,
    écran de niveau, voyant qui pulse, tuyau enroulé et masque. n images (voyant / écran animés)."""
    frames = []
    W, H = 150, 230
    for f in range(n):
        t = f / n
        s = pg.Surface((W, H), pg.SRCALPHA)
        # bâti
        pg.draw.rect(s, (30, 32, 36), (4, 12, W - 8, H - 16), border_radius=6)
        pg.draw.rect(s, (74, 80, 88), (8, 16, W - 16, H - 24), border_radius=5)
        pg.draw.rect(s, (110, 116, 124), (8, 16, W - 16, 4), border_radius=5)
        for x in range(14, W - 14, 9):                                # tôle perforée du fond
            for y in range(70, 190, 9):
                pg.draw.circle(s, (52, 56, 62), (x, y), 2)
        # bouteilles
        for i, x in enumerate((18, 56, 94)):
            top = 52 if i != 1 else 46
            _cylinder(s, (x, top, 32, 150 - (top - 46)), (40, 150, 84))
            pg.draw.ellipse(s, (30, 110, 60), (x, top - 6, 32, 14))
            pg.draw.rect(s, (235, 235, 225), (x, top + 34, 32, 16))   # bande blanche "O2"
            pg.draw.rect(s, (40, 40, 40), (x, top + 34, 32, 16), 1)
            # O2 au pochoir
            pg.draw.circle(s, (30, 30, 30), (x + 11, top + 42), 5, 2)
            pg.draw.lines(s, (30, 30, 30), False, [(x + 19, top + 39), (x + 24, top + 39), (x + 24, top + 42),
                                                    (x + 19, top + 45), (x + 25, top + 45)], 2)
            # col, robinet de laiton, volant
            pg.draw.rect(s, (150, 120, 50), (x + 12, top - 16, 8, 12))
            pg.draw.rect(s, (210, 175, 80), (x + 13, top - 16, 2, 12))
            pg.draw.circle(s, (120, 30, 30), (x + 16, top - 20), 8, 3)
            pg.draw.line(s, (120, 30, 30), (x + 8, top - 20), (x + 24, top - 20), 2)
            pg.draw.line(s, (120, 30, 30), (x + 16, top - 28), (x + 16, top - 12), 2)
            # sangle
            pg.draw.rect(s, (30, 30, 30), (x - 2, top + 96, 36, 6))
            pg.draw.rect(s, (200, 170, 40), (x + 12, top + 96, 8, 6))
        # collecteur (tube horizontal qui relie les robinets)
        pg.draw.line(s, (170, 140, 60), (28, 24), (122, 24), 5)
        pg.draw.line(s, (230, 200, 110), (28, 23), (122, 23), 1)
        for x in (34, 72, 110):
            pg.draw.line(s, (170, 140, 60), (x, 24), (x, 32), 4)
        # manomètre
        c, r = (128, 30), 12
        pg.draw.circle(s, (20, 20, 20), c, r + 2)
        pg.draw.circle(s, (230, 226, 210), c, r)
        pg.draw.arc(s, (40, 180, 70), (c[0] - r + 2, c[1] - r + 2, 2 * r - 4, 2 * r - 4), math.radians(-40), math.radians(60), 3)
        a = math.radians(30 + 6 * math.sin(t * math.tau * 2))
        pg.draw.line(s, (180, 20, 20), c, (c[0] + math.cos(a) * r * 0.85, c[1] - math.sin(a) * r * 0.85), 2)
        # écran de niveau
        pg.draw.rect(s, (14, 16, 18), (18, 196, 70, 24), border_radius=3)
        pg.draw.rect(s, (8, 40, 24), (21, 199, 64, 18))
        for i in range(6):
            hgt = 4 + int(10 * (0.6 + 0.4 * math.sin(t * math.tau + i * 0.9)))
            pg.draw.rect(s, (80, 255, 140), (24 + i * 10, 215 - hgt, 7, hgt))
        # voyant qui pulse
        k = 0.5 + 0.5 * math.sin(t * math.tau)
        glow = pg.Surface((40, 40), pg.SRCALPHA)
        pg.draw.circle(glow, (60, 255, 120, int(60 + 90 * k)), (20, 20), 16)
        s.blit(glow, (98, 188))
        pg.draw.circle(s, (20, 20, 20), (118, 208), 8)
        pg.draw.circle(s, (int(60 + 120 * k), 255, int(110 + 80 * k)), (118, 208), 6)
        # tuyau enroulé + masque accroché sur le flanc
        for i in range(3):
            pg.draw.ellipse(s, (24, 24, 26), (W - 20, 90 + i * 8, 18, 26), 3)
        pg.draw.ellipse(s, (60, 66, 70), (W - 26, 130, 22, 18))
        pg.draw.ellipse(s, (120, 200, 230), (W - 22, 133, 14, 10))
        # pieds + bande de danger
        _hazard_band(s, pg.Rect(8, H - 10, W - 16, 8), stripe=10)
        frames.append(s)
    return frames


def make_crate(seed=0):
    """Caisse de fret métallique : tôle nervurée, coins renforcés, pochoir, bande de danger, étiquette."""
    rng = random.Random(seed)
    base = rng.choice(((86, 92, 70), (70, 80, 92), (100, 80, 52), (80, 84, 88)))
    W, H = 120, 110
    s = pg.Surface((W, H), pg.SRCALPHA)
    pg.draw.rect(s, tuple(int(c * 0.5) for c in base), (0, 4, W, H - 4), border_radius=3)
    pg.draw.rect(s, base, (4, 8, W - 8, H - 12))
    for x in range(10, W - 8, 12):                                    # nervures
        pg.draw.line(s, tuple(int(c * 0.7) for c in base), (x, 10), (x, H - 8), 3)
        pg.draw.line(s, tuple(min(255, int(c * 1.2)) for c in base), (x + 2, 10), (x + 2, H - 8), 1)
    for cx, cy in ((4, 8), (W - 18, 8), (4, H - 18), (W - 18, H - 18)):   # coins renforcés
        pg.draw.rect(s, (52, 54, 58), (cx, cy, 14, 14))
        pg.draw.circle(s, (140, 142, 148), (cx + 7, cy + 7), 2)
    _hazard_band(s, pg.Rect(20, H - 22, W - 40, 8), stripe=8)
    pg.draw.rect(s, (220, 216, 200), (W // 2 - 22, 26, 44, 20))      # étiquette
    for i in range(3):
        pg.draw.line(s, (60, 60, 60), (W // 2 - 18, 31 + i * 5), (W // 2 + rng.randint(4, 18), 31 + i * 5))
    for _ in range(rng.randint(3, 7)):                                # éraflures / rouille
        x, y = rng.randint(8, W - 20), rng.randint(12, H - 20)
        pg.draw.ellipse(s, (110, 60, 30, 170), (x, y, rng.randint(4, 14), rng.randint(3, 8)))
    return s


def make_console_frames(n=6, seed=0):
    """Terminal sur pied : écran cathodique vert qui défile et grésille, clavier, voyants."""
    rng = random.Random(seed)
    lines = [[rng.randint(4, 40) for _ in range(rng.randint(1, 3))] for _ in range(14)]
    frames = []
    for f in range(n):
        s = pg.Surface((110, 170), pg.SRCALPHA)
        pg.draw.rect(s, (40, 42, 46), (44, 100, 22, 60))                 # pied
        pg.draw.rect(s, (30, 30, 34), (24, 156, 62, 12), border_radius=3)
        pg.draw.rect(s, (58, 62, 68), (8, 6, 94, 80), border_radius=8)   # boîtier
        pg.draw.rect(s, (90, 96, 104), (8, 6, 94, 5), border_radius=8)
        pg.draw.rect(s, (6, 22, 12), (16, 14, 78, 60), border_radius=6)  # écran
        for i in range(7):
            ln = lines[(i + f) % len(lines)]
            x = 20
            for w in ln:
                pg.draw.rect(s, (70, 255, 120) if rng.random() > 0.1 else (200, 255, 200), (x, 18 + i * 8, w, 4))
                x += w + 4
        if f % 3 == 0:                                                    # grésillement
            pg.draw.line(s, (150, 255, 170), (16, 18 + (f * 13) % 56), (93, 18 + (f * 13) % 56), 1)
        glare = pg.Surface((78, 60), pg.SRCALPHA)
        pg.draw.polygon(glare, (255, 255, 255, 25), [(6, 0), (30, 0), (10, 60), (0, 60)])
        s.blit(glare, (16, 14))
        pg.draw.polygon(s, (46, 48, 52), [(6, 90), (104, 90), (96, 104), (14, 104)])   # clavier
        for i in range(10):
            for j in range(2):
                pg.draw.rect(s, (90, 92, 98), (18 + i * 8, 92 + j * 5, 6, 3))
        for i, col in enumerate(((255, 60, 40), (255, 190, 40), (60, 255, 120))):
            on = (f + i) % 3 != 0
            pg.draw.circle(s, col if on else tuple(c // 4 for c in col), (78 + i * 7, 80), 2)
        frames.append(s)
    return frames


def make_pipes(seed=0):
    """Faisceau de tuyaux verticaux : brides boulonnées, vanne à volant rouge, manomètre, coulures."""
    rng = random.Random(seed)
    W, H = 120, 250
    s = pg.Surface((W, H), pg.SRCALPHA)
    for i, (x, w) in enumerate(((8, 26), (40, 18), (64, 30), (100, 14))):
        col = rng.choice(((110, 100, 84), (84, 92, 100), (120, 70, 40), (70, 90, 70)))
        _cylinder(s, (x, 0, w, H), col, hl=50)
        for y in range(30 + i * 13, H, 70):                             # brides
            pg.draw.rect(s, (60, 60, 64), (x - 3, y, w + 6, 8))
            pg.draw.rect(s, (130, 132, 138), (x - 3, y, w + 6, 2))
            for bx in (x - 1, x + w - 1):
                pg.draw.circle(s, (160, 160, 165), (bx, y + 4), 2)
        for _ in range(2):
            y = rng.randint(20, H - 40)
            pg.draw.line(s, (60, 40, 24), (x + w // 2, y), (x + w // 2 + rng.randint(-2, 2), y + rng.randint(20, 60)), 2)
    c = (77, 120)                                                        # vanne
    pg.draw.circle(s, (130, 20, 20), c, 16, 4)
    for a in range(0, 360, 60):
        pg.draw.line(s, (130, 20, 20), c, (c[0] + math.cos(math.radians(a)) * 15, c[1] + math.sin(math.radians(a)) * 15), 3)
    pg.draw.circle(s, (90, 90, 95), c, 5)
    g = (22, 170)                                                        # manomètre
    pg.draw.circle(s, (20, 20, 20), g, 13)
    pg.draw.circle(s, (225, 220, 205), g, 11)
    pg.draw.line(s, (180, 20, 20), g, (g[0] + 7, g[1] - 6), 2)
    pg.draw.rect(s, (24, 24, 26), (0, H - 12, W, 12))
    return s


def make_elevator_buttons(lit=None):
    """Panneau de commande de la cabine : platine d'acier vissée sur le grillage, 2 gros boutons
    (MONTER vert / DESCENDRE rouge) à flèches, bouton d'arrêt d'urgence, voyants d'étage.
    lit : 'up' / 'down' = bouton enfoncé et allumé pendant le trajet."""
    surf = make_elevator_wall(0)
    px, py, pw, ph = 86, 46, 84, 150
    pg.draw.rect(surf, (14, 14, 16), (px + 4, py + 5, pw, ph), border_radius=8)
    pg.draw.rect(surf, (96, 98, 104), (px, py, pw, ph), border_radius=8)
    pg.draw.rect(surf, (150, 152, 160), (px, py, pw, 4), border_radius=8)
    pg.draw.rect(surf, (54, 56, 60), (px, py, pw, ph), 2, border_radius=8)
    for bx, by in ((px + 7, py + 7), (px + pw - 8, py + 7), (px + 7, py + ph - 8), (px + pw - 8, py + ph - 8)):
        pg.draw.circle(surf, (40, 40, 42), bx and (bx, by), 3)
        pg.draw.circle(surf, (170, 170, 176), (bx - 1, by - 1), 2)
    # afficheur d'étage
    pg.draw.rect(surf, (10, 10, 12), (px + 14, py + 14, pw - 28, 20), border_radius=3)
    for i in range(3):
        on = (lit == 'up' and i == 2) or (lit == 'down' and i == 0) or (lit is None and i == 1)
        pg.draw.circle(surf, (255, 170, 40) if on else (60, 40, 20), (px + 28 + i * 14, py + 24), 4)
    for k, (cy, col, up) in enumerate(((py + 62, (40, 200, 90), True), (py + 104, (210, 40, 30), False))):
        pressed = (lit == 'up' and up) or (lit == 'down' and not up)
        c = (pw // 2 + px, cy)
        pg.draw.circle(surf, (20, 20, 22), (c[0] + 2, c[1] + 3), 17)
        pg.draw.circle(surf, (70, 72, 78), c, 17)
        base = tuple(min(255, int(v * (1.35 if pressed else 0.8))) for v in col)
        pg.draw.circle(surf, base, c, 13)
        pg.draw.circle(surf, tuple(min(255, v + 70) for v in base), (c[0] - 4, c[1] - 4), 4)
        if pressed:
            glow = pg.Surface((60, 60), pg.SRCALPHA)
            pg.draw.circle(glow, (*col, 70), (30, 30), 28)
            surf.blit(glow, (c[0] - 30, c[1] - 30))
        tri = [(c[0], c[1] - 6), (c[0] - 6, c[1] + 4), (c[0] + 6, c[1] + 4)] if up else \
              [(c[0], c[1] + 6), (c[0] - 6, c[1] - 4), (c[0] + 6, c[1] - 4)]
        pg.draw.polygon(surf, (250, 250, 240), tri)
    # arrêt d'urgence (champignon jaune et rouge)
    c = (px + pw // 2, py + ph - 22)
    pg.draw.circle(surf, (230, 190, 30), c, 12)
    pg.draw.circle(surf, (170, 20, 20), c, 8)
    pg.draw.circle(surf, (230, 90, 90), (c[0] - 2, c[1] - 2), 3)
    return surf.convert()


def make_airlock_sign(state='red'):
    """Panneau du sas de décompression : plaque d'acier sur la paroi de la station, gyrophare (rouge pendant
    la décompression, vert quand on peut sortir), inscription SAS / SORTIE DANS L'ESPACE, pictogramme."""
    surf = make_station_wall().copy()
    col = {'red': (255, 50, 40), 'green': (60, 255, 110), 'off': (90, 90, 90)}[state]
    pg.draw.rect(surf, (12, 12, 14), (40, 52, 180, 132), border_radius=6)
    pg.draw.rect(surf, (36, 38, 44), (36, 48, 180, 132), border_radius=6)
    pg.draw.rect(surf, (90, 94, 100), (36, 48, 180, 132), 2, border_radius=6)
    _hazard_band(surf, pg.Rect(44, 56, 164, 12), stripe=12)
    f = pg.font.SysFont('dejavusansmono,consolas,monospace', 22, bold=True)
    f2 = pg.font.SysFont('dejavusansmono,consolas,monospace', 13, bold=True)
    t = f.render("SAS", True, col)
    surf.blit(t, t.get_rect(center=(126, 86)))
    for i, line in enumerate(("SORTIE DANS", "L'ESPACE")):
        t = f2.render(line, True, (230, 230, 220))
        surf.blit(t, t.get_rect(center=(126, 110 + i * 15)))
    # pictogramme : silhouette de cosmonaute
    pg.draw.circle(surf, (230, 230, 220), (70, 146), 7, 2)
    pg.draw.rect(surf, (230, 230, 220), (63, 154, 14, 16), 2)
    # gyrophare
    glow = pg.Surface((80, 60), pg.SRCALPHA)
    pg.draw.ellipse(glow, (*col, 90), (0, 0, 80, 60))
    surf.blit(glow, (146, 128))
    pg.draw.rect(surf, (30, 30, 30), (172, 160, 28, 10))
    pg.draw.ellipse(surf, col, (174, 140, 24, 24))
    pg.draw.ellipse(surf, (255, 255, 255), (179, 144, 8, 7))
    return surf.convert()


# =============================================================================
#  DÉCORS AU SOL (vus de biais, posés à plat) : grilles, taches, câbles, papiers...
# =============================================================================
def make_floor_decal(kind, seed=0):
    """Décor plat posé au sol, dessiné en perspective écrasée (largeur 240, hauteur 70)."""
    rng = random.Random(seed * 131 + hash(kind) % 997)
    W, H = 240, 70
    s = pg.Surface((W, H), pg.SRCALPHA)
    cx, cy = W // 2, H // 2

    def E(x, y, w, h):                       # ellipse "au sol"
        return pg.Rect(int(x - w / 2), int(y - h / 2), int(w), int(h))
    if kind == 'grate':                      # grille d'évacuation boulonnée
        pg.draw.ellipse(s, (30, 30, 34), E(cx, cy, 200, 56))
        pg.draw.ellipse(s, (88, 90, 96), E(cx, cy, 190, 50), 4)
        for i in range(-6, 7):
            x = cx + i * 13
            half = math.sqrt(max(0.0, 1 - (i / 7.2) ** 2)) * 21
            pg.draw.line(s, (70, 72, 78), (x, cy - half), (x, cy + half), 3)
            pg.draw.line(s, (120, 122, 128), (x - 1, cy - half), (x - 1, cy + half), 1)
        for a in range(0, 360, 90):
            pg.draw.circle(s, (150, 150, 156), (int(cx + math.cos(math.radians(a + 45)) * 88),
                                                int(cy + math.sin(math.radians(a + 45)) * 22)), 3)
    elif kind == 'oil':                      # flaque d'huile irisée
        for _ in range(9):
            w, h = rng.randint(50, 130), rng.randint(14, 34)
            pg.draw.ellipse(s, (14, 12, 16, 210), E(cx + rng.randint(-50, 50), cy + rng.randint(-10, 10), w, h))
        for _ in range(3):
            pg.draw.arc(s, (rng.randint(60, 120), rng.randint(40, 110), rng.randint(90, 160), 140),
                        E(cx + rng.randint(-30, 30), cy, rng.randint(60, 120), rng.randint(16, 30)), 0, 3, 2)
    elif kind == 'cables':                   # câbles qui serpentent au sol
        for k in range(rng.randint(2, 4)):
            col = rng.choice(((30, 30, 32), (120, 20, 20), (30, 60, 120), (160, 130, 30)))
            y0 = rng.randint(14, H - 14)
            pts = [(x, y0 + math.sin(x * 0.04 + k * 2 + seed) * 12) for x in range(6, W - 6, 12)]
            pg.draw.lines(s, (10, 10, 10), False, [(x, y + 2) for x, y in pts], 6)
            pg.draw.lines(s, col, False, pts, 5)
            pg.draw.lines(s, tuple(min(255, c + 70) for c in col), False, [(x, y - 1) for x, y in pts], 1)
    elif kind == 'papers':                   # feuilles et dossiers éparpillés
        for _ in range(rng.randint(4, 8)):
            x, y = rng.randint(30, W - 30), rng.randint(14, H - 14)
            w, h = rng.randint(22, 34), rng.randint(8, 13)
            sk = rng.randint(-10, 10)
            pts = [(x - w / 2 + sk, y - h / 2), (x + w / 2 + sk, y - h / 2), (x + w / 2 - sk, y + h / 2), (x - w / 2 - sk, y + h / 2)]
            pg.draw.polygon(s, rng.choice(((214, 208, 190), (190, 184, 160), (200, 190, 150))), pts)
            for i in range(3):
                pg.draw.line(s, (90, 90, 90), (x - w / 3, y - h / 4 + i * 3), (x + w / 4, y - h / 4 + i * 3))
            if rng.random() < 0.4:
                pg.draw.circle(s, (110, 0, 0), (x + rng.randint(-8, 8), y), rng.randint(2, 5))
    elif kind == 'crack':                    # sol fissuré
        for _ in range(3):
            x, y = cx + rng.randint(-60, 60), cy + rng.randint(-10, 10)
            pts = [(x, y)]
            for _ in range(7):
                x += rng.randint(8, 22) * rng.choice((-1, 1))
                y += rng.randint(-6, 6)
                pts.append((x, max(4, min(H - 4, y))))
            pg.draw.lines(s, (14, 12, 12, 220), False, pts, 3)
            pg.draw.lines(s, (90, 86, 80, 160), False, [(px, py + 2) for px, py in pts], 1)
    elif kind == 'stones':                   # cailloux et gravats
        for _ in range(rng.randint(8, 16)):
            x, y = rng.randint(20, W - 20), rng.randint(16, H - 10)
            w, h = rng.randint(8, 24), rng.randint(5, 12)
            base = rng.choice(((110, 96, 80), (90, 80, 70), (140, 124, 100), (70, 64, 60)))
            pg.draw.ellipse(s, (20, 18, 16, 150), E(x + 2, y + 3, w, h))
            pg.draw.ellipse(s, base, E(x, y, w, h))
            pg.draw.ellipse(s, tuple(min(255, c + 40) for c in base), E(x - w / 5, y - h / 4, w / 2.5, h / 3))
    elif kind == 'plates':                   # plaques de coque arrachées, rivets
        for _ in range(rng.randint(2, 4)):
            x, y = rng.randint(40, W - 40), rng.randint(18, H - 18)
            w, h = rng.randint(40, 70), rng.randint(12, 20)
            sk = rng.randint(-14, 14)
            pts = [(x - w / 2 + sk, y - h / 2), (x + w / 2 + sk, y - h / 2), (x + w / 2 - sk, y + h / 2), (x - w / 2 - sk, y + h / 2)]
            pg.draw.polygon(s, (16, 16, 18, 160), [(px + 3, py + 3) for px, py in pts])
            pg.draw.polygon(s, (92, 96, 104), pts)
            pg.draw.polygon(s, (130, 134, 142), pts, 2)
            for px, py in pts:
                pg.draw.circle(s, (160, 160, 168), (int(px + (x - px) * 0.2), int(py + (y - py) * 0.3)), 2)
    elif kind == 'slime':                    # flaque de glaire verdâtre avec bulles
        for _ in range(7):
            pg.draw.ellipse(s, (70, 110, 30, 200), E(cx + rng.randint(-60, 60), cy + rng.randint(-10, 10),
                                                     rng.randint(40, 110), rng.randint(12, 28)))
        for _ in range(8):
            x, y = cx + rng.randint(-70, 70), cy + rng.randint(-12, 12)
            pg.draw.circle(s, (170, 210, 90), (x, y), rng.randint(2, 4), 1)
    elif kind == 'pustules':                 # pustules et veines de chair au sol
        for _ in range(5):
            x0, y0 = rng.randint(20, W - 20), rng.randint(10, H - 10)
            pts = [(x0, y0)]
            for _ in range(5):
                x0 += rng.randint(-24, 24)
                y0 += rng.randint(-5, 5)
                pts.append((x0, max(3, min(H - 3, y0))))
            pg.draw.lines(s, (70, 10, 26), False, pts, 4)
            pg.draw.lines(s, (150, 40, 70), False, pts, 1)
        for _ in range(rng.randint(4, 8)):
            x, y, r = rng.randint(30, W - 30), rng.randint(14, H - 14), rng.randint(5, 10)
            pg.draw.ellipse(s, (120, 40, 50), E(x, y, r * 2.4, r * 1.2))
            pg.draw.ellipse(s, (210, 190, 110), E(x - 2, y - 2, r, r * 0.5))
    elif kind == 'bones':                    # os éparpillés à plat
        for _ in range(rng.randint(3, 6)):
            x, y = rng.randint(30, W - 30), rng.randint(14, H - 14)
            L, a = rng.randint(24, 46), rng.uniform(-0.4, 0.4)
            dx, dy = math.cos(a) * L / 2, math.sin(a) * L / 6
            pg.draw.line(s, (200, 192, 170), (x - dx, y - dy), (x + dx, y + dy), 5)
            for ex, ey in ((x - dx, y - dy), (x + dx, y + dy)):
                pg.draw.circle(s, (220, 214, 190), (int(ex), int(ey - 2)), 4)
                pg.draw.circle(s, (220, 214, 190), (int(ex), int(ey + 2)), 4)
        if rng.random() < 0.5:
            x, y = rng.randint(50, W - 50), rng.randint(20, H - 20)
            pg.draw.ellipse(s, (210, 200, 176), E(x, y, 30, 18))
            pg.draw.circle(s, (30, 20, 20), (x - 6, y - 1), 4)
            pg.draw.circle(s, (30, 20, 20), (x + 6, y - 1), 4)
    elif kind == 'frost':                    # givre en étoile
        for _ in range(6):
            x, y = cx + rng.randint(-70, 70), cy + rng.randint(-14, 14)
            for a in range(0, 360, 60):
                L = rng.randint(10, 24)
                pg.draw.line(s, (220, 236, 255, 190), (x, y),
                             (x + math.cos(math.radians(a)) * L, y + math.sin(math.radians(a)) * L * 0.3), 2)
    elif kind == 'glass':                    # verre brisé et pilules (asile)
        for _ in range(rng.randint(10, 18)):
            x, y = rng.randint(20, W - 20), rng.randint(12, H - 12)
            pts = [(x, y), (x + rng.randint(4, 12), y + rng.randint(-3, 3)), (x + rng.randint(-2, 6), y + rng.randint(3, 6))]
            pg.draw.polygon(s, (190, 220, 230, 170), pts)
            pg.draw.polygon(s, (255, 255, 255, 220), pts, 1)
        for _ in range(rng.randint(4, 9)):
            x, y = rng.randint(30, W - 30), rng.randint(14, H - 14)
            pg.draw.ellipse(s, rng.choice(((230, 230, 220), (220, 90, 80), (90, 140, 230))), E(x, y, 7, 4))
    elif kind == 'tracks':                   # traces de pneus / de pas dans le sable
        for k in range(2):
            y = cy - 12 + k * 24
            for x in range(10, W - 10, 10):
                pg.draw.ellipse(s, (120, 94, 60, 120), E(x, y + math.sin(x * 0.02) * 4, 8, 6))
    elif kind == 'embers':                   # braises et cendres
        pg.draw.ellipse(s, (24, 18, 16, 200), E(cx, cy, 170, 44))
        for _ in range(14):
            x, y = cx + rng.randint(-70, 70), cy + rng.randint(-14, 14)
            pg.draw.circle(s, rng.choice(((255, 120, 30), (200, 60, 20), (255, 190, 80))), (x, y), rng.randint(1, 3))
    return s


FLOOR_THEMES = {
    'station': ('oil', 'cables', 'papers', 'crack', 'plates'),
    'rock': ('stones', 'crack', 'plates', 'bones'),
    'aqua': ('cables', 'oil', 'crack'),
    'flesh': ('slime', 'pustules', 'bones', 'pustules'),
    'ice': ('frost', 'stones', 'crack', 'frost'),
    'sand': ('stones', 'bones', 'tracks', 'stones'),
    'asylum': ('papers', 'glass', 'crack', 'papers'),
    'hull': ('plates', 'cables', 'oil'),
    'lair': ('bones', 'embers', 'pustules', 'slime'),
    'alien': ('slime', 'pustules', 'cables', 'crack'),
    'arena': ('bones', 'stones', 'bones', 'tracks'),          # colisée de la Reine (niveau bonus)
}


def make_deck_floor(tint=(96, 98, 104), seed=8):
    """Plancher d'étage : tôle larmée (motif en losanges en relief), panneaux de 64 px rivetés aux coins,
    bande de danger le long d'un joint, usure et rouille. Tableau (y, x, 3)."""
    rng = np.random.RandomState(seed)
    yy, xx = np.mgrid[0:T, 0:T]
    u, v = (xx % 16) - 8, (yy % 16) - 8
    a = ((u + v) % 16 == 0) & (np.abs(u) < 5)
    b = ((u - v) % 16 == 0) & (np.abs(v) < 5)
    stud = (a | b)
    shade = 0.82 + 0.1 * _noise(T, 20, rng).T + 0.06 * _noise(T, 60, rng).T
    arr = np.stack([shade * tint[0], shade * tint[1], shade * tint[2]], axis=-1)
    arr[stud] *= 1.28
    seam = (xx % 64 < 2) | (yy % 64 < 2)
    arr[seam] *= 0.35
    for cx in range(0, T, 64):
        for cy in range(0, T, 64):
            for ox, oy in ((6, 6), (58, 6), (6, 58), (58, 58)):
                r2 = (xx - cx - ox) ** 2 + (yy - cy - oy) ** 2
                arr[r2 < 9] = (170, 170, 176)
                arr[(r2 >= 9) & (r2 < 14)] *= 0.5
    haz = (yy % 128 < 8) & (yy % 128 >= 2)
    stripe = ((xx + yy) // 8) % 2 == 0
    arr[haz & stripe] = (190, 150, 30)
    arr[haz & ~stripe] = (30, 28, 24)
    rust = _noise(T, 9, rng).T > 0.68
    arr[rust] = arr[rust] * 0.55 + np.array([110, 60, 28]) * 0.45
    return np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))


def make_dead_tree(seed=0):
    """Arbre mort du désert : tronc noueux fendu, écorce grise craquelée, branches tordues en griffes,
    parfois une corde de pendu ou un crâne cloué, racines qui sortent du sable."""
    rng = random.Random(4100 + seed)
    W, H = 260, 340
    s = pg.Surface((W, H), pg.SRCALPHA)
    base_x = W // 2 + rng.randint(-10, 10)

    def branch(x, y, ang, length, width, depth):
        if depth == 0 or length < 8:
            return
        pts = [(x, y)]
        cx, cy, a = x, y, ang
        for _ in range(5):
            a += rng.uniform(-0.35, 0.35)
            cx += math.cos(a) * length / 5
            cy += math.sin(a) * length / 5
            pts.append((cx, cy))
        for i in range(len(pts) - 1):
            w = max(1, int(width * (1 - i / len(pts) * 0.6)))
            pg.draw.line(s, (34, 30, 28), (pts[i][0] + 2, pts[i][1] + 1), (pts[i + 1][0] + 2, pts[i + 1][1] + 1), w)
            pg.draw.line(s, (96, 88, 80), pts[i], pts[i + 1], w)
            if w > 3:
                pg.draw.line(s, (140, 132, 120), (pts[i][0] - w // 3, pts[i][1]), (pts[i + 1][0] - w // 3, pts[i + 1][1]), 1)
        n = rng.randint(2, 3)
        for k in range(n):
            branch(cx, cy, a + rng.uniform(-0.9, 0.9), length * rng.uniform(0.55, 0.75), width * 0.6, depth - 1)
    # racines
    for k in range(5):
        a = math.pi * (0.05 + 0.9 * k / 4)
        L = rng.randint(30, 60)
        pg.draw.line(s, (70, 62, 56), (base_x, H - 18), (base_x + math.cos(a) * L, H - 10 + math.sin(a) * 6), rng.randint(5, 9))
    # tronc
    top = rng.randint(130, 170)
    for i in range(H - 18 - top):
        y = H - 18 - i
        k = i / (H - 18 - top)
        w = int(26 - 12 * k)
        x = base_x + int(math.sin(k * 3 + seed) * 10)
        pg.draw.line(s, (30, 26, 24), (x - w // 2 + 3, y), (x + w // 2 + 3, y))
        pg.draw.line(s, (88, 80, 72), (x - w // 2, y), (x + w // 2, y))
        if i % 9 == 0:
            pg.draw.line(s, (54, 48, 44), (x - w // 3, y), (x - w // 3 + rng.randint(-2, 2), y - 7), 1)
    pg.draw.line(s, (40, 34, 30), (base_x, H - 40), (base_x + 3, top + 40), 2)     # fente du tronc
    tx = base_x + int(math.sin(3 + seed) * 10)
    for k in range(rng.randint(3, 4)):
        branch(tx, top + rng.randint(0, 30), -math.pi / 2 + rng.uniform(-1.1, 1.1), rng.randint(70, 110), 12, 3)
    pg.draw.ellipse(s, (60, 50, 40, 120), (base_x - 50, H - 22, 100, 16))           # sable accumulé
    if rng.random() < 0.4:                                                          # corde de pendu
        x0, y0 = tx + 50, top + 10
        pg.draw.line(s, (150, 120, 70), (x0, y0), (x0 + 2, y0 + 70), 2)
        pg.draw.ellipse(s, (150, 120, 70), (x0 - 7, y0 + 68, 18, 14), 2)
    elif rng.random() < 0.5:                                                        # crâne cloué
        pg.draw.ellipse(s, (215, 205, 180), (tx - 11, top + 60, 22, 24))
        pg.draw.circle(s, (30, 22, 20), (tx - 5, top + 70), 4)
        pg.draw.circle(s, (30, 22, 20), (tx + 5, top + 70), 4)
        pg.draw.line(s, (30, 22, 20), (tx - 5, top + 80), (tx + 5, top + 80), 2)
    return s
