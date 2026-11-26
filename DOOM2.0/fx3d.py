"""Effets en 3D dans le monde : traçantes, chiffres de dégâts, étincelles d'impact, anneaux au sol.

Chaque point (x, y, z) du monde est projeté à l'écran comme les sprites du moteur ; les morceaux
cachés derrière un mur (profondeur du rayon de la colonne) ne sont pas dessinés.
"""
import math
import random

import pygame as pg

import raycasting as rcmod
from settings import WIDTH, HEIGHT, HALF_WIDTH, SCALE, NUM_RAYS, HALF_NUM_RAYS


def project(game, x, y, z):
    """(x, y, z) -> (sx, sy, profondeur) ou None (derrière la caméra)."""
    p = game.player
    rc = game.raycasting
    dx, dy = x - p.x, y - p.y
    dist = math.hypot(dx, dy)
    delta = (math.atan2(dy, dx) - p.angle + math.pi) % math.tau - math.pi
    nd = dist * math.cos(delta)
    if nd < 0.12:
        return None
    sx = (HALF_NUM_RAYS + delta / rcmod.DELTA_ANGLE) * SCALE
    sy = rc.horizon - (z - rc.eye) * rcmod.SCREEN_DIST / nd
    return sx, sy, nd


_SHADOWS = {}


def shadow(game, x, y, radius=0.3, alpha=120):
    """Ombre au sol sous un personnage / un objet, en vraie perspective (ellipse aplatie selon la
    distance et la hauteur des yeux), triée et masquée par le relief comme un sprite."""
    p = game.player
    fz = game.map.floor_at(x, y)
    d = math.hypot(x - p.x, y - p.y)
    if d < 0.4 or d > 22:
        return
    ux, uy = (x - p.x) / d, (y - p.y) / d
    near = project(game, x - ux * radius, y - uy * radius, fz)
    far = project(game, x + ux * radius, y + uy * radius, fz)
    side = project(game, x - uy * radius, y + ux * radius, fz)
    mid = project(game, x, y, fz)
    if not (near and far and side and mid):
        return
    w = int(abs(side[0] - mid[0]) * 2)
    h = int(abs(near[1] - far[1]))
    if w < 4 or w > WIDTH * 1.5 or h < 1:
        return
    w -= w % 2
    h = max(2, h - h % 2)
    key = (w, h, alpha)
    img = _SHADOWS.get(key)
    if img is None:
        img = pg.Surface((w, h), pg.SRCALPHA)
        for i in range(4):                               # bord adouci
            k = i / 4
            pg.draw.ellipse(img, (0, 0, 0, int(alpha * (0.35 + 0.65 * k))),
                            (w * k * 0.18, h * k * 0.18, w * (1 - k * 0.36), h * (1 - k * 0.36)))
        if len(_SHADOWS) > 400:
            _SHADOWS.clear()
        _SHADOWS[key] = img
    game.raycasting.objects_to_render.append((mid[2] + 0.04, img, (mid[0] - w / 2, (near[1] + far[1]) / 2 - h / 2), 1))


