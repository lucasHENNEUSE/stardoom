"""Effets visuels du pilotage (chapitre 3) : nuages volumineux, mer de nuages, boules de feu animées,
fissures de verrière, décor du spatioport pour le décollage. Tout est généré au lancement."""
import math
import random

import numpy as np
import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES


def _noise(w, h, cells, rng):
    small = (rng.random((max(2, int(cells * w / h)), cells)) * 255).astype(np.uint8)
    surf = pg.surfarray.make_surface(np.stack([small] * 3, -1))
    big = pg.transform.smoothscale(surf, (w, h))
    return pg.surfarray.array3d(big)[:, :, 0].astype(np.float32) / 255        # (w, h)


def _fbm(w, h, rng, octaves=((3, 0.5), (7, 0.28), (16, 0.15), (34, 0.07))):
    return sum(_noise(w, h, c, rng) * a for c, a in octaves)


def make_cloud(seed, w=340, h=200, lit=(255, 214, 186), shade=(118, 58, 62), dense=1.0):
    """Cumulus : densité fractale dans une forme bombée (dessus arrondi, base plus plate),
    dessus éclairé par le soleil, base dans l'ombre, bords effilochés."""
    rng = np.random.RandomState(seed)
    xs = np.linspace(-1, 1, w)[:, None]
    ys = np.linspace(-1, 1, h)[None, :]
    shape = 1 - (xs ** 2 + (np.where(ys < 0.25, ys * 1.15, (ys - 0.25) * 2.6 + 0.29)) ** 2)   # base aplatie
    d = _fbm(w, h, rng) * 1.25 + shape * 0.95 - 0.95
    d *= dense
    alpha = np.clip((d - 0.0) * 3.2, 0, 1)
    # éclairage : le soleil vient d'en haut à droite -> on compare la densité à celle d'un point décalé
    shifted = np.roll(np.roll(d, -6, axis=1), 5, axis=0)
    light = np.clip(0.55 + (d - shifted) * 3.5 + (0.35 - ys) * 0.45, 0, 1.15)
    rgb = np.empty((w, h, 3), np.float32)
    for c in range(3):
        rgb[:, :, c] = shade[c] + (lit[c] - shade[c]) * light
    surf = pg.Surface((w, h), pg.SRCALPHA)
    pg.surfarray.pixels3d(surf)[:] = np.clip(rgb, 0, 255).astype(np.uint8)
    pg.surfarray.pixels_alpha(surf)[:] = (alpha ** 0.9 * 235).astype(np.uint8)
    return surf


def make_cloud_set(n=8, **kw):
    return [make_cloud(500 + i, **kw) for i in range(n)]


