from sprite_object import load_folder
from gunmodel import ModelGunMixin
from settings import *
import pygame as pg
import math
import random


class Weapon(ModelGunMixin):
    INVENTORY = {
        'pistolet': {'path': 'resources/sprites/weapon/shotgun/pistolet', 'scale': 0.35, 'time': 75,
                     'damage': 26, 'label': 'PISTOLET'},
        'shotgun': {'path': 'resources/sprites/weapon/shotgun', 'scale': 0.25, 'time': 85,
                    'damage': 80, 'label': 'FUSIL A POMPE'},
        # équipement reçu au chapitre 3 : rapide, puissant, cellules d'énergie
        'extincteur': {'path': 'resources/sprites/weapon/extincteur/extincteur_mains.png', 'single': True,
                       'time': 60, 'damage': 0, 'label': 'EXTINCTEUR'},
        'plasma': {'path': 'resources/sprites/weapon/shotgun', 'scale': 0.25, 'time': 40,
                   'damage': 58, 'label': 'FUSIL A PLASMA', 'procedural': True},
        # armes cachées dans la campagne (une cachette secrète chacune) et achetables dans l'arène
        'mitrailleur': {'path': 'resources/sprites/weapon/mitrailleur/mitrailleur.png', 'model': True,
                        'time': 92, 'damage': 24, 'label': "FUSIL D'ASSAUT",
                        'muzzle': (242, 130), 'eject': (300, 255), 'height': 0.47, 'flash': 1.0},
        'sniper': {'path': 'resources/sprites/weapon/sniper/sniper.png', 'model': True,
                   'time': 1250, 'damage': 165, 'label': 'FUSIL DE PRECISION',
                   'muzzle': (241, 74), 'eject': (335, 335), 'height': 0.5, 'flash': 1.7},
    }
    ORDER = ['pistolet', 'shotgun', 'plasma', 'mitrailleur', 'sniper', 'extincteur']

    def __init__(self, game):
        self.game = game
        self.weapon_inventory = self.INVENTORY
        self.current_weapon = 'pistolet'
        self.unlocked_weapons = ['pistolet']
        self.reloading = False
        self.frame = 0
        self.anim_prev = 0
        self.dry_until = 0
        self.bob_x = self.bob_y = 0.0
        self.sway_x = self.sway_y = 0.0
        self.kick = 0.0
        self.flash_time = -1000
        self.switch_state = None
        self.switch_t = 0.0
        self.switch_target = None
        self._tint_cache = {}
        from procedural import glow
        self.flash_glow = glow(90, (255, 190, 90))
        self.melee_time = -1000         # dernier coup de couteau
        self.throw_time = -1000         # dernier lancer de grenade
        self.welding_until = 0          # soudeuse en main tant que le joueur soude une brèche
        self.spraying_until = 0         # extincteur en action
        self.spray_puffs = []
        self.spray_ch = None
        self.placing_until = 0          # charge de démolition tenue en main pendant la pose
        self.place_progress = 0.0
        self.weld_since = None
        self._welder = None
        self.weld_ch = None
        self.weld_sparks = []
        self._dip = 0
        self._knife = None
        self.heat = 0.0                 # fusil à plasma : chaleur des bobines (0..100)
        self.overheat_until = 0
        self.tracer_time = -1000
        self.hum_channel = None
        self._plasma_sets = None
        self.gun_smoke = []             # fumée qui s'échappe du fusil à plasma brûlant
        self.load_weapon(self.current_weapon)

    # --------------------------------------------------------------- fusil à plasma
    PLASMA_HEAT_PER_SHOT = 11.0       # surchauffe en ~2 s de tir continu
    PLASMA_COOL_RATE = 0.032            # par ms (≈ 32 % par seconde)
    PLASMA_LOCK = 1800                  # ms de blocage en surchauffe

    def plasma_sets(self, w, h):
        """Trois jeux d'images selon la chaleur : bobines cyan, orange, rouges."""
        if self._plasma_sets is None or self._plasma_sets[0] != (w, h):
            from procedural import make_plasma_rifle_frames
            base = list(load_folder('resources/sprites/weapon/shotgun'))[0]
            sets = []
            for col in ((70, 210, 255), (255, 150, 50), (255, 60, 40)):
                sets.append([pg.transform.smoothscale(f, (w, h)) for f in make_plasma_rifle_frames(base, col)])
            self._plasma_sets = ((w, h), sets)
        return self._plasma_sets[1]

    def draw_plasma_screen(self, screen, x, y, now):
        """Petit écran sur le flanc de l'arme : munitions restantes et barre de chaleur, en direct."""
        kx, ky = self.pk
        r = pg.Rect(x + int(300 * kx), y + int(720 * ky), int(58 * kx), int(80 * ky))
        if r.width < 8:
            return
        if not hasattr(self, '_scr_font') or self._scr_font[0] != r.width:
            self._scr_font = (r.width, pg.font.SysFont('dejavusansmono,consolas,monospace', max(8, r.width // 3), bold=True))
        f = self._scr_font[1]
        n = self.game.player.ammo.get('plasma', 0)
        col = (90, 220, 255) if self.heat < 55 else (255, 160, 60) if self.heat < 85 else (255, 70, 50)
        t = f.render(f"{n:03d}", True, col)
        screen.blit(t, t.get_rect(midtop=(r.centerx, r.y + 2)))
        bh = int(r.height * 0.5)
        pg.draw.rect(screen, (30, 40, 50), (r.x + 4, r.bottom - bh - 4, r.width - 8, bh), 1)
        fill = int((bh - 2) * self.heat / 100)
        if self.overheated and (now // 150) % 2:
            col = (255, 255, 255)
        pg.draw.rect(screen, col, (r.x + 5, r.bottom - 5 - fill, r.width - 10, fill))

    def smoke_img(self, size):
        cache = self.__dict__.setdefault('_smoke_cache', {})
        size = max(4, int(size) // 2 * 2)
        img = cache.get(size)
        if img is None:
            img = pg.Surface((size, size), pg.SRCALPHA)
            for i in range(size // 2, 0, -1):
                a = int(150 * (1 - i / (size / 2)) ** 1.5)
                pg.draw.circle(img, (120, 118, 116, a), (size // 2, size // 2), i)
            cache[size] = img
        return img

    def update_gun_smoke(self, screen, x, y, now):
        """Arme trop chaude : la fumée monte des bagues et de l'émetteur ; en surchauffe, jets de vapeur."""
        kx, ky = self.pk
        dt = self.game.delta_time
        sources = [(485, 340), (500, 410), (520, 500), (460, 580)]
        if self.heat > 60:
            rate = (self.heat - 60) / 40 * (2.5 if self.overheated else 1.0)
            for _ in range(int(rate * 2 + random.random())):
                sx, sy = random.choice(sources)
                self.gun_smoke.append([sx * kx + random.uniform(-6, 6), sy * ky, random.uniform(-0.15, 0.15),
                                       random.uniform(-1.4, -0.6), 0, random.uniform(700, 1300),
                                       random.uniform(14, 26)])
        if self.overheated and random.random() < 0.5:           # jets de vapeur des ailettes
            for side in (-1, 1):
                sx = (330 if side < 0 else 650) * kx
                self.gun_smoke.append([sx, random.uniform(490, 590) * ky, side * random.uniform(3, 6),
                                       random.uniform(-0.8, 0.2), 0, random.uniform(350, 600), random.uniform(10, 18)])
        keep = []
        for q in self.gun_smoke:
            q[4] += dt
            if q[4] > q[5]:
                continue
            q[0] += q[2] * dt / 16 + math.sin((now + q[5]) * 0.004) * 0.3
            q[1] += q[3] * dt / 16
            q[2] *= 0.96
            life = q[4] / q[5]
            img = self.smoke_img(q[6] * (1 + life * 2.5))
            img.set_alpha(int(255 * (1 - life) ** 1.2))
            screen.blit(img, (int(x + q[0] - img.get_width() / 2), int(y + q[1] - img.get_height() / 2)))
            keep.append(q)
        self.gun_smoke = keep[-150:]

    @property
    def overheated(self):
        return pg.time.get_ticks() < self.overheat_until

    def add_heat(self):
        self.heat = min(100.0, self.heat + self.PLASMA_HEAT_PER_SHOT)
        self.tracer_time = pg.time.get_ticks()
        if self.heat >= 100:
            self.overheat_until = pg.time.get_ticks() + self.PLASMA_LOCK
            snd = self.game.sound
            if getattr(snd, 'overheat', None):
                snd.overheat.play()
            self.game.object_renderer.notify("SURCHAUFFE ! LES BOBINES REFROIDISSENT", (255, 120, 50))

    def update_plasma(self, dt):
        if not self.reloading or self.overheated:
            k = 1.6 if self.overheated else 1.0
            self.heat = max(0.0, self.heat - dt * self.PLASMA_COOL_RATE * k)
        if self.overheated and self.heat <= 0:
            self.overheat_until = 0
        # ronronnement des bobines quand le fusil est en main
        snd = self.game.sound
        hum = getattr(snd, 'plasma_hum', None)
        if self.current_weapon == 'plasma' and hum is not None and not self.game.dead:
            if self.hum_channel is None or not self.hum_channel.get_busy():
                try:
                    self.hum_channel = hum.play(-1, fade_ms=400)
                except Exception:
                    self.hum_channel = None
            if self.hum_channel:
                self.hum_channel.set_volume(snd.sfx_level() * (0.25 + 0.5 * self.heat / 100))
        else:
            self.stop_hum()

    def stop_hum(self):
        if self.hum_channel:
            self.hum_channel.fadeout(250)
            self.hum_channel = None

    # --------------------------------------------------------------- chargement
    def load_weapon(self, name):
        conf = self.weapon_inventory[name]
        if conf.get('model'):                           # arme sur une seule image, animée par le code
            self.load_model(name, conf)
            return
        self.model = None
        if conf.get('single'):                          # arme dessinée sur une seule image (extincteur)
            raw = [pg.image.load(conf['path']).convert_alpha()]
            sc = WIDTH * 0.92 / raw[0].get_width()
        else:
            raw = list(load_folder(conf['path']))
            sc = conf['scale']
        w = int(raw[0].get_width() * sc)
        h = int(raw[0].get_height() * sc)
        if conf.get('single'):
            self.images = [pg.transform.smoothscale(raw[0], (w, h))]
            self.nozzle = (int(236 * sc), int(196 * sc))       # bouche de la lance dans l'image
        elif conf.get('procedural'):                  # fusil à plasma : arme dessinée (bobines, émetteur)
            self.images = self.plasma_sets(w, h)[0]
            self.muzzle = (int(485 * w / 970), int(356 * h / 1050))
            self.pk = (w / 970, h / 1050)
        else:
            self.images = [pg.transform.smoothscale(img, (w, h)) for img in raw]
        self.image = self.images[0]
        self.num_images = len(self.images)
        self.animation_time = conf['time']
        self.damage = conf['damage']
        self.label = conf['label']
        self.size = (w, h)
        self.base_weapon_pos = (HALF_WIDTH - w // 2, HEIGHT - h + 18)
        if conf.get('single'):
            self.base_weapon_pos = (HALF_WIDTH - w // 2 + 40, HEIGHT - h + 40)
        self.frame = 0
        self._tint_cache = {}

    # --------------------------------------------------------------- actions
    def start_shot(self):
        self.reloading = True
        self.frame = 0
        self.anim_prev = pg.time.get_ticks()
        self.kick = 1.0
        self.flash_time = pg.time.get_ticks()
        if getattr(self, 'model', None) is not None:
            self.kick = 0.45 if self.model['name'] == 'mitrailleur' else 1.0
            self.on_model_shot()

    def dry_fire(self):
        self.dry_until = pg.time.get_ticks() + 350

    def switch_to(self, name):
        if name in self.unlocked_weapons and name != self.current_weapon and self.switch_state is None:
            self.switch_state = 'lower'
            self.switch_t = 0.0
            self.switch_target = name
            self.reloading = True

    def change_weapon(self, direction=1):
        if len(self.unlocked_weapons) < 2 or self.switch_state:
            return
        i = self.unlocked_weapons.index(self.current_weapon)
        self.switch_to(self.unlocked_weapons[(i + direction) % len(self.unlocked_weapons)])

    def auto_switch(self):
        for name in self.unlocked_weapons:
            if name not in (self.current_weapon, 'extincteur') and self.game.player.ammo.get(name, 0) > 0:
                self.switch_to(name)
                return True
        return False

    # --------------------------------------------------------------- update
    def animate_shot(self):
        now = pg.time.get_ticks()
        if self.switch_state:
            return
        if self.dry_until:
            if now >= self.dry_until:
                self.dry_until = 0
                self.reloading = False
            return
        if self.reloading and now - self.anim_prev > self.animation_time:
            self.anim_prev = now
            self.frame += 1
            if self.frame >= self.num_images:
                self.frame = 0
                self.reloading = False
            self.image = self.images[self.frame]

    def animate_switch(self, dt):
        if not self.switch_state:
            return
        self.switch_t += dt / 160
        if self.switch_state == 'lower' and self.switch_t >= 1:
            self.current_weapon = self.switch_target
            self.load_weapon(self.current_weapon)
            self.switch_state = 'raise'
            self.switch_t = 0.0
        elif self.switch_state == 'raise' and self.switch_t >= 1:
            self.switch_state = None
            self.reloading = False

    def weapon_bobbing(self, dt):
        p = self.game.player
        k = min(1.0, dt * 0.012)
        if p.moving:
            amp = 1.6 if p.sprinting else 1.0
            tx = math.sin(p.step_phase) * 16 * amp
            ty = abs(math.cos(p.step_phase)) * 10 * amp
        else:
            t = pg.time.get_ticks() * 0.002
            tx, ty = math.sin(t) * 2, math.sin(t * 2) * 2  # respiration
        vb = self.game.options['view_bob']
        tx, ty = tx * vb, ty * vb
        self.bob_x += (tx - self.bob_x) * k
        self.bob_y += (ty - self.bob_y) * k
        # inertie à la souris : l'arme "traîne" derrière le regard
        target_sx = -max(-40, min(40, p.rel * 0.9))
        self.sway_x += (target_sx - self.sway_x) * min(1.0, dt * 0.01)
        self.kick *= max(0.0, 1 - dt * 0.012)

    def update(self):
        dt = self.game.delta_time
        self.update_model_fx(dt)
        self.animate_shot()
        self.animate_switch(dt)
        self.weapon_bobbing(dt)
        self.update_plasma(dt)
        p = self.game.player
        spraying = pg.time.get_ticks() < self.spraying_until
        if not spraying and 'extincteur' in self.unlocked_weapons:      # l'extincteur se repressurise
            p.ammo['extincteur'] = min(100.0, p.ammo.get('extincteur', 0) + dt * 0.006)
        snd = getattr(self.game.sound, 'extinguisher', None)
        if spraying and snd is not None:
            if self.spray_ch is None or not self.spray_ch.get_busy():
                self.spray_ch = snd.play(-1, fade_ms=60)
        elif self.spray_ch is not None:
            self.spray_ch.fadeout(250)
            self.spray_ch = None

    # --------------------------------------------------------------- rendu
    def tinted(self, img):
        gmap = self.game.map
        p = self.game.player
        lr, lg, lb = gmap.light_at(int(p.x), int(p.y), self.game.raycasting.fire_flicker)
        f = self.game.raycasting.flash
        q = 20
        col = tuple(min(255, int((c + f) * 255 * 1.15) // q * q) for c in (lr, lg, lb))
        key = (id(img), col)
        out = self._tint_cache.get(key)
        if out is None:
            out = img.copy()
            if col != (255, 255, 255):
                out.fill(col, special_flags=pg.BLEND_RGB_MULT)
            if len(self._tint_cache) > 64:
                self._tint_cache.clear()
            self._tint_cache[key] = out
        return out

    MELEE_MS = 260

    KNIFE_IMG = 'resources/sprites/weapon/couteau/couteau.png'

    def knife_frames(self):
        """Bras + couteau (image du jeu), recadré, mis à l'échelle et pré-tourné tous les 2 degrés."""
        if self._knife is None:
            try:
                img = pg.image.load(self.KNIFE_IMG).convert_alpha()
                img = img.subsurface(img.get_bounding_rect()).copy()
                k = 540 / img.get_width()
                img = pg.transform.smoothscale(img, (int(img.get_width() * k), int(img.get_height() * k)))
            except (pg.error, FileNotFoundError):
                from procedural import make_knife
                img = make_knife()
            self._knife = {a: pg.transform.rotozoom(img, a, 1.0) for a in range(-14, 27, 2)}
        return self._knife

    def draw_knife(self, screen, t):
        """Le bras surgit du coin inférieur droit, la lame balaie vers la gauche, puis revient."""
        frames = self.knife_frames()
        p = math.sin(math.pi * min(1.0, t * 1.15)) if t < 0.87 else 0.0     # aller rapide, retour
        a = int(round((-12 + 34 * p) / 2) * 2)
        img = frames[max(-14, min(26, a))]
        r = img.get_rect()
        r.bottomright = (int(WIDTH + 170 - 300 * p), int(HEIGHT + 150 - 200 * p))
        lit = self.tinted(img)                                  # éclairé comme le reste de l'arme
        screen.blit(lit, r)
        if 0.18 < t < 0.6:                                      # traînée de la lame
            trail = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            cx, cy = r.left + 40, r.top + 60
            pg.draw.arc(trail, (235, 240, 250, 60), (cx - 80, cy - 140, 520, 320), 1.2, 2.6, 7)
            screen.blit(trail, (0, 0))

    WELDER_IMG = 'resources/sprites/weapon/soudeur/soudeur.png'
    WELD_TIP = (334, 104)              # bout de la buse dans l'image (669 x 373)

    def welder(self):
        if self._welder is None:
            try:
                img = pg.image.load(self.WELDER_IMG).convert_alpha()
            except (pg.error, FileNotFoundError):
                img = pg.Surface((669, 373), pg.SRCALPHA)
            k = WIDTH * 0.92 / img.get_width()
            self._welder = (pg.transform.smoothscale(img, (int(img.get_width() * k), int(img.get_height() * k))), k)
        return self._welder

    def update_weld_sound(self, active):
        snd = getattr(self.game.sound, 'weld', None)
        if active and snd is not None:
            if self.weld_ch is None or not self.weld_ch.get_busy():
                try:
                    self.weld_ch = snd.play(-1, fade_ms=80)
                except Exception:
                    self.weld_ch = None
        elif self.weld_ch is not None:
            self.weld_ch.fadeout(150)
            self.weld_ch = None

    def draw_welder(self, screen, now):
        """Soudeuse tenue à deux mains : flamme bleue qui crépite, gerbes d'étincelles, lueur."""
        img, k = self.welder()
        if self.weld_since is None:
            self.weld_since = now
        rise = min(1.0, (now - self.weld_since) / 180)                 # la soudeuse monte dans le champ
        jx = random.uniform(-2, 2)
        jy = random.uniform(-2, 2)
        tipx_img, tipy_img = self.WELD_TIP
        left = HALF_WIDTH - tipx_img * k + 30 + jx
        top = HEIGHT - img.get_height() + 40 + (1 - rise) * 260 + jy
        lit = self.tinted(img)
        screen.blit(lit, (int(left), int(top)))
        tx, ty = left + tipx_img * k, top + tipy_img * k
        if rise < 1:
            return
        # flamme : cône bleu-blanc qui vacille vers l'avant
        fl = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        L = random.uniform(38, 58)
        for i, (col, w) in enumerate((((60, 120, 255, 70), 26), ((120, 180, 255, 130), 15), ((235, 245, 255, 230), 6))):
            pts = [(tx - w / 2, ty), (tx + w / 2, ty), (tx + random.uniform(-4, 4), ty - L * (1 - i * 0.22))]
            pg.draw.polygon(fl, col, pts)
        pg.draw.circle(fl, (255, 255, 255, 240), (int(tx), int(ty - 4)), 6)
        for r_, a_ in ((90, 26), (55, 40), (28, 70)):                  # halo
            pg.draw.circle(fl, (120, 170, 255, a_), (int(tx), int(ty - 10)), r_)
        screen.blit(fl, (0, 0))
        # gerbes d'étincelles (espace écran) : jaillissent puis retombent
        # éclair de l'arc : flash étoilé éblouissant, plus ou moins fort à chaque image
        flare = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        pw = random.uniform(0.6, 1.0)
        for r_, a_ in ((220, 18), (140, 30), (70, 60)):
            pg.draw.circle(flare, (170, 200, 255, int(a_ * pw)), (int(tx), int(ty - 18)), int(r_ * pw))
        for ang in (0, math.pi / 2, math.pi / 4, -math.pi / 4):          # rayons en étoile
            L = random.uniform(80, 170) * pw
            dx, dy = math.cos(ang) * L, math.sin(ang) * L
            pg.draw.line(flare, (220, 235, 255, 150), (tx - dx, ty - 18 - dy), (tx + dx, ty - 18 + dy), 2)
        screen.blit(flare, (0, 0))
        for _ in range(random.randint(10, 18)):                          # gerbes d'étincelles
            a = random.uniform(-math.pi * 1.05, math.pi * 0.05)
            v = random.uniform(3.0, 11.0)
            self.weld_sparks.append([tx, ty - 10, math.cos(a) * v, math.sin(a) * v, random.randint(300, 900), now,
                                     random.choice((1, 2, 2, 3))])
        if random.random() < 0.3:                                        # goutte de métal en fusion
            self.weld_sparks.append([tx, ty - 6, random.uniform(-1.5, 1.5), random.uniform(-1, 0.5), 1200, now, 5])
        keep = []
        for s in self.weld_sparks:
            age = now - s[5]
            if age > s[4]:
                continue
            f = age / 16.0
            x = s[0] + s[2] * f
            y = s[1] + s[3] * f + 0.09 * f * f
            if y > HEIGHT - 6 and s[3] > 0:                           # rebond en bas de l'écran
                s[1] -= (y - (HEIGHT - 6)) * 2
                s[3] = -s[3] * 0.35
            fade = 1 - age / s[4]
            w = s[6] if len(s) > 6 else 2
            if w >= 5:                                                  # goutte en fusion
                pg.draw.circle(screen, (255, int(120 + 80 * fade), 30), (int(x), int(y)), 3)
                pg.draw.circle(screen, (255, 230, 150), (int(x), int(y)), 1)
            else:
                c = (255, int(200 + 55 * fade), int(140 * fade))
                pg.draw.line(screen, c, (int(x), int(y)), (int(x - s[2] * 2.2), int(y - s[3] * 2.2)), w)
                if w >= 2:
                    pg.draw.circle(screen, (255, 255, 230), (int(x), int(y)), 1)
            keep.append(s)
        self.weld_sparks = keep[-320:]

    # --------------------------------------------------------------- organes de visée
    def sight_layer(self, name):
        """Image fixe de l'arme vue depuis l'oeil (calculée une fois par arme)."""
        cache = self.__dict__.setdefault('_sight_cache', {})
        img = cache.get(name)
        if img is not None:
            return img
        s = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        cx, cy = HALF_WIDTH, HALF_HEIGHT
        metal, edge, dark = (46, 48, 54), (110, 114, 124), (18, 18, 22)
        glove = (64, 48, 34)
        # gants (bas de l'écran)
        pg.draw.ellipse(s, glove, (cx - 330, HEIGHT - 120, 260, 220))
        pg.draw.ellipse(s, glove, (cx + 70, HEIGHT - 110, 260, 220))
        pg.draw.ellipse(s, (40, 30, 22), (cx - 330, HEIGHT - 120, 260, 220), 4)
        pg.draw.ellipse(s, (40, 30, 22), (cx + 70, HEIGHT - 110, 260, 220), 4)
        if name == 'pistolet':
            body = [(cx - 160, HEIGHT), (cx + 160, HEIGHT), (cx + 48, cy + 34), (cx - 48, cy + 34)]
            pg.draw.polygon(s, metal, body)                                     # culasse vue de dessus
            pg.draw.polygon(s, edge, body, 2)
            for i in range(9):                                                  # stries de préhension
                y = HEIGHT - 20 - i * 9
                k = (HEIGHT - y) / (HEIGHT - cy - 34)
                hw = 160 - (160 - 48) * k
                pg.draw.line(s, dark, (cx - hw + 10, y), (cx - hw + 34, y - 4), 3)
                pg.draw.line(s, dark, (cx + hw - 10, y), (cx + hw - 34, y - 4), 3)
            pg.draw.line(s, (150, 154, 162), (cx, HEIGHT), (cx, cy + 40), 1)      # arête centrale
            for side in (-1, 1):                                                # cran de mire (2 blocs + points blancs)
                r = pg.Rect(0, 0, 44, 30)
                r.midbottom = (cx + side * 34, cy + 44)
                pg.draw.rect(s, dark, r, border_radius=3)
                pg.draw.circle(s, (235, 235, 225), (cx + side * 30, cy + 26), 4)
            pg.draw.rect(s, dark, (cx - 6, cy - 2, 12, 34))                      # guidon
            pg.draw.circle(s, (240, 240, 230), (cx, cy + 4), 4)
        elif name == 'shotgun':
            tube = [(cx - 120, HEIGHT), (cx + 120, HEIGHT), (cx + 16, cy + 6), (cx - 16, cy + 6)]
            pg.draw.polygon(s, (36, 34, 34), tube)                              # canon
            pg.draw.polygon(s, edge, tube, 2)
            pg.draw.line(s, (150, 150, 156), (cx - 50, HEIGHT), (cx - 7, cy + 8), 2)   # reflet
            rib = [(cx - 26, HEIGHT), (cx + 26, HEIGHT), (cx + 4, cy + 4), (cx - 4, cy + 4)]
            pg.draw.polygon(s, (60, 60, 66), rib)                                # bande ventilée
            for i in range(1, 12):
                t = (i / 12) ** 1.6
                y = HEIGHT - (HEIGHT - cy - 4) * t
                hw = 26 - 22 * t
                pg.draw.line(s, dark, (cx - hw, y), (cx + hw, y), max(1, int(4 * (1 - t))))
            pg.draw.circle(s, (210, 170, 70), (cx, cy + 2), 5)                    # guidon en laiton
            pg.draw.circle(s, (255, 230, 150), (cx - 1, cy + 1), 2)
            pg.draw.rect(s, (90, 60, 40), (cx - 200, HEIGHT - 60, 400, 70), border_radius=20)   # pompe en bois
        else:                                                                   # plasma : viseur holographique
            win = pg.Rect(0, 0, 320, 210)
            win.center = (cx, cy - 4)
            body = [(cx - 220, HEIGHT), (cx + 220, HEIGHT), (cx + 120, win.bottom + 10), (cx - 120, win.bottom + 10)]
            pg.draw.polygon(s, metal, body)
            pg.draw.polygon(s, edge, body, 2)
            for i in range(4):                                                  # ailettes du corps
                y = win.bottom + 30 + i * 22
                pg.draw.line(s, dark, (cx - 150 - i * 15, y), (cx + 150 + i * 15, y), 4)
            frame = win.inflate(46, 46)
            pg.draw.rect(s, metal, frame, border_radius=22)                     # boîtier du viseur
            pg.draw.rect(s, edge, frame, 3, border_radius=22)
            pg.draw.rect(s, (0, 0, 0, 0), win, border_radius=14)
            hole = pg.Surface(win.size, pg.SRCALPHA)
            hole.fill((40, 120, 160, 38))                                       # verre teinté
            for i in range(3):
                pg.draw.line(hole, (200, 240, 255, 40), (30 + i * 26, 10), (90 + i * 26, win.height - 20), 6)
            pg.draw.rect(s, (0, 0, 0, 0), win, border_radius=14)
            s.fill((0, 0, 0, 0), win)
            s.blit(hole, win.topleft)
            pg.draw.rect(s, dark, win, 4, border_radius=14)
            pg.draw.rect(s, metal, (frame.x + 30, frame.y - 16, frame.width - 60, 20), border_radius=6)   # pare-soleil
            for x, y in ((frame.x + 12, frame.y + 12), (frame.right - 12, frame.y + 12),
                         (frame.x + 12, frame.bottom - 12), (frame.right - 12, frame.bottom - 12)):
                pg.draw.circle(s, (150, 156, 166), (x, y), 4)
            pg.draw.rect(s, dark, (frame.right - 10, frame.y + 60, 14, 50), border_radius=4)     # molette
        cache[name] = s
        return s

    def draw_sights(self, screen, now, ads):
        name = self.current_weapon
        layer = self.tinted(self.sight_layer(name))
        k = (ads - 0.55) / 0.45                                            # l'arme finit de monter
        breathe = math.sin(now * 0.0021) * 2.5                              # respiration
        sway = self.sway_x * 0.25
        ox = int(sway + math.sin(now * 0.0013) * 2)
        oy = int((1 - k) * 160 + breathe + self.kick * 34)
        flash = now - self.flash_time < 70
        if flash:                                                          # départ du coup : lueur au bout du canon
            col = (120, 170, 255) if name == 'plasma' else (255, 200, 110)
            g = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            for r, a in ((140, 40), (80, 80), (36, 160)):
                pg.draw.circle(g, (*col, a), (HALF_WIDTH + ox, HALF_HEIGHT - 6 + oy), r)
            screen.blit(g, (0, 0))
        screen.blit(layer, (ox, oy))
        if name == 'plasma':                                               # réticule holographique lumineux
            cx, cy = HALF_WIDTH + ox, HALF_HEIGHT - 4 + oy
            hc = (90, 220, 255) if self.heat < 55 else (255, 160, 60) if self.heat < 85 else (255, 60, 40)
            ret = pg.Surface((200, 200), pg.SRCALPHA)
            pg.draw.circle(ret, (*hc, 70), (100, 100), 40, 6)
            pg.draw.circle(ret, (*hc, 230), (100, 100), 38, 2)
            pg.draw.circle(ret, (*hc, 255), (100, 100), 3)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pg.draw.line(ret, (*hc, 230), (100 + dx * 46, 100 + dy * 46), (100 + dx * 60, 100 + dy * 60), 2)
            ang = -math.pi / 2
            ext = math.tau * self.heat / 100                               # arc de chaleur autour du réticule
            pg.draw.arc(ret, (*hc, 200), (40, 40, 120, 120), ang, ang + ext, 3)
            screen.blit(ret, (cx - 100, cy - 100))
            f = self.__dict__.get('_ads_font') or pg.font.SysFont('dejavusansmono,consolas,monospace', 15, bold=True)
            self._ads_font = f
            t = f.render(f"{self.game.player.ammo.get('plasma', 0):03d}", True, hc)
            screen.blit(t, (cx + 110, cy + 70))
            if self.overheated and (now // 150) % 2:
                w = f.render("SURCHAUFFE", True, (255, 70, 50))
                screen.blit(w, w.get_rect(center=(cx, cy + 82)))
            self.update_gun_smoke(screen, ox, oy + 150, now) if self.heat > 60 else None

    def draw_placing(self, screen, now):
        """La charge, tenue à deux mains, monte vers le coeur ; les pinces s'enclenchent, l'écran s'allume."""
        import procedural as pr
        k = self.place_progress
        stage = 0 if k < 0.34 else 1 if k < 0.67 else 2
        text = ('INIT', 'CABL.', 'ARMEE')[stage]
        if stage == 0 and (now // 250) % 2:
            text = '- - -'
        led = (now // 200) % 2 == 0 and stage >= 1
        hands = pr.bomb_image('bombe_mains')
        if hands is None:
            return
        cache = self.__dict__.setdefault('_place_cache', {})
        sc = WIDTH * 0.92 / hands.get_width()
        img = cache.get('base')
        if img is None:
            img = pg.transform.smoothscale(hands, (int(hands.get_width() * sc), int(hands.get_height() * sc)))
            cache['base'] = img
        rise = min(1.0, k * 2.5)                            # les mains montent la bombe vers le coeur
        push = max(0.0, (k - 0.4) / 0.6)                    # puis la plaquent contre lui
        x = HALF_WIDTH - img.get_width() // 2 + random.uniform(-1.2, 1.2)
        y = HEIGHT - img.get_height() + 30 + (1 - rise) * 260 - push * 30
        frame = self.tinted(img).copy()
        pr.bomb_overlay(frame, sc, (0, 0), text, led)
        screen.blit(frame, (int(x), int(y)))
        if stage == 1 and random.random() < 0.45:          # étincelles du branchement des câbles
            sx0 = x + 340 * sc
            sy0 = y + 200 * sc
            for _ in range(6):
                sx = sx0 + random.uniform(-25, 25)
                sy = sy0 + random.uniform(-15, 15)
                pg.draw.line(screen, (255, 230, 150), (sx, sy), (sx + random.uniform(-12, 12), sy - random.uniform(4, 16)), 2)

    def draw(self):
        now0 = pg.time.get_ticks()
        welding = now0 < self.welding_until
        self.update_weld_sound(welding)
        if welding:                                         # soudeuse à la place de l'arme
            self.draw_welder(self.game.screen, now0)
            return
        if now0 < self.placing_until:                       # pose d'une charge sur le coeur
            self.draw_placing(self.game.screen, now0)
            return
        ads = getattr(self.game.player, 'ads', 0.0)
        if ads > 0.55 and self.switch_state is None and getattr(self, 'model', None) is None:
            self.draw_sights(self.game.screen, now0, ads)
            return
        self._ads_dip = ads * 260                           # l'arme glisse vers le centre en montant
        self.weld_since = None
        if self.weld_sparks:
            self.weld_sparks = []
        tm = (now0 - self.melee_time) / self.MELEE_MS
        tt = (now0 - self.throw_time) / 380
        self._dip = 0
        if 0 <= tm < 1:                                     # coup de couteau : l'arme s'abaisse
            self._dip = math.sin(math.pi * tm) * 160
        elif 0 <= tt < 1:                                   # lancer de grenade : l'arme s'abaisse
            self._dip = math.sin(math.pi * tt) * 120
        ar = getattr(self.game, 'arena', None)
        if ar is not None and ar.knife_only():              # course aux armes : couteau seul
            self.draw_knife(self.game.screen, tm if 0 <= tm < 1 else 0.12)
            return
        self._draw_gun()
        if 0 <= tm < 1:
            self.draw_knife(self.game.screen, tm)           # la lame passe devant l'arme

    def draw_spray(self, screen, x, y, now):
        """Nuage de poudre blanche qui jaillit de la lance (espace écran) : épais, tourbillonnant."""
        nx, ny = x + self.nozzle[0], y + self.nozzle[1]
        if now < self.spraying_until:
            base = math.atan2(HALF_HEIGHT - 30 - ny, HALF_WIDTH - nx)     # vers l'avant (le centre de la vue)
            for _ in range(10):
                a = base + random.uniform(-0.28, 0.28)
                v = random.uniform(7, 15)
                self.spray_puffs.append([nx, ny, math.cos(a) * v, math.sin(a) * v, now, random.uniform(700, 1150),
                                         random.uniform(80, 140)])
        if not hasattr(self, '_puff_img'):
            from procedural import make_smoke_puff
            self._puff_img = []
            for i in range(3):                                  # volutes très blanches et denses
                pf = make_smoke_puff(128, i, (255, 255, 255))
                core = pg.Surface((128, 128), pg.SRCALPHA)
                for r_ in range(44, 0, -2):
                    pg.draw.circle(core, (255, 255, 255, int(90 * (1 - r_ / 44))), (64, 64), r_)
                pf.blit(core, (0, 0))
                self._puff_img.append(pf)
            self._puff_cache = {}
        keep = []
        for q in self.spray_puffs:
            age = now - q[4]
            if age > q[5]:
                continue
            k = age / q[5]
            f = age / 16
            px = q[0] + q[2] * f * (1 - 0.35 * k)
            py = q[1] + q[3] * f * (1 - 0.35 * k) - 12 * k
            size = int(q[6] * (1 + 5.5 * k))
            size -= size % 8
            alpha = int(255 * (1 - k) ** 0.9) // 20 * 20
            if size >= 8 and alpha > 0:
                key = (id(q) % 3, size, alpha)
                img = self._puff_cache.get(key)
                if img is None:
                    img = pg.transform.smoothscale(self._puff_img[key[0]], (size, size))
                    img.set_alpha(alpha)
                    if len(self._puff_cache) > 500:
                        self._puff_cache.clear()
                    self._puff_cache[key] = img
                screen.blit(img, (int(px - size / 2), int(py - size / 2)))
            keep.append(q)
        self.spray_puffs = keep[-260:]
        if now < self.spraying_until:                           # jet blanc dense à la sortie de la lance
            jet = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            tx, ty = HALF_WIDTH, HALF_HEIGHT - 30
            for wdt, a in ((60, 40), (34, 70), (14, 110)):
                pg.draw.line(jet, (255, 255, 255, a), (nx, ny), (nx + (tx - nx) * 0.6, ny + (ty - ny) * 0.6), wdt)
            screen.blit(jet, (0, 0))

    EXT_SCREEN = (330, 168, 52, 40)        # écran du manomètre sur l'extincteur (image 669 x 373)

    def draw_ext_screen(self, screen, x, y, now):
        """Écran de l'extincteur : charge, pression, état, et feux restants dans le niveau."""
        sc = self.images[0].get_width() / 669
        sx, sy, sw, sh = self.EXT_SCREEN
        r = pg.Rect(x + sx * sc, y + sy * sc, sw * sc, sh * sc)
        p = self.game.player
        ch = p.ammo.get('extincteur', 0)
        spraying = now < self.spraying_until
        col = (90, 255, 140) if ch > 50 else (255, 210, 60) if ch > 20 else (255, 70, 50)
        surf = pg.Surface(r.size, pg.SRCALPHA)
        surf.fill((8, 22, 14, 235))
        f = self.__dict__.get('_ext_font')
        if f is None or f[0] != r.height:
            f = (r.height, pg.font.SysFont('dejavusansmono,consolas,monospace', max(10, int(r.height / 2.6)), bold=True))
            self._ext_font = f
        font = f[1]
        state = "JET" if spraying else ("VIDE" if ch <= 0 else ("RECH" if ch < 99 else "PRET"))
        t1 = font.render(f"{int(ch)}%", True, col)
        surf.blit(t1, (3, 0))
        st = font.render(state, True, (255, 255, 255) if spraying and (now // 120) % 2 else col)
        surf.blit(st, (r.width - st.get_width() - 2, 0))
        bar = pg.Rect(3, t1.get_height(), r.width - 6, max(3, r.height // 7))      # jauge de pression
        pg.draw.rect(surf, (30, 60, 40), bar)
        pg.draw.rect(surf, col, (bar.x, bar.y, int(bar.width * ch / 100), bar.height))
        nf = len(self.game.map.fire_cells)
        t3 = font.render(f"FEU:{nf}" if nf else "OK", True, (255, 150, 60) if nf else (120, 220, 140))
        surf.blit(t3, (3, r.height - t3.get_height()))
        for yy in range(0, r.height, 2):
            pg.draw.line(surf, (0, 0, 0, 50), (0, yy), (r.width, yy))
        screen.blit(surf, r.topleft)

    def _draw_gun(self):
        if getattr(self, 'model', None) is not None:
            self.draw_model()
            return
        x, y = self.base_weapon_pos
        y += self._dip + getattr(self, '_ads_dip', 0.0)
        if self.weapon_inventory[self.current_weapon].get('single') and self.switch_state is None:
            now = pg.time.get_ticks()
            if now < self.spraying_until:
                x += random.uniform(-2, 2)                 # le jet fait vibrer l'extincteur
                y += random.uniform(-2, 2)
            x += self.bob_x + self.sway_x
            y += self.bob_y
            self.game.screen.blit(self.tinted(self.images[0]), (int(x), int(y)))
            self.draw_ext_screen(self.game.screen, int(x), int(y), now)
            self.draw_spray(self.game.screen, x, y, now)
            return
        if self.switch_state == 'lower':
            y += self.size[1] * min(1, self.switch_t) * 0.8
        elif self.switch_state == 'raise':
            y += self.size[1] * (1 - min(1, self.switch_t)) * 0.8
        shake = self.game.raycasting.shake_offset
        x += self.bob_x + self.sway_x + shake[0] * 0.5
        y += self.bob_y + self.kick * 22 + shake[1] * 0.5
        screen = self.game.screen
        now = pg.time.get_ticks()
        if self.current_weapon == 'plasma' and self.switch_state is None:
            sets = self.plasma_sets(*self.size)
            imgs = sets[0] if self.heat < 55 else sets[1] if self.heat < 85 else sets[2]
            # traçant de plasma jusqu'au viseur
            if now - self.tracer_time < 90:
                mx, my = x + self.muzzle[0], y + self.muzzle[1]
                k = 1 - (now - self.tracer_time) / 90
                glow = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
                pg.draw.line(glow, (120, 160, 255, int(110 * k)), (mx, my), (HALF_WIDTH, HALF_HEIGHT), 12)
                pg.draw.line(glow, (200, 230, 255, int(200 * k)), (mx, my), (HALF_WIDTH, HALF_HEIGHT), 4)
                screen.blit(glow, (0, 0))
                pg.draw.circle(screen, (220, 240, 255), (HALF_WIDTH, HALF_HEIGHT), int(3 + 5 * k))
            if self.heat > 70:                                   # chaleur : l'arme tremble (dilatation)
                x += random.uniform(-1, 1) * (self.heat - 70) / 15
            screen.blit(self.tinted(imgs[self.frame]), (x, y))
            if self.overheated and (now // 120) % 2 == 0:       # bobines qui clignotent en rouge
                screen.blit(imgs[0], (x, y), special_flags=pg.BLEND_RGB_ADD)
            self.draw_plasma_screen(screen, x, y, now)
            self.update_gun_smoke(screen, x, y, now)
            return
        if now - self.flash_time < 70:
            screen.blit(self.flash_glow, (x + self.size[0] // 2 - 90, y - 60), special_flags=pg.BLEND_ADD)
        screen.blit(self.tinted(self.images[self.frame]), (x, y))
