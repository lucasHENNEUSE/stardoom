"""Apparence de l'autre joueur (coopératif) : 4 images du soldat -> 8 directions, recolorées.

Seule l'armure (pixels verts / olive) change de teinte : le sang, la peau, le cuir et le métal restent.
"""
import numpy as np
import pygame as pg

SKIN_DIR = 'resources/sprites/joueur/'
COLORS = [            # nom, teinte cible (degrés) ou mode spécial, couleur d'affichage (menu, nom au-dessus)
    ('VERT', None, (110, 160, 80)),
    ('ROUGE', 2, (220, 50, 40)),
    ('BLEU', 215, (60, 120, 230)),
    ('JAUNE', 50, (235, 205, 60)),
    ('ORANGE', 24, (240, 130, 40)),
    ('VIOLET', 280, (160, 80, 220)),
    ('CYAN', 185, (60, 210, 230)),
    ('ROSE', 325, (240, 110, 180)),
    ('BLANC', 'white', (235, 235, 235)),
    ('NOIR', 'black', (70, 70, 76)),
]
COLOR_NAMES = [c[0] for c in COLORS]
_CACHE = {}


def color_rgb(name):
    for n, _, rgb in COLORS:
        if n == name:
            return rgb
    return COLORS[0][2]


def _recolor(img, mode):
    if mode is None:
        return img.copy()
    rgb = pg.surfarray.array3d(img).astype(np.float32) / 255.0
    alpha = pg.surfarray.array_alpha(img)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    d = mx - mn + 1e-6
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60.0
    s = np.where(mx > 0, d / (mx + 1e-6), 0)
    v = mx
    armor = (h > 30) & (h < 180) & (s > 0.05) & (alpha > 0)        # l'armure olive / verte (même sombre)
    soft = np.clip((s - 0.05) / 0.12, 0, 1)                        # transition douce aux bords
    if mode == 'white':
        s2, v2, h2 = s * 0.12, np.minimum(1.0, v * 1.55 + 0.12), h
    elif mode == 'black':
        s2, v2, h2 = s * 0.25, v * 0.42, h
    else:
        h2 = np.full_like(h, float(mode))
        s2 = np.minimum(1.0, s * 1.4 + 0.3)
        v2 = np.minimum(1.0, v * 1.12)
    hh = (h2 / 60.0) % 6
    c = v2 * s2
    x = c * (1 - np.abs(hh % 2 - 1))
    m = v2 - c
    zero = np.zeros_like(c)
    sec = hh.astype(np.int32)
    rr = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4, sec == 5], [c, x, zero, zero, x, c])
    gg = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4, sec == 5], [x, c, c, x, zero, zero])
    bb = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4, sec == 5], [zero, zero, x, c, c, x])
    new = np.stack([rr + m, gg + m, bb + m], axis=-1)
    k = (armor * soft)[..., None]
    out = rgb * (1 - k) + new * k
    surf = img.copy()
    pix = pg.surfarray.pixels3d(surf)
    pix[:] = (np.clip(out, 0, 1) * 255).astype(np.uint8)
    del pix
    return surf


def player_views(color):
    """8 images (index 0 = on le voit de face, puis dans le sens des aiguilles d'une montre vu de dessus)."""
    if color in _CACHE:
        return _CACHE[color]
    mode = next((m for n, m, _ in COLORS if n == color), None)
    base = {}
    for name in ('face', 'profil', 'dos', 'troisquarts'):
        img = pg.image.load(SKIN_DIR + name + '.png').convert_alpha()
        img = img.subsurface(img.get_bounding_rect()).copy()
        base[name] = _recolor(img, mode)
    flip = lambda s: pg.transform.flip(s, True, False)
    # le profil d'origine regarde vers la gauche de l'image ; le trois-quarts vers la droite
    views = [base['face'], base['troisquarts'], flip(base['profil']), flip(base['profil']),
             base['dos'], base['profil'], base['profil'], flip(base['troisquarts'])]
    _CACHE[color] = views
    return views
