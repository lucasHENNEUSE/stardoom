"""NIVEAU BONUS : L'ARENE DES CHAMPIONS (débloqué avec les 20 trésors de collection).

Un colisée de nuit, à ciel ouvert, au coeur de la Ruche. Des milliers de monstres hurlent dans les
gradins ; dans sa loge, la REINE de la Ruche (l'épouse du Dévoreur) veut venger son Roi.

- CINEMATIQUE dans le moteur du jeu (ArenaCutscene) : plan large sur la foule, le soldat sort du tunnel
  et avance (la buée sort de son casque), s'arrête au centre ; zoom sur la Reine qui parle entourée
  de ses gardes ; la herse s'ouvre sous elle dans le vacarme de la foule. Puis le combat commence.
- COMBAT (BonusArena) : 4 vagues de champions sortent de la herse, puis la Reine descend elle-même.
  Entre les vagues, la foule acclame / hue et jette des objets sur la piste, la Reine provoque le joueur.
- PUBLIC (CrowdSprite) : des grappes de monstres animées (ils sautent, lèvent les bras, plus fort quand
  la foule s'excite), réparties sur les gradins.
"""
import math
import random
from collections import deque

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, RES, TEXTURE_SIZE
from sprite_object import SpriteObject, AnimatedSprite, load_image, load_folder, floor_shift, proc_image
from map import (BONUS_LEVEL, BONUS_CENTER, BONUS_QUEEN, BONUS_GATES, BONUS_TRENCH, BONUS_LOGE_Z)

QUEEN_DIR = 'resources/sprites/reine/'
SND_DIR = 'resources/sound/arene/'
SLIME = (70, 170, 40)                        # sang / bave de la Reine

# humeur du public, partagée par tous les spectateurs (0 = calme, 1 = déchaîné)
MOOD = {'excite': 0.5, 'target': 0.5, 'flee': None}


def set_mood(target, now_value=None):
    MOOD['target'] = target
    if now_value is not None:
        MOOD['excite'] = now_value


def update_mood(dt):
    MOOD['excite'] += (MOOD['target'] - MOOD['excite']) * min(1.0, dt * 0.0025)


# =============================================================================
#  SONS
# =============================================================================
class ArenaSounds:
    _inst = None

    @classmethod
    def get(cls, game):
        if cls._inst is None:
            cls._inst = cls(game)
        cls._inst.game = game
        return cls._inst

    def __init__(self, game):
        self.game = game
        self.ok = bool(pg.mixer.get_init()) and game.sound.ok
        self.snd = {}
        self.crowd_ch = None
        self.crowd_vol = 0.0
        self.crowd_target = 0.0
        for name in ('foule_colere', 'foule_rugit', 'foule_acclame', 'herse', 'reine_0', 'reine_1', 'reine_2',
                     'reine_3', 'reine_4'):
            try:
                self.snd[name] = pg.mixer.Sound(SND_DIR + name + '.ogg') if self.ok else None
            except (pg.error, FileNotFoundError):
                self.snd[name] = None

    def level(self):
        return self.game.sound.sfx_level()

    def play(self, name, vol=1.0):
        s = self.snd.get(name)
        if s is None:
            return None
        ch = s.play()
        if ch:
            ch.set_volume(min(1.0, vol * self.level()))
        return ch

    def voice(self):
        """Un cri gluant de la Reine (on coupe le précédent : jamais deux voix l'une sur l'autre)."""
        if getattr(self, 'voice_ch', None) is not None and self.voice_ch.get_busy():
            self.voice_ch.fadeout(120)
        self.voice_ch = self.play('reine_%d' % random.randrange(4), 1.0)
        return self.voice_ch

    def roar(self):
        """Rugissement long et baveux de la Reine."""
        if getattr(self, 'voice_ch', None) is not None and self.voice_ch.get_busy():
            self.voice_ch.fadeout(120)
        self.voice_ch = self.play('reine_4', 1.0)
        return self.voice_ch

    def crowd(self, target):
        """Rumeur de la foule en boucle : volume visé (0 = silence)."""
        self.crowd_target = target
        s = self.snd.get('foule_colere')
        if s is not None and target > 0 and (self.crowd_ch is None or not self.crowd_ch.get_busy()):
            self.crowd_ch = s.play(-1)
            self.crowd_vol = 0.0

    def update(self, dt):
        self.crowd_vol += (self.crowd_target - self.crowd_vol) * min(1.0, dt * 0.002)
        if self.crowd_ch is not None:
            v = self.crowd_vol * (0.75 + 0.35 * MOOD['excite']) * self.level()
            self.crowd_ch.set_volume(min(1.0, v))
            if self.crowd_target <= 0 and self.crowd_vol < 0.01:
                self.crowd_ch.stop()
                self.crowd_ch = None

    def stop(self):
        if self.crowd_ch is not None:
            self.crowd_ch.fadeout(800)
            self.crowd_ch = None
        self.crowd_target = self.crowd_vol = 0.0


