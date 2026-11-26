"""Soldats animés de l'arène et dessins d'armes vues de profil.

- gun_side(nom) : l'arme dessinée de profil (canon vers la droite), utilisée partout : dans les mains
  des soldats, au sol (objets à ramasser), dans la roue de sélection et dans le magasin.
- soldier_frames(couleur, arme) : pour chacune des 8 directions, 1 image à l'arrêt + 4 images de
  course (jambes qui alternent, buste qui rebondit), avec l'arme tenue en main, et la position de la
  bouche du canon (pour l'éclair de tir et les traçantes).
"""
import math
import random

import pygame as pg

_GUNS = {}
_FRAMES = {}
FRAME_H = 210                       # hauteur des images de soldat (avant projection)

# position de la bouche du canon dans le dessin de profil (fractions largeur, hauteur)
MUZZLE = {'pistolet': (1.0, 0.28), 'shotgun': (1.0, 0.3), 'plasma': (1.0, 0.42), 'mitrailleur': (1.0, 0.3),
          'sniper': (1.0, 0.42), 'couteau': (1.0, 0.5)}
GUN_LEN = {'pistolet': 0.36, 'shotgun': 0.95, 'plasma': 0.85, 'mitrailleur': 0.9, 'sniper': 1.12, 'couteau': 0.3}


def _poly(s, col, pts, edge=(12, 12, 14)):
    pg.draw.polygon(s, col, pts)
    pg.draw.polygon(s, edge, pts, 2)