def make_cloud_sea(clouds, width=WIDTH * 2, height=230, seed=3):
    """Bande de mer de nuages (vue de dessus, s'étend jusqu'à l'horizon), raccordable horizontalement."""
    rng = random.Random(seed)
    sea = pg.Surface((width, height), pg.SRCALPHA)
    for row in range(5):
        y = int(height * (0.05 + row * 0.2))
        sc = 0.35 + row * 0.35
        for _ in range(int(14 / (0.6 + row * 0.4))):
            c = rng.choice(clouds)
            img = pg.transform.smoothscale(c, (int(c.get_width() * sc), int(c.get_height() * sc * 0.6)))
            x = rng.randint(-img.get_width() // 2, width)
            for dx in (0, -width, width):                     # raccord sans couture
                sea.blit(img, (x + dx, y - img.get_height() // 2))
    return sea


def make_fireball_frames(n=8, size=96, seed=7):
    """Boule de feu animée : coeur blanc-jaune, flammes orange-rouge qui lèchent les bords."""
    rng = random.Random(seed)
    frames = []
    for f in range(n):
        s = pg.Surface((size, size), pg.SRCALPHA)
        c = size // 2
        for _ in range(26):                                    # langues de flamme
            a = rng.uniform(0, math.tau)
            r = rng.uniform(0.18, 0.42) * size
            d = rng.uniform(0.0, 0.2) * size
            col = rng.choice([(255, 90, 20, 120), (255, 140, 30, 140), (220, 50, 10, 110)])
            pg.draw.circle(s, col, (int(c + math.cos(a) * d), int(c + math.sin(a) * d)), int(r))
        for r, col in ((0.30, (255, 190, 60, 220)), (0.21, (255, 235, 140, 240)), (0.12, (255, 255, 235, 255))):
            pg.draw.circle(s, col, (c + rng.randint(-2, 2), c + rng.randint(-2, 2)), int(r * size))
        frames.append(s)
    return frames


def make_glow(radius, color, strength=180):
    s = pg.Surface((radius * 2, radius * 2), pg.SRCALPHA)
    for i in range(radius, 0, -2):
        a = int(strength * (1 - i / radius) ** 2)
        pg.draw.circle(s, (*color, a), (radius, radius), i)
    return s


def crack_lines(x, y, rng, size=1.0):
    """Fissure en étoile sur la verrière : segments ramifiés autour du point d'impact."""
    lines = []
    for _ in range(rng.randint(6, 10)):
        a = rng.uniform(0, math.tau)
        L = rng.uniform(40, 130) * size
        px, py = x, y
        steps = rng.randint(3, 6)
        for s in range(steps):
            a += rng.uniform(-0.45, 0.45)
            nx, ny = px + math.cos(a) * L / steps, py + math.sin(a) * L / steps
            lines.append(((px, py), (nx, ny)))
            if rng.random() < 0.35:                                # branche
                b = a + rng.choice((-1, 1)) * rng.uniform(0.6, 1.2)
                lines.append(((nx, ny), (nx + math.cos(b) * L * 0.25, ny + math.sin(b) * L * 0.25)))
            px, py = nx, ny
    for k in range(2):                                             # cercles concentriques d'éclatement
        r = (14 + k * 16) * size
        pts = [(x + math.cos(t) * r * rng.uniform(0.8, 1.2), y + math.sin(t) * r * rng.uniform(0.8, 1.2))
               for t in np.linspace(0, math.tau, 12)]
        for i in range(len(pts) - 1):
            if rng.random() < 0.75:
                lines.append((pts[i], pts[i + 1]))
    return lines


def make_spaceport(width=WIDTH, height=HEIGHT):
    """Décor du décollage : ciel crépusculaire rouge, horizon du spatioport (tours, hangars, lumières),
    aire d'envol en perspective."""
    s = pg.Surface((width, height))
    hz = int(height * 0.55)
    for y in range(hz):                                            # ciel
        k = y / hz
        s.fill((int(40 + 150 * k), int(12 + 50 * k), int(20 + 30 * k)), (0, y, width, 1))
    sun = make_glow(160, (255, 170, 110), 200)
    s.blit(sun, (int(width * 0.78) - 160, hz - 220))
    pg.draw.circle(s, (255, 225, 190), (int(width * 0.78), hz - 60), 34)
    rng = random.Random(11)
    for i in range(14):                                            # silhouettes : tours et hangars
        x = rng.randint(0, width)
        w = rng.randint(30, 110)
        h = rng.randint(20, 120)
        pg.draw.rect(s, (28, 14, 16), (x, hz - h, w, h))
        for _ in range(rng.randint(1, 5)):
            s.fill((255, rng.randint(120, 220), 90), (x + rng.randint(3, max(4, w - 4)), hz - rng.randint(4, max(5, h - 2)), 2, 2))
    pg.draw.rect(s, (32, 16, 18), (int(width * 0.18), hz - 170, 18, 170))       # tour de contrôle
    pg.draw.rect(s, (40, 20, 22), (int(width * 0.18) - 22, hz - 190, 62, 26))
    s.fill((255, 70, 50), (int(width * 0.18) + 6, hz - 196, 6, 6))
    for y in range(hz, height):                                    # sol
        k = (y - hz) / (height - hz)
        s.fill((int(70 + 40 * k), int(32 + 18 * k), int(26 + 12 * k)), (0, y, width, 1))
    cx = width // 2
    for i in range(-6, 7):                                         # lignes de l'aire en perspective
        pg.draw.line(s, (120, 80, 60), (cx + i * 12, hz), (cx + i * 260, height), 2)
    for j in range(1, 9):
        y = hz + int((height - hz) * (j / 9) ** 2)
        pg.draw.line(s, (110, 70, 55), (0, y), (width, y), 1)
    for side in (-1, 1):                                           # balises lumineuses de l'aire
        for j in range(1, 9):
            t = (j / 9) ** 2
            x = cx + side * int(40 + 520 * t)
            y = hz + int((height - hz) * t)
            pg.draw.circle(s, (255, 200, 80), (x, y), max(1, int(1 + 4 * t)))
    return s


def make_glow_rgb(radius, color, strength=1.0):
    """Halo lumineux pour un mélange ADDITIF : fond noir -> couleur au centre (dégradé doux)."""
    s = pg.Surface((radius * 2, radius * 2))
    s.fill((0, 0, 0))
    for i in range(radius, 0, -1):
        k = strength * (1 - i / radius) ** 2.2
        pg.draw.circle(s, tuple(min(255, int(c * k)) for c in color), (radius, radius), i)
    return s


# ---------------------------------------------------------------------------
# HYPERESPACE : tunnel de nébuleuse (texture périodique projetée en coordonnées polaires)
# ---------------------------------------------------------------------------
def make_tunnel_texture(size=256, seed=41):
    """Nébuleuse bleue / violette, PÉRIODIQUE (bruit 1/f par FFT) : pas de couture dans le tunnel."""
    rng = np.random.RandomState(seed)
    f = np.fft.fftfreq(size)
    fx, fy = np.meshgrid(f, f, indexing='ij')
    amp = 1.0 / np.maximum(np.hypot(fx, fy * 0.35), 1 / size) ** 1.6      # étiré dans le sens de la profondeur
    spec = amp * np.exp(2j * np.pi * rng.rand(size, size))
    n = np.real(np.fft.ifft2(spec))
    n = (n - n.min()) / (n.max() - n.min())
    streak = np.real(np.fft.ifft2((1.0 / np.maximum(np.abs(fx), 1 / size) ** 1.2) *
                                  (np.abs(fy) < 2 / size) * np.exp(2j * np.pi * rng.rand(size, size))))
    streak = (streak - streak.min()) / (streak.max() - streak.min())       # filaments lumineux
    v = np.clip(n ** 1.6 * 1.3 + (streak > 0.82) * (streak - 0.82) * 4, 0, 1.6)
    col = np.empty((size, size, 3), np.float32)
    col[..., 0] = 40 + 150 * v ** 2.2                                      # violet -> bleu -> blanc
    col[..., 1] = 60 + 170 * v ** 1.6
    col[..., 2] = 120 + 135 * v ** 0.8
    return np.clip(col, 0, 255)


class Hyperspace:
    """Rendu du saut : charge (étoiles qui s'allongent légèrement, lueur), flash, tunnel, sortie."""

    def __init__(self, w=250, h=141):
        self.w, self.h = w, h
        self.tex = make_tunnel_texture()
        T = self.tex.shape[0]
        xs = (np.arange(w) - w / 2) / (h / 2)
        ys = (np.arange(h) - h / 2) / (h / 2)
        X, Y = np.meshgrid(xs, ys, indexing='ij')                     # (w, h)
        r = np.sqrt(X * X + Y * Y) + 1e-3
        self.u = (np.arctan2(Y, X) / (2 * np.pi) * T * 2).astype(np.float32)   # tour du tunnel
        self.v = (T * 0.5 / r).astype(np.float32)                             # profondeur
        self.fade = np.clip(r * 1.6, 0, 1).astype(np.float32)                  # le fond est lointain et lumineux
        self.core = np.clip(1 - r * 2.2, 0, 1).astype(np.float32) ** 2
        self.T = T

    def frame(self, t, rot, speed):
        """Image du tunnel (Surface w x h). t en ms."""
        T = self.T
        u = (self.u + rot * T).astype(np.int32) & (T - 1)
        v = (self.v + t * speed).astype(np.int32) & (T - 1)
        img = self.tex[u, v] * self.fade[..., None]
        img += self.core[..., None] * np.array((220, 235, 255), np.float32)    # lumière au bout du tunnel
        return pg.surfarray.make_surface(np.clip(img, 0, 255).astype(np.uint8))