def visible_at(game, sx, depth):
    col = int(sx // SCALE)
    if not 0 <= col < NUM_RAYS:
        return False
    try:
        return depth < game.raycasting.depths[col] + 0.05
    except (IndexError, TypeError):
        return True


class FX3D:
    def __init__(self, game):
        self.game = game
        self.tracers = []       # [x0, y0, z0, x1, y1, z1, couleur, né, durée, épaisseur]
        self.numbers = []       # [x, y, z, texte, couleur, né, grand]
        self.sparks = []        # [x, y, z, vx, vy, vz, né, durée, couleur]
        self.rings = []         # [x, y, rayon, couleur, durée restante (None = permanent), épaisseur]
        self.font = None
        self.big = None
        self.layer = None

    def clear(self):
        self.tracers.clear()
        self.numbers.clear()
        self.sparks.clear()

    # ------------------------------------------------------------ ajout
    def tracer(self, a, b, color=(255, 220, 140), life=110, width=2):
        self.tracers.append([*a, *b, color, pg.time.get_ticks(), life, width])
        self.tracers = self.tracers[-60:]

    def number(self, x, y, z, text, color=(255, 230, 90), big=False):
        self.numbers.append([x + random.uniform(-0.12, 0.12), y + random.uniform(-0.12, 0.12), z, str(text),
                             color, pg.time.get_ticks(), big])
        self.numbers = self.numbers[-30:]

    def casing(self, x, y, z, ang):
        """Douille éjectée sur le côté du tireur : elle monte un peu puis tombe au sol."""
        a = ang + math.pi / 2
        self.sparks.append([x, y, z, math.cos(a) * 0.0012, math.sin(a) * 0.0012, 0.0016, pg.time.get_ticks(),
                            650, (220, 170, 70)])

    def impact(self, x, y, z, color=(255, 210, 120), n=7):
        now = pg.time.get_ticks()
        for _ in range(n):
            a = random.uniform(0, math.tau)
            sp = random.uniform(0.001, 0.003)
            self.sparks.append([x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.0005, 0.003), now,
                                random.uniform(200, 420), color])
        self.sparks = self.sparks[-160:]

    # ------------------------------------------------------------ rendu
    def draw(self, screen):
        g = self.game
        now = pg.time.get_ticks()
        if self.font is None:
            self.font = pg.font.SysFont('dejavusansmono,consolas,monospace', 16, bold=True)
            self.big = pg.font.SysFont('dejavusansmono,consolas,monospace', 24, bold=True)
        if self.layer is None:
            self.layer = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        layer = self.layer
        layer.fill((0, 0, 0, 0))
        drew = False
        # anneaux au sol (zone de la colline, apparitions)
        for r in self.rings:
            x, y, rad, col, _, wdt = r
            fz = g.map.floor_at(x, y) + 0.02
            pts = []
            for i in range(41):
                a = i * math.tau / 40 + now * 0.0003
                q = project(g, x + math.cos(a) * rad, y + math.sin(a) * rad, fz)
                if q and visible_at(g, q[0], q[2]):
                    pts.append((q[0], q[1]))
                else:
                    if len(pts) > 1:
                        pg.draw.lines(layer, (*col, 200), False, pts, wdt)
                        drew = True
                    pts = []
            if len(pts) > 1:
                pg.draw.lines(layer, (*col, 200), False, pts, wdt)
                drew = True
        # traçantes
        keep = []
        for t in self.tracers:
            age = now - t[7]
            if age > t[8]:
                continue
            keep.append(t)
            k = 1 - age / t[8]
            col = t[6]
            n = 14
            prev = None
            seg = []
            for i in range(n + 1):
                u = i / n
                q = project(g, t[0] + (t[3] - t[0]) * u, t[1] + (t[4] - t[1]) * u, t[2] + (t[5] - t[2]) * u)
                ok = q is not None and visible_at(g, q[0], q[2])
                if ok:
                    seg.append((q[0], q[1]))
                if (not ok or i == n) and len(seg) > 1:
                    pg.draw.lines(layer, (*col, int(90 * k)), False, seg, t[9] + 4)
                    pg.draw.lines(layer, (255, 255, 235, int(230 * k)), False, seg, t[9])
                    drew = True
                if not ok:
                    seg = []
                prev = q
        self.tracers = keep
        # étincelles
        sk = []
        dt = g.delta_time
        for s in self.sparks:
            age = now - s[6]
            if age > s[7]:
                continue
            s[0] += s[3] * dt
            s[1] += s[4] * dt
            s[2] += s[5] * dt
            s[5] -= 0.00002 * dt
            q = project(g, s[0], s[1], s[2])
            if q and visible_at(g, q[0], q[2]):
                rr = max(1, int(3 / max(0.5, q[2])) + 1)
                pg.draw.circle(layer, (*s[8], int(255 * (1 - age / s[7]))), (int(q[0]), int(q[1])), rr)
                drew = True
            sk.append(s)
        self.sparks = sk
        if drew:
            screen.blit(layer, (0, 0))
        # chiffres de dégâts (montent et s'effacent)
        nk = []
        for n_ in self.numbers:
            age = now - n_[5]
            if age > 900:
                continue
            nk.append(n_)
            q = project(g, n_[0], n_[1], n_[2] + age * 0.0006)
            if not q or not visible_at(g, q[0], q[2]):
                continue
            f = self.big if n_[6] else self.font
            img = f.render(n_[3], True, n_[4])
            sh = f.render(n_[3], True, (0, 0, 0))
            a = int(255 * min(1, (900 - age) / 300))
            img.set_alpha(a)
            sh.set_alpha(a)
            sc = 1 + max(0, 1 - age / 120) * 0.6                 # petit « pop » à l'apparition
            if sc > 1.02:
                img = pg.transform.smoothscale(img, (int(img.get_width() * sc), int(img.get_height() * sc)))
            r = img.get_rect(center=(q[0], q[1]))
            screen.blit(sh, r.move(2, 2))
            screen.blit(img, r)
        self.numbers = nk
