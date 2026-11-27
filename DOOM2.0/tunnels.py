"""Tunnels vus en profondeur.

- make_dock_hole(base) : texture murale de la station Kepler — le trou découpé au chalumeau dans la coque
  (bord encore rougeoyant, coulures de métal fondu) et, derrière, le tunnel d'arrimage qui s'enfonce en
  perspective (anneaux qui rapetissent, nervures, grille au sol, sas éclairé du vaisseau tout au fond).
- TunnelLayers : le tunnel des champions du colisée. Plusieurs arches posées à des profondeurs différentes
  (vraie parallaxe quand on bouge), un fond noir où brûlent des torches, du plus proche au plus lointain.
"""
import math
import random

import pygame as pg

DOCK_HOLE = 135                       # code de mur : le trou d'arrimage dans la coque de Kepler


def _lerp_col(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def make_dock_hole(base, T=256):
    """Trou d'arrimage découpé dans la paroi `base`, avec le tunnel qui s'enfonce derrière."""
    rng = random.Random(30)
    s = pg.transform.smoothscale(base, (T, T)).copy()
    cx, cy, R = T // 2, int(T * 0.52), int(T * 0.4)
    scorch = pg.Surface((T, T), pg.SRCALPHA)                     # coque noircie autour de la découpe
    for i in range(14):
        k = i / 14
        pg.draw.circle(scorch, (20, 12, 8, int(14 + 10 * k)), (cx, cy), int(R * (1.5 - 0.45 * k)))
    s.blit(scorch, (0, 0))
    tun = pg.Surface((T, T), pg.SRCALPHA)
    vx, vy = cx + 6, cy - 4                                      # point de fuite (légèrement décalé)
    pg.draw.circle(tun, (8, 9, 12), (cx, cy), R)
    n = 9
    for i in range(n):                                           # anneaux du tunnel, du plus proche au plus loin
        k = 0.8 ** (i + 1)
        r = int(R * k)
        x = int(cx + (vx - cx) * (1 - k))
        y = int(cy + (vy - cy) * (1 - k))
        light = 1 - i / n
        col = _lerp_col((14, 16, 20), (120, 128, 140), light ** 1.6)
        pg.draw.circle(tun, (*_lerp_col((6, 7, 10), (52, 56, 64), light ** 1.4), 255), (x, y), r)
        pg.draw.circle(tun, (*col, 255), (x, y), r, max(1, int(5 * light)))
        if i % 2 == 0 and r > 10:                                # petites lampes jaunes sur les anneaux
            for a in (0.6, 2.55):
                lx, ly = x + math.cos(a) * r * 0.86, y + math.sin(a) * r * 0.86
                pg.draw.circle(tun, (255, 200, 90, 255), (int(lx), int(ly)), max(1, int(3 * light)))
    for j in range(12):                                          # nervures qui filent vers le fond
        a = j * math.tau / 12
        x0, y0 = cx + math.cos(a) * R, cy + math.sin(a) * R
        x1, y1 = vx + math.cos(a) * R * 0.13, vy + math.sin(a) * R * 0.13
        pg.draw.line(tun, (30, 33, 40, 255), (x0, y0), (x1, y1), 2)
    grate = [(cx - R * 0.7, cy + R * 0.7), (cx + R * 0.7, cy + R * 0.7),
             (vx + R * 0.09, vy + R * 0.11), (vx - R * 0.09, vy + R * 0.11)]
    pg.draw.polygon(tun, (40, 44, 48, 255), grate)               # passerelle grillagée au sol
    for i in range(1, 8):
        k = 0.8 ** i
        y = cy + R * 0.7 * k + (vy + R * 0.11 - (cy + R * 0.7)) * 0 + (vy - cy) * (1 - k)
        hw = R * 0.7 * k
        xx = cx + (vx - cx) * (1 - k)
        pg.draw.line(tun, (70, 74, 80, 255), (xx - hw, y), (xx + hw, y), 1)
    glow = pg.Surface((T, T), pg.SRCALPHA)                       # le sas éclairé du vaisseau, tout au fond
    for i in range(8, 0, -1):
        pg.draw.circle(glow, (160, 210, 255, 14 + i * 10), (vx, vy), int(R * 0.05 * i))
    pg.draw.circle(glow, (235, 248, 255, 255), (vx, vy), max(2, int(R * 0.08)))
    tun.blit(glow, (0, 0))
    mask = pg.Surface((T, T), pg.SRCALPHA)                       # le tunnel n'apparaît QUE dans le trou
    pg.draw.circle(mask, (255, 255, 255, 255), (cx, cy), R)
    tun.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    s.blit(tun, (0, 0))
    for i in range(6):                                           # bord de la découpe : métal encore chaud
        k = i / 6
        col = _lerp_col((255, 230, 140), (90, 30, 10), k)
        pg.draw.circle(s, col, (cx, cy), R + i, 1)
    pg.draw.circle(s, (40, 30, 24), (cx, cy), R + 7, 2)
    for _ in range(9):                                           # coulures de métal fondu
        a = rng.uniform(0.3, math.pi - 0.3)
        x = cx + math.cos(a) * R
        y = cy + math.sin(a) * R
        L = rng.randint(6, 22)
        pg.draw.line(s, (255, 150, 50), (x, y), (x, y + L), 2)
        pg.draw.circle(s, (255, 210, 120), (int(x), int(y + L)), 2)
    return s


# =============================================================================
#  LE TUNNEL DES CHAMPIONS (colisée) : arches en couches, vraie parallaxe
# =============================================================================
def _arch(W, H, hole, stone=(92, 70, 52), seed=0, torch=False):
    """Une arche de pierre (cadre) dont le centre `hole` (fraction de largeur) est transparent."""
    rng = random.Random(seed)
    s = pg.Surface((W, H), pg.SRCALPHA)
    s.fill((*stone, 255))
    for _ in range(int(W * H / 900)):                            # blocs de pierre
        x, y = rng.randrange(W), rng.randrange(H)
        c = tuple(max(0, min(255, v + rng.randint(-22, 14))) for v in stone)
        pg.draw.rect(s, (*c, 255), (x, y, rng.randint(18, 46), rng.randint(10, 22)))
    for y in range(0, H, 22):
        pg.draw.line(s, (40, 30, 22, 255), (0, y), (W, y), 1)
    hw = int(W * hole / 2)
    top = int(H * 0.18)
    cx = W // 2
    pg.draw.rect(s, (0, 0, 0, 0), (cx - hw, top + hw // 2, hw * 2, H))           # ouverture
    pg.draw.ellipse(s, (0, 0, 0, 0), (cx - hw, top, hw * 2, hw))                  # voûte arrondie
    pg.draw.arc(s, (30, 22, 16, 255), (cx - hw - 3, top - 3, hw * 2 + 6, hw + 6), 0, math.pi, 5)
    pg.draw.line(s, (30, 22, 16, 255), (cx - hw - 2, top + hw // 2), (cx - hw - 2, H), 5)
    pg.draw.line(s, (30, 22, 16, 255), (cx + hw + 2, top + hw // 2), (cx + hw + 2, H), 5)
    if torch:                                                    # torches de part et d'autre
        for tx in (cx - hw - 26, cx + hw + 26):
            pg.draw.rect(s, (60, 40, 25, 255), (tx - 4, int(H * 0.45), 8, 30))
            for r, a in ((26, 40), (16, 90), (8, 200)):
                pg.draw.circle(s, (255, 150, 40, a), (tx, int(H * 0.42)), r)
            pg.draw.circle(s, (255, 240, 180, 255), (tx, int(H * 0.42)), 4)
    return s


def _back(W, H):
    """Le fond du tunnel : noir, une lueur rouge tout au loin, le sol de sable qui s'enfonce."""
    s = pg.Surface((W, H), pg.SRCALPHA)
    for y in range(H):
        k = abs(y - H * 0.55) / (H * 0.55)
        s.fill((int(18 * (1 - k)), int(4 * (1 - k)), int(4 * (1 - k)), 255), (0, y, W, 1))
    for i in range(10, 0, -1):
        pg.draw.ellipse(s, (120, 20, 10, 10 + i * 4), (W // 2 - i * 9, int(H * 0.5) - i * 5, i * 18, i * 10))
    pg.draw.polygon(s, (52, 38, 26, 255), [(0, H), (W, H), (W * 0.56, H * 0.62), (W * 0.44, H * 0.62)])
    return s


class TunnelLayers:
    """Couches du tunnel posées dans la fosse : (profondeur y, image, échelle). Plus c'est loin, plus
    l'arche est petite et sombre : en bougeant, les couches glissent les unes sur les autres."""

    def __init__(self, game, x0=25.5, layers=((12.75, 0.62, 1.75, True), (12.25, 0.55, 1.75, False),
                                                (11.75, 0.48, 1.75, True), (11.3, 0.42, 1.75, False))):
        from sprite_object import SpriteObject, floor_shift
        self.sprites = []
        W, H = 480, 280
        back = SpriteObject(game, pos=(x0, 11.04), scale=1.75, shift=floor_shift(1.75), image=_back(W, H))
        back.IMAGE_RATIO = 3.0 / 1.75
        back.image = pg.transform.smoothscale(back.image, (int(H * 3.0 / 1.75), H))
        back.IMAGE_RATIO = back.image.get_width() / back.image.get_height()
        self.sprites.append(back)
        for i, (y, hole, sc, torch) in enumerate(reversed(layers)):
            depth = (12.9 - y) / 1.7                             # 0 = devant, 1 = au fond
            stone = _lerp_col((96, 74, 54), (34, 26, 20), depth)
            img = _arch(int(H * 3.0 / sc), H, hole, stone, seed=i, torch=torch)
            spr = SpriteObject(game, pos=(x0, y), scale=sc, shift=floor_shift(sc), image=img)
            spr.emit_light = False
            self.sprites.append(spr)

    def add_to(self, oh):
        for s in self.sprites:
            oh.add_sprite(s)