# =============================================================================
#  TEXTURE DE LA HERSE : grille de fer devant un tunnel noir où brillent des yeux
# =============================================================================
def make_herse_texture(T=TEXTURE_SIZE):
    rng = random.Random(7)
    tex = pg.Surface((T, T)).convert()
    for y in range(T):                                    # fond de tunnel : noir, à peine éclairé en bas
        k = y / T
        tex.fill((int(8 + 16 * k ** 2), int(5 + 8 * k ** 2), int(7 + 8 * k ** 2)), (0, y, T, 1))
    for _ in range(18):                                   # quelques pierres du tunnel
        x, y = rng.randrange(T), rng.randrange(T // 2, T)
        pg.draw.rect(tex, (24, 16, 16), (x, y, rng.randint(14, 40), rng.randint(6, 12)), 1)
    glow = pg.Surface((T, T), pg.SRCALPHA)
    for _ in range(7):                                    # les champions attendent dans le noir
        x, y = rng.randint(20, T - 30), rng.randint(int(T * 0.35), int(T * 0.75))
        sp = rng.randint(7, 12)
        col = rng.choice(((255, 40, 20), (255, 120, 20), (140, 255, 60)))
        for ex in (x, x + sp):
            pg.draw.circle(glow, (*col, 50), (ex, y), 6)
            pg.draw.circle(glow, (*col, 255), (ex, y), 2)
    tex.blit(glow, (0, 0))
    try:
        herse = pg.image.load('resources/textures/herse.png').convert_alpha()
        tex.blit(pg.transform.smoothscale(herse, (T, T)), (0, 0))
    except (pg.error, FileNotFoundError):
        for x in range(8, T, 28):
            pg.draw.rect(tex, (70, 40, 26), (x, 0, 9, T))
        for y in range(10, T - 30, 40):
            pg.draw.rect(tex, (70, 40, 26), (0, y, T, 8))
    return tex


# =============================================================================
#  LE PUBLIC
# =============================================================================
# nom -> (dossier, hauteur relative, décalage vertical (créatures volantes), sauteur)
CROWD_KINDS = {
    'cyber': ('resources/sprites/npc/cyber_demon', 1.0, 0.0, True),
    'soldier': ('resources/sprites/npc/soldier', 0.86, 0.0, True),
    'mv': ('resources/sprites/npc/mv', 0.8, 0.05, False),
    'caco': ('resources/sprites/npc/caco_demon', 0.5, 0.42, False),
}
_CROWD_IMG = {}
_CROWD_FRAMES = {}
CROWD_VARIANTS = 10


def _crowd_imgs(kind):
    imgs = _CROWD_IMG.get(kind)
    if imgs is None:
        folder = CROWD_KINDS[kind][0]
        imgs = {}
        for sub in ('idle', 'attack', 'walk'):
            out = []
            for im in load_folder(folder + '/' + sub):
                r = im.get_bounding_rect()
                out.append(im.subsurface(r).copy() if r.width and r.height else im)
            imgs[sub] = out
        _CROWD_IMG[kind] = imgs
    return imgs


def crowd_frames(variant):
    """4 images d'une grappe de 4 monstres : 0-1 = ils s'agitent, 2-3 = bras levés, ils sautent."""
    frames = _CROWD_FRAMES.get(variant)
    if frames is not None:
        return frames
    rng = random.Random(variant * 31 + 5)
    W, H = 420, 170
    members = []
    x = rng.randint(0, 20)
    while x < W - 70:
        kind = rng.choice(('cyber', 'soldier', 'soldier', 'mv', 'caco', 'cyber'))
        _, hk, lift, jumper = CROWD_KINDS[kind]
        h = int(H * 0.8 * hk * rng.uniform(0.85, 1.05))
        members.append({'kind': kind, 'x': x, 'h': h, 'lift': lift, 'jumper': jumper, 'flip': rng.random() < 0.5,
                        'tint': tuple(rng.randint(150, 235) for _ in range(3)), 'ph': rng.randrange(4)})
        x += int(h * rng.uniform(0.38, 0.6))
    frames = []
    for k in range(4):
        s = pg.Surface((W, H), pg.SRCALPHA)
        for m in members:
            imgs = _crowd_imgs(m['kind'])
            excited = (k + m['ph']) % 4 >= 2
            pool = imgs['attack'] if excited and imgs['attack'] else imgs['idle']
            img = pool[(k + m['ph']) % len(pool)]
            w = max(1, int(img.get_width() * m['h'] / img.get_height()))
            img = pg.transform.smoothscale(img, (w, m['h']))
            if m['flip']:
                img = pg.transform.flip(img, True, False)
            img = img.copy()
            img.fill((*m['tint'], 255), special_flags=pg.BLEND_RGBA_MULT)
            jump = int(H * 0.08) if (m['jumper'] and excited) else 0
            y = H - m['h'] - int(H * m['lift']) - jump
            s.blit(img, (m['x'], y))
        frames.append(s)
    _CROWD_FRAMES[variant] = frames
    return frames


class CrowdSprite(SpriteObject):
    """Une grappe de spectateurs sur les gradins : ils trépignent, lèvent les bras, sautent ensemble
    quand la foule s'excite, et s'enfuient quand la Reine meurt."""
    SCALE = 0.62

    def __init__(self, game, pos, row):
        self.frames = crowd_frames(random.randrange(CROWD_VARIANTS))
        super().__init__(game, pos=pos, scale=self.SCALE, shift=floor_shift(self.SCALE), image=self.frames[0])
        self.base_shift = self.SPRITE_HEIGHT_SHIFT
        self.phase = random.randint(0, 3000)
        self.row = row
        self.flee_at = None
        self.emit_light = False

    def update(self):
        now = pg.time.get_ticks()
        if MOOD['flee'] is not None:                       # la Reine est morte : ils s'enfuient
            if self.flee_at is None:
                self.flee_at = MOOD['flee'] + random.randint(0, 6000)
            if now > self.flee_at:
                self.expired = True
                return
        p = self.game.player
        if abs(self.x - p.x) + abs(self.y - p.y) < 2.2:        # trop près de la caméra : énorme, on le cache
            self.visible = False
            self.screen_rect = None
            return
        ex = MOOD['excite']
        period = 430 - 280 * ex
        i = int((now + self.phase) / period)
        self.image = self.frames[i % 4] if ex > 0.35 else self.frames[i % 2]
        jump = abs(math.sin((now + self.phase) * (0.006 + 0.008 * ex))) * 0.16 * max(0.0, ex - 0.3)
        self.SPRITE_HEIGHT_SHIFT = self.base_shift - jump
        self.get_sprite()


class ThrownItem(SpriteObject):
    """Objet jeté des gradins par le public : vole en cloche, tourne, tombe sur la piste.
    item = type d'objet à ramasser à l'atterrissage (ou None : un os, juste du décor)."""

    def __init__(self, game, start, target, item=None, dur=1300):
        self.item = item
        if item is None:
            base = proc_image('make_bones', random.randint(0, 3))
            scale = 0.16
        else:
            base = proc_image('make_crate', random.randint(0, 5))
            scale = 0.24
        self.spins = [pg.transform.rotate(base, a) for a in (0, 90, 180, 270)]
        super().__init__(game, pos=start, scale=scale, shift=floor_shift(scale), image=self.spins[0])
        self.start = start
        self.target = target
        self.z0 = game.map.floor_at(*start) + 0.4
        self.t0 = pg.time.get_ticks()
        self.dur = dur
        self.base_shift = self.SPRITE_HEIGHT_SHIFT

    def update(self):
        now = pg.time.get_ticks()
        k = min(1.0, (now - self.t0) / self.dur)
        self.x = self.start[0] + (self.target[0] - self.start[0]) * k
        self.y = self.start[1] + (self.target[1] - self.start[1]) * k
        fz = self.game.map.floor_at(self.x, self.y)
        z = self.z0 * (1 - k) + fz * k + 2.2 * k * (1 - k)        # trajectoire en cloche
        self.SPRITE_HEIGHT_SHIFT = self.base_shift - max(0.0, z - fz) / self.SPRITE_SCALE
        self.image = self.spins[int(now / 90) % 4]
        self.IMAGE_RATIO = self.image.get_width() / self.image.get_height()
        self.get_sprite()
        if k >= 1.0:
            self.expired = True
            g = self.game
            g.object_renderer.spawn_smoke(self.x, self.y, fz + 0.03, 3, size=(0.08, 0.16), life=(500, 900),
                                          color=(140, 110, 80), rise=0.0002, spread=0.1)
            if self.item:
                g.object_handler.spawn_item(self.item, (self.x, self.y))
            else:
                from sprite_object import Decor
                g.object_handler.add_sprite(Decor(g, (self.x, self.y), proc_image('make_bones', random.randint(0, 3)),
                                                  0.17))


# =============================================================================
#  LA LOGE ROYALE : la Reine sur son trône, ses gardes
# =============================================================================
_QUEEN_FRAMES = None


def queen_frames():
    """0 = bouche fermée, 1 = grande ouverte (rugissement), 2 = entrouverte, 3 = colère (sourcils froncés)."""
    global _QUEEN_FRAMES
    if _QUEEN_FRAMES is None:
        _QUEEN_FRAMES = [load_image(QUEEN_DIR + '%d.png' % i) for i in range(4)]
    return _QUEEN_FRAMES


class QueenThrone(SpriteObject):
    """La Reine dans sa loge. mode : 'idle' | 'talk' | 'angry' | 'roar' ; hidden quand elle est descendue."""
    SCALE = 1.05

    def __init__(self, game):
        fr = queen_frames()
        super().__init__(game, pos=BONUS_QUEEN, scale=self.SCALE, shift=floor_shift(self.SCALE), image=fr[0])
        self.frames = fr
        self.mode = 'idle'
        self.hidden = False
        self.emit_light = False
        self.base_shift = self.SPRITE_HEIGHT_SHIFT

    def update(self):
        if self.hidden:
            self.visible = False
            self.screen_rect = None
            return
        now = pg.time.get_ticks()
        if self.mode == 'talk':
            self.image = self.frames[(0, 2, 1, 2, 0, 2)[int(now / 105) % 6]]
        elif self.mode == 'roar':
            self.image = self.frames[1]
        elif self.mode == 'angry':
            self.image = self.frames[3 if (now // 900) % 4 else 2]
        else:
            self.image = self.frames[0 if (now // 1400) % 5 else 3]
        # elle respire : le corps se soulève doucement
        self.SPRITE_HEIGHT_SHIFT = self.base_shift - 0.012 * math.sin(now * 0.002)
        self.get_sprite()


class RoyalGuard(AnimatedSprite):
    """Garde de la loge (décor animé, intouchable)."""

    def __init__(self, game, pos):
        super().__init__(game, 'resources/sprites/npc/cyber_demon/idle/0.png', pos, scale=0.95,
                         shift=floor_shift(0.95), animation_time=random.randint(180, 260))
        if not hasattr(RoyalGuard, '_tinted'):
            RoyalGuard._tinted = {}
        out = []
        for im in self.images:
            t = RoyalGuard._tinted.get(id(im))
            if t is None:
                t = im.copy()
                t.fill((150, 190, 140), special_flags=pg.BLEND_RGB_MULT)      # armure de la Ruche : verdâtre
                RoyalGuard._tinted[id(im)] = t
            out.append(t)
        self.images = deque(out)
        self.image = self.images[0]


# =============================================================================
#  DÉCORS DE L'ARÈNE : squelettes au sol, pieux à crânes, bannières de la Ruche
# =============================================================================
BONE = (214, 204, 178)
BONE_D = (150, 138, 112)
_PROP_IMG = {}


def _skull(s, cx, cy, r, rot=0.0):
    pg.draw.ellipse(s, BONE, (cx - r, cy - r, 2 * r, int(2 * r * 0.95)))
    pg.draw.rect(s, BONE, (cx - r * 0.55, cy + r * 0.55, r * 1.1, r * 0.6), border_radius=3)
    for ex in (-0.38, 0.38):                                   # orbites
        pg.draw.ellipse(s, (30, 22, 18), (cx + ex * r - r * 0.26, cy - r * 0.05, r * 0.52, r * 0.46))
    pg.draw.polygon(s, (40, 30, 24), [(cx, cy + r * 0.38), (cx - r * 0.1, cy + r * 0.6), (cx + r * 0.1, cy + r * 0.6)])
    for tx in range(-2, 3):                                    # dents
        pg.draw.line(s, (60, 50, 40), (cx + tx * r * 0.2, cy + r * 0.85), (cx + tx * r * 0.2, cy + r * 1.1), 1)
    pg.draw.ellipse(s, BONE_D, (cx - r, cy - r, 2 * r, int(2 * r * 0.95)), 2)


def _bone(s, a, b, w):
    pg.draw.line(s, BONE, a, b, w)
    for p in (a, b):
        pg.draw.circle(s, BONE, (int(p[0]), int(p[1])), max(2, int(w * 0.8)))
    pg.draw.line(s, BONE_D, (a[0], a[1] + w // 2), (b[0], b[1] + w // 2), 1)


def make_skeleton_flat(seed):
    """Squelette allongé dans le sable, vu en perspective écrasée (comme les décors au sol)."""
    key = ('skel', seed)
    if key in _PROP_IMG:
        return _PROP_IMG[key]
    rng = random.Random(seed * 17 + 3)
    W, H = 300, 300
    s = pg.Surface((W, H), pg.SRCALPHA)
    cx = W // 2
    pg.draw.ellipse(s, (60, 40, 28, 90), (cx - 70, 40, 140, 230))          # sable taché sous le corps
    _skull(s, cx + rng.randint(-8, 8), 52, 22)
    for i in range(9):                                                        # colonne et côtes
        y = 84 + i * 10
        pg.draw.circle(s, BONE, (cx, y), 4)
        if i < 7:
            w = 44 - abs(i - 3) * 4
            pg.draw.arc(s, BONE, (cx - w, y - 6, 2 * w, 22), 0.15, math.pi - 0.15, 3)
    pg.draw.ellipse(s, BONE, (cx - 30, 176, 60, 34))                          # bassin
    pg.draw.ellipse(s, (40, 30, 24), (cx - 12, 186, 24, 14))
    arms = [(-1, rng.uniform(-0.6, 0.9)), (1, rng.uniform(-0.6, 0.9))]
    for side, a in arms:                                                      # bras écartés au hasard
        sh = (cx + side * 40, 92)
        el = (sh[0] + side * math.cos(a) * 46, sh[1] + math.sin(a) * 46 + 20)
        wr = (el[0] + side * 40 * math.cos(a + 0.4 * side), el[1] + 40 * math.sin(a + 0.6))
        _bone(s, sh, el, 6)
        _bone(s, el, wr, 5)
        for f in range(3):
            pg.draw.line(s, BONE, wr, (wr[0] + side * (6 + f * 3), wr[1] + 8 + f * 2), 2)
    for side in (-1, 1):                                                      # jambes
        hp = (cx + side * 18, 200)
        kn = (hp[0] + side * rng.randint(4, 22), 248)
        ft = (kn[0] + side * rng.randint(-6, 18), 290)
        _bone(s, hp, kn, 8)
        _bone(s, kn, ft, 6)
    if rng.random() < 0.5:                                                    # une lame rouillée à côté
        pg.draw.line(s, (110, 70, 50), (cx + 70, 120), (cx + 110, 230), 5)
        pg.draw.line(s, (60, 40, 30), (cx + 62, 132), (cx + 82, 128), 6)
    img = pg.transform.smoothscale(s, (W, 86))
    _PROP_IMG[key] = img
    return img


def make_pike(seed):
    """Pieu planté dans le sable, un crâne embroché au sommet (trophées des combats passés)."""
    key = ('pike', seed)
    if key in _PROP_IMG:
        return _PROP_IMG[key]
    rng = random.Random(seed * 29 + 7)
    W, H = 90, 330
    s = pg.Surface((W, H), pg.SRCALPHA)
    cx = W // 2
    pg.draw.polygon(s, (92, 62, 40), [(cx - 6, H), (cx + 6, H), (cx + 4, 40), (cx, 18), (cx - 4, 40)])
    pg.draw.line(s, (60, 40, 26), (cx + 3, H), (cx + 2, 40), 2)
    for y in range(60, H, rng.randint(36, 50)):                              # cordes / sang séché
        pg.draw.line(s, (120, 30, 20), (cx - 6, y), (cx + 6, y + 6), 2)
    _skull(s, cx, 70, 20)
    if rng.random() < 0.6:                                                    # deuxième crâne plus bas
        _skull(s, cx + rng.choice((-1, 1)) * 4, 150, 16)
    for _ in range(5):                                                        # coulures
        x = cx + rng.randint(-6, 6)
        pg.draw.line(s, (100, 14, 10), (x, 90), (x, 90 + rng.randint(20, 70)), 2)
    _PROP_IMG[key] = s
    return s


def make_banner(seed):
    """Bannière de la Ruche : toile pourpre déchirée, l'oeil vert de la Reine, sur une hampe."""
    key = ('banner', seed)
    if key in _PROP_IMG:
        return _PROP_IMG[key]
    rng = random.Random(seed * 41 + 1)
    W, H = 140, 360
    s = pg.Surface((W, H), pg.SRCALPHA)
    pg.draw.rect(s, (70, 50, 36), (W // 2 - 4, 0, 8, H))                     # hampe
    pg.draw.rect(s, (90, 64, 44), (10, 18, W - 20, 8))                        # traverse
    cloth = [(16, 26), (W - 16, 26), (W - 16, 250)]
    for i in range(6, -1, -1):                                                # bas déchiré en pointes
        x = 16 + (W - 32) * i / 6
        cloth.append((x, 250 + (30 if i % 2 else 0) + rng.randint(-8, 8)))
    pg.draw.polygon(s, (88, 16, 40), cloth)
    pg.draw.polygon(s, (50, 8, 22), cloth, 3)
    for y in range(40, 250, 34):                                              # plis
        pg.draw.line(s, (70, 10, 30), (24, y), (W - 24, y + 4), 2)
    cy = 130
    pg.draw.ellipse(s, (30, 90, 30), (W // 2 - 34, cy - 22, 68, 44))         # l'oeil de la Reine
    pg.draw.ellipse(s, (120, 230, 80), (W // 2 - 28, cy - 17, 56, 34))
    pg.draw.ellipse(s, (10, 30, 8), (W // 2 - 7, cy - 15, 14, 30))
    for a in range(8):                                                        # rayons de bave
        ang = a * math.tau / 8
        pg.draw.line(s, (90, 180, 60), (W // 2 + math.cos(ang) * 38, cy + math.sin(ang) * 28),
                     (W // 2 + math.cos(ang) * 50, cy + math.sin(ang) * 40), 3)
    for _ in range(3):                                                        # trous dans la toile
        x, y = rng.randint(30, W - 40), rng.randint(60, 230)
        pg.draw.ellipse(s, (0, 0, 0, 0), (x, y, rng.randint(8, 16), rng.randint(6, 12)))
    _PROP_IMG[key] = s
    return s


PROP_SPEC = {                       # type -> (fabrique, hauteur dans le monde)
    'skeleton': (make_skeleton_flat, 0.13),
    'pike': (make_pike, 0.95),
    'banner': (make_banner, 1.0),
}


class TunnelEyes(SpriteObject):
    """Une paire d'yeux qui brillent au fond du tunnel noir des champions, et qui clignent."""
    _IMG = {}

    def __init__(self, game, pos, col, z):
        img = TunnelEyes._IMG.get(col)
        if img is None:
            img = pg.Surface((90, 30), pg.SRCALPHA)
            for ex in (22, 68):
                for r, a in ((13, 40), (8, 90), (4, 255)):
                    pg.draw.circle(img, (*col, a), (ex, 15), r)
            TunnelEyes._IMG[col] = img
        sc = 0.07
        super().__init__(game, pos=pos, scale=sc, shift=floor_shift(sc) - z / sc, image=img)
        self.emit_light = True
        self.next_blink = pg.time.get_ticks() + random.randint(500, 3000)
        self.blink_until = 0
        self.drift = random.uniform(0, 6)

    def update(self):
        now = pg.time.get_ticks()
        if now > self.next_blink:
            self.blink_until = now + random.randint(120, 260)
            self.next_blink = now + random.randint(1500, 4500)
        g = self.game
        busy = any(n.alive and abs(n.x - self.x) + abs(n.y - self.y) < 0.8 for n in g.object_handler.npc_list)
        if now < self.blink_until or busy:
            self.visible = False
            self.screen_rect = None
            return
        self.get_sprite()


def tunnel_fog(game, open_gate):
    """La brume noire du tunnel des champions (elle déborde sur la piste quand la herse est levée)."""
    r = game.object_renderer
    x = random.uniform(24.15, 26.85)
    r.spawn_smoke(x, random.uniform(11.1, 12.9), random.uniform(0.0, 0.25), 1, size=(0.35, 0.6), life=(1800, 2800),
                  color=(16, 12, 14), rise=0.00008, spread=0.08)
    if open_gate and random.random() < 0.5:
        r.spawn_smoke(random.uniform(23.8, 27.2), random.uniform(13.2, 14.6), 0.02, 1, size=(0.3, 0.55),
                      life=(1500, 2400), color=(34, 26, 28), rise=0.00003, spread=0.1)


def add_props(game, oh):
    for kind, pos, seed in game.map.cfg.get('bonus_props', []):
        fn, sc = PROP_SPEC[kind]
        oh.add_sprite(SpriteObject(game, pos=pos, scale=sc, shift=floor_shift(sc), image=fn(seed)))


def populate(game, oh):
    """Ajoute le public, la Reine et ses gardes au niveau (appelé par ObjectHandler.setup)."""
    cfg = game.map.cfg
    for x, y, row in cfg.get('crowd', []):
        oh.add_sprite(CrowdSprite(game, (x, y), row))
    add_props(game, oh)
    from tunnels import TunnelLayers                            # le tunnel des champions, en profondeur
    TunnelLayers(game).add_to(oh)
    rng = random.Random(13)
    for i in range(6):                                          # des yeux dans le noir du tunnel
        oh.add_sprite(TunnelEyes(game, (rng.uniform(24.3, 26.7), rng.uniform(11.15, 11.6)),
                                 rng.choice(((255, 40, 20), (255, 110, 20), (150, 255, 60))), rng.uniform(0.28, 0.55)))
    oh.queen_throne = QueenThrone(game)
    oh.add_sprite(oh.queen_throne)
    for pos in ((22.4, 8.6), (28.6, 8.6), (22.2, 11.7), (28.8, 11.7)):
        oh.add_sprite(RoyalGuard(game, pos))


# =============================================================================
#  LA REINE (boss) : quand ses champions sont morts, elle descend dans l'arène
# =============================================================================
def _queen_npc_class():
    from npc import NPC, Fireball, NPC_TYPES

    class AcidSpit(Fireball):
        """Crachat d'acide vert de la Reine."""
        _GREEN = {}

        def __init__(self, game, pos, damage):
            super().__init__(game, pos=pos, damage=damage)
            self.images = deque(self._green(im) for im in self.images)
            self.image = self.images[0]
            self.explosion_image = self._green(self.explosion_image)
            self.SPRITE_SCALE = 0.55

        @classmethod
        def _green(cls, img):
            out = cls._GREEN.get(id(img))
            if out is None:
                out = img.copy()
                out.fill((120, 255, 90), special_flags=pg.BLEND_RGB_MULT)
                out.fill((0, 40, 0), special_flags=pg.BLEND_RGB_ADD)
                cls._GREEN[id(img)] = out
            return out

    class QueenNPC(NPC):
        """LA REINE DE LA RUCHE : ver colossal. Crachats d'acide en éventail, charge en écrasant tout,
        appelle ses enfants, enragée sous 35 %. Elle ne bronche pas sous les balles."""
        HEALTH = 3200
        SPEED = 0.0012
        ATTACK_DIST = (2.2, 15)
        DAMAGE = 12
        RADIUS = 0.7
        KNOCKBACK = 0.0
        AMMO_CHANCE = 0.0
        SOUND = 'boom'
        BLOOD_COLOR = SLIME
        BLOOD_Z = 0.6
        LOOT = ()
        SCALE = 1.7

        def get_images(self, path):
            fr = queen_frames()
            sub = path.rsplit('/', 1)[-1]
            if sub == 'attack':
                return deque([fr[2], fr[1], fr[1], fr[2]])
            if sub == 'pain':
                return deque([fr[3]])
            if sub == 'walk':
                return deque([fr[0], fr[0], fr[3], fr[3]])
            if sub == 'death':
                return deque(self._death_frames())
            return deque([fr[0], fr[0], fr[0], fr[3]])

        @staticmethod
        def _death_frames():
            base = queen_frames()[1]
            out = []
            w, h = base.get_size()
            for i in range(8):                          # elle s'affaisse et noircit
                k = i / 7
                img = pg.transform.smoothscale(base, (int(w * (1 + 0.25 * k)), max(8, int(h * (1 - 0.7 * k)))))
                img.fill((int(255 - 150 * k), int(255 - 120 * k), int(255 - 150 * k)), special_flags=pg.BLEND_RGB_MULT)
                canvas = pg.Surface((int(w * 1.25), h), pg.SRCALPHA)
                canvas.blit(img, ((canvas.get_width() - img.get_width()) // 2, h - img.get_height()))
                out.append(canvas)
            return out

        def __init__(self, game, pos):
            s = self.SCALE
            super().__init__(game, path=QUEEN_DIR + '0.png', pos=pos, scale=s, shift=0.5 / s - 0.5,
                             animation_time=190)
            self.alerted = True
            self.roared = True
            self.enraged = False
            self.summoned = set()
            self.next_volley = pg.time.get_ticks() + 1800
            self.next_charge = pg.time.get_ticks() + 7000
            self.charging = 0
            self.charge_dir = 0.0
            self.next_slime = 0
            self.death_fx = 0

        def take_damage(self, damage, explosive=False):
            super().take_damage(damage * 0.8, explosive)
            self.pain = False
            g = self.game
            frac = self.health / self.max_health
            for th in (0.7, 0.4, 0.15):
                if frac < th and th not in self.summoned and self.alive:
                    self.summoned.add(th)
                    self.summon(4 if th > 0.3 else 6)
            if frac < 0.35 and not self.enraged and self.alive:
                self.enraged = True
                self.speed *= 1.5
                g.object_renderer.notify("LA REINE ENTRE EN RAGE !", (140, 255, 90), big=True)
                ArenaSounds.get(g).play('foule_rugit', 0.6)
                ArenaSounds.get(g).roar()
                g.raycasting.add_shake(14)
            if not self.alive and not self.death_fx:
                self.death_fx = pg.time.get_ticks()

        def summon(self, n):
            g = self.game
            snd = ArenaSounds.get(g)
            snd.roar()
            g.object_renderer.notify("LA REINE APPELLE SES ENFANTS !", (140, 255, 90), big=True)
            for i in range(n):
                a = i / n * math.tau + random.random()
                x, y = self.x + math.cos(a) * 2.0, self.y + math.sin(a) * 2.0
                if g.map.is_blocked(int(x), int(y)):
                    continue
                npc = NPC_TYPES[random.choice(('mv', 'caco', 'soldier'))](g, pos=(x, y))
                npc.alerted = True
                g.object_handler.add_npc(npc)
                g.object_renderer.spawn_blood(x, y, 0.3, 18, a, SLIME)

        def run_logic(self):
            g = self.game
            now = pg.time.get_ticks()
            if not self.alive:
                if self.death_fx and now - self.death_fx < 3000 and random.randint(0, 2) == 0:
                    g.object_renderer.spawn_gibs(self.x + random.uniform(-0.6, 0.6), self.y + random.uniform(-0.6, 0.6),
                                                 0.7, random.uniform(0, 6.28), SLIME)
                return super().run_logic()
            if self.charging:                               # charge : elle fonce en ligne droite
                step = self.speed * 4.2 * g.delta_time
                ox, oy = self.x, self.y
                self.check_wall_collision(math.cos(self.charge_dir) * step, math.sin(self.charge_dir) * step)
                self.animate(self.walk_images)
                if now > self.charging or (abs(self.x - ox) + abs(self.y - oy)) < step * 0.3:
                    self.charging = 0
                    g.raycasting.add_shake(10)
                    g.sound.boom.play()
                if self.dist < 1.3 and now > getattr(self, 'next_hit', 0):
                    self.next_hit = now + 900
                    g.player.get_damage(26 * self.diff['npc_dmg'], source=(self.x, self.y))
                    g.raycasting.add_shake(14)
                return
            if now > self.next_slime:                       # elle laisse une traînée de bave
                self.next_slime = now + 260
                g.object_handler.add_stain(self.x + random.uniform(-0.3, 0.3), self.y + random.uniform(-0.3, 0.3), 0.5)
            if now > self.next_charge and self.cached_los and 3 < self.dist < 11:
                self.next_charge = now + random.randint(7000, 10000) - (2500 if self.enraged else 0)
                self.charging = now + 1400
                self.charge_dir = math.atan2(g.player.y - self.y, g.player.x - self.x)
                ArenaSounds.get(g).voice()
                g.object_renderer.notify("ELLE CHARGE !", (255, 120, 80))
                return
            super().run_logic()

        def attack(self):
            g = self.game
            now = pg.time.get_ticks()
            if self.dist < 2.0 and now > getattr(self, 'next_hit', 0):     # coup de queue
                self.next_hit = now + 1300
                g.raycasting.add_shake(12)
                g.sound.boom.play()
                g.player.get_damage(20 * self.diff['npc_dmg'], source=(self.x, self.y))
                return
            if now > self.next_volley:
                self.next_volley = now + (1100 if self.enraged else 1900)
                if random.random() < 0.35:
                    ArenaSounds.get(g).voice()
                n = 7 if self.enraged else 5
                for i in range(n):
                    fb = AcidSpit(g, (self.x, self.y), self.attack_damage)
                    fb.angle += (i - (n - 1) / 2) * 0.14
                    fb.speed *= 0.8
                    g.object_handler.add_sprite(fb)

    return QueenNPC


_QUEEN_CLS = None


def make_queen(game, pos):
    global _QUEEN_CLS
    if _QUEEN_CLS is None:
        _QUEEN_CLS = _queen_npc_class()
    return _QUEEN_CLS(game, pos)


# =============================================================================
#  SOUS-TITRES (la Reine parle)
# =============================================================================
class Subtitles:
    """Réplique tapée lettre à lettre, avec le nom de la Reine ; elle bouge la bouche pendant ce temps."""

    def __init__(self, game):
        self.game = game
        self.line = None
        self.t0 = 0
        self.speed = 38
        self.font = pg.font.SysFont('Arial', 25, bold=True)
        self.name = pg.font.SysFont('Arial', 15, bold=True)
        self.next_voice = 0
        self.top = False

    def say(self, text, top=False, speed=38):
        self.line = text
        self.t0 = pg.time.get_ticks()
        self.top = top
        self.speed = speed
        self.next_voice = 0

    def clear(self):
        self.line = None

    def typing(self):
        return self.line is not None and (pg.time.get_ticks() - self.t0) / self.speed < len(self.line)

    def draw(self, screen, throne=None):
        if not self.line:
            return
        now = pg.time.get_ticks()
        n = int((now - self.t0) / self.speed)
        typing = n < len(self.line)
        if throne is not None:
            throne.mode = 'talk' if typing else ('roar' if self.line.endswith('!') else 'angry')
        if typing and now > self.next_voice:                  # sa voix : un cri gluant toutes les ~1,2 s
            snd = ArenaSounds.get(self.game)
            if self.next_voice == 0 and self.line.endswith('!'):
                snd.roar()
                self.next_voice = now + 3200
            else:
                snd.voice()
                self.next_voice = now + random.randint(1100, 1500)
        text = self.line[:n]
        y = 64 if self.top else HEIGHT - 92
        if text:
            img = self.font.render(text, True, (215, 255, 190))
            sh = self.font.render(text, True, (0, 0, 0))
            r = img.get_rect(center=(HALF_WIDTH, y + 18))
            box = pg.Surface((max(r.width + 40, 320), 64), pg.SRCALPHA)
            box.fill((0, 0, 0, 150))
            screen.blit(box, box.get_rect(center=(HALF_WIDTH, y + 10)))
            screen.blit(sh, r.move(2, 2))
            screen.blit(img, r)
        tag = self.name.render("LA REINE DE LA RUCHE", True, (120, 230, 90))
        screen.blit(tag, tag.get_rect(center=(HALF_WIDTH, y - 12)))


# =============================================================================
#  LE COMBAT : vagues de champions, puis la Reine
# =============================================================================
# vagues continues : (nom, nombre de monstres, tirage (type, poids), champion en tête)
# les monstres sortent de la herse sans interruption (au plus MAX_ALIVE en même temps) jusqu'au quota
WAVES = [
    ("LES CHIENS DE LA REINE", 14, (('soldier', 5), ('mv', 3)), None),
    ("LES ECORCHES", 18, (('soldier', 5), ('caco', 3), ('mv', 2)), None),
    ("LA GARDE D'ACIER", 22, (('soldier', 5), ('elite', 3), ('caco', 2), ('cyber', 1)), None),
    ("LE CHAMPION", 20, (('soldier', 5), ('elite', 2), ('caco', 2), ('mv', 2)), 'boss'),
]
MAX_ALIVE = 8


def wave_kinds(i):
    """Liste complète (dans l'ordre d'arrivée) des monstres de la vague i."""
    name, quota, pool, champ = WAVES[i]
    kinds = [k for k, w in pool for _ in range(w)]
    out = [random.choice(kinds) for _ in range(quota - (1 if champ else 0))]
    if champ:
        out.insert(3, champ)                       # le champion arrive après les premiers
    return out
TAUNTS = [
    "Mes chiens n'etaient qu'un amuse-gueule...",
    "Tu saignes, petit soldat. Je le sens d'ici.",
    "Mon champion va te broyer les os !",
    "ASSEZ ! Je vais t'ecraser moi-meme !",
]
CUTSCENE_LINES = [
    "Le voila... le petit soldat qui a tue mon Roi.",
    "Le Devoreur etait mon epoux. Mon sang. Le pere de la Ruche.",
    "Tu vas regretter chaque goutte de son sang que tu as versee.",
    "Peuple de la Ruche ! Pour notre Roi... QU'IL MEURE !",
]


class BonusArena:
    """Déroulement du combat dans le colisée."""
    BREAK_MS = 6000

    def __init__(self, game):
        self.game = game
        self.snd = ArenaSounds.get(game)
        self.sub = Subtitles(game)
        self.wave = getattr(game, 'bonus_wave', 0)
        self.phase = 'wait'               # wait (cinématique) -> fight -> break -> ... -> queen -> done
        self.queue = []
        self.next_spawn = 0
        self.break_end = 0
        self.queen = None
        self.champion = None
        self.done_t = 0
        self.title_t = -99999
        self.title = ''
        self.font = pg.font.SysFont('Arial', 40, bold=True)
        self.small = pg.font.SysFont('Arial', 18, bold=True)
        self.last_kills = None
        self.preloaded = 0
        set_mood(0.55, 0.55)
        MOOD['flee'] = None

    @property
    def throne(self):
        return getattr(self.game.object_handler, 'queen_throne', None)

    # ------------------------------------------------------------ déroulement
    def begin(self, skipped_intro=False):
        """Fin de la cinématique (ou réapparition) : la herse est ouverte, la vague commence."""
        g = self.game
        if not all(p not in g.map.world_map for p in BONUS_GATES):
            g.map.open_group('herse')
            if skipped_intro:
                for p in BONUS_GATES:
                    g.map.gate_anims[p] = 0.999
        self.snd.crowd(0.28)
        set_mood(0.6)
        if self.wave >= len(WAVES):
            self.start_queen()
        else:
            self.start_wave()

    def preload_wave(self):
        """Pendant la cinématique : 3 champions de la vague attendent déjà derrière la herse."""
        if self.wave >= len(WAVES) or self.preloaded:
            return
        self.queue = wave_kinds(self.wave)
        for kind in self.queue[:3]:
            self.spawn_one(kind)
        self.preloaded = 3

    def start_wave(self):
        name = WAVES[self.wave][0]
        self.phase = 'fight'
        kinds = self.queue if self.preloaded else wave_kinds(self.wave)
        self.queue = list(kinds)[self.preloaded:]
        self.preloaded = 0
        self.stuck = {}
        self.next_spawn = pg.time.get_ticks() + 600
        self.show_title("VAGUE %d / %d" % (self.wave + 1, len(WAVES) + 1), name)
        self.snd.play('foule_rugit', 0.4)
        set_mood(0.9)
        self.game.bonus_wave = self.wave

    def start_queen(self):
        g = self.game
        self.phase = 'queen_intro'
        self.break_end = pg.time.get_ticks() + 3200
        self.sub.say(TAUNTS[3], top=True, speed=34)
        if self.throne:
            self.throne.mode = 'roar'
        self.snd.play('foule_rugit', 0.6)
        set_mood(1.0)
        g.bonus_wave = len(WAVES)

    def queen_lands(self):
        """La Reine saute de sa loge et atterrit devant la herse."""
        g = self.game
        if self.throne:
            self.throne.hidden = True
        r = g.object_renderer
        qx, qy = BONUS_QUEEN
        r.spawn_smoke(qx, qy, BONUS_LOGE_Z + 0.1, 12, size=(0.3, 0.6), life=(900, 1800), color=(110, 140, 90),
                      rise=0.0005, spread=0.8)
        pos = (25.5, 16.0)
        self.queen = make_queen(g, pos)
        g.object_handler.add_npc(self.queen)
        r.spawn_smoke(pos[0], pos[1], 0.05, 14, size=(0.4, 0.8), life=(900, 1700), color=(120, 100, 80),
                      rise=0.0004, spread=1.0)
        g.raycasting.add_shake(18)
        g.sound.boom.play()
        self.snd.play('foule_rugit', 0.6)
        self.snd.roar()
        self.show_title("VAGUE FINALE", "LA REINE DE LA RUCHE")
        self.phase = 'queen'
        self.sub.clear()

    def show_title(self, title, sub):
        self.title = (title, sub)
        self.title_t = pg.time.get_ticks()

    def spawn_one(self, kind):
        """Un monstre sort de la fosse sous la loge (sur une case libre ; sinon juste devant la herse)."""
        from npc import NPC_TYPES
        g = self.game
        busy = {n.map_pos for n in g.object_handler.npc_list if n.alive}
        back = [c for c in BONUS_TRENCH if c[1] == 11 and c not in busy]          # le fond, le plus noir
        free = back or [c for c in BONUS_TRENCH if c not in busy and c not in g.map.world_map] or \
            [(x, 14) for x in range(24, 27) if (x, 14) not in busy] or BONUS_TRENCH
        cx, cy = random.choice(free)
        pos = (cx + random.uniform(0.3, 0.7), cy + random.uniform(0.15, 0.5))
        r = g.object_renderer
        r.spawn_smoke(pos[0], pos[1], 0.1, 4, size=(0.4, 0.7), life=(1400, 2200), color=(20, 14, 16),
                      rise=0.0001, spread=0.3)
        if self.phase != 'wait':                                # il gronde en sortant de l'ombre
            p = g.player
            snd = getattr(g.sound, {'caco': 'caco', 'cyber': 'cyber', 'mv': 'mv'}.get(kind, 'zombie'), None)
            if snd and random.random() < 0.6:
                ch = snd.play()
                if ch:
                    ch.set_volume(g.sound.sfx_level() * max(0.25, 1 - math.hypot(p.x - pos[0], p.y - pos[1]) / 20))
        npc = NPC_TYPES[kind](g, pos=pos)
        npc.alerted = True
        npc.last_seen = pg.time.get_ticks()
        g.object_handler.add_npc(npc)
        if kind == 'boss':
            self.champion = npc
            g.object_renderer.notify("LE CHAMPION DE LA REINE ENTRE DANS L'ARENE !", (255, 80, 60), big=True)
            self.snd.play('foule_rugit', 0.6)
            g.raycasting.add_shake(10)

    def throw_gifts(self, n):
        """Le public jette des objets sur la piste (soins, munitions, armure, et quelques os)."""
        g = self.game
        p = g.player
        crowd = [s for s in g.object_handler.sprite_list if isinstance(s, CrowdSprite)]
        if not crowd:
            return
        owned = [w for w in g.weapon.unlocked_weapons if w in ('shotgun', 'plasma', 'mitrailleur', 'sniper')]
        pool = ['medkit', 'armor', 'grenade'] + ['ammo_' + w for w in owned if w in ('shotgun', 'plasma')]
        pool += ['medkit_small', 'ammo_bullets']
        for i in range(n):
            src = random.choice(crowd)
            a = random.uniform(0, math.tau)
            d = random.uniform(1.5, 6.5)
            tx = BONUS_CENTER[0] + math.cos(a) * d * 0.6 + (p.x - BONUS_CENTER[0]) * 0.4
            ty = BONUS_CENTER[1] + math.sin(a) * d * 0.6 + (p.y - BONUS_CENTER[1]) * 0.4
            if g.map.is_blocked(int(tx), int(ty)):
                continue
            item = random.choice(pool) if i < n - 2 else None
            g.object_handler.add_sprite(ThrownItem(g, (src.x, src.y), (tx, ty), item, dur=random.randint(1100, 1700)))

    def update(self):
        g = self.game
        now = pg.time.get_ticks()
        dt = g.delta_time
        update_mood(dt)
        self.snd.update(dt)
        oh = g.object_handler
        if self.last_kills is not None and oh.kills > self.last_kills:     # chaque frag fait rugir la foule
            MOOD['excite'] = min(1.0, MOOD['excite'] + 0.25)
            if random.random() < 0.25:
                self.snd.play('foule_acclame', 0.22)
        self.last_kills = oh.kills
        if now > getattr(self, 'next_fog', 0):
            self.next_fog = now + 140
            tunnel_fog(g, all(p not in g.map.world_map for p in BONUS_GATES))
        if self.phase in ('fight', 'queen'):
            self.keep_hunting(now)
        if self.phase == 'fight':
            if self.queue and now > self.next_spawn and oh.alive_count() < MAX_ALIVE:
                self.spawn_one(self.queue.pop(0))
                self.next_spawn = now + random.randint(600, 1100)
            if not self.queue and oh.alive_count() == 0:
                self.wave_cleared()
            elif random.random() < dt * 0.00008 and MOOD['excite'] > 0.6:   # la foule jette des os
                self.throw_gifts(1)
        elif self.phase == 'break':
            if now > self.break_end:
                self.wave += 1
                if self.wave >= len(WAVES):
                    self.start_queen()
                else:
                    self.start_wave()
        elif self.phase == 'queen_intro':
            if now > self.break_end:
                self.queen_lands()
        elif self.phase == 'queen':
            if self.queen is not None and not self.queen.alive:
                self.queen_dead()
        elif self.phase == 'done':
            if now - self.done_t > 6500 and 's:exit' not in g.map.progress:
                g.map.progress.add('s:exit')                 # mission accomplie : fin alternative
        if not self.sub.typing() and self.sub.line and now - self.sub.t0 > len(self.sub.line) * self.sub.speed + 2200:
            self.sub.clear()
            if self.throne and not self.throne.hidden:
                self.throne.mode = 'angry'

    def keep_hunting(self, now):
        """Dans l'arène, personne ne se cache : les monstres traquent toujours le joueur, et un monstre
        coincé (bouchon dans la fosse, coin de mur) est remis sur la piste devant la herse."""
        g = self.game
        stuck = self.__dict__.setdefault('stuck', {})
        check = now - getattr(self, 'stuck_t', 0) > 2500
        if check:
            self.stuck_t = now
        for n in g.object_handler.npc_list:
            if not n.alive:
                continue
            n.alerted = True
            n.last_seen = now                          # ne perd jamais la trace du joueur
            if not check or n is self.queen:
                continue
            key = id(n)
            last = stuck.get(key)
            stuck[key] = (n.x, n.y, (last[2] + 1) if last and abs(n.x - last[0]) + abs(n.y - last[1]) < 0.2
                          and not n.cached_los else 0)
            if stuck[key][2] >= 2:                     # immobile et hors de vue depuis ~5 s
                busy = {m.map_pos for m in g.object_handler.npc_list if m.alive and m is not n}
                cells = [(x, y) for x in range(20, 31) for y in range(15, 19)
                         if (x, y) not in busy and not g.map.is_blocked(x, y)]
                if cells:
                    c = random.choice(cells)
                    n.x, n.y = c[0] + 0.5, c[1] + 0.5
                    stuck[key] = (n.x, n.y, 0)

    def wave_cleared(self):
        g = self.game
        self.phase = 'break'
        self.break_end = pg.time.get_ticks() + self.BREAK_MS
        self.snd.play('foule_acclame', 0.5)
        set_mood(0.75)
        g.object_renderer.notify("VAGUE %d TERMINEE !" % (self.wave + 1), (255, 210, 90), big=True)
        self.sub.say(TAUNTS[min(self.wave, len(TAUNTS) - 2)], top=True)
        self.throw_gifts(6)
        g.checkpoint()

    def queen_dead(self):
        g = self.game
        self.phase = 'done'
        self.done_t = pg.time.get_ticks()
        self.snd.play('foule_rugit', 0.8)
        self.snd.crowd(0.0)
        MOOD['flee'] = self.done_t                          # le public s'enfuit
        set_mood(1.0)
        g.object_renderer.notify("LA REINE EST MORTE !", (140, 255, 90), big=True)
        g.raycasting.add_shake(20)
        for n in g.object_handler.npc_list:                  # ses enfants meurent avec elle
            if n.alive and n is not self.queen:
                n.take_damage(n.health + 100)

    # ------------------------------------------------------------ affichage
    def draw(self, screen):
        now = pg.time.get_ticks()
        g = self.game
        self.sub.draw(screen, self.throne if (self.throne and not self.throne.hidden) else None)
        if self.title and now - self.title_t < 3800:
            t = now - self.title_t
            a = int(255 * min(1, t / 300, (3800 - t) / 500))
            big = self.font.render(self.title[0], True, (255, 210, 90))
            sub = self.small.render(self.title[1], True, (255, 120, 90))
            for img in (big, sub):
                img.set_alpha(a)
            screen.blit(big, big.get_rect(center=(HALF_WIDTH, HEIGHT * 0.42)))
            screen.blit(sub, sub.get_rect(center=(HALF_WIDTH, HEIGHT * 0.42 + 34)))
        # bandeau du haut : vague, ennemis restants
        if self.phase in ('fight', 'break'):
            left = g.object_handler.alive_count() + len(self.queue)
            txt = "VAGUE %d/%d   -   %s" % (self.wave + 1, len(WAVES) + 1,
                                          ("%d ENNEMIS" % left) if self.phase == 'fight' else
                                          "PROCHAINE VAGUE DANS %d s" % max(0, (self.break_end - now) // 1000 + 1))
            img = self.small.render(txt, True, (240, 220, 200))
            sh = self.small.render(txt, True, (0, 0, 0))
            r = img.get_rect(midtop=(HALF_WIDTH, 112))
            screen.blit(sh, r.move(2, 2))
            screen.blit(img, r)
        # barre de vie du champion / de la Reine
        boss, name, col = None, '', (200, 40, 40)
        if self.phase == 'queen' and self.queen is not None and self.queen.alive:
            boss, name, col = self.queen, "LA REINE DE LA RUCHE", (110, 220, 60)
        elif self.champion is not None and self.champion.alive:
            boss, name = self.champion, "LE CHAMPION DE LA REINE"
        if boss is not None:
            w = 520
            x, y = HALF_WIDTH - w // 2, 150
            frac = max(0.0, boss.health / boss.max_health)
            pg.draw.rect(screen, (10, 10, 6), (x - 4, y - 4, w + 8, 24))
            pg.draw.rect(screen, (50, 20, 20), (x, y, w, 16))
            c = col if not getattr(boss, 'enraged', False) or (now // 200) % 2 else (255, 255, 120)
            pg.draw.rect(screen, c, (x, y, int(w * frac), 16))
            t = self.small.render(name, True, (230, 255, 210))
            screen.blit(t, t.get_rect(midbottom=(HALF_WIDTH, y - 6)))


# =============================================================================
#  CINEMATIQUE D'ENTREE (dans le moteur du jeu)
# =============================================================================
def _ease(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def _lerp(a, b, k):
    return a + (b - a) * k


def CutsceneSoldier(game, pos, angle):
    """Le soldat du joueur vu de l'extérieur (ses vraies images, comme dans les cinématiques de niveau)."""
    from intros import Actor, GUNS
    w = game.weapon.current_weapon
    a = Actor(game, pos, angle, w if w in GUNS else 'shotgun')
    a.breath = True                                    # nuit froide : la buée sort de son casque
    a.move_to = a.place
    return a


class ArenaCutscene:
    """Cinématique d'entrée dans l'arène, jouée dans le moteur (vraie 3D du jeu, caméra libre)."""
    END = 39500
    START = (25.5, 42.6)            # le soldat sort du tunnel...
    STOP = (25.5, 26.5)             # ... et s'arrête au centre de la piste
    WALK = (5600, 13200)

    def __init__(self, game, arena):
        self.game = game
        self.arena = arena
        self.t0 = pg.time.get_ticks()
        self.done = False
        self.skip_t = None
        self.snd = ArenaSounds.get(game)
        self.soldier = CutsceneSoldier(game, self.START, -math.pi / 2)
        from intros import make_partner
        self.partner = make_partner(game, self.soldier)
        self.events = set()
        self.font_title = pg.font.SysFont('Arial', 50, bold=True)
        self.font_sub = pg.font.SysFont('Arial', 19, bold=True)
        self.font_hint = pg.font.SysFont('Arial', 13, bold=True)
        self.sub = Subtitles(game)
        from scope import BASE_FOV
        self.base_fov = BASE_FOV
        self.fov = BASE_FOV
        p = game.player
        self.saved = (p.x, p.y, p.angle, p.pitch, p.z)
        game.weapon.stop_hum()
        pg.mixer.music.fadeout(1200)
        self.snd.crowd(0.75)
        set_mood(0.75, 0.75)
        self.spawned = False

    # ------------------------------------------------------------ caméra
    def camera(self, x, y, z_eye, look_x, look_y, look_z, fov=None):
        g = self.game
        p = g.player
        p.x, p.y = x, y
        p.z = z_eye - 0.5
        p.moving = False
        p.recoil = 0.0
        d = math.hypot(look_x - x, look_y - y) or 1e-3
        p.angle = math.atan2(look_y - y, look_x - x) % math.tau
        import raycasting as rcm
        p.pitch = max(-260, min(260, (look_z - z_eye) / d * rcm.SCREEN_DIST))
        fov = fov or self.base_fov
        if abs(fov - self.fov) > 1e-4:
            from scope import set_fov
            set_fov(fov)
            self.fov = fov

    def once(self, key, t, at):
        if t >= at and key not in self.events:
            self.events.add(key)
            return True
        return False

    def skip(self):
        if self.skip_t is None:
            self.skip_t = pg.time.get_ticks()

    def walk_pos(self, t):
        k = (t - self.WALK[0]) / (self.WALK[1] - self.WALK[0])
        k = max(0.0, min(1.0, k))
        k = k if k < 0.85 else 0.85 + (1 - (1 - (k - 0.85) / 0.15) ** 2) * 0.15      # il ralentit pour s'arrêter
        return (_lerp(self.START[0], self.STOP[0], k), _lerp(self.START[1], self.STOP[1], k))

    # ------------------------------------------------------------ déroulé
    def script(self, t):
        g = self.game
        th = getattr(g.object_handler, 'queen_throne', None)
        qx, qy = BONUS_QUEEN
        qz = BONUS_LOGE_Z + 0.65
        sx, sy = self.soldier.x, self.soldier.y
        if t >= self.WALK[0]:
            self.soldier.move_to(*self.walk_pos(t))
        if t < self.WALK[1] + 300:
            if t > self.WALK[1]:
                self.soldier.moving = False
        # --- 1. plan large depuis les gradins : la foule, l'arène, la loge
        if t < 5600:
            k = _ease(t / 5600)
            a = _lerp(0.62, 0.95, k)
            cx, cy = BONUS_CENTER[0] + math.cos(a) * 17.4, BONUS_CENTER[1] + math.sin(a) * 17.4
            fz = g.map.floor_at(cx, cy)
            self.camera(cx, cy, fz + 0.75, _lerp(25.5, 25.5, k), _lerp(10.0, 36.0, k), _lerp(1.9, 0.4, k))
            if th:
                th.mode = 'idle'
        # --- 2. le soldat sort du tunnel (caméra basse, sur le côté)
        elif t < 9200:
            k = _ease((t - 5600) / 3600)
            self.camera(_lerp(27.6, 27.0, k), _lerp(31.6, 30.6, k), 0.3, sx, sy, 0.48)
        # --- 3. derrière lui, par-dessus l'épaule, vers la loge ; il s'arrête au centre
        elif t < 12600:
            a = self.soldier.a
            fx, fy = math.cos(a), math.sin(a)
            self.camera(sx - fx * 1.5 + fy * 0.55, sy - fy * 1.5 - fx * 0.55, 0.66, qx, qy, 1.4)
        # --- 4. on tourne autour de lui : la buée sort de son casque
        elif t < 14200:
            k = _ease((t - 12600) / 1600)
            ang = self.soldier.a + _lerp(0.85, 0.45, k)                   # trois-quarts face : la buée vers nous
            cx, cy = sx + math.cos(ang) * 1.25, sy + math.sin(ang) * 1.25
            hx, hy, hz = self.soldier.head()
            self.camera(cx, cy, hz - 0.04, hx, hy, hz - 0.12, fov=self.base_fov * 0.8)
        # --- 5. zoom sur la Reine depuis le centre
        elif t < 17200:
            k = _ease((t - 14200) / 3000)
            self.camera(sx + 0.3, sy + 0.6, 0.58, qx, qy, _lerp(1.3, qz, k), fov=_lerp(self.base_fov, math.radians(24), k))
            if self.once('hush', t, 14400):
                self.snd.crowd(0.35)
                set_mood(0.45)
            if th:
                th.mode = 'angry'
        # --- 6. la Reine parle (gros plan, ses gardes autour d'elle)
        elif t < 30600:
            line = min(3, int((t - 17200) / 3350))
            if line == 2:                                  # contrechamp : le soldat face à la loge
                self.camera(sx + 0.9, sy - 1.6, 0.42, sx, sy, 0.5, fov=self.base_fov * 0.85)
            else:
                k = (t - 17200) / 13400
                self.camera(qx, qy + _lerp(7.6, 6.2, k), qz + 0.15, qx, qy, qz - 0.05,
                            fov=math.radians(40) if line < 3 else math.radians(_lerp(40, 30, (t - 27250) / 3350)))
            for i, txt in enumerate(CUTSCENE_LINES):
                if self.once('line%d' % i, t, 17200 + i * 3350):
                    self.sub.say(txt, speed=36)
                    if i == 3:
                        self.snd.crowd(0.9)
            if t > 28700 and self.once('roar1', t, 28700):
                self.snd.play('foule_rugit', 1.0)
                set_mood(1.0)
                g.raycasting.add_shake(6)
        # --- 7. la herse s'ouvre sous la Reine, la foule se déchaîne
        elif t < 37200:
            self.sub.clear()
            k = _ease((t - 30600) / 6600)
            self.camera(25.5, _lerp(19.5, 21.5, k), _lerp(0.45, 0.62, k), 25.5, 12.0, _lerp(0.7, 1.2, k),
                        fov=self.base_fov * 0.9)
            if th:
                th.mode = 'roar' if t < 33600 else 'angry'
            if not self.spawned and t > 30700:              # les premiers champions attendent derrière la herse
                self.spawned = True
                self.arena.preload_wave()
            if self.once('gate', t, 31400):
                g.map.open_group('herse')
                self.snd.play('herse', 1.0)
                self.snd.play('foule_rugit', 0.9)
            if 31400 < t < 36000:
                g.raycasting.add_shake(0.8)
        # --- 8. retour dans le casque : fondu, le combat commence
        else:
            self.camera(self.STOP[0], self.STOP[1], 0.5, 25.5, 14.0, 0.75)

    def update_draw(self):
        g = self.game
        now = pg.time.get_ticks()
        g.delta_time = min(g.clock.tick(g.options.fps_limit()), 50)
        t = now - self.t0
        if self.skip_t is not None:
            if now - self.skip_t > 450:
                self.finish(skipped=True)
                return
        if t > self.END:
            self.finish()
            return
        self.script(t)
        if now > getattr(self, 'next_fog', 0):
            self.next_fog = now + 140
            tunnel_fog(g, 'gate' in self.events)
        update_mood(g.delta_time)
        self.snd.update(g.delta_time)
        g.raycasting.update()
        g.map.update(g.delta_time)
        g.update_gate_fx()
        oh = g.object_handler
        for s in list(oh.sprite_list):                     # décor et public animés (sans IA)
            s.update()
        oh.sprite_list = [s for s in oh.sprite_list if not getattr(s, 'expired', False)]
        for n in oh.npc_list:
            n.get_sprite()
        if t < 37200:
            from intros import follow
            follow(self.partner, self.soldier, now, side=0.9, behind=0.4)
            if self.partner is not None:
                self.partner.draw(now)
            self.soldier.draw(now)
        g.object_renderer.draw()
        g.fx3d.draw(g.screen)
        sc = g.screen
        self.sub.draw(sc, getattr(oh, 'queen_throne', None))
        self.overlay(sc, t, now)

    def overlay(self, sc, t, now):
        bars = 52
        sc.fill((0, 0, 0), (0, 0, WIDTH, bars))
        sc.fill((0, 0, 0), (0, HEIGHT - bars, WIDTH, bars))
        if 900 < t < 5400:                                 # titre
            a = int(255 * min(1, (t - 900) / 700, (5400 - t) / 600))
            ti = self.font_title.render("L'ARENE DES CHAMPIONS", True, (255, 200, 90))
            sh = self.font_title.render("L'ARENE DES CHAMPIONS", True, (60, 10, 0))
            st = self.font_sub.render("AU COEUR DE LA RUCHE  -  LA REINE ATTEND", True, (230, 140, 110))
            for img in (ti, sh, st):
                img.set_alpha(a)
            sc.blit(sh, sh.get_rect(center=(HALF_WIDTH + 3, HEIGHT * 0.36 + 3)))
            sc.blit(ti, ti.get_rect(center=(HALF_WIDTH, HEIGHT * 0.36)))
            sc.blit(st, st.get_rect(center=(HALF_WIDTH, HEIGHT * 0.36 + 44)))
        cuts = (5600, 9200, 12600, 14200, 17200, 30600, 37200)
        for c in cuts:                                     # petit noir entre les plans (coupe franche)
            if 0 <= t - c < 90:
                sc.fill((0, 0, 0))
        fade = 0
        if t < 700:
            fade = 255 * (1 - t / 700)
        if 36600 < t < 37200:
            fade = 255 * (t - 36600) / 600
        elif 37200 <= t < 38200:
            fade = 255 * (1 - (t - 37200) / 1000)
        if self.skip_t is not None:
            fade = max(fade, 255 * min(1.0, (now - self.skip_t) / 450))
        if fade > 1:
            v = pg.Surface(RES)
            v.set_alpha(int(min(255, fade)))
            sc.blit(v, (0, 0))
        h = self.font_hint.render("ENTREE / ECHAP : PASSER", True, (120, 120, 120))
        sc.blit(h, h.get_rect(bottomright=(WIDTH - 14, HEIGHT - 16)))

    def finish(self, skipped=False):
        if self.done:
            return
        self.done = True
        g = self.game
        from scope import set_fov
        set_fov(self.base_fov)
        p = g.player
        p.x, p.y = self.STOP
        p.angle = -math.pi / 2 % math.tau
        p.pitch = 0.0
        p.z = g.map.floor_at(p.x, p.y)
        p.vx = p.vy = 0.0
        self.sub.clear()
        if not self.spawned:
            self.spawned = True
            self.arena.preload_wave()
        self.arena.begin(skipped_intro=skipped or 'gate' not in self.events)
        g.sound.play_level_music(BONUS_LEVEL)
        g.set_mouse_capture(True)
        g.clock.tick()