def _shade(s, pts, top, bot, edge=(10, 10, 12), grain=None, seed=0, hl=True):
    """Polygone rempli d'un dégradé vertical (lumière venant du haut), contour sombre, reflet,
    et texture optionnelle ('wood' : veines du bois, 'metal' : grain fin)."""
    import random as _r
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0, x1, y1 = int(min(xs)), int(min(ys)), int(max(xs)) + 1, int(max(ys)) + 1
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    tex = pg.Surface((w, h), pg.SRCALPHA)
    for y in range(h):
        k = y / max(1, h - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3))
        tex.fill((*c, 255), (0, y, w, 1))
    rng = _r.Random(seed)
    if grain == 'wood':
        for _ in range(max(4, h // 3)):
            yy = rng.uniform(0, h)
            dark = rng.uniform(0.55, 0.8)
            col = tuple(int(v * dark) for v in bot)
            pts_l = [(x, yy + 2.2 * math.sin(x * rng.uniform(0.02, 0.06) + rng.uniform(0, 6))) for x in range(0, w + 8, 8)]
            if len(pts_l) > 1:
                pg.draw.lines(tex, (*col, 150), False, pts_l, 1)
    elif grain == 'metal':
        for _ in range(w * h // 40):
            x, y = rng.randrange(w), rng.randrange(h)
            v = rng.choice((-14, 14))
            c = tex.get_at((x, y))
            tex.set_at((x, y), (max(0, min(255, c.r + v)), max(0, min(255, c.g + v)), max(0, min(255, c.b + v)), 255))
    mask = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.polygon(mask, (255, 255, 255, 255), [(px - x0, py - y0) for px, py in pts])
    tex.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    s.blit(tex, (x0, y0))
    if hl:                                              # reflet le long de l'arête supérieure
        topy = min(ys)
        edge_pts = sorted([p for p in pts if p[1] - topy < 3], key=lambda p: p[0])
        if len(edge_pts) >= 2:
            light = tuple(min(255, int(v * 1.6) + 30) for v in top)
            pg.draw.line(s, (*light, 200), (edge_pts[0][0] + 2, edge_pts[0][1] + 2),
                         (edge_pts[-1][0] - 2, edge_pts[-1][1] + 2), 2)
    pg.draw.polygon(s, edge, pts, 2)


METAL = ((96, 100, 110), (30, 32, 38))
DARKM = ((70, 72, 80), (16, 16, 20))
WOOD = ((168, 104, 58), (86, 46, 22))
POLY = ((78, 84, 72), (34, 38, 30))


def gun_side(name, length=240):
    """Arme vue de profil, canon à droite (surface transparente, rendu ombré). Mise en cache."""
    key = (name, length)
    if key in _GUNS:
        return _GUNS[key]
    if name == 'plasma':                                # comme en jeu : le fusil du jeu teinté, cellules bleues
        base = gun_side('shotgun', length)
        if base is not None and base.get_width() == length:
            out = base.copy()
            out.fill((150, 205, 255, 255), special_flags=pg.BLEND_RGBA_MULT)
            out.fill((8, 26, 60, 0), special_flags=pg.BLEND_RGB_ADD)
            w, h = out.get_size()
            glow = pg.Surface((w, h), pg.SRCALPHA)
            for i in range(3):                              # cellules d'énergie le long du canon
                cx = int(w * (0.55 + i * 0.1))
                pg.draw.rect(glow, (60, 170, 255, 110), (cx - 4, int(h * 0.12), 9, int(h * 0.3)), border_radius=3)
                pg.draw.rect(glow, (190, 240, 255, 255), (cx - 2, int(h * 0.15), 4, int(h * 0.24)), border_radius=2)
            pg.draw.circle(glow, (120, 210, 255, 200), (w - 3, int(h * 0.22)), max(2, h // 12))
            out.blit(glow, (0, 0))
            _GUNS[key] = out
            return out
    if name == 'shotgun':                               # vraie image du jeu (canon à gauche à l'origine)
        try:
            img = pg.image.load('resources/sprites/weapon/shotgun.png').convert_alpha()
            img = img.subsurface(img.get_bounding_rect()).copy()
            img = pg.transform.flip(img, True, False)
            out = pg.transform.smoothscale(img, (length, max(1, int(img.get_height() * length / img.get_width()))))
            _GUNS[key] = out
            return out
        except (pg.error, FileNotFoundError):
            pass
    W, H = 480, 180                                     # dessin en double résolution, puis lissé
    s = pg.Surface((W, H), pg.SRCALPHA)
    if name == 'pistolet':
        _shade(s, [(160, 84), (210, 84), (202, 160), (156, 156)], *POLY, grain='metal', seed=1)          # poignée
        _shade(s, [(130, 34), (360, 34), (364, 40), (364, 74), (130, 74)], *METAL, grain='metal', seed=2)      # culasse
        for i in range(9):                                                                                      # stries
            pg.draw.line(s, (20, 20, 24), (146 + i * 7, 40), (146 + i * 7, 68), 2)
        pg.draw.rect(s, (18, 18, 20), (250, 44, 40, 14), border_radius=2)                                      # éjection
        _shade(s, [(176, 74), (330, 74), (330, 92), (176, 92)], *DARKM, seed=3)                                # carcasse
        pg.draw.arc(s, (20, 20, 24), (196, 70, 60, 50), math.pi, math.tau, 5)                                  # pontet
        pg.draw.rect(s, (12, 12, 14), (352, 26, 8, 10))
        pg.draw.rect(s, (12, 12, 14), (136, 26, 12, 10))
        muzzle = (364, 52)
    elif name == 'mitrailleur':
        _shade(s, [(300, 52), (472, 52), (472, 62), (300, 62)], *DARKM, seed=4)                                # canon
        _shade(s, [(300, 40), (420, 40), (420, 48), (300, 48)], *DARKM, seed=5)                                # tube des gaz
        pg.draw.rect(s, (14, 14, 16), (448, 24, 8, 30))                                                        # guidon
        pg.draw.rect(s, (14, 14, 16), (440, 44, 26, 10))
        _shade(s, [(236, 40), (350, 40), (356, 50), (356, 80), (236, 80)], *WOOD, grain='wood', seed=6)        # garde-main
        _shade(s, [(110, 34), (244, 34), (244, 84), (110, 84)], *METAL, grain='metal', seed=7)                 # boîte de culasse
        for i in range(6):
            pg.draw.line(s, (40, 42, 48), (124 + i * 18, 38), (124 + i * 18, 48), 2)
        pg.draw.rect(s, (16, 16, 18), (176, 44, 40, 12), border_radius=2)                                      # fenêtre
        pg.draw.line(s, (150, 152, 160), (200, 50), (226, 50), 3)                                              # levier d'armement
        _shade(s, [(176, 82), (222, 82), (252, 150), (238, 172), (204, 176), (214, 136)], *DARKM, seed=8)      # chargeur courbe
        for i in range(4):
            pg.draw.line(s, (40, 40, 46), (190 + i * 9, 100 + i * 16), (222 + i * 6, 100 + i * 16), 1)
        _shade(s, [(124, 82), (160, 82), (146, 146), (116, 146)], *WOOD, grain='wood', seed=9)                 # poignée
        pg.draw.arc(s, (18, 18, 20), (150, 72, 44, 40), math.pi, math.tau, 4)
        _shade(s, [(4, 62), (112, 40), (112, 82), (90, 84), (14, 116), (2, 108)], *WOOD, grain='wood', seed=10)  # crosse
        muzzle = (472, 57)
    elif name == 'sniper':
        _shade(s, [(250, 72), (466, 74), (466, 84), (250, 88)], *DARKM, grain='metal', seed=11)               # canon fluté
        for i in range(5):
            pg.draw.line(s, (12, 12, 14), (290 + i * 26, 78), (306 + i * 26, 78), 1)
        _shade(s, [(452, 66), (478, 66), (478, 92), (452, 92)], *DARKM, seed=12)                               # frein de bouche
        for i in range(3):
            pg.draw.line(s, (8, 8, 10), (458 + i * 7, 70), (458 + i * 7, 88), 2)
        _shade(s, [(120, 62), (262, 62), (262, 98), (120, 98)], *METAL, grain='metal', seed=13)                # boîtier
        _shade(s, [(130, 22), (290, 22), (290, 50), (130, 50)], *DARKM, seed=14)                               # lunette
        _shade(s, [(112, 14), (140, 14), (140, 58), (112, 58)], *DARKM, seed=15)                               # oculaire
        _shade(s, [(282, 12), (318, 12), (318, 60), (282, 60)], *DARKM, seed=16)                               # objectif
        pg.draw.ellipse(s, (60, 170, 230), (308, 18, 12, 36))
        pg.draw.ellipse(s, (210, 245, 255), (311, 24, 5, 12))
        pg.draw.rect(s, (24, 24, 28), (196, 8, 18, 16), border_radius=3)                                       # tourelle
        pg.draw.rect(s, (24, 24, 28), (166, 50, 16, 14))
        pg.draw.rect(s, (24, 24, 28), (250, 50, 16, 14))
        pg.draw.line(s, (170, 172, 180), (222, 74), (236, 110), 5)                                             # levier
        pg.draw.circle(s, (190, 192, 200), (238, 114), 8)
        _shade(s, [(150, 96), (190, 96), (176, 156), (146, 156)], *POLY, seed=17)                              # poignée
        _shade(s, [(0, 70), (126, 60), (126, 104), (80, 110), (24, 140), (0, 132)], *POLY, seed=18)            # crosse
        _shade(s, [(40, 56), (110, 50), (110, 62), (40, 68)], *POLY, seed=19)                                  # appui-joue
        pg.draw.line(s, (30, 30, 34), (380, 88), (360, 140), 4)                                                # bipied replié
        pg.draw.line(s, (30, 30, 34), (392, 88), (410, 138), 4)
        muzzle = (478, 79)
    elif name == 'plasma':
        _shade(s, [(70, 44), (400, 44), (428, 62), (428, 104), (400, 120), (70, 120)], (88, 96, 116), (30, 34, 46),
               grain='metal', seed=20)
        for i in range(4):                                                                                      # bobines
            x = 150 + i * 56
            pg.draw.rect(s, (16, 20, 28), (x, 34, 36, 96), border_radius=12)
            glow = pg.Surface((60, 120), pg.SRCALPHA)
            for r in range(26, 0, -2):
                pg.draw.ellipse(glow, (60, 200, 255, int(90 * (1 - r / 26))), (30 - r, 60 - r * 2, r * 2, r * 4))
            s.blit(glow, (x - 12, 22))
            pg.draw.rect(s, (110, 225, 255), (x + 9, 42, 18, 80), border_radius=8)
            pg.draw.rect(s, (220, 250, 255), (x + 14, 46, 6, 70), border_radius=3)
        _shade(s, [(428, 66), (476, 70), (476, 96), (428, 100)], (70, 78, 96), (24, 28, 38), seed=21)
        pg.draw.circle(s, (180, 245, 255), (472, 83), 9)
        pg.draw.circle(s, (255, 255, 255), (472, 83), 4)
        _shade(s, [(0, 60), (74, 52), (74, 112), (10, 132)], *DARKM, seed=22)
        _shade(s, [(190, 120), (232, 120), (218, 168), (180, 168)], *DARKM, seed=23)
        muzzle = (476, 83)
    else:                                               # couteau
        _shade(s, [(180, 80), (460, 72), (400, 100), (180, 100)], (220, 226, 236), (120, 126, 140), seed=24)
        _shade(s, [(60, 76), (184, 72), (184, 104), (60, 108)], (70, 56, 44), (28, 22, 18), seed=25)
        muzzle = (460, 80)
    box = s.get_bounding_rect()
    s = s.subsurface(box).copy()
    MUZZLE[name] = ((muzzle[0] - box.x) / box.width, (muzzle[1] - box.y) / box.height)
    out = pg.transform.smoothscale(s, (length, max(1, int(box.height * length / box.width))))
    _GUNS[key] = out
    return out


# ---------------------------------------------------------------- soldats
def _scale_h(img, h):
    return pg.transform.smoothscale(img, (max(1, int(img.get_width() * h / img.get_height())), h))


def _sample(img, x0, y0, x1, y1):
    """Couleur moyenne (pixels opaques) d'une zone de l'image (fractions)."""
    w, h = img.get_size()
    tot = [0, 0, 0]
    n = 0
    for y in range(int(y0 * h), int(y1 * h), 2):
        for x in range(int(x0 * w), int(x1 * w), 2):
            c = img.get_at((min(w - 1, x), min(h - 1, y)))
            if c.a > 200:
                tot[0] += c.r
                tot[1] += c.g
                tot[2] += c.b
                n += 1
    return tuple(v // n for v in tot) if n else (70, 70, 70)


def _forearm(surf, elbow, hand, col, wd, dark=False):
    """Avant-bras (gantelet) du coude jusqu'à la main, avec le gant au bout."""
    k = 0.62 if dark else 1.0
    c = tuple(int(v * k) for v in col)
    edge = tuple(int(v * 0.35) for v in col)
    pg.draw.line(surf, edge, elbow, hand, wd + 3)
    pg.draw.line(surf, c, elbow, hand, wd)
    hl = tuple(min(255, int(v * 1.35 * k)) for v in col)
    pg.draw.line(surf, hl, (elbow[0], elbow[1] - wd * 0.25), (hand[0], hand[1] - wd * 0.25), max(1, wd // 4))
    pg.draw.circle(surf, edge, (int(elbow[0]), int(elbow[1])), wd // 2 + 2)
    pg.draw.circle(surf, c, (int(elbow[0]), int(elbow[1])), wd // 2 + 1)
    glove = (int(58 * k), int(44 * k), int(32 * k))
    pg.draw.circle(surf, (20, 14, 10), (int(hand[0]), int(hand[1])), int(wd * 0.72) + 1)
    pg.draw.circle(surf, glove, (int(hand[0]), int(hand[1])), int(wd * 0.72))


def _erase(img, x0, y0, x1, y1):
    w, h = img.get_size()
    img.fill((0, 0, 0, 0), (int(x0 * w), int(y0 * h), int((x1 - x0) * w) + 1, int((y1 - y0) * h) + 1))


def _blit_rot(dst, img, pivot, dest, angle, scale):
    """Dessine img tournée de `angle` (degrés, sens trigo à l'écran) et mise à l'échelle autour du point
    `pivot` (coordonnées dans img), ce point arrivant sur `dest`."""
    rot = pg.transform.rotozoom(img, angle, scale)
    cx, cy = img.get_width() / 2, img.get_height() / 2
    ox, oy = (pivot[0] - cx) * scale, (pivot[1] - cy) * scale
    r = math.radians(angle)
    rx = ox * math.cos(r) + oy * math.sin(r)
    ry = -ox * math.sin(r) + oy * math.cos(r)
    dst.blit(rot, rot.get_rect(center=(dest[0] - rx, dest[1] - ry)))


def _repose(dst, src, rect_f, elbow_f, elbow_dst, hand_dst, dark=False, smin=0.5):
    """Prend le VRAI avant-bras du soldat (gant, armure) dans l'image d'origine et le fait pivoter
    autour du coude pour que la main arrive sur l'arme (raccourci quand il vient vers nous)."""
    w, h = src.get_size()
    rect = pg.Rect(int(rect_f[0] * w), int(rect_f[1] * h), max(1, int((rect_f[2] - rect_f[0]) * w)),
                   max(1, int((rect_f[3] - rect_f[1]) * h)))
    arm = src.subsurface(rect.clip(src.get_rect())).copy()
    if dark:
        arm.fill((150, 150, 150, 255), special_flags=pg.BLEND_RGBA_MULT)
    pivot = (elbow_f[0] * w - rect.x, elbow_f[1] * h - rect.y)
    L0 = max(4.0, rect.bottom - elbow_f[1] * h - h * 0.03)       # coude -> centre de la main
    dx, dy = hand_dst[0] - elbow_dst[0], hand_dst[1] - elbow_dst[1]
    L = math.hypot(dx, dy)
    scale = max(smin, min(1.2, L / L0))
    angle = 90 - math.degrees(math.atan2(dy, dx))
    _blit_rot(dst, arm, pivot, elbow_dst, angle, scale)


def _hold(base, gun, kind, flip, gun_name='pistolet', arm_src=None):
    """Le soldat tient son arme à deux mains : ses vrais avant-bras sont réorientés vers la poignée et le
    garde-main. kind : 'face', 'troisquarts', 'profil', 'dos'.
    Renvoie (derrière, corps, devant, bouche du canon en fraction) : trois calques de même taille,
    pour que l'arme et les bras suivent le buste quand il bouge. Le corps reste centré."""
    w, h = base.get_size()
    gl = gun.get_width()
    gh = gun.get_height()
    body = base.copy()
    pad = max(int(w * 0.9), gl + 12)
    size = (w + pad * 2, h)
    back = pg.Surface(size, pg.SRCALPHA)
    mid = pg.Surface(size, pg.SRCALPHA)
    front = pg.Surface(size, pg.SRCALPHA)
    P = lambda fx, fy: (pad + fx * w, fy * h)
    mzf = MUZZLE.get(gun_name, (1.0, 0.4))

    def along(c, ang_deg, length, u, v=0.0):
        r = math.radians(ang_deg)
        return (c[0] + math.cos(r) * (u - 0.5) * length + math.sin(r) * v,
                c[1] - math.sin(r) * (u - 0.5) * length + math.cos(r) * v)

    if kind == 'profil':                     # le profil d'origine regarde vers la GAUCHE
        # avant-bras propre pris sur l'image de face (de profil, il est collé au torse)
        src = arm_src if arm_src is not None else base.copy()
        arm_rect, elbow = (0.0, 0.38, 0.22, 0.66), (0.1, 0.41)
        strip = base.subsurface((0, int(h * 0.64), w, int(h * 0.1))).copy()      # hanche reconstituée
        fill = pg.transform.smoothscale(strip, (w, int(h * 0.22)))
        mx0, mx1 = int(w * 0.2), int(w * 0.88)
        body.fill((0, 0, 0, 0), (mx0, int(h * 0.43), mx1 - mx0, int(h * 0.22)))
        body.blit(fill, (mx0, int(h * 0.43)), (mx0, 0, mx1 - mx0, int(h * 0.22)))
        g = pg.transform.flip(gun, True, False)
        gx = pad + w * 0.8 - gl
        gy = h * 0.44 - gh * 0.45
        rear = (gx + gl * 0.66, gy + gh * 0.62)
        fr = (gx + gl * 0.36, gy + gh * 0.5)
        _repose(front, src, arm_rect, elbow, P(0.42, 0.41), fr, dark=True)      # bras éloigné
        front.blit(g, (gx, gy))
        _repose(front, src, arm_rect, elbow, P(0.56, 0.41), rear)
        muzzle = (gx + gl * (1 - mzf[0]), gy + gh * mzf[1])
    elif kind == 'troisquarts':              # regarde vers la droite, un peu vers nous
        src = base.copy()
        _erase(body, 0.0, 0.42, 0.3, 0.68)
        _erase(body, 0.8, 0.42, 1.0, 0.68)
        ang, sc = -8, 0.8
        g = pg.transform.rotozoom(gun, ang, sc)
        L = gl * sc
        cen = P(0.6, 0.45)
        _repose(front, src, (0.8, 0.38, 1.0, 0.66), (0.9, 0.41), P(0.88, 0.42), along(cen, ang, L, 0.64), dark=True)
        front.blit(g, g.get_rect(center=cen))
        _repose(front, src, (0.0, 0.38, 0.3, 0.66), (0.14, 0.41), P(0.15, 0.41), along(cen, ang, L, 0.33))
        muzzle = along(cen, ang, L, mzf[0], (mzf[1] - 0.5) * gh * sc)
    else:                                    # de face / de dos : arme tenue à la taille, en travers
        src = base.copy()
        _erase(body, 0.0, 0.42, 0.22, 0.68)
        _erase(body, 0.78, 0.42, 1.0, 0.68)
        ang, sc = 20, 0.7
        g = pg.transform.rotozoom(gun, ang, sc)
        L = gl * sc
        cen = P(0.52, 0.46)
        lrect, rrect = (0.0, 0.38, 0.22, 0.66), (0.78, 0.38, 1.0, 0.66)
        if kind == 'dos':                    # de dos : arme et mains cachées par le corps
            back.blit(g, g.get_rect(center=cen))
            _repose(back, src, lrect, (0.1, 0.41), P(0.1, 0.41), P(0.36, 0.52), smin=0.6)
            _repose(back, src, rrect, (0.9, 0.41), P(0.9, 0.41), P(0.66, 0.48), smin=0.6)
        else:
            front.blit(g, g.get_rect(center=cen))
            _repose(front, src, lrect, (0.1, 0.41), P(0.1, 0.41), along(cen, ang, L, 0.33), smin=0.55)
            _repose(front, src, rrect, (0.9, 0.41), P(0.9, 0.41), along(cen, ang, L, 0.64), smin=0.55)
        muzzle = along(cen, ang, L, mzf[0], (mzf[1] - 0.5) * gh * sc)
    mid.blit(body, (pad, 0))
    layers = [back, mid, front]
    if flip:
        layers = [pg.transform.flip(l, True, False) for l in layers]
        muzzle = (size[0] - muzzle[0], muzzle[1])
    full = pg.Surface(size, pg.SRCALPHA)
    for l in layers:
        full.blit(l, (0, 0))
    box = full.get_bounding_rect()          # recadrage SYMÉTRIQUE : le soldat reste centré sur sa position
    cx = size[0] / 2
    half = int(max(cx - box.left, box.right - cx)) + 2
    x0 = max(0, int(cx - half))
    crop = pg.Rect(x0, box.top, min(size[0] - x0, half * 2), box.height)
    out = [l.subsurface(crop).copy() for l in layers]
    return out[0], out[1], out[2], ((muzzle[0] - crop.x) / crop.width, (muzzle[1] - crop.y) / crop.height)


def hold_pistol_side(base, gun, kind, flip, swing, arm_src=None):
    """Pistolet tenu d'UNE main, bras le long du corps qui se balancent en marchant (swing de -1 à 1).
    Mêmes calques que _hold : (derrière, corps, devant). Utilisé par les cinématiques."""
    w, h = base.get_size()
    gl, gh = gun.get_size()
    body = base.copy()
    pad = max(int(w * 0.9), gl + 12)
    size = (w + pad * 2, h)
    back = pg.Surface(size, pg.SRCALPHA)
    mid = pg.Surface(size, pg.SRCALPHA)
    front = pg.Surface(size, pg.SRCALPHA)
    P = lambda fx, fy: (pad + fx * w, fy * h)
    L = h * 0.34                                               # épaule -> main (bras entier)
    sw = swing * 0.75                                          # amplitude du balancier (radians)
    ARM_L, SHO_L = (0.0, 0.27, 0.25, 0.67), (0.12, 0.3)        # bras gauche de l'image (de l'épaule à la main)
    ARM_R, SHO_R = (0.75, 0.27, 1.0, 0.67), (0.88, 0.3)

    def gun_at(layer, hand, ang, scale, barrel_left):
        g = pg.transform.flip(gun, True, False) if barrel_left else gun
        g = pg.transform.rotozoom(g, ang, scale)
        layer.blit(g, g.get_rect(center=(hand[0] + (-1 if barrel_left else 1) * gl * scale * 0.18,
                                         hand[1] + gh * scale * 0.15)))

    if kind == 'profil':                                       # regarde vers la GAUCHE (avant = -x)
        src = arm_src if arm_src is not None else base.copy()
        arm_rect, sho = ARM_L, SHO_L
        body.fill((0, 0, 0, 0), (int(w * 0.3), int(h * 0.3), int(w * 0.42), int(h * 0.14)))   # (bras d'origine)
        tor = base.subsurface((int(w * 0.3), int(h * 0.22), int(w * 0.42), int(h * 0.08))).copy()
        body.blit(pg.transform.smoothscale(tor, (int(w * 0.42), int(h * 0.14))), (int(w * 0.3), int(h * 0.3)))
        strip = base.subsurface((0, int(h * 0.64), w, int(h * 0.1))).copy()
        fill = pg.transform.smoothscale(strip, (w, int(h * 0.22)))
        mx0, mx1 = int(w * 0.2), int(w * 0.88)
        body.fill((0, 0, 0, 0), (mx0, int(h * 0.43), mx1 - mx0, int(h * 0.22)))
        body.blit(fill, (mx0, int(h * 0.43)), (mx0, 0, mx1 - mx0, int(h * 0.22)))
        far_s, near_s = P(0.46, 0.3), P(0.52, 0.31)
        roll = math.sin(sw) * w * 0.045                         # les épaules roulent avec le balancier
        near_s = (near_s[0] - roll, near_s[1] + abs(math.sin(sw)) * h * 0.008)
        far_s = (far_s[0] + roll * 0.6, far_s[1])
        far_h = (far_s[0] + math.sin(sw) * L, far_s[1] + math.cos(sw) * L)       # bras éloigné : en opposition
        near_h = (near_s[0] - math.sin(sw) * L, near_s[1] + math.cos(sw) * L)
        _repose(back, src, arm_rect, sho, far_s, far_h, dark=True)
        _repose(front, src, arm_rect, sho, near_s, near_h)
        gun_at(front, near_h, 18 + math.degrees(sw) * 0.8, 0.85, True)          # canon vers l'avant, un peu bas
    elif kind == 'troisquarts':                                # regarde vers la droite, un peu vers nous
        src = base.copy()
        _erase(body, 0.0, 0.3, 0.3, 0.68)
        _erase(body, 0.78, 0.3, 1.0, 0.68)
        near_s, far_s = P(0.14, 0.3), P(0.88, 0.31)
        roll = math.sin(sw) * w * 0.035
        near_s = (near_s[0] + roll, near_s[1] - max(0.0, math.sin(sw)) * h * 0.012)
        far_s = (far_s[0] - roll * 0.6, far_s[1] - max(0.0, -math.sin(sw)) * h * 0.01)
        near_h = (near_s[0] + math.sin(sw) * L * 0.7, near_s[1] + math.cos(sw) * L)
        far_h = (far_s[0] - math.sin(sw) * L * 0.5, far_s[1] + math.cos(sw) * L * 0.95)
        _repose(back, src, ARM_R, SHO_R, far_s, far_h, dark=True)
        _repose(front, src, ARM_L, SHO_L, near_s, near_h)
        gun_at(front, near_h, -22 - math.degrees(sw) * 0.6, 0.7, False)
    else:                                                      # de face / de dos : bras le long du corps
        src = base.copy()
        _erase(body, 0.0, 0.3, 0.24, 0.68)
        _erase(body, 0.76, 0.3, 1.0, 0.68)
        ls, rs = P(0.12, 0.3), P(0.88, 0.3)
        ls = (ls[0], ls[1] - max(0.0, sw) * h * 0.014)          # l'épaule du bras qui avance remonte
        rs = (rs[0], rs[1] - max(0.0, -sw) * h * 0.014)
        up_l, up_r = max(0.0, sw), max(0.0, -sw)               # le bras qui part vers l'avant se raccourcit
        lh = (ls[0] - w * 0.02, ls[1] + L * (1 - 0.35 * up_l))
        rh = (rs[0] + w * 0.02, rs[1] + L * (1 - 0.35 * up_r))
        lay = back if kind == 'dos' else front
        _repose(front, src, ARM_L, SHO_L, ls, lh, smin=0.6)
        _repose(front, src, ARM_R, SHO_R, rs, rh, smin=0.6)
        gun_at(lay, lh, 70, 0.55, True)                         # canon vers le sol
    mid.blit(body, (pad, 0))
    layers = [back, mid, front]
    if flip:
        layers = [pg.transform.flip(l, True, False) for l in layers]
    return layers


_GUN_NAMES = {}

# index des images dans chaque direction
IDLE = (0, 4)       # 4 images à l'arrêt (respiration, poids du corps)
RUN = (4, 6)        # 6 images de course
FIRE = 10           # recul du tir
HIT = 11            # touché


def gun_name_of(gun):
    return _GUN_NAMES.get(id(gun))


def pick(seq, moving, run_phase, now, firing=False, hit=False, seed=0):
    """Choisit l'image à afficher selon ce que fait le soldat."""
    if hit:
        return seq[HIT]
    if firing:
        return seq[FIRE]
    if moving:
        return seq[RUN[0] + int(run_phase * 1.5) % RUN[1]]
    return seq[IDLE[0] + ((now + seed * 137) // 420) % IDLE[1]]


def _compose(back, body, front, leg_fn, ang, bob, hip, gun_dy=0, gun_ang=0.0, dx=0, pad=(6, 8)):
    """Assemble une image : jambes (animées), puis le buste, et l'arme + les bras qui suivent le buste
    avec un léger décalage (inertie)."""
    w, h = body.get_size()
    s = pg.Surface((w + pad[0] * 2, h + pad[1]), pg.SRCALPHA)
    top = pg.Surface((w, hip + 2), pg.SRCALPHA)
    top.blit(back, (0, 0), (0, 0, w, hip + 2))
    top.blit(body, (0, 0), (0, 0, w, hip + 2))
    ftop = front.subsurface((0, 0, w, hip + 2))
    low_front = front.subsurface((0, hip, w, h - hip))
    leg_fn(s, body.subsurface((0, hip - 5, w, h - hip + 5)), hip - 5 + pad[1] - bob, pad[0])
    base_pt = (pad[0] + w / 2 + dx, pad[1] - bob + hip + 2)
    rot = pg.transform.rotozoom(top, ang, 1.0) if ang else top
    s.blit(rot, rot.get_rect(midbottom=base_pt))
    frot = pg.transform.rotozoom(ftop, ang + gun_ang, 1.0) if (ang + gun_ang) else ftop
    s.blit(frot, frot.get_rect(midbottom=(base_pt[0], base_pt[1] + gun_dy)))
    s.blit(low_front, (pad[0] + dx, pad[1] - bob + hip + gun_dy))
    return s


def _frames(back, body, front, side, face_dir):
    """12 images : 4 à l'arrêt, 6 de course, recul du tir, touché. face_dir : +1 regarde à droite,
    -1 à gauche, 0 de face / de dos."""
    w, h = body.get_size()
    hip = int(h * 0.58)

    def still(s, legs, y, x):
        s.blit(legs, (x, y))

    out = []
    for i in range(4):                       # à l'arrêt : respiration + transfert du poids
        k = math.sin(i * math.pi / 2)
        out.append(_compose(back, body, front, still, k * 0.9, int(round(1 + k * 1.2)), hip,
                            gun_dy=int(round(-k)), gun_ang=-k * 0.8))
    for i in range(6):                       # course
        ph = i * math.tau / 6
        bob = int(abs(math.sin(ph)) * h * 0.03)
        if side:                             # de profil : les deux jambes s'écartent en ciseaux
            kk = math.sin(ph) * 0.36

            def legs_fn(s, legs, y0, x0, kk=kk):
                lh = legs.get_height()
                dim = legs.copy()
                dim.fill((140, 140, 140, 255), special_flags=pg.BLEND_RGBA_MULT)
                for copy, sgn in ((dim, -1), (legs, 1)):
                    for y in range(0, lh, 2):
                        s.blit(copy, (x0 + int(sgn * kk * max(0, y - 5)), y0 + y), (0, y, legs.get_width(), 2))
            ang = -7 * face_dir + math.sin(ph) * 1.5
        else:                                # de face / de trois-quarts / de dos : jambes qui se lèvent
            lift_k = math.sin(ph) * 0.1

            def legs_fn(s, legs, y0, x0, lift_k=lift_k):
                lw, lh = legs.get_size()
                half = lw // 2
                lift = int(lift_k * lh)
                for xx, up in ((0, max(0, lift)), (half, max(0, -lift))):
                    part = legs.subsurface((xx, 0, lw - half if xx else half, lh))
                    part = pg.transform.smoothscale(part, (part.get_width(), max(1, lh - up)))
                    s.blit(part, (x0 + xx, y0))
            ang = -3 * face_dir + math.sin(ph) * 3.5
        out.append(_compose(back, body, front, legs_fn, ang, bob, hip,
                            gun_dy=int(round(math.cos(2 * ph) * 2)), gun_ang=math.sin(ph) * 2.2,
                            dx=int(round(math.sin(ph) * 1.5))))
    # recul du tir : le buste encaisse, le canon remonte
    out.append(_compose(back, body, front, still, 3 * face_dir, 1, hip, gun_dy=-3, gun_ang=6 * face_dir if face_dir else 0,
                        dx=-2 * face_dir))
    # touché : le corps se tord et se tasse
    out.append(_compose(back, body, front, still, 8 * (face_dir or 1), -2, hip, gun_dy=3, gun_ang=-5 * (face_dir or 1)))
    return out


def fall_frame(img, k, side=1):
    """Chute simple : l'image bascule de 0 à 90 degrés (k de 0 à 1)."""
    a = int(round(90 * min(1.0, k) / 10)) * 10 * side
    return pg.transform.rotate(img, a) if a else img


# =============================================================================
#  MORTS : plusieurs façons de tomber selon l'arme qui a tué
# =============================================================================
DEATH_STYLES = ('crumple', 'headshot', 'blown', 'riddled', 'kneel', 'spin', 'vaporize', 'gib')


def death_style(weapon, hs=False, dist=5.0):
    """Choisit la façon de mourir selon l'arme, le tir à la tête et la distance du tireur."""
    r = random.random()
    if weapon == 'plasma':
        return 'vaporize' if hs or r < 0.6 else 'blown'
    if weapon == 'shotgun':
        return 'gib' if dist < 2.3 and r < 0.6 else 'blown'
    if hs:
        return 'headshot'
    if weapon == 'sniper':
        return 'blown' if r < 0.7 else 'spin'
    if weapon == 'couteau':
        return 'kneel'
    if weapon == 'mitrailleur':
        return 'riddled' if r < 0.65 else 'spin'
    if weapon == 'pistolet':
        return 'crumple' if r < 0.45 else ('spin' if r < 0.75 else 'kneel')
    return 'crumple'


def soldier_frames(color, weapon):
    """{'views': [8 x 12 images (voir IDLE, RUN, FIRE, HIT)], 'muzzle': [8 x (fx, fy)]} pour une couleur et une arme."""
    key = (color, weapon)
    if key in _FRAMES:
        return _FRAMES[key]
    from playerskin import player_views
    views = player_views(color)
    wname = weapon if weapon in GUN_LEN else 'pistolet'
    gun = gun_side(wname, int(FRAME_H * GUN_LEN.get(wname, 0.6) * 0.56))
    _GUN_NAMES[id(gun)] = weapon
    # 8 directions -> image de base et pose (0 = de face, puis sens horaire vu de dessus)
    layout = [('face', False), ('troisquarts', False), ('profil', True), ('profil', True),
              ('dos', False), ('profil', False), ('profil', False), ('troisquarts', True)]
    cache = {}
    out_views, out_muzzle = [], []
    for i, (kind, flip) in enumerate(layout):
        ck = (kind, flip)
        if ck not in cache:
            src = {'face': 0, 'troisquarts': 1, 'profil': 5, 'dos': 4}[kind]      # images non retournées
            base = _scale_h(views[src], FRAME_H)
            face_src = _scale_h(views[0], FRAME_H)
            back, body, front, mz = _hold(base, gun, kind, flip, wname, face_src)
            if kind == 'profil':
                face_dir = 1 if flip else -1
            elif kind == 'troisquarts':
                face_dir = -1 if flip else 1
            else:
                face_dir = 0
            fr = _frames(back, body, front, kind == 'profil', face_dir)
            bw, bh = body.get_size()
            fw, fh = fr[0].get_size()
            mz = ((mz[0] * bw + 6) / fw, (mz[1] * bh + 8) / fh)
            cache[ck] = (fr, mz)
        frames, mz = cache[ck]
        out_views.append(frames)
        out_muzzle.append(mz)
    res = {'views': out_views, 'muzzle': out_muzzle}
    if len(_FRAMES) > 24:
        _FRAMES.clear()
    _FRAMES[key] = res
    return res
