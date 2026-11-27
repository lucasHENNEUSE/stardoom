import pygame as pg
from settings import *
import os
import random
from collections import deque
import math

_IMAGE_CACHE = {}
_TINT_CACHE = {}            # (image, teinte) -> image teintée à sa taille d'origine


def load_image(path):
    """Charge une image une seule fois (évite les accès disque en plein jeu)."""
    img = _IMAGE_CACHE.get(path)
    if img is None:
        img = pg.image.load(path).convert_alpha()
        _IMAGE_CACHE[path] = img
    return img


def load_folder(path):
    key = ('folder', path)
    imgs = _IMAGE_CACHE.get(key)
    if imgs is None:
        imgs = []
        for file_name in sorted(os.listdir(path)):
            full_path = os.path.join(path, file_name)
            if os.path.isfile(full_path):
                imgs.append(load_image(full_path))
        _IMAGE_CACHE[key] = imgs
    return deque(imgs)


class SpriteObject:
    def __init__(self, game, path='resources/sprites/static_sprites/candlebra.png',
                 pos=(10.5, 3.5), scale=0.7, shift=0.27, image=None):
        self.game = game
        self.x, self.y = pos
        self.image = image if image is not None else load_image(path)
        self.IMAGE_WIDTH = self.image.get_width()
        self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
        self.IMAGE_RATIO = self.IMAGE_WIDTH / self.image.get_height()
        self.dx, self.dy, self.theta, self.screen_x, self.dist, self.norm_dist = 0, 0, 0, 0, 1, 1
        self.sprite_half_width = 0
        self.SPRITE_SCALE = scale
        self.SPRITE_HEIGHT_SHIFT = shift
        self.emit_light = False
        self.bob = 0.0              # flottement vertical (objets à ramasser)
        self.visible = False
        self.screen_rect = None
        self._cache_key = None
        self._cache_img = None

    # ------------------------------------------------------------ rendu
    def shade_for(self):
        """Couleur multiplicative + couleur de brouillard pour ce sprite."""
        rc = self.game.raycasting
        fog = rc.fog_factor(self.norm_dist)
        if self.emit_light:
            lr = lg = lb = 1.0
        else:
            lr, lg, lb = self.game.map.light_at(int(self.x), int(self.y), rc.fire_flicker)
            boost = rc.flash
            lvl, warm, loff = self.game.object_renderer.lamp()
            if lvl > 0.02:
                off = (self.screen_x - HALF_WIDTH - loff) / (WIDTH * 0.17)
                boost += math.exp(-off * off) * max(0.0, 1.2 - self.dist / 9.0) * 1.05 * lvl
            lr += boost; lg += boost; lb += boost * 0.85
        k = (1 - fog) * 255 * rc.light_mult
        q = 24
        mult = (min(255, int(lr * k) // q * q), min(255, int(lg * k) // q * q), min(255, int(lb * k) // q * q))
        fc = rc.fog_color                               # au loin, le sprite se fond dans la brume (sable, glace...)
        add = (int(fc[0] * fog) // q * q, int(fc[1] * fog) // q * q, int(fc[2] * fog) // q * q)
        return mult, add

    def get_sprite_projection(self):
        norm = max(self.norm_dist, 0.35)
        proj = SCREEN_DIST / norm * self.SPRITE_SCALE
        # taille arrondie par paliers de ~3 % : le cache d'image sert d'une image à l'autre
        step = max(2.0, proj * 0.05)
        proj = round(proj / step) * step
        proj_width = int(proj * self.IMAGE_RATIO)
        proj_height = int(proj)
        if proj_width < 1 or proj_height < 1 or proj_height > HEIGHT * 4:
            return
        mult, add = self.shade_for()
        key = (proj_width, proj_height, id(self.image), mult, add)
        if key != self._cache_key:
            # petit cache de plusieurs tailles : tourner la tête d'avant en arrière ne recalcule rien
            cache = self.__dict__.setdefault('_size_cache', {})
            img = cache.get(key)
            if img is None:
                src = self.image
                sw, sh = src.get_size()
                if proj_width * proj_height > sw * sh and (mult != (255, 255, 255) or add != (0, 0, 0)):
                    # agrandi : on teinte l'image d'origine (petite, gardée en cache) puis on l'étire
                    # (teinter l'image déjà agrandie coûtait très cher quand la caméra bouge)
                    tk = (id(src), mult, add)
                    hit = _TINT_CACHE.get(tk)
                    tinted = hit[1] if hit is not None and hit[0] is src else None
                    if tinted is None:
                        tinted = src.copy()
                        if mult != (255, 255, 255):
                            tinted.fill(mult, special_flags=pg.BLEND_RGB_MULT)
                        if add != (0, 0, 0):
                            tinted.fill(add, special_flags=pg.BLEND_RGB_ADD)
                        if len(_TINT_CACHE) > 600:
                            _TINT_CACHE.clear()
                        _TINT_CACHE[tk] = (src, tinted)     # (garde l'image : l'id ne sera pas réutilisé)
                    img = pg.transform.scale(tinted, (proj_width, proj_height))
                else:
                    img = pg.transform.scale(src, (proj_width, proj_height))
                    if mult != (255, 255, 255):
                        img.fill(mult, special_flags=pg.BLEND_RGB_MULT)
                    if add != (0, 0, 0):
                        img.fill(add, special_flags=pg.BLEND_RGB_ADD)
                if len(cache) > 10:
                    cache.clear()
                cache[key] = img
            self._cache_key = key
            self._cache_img = img
        self.sprite_half_width = proj_width // 2
        height_shift = proj_height * self.SPRITE_HEIGHT_SHIFT
        bob = math.sin(pg.time.get_ticks() * 0.004 + self.x * 3) * proj_height * self.bob if self.bob else 0
        rc = self.game.raycasting
        # décalage vertical selon la hauteur du sol du sprite et celle des yeux du joueur
        z_off = (rc.eye - 0.5 - self.game.map.floor_at(self.x, self.y)) * SCREEN_DIST / norm
        pos = (self.screen_x - self.sprite_half_width,
               rc.horizon - proj_height // 2 + height_shift + bob + z_off)
        self.screen_rect = (pos[0], pos[1], proj_width, proj_height)
        self.game.raycasting.objects_to_render.append((self.norm_dist, self._cache_img, pos, 1))

    def get_sprite(self):
        player = self.game.player
        dx = self.x - player.x
        dy = self.y - player.y
        self.dx, self.dy = dx, dy
        self.theta = math.atan2(dy, dx)
        delta = (self.theta - player.angle + math.pi) % math.tau - math.pi
        self.screen_x = (HALF_NUM_RAYS + delta / DELTA_ANGLE) * SCALE
        self.dist = math.hypot(dx, dy)
        self.norm_dist = self.dist * math.cos(delta)
        self.visible = False
        if -self.IMAGE_HALF_WIDTH - 300 < self.screen_x < (WIDTH + self.IMAGE_HALF_WIDTH + 300) and self.norm_dist > 0.3:
            self.visible = True
            self.get_sprite_projection()

    def update(self):
        self.get_sprite()


class AnimatedSprite(SpriteObject):
    def __init__(self, game, path='resources/sprites/animated_sprites/green_light/0.png',
                 pos=(11.5, 3.5), scale=0.8, shift=0.16, animation_time=120):
        super().__init__(game, path, pos, scale, shift)
        self.animation_time = animation_time
        self.path = path.rsplit('/', 1)[0]
        self.images = self.get_images(self.path)
        self.animation_time_prev = pg.time.get_ticks() - random.randint(0, animation_time)
        self.animation_trigger = False

    def update(self):
        super().update()
        self.check_animation_time()
        self.animate(self.images)

    def animate(self, images):
        if self.animation_trigger:
            images.rotate(-1)
            self.image = images[0]

    def check_animation_time(self):
        self.animation_trigger = False
        time_now = pg.time.get_ticks()
        if time_now - self.animation_time_prev > self.animation_time:
            self.animation_time_prev = time_now
            self.animation_trigger = True

    def get_images(self, path):
        return load_folder(path)


class LightSprite(AnimatedSprite):
    """Lampe décorative qui éclaire les murs autour d'elle (voir map.compute_lightmap)."""
    _BLUE = {}

    def __init__(self, game, pos, kind='green'):
        src = 'green' if kind == 'blue' else kind          # lampe bleue = lampe verte recolorée
        path = f'resources/sprites/animated_sprites/{src}_light/0.png'
        super().__init__(game, path, pos, scale=0.8, shift=0.16, animation_time=140)
        self.emit_light = True
        if kind == 'blue':
            self.images = deque(self.blue(img) for img in self.images)
            self.image = self.images[0]

    @classmethod
    def blue(cls, img):
        out = cls._BLUE.get(id(img))
        if out is None:
            out = img.copy()
            out.fill((60, 140, 255, 255), special_flags=pg.BLEND_RGBA_MULT)
            out.fill((0, 30, 90, 0), special_flags=pg.BLEND_RGB_ADD)
            cls._BLUE[id(img)] = out
        return out


class FireSprite(SpriteObject):
    """Flamme procédurale animée. Bloque le passage tant que son levier n'est pas activé."""
    FRAMES = None

    def __init__(self, game, pos, cell, group):
        if FireSprite.FRAMES is None:
            from procedural import make_fire_frames
            FireSprite.FRAMES = [make_fire_frames(n=10, seed=s) for s in range(3)]
        frames = random.choice(FireSprite.FRAMES)
        super().__init__(game, pos=pos, scale=random.uniform(0.85, 1.05), shift=0.05, image=frames[0])
        self.frames = frames
        self.frame = random.randrange(len(frames))
        self.frame_time = pg.time.get_ticks()
        self.frame_delay = random.randint(55, 80)
        self.cell = cell
        self.group = group
        self.emit_light = True
        self.dying = False
        self.die_time = 0
        self.base_scale = self.SPRITE_SCALE
        self.expired = False

    def extinguish(self):
        if not self.dying:
            self.dying = True
            self.die_time = pg.time.get_ticks()

    def update(self):
        now = pg.time.get_ticks()
        if now - self.frame_time > self.frame_delay:
            self.frame_time = now
            self.frame = (self.frame + 1) % len(self.frames)
            self.image = self.frames[self.frame]
        if self.dying:
            t = (now - self.die_time) / 900
            if t >= 1:
                self.expired = True
                return
            self.SPRITE_SCALE = self.base_scale * (1 - t) ** 1.5
            self.SPRITE_HEIGHT_SHIFT = 0.05 + 0.45 * t
        self.get_sprite()


class PickupItem(SpriteObject):
    def __init__(self, game, path=None, pos=(1.5, 1.5), scale=0.4, shift=0.9, image=None):
        super().__init__(game, path, pos, scale, shift, image=image)
        self.picked_up = False
        self.bob = 0.04

    def update(self):
        super().update()
        if math.hypot(self.game.player.x - self.x, self.game.player.y - self.y) < 0.6:
            self.on_pickup()

    def on_pickup(self):
        self.picked_up = True


class AmmoItem(PickupItem):
    def __init__(self, game, path, pos, ammo_type, amount, scale=0.4, shift=0.9):
        super().__init__(game, path, pos, scale, shift)
        self.ammo_type = ammo_type
        self.amount = amount

    def on_pickup(self):
        self.game.player.ammo[self.ammo_type] = self.game.player.ammo.get(self.ammo_type, 0) + self.amount
        self.picked_up = True
        label = {'shotgun': 'CARTOUCHES', 'plasma': 'CELLULES PLASMA', 'mitrailleur': "BALLES DE FUSIL D'ASSAUT",
                 'sniper': 'BALLES DE PRECISION'}.get(self.ammo_type, 'BALLES')
        self.game.object_renderer.notify(f"+{self.amount} {label}", (120, 255, 120))
        self.game.sound.pickup.play()


class MedkitItem(PickupItem):
    IMAGE = None

    def __init__(self, game, pos, amount=35):
        if MedkitItem.IMAGE is None:
            from procedural import make_medkit
            MedkitItem.IMAGE = make_medkit()
        super().__init__(game, pos=pos, scale=0.32, shift=1.0, image=MedkitItem.IMAGE)
        self.amount = amount

    def update(self):
        SpriteObject.update(self)
        player = self.game.player
        if math.hypot(player.x - self.x, player.y - self.y) < 0.6 and player.health < player.max_health:
            player.health = min(player.max_health, player.health + self.amount)
            self.picked_up = True
            self.game.object_renderer.notify(f"+{self.amount} SANTE", (255, 120, 120))
            self.game.sound.pickup.play()


class DoctorNPC(SpriteObject):
    def __init__(self, game, pos=(3.5, 5.5), scale=1.0, shift=0.20):
        super().__init__(game, 'resources/sprites/d0.png', pos, scale, shift)
        try:
            self.images = [load_image('resources/sprites/d0.png'), load_image('resources/sprites/d1.png')]
        except Exception:
            surf = pg.Surface((100, 100)); surf.fill('blue')
            self.images = [surf, surf]
        self.image = self.images[0]
        self.IMAGE_WIDTH = self.image.get_width()
        self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
        self.IMAGE_RATIO = self.IMAGE_WIDTH / self.image.get_height()
        self.anim_time = 350
        self.time_prev = pg.time.get_ticks()
        self.current_frame = 0

    def update(self):
        super().update()
        if pg.time.get_ticks() - self.time_prev > self.anim_time:
            self.time_prev = pg.time.get_ticks()
            self.current_frame = (self.current_frame + 1) % len(self.images)
            self.image = self.images[self.current_frame]


class HostageNPC(SpriteObject):
    """Le prisonnier à sauver (chapitre 4)."""
    NAME = 'LE PROFESSEUR OKAFOR'

    def __init__(self, game, pos=(3.5, 5.5), image=None, hid='okafor', name=None):
        self.hid = hid
        if name:
            self.NAME = name
        if image == 'cocoon':                   # prisonnier enfermé dans un cocon de chair
            super().__init__(game, pos=pos, scale=0.75, shift=0.5 / 0.75 - 0.5, image=proc_image('make_cocoon', 9))
        else:
            super().__init__(game, 'resources/sprites/d1.png', pos, 1.0, 0.20)
        self.freed = 'h:' + hid in game.map.progress
        if self.freed and image == 'cocoon':
            self.free()

    def free(self):
        self.freed = True
        self.game.map.progress.add('h:' + self.hid)
        if self.SPRITE_SCALE != 1.0:            # le cocon est arraché : le professeur apparaît
            img = load_image('resources/sprites/d1.png')
            self.image = img
            self.IMAGE_WIDTH = img.get_width()
            self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
            self.IMAGE_RATIO = self.IMAGE_WIDTH / img.get_height()
            self.SPRITE_SCALE, self.SPRITE_HEIGHT_SHIFT = 1.0, 0.20


class ShipSprite(SpriteObject):
    """Le vaisseau du joueur, posé sur l'aire d'atterrissage : l'image dépend de l'angle de vue
    (face, arrière, flanc gauche / droit) ; la porte du flanc gauche s'ouvre quand l'aire est déverrouillée."""
    VIEWS = ('face', 'gauche', 'arriere', 'droit')
    _IMAGES = {}

    def __init__(self, game, cfg):
        if not ShipSprite._IMAGES:
            for name in self.VIEWS + ('gauche_ouvert',):
                img = pg.image.load(f'resources/sprites/vaisseau/{name}.png').convert_alpha()
                ShipSprite._IMAGES[name] = img.subsurface(img.get_bounding_rect()).copy()
        scale = cfg.get('scale', 2.3)
        super().__init__(game, pos=cfg['pos'], scale=scale, shift=0.5 / scale - 0.5,
                         image=ShipSprite._IMAGES['gauche'])
        self.heading = cfg.get('heading', 0.0)
        self.open_group = cfg.get('open')
        self.ramp = cfg.get('ramp', cfg['pos'])

    @property
    def is_open(self):
        return self.open_group is None or self.open_group in self.game.map.progress

    def update(self):
        p = self.game.player
        phi = math.atan2(p.y - self.y, p.x - self.x)
        rel = (phi - self.heading + math.pi) % math.tau - math.pi     # 0 = devant le nez
        if abs(rel) < math.pi / 4:
            view = 'face'
        elif abs(rel) > 3 * math.pi / 4:
            view = 'arriere'
        elif rel < 0:
            view = 'gauche_ouvert' if self.is_open else 'gauche'
        else:
            view = 'droit'
        img = ShipSprite._IMAGES[view]
        self.image = img
        self.draw_fixed(view, img)

    # angle de la direction (depuis le centre) d'où chaque vue est regardée
    VIEW_DIR = {'face': 0.0, 'arriere': math.pi, 'gauche': -math.pi / 2, 'gauche_ouvert': -math.pi / 2,
                'droit': math.pi / 2}

    def draw_fixed(self, view, img):
        """Le vaisseau ne pivote plus vers le joueur : l'image de la vue est posée sur un panneau FIXE,
        planté au centre du vaisseau et orienté selon cette vue ; il est dessiné colonne par colonne en
        perspective (comme un mur), donc il se raccourcit quand on tourne autour. À 45°, au moment où
        l'image change, les deux panneaux ont exactement la même largeur apparente."""
        import numpy as np
        g = self.game
        rc = g.raycasting
        p = g.player
        if not hasattr(rc, 'ray_dx'):
            return
        a = self.heading + self.VIEW_DIR[view]
        nx, ny = math.cos(a), math.sin(a)                  # normale du panneau (vers le joueur)
        rx, ry = ny, -nx                                   # droite de l'image, vue de face
        H = self.SPRITE_SCALE                              # hauteur du vaisseau (unités du monde)
        W = H * img.get_width() / img.get_height()
        ax, ay = self.x - rx * W / 2, self.y - ry * W / 2  # bord gauche du panneau
        ex, ey = rx * W, ry * W
        dx, dy = rc.ray_dx.astype(np.float64), rc.ray_dy.astype(np.float64)
        denom = dx * ey - dy * ex
        ok = np.abs(denom) > 1e-6
        denom = np.where(ok, denom, 1.0)
        qx, qy = ax - p.x, ay - p.y
        t = (qx * ey - qy * ex) / denom
        sv = (qx * dy - qy * dx) / denom
        vis = ok & (t > 0.25) & (sv >= 0) & (sv <= 1)
        rays = np.nonzero(vis)[0]
        self.screen_rect = None
        if rays.size == 0:
            return
        depth = t[rays] * rc.ray_cos[rays]
        dmin = float(depth.min())
        self.norm_dist = dmin
        self.dist = dmin
        self.screen_x = int(rays.mean()) * SCALE
        # éclairage (comme les autres sprites) : image teintée une fois par niveau de lumière
        mult, add = self.shade_for()
        key = (id(img), mult, add)
        cache = self.__dict__.setdefault('_shade_cache', {})
        shaded = cache.get(key)
        if shaded is None:
            shaded = img.copy()
            if mult != (255, 255, 255):
                shaded.fill(mult, special_flags=pg.BLEND_RGB_MULT)
            if add != (0, 0, 0):
                shaded.fill(add, special_flags=pg.BLEND_RGB_ADD)
            if len(cache) > 12:
                cache.clear()
            cache[key] = shaded
        iw, ih = shaded.get_size()
        base = g.map.floor_at(self.x, self.y)
        top = base + H
        horizon, eye = rc.horizon, rc.eye
        append = rc.objects_to_render.append
        us = np.clip((sv[rays] * iw).astype(np.int32), 0, iw - 1)
        for r, d, u in zip(rays.tolist(), depth.tolist(), us.tolist()):
            k = SCREEN_DIST / d
            y0 = horizon - (top - eye) * k
            y1 = horizon - (base - eye) * k
            hpx = y1 - y0
            if hpx < 1:
                continue
            vy0, vy1 = max(0.0, y0), min(float(HEIGHT), y1)  # seulement la partie visible à l'écran
            if vy1 <= vy0:
                continue
            t0 = int((vy0 - y0) / hpx * ih)
            t1 = max(t0 + 1, min(ih, int(math.ceil((vy1 - y0) / hpx * ih))))
            col = shaded.subsurface((u, t0, 1, t1 - t0))
            append((d, pg.transform.scale(col, (SCALE, int(vy1 - vy0) + 1)), (r * SCALE, int(vy0))))

    def near_ramp(self, max_dist=1.7):
        p = self.game.player
        return math.hypot(p.x - self.ramp[0], p.y - self.ramp[1]) < max_dist


class Puddle(SpriteObject):
    """Flaque d'eau de fuite au sol."""
    def __init__(self, game, pos):
        img = proc_image('make_puddle', random.randint(0, 5))
        super().__init__(game, pos=pos, scale=0.12, image=img)
        self.SPRITE_HEIGHT_SHIFT = floor_shift(self.SPRITE_SCALE)


class ElectricWire(SpriteObject):
    """Câble électrique arraché qui pend du toit : le toucher électrocute. Il faut le contourner."""
    FRAMES = None
    RADIUS = 0.5

    def __init__(self, game, pos):
        if ElectricWire.FRAMES is None:
            from procedural import make_wire_frames
            ElectricWire.FRAMES = make_wire_frames()
        super().__init__(game, pos=pos, scale=1.0, shift=0.0, image=ElectricWire.FRAMES[0])
        self.emit_light = True
        self.phase = random.randint(0, 5)
        self.last_hit = 0
        self.next_zap = pg.time.get_ticks() + random.randint(800, 2500)

    def update(self):
        now = pg.time.get_ticks()
        self.image = ElectricWire.FRAMES[(now // 70 + self.phase) % len(ElectricWire.FRAMES)]
        p = self.game.player
        d = math.hypot(p.x - self.x, p.y - self.y)
        snd = self.game.sound
        if now > self.next_zap:                 # crépitement, plus fort de près
            self.next_zap = now + random.randint(900, 2600)
            if d < 6 and getattr(snd, 'zap', None):
                ch = snd.zap.play()
                if ch:
                    ch.set_volume(max(0.0, 1 - d / 6) * snd.sfx_level())
        if d < self.RADIUS and now - self.last_hit > 450 and p.health > 0:
            self.last_hit = now
            p.get_damage(9, source=(self.x, self.y))
            self.game.raycasting.flash = 0.8
            self.game.raycasting.add_shake(8)
            if getattr(snd, 'zap', None):
                snd.zap.play()
            self.game.object_renderer.notify("ELECTROCUTE ! EVITE LES CABLES", (140, 200, 255))
        super().update()


class ObjectiveSprite(SpriteObject):
    """Objet de mission : il faut MAINTENIR E à côté (colmater une brèche, poser une charge, console)."""
    HOLD = {'seal': 4000, 'core': 3000, 'console': 3000, 'burrow': 2600}
    VERB = {'seal': "COLMATER LA BRECHE", 'core': "POSER UNE CHARGE", 'console': "ACTIVER",
            'burrow': "SCELLER LE TERRIER (CHARGE)"}

    def __init__(self, game, oid, kind, pos, label=None, needs=()):
        import procedural as pr
        self.oid, self.kind, self.needs = oid, kind, tuple(needs)
        self.label = label or self.VERB[kind]
        if kind == 'seal':                       # la brèche elle-même est dans le mur : objet invisible
            blank = pg.Surface((2, 2), pg.SRCALPHA)
            self.frames = self.done_frames = [blank]
            scale = 0.5
        elif kind == 'burrow':                  # terrier / nid : gueule qui bave des monstres tant qu'il est ouvert
            self.frames = [proc_image('make_burrow', True, i, 0) for i in range(8)]
            self.done_frames = [proc_image('make_burrow', False, i, 0) for i in range(8)]
            scale = 0.62
            self.next_spawn = pg.time.get_ticks() + random.randint(3000, 6000)
        elif kind == 'core':
            self.frames = [proc_image('make_alien_core', i) for i in range(6)]
            charge = pr.make_charge(True)
            self.done_frames = []
            for f in self.frames:
                f = f.copy()
                f.blit(charge, charge.get_rect(center=(80, 120)))
                self.done_frames.append(f)
            scale = 1.25
        else:
            self.frames = [pr.make_console(False)]
            self.done_frames = [pr.make_console(True)]
            scale = 0.55
        super().__init__(game, pos=pos, scale=scale, shift=0.5 / scale - 0.5, image=self.frames[0])
        self.hold = 0
        self.next_air = 0
        if kind == 'seal':
            self.setup_breach()

    @property
    def done(self):
        return 'o:' + self.oid in self.game.map.progress

    # ------------------------------------------------------------ brèche : soudure et fuite d'air
    def setup_breach(self):
        """Retrouve la case de mur percée la plus proche et le point de sa face tourné vers la pièce."""
        wm = self.game.map.world_map
        from map import BREACH_CODES
        cells = [c for c, v in wm.items() if v in BREACH_CODES]
        cell = min(cells, key=lambda c: (c[0] + 0.5 - self.x) ** 2 + (c[1] + 0.5 - self.y) ** 2) if cells else None
        self.wall_cell = cell
        if cell is None:
            self.face = (self.x, self.y)
            return
        wx, wy = cell[0] + 0.5, cell[1] + 0.5
        dx, dy = self.x - wx, self.y - wy
        if abs(dx) > abs(dy):
            self.face = (wx + (0.52 if dx > 0 else -0.52), wy)
        else:
            self.face = (wx, wy + (0.52 if dy > 0 else -0.52))
        self.game.map.breach_tiles[self.oid] = wm[cell]

    @property
    def seal_progress(self):
        if self.done:
            return 1.0
        return self.game.map.breach_prog.get(self.oid, 0.0)

    def breach_air(self, dt):
        """L'air de la pièce est aspiré vers la brèche : volutes, poussières et débris filent vers le trou."""
        g = self.game
        leak = 1.0 - self.seal_progress
        if leak <= 0.02:
            return
        r = g.object_renderer
        fx, fy = self.face
        p = g.player
        if math.hypot(p.x - fx, p.y - fy) > 9:
            return
        self.next_air -= dt * leak
        while self.next_air <= 0:
            self.next_air += 45
            a = random.uniform(0, math.tau)
            d = random.uniform(0.8, 2.8)
            sx, sy = fx + math.cos(a) * d, fy + math.sin(a) * d
            if g.map.is_blocked(int(sx), int(sy)):
                continue
            # bouffée de brume : tourne autour de la brèche en s'en rapprochant (spirale), puis disparaît dedans
            r._add(sx, sy, random.uniform(0.2, 0.85), fx, fy, random.uniform(0.9, 1.4),
                   random.uniform(1800, 2600), random.uniform(0.10, 0.22),
                   random.choice([(190, 205, 220), (160, 180, 200), (215, 225, 235)]), 'mist')
        if random.random() < 0.08 * leak:                               # petit débris arraché
            a = random.uniform(0, math.tau)
            sx, sy = fx + math.cos(a) * 2.0, fy + math.sin(a) * 2.0
            if not g.map.is_blocked(int(sx), int(sy)):
                r._add(sx, sy, 0.05, fx, fy, 3.0, 1400, 0.025, (120, 118, 110), 'mist')
        # le souffle tire le joueur vers la brèche
        d = math.hypot(fx - p.x, fy - p.y)
        if 0.6 < d < 3.5:
            pull = 0.0009 * leak * (1 - d / 3.5) * dt
            p.check_wall_collision((fx - p.x) / d * pull, (fy - p.y) / d * pull)

    def weld(self, dt):
        """Le joueur maintient E face à la brèche : soudeuse en main, étincelles, la brèche se rebouche."""
        g = self.game
        prog = min(1.0, self.seal_progress + dt / self.HOLD['seal'])
        g.map.breach_prog[self.oid] = prog
        w = g.weapon
        w.welding_until = pg.time.get_ticks() + 140
        r = g.object_renderer
        r.action_progress = ("SOUDURE DE LA BRECHE", prog)
        fx, fy = self.face
        # point de soudure : sur le front de la plaque, qui avance vers le centre du trou
        a = random.uniform(0, math.tau)
        rad = 0.33 * (1 - prog) + 0.02
        p = g.player
        side = (-(fy - p.y), fx - p.x)
        n = math.hypot(*side) or 1
        ox = side[0] / n * math.cos(a) * rad
        oy = side[1] / n * math.cos(a) * rad
        z = 0.53 + math.sin(a) * rad * 0.9
        back = math.atan2(p.y - fy, p.x - fx)
        r.spawn_weld_sparks(fx + ox, fy + oy, z, back)
        g.raycasting.flash = max(g.raycasting.flash, random.uniform(0.25, 0.55))
        if random.random() < 0.15:
            g.raycasting.add_shake(0.8)
        if prog >= 1.0:
            self.complete()

    _CHARGE_CACHE = {}

    def charge_text(self):
        hz = self.game.hazards
        if hz.countdown_end is not None:
            left = max(0, hz.countdown_end - pg.time.get_ticks()) // 1000
            return f"{left // 60:02d}:{left % 60:02d}"
        return "ARMEE"

    def core_with_charge(self, i, now):
        """Coeur palpitant avec la charge fixée dessus : écran (ARMEE / compte à rebours), voyant qui clignote."""
        import procedural as pr
        text = self.charge_text()
        led = (now // (250 if self.game.hazards.countdown_end else 500)) % 2 == 0
        key = (i, text, led)
        img = self._CHARGE_CACHE.get(key)
        if img is None:
            img = self.frames[i].copy()
            bomb = pr.bomb_image('bombe')
            if bomb is not None:                        # la bombe (image du jeu) fixée sur le coeur
                bx, by, bw, bh = 237, 59, 165, 277
                k = 66 / bh                             # bombe compacte, plaquée au centre du coeur
                piece = pg.transform.smoothscale(bomb.subsurface((bx, by, bw, bh)), (int(bw * k), int(bh * k)))
                pos = (80 - piece.get_width() // 2, 104 - piece.get_height() // 2)
                img.blit(piece, pos)
                pr.bomb_overlay(img, k, (pos[0] - bx * k, pos[1] - by * k), text, led)
            else:
                ch = pg.transform.smoothscale(pr.make_demo_charge(0, text, led), (118, 94))
                img.blit(ch, ch.get_rect(center=(80, 118)))
            if len(self._CHARGE_CACHE) > 240:
                self._CHARGE_CACHE.clear()
            self._CHARGE_CACHE[key] = img
        return img

    def update(self):
        g = self.game
        now = pg.time.get_ticks()
        if self.kind == 'core' and self.done:
            self.image = self.core_with_charge((now // 120) % len(self.frames), now)
        else:
            frames = self.done_frames if self.done else self.frames
            self.image = frames[(now // 120) % len(frames)]
        if self.kind == 'core':
            self.emit_light = True
        if self.kind == 'seal':
            self.update_seal()
            return
        if self.kind == 'burrow':
            self.burrow_fx(now)
            if not self.done:
                self.burrow_spawn()
        if not self.done:
            p = g.player
            if math.hypot(p.x - self.x, p.y - self.y) < 1.6:
                missing = [n for n in self.needs if 'm:' + n not in g.map.progress]
                r = g.object_renderer
                if missing:
                    r.prompt = "VERROUILLE : ACCOMPLIS D'ABORD LES AUTRES OBJECTIFS"
                else:
                    r.prompt = f"[MAINTIENS E]  {self.label}"
                    if pg.key.get_pressed()[pg.K_e] and p.health > 0:
                        self.hold += g.delta_time
                        frac = min(1.0, self.hold / self.HOLD[self.kind])
                        label = self.label
                        if self.kind in ('core', 'burrow'):     # pose de la charge en 3 étapes
                            stage = 0 if frac < 0.34 else 1 if frac < 0.67 else 2
                            label = ("FIXATION DES PINCES MAGNETIQUES", "BRANCHEMENT DES DETONATEURS",
                                     "ARMEMENT DE LA CHARGE")[stage]
                            w = g.weapon
                            w.placing_until = now + 140
                            w.place_progress = frac
                            if stage != getattr(self, '_stage', -1):
                                self._stage = stage
                                if getattr(g.sound, 'beep', None):
                                    g.sound.beep.play()
                        r.action_progress = (label, frac)
                        if self.hold >= self.HOLD[self.kind]:
                            self.complete()
                    else:
                        self.hold = max(0, self.hold - g.delta_time * 2)
            else:
                self.hold = 0
        super().update()

    def update_seal(self):
        g = self.game
        dt = g.delta_time
        if self.done:
            return
        self.breach_air(dt)
        p = g.player
        fx, fy = self.face
        d = math.hypot(p.x - fx, p.y - fy)
        facing = abs((math.atan2(fy - p.y, fx - p.x) - p.angle + math.pi) % math.tau - math.pi) < 0.6
        if d < 1.7:
            missing = [n for n in self.needs if 'm:' + n not in g.map.progress]
            r = g.object_renderer
            if missing:
                r.prompt = "VERROUILLE : ACCOMPLIS D'ABORD LES AUTRES OBJECTIFS"
            elif not facing:
                r.prompt = "PLACE-TOI FACE A LA BRECHE"
            else:
                pct = int(self.seal_progress * 100)
                r.prompt = f"[MAINTIENS E]  {self.label}" + (f"  ({pct}%)" if pct else "")
                if pg.key.get_pressed()[pg.K_e] and p.health > 0:
                    self.weld(dt)

    def burrow_fx(self, now):
        """Nid vivant : spores verdâtres et vapeur qui s'échappent de la gueule, lueur verte.
        Nid détruit : il fume encore longtemps, braises qui s'envolent, lueur orangée."""
        g = self.game
        r = g.object_renderer
        p = g.player
        if math.hypot(p.x - self.x, p.y - self.y) > 16:
            return
        self.emit_light = True
        if not self.done:
            if random.random() < 0.25:
                r._add(self.x + random.uniform(-0.25, 0.25), self.y + random.uniform(-0.25, 0.25), 0.05,
                       random.uniform(-0.0002, 0.0002), random.uniform(-0.0002, 0.0002), 0.0006,
                       random.uniform(1200, 2200), random.uniform(0.008, 0.016),
                       random.choice(((120, 255, 100), (170, 230, 90), (90, 200, 120))), 'spark')
            if random.random() < 0.04:
                r.spawn_smoke(self.x, self.y, 0.05, 1, size=(0.2, 0.4), life=(900, 1600), color=(90, 120, 70),
                              rise=0.0004, spread=0.2)
        else:
            if random.random() < 0.12:
                r.spawn_smoke(self.x + random.uniform(-0.2, 0.2), self.y + random.uniform(-0.2, 0.2), 0.05, 1,
                              size=(0.25, 0.55), life=(1800, 3200), color=(40, 36, 34), rise=0.0006, spread=0.15)
            if random.random() < 0.15:
                r._add(self.x + random.uniform(-0.3, 0.3), self.y + random.uniform(-0.3, 0.3), 0.05,
                       random.uniform(-0.0002, 0.0002), random.uniform(-0.0002, 0.0002), 0.0009,
                       random.uniform(700, 1400), 0.008, random.choice(((255, 140, 40), (255, 90, 20), (255, 200, 80))),
                       'spark')

    def burrow_spawn(self):
        """Tant que le terrier est ouvert, des créatures en sortent quand le joueur est dans les parages."""
        g = self.game
        now = pg.time.get_ticks()
        p = g.player
        if now < self.next_spawn:
            return
        self.next_spawn = now + random.randint(6500, 10000)
        oh = g.object_handler
        if math.hypot(p.x - self.x, p.y - self.y) > 14 or oh.alive_count() >= g.map.cfg.get('burrow_cap', 14):
            return
        from npc import NPC_TYPES
        kind = random.choice(g.map.cfg.get('burrow_kinds', ('caco', 'soldier', 'mv')))
        a = random.uniform(0, math.tau)
        x, y = self.x + math.cos(a) * 0.6, self.y + math.sin(a) * 0.6
        if g.map.is_blocked(int(x), int(y)):
            x, y = self.x, self.y
        npc = NPC_TYPES[kind](g, pos=(x, y))
        npc.alerted = True
        oh.add_npc(npc)
        g.object_renderer.spawn_smoke(self.x, self.y, 0.05, 5, size=(0.3, 0.55), life=(900, 1500),
                                      color=(110, 80, 60), rise=0.0006, spread=0.3)
        g.object_renderer.spawn_blood(self.x, self.y, 0.2, 14, a, (110, 0, 10))
        if getattr(g.sound, 'caco', None):
            g.sound.caco.play()

    def complete(self):
        g = self.game
        g.map.progress.add('o:' + self.oid)
        g.sound.clunk.play()
        if self.kind == 'burrow':               # la charge s'enfonce... le nid explose et brûle
            r = g.object_renderer
            oh = g.object_handler
            oh.add_sprite(Explosion(g, (self.x, self.y)))
            for _ in range(3):                                  # chapelet d'explosions secondaires
                a = random.uniform(0, math.tau)
                oh.add_sprite(Explosion(g, (self.x + math.cos(a) * 0.6, self.y + math.sin(a) * 0.6)))
            g.sound.boom.play()
            g.raycasting.add_shake(16)
            g.raycasting.flash = max(g.raycasting.flash, 0.9)
            r.spawn_explosion_particles(self.x, self.y)
            r.spawn_explosion_particles(self.x + 0.3, self.y - 0.3)
            for _ in range(5):                                  # chair et bave projetées
                r.spawn_gibs(self.x, self.y, 0.3, random.uniform(0, math.tau), (60, 90, 30))
                r.spawn_blood(self.x, self.y, 0.4, 16, random.uniform(0, math.tau), (110, 140, 40))
            for _ in range(40):                                 # gerbe de braises
                a = random.uniform(0, math.tau)
                sp = random.uniform(0.001, 0.004)
                r._add(self.x, self.y, 0.2, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.002, 0.005),
                       random.uniform(800, 1600), 0.01, random.choice(((255, 160, 40), (255, 90, 20), (255, 220, 120))),
                       'spark')
            r.spawn_smoke(self.x, self.y, 0.1, 18, size=(0.6, 1.2), life=(2200, 3800),
                          color=(46, 40, 36), rise=0.0008, spread=0.6)
            oh.add_sprite(SmokeEmitter(g, (self.x, self.y), 9000, 1.3))
            lights = g.extra_lights.setdefault(g.current_level, [])
            lights.append(((self.x, self.y), 'fire'))           # le cratère rougeoie
            g.map.compute_lightmap()
            g.object_renderer.notify("TERRIER SCELLE", (255, 200, 120), big=True)
        elif self.kind == 'core':
            g.sound.beep.play()
            g.object_renderer.notify("CHARGE POSEE", (255, 90, 60), big=True)
        elif self.kind == 'seal':
            g.sound.hiss.play()
            g.object_renderer.notify("BRECHE COLMATEE - PRESSION RETABLIE", (120, 220, 255), big=True)
        else:
            g.object_renderer.notify(self.label + " : OK", (120, 255, 160), big=True)
        g.checkpoint()


class PowerCell(SpriteObject):
    """Cellule d'énergie à ramasser (mission)."""
    def __init__(self, game, cid, pos):
        self.cid = cid
        kind = game.map.cfg.get('cell_kind')
        fn = {'core': 'make_nav_core', 'fragment': 'make_seal_fragment'}.get(kind, 'make_power_cell')
        self.label = {'core': "NOYAU DE NAVIGATION", 'fragment': "FRAGMENT DU SCEAU"}.get(kind, "CELLULE D'ENERGIE")
        super().__init__(game, pos=pos, scale=0.32, shift=0.5 / 0.32 - 0.5, image=proc_image(fn))
        self.picked_up = 'c:' + cid in game.map.progress
        self.emit_light = True
        self.bob = 0.04

    def update(self):
        if self.picked_up:
            return
        p = self.game.player
        if math.hypot(p.x - self.x, p.y - self.y) < 0.7:
            g = self.game
            g.map.progress.add('c:' + self.cid)
            self.picked_up = True
            n = sum(1 for c in g.object_handler.collectibles if c.picked_up)
            g.object_renderer.notify(f"{self.label}  {n}/{len(g.object_handler.collectibles)}", (90, 230, 255),
                                     big=True)
            g.sound.pickup.play()
            g.checkpoint()
            return
        super().update()


class O2Station(SpriteObject):
    """Borne à oxygène (3 bouteilles, manomètre, écran, voyant) : rester à côté remplit la réserve d'air ;
    pendant la recharge, le gaz fuse en sifflant des robinets."""
    FRAMES = None

    def __init__(self, game, pos):
        if O2Station.FRAMES is None:
            from procedural import make_o2_frames
            O2Station.FRAMES = make_o2_frames()
        super().__init__(game, pos=pos, scale=0.72, shift=0.5 / 0.72 - 0.5, image=O2Station.FRAMES[0])
        self.emit_light = True
        self.phase = random.randint(0, 7)
        self._hiss_t = 0

    def update(self):
        g = self.game
        now = pg.time.get_ticks()
        self.image = O2Station.FRAMES[(now // 140 + self.phase) % len(O2Station.FRAMES)]
        p = g.player
        hz = getattr(g, 'hazards', None)
        if hz is not None and math.hypot(p.x - self.x, p.y - self.y) < 1.4 and getattr(hz, 'o2', 100) < 99.5:
            if random.random() < 0.35:                         # gaz qui fuse des robinets
                g.object_renderer.spawn_smoke(self.x + random.uniform(-0.15, 0.15), self.y + random.uniform(-0.15, 0.15),
                                              0.62, 1, size=(0.08, 0.18), life=(400, 800), color=(225, 240, 245),
                                              rise=0.0007, spread=0.12)
            if now - self._hiss_t > 900 and getattr(g.sound, 'hiss', None):
                self._hiss_t = now
                g.sound.hiss.play()
        super().update()


class AnimDecor(SpriteObject):
    """Décor animé (terminal dont l'écran défile...)."""
    def __init__(self, game, pos, frames, scale, period=180):
        super().__init__(game, pos=pos, scale=scale, shift=0.5 / scale - 0.5, image=frames[0])
        self.frames = frames
        self.period = period
        self.phase = random.randint(0, len(frames) - 1)

    def update(self):
        self.image = self.frames[(pg.time.get_ticks() // self.period + self.phase) % len(self.frames)]
        super().update()


class Brazier(SpriteObject):
    """Brasero : la seule chaleur de la mine de glace."""
    FRAMES = None

    def __init__(self, game, pos):
        if Brazier.FRAMES is None:
            import procedural as pr
            bowl = pr.make_brazier_bowl()
            fire = pr.make_fire_frames(n=8, seed=11)
            Brazier.FRAMES = []
            for f in fire:
                w = max(bowl.get_width(), f.get_width())
                s = pg.Surface((w, f.get_height() + bowl.get_height() - 10), pg.SRCALPHA)
                s.blit(f, ((w - f.get_width()) // 2, 0))
                s.blit(bowl, ((w - bowl.get_width()) // 2, f.get_height() - 10))
                Brazier.FRAMES.append(s)
        super().__init__(game, pos=pos, scale=0.6, shift=0.5 / 0.6 - 0.5, image=Brazier.FRAMES[0])
        self.emit_light = True
        self.phase = random.randint(0, 7)

    def update(self):
        self.image = Brazier.FRAMES[(pg.time.get_ticks() // 80 + self.phase) % len(Brazier.FRAMES)]
        super().update()


class Grenade(SpriteObject):
    """Grenade lancée : vole en cloche, rebondit sur les murs et le sol, explose au bout de la mèche
    ou au contact d'un monstre."""
    FUSE = 1800
    SCALE_ = 0.11

    def __init__(self, game, pos, angle, pitch, carried=(0.0, 0.0)):
        super().__init__(game, pos=pos, scale=self.SCALE_, shift=floor_shift(self.SCALE_), image=proc_image('make_grenade'))
        self.base_shift = self.SPRITE_HEIGHT_SHIFT
        speed = 0.0058
        self.vx = math.cos(angle) * speed + carried[0] * 0.6
        self.vy = math.sin(angle) * speed + carried[1] * 0.6
        self.z = game.player.z + 0.45
        self.vz = 0.0026 - pitch * 0.000012                  # regarder en haut = lancer plus haut
        self.born = pg.time.get_ticks()
        self.expired = False
        self.spin = 0

    def bounce_sound(self, strength):
        snd = self.game.sound
        if strength > 0.0006 and getattr(snd, 'clinks', None):
            random.choice(snd.clinks).play()

    def update(self):
        if self.expired:                                    # déjà explosée : plus rien à faire
            return
        g = self.game
        dt = g.delta_time
        now = pg.time.get_ticks()
        gmap = g.map
        # mouvement horizontal avec rebond sur les murs
        nx = self.x + self.vx * dt
        if gmap.is_blocked(int(nx), int(self.y)):
            self.bounce_sound(abs(self.vx))
            self.vx = -self.vx * 0.5
        else:
            self.x = nx
        ny = self.y + self.vy * dt
        if gmap.is_blocked(int(self.x), int(ny)):
            self.bounce_sound(abs(self.vy))
            self.vy = -self.vy * 0.5
        else:
            self.y = ny
        # gravité, sol, plafond
        floor = gmap.floor_at(self.x, self.y)
        ceil = gmap.ceil_at(self.x, self.y) - 0.08
        self.vz -= 0.0000115 * dt
        self.z += self.vz * dt
        if self.z > ceil:
            self.z, self.vz = ceil, -abs(self.vz) * 0.3
        if self.z <= floor:
            self.bounce_sound(abs(self.vz))
            self.z = floor
            self.vz = abs(self.vz) * 0.38 if abs(self.vz) > 0.0004 else 0.0
            self.vx *= 0.62
            self.vy *= 0.62
        # contact avec un monstre (après un court instant) ou fin de la mèche
        hit = now - self.born > 160 and any(n.alive and math.hypot(n.x - self.x, n.y - self.y) < 0.45
                                           for n in g.object_handler.npc_list)
        if hit or now - self.born > self.FUSE:
            self.expired = True
            g.object_handler.explode(self.x, self.y, radius=3.0, damage=140)
            for n in g.object_handler.npc_list:             # souffle : les monstres sont projetés
                d = math.hypot(n.x - self.x, n.y - self.y)
                if n.alive and d < 3.0:
                    n.knockback(math.atan2(n.y - self.y, n.x - self.x), 0.6 * (1 - d / 3.0))
            return
        self.SPRITE_HEIGHT_SHIFT = self.base_shift - (self.z - floor) / self.SCALE_
        super().update()


class GrenadeItem(PickupItem):
    """Caisse de 2 grenades à ramasser."""
    def __init__(self, game, pos):
        super().__init__(game, pos=pos, scale=0.18, shift=floor_shift(0.18), image=proc_image('make_grenade_pickup'))

    def on_pickup(self):
        self.game.player.ammo['grenade'] = self.game.player.ammo.get('grenade', 0) + 2
        self.picked_up = True
        self.game.object_renderer.notify("+2 GRENADES  [G]", (150, 220, 120))
        self.game.sound.pickup.play()


class Icicles(SpriteObject):
    """Stalactites de glace accrochées au plafond (le haut de l'image touche le plafond)."""
    def __init__(self, game, pos):
        scale = 0.42
        gm = game.map
        c_rel = max(0.6, min(1.6, gm.ceil_at(*pos) - gm.floor_at(*pos)))
        shift = (0.5 + scale / 2 - c_rel) / scale
        super().__init__(game, pos=pos, scale=scale, shift=shift, image=proc_image('make_icicles', random.randint(0, 4)))


class BulletHole(SpriteObject):
    """Impact sur un mur (trou de balle, brûlure de plasma) : reste marqué sur la paroi."""
    SCALE_ = 0.085

    def __init__(self, game, pos, z, kind='bullet'):
        import procedural as pr
        key = ('hole', kind, random.randint(0, 5))
        img = _PROC_CACHE.get(key)
        if img is None:
            img = pr.make_bullet_hole(kind, key[2])
            _PROC_CACHE[key] = img
        s = self.SCALE_ * (1.5 if kind == 'plasma' else 1.0)
        super().__init__(game, pos=pos, scale=s, shift=(0.5 - z) / s, image=img)
        self.born = pg.time.get_ticks()
        self.kind = kind

    def update(self):
        if self.kind == 'plasma' and pg.time.get_ticks() - self.born < 2500:
            self.emit_light = True                       # métal encore incandescent
        else:
            self.emit_light = False
        super().update()


class SmokeEmitter(SpriteObject):
    """Colonne de fumée épaisse qui s'élève d'un feu qu'on vient d'éteindre (invisible lui-même)."""
    def __init__(self, game, pos, duration=4500, strength=1.0):
        super().__init__(game, pos=pos, scale=0.1, shift=0, image=pg.Surface((2, 2), pg.SRCALPHA))
        self.t0 = pg.time.get_ticks()
        self.duration = duration
        self.strength = strength
        self.expired = False
        self.acc = 0.0

    def update(self):
        now = pg.time.get_ticks()
        k = (now - self.t0) / self.duration
        if k >= 1:
            self.expired = True
            return
        self.acc += self.game.delta_time * (1 - k) * self.strength
        r = self.game.object_renderer
        while self.acc > 40:
            self.acc -= 40
            grey = random.randint(95, 140)
            r.spawn_smoke(self.x, self.y, random.uniform(0.0, 0.25), 1, size=(0.55, 1.1), life=(2600, 4200),
                          color=(grey, grey - 3, grey - 6), rise=0.0008, spread=0.3)


class WaterStream(SpriteObject):
    """Eau qui jaillit du tuyau au-dessus du feu (quelques secondes), avec vapeur."""
    FRAMES = None

    def __init__(self, game, pos, duration=3500):
        if WaterStream.FRAMES is None:
            from procedural import make_water_frames
            WaterStream.FRAMES = make_water_frames()
        super().__init__(game, pos=pos, scale=1.0, shift=0.0, image=WaterStream.FRAMES[0])
        self.t0 = pg.time.get_ticks()
        self.duration = duration
        self.expired = False

    def update(self):
        now = pg.time.get_ticks()
        if now - self.t0 > self.duration:
            self.expired = True
            return
        self.image = WaterStream.FRAMES[(now // 70) % len(WaterStream.FRAMES)]
        if random.random() < 0.5:                       # vapeur blanche au contact des braises
            self.game.object_renderer.spawn_smoke(self.x, self.y, 0.05, 1, size=(0.25, 0.5), life=(900, 1600),
                                                  color=(220, 224, 230), rise=0.0009, spread=0.3)
        super().update()


class PipeNozzle(SpriteObject):
    """Tuyau rouillé qui descend du plafond au-dessus d'un feu (relié à la vanne)."""
    def __init__(self, game, pos):
        scale = 0.42
        gm = game.map
        c_rel = max(0.7, min(1.8, gm.ceil_at(*pos) - gm.floor_at(*pos)))
        shift = (0.5 + scale / 2 - c_rel) / scale
        super().__init__(game, pos=pos, scale=scale, shift=shift, image=proc_image('make_pipe_nozzle'))


class TreasureItem(PickupItem):
    """Trésor de collection caché : flotte en tournant doucement, scintille, raconte une histoire."""
    def __init__(self, game, tid, pos):
        self.tid = tid
        super().__init__(game, pos=pos, scale=0.3, shift=floor_shift(0.3) - 0.35, image=proc_image('make_treasure', tid))
        self.emit_light = True
        self.bob = 0.06
        if tid in game.options['treasures'] and 't:' + tid in game.map.progress:
            self.picked_up = True

    def on_pickup(self):
        g = self.game
        self.picked_up = True
        g.map.progress.add('t:' + self.tid)
        if self.tid not in g.options['treasures']:
            g.options['treasures'].append(self.tid)
            g.options.save()
        g.object_renderer.treasure_card = (self.tid, pg.time.get_ticks())
        g.sound.pickup.play()
        p = g.player
        p.armor = min(100, p.armor + 25)                     # petite récompense
        g.object_renderer.notify("TRESOR !  +25 ARMURE", (255, 210, 110), big=True)


class BloodBurst(SpriteObject):
    """Gerbe de sang qui jaillit sur un monstre touché : grossit très vite puis retombe."""
    def __init__(self, game, pos, z, big=False):
        img = proc_image('make_blood_burst', random.randint(0, 5))
        self.base = 0.55 if big else 0.36
        super().__init__(game, pos=pos, scale=self.base * 0.3, shift=(0.5 - z) / (self.base * 0.3), image=img)
        self.z = z
        self.t0 = pg.time.get_ticks()
        self.life = 420 if big else 300
        self.expired = False

    def update(self):
        k = (pg.time.get_ticks() - self.t0) / self.life
        if k >= 1:
            self.expired = True
            return
        self.SPRITE_SCALE = self.base * (0.3 + 0.9 * k ** 0.5)
        self.SPRITE_HEIGHT_SHIFT = (0.5 - self.z + 0.25 * k * k) / self.SPRITE_SCALE   # le sang retombe
        super().update()


class ExtinguisherItem(PickupItem):
    """Extincteur rouillé à ramasser : il rejoint l'inventaire comme une arme (touche 4)."""
    IMG = None

    def __init__(self, game, pos):
        if ExtinguisherItem.IMG is None:
            img = pg.image.load('resources/sprites/weapon/extincteur/extincteur.png').convert_alpha()
            ExtinguisherItem.IMG = img.subsurface(img.get_bounding_rect()).copy()
        super().__init__(game, pos=pos, scale=0.42, shift=0.5 / 0.42 - 0.5, image=ExtinguisherItem.IMG)
        self.bob = 0.0
        if 'extincteur' in game.weapon.unlocked_weapons:
            self.picked_up = True

    def on_pickup(self):
        g = self.game
        self.picked_up = True
        w = g.weapon
        if 'extincteur' not in w.unlocked_weapons:
            w.unlocked_weapons.append('extincteur')
        g.player.ammo['extincteur'] = 100
        g.sound.pickup.play()
        g.object_renderer.notify("EXTINCTEUR RECUPERE  [4]  -  VISE LE FEU ET TIRE", (255, 120, 90), big=True)
        w.switch_to('extincteur')


class VortexPortal(SpriteObject):
    """Portail : vortex tournoyant. On y entre et on ressort par le portail jumeau, ailleurs dans le niveau."""
    FRAMES = {}
    COLORS = {'violet': (130, 80, 255), 'rouge': (255, 80, 40), 'vert': (60, 255, 140), 'bleu': (60, 160, 255)}

    def __init__(self, game, pos, dest, color='violet'):
        rgb = self.COLORS.get(color, (130, 80, 255))
        if color not in VortexPortal.FRAMES:
            from procedural import make_vortex_frames
            VortexPortal.FRAMES[color] = make_vortex_frames(rgb)
        self.frames = VortexPortal.FRAMES[color]
        super().__init__(game, pos=pos, scale=1.05, shift=0.0, image=self.frames[0])
        self.dest = dest
        self.color = rgb
        self.emit_light = True
        self.armed = True

    def update(self):
        g = self.game
        now = pg.time.get_ticks()
        self.image = self.frames[(now // 55) % len(self.frames)]
        p = g.player
        d = math.hypot(p.x - self.x, p.y - self.y)
        if d > 1.1:
            self.armed = True
        elif d < 0.42 and self.armed and not getattr(g, 'driving', None) and p.health > 0:
            g.teleport(self.dest, self.color)
        if random.random() < 0.25 and d < 9:                 # particules aspirées
            a = random.uniform(0, math.tau)
            g.object_renderer._add(self.x + math.cos(a) * 0.9, self.y + math.sin(a) * 0.9, random.uniform(0.1, 0.9),
                                   -math.cos(a) * 0.0012, -math.sin(a) * 0.0012, 0.0, 700, 0.012,
                                   tuple(min(255, c + 80) for c in self.color), 'spark')
        super().update()


class EggSprite(SpriteObject):
    """Oeuf de la ruche (resources/sprites/oeuf) : il palpite doucement ; quand on s'approche, certains
    éclosent - la coquille se fend, de la glaire gicle et une créature en sort."""
    IMAGES = None

    def __init__(self, game, pos, hatch=None):
        if EggSprite.IMAGES is None:
            imgs = []
            for name in ('oeuf_ferme', 'oeuf_eclos'):
                img = load_image('resources/sprites/oeuf/%s.png' % name)
                imgs.append(img.subsurface(img.get_bounding_rect()).copy())
            EggSprite.IMAGES = imgs
        self.base_scale = random.uniform(0.36, 0.44)
        super().__init__(game, pos=pos, scale=self.base_scale, shift=0.5 / self.base_scale - 0.5,
                         image=EggSprite.IMAGES[0])
        self.phase = random.uniform(0, math.tau)
        self.hatched = False
        self.will_hatch = (random.random() < 0.45) if hatch is None else hatch

    def update(self):
        g = self.game
        if not self.hatched:
            t = pg.time.get_ticks() * 0.0035 + self.phase
            beat = max(0.0, math.sin(t)) ** 6                     # battement : l'embryon remue
            s = self.base_scale * (1.0 + 0.035 * beat)
            self.SPRITE_SCALE = s
            self.SPRITE_HEIGHT_SHIFT = 0.5 / s - 0.5
            p = g.player
            if self.will_hatch and math.hypot(p.x - self.x, p.y - self.y) < 2.8 and not getattr(g, 'driving', None):
                self.hatch()
        super().update()

    def hatch(self):
        g = self.game
        self.hatched = True
        self.image = EggSprite.IMAGES[1]
        self.IMAGE_WIDTH = self.image.get_width()
        self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
        self.IMAGE_RATIO = self.IMAGE_WIDTH / self.image.get_height()
        self.SPRITE_SCALE = self.base_scale
        self.SPRITE_HEIGHT_SHIFT = 0.5 / self.base_scale - 0.5
        r = g.object_renderer
        for _ in range(3):
            r.spawn_blood(self.x, self.y, 0.35, 14, random.uniform(0, math.tau), (90, 120, 30))
        r.spawn_smoke(self.x, self.y, 0.3, 3, size=(0.2, 0.4), life=(700, 1200), color=(90, 110, 50),
                      rise=0.0005, spread=0.2)
        snd = getattr(g.sound, 'caco', None)
        if snd:
            snd.play()
        from npc import NPC_TYPES
        kind = random.choice(g.map.cfg.get('egg_kinds', ('mv', 'caco')))
        npc = NPC_TYPES[kind](g, pos=(self.x, self.y))
        npc.alerted = True
        g.object_handler.add_npc(npc)


class Floater(SpriteObject):
    """Cadavre qui dérive en apesanteur (épave spatiale) : il tourne lentement et monte / descend."""
    def __init__(self, game, pos, img):
        super().__init__(game, pos=pos, scale=0.45, shift=-0.2, image=img)
        self.base_img = img
        self.t0 = random.uniform(0, 1000)

    def update(self):
        t = pg.time.get_ticks() * 0.001 + self.t0
        self.SPRITE_HEIGHT_SHIFT = -0.25 + 0.25 * math.sin(t * 0.6)
        ang = int((t * 12) % 360) // 15 * 15
        cache = self.__dict__.setdefault('_rot', {})
        img = cache.get(ang)
        if img is None:
            img = cache[ang] = pg.transform.rotate(self.base_img, ang)
        if img is not self.image:
            self.image = img
            self.IMAGE_WIDTH = img.get_width()
            self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
            self.IMAGE_RATIO = self.IMAGE_WIDTH / img.get_height()
        super().update()


class LeakSprite(SpriteObject):
    """Fuite au plafond : l'eau de l'océan ruisselle à l'intérieur de la base."""
    FRAMES = None

    def __init__(self, game, pos):
        if LeakSprite.FRAMES is None:
            from procedural import make_leak_frames
            LeakSprite.FRAMES = make_leak_frames()
        super().__init__(game, pos=pos, scale=1.0, shift=0.0, image=LeakSprite.FRAMES[0])
        self.phase = random.randint(0, 5)

    def update(self):
        self.image = LeakSprite.FRAMES[(pg.time.get_ticks() // 90 + self.phase) % len(LeakSprite.FRAMES)]
        super().update()


class KeyItem(PickupItem):
    def __init__(self, game, path, pos, scale=0.5, shift=0.8):
        super().__init__(game, path, pos, scale, shift)
        self.emit_light = True

    def on_pickup(self):
        self.game.player.has_key = True
        self.picked_up = True
        self.game.object_renderer.notify("CARTE D'ACCES RECUPEREE !", (255, 230, 80), big=True)
        self.game.sound.pickup.play()


class WeaponItem(PickupItem):
    """Arme cachée (fusil d'assaut, fusil de précision) : elle flotte au-dessus d'un socle lumineux."""
    INFO = {'mitrailleur': ("FUSIL D'ASSAUT", 60, (255, 200, 90)),
            'sniper': ('FUSIL DE PRECISION', 10, (120, 210, 255))}

    def __init__(self, game, name, pos):
        from soldier import gun_side
        label, ammo, col = self.INFO[name]
        gun = gun_side(name, 220)
        img = pg.Surface((240, 150), pg.SRCALPHA)
        for r in range(70, 0, -6):                       # halo
            pg.draw.ellipse(img, (*col, int(60 * (1 - r / 70))), (120 - r * 1.6, 75 - r * 0.7, r * 3.2, r * 1.4))
        img.blit(gun, gun.get_rect(center=(120, 64)))
        pg.draw.ellipse(img, (*col, 150), (40, 128, 160, 18), 3)          # socle
        super().__init__(game, pos=pos, scale=0.32, shift=0.95, image=img)
        self.name, self.label, self.ammo, self.col = name, label, ammo, col
        self.emit_light = True

    def on_pickup(self):
        g = self.game
        w = g.weapon
        g.player.ammo[self.name] = g.player.ammo.get(self.name, 0) + self.ammo
        if self.name not in w.unlocked_weapons:
            w.unlocked_weapons.append(self.name)
            w.switch_to(self.name)
            key = {'mitrailleur': '5', 'sniper': '6 - CLIC DROIT : LUNETTE'}[self.name]
            g.object_renderer.notify(f"ARME SECRETE : {self.label} !  [{key}]", self.col, big=True)
        else:
            g.object_renderer.notify(f"+{self.ammo} MUNITIONS ({self.label})", self.col)
        g.sound.pickup.play()
        self.picked_up = True


class ShotgunItem(PickupItem):
    def __init__(self, game, path='resources/sprites/weapon/shotgun.png', pos=(10.5, 3.5), scale=0.5, shift=0.8):
        super().__init__(game, path, pos, scale, shift)
        self.emit_light = True

    def on_pickup(self):
        weapon = self.game.weapon
        if 'shotgun' not in weapon.unlocked_weapons:
            weapon.unlocked_weapons.append('shotgun')
            weapon.switch_to('shotgun')
        self.game.player.ammo['shotgun'] += 8
        self.picked_up = True
        self.game.object_renderer.notify("FUSIL A POMPE RECUPERE !", (255, 230, 80), big=True)
        self.game.sound.pickup.play()


# =============================================================================
#  DÉCORS, GORE, BARILS
# =============================================================================
def floor_shift(scale):
    """Décalage vertical pour qu'un sprite de hauteur 'scale' repose sur le sol."""
    return 0.5 / scale - 0.5


def has_los(game, x, y):
    """Ligne de vue entre le joueur et (x, y) (pas de mur entre les deux)."""
    ox, oy = game.player.pos
    dist = math.hypot(ox - x, oy - y)
    steps = int(dist / 0.25) + 1
    sx, sy = (ox - x) / steps, (oy - y) / steps
    wm = game.map.world_map
    for _ in range(steps):
        x += sx
        y += sy
        if (int(x), int(y)) in wm:
            return False
    return True


_PROC_CACHE = {}


def proc_image(name, *args):
    key = (name,) + args
    img = _PROC_CACHE.get(key)
    if img is None:
        import procedural
        img = getattr(procedural, name)(*args)
        _PROC_CACHE[key] = img
    return img


class Decor(SpriteObject):
    """Décor statique posé au sol (os, cadavres...)."""
    def __init__(self, game, pos, image, scale, shift=None, emit_light=False):
        super().__init__(game, pos=pos, scale=scale,
                         shift=floor_shift(scale) if shift is None else shift, image=image)
        self.emit_light = emit_light


class BloodPool(SpriteObject):
    """Flaque de sang qui s'étend doucement."""
    def __init__(self, game, pos, size=1.0, grow=True, seed=None):
        img = proc_image('make_blood_pool', seed if seed is not None else random.randint(0, 7))
        self.final_scale = 0.13 * size
        super().__init__(game, pos=pos, scale=self.final_scale * (0.25 if grow else 1.0), image=img)
        self.grow = grow
        self.SPRITE_HEIGHT_SHIFT = floor_shift(self.SPRITE_SCALE)

    def update(self):
        if self.grow:
            self.SPRITE_SCALE = min(self.final_scale, self.SPRITE_SCALE + self.game.delta_time * 0.00012)
            self.SPRITE_HEIGHT_SHIFT = floor_shift(self.SPRITE_SCALE)
            if self.SPRITE_SCALE >= self.final_scale:
                self.grow = False
        self.get_sprite()


CORPSE_TYPES = {
    'soldier': ('resources/sprites/npc/soldier/death', 0.8, 0.25),
    'caco': ('resources/sprites/npc/caco_demon/death', 0.7, 0.27),
    'mv': ('resources/sprites/npc/mv/death', 0.8, 0.15),
    'cyber': ('resources/sprites/npc/cyber_demon/death', 1.0, 0.04),
}


def colonist_corpse():
    img = _PROC_CACHE.get('colonist')
    if img is None:
        base = load_image('resources/sprites/d0.png')
        img = pg.transform.rotate(base, 90 if random.random() < 0.5 else -90)
        img = pg.transform.smoothscale(img, (img.get_width(), int(img.get_height() * 0.55)))
        img.fill((150, 110, 110), special_flags=pg.BLEND_RGB_MULT)
        _PROC_CACHE['colonist'] = img
    return img


def make_corpse(game, pos, kind):
    """Cadavre + flaque de sang (retourne la liste de sprites à ajouter)."""
    sprites = [BloodPool(game, pos, size=random.uniform(1.0, 1.6), grow=False)]
    if kind == 'colonist':
        img = colonist_corpse()
        sprites.append(Decor(game, pos, img, 0.22))
    else:
        path, scale, shift = CORPSE_TYPES[kind]
        img = list(load_folder(path))[-1]
        sprites.append(Decor(game, pos, img, scale, shift))
    return sprites


def hanging_image():
    img = _PROC_CACHE.get('hanging')
    if img is None:
        body = pg.transform.flip(load_image('resources/sprites/d0.png'), False, True)
        bw, bh = body.get_size()
        img = pg.Surface((bw, int(bh * 1.35)), pg.SRCALPHA)
        img.blit(body, (0, int(bh * 0.35)))
        cx = bw // 2
        for y in range(0, int(bh * 0.4), 14):     # chaîne
            pg.draw.ellipse(img, (90, 90, 95), (cx - 6, y, 12, 18), 4)
        img.fill((170, 120, 120), special_flags=pg.BLEND_RGB_MULT)
        for _ in range(40):                          # sang qui coule
            x = random.randint(cx - bw // 4, cx + bw // 4)
            y = random.randint(int(bh * 0.6), int(bh * 1.3))
            pg.draw.line(img, (120, 0, 0), (x, y), (x, y + random.randint(8, 30)), random.randint(2, 5))
        _PROC_CACHE['hanging'] = img
    return img


class HangingCorpse(SpriteObject):
    """Corps pendu au plafond par une chaîne, qui se balance doucement."""
    def __init__(self, game, pos):
        scale = 0.75
        super().__init__(game, pos=pos, scale=scale, shift=0.0, image=hanging_image())
        gmap = game.map
        ch, fh = gmap.ceil_at(*pos), gmap.floor_at(*pos)
        self.SPRITE_HEIGHT_SHIFT = 0.5 - (ch - 0.5 - fh) / scale
        self.base_x = pos[0]
        self.phase = random.uniform(0, 6.28)

    def update(self):
        self.x = self.base_x + math.sin(pg.time.get_ticks() * 0.0012 + self.phase) * 0.04
        self.get_sprite()


class Explosion(SpriteObject):
    FRAMES = None

    def __init__(self, game, pos):
        if Explosion.FRAMES is None:
            from procedural import make_explosion_frames
            Explosion.FRAMES = make_explosion_frames()
        super().__init__(game, pos=pos, scale=1.5, shift=-0.05, image=Explosion.FRAMES[0])
        self.emit_light = True
        self.t = 0
        self.expired = False

    def update(self):
        self.t += self.game.delta_time
        i = int(self.t / 55)
        if i >= len(self.FRAMES):
            self.expired = True
            return
        self.image = self.FRAMES[i]
        self.get_sprite()


class Barrel(SpriteObject):
    """Baril toxique : un tir le fait exploser (réaction en chaîne possible)."""
    RADIUS = 0.3

    def __init__(self, game, pos):
        super().__init__(game, pos=pos, scale=0.42, shift=floor_shift(0.42), image=proc_image('make_barrel'))
        self.health = 25
        self.alive = True
        self.fuse = 0
        self.expired = False

    def take_damage(self, dmg, delay=0):
        if not self.alive:
            return
        self.health -= dmg
        if self.health <= 0 and not self.fuse:
            self.fuse = pg.time.get_ticks() + delay

    def ray_cast_player_npc(self):
        return has_los(self.game, self.x, self.y)

    def update(self):
        if self.fuse and pg.time.get_ticks() >= self.fuse and self.alive:
            self.alive = False
            self.expired = True
            self.game.object_handler.explode(self.x, self.y)
            return
        self.get_sprite()


class ArmorItem(PickupItem):
    def __init__(self, game, pos):
        super().__init__(game, pos=pos, scale=0.3, shift=floor_shift(0.3), image=proc_image('make_armor'))

    def update(self):
        SpriteObject.update(self)
        p = self.game.player
        if math.hypot(p.x - self.x, p.y - self.y) < 0.6 and p.armor < 100:
            p.armor = min(100, p.armor + 50)
            self.picked_up = True
            self.game.object_renderer.notify("+50 ARMURE", (120, 220, 255))
            self.game.sound.pickup.play()


class Generator(SpriteObject):
    """Générateur à tubes : éteint tant que le levier de son groupe n'est pas actionné ; au démarrage les
    tubes se remplissent d'énergie bleue, puis des anneaux de lumière et des bulles montent sans fin.
    Il éclaire la salle en bleu (vraie lumière du niveau) et ronronne."""
    FRAMES = None

    def __init__(self, game, pos, group):
        if Generator.FRAMES is None:
            from procedural import make_generator_frames
            Generator.FRAMES = make_generator_frames()
        super().__init__(game, pos=pos, scale=1.3, shift=0.5 / 1.3 - 0.5, image=Generator.FRAMES['off'])
        self.group = group
        self.on = group in game.map.progress
        self.start_t = None
        self.phase = random.randint(0, 11)
        if self.on:
            self.image = Generator.FRAMES['on'][0]
            self.emit_light = True

    def switch_on(self):
        g = self.game
        self.on = True
        self.start_t = pg.time.get_ticks()
        self.emit_light = True
        lights = g.extra_lights.setdefault(g.current_level, [])
        if ((self.x, self.y), 'blue') not in lights:
            lights.append(((self.x, self.y), 'blue'))
            g.map.compute_lightmap()
        r = g.object_renderer
        for _ in range(3):
            r.spawn_blood(self.x, self.y, 0.7, 10, random.uniform(0, math.tau), (140, 210, 255))
        for name in ('powerup', 'zap'):
            snd = getattr(g.sound, name, None)
            if snd:
                snd.play()
        g.raycasting.add_shake(3)

    def update(self):
        g = self.game
        if not self.on and self.group in g.map.progress:
            self.switch_on()
        if self.on:
            now = pg.time.get_ticks()
            if self.start_t is not None and now - self.start_t < 1500:
                self.image = Generator.FRAMES['start'][min(5, (now - self.start_t) // 250)]
            else:
                self.image = Generator.FRAMES['on'][(now // 70 + self.phase) % 12]
                if random.random() < 0.01:                     # petit arc au-dessus des tubes
                    g.object_renderer._add(self.x + random.uniform(-0.3, 0.3), self.y + random.uniform(-0.3, 0.3),
                                           0.95, 0, 0, 0.0004, 300, 0.01, (170, 220, 255), 'spark')
        super().update()


class FloorDecal(SpriteObject):
    """Décor plat posé au sol (grille, flaque d'huile, papiers, os...)."""
    def __init__(self, game, pos, kind, seed, size=1.0):
        img = proc_image('make_floor_decal', kind, seed)
        sc = 0.2 * size
        super().__init__(game, pos=pos, scale=sc, shift=floor_shift(sc), image=img)
