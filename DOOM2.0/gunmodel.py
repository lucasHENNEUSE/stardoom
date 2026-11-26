"""Armes dessinées sur une seule image (fusil d'assaut, fusil de précision) : tout le mouvement est
calculé par le code. Recul (l'arme remonte, tourne et revient), éclair de bouche en étoile,
douilles en laiton éjectées qui rebondissent, fumée qui sort du canon, manipulation de la culasse.
"""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT

_FLASHES = None
_CASINGS = None


def flash_images():
    """Éclairs de bouche : coeur blanc, halo orangé, 6 à 8 pointes irrégulières (4 variantes)."""
    global _FLASHES
    if _FLASHES is None:
        rng = random.Random(9)
        _FLASHES = []
        for v in range(4):
            n = 220
            s = pg.Surface((n, n), pg.SRCALPHA)
            c = n // 2
            for r, a in ((105, 18), (80, 35), (55, 70), (34, 130), (18, 220)):
                col = (255, 150 + r // 2, 60 + r, a) if r > 30 else (255, 250, 220, a)
                pg.draw.circle(s, col, (c, c), r)
            k = rng.randint(6, 8)
            off = rng.uniform(0, math.tau)
            for i in range(k):
                a = off + i * math.tau / k + rng.uniform(-0.2, 0.2)
                ln = rng.uniform(60, 108)
                w = rng.uniform(0.09, 0.16)
                pts = [(c + math.cos(a - w) * 14, c + math.sin(a - w) * 14), (c + math.cos(a) * ln, c + math.sin(a) * ln),
                       (c + math.cos(a + w) * 14, c + math.sin(a + w) * 14)]
                pg.draw.polygon(s, (255, 200, 110, 170), pts)
                pts2 = [(c + math.cos(a - w / 2) * 10, c + math.sin(a - w / 2) * 10),
                        (c + math.cos(a) * ln * 0.6, c + math.sin(a) * ln * 0.6),
                        (c + math.cos(a + w / 2) * 10, c + math.sin(a + w / 2) * 10)]
                pg.draw.polygon(s, (255, 250, 225, 230), pts2)
            _FLASHES.append(s)
    return _FLASHES


def casing_images():
    global _CASINGS
    if _CASINGS is None:
        base = pg.Surface((16, 7), pg.SRCALPHA)
        pg.draw.rect(base, (176, 128, 46), (0, 0, 13, 7), border_radius=2)
        pg.draw.rect(base, (238, 196, 98), (1, 1, 11, 2))
        pg.draw.rect(base, (120, 84, 30), (12, 0, 4, 7), border_radius=1)
        _CASINGS = [pg.transform.rotate(base, a) for a in range(0, 360, 30)]
    return _CASINGS


class ModelGunMixin:
    """Méthodes ajoutées à la classe Weapon pour les armes 'model'."""

    def load_model(self, name, conf):
        raw = pg.image.load(conf['path']).convert_alpha()
        box = raw.get_bounding_rect()
        img = raw.subsurface(box).copy()
        sc = HEIGHT * conf.get('height', 0.65) / img.get_height()
        w, h = int(img.get_width() * sc), int(img.get_height() * sc)
        img = pg.transform.smoothscale(img, (w, h))
        mx, my = conf['muzzle']
        ex, ey = conf['eject']
        muzzle = ((mx - box.x) * sc, (my - box.y) * sc)
        eject = ((ex - box.x) * sc, (ey - box.y) * sc)
        self.model = {'name': name, 'img': img, 'muzzle': muzzle, 'eject': eject, 'flash': conf.get('flash', 1.0),
                      'rot': {}}
        self.images = [img]
        self.image = img
        self.num_images = 1
        self.animation_time = conf['time']
        self.damage = conf['damage']
        self.label = conf['label']
        self.size = (w, h)
        # l'arme est tenue bas, un peu à droite : le canon pointe vers le viseur sans masquer la vue
        self.base_weapon_pos = (HALF_WIDTH + WIDTH * 0.07 - muzzle[0], HEIGHT - h * 0.88 + 8)
        self.frame = 0
        self._tint_cache = {}
        self.__dict__.setdefault('casings', [])
        self.__dict__.setdefault('muzzle_smoke', [])
        self.bolt_played = True
        self.flash_variant = 0

    # ------------------------------------------------------------ tir
    def on_model_shot(self):
        m = self.model
        self.flash_variant = random.randrange(4)
        self.bolt_played = m['name'] != 'sniper'
        if m['name'] == 'mitrailleur':
            self.spawn_casing()
        for _ in range(3 if m['name'] == 'mitrailleur' else 9):
            self.muzzle_smoke.append([random.uniform(-6, 6), random.uniform(-4, 4), random.uniform(-0.4, 0.4),
                                      random.uniform(-1.6, -0.6), 0, random.uniform(500, 1100),
                                      random.uniform(14, 26) * (1.6 if m['name'] == 'sniper' else 1)])
        self.muzzle_smoke = self.muzzle_smoke[-80:]

    def spawn_casing(self):
        ex, ey = self.model['eject']
        x, y = self.model_pos()
        self.casings.append([x + ex, y + ey, random.uniform(5, 9), random.uniform(-9, -5), random.randrange(12),
                             random.uniform(-1.2, 1.2), 0, False])
        self.casings = self.casings[-24:]

    def update_model_fx(self, dt):
        m = getattr(self, 'model', None)
        k = dt / 16.0
        keep = []
        for c in getattr(self, 'casings', []):
            c[6] += dt
            c[0] += c[2] * k
            c[1] += c[3] * k
            c[3] += 0.9 * k                              # gravité
            c[4] = (c[4] + c[5] * k) % 12
            if c[1] > HEIGHT - 20 and not c[7]:          # rebond sur le bas de l'écran (le sol)
                c[7] = True
                c[3] = -abs(c[3]) * 0.35
                c[2] *= 0.6
                snd = getattr(self.game.sound, 'casings', None)
                if snd and random.random() < 0.6:
                    ch = random.choice(snd).play()
                    if ch:
                        ch.set_volume(0.35 * self.game.sound.sfx_level())
            if c[6] < 1400 and c[1] < HEIGHT + 30:
                keep.append(c)
        if hasattr(self, 'casings'):
            self.casings = keep
        sm = []
        for q in getattr(self, 'muzzle_smoke', []):
            q[4] += dt
            if q[4] < q[5]:
                sm.append(q)
        if hasattr(self, 'muzzle_smoke'):
            self.muzzle_smoke = sm
        if m is not None and m['name'] == 'sniper' and self.reloading and not self.bolt_played:
            t = (pg.time.get_ticks() - self.flash_time) / self.animation_time
            if t > 0.3:
                self.bolt_played = True
                snd = getattr(self.game.sound, 'bolt', None)
                if snd:
                    snd.play()
                self.spawn_casing()

    # ------------------------------------------------------------ rendu
    def bolt_phase(self):
        """Fusil de précision : 0 -> 1 -> 0 pendant la manipulation de la culasse."""
        if self.model is None or self.model['name'] != 'sniper' or not self.reloading:
            return 0.0
        t = (pg.time.get_ticks() - self.flash_time) / self.animation_time
        if t < 0.18 or t > 0.85:
            return 0.0
        return math.sin(math.pi * (t - 0.18) / 0.67)

    def model_pos(self):
        x, y = self.base_weapon_pos
        y += self._dip
        if self.switch_state == 'lower':
            y += self.size[1] * min(1, self.switch_t) * 0.9
        elif self.switch_state == 'raise':
            y += self.size[1] * (1 - min(1, self.switch_t)) * 0.9
        shake = self.game.raycasting.shake_offset
        b = self.bolt_phase()
        x += self.bob_x + self.sway_x + shake[0] * 0.5 + b * 60
        y += self.bob_y + self.kick * 46 + shake[1] * 0.5 + b * 70
        return x, y

    def draw_model(self):
        scope = getattr(self.game, 'scope', None)
        if scope is not None and scope.level > 0.55:
            return                                       # l'oeil est dans la lunette
        m = self.model
        screen = self.game.screen
        now = pg.time.get_ticks()
        x, y = self.model_pos()
        if scope is not None and scope.level > 0:        # l'arme monte vers l'oeil
            y += scope.level * 120
        ang = self.kick * (5 if m['name'] == 'sniper' else 2.5) - self.sway_x * 0.06 - self.bolt_phase() * 12
        ang = round(ang * 2) / 2
        img = self.tinted(m['img'])
        if abs(ang) >= 0.5:
            key = (id(img), ang)
            rot = m['rot'].get(key)
            if rot is None:
                if len(m['rot']) > 40:
                    m['rot'].clear()
                rot = pg.transform.rotate(img, ang)
                m['rot'][key] = rot
            r = rot.get_rect(center=(x + self.size[0] / 2, y + self.size[1] / 2))
            screen.blit(rot, r)
        else:
            screen.blit(img, (int(x), int(y)))
        mx, my = x + m['muzzle'][0], y + m['muzzle'][1]
        dt_flash = now - self.flash_time
        life = 75 if m['name'] == 'sniper' else 48
        if 0 <= dt_flash < life:                          # éclair de bouche
            k = 1 - dt_flash / life
            fl = flash_images()[self.flash_variant]
            size = int(fl.get_width() * m['flash'] * (0.55 + 0.6 * k))
            f = pg.transform.smoothscale(fl, (size, size))
            screen.blit(f, (mx - size / 2, my - size / 2 - 6), special_flags=pg.BLEND_ADD)
            if m['name'] == 'mitrailleur':                # traçante jusqu'au viseur
                pg.draw.line(screen, (255, 230, 150), (mx, my - 8), (HALF_WIDTH, HALF_HEIGHT), 2)
        for q in self.muzzle_smoke:                       # fumée qui s'échappe du canon
            age = q[4] / q[5]
            px = mx + q[0] + q[2] * q[4] / 16 + math.sin((now + q[5]) * 0.004) * 4
            py = my + q[1] + q[3] * q[4] / 16 - 10
            sm = self.smoke_img(q[6] * (1 + age * 3))
            sm.set_alpha(int(150 * (1 - age) ** 1.3))
            screen.blit(sm, (int(px - sm.get_width() / 2), int(py - sm.get_height() / 2)))
        imgs = casing_images()
        for c in self.casings:
            ci = imgs[int(c[4]) % 12]
            screen.blit(self.tinted(ci), (int(c[0]), int(c[1])))
