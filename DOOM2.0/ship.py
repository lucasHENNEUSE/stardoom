"""CHAPITRE 3 : pilotage du vaisseau.

On décolle de la planète rouge : des démons volants foncent sur le vaisseau et crachent du feu.
La souris vise (canons laser, clic gauche maintenu), ZQSD / flèches déplacent le vaisseau pour esquiver.
Phases : DECOLLAGE (cinématique) -> ATMOSPHERE (combat) -> ESPACE (derniers poursuivants) -> SAUT hyperespace -> ARRIVEE.
"""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES
from sprite_object import load_folder
import ship_fx as fx

FOCAL = 520                 # projection perspective
TAKEOFF_TIME = 8600         # cinématique de décollage (ms) : on ne peut pas encore tirer
ATMO_TIME = 75000           # durée du combat dans l'atmosphère (ms)
ATMO_KILLS = 28             # ... ou nombre de démons abattus pour percer la couche nuageuse
SPACE_TIME = 22000
JUMP_TIME = 6000            # saut : charge 1,4 s, tunnel, sortie
ARRIVAL_TIME = 5000


class Flyer:
    """Démon volant : arrive du fond, tourne autour de sa cible, crache des boules de feu."""

    def __init__(self, mode, z=None, boss=False):
        self.x = random.uniform(-2.2, 2.2)
        self.y = random.uniform(-1.3, 1.1)
        self.z = z if z is not None else random.uniform(26, 34)
        self.speed = random.uniform(0.0045, 0.0075) * (0.6 if boss else 1.0)
        self.hp = (260 if boss else 60) * mode.diff_hp
        self.max_hp = self.hp
        self.boss = boss
        self.phase = random.uniform(0, math.tau)
        self.weave = random.uniform(0.6, 1.4)
        self.next_shot = pg.time.get_ticks() + random.randint(1500, 3500)
        self.hit_time = -1000
        self.frame = random.randint(0, 10)
        self.rect = None
        self.alive = True
        self.dying = 0
        self.hold = 7.5 if boss else random.uniform(4.2, 6.5)   # distance où il se met à tourner autour
        mode.next_id = getattr(mode, 'next_id', 0) + 1
        self.id = mode.next_id                                 # (coop : identifiant partagé)

    def update(self, mode, dt):
        now = pg.time.get_ticks()
        if self.dying:
            self.dying += dt
            self.z -= dt * 0.002
            self.y += dt * 0.0012
            return self.dying < 700
        if self.z > self.hold:
            self.z -= self.speed * dt
        self.phase += dt * 0.0016 * self.weave
        # ils gardent le vaisseau en ligne de mire tout en zigzaguant
        self.x += (mode.sx + math.sin(self.phase) * 1.4 - self.x) * dt * 0.0006
        self.y += (mode.sy + math.cos(self.phase * 0.7) * 0.6 - self.y) * dt * 0.0006
        if now > self.next_shot and self.z < 22:
            self.next_shot = now + int(random.randint(900, 2200) / (2 if self.boss else 1) * mode.diff_rate)
            mode.enemy_fire(self)
        return True


class Shot:
    """Boule de feu ennemie : vole vers l'endroit où était le vaisseau au moment du tir."""

    def __init__(self, src, tx, ty):
        self.x, self.y, self.z = src.x, src.y, src.z
        t = max(0.5, self.z)
        self.vx = (tx - self.x) / t
        self.vy = (ty - self.y) / t
        self.speed = 0.011
        self.boss = src.boss

    def update(self, dt):
        dz = self.speed * dt
        self.z -= dz
        self.x += self.vx * dz
        self.y += self.vy * dz


class ShipMode:
    def __init__(self, game):
        self.game = game
        self.font_big = pg.font.SysFont('Arial', 46, bold=True)
        self.font = pg.font.SysFont('Arial', 24, bold=True)
        self.font_small = pg.font.SysFont('Arial', 17, bold=True)
        raw = list(load_folder('resources/sprites/npc/caco_demon/walk')) or \
            [pg.image.load('resources/sprites/npc/caco_demon/0.png').convert_alpha()]
        self.frames = raw
        self.death_frames = list(load_folder('resources/sprites/npc/caco_demon/death'))
        self.boss_frames = []
        for img in raw:                         # grand démon cuirassé : version teintée
            b = img.copy()
            b.fill((150, 255, 140, 255), special_flags=pg.BLEND_RGBA_MULT)
            self.boss_frames.append(b)
        self._scaled = {}
        self.stars = [(random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0.05, 1)) for _ in range(220)]
        self.clouds = [self._new_cloud(initial=True) for _ in range(18)]
        # nuages volumineux, mer de nuages, boules de feu, lueurs, décor du spatioport
        self.cloud_imgs = fx.make_cloud_set(8)
        self.cloud_sea = fx.make_cloud_sea(self.cloud_imgs)
        self.fire_frames = fx.make_fireball_frames()
        self.glow_orange = fx.make_glow_rgb(96, (255, 130, 40))
        self.glow_sun = fx.make_glow_rgb(128, (255, 200, 150), 0.85)
        self.glow_white = fx.make_glow_rgb(96, (255, 240, 220))
        self._glow_cache = {}
        self.spaceport = fx.make_spaceport()
        self.hyper = fx.Hyperspace()
        self.rng = random.Random(1)
        self.cockpit = self._load_cockpit()
        self.planet = pg.image.load('resources/sprites/planetes/planete_eau.png').convert_alpha()
        self.planet = self.planet.subsurface(self.planet.get_bounding_rect()).copy()
        self.ship_back = pg.image.load('resources/sprites/vaisseau/arriere.png').convert_alpha()
        self.phaser_ch = None
        self.firing = False
        diff = game.difficulty
        self.diff_hp = {'FACILE': 0.75, 'MEDIUM': 1.0, 'DIFFICILE': 1.25}.get(diff, 1.0)
        self.diff_dmg = {'FACILE': 0.6, 'MEDIUM': 1.0, 'DIFFICILE': 1.4}.get(diff, 1.0)
        self.diff_rate = {'FACILE': 1.3, 'MEDIUM': 1.0, 'DIFFICILE': 0.8}.get(diff, 1.0)
        self.paused = False
        self.engine_ch = None
        self.reset()

    # ------------------------------------------------------------------ état
    def reset(self):
        self.phase = 'takeoff'
        self.parts = []                   # particules 3D : fumée, braises, débris
        self.sparts = []                  # particules écran : étincelles, éclats de verre, fumée du cockpit
        self.cracks = pg.Surface(RES, pg.SRCALPHA)
        self.crack_count = 0
        self.impact = None                # (x, y, instant) du dernier impact sur la verrière
        self.countdown_done = set()
        self.whiteout = 0.0
        self.phase_time = 0
        self.hull = 100.0
        self.shield_flash = 0
        self.kills = 0
        self.sx = self.sy = 0.0           # position du vaisseau (esquive)
        self.vx = self.vy = 0.0
        self.cx, self.cy = float(HALF_WIDTH), float(HALF_HEIGHT - 40)   # viseur
        self.flyers = []
        self.shots = []
        self.beams = []
        self.explosions = []
        self.next_spawn = 0
        self.next_fire = 0
        self.next_fire_r = 0
        self.boss_spawned = False
        self.dead = False
        self.dead_time = 0
        self.message = ("SEQUENCE DE DECOLLAGE ENGAGEE", pg.time.get_ticks())
        self.shake = 0.0

    def start(self, takeoff=True):
        g = self.game
        self.stop()                     # (redécollage après destruction : pas de son en double)
        self.reset()
        self.prepare_takeoff_world()
        if not takeoff:                 # après une destruction : retour direct au combat
            self.phase, self.phase_time = 'atmo', 0
            self.message_set("ABATS LES DEMONS VOLANTS !")
        g.set_mouse_capture(True)
        g.sound.stop_ambience()
        g.sound.play_level_music('ship')
        self.start_engine()

    def start_engine(self):
        s = self.game.sound
        if getattr(s, 'engine', None) is not None:
            try:
                self.engine_ch = s.engine.play(-1)
            except Exception:
                self.engine_ch = None

    def update_phaser(self, held):
        """Le rayon phaser sonne en continu tant qu'on tire, puis s'éteint en décroissant."""
        snd = self.game.sound
        if held and self.firing:
            if self.phaser_ch is None or not self.phaser_ch.get_busy():
                try:
                    self.phaser_ch = snd.phaser.play(-1, fade_ms=40)
                except Exception:
                    self.phaser_ch = None
        elif self.phaser_ch is not None:
            self.stop_phaser()

    def stop_phaser(self):
        if self.phaser_ch is not None:
            self.phaser_ch.fadeout(90)
            self.phaser_ch = None
            self.game.sound.phaser_tail.play()
        self.firing = False

    def stop(self):
        self.stop_phaser()
        if self.engine_ch:
            self.engine_ch.stop()
            self.engine_ch = None

    # ------------------------------------------------------------------ outils
    def project(self, x, y, z):
        z = max(0.3, z)
        k = FOCAL / z
        return HALF_WIDTH + (x - self.sx * 0.7) * k, HALF_HEIGHT + (y - self.sy * 0.7) * k, k

    def scaled(self, img, size, key):
        size = max(4, min(900, int(size)))
        k = (key, size // 3)
        out = self._scaled.get(k)
        if out is None:
            w = size
            h = int(size * img.get_height() / img.get_width())
            smooth = isinstance(key, str) and key.startswith(('g', 'e', 'i', 'l', 's'))
            out = (pg.transform.smoothscale if smooth else pg.transform.scale)(img, (w, h))
            if len(self._scaled) > 600:
                self._scaled.clear()
            self._scaled[k] = out
        return out

    def _new_cloud(self, initial=False):
        return [random.uniform(-4, 4), random.uniform(-1.8, 2.6), random.uniform(2, 34) if initial else 34,
                random.uniform(2.0, 5.0), random.randint(0, 7)]

    def _load_cockpit(self):
        """Cockpit dessiné (vitres transparentes) : mis à l'échelle de l'écran, les mains en bas."""
        try:
            img = pg.image.load('resources/sprites/cockpit/cockpit.png').convert_alpha()
        except (pg.error, FileNotFoundError):
            return self._make_cockpit()
        h = int(img.get_height() * WIDTH / img.get_width())
        self.cockpit_y = 18
        self.dash_y = int(185 * WIDTH / img.get_width()) + self.cockpit_y   # haut du tableau de bord
        return pg.transform.smoothscale(img, (WIDTH, h))

    def _make_cockpit(self):
        """Tableau de bord et montants du cockpit."""
        s = pg.Surface(RES, pg.SRCALPHA)
        dark, edge = (18, 22, 28, 255), (70, 90, 110, 255)
        dash = [(0, HEIGHT), (0, HEIGHT - 70), (150, HEIGHT - 110), (WIDTH - 150, HEIGHT - 110),
                (WIDTH, HEIGHT - 70), (WIDTH, HEIGHT)]
        pg.draw.polygon(s, dark, dash)
        pg.draw.lines(s, edge, False, dash[1:5], 3)
        pg.draw.polygon(s, dark, [(0, 0), (90, 0), (30, HEIGHT - 80), (0, HEIGHT - 70)])
        pg.draw.polygon(s, dark, [(WIDTH, 0), (WIDTH - 90, 0), (WIDTH - 30, HEIGHT - 80), (WIDTH, HEIGHT - 70)])
        pg.draw.line(s, edge, (90, 0), (30, HEIGHT - 80), 3)
        pg.draw.line(s, edge, (WIDTH - 90, 0), (WIDTH - 30, HEIGHT - 80), 3)
        pg.draw.rect(s, dark, (0, 0, WIDTH, 18))
        for i, x in enumerate(range(200, WIDTH - 200, 60)):
            col = (60, 200, 255, 255) if i % 3 else (255, 180, 60, 255)
            pg.draw.circle(s, col, (x, HEIGHT - 92), 4)
        return s

    def message_set(self, text):
        self.message = (text, pg.time.get_ticks())

    # ------------------------------------------------------------------ combat
    def enemy_fire(self, f):
        self.shots.append(Shot(f, self.sx + random.uniform(-0.25, 0.25), self.sy + random.uniform(-0.2, 0.2)))
        if f.boss:
            for dx in (-0.6, 0.6):
                self.shots.append(Shot(f, self.sx + dx, self.sy))
        snd = self.game.sound
        snd.feu.play()

    def fire(self):
        self.fire_at(self.cx, self.cy, 'me')

    def fire_at(self, cx, cy, who='me'):
        """Tir des deux canons vers (cx, cy). who = 'me' (ce joueur) ou 'mate' (le coéquipier, en coop)."""
        now = pg.time.get_ticks()
        if who == 'me':
            if now < self.next_fire:
                return
            self.next_fire = now + 110
            self.firing = True
            self.shake = min(4, self.shake + 1.2)
        else:
            if now < self.next_fire_r:
                return
            self.next_fire_r = now + 110
        for side in (-1, 1):
            self.beams.append((side, cx, cy, now, who))
        # tir instantané : le démon le plus proche sous le viseur est touché
        best = None
        for f in self.flyers:
            if f.alive and not f.dying and f.rect and f.rect.inflate(16, 16).collidepoint(cx, cy):
                if best is None or f.z < best.z:
                    best = f
        if best:
            best.hp -= 24
            best.hit_time = now
            if best.hp <= 0:
                best.dying = 1
                self.kills += 1
                self.boom(best.x, best.y, best.z, 1.6 if best.boss else 1.0)
                self.game.sound.space_boom.play()
                if best.boss:
                    self.message_set("CUIRASSE ABATTU !")
            else:
                self.game.sound.npc_pain.play()

    def damage(self, amount):
        self.hull -= amount * self.diff_dmg
        self.shield_flash = 1.0
        self.shake = 10
        self.game.sound.player_pain.play()
        if self.hull <= 0 and not self.dead:
            self.hull = 0
            self.dead = True
            self.dead_time = pg.time.get_ticks()
            self.explosions.append([self.sx, self.sy, 2.0, 0, 3.0])
            self.game.sound.space_boom.play()
            self.stop_phaser()

    # ------------------------------------------------------------------ effets
    def boom(self, x, y, z, size):
        """Explosion d'un démon : boule de feu qui gonfle, débris projetés, fumée."""
        self.explosions.append([x, y, z, 0, size])
        for _ in range(int(14 * size)):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.0008, 0.0026) * size
            self.parts.append([x, y, z, math.cos(a) * v, math.sin(a) * v - 0.0006, random.uniform(-0.001, 0.001),
                               0, random.uniform(700, 1300), random.uniform(0.03, 0.07), 'debris'])
        for _ in range(int(8 * size)):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.0002, 0.0007)
            self.parts.append([x, y, z, math.cos(a) * v, math.sin(a) * v, 0, 0, random.uniform(900, 1600),
                               random.uniform(0.18, 0.3) * size, 'smoke'])

    def hit_windshield(self, x, y, big=False):
        """Une boule de feu explose contre la verrière : flash, éclats de verre, étincelles, fissure."""
        dash = getattr(self, 'dash_y', HEIGHT - 120)
        x = max(110, min(WIDTH - 110, x))
        y = max(40, min(dash - 30, y))
        now = pg.time.get_ticks()
        self.impact = (x, y, now, big)
        for _ in range(60 if big else 40):
            a = random.uniform(0, math.tau)
            v = random.uniform(2, 12)
            self.sparts.append([x, y, math.cos(a) * v, math.sin(a) * v, 0, random.uniform(300, 800), 'spark',
                                random.choice([(255, 230, 140), (255, 160, 60), (255, 255, 220)]), random.choice((1, 2, 3))])
        for _ in range(14 if big else 8):
            a = random.uniform(0, math.tau)
            v = random.uniform(1.5, 6)
            self.sparts.append([x, y, math.cos(a) * v, math.sin(a) * v, 0, random.uniform(500, 1000), 'shard',
                                (200, 225, 240), random.randint(3, 7)])
        if self.crack_count < 9:                                      # la verrière se fissure
            self.crack_count += 1
            for a, b in fx.crack_lines(x, y, self.rng, 1.3 if big else 1.0):
                pg.draw.line(self.cracks, (0, 0, 0, 90), a, b, 3)
                pg.draw.line(self.cracks, (225, 240, 255, 170), a, b, 1)
        snd = self.game.sound
        snd.space_boom.play()
        if getattr(snd, 'clinks', None):
            random.choice(snd.clinks).play()
        self.shake = 14 if big else 10

    def update_particles(self, dt):
        keep = []
        for q in self.parts:
            q[6] += dt
            if q[6] > q[7]:
                continue
            q[0] += q[3] * dt
            q[1] += q[4] * dt
            q[2] += q[5] * dt - (0.004 * dt if self.phase in ('atmo', 'takeoff') else 0)   # le vent nous dépasse
            if q[9] == 'debris':
                q[4] += 0.0000025 * dt                                # les débris retombent
            if q[2] > 0.4:
                keep.append(q)
        self.parts = keep[-500:]
        keep = []
        for q in self.sparts:
            q[4] += dt
            if q[4] > q[5]:
                continue
            q[0] += q[2] * dt / 16
            q[1] += q[3] * dt / 16
            if q[6] in ('spark', 'shard'):
                q[3] += 0.25 * dt / 16                                # gravité
            elif q[6] == 'smoke':
                q[2] *= 0.98
            keep.append(q)
        self.sparts = keep[-400:]
        # cockpit endommagé : fumée et étincelles du tableau de bord
        dash = getattr(self, 'dash_y', HEIGHT - 120)
        if self.hull < 50 and random.random() < (60 - self.hull) / 300:
            self.sparts.append([random.uniform(150, WIDTH - 150), dash + random.uniform(10, 60), random.uniform(-0.4, 0.4),
                                random.uniform(-1.5, -0.6), 0, random.uniform(1200, 2200), 'smoke', (60, 60, 64),
                                random.randint(10, 22)])
        if self.hull < 35 and random.random() < 0.04:
            x = random.choice((random.uniform(140, 300), random.uniform(WIDTH - 300, WIDTH - 140)))
            for _ in range(14):
                a = random.uniform(-math.pi, 0)
                v = random.uniform(1, 6)
                self.sparts.append([x, dash + 20, math.cos(a) * v, math.sin(a) * v, 0, random.uniform(200, 500),
                                    'spark', (255, 220, 120), 2])

    # ------------------------------------------------------------------ décollage dans le vrai niveau
    SHIP_COCKPIT = (53.2, 18.4)        # cockpit sur l'aire d'atterrissage (niveau 10)
    SHIP_HEADING = math.pi              # vue vers l'ouest : l'aire, la barrière, le canyon, les cratères

    def prepare_takeoff_world(self):
        """Le décollage se voit depuis le cockpit, dans le décor réel de la surface (niveau 10) :
        mêmes falaises, même ciel, même brume, mêmes monstres."""
        g = self.game
        try:
            if getattr(g, 'map', None) is None or g.map.level != 10:
                g.load_level(10, self.SHIP_COCKPIT, self.SHIP_HEADING)
            self.world_ok = True
        except Exception as e:
            print(f"Décor de décollage indisponible : {e}")
            self.world_ok = False

    def render_world(self, lift, t):
        """Rend la vue 3D du niveau depuis le cockpit qui s'élève (caméra du moteur de jeu)."""
        g = self.game
        p = g.player
        saved = (p.x, p.y, p.angle, p.pitch, p.z, p.moving, p.flashlight, p.recoil)
        p.x, p.y = self.SHIP_COCKPIT
        p.angle = self.SHIP_HEADING + math.sin(t * 0.0013) * 0.01 * min(1.0, t / 1000)
        p.z = 0.25 + lift * 7.0                      # le vaisseau monte au-dessus des falaises
        p.pitch = -min(70.0, lift * 120.0)           # on voit le sol s'éloigner sous le nez
        p.moving, p.flashlight, p.recoil = False, False, 0.0
        rc = g.raycasting
        shake = rc.shake_offset
        rc.shake_offset = (0.0, 0.0)
        rc.update()
        oh = g.object_handler
        for spr in oh.sprite_list:
            if spr is not getattr(oh, 'ship', None):   # (on est dans le vaisseau : il n'est pas visible)
                spr.get_sprite()
        for n in oh.npc_list:
            n.get_sprite()
        r = g.object_renderer
        r.draw_background()
        r.render_game_objects()
        r.draw_world_particles()
        r.draw_particles()
        r.apply_brightness()
        r.apply_grade()
        rc.shake_offset = shake
        (p.x, p.y, p.angle, p.pitch, p.z, p.moving, p.flashlight, p.recoil) = saved

    def update_takeoff(self, dt):
        """Décompte, allumage des réacteurs, arrachement du sol, traversée de la couche nuageuse."""
        t = self.phase_time
        snd = self.game.sound
        for when, key in ((900, '3'), (1700, '2'), (2500, '1')):
            if t >= when and key not in self.countdown_done:
                self.countdown_done.add(key)
                if getattr(snd, 'beep', None):
                    snd.beep.play()
                self.message_set(f"DECOLLAGE DANS  {key}")
        if t >= 3200 and 'ignition' not in self.countdown_done:
            self.countdown_done.add('ignition')
            snd.boom.play()
            if getattr(snd, 'warp', None):
                snd.warp.play()
            self.message_set("ALLUMAGE DES REACTEURS")
            for _ in range(90):                                      # nuage de poussière soulevé
                side = random.choice((-1, 1))
                self.sparts.append([HALF_WIDTH + side * random.uniform(100, 500), HEIGHT - random.uniform(0, 60),
                                    side * random.uniform(1, 6), random.uniform(-3, -0.5), 0, random.uniform(900, 1800),
                                    'smoke', random.choice([(150, 90, 70), (120, 70, 55), (170, 110, 85)]),
                                    random.randint(16, 40)])
        if 900 < t < 3200:
            self.shake = max(self.shake, (t - 900) / 2300 * 3)        # vibrations qui montent
        elif 3200 <= t < 6800:
            self.shake = max(self.shake, 9 - (t - 3200) / 3600 * 5)
        elif t >= 6800:
            self.shake = max(self.shake, 2 + 6 * self.whiteout)
        if self.engine_ch:
            self.engine_ch.set_volume(min(1.0, 0.3 + t / 3500))
        # traversée des nuages : voile blanc-rose qui monte puis se déchire
        self.whiteout = max(0.0, 1 - abs(t - 7600) / 900) if t > 6700 else 0.0

    # ------------------------------------------------------------------ événements
    def handle_event(self, event):
        g = self.game
        if self.coop() and event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            return                                  # coop : pas de pause (le coéquipier joue aussi)
        if self.mirror() and self.dead:
            return                                  # coop : c'est l'hôte qui relance le vaisseau
        if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            self.paused = not self.paused
            g.set_mouse_capture(not self.paused)
            if self.paused:
                self.stop_phaser()
            return
        if self.paused:
            if event.type == pg.KEYDOWN and event.key == pg.K_q:
                self.stop()
                g.ship = None
                g.back_to_menu()
            return
        if self.dead:
            if pg.time.get_ticks() - self.dead_time > 1800 and (
                    (event.type == pg.KEYDOWN and event.key in (pg.K_RETURN, pg.K_SPACE)) or
                    (event.type == pg.MOUSEBUTTONDOWN and event.button == 1)):
                self.start(takeoff=False)
            return
        if event.type == pg.MOUSEMOTION:
            sens = g.options['sensitivity'] * 1.2
            self.cx = max(40, min(WIDTH - 40, self.cx + event.rel[0] * sens))
            self.cy = max(30, min(getattr(self, 'dash_y', HEIGHT - 130) - 12,
                                  self.cy + event.rel[1] * sens * (-1 if g.invert_y else 1)))

    # ------------------------------------------------------------------ boucle
    # ------------------------------------------------------------------ coopératif
    def coop(self):
        net = getattr(self.game, 'net', None)
        return net is not None and net.connected

    def mirror(self):
        """Client en coop : il voit la même scène que l'hôte (qui pilote) et tire avec son propre viseur."""
        net = getattr(self.game, 'net', None)
        return net is not None and net.connected and net.role == 'client'

    def net_send(self):
        net = self.game.net
        now = pg.time.get_ticks()
        if now - net.t_ship < 50:
            return
        net.t_ship = now
        held = bool(pg.mouse.get_pressed()[0] or pg.key.get_pressed()[pg.K_SPACE])
        if net.role == 'client':
            net.link.send({'t': 'shipc', 'cx': round(self.cx), 'cy': round(self.cy),
                           'fire': held and self.phase in ('atmo', 'space') and not self.dead})
            return
        r = lambda v: round(v, 3)
        net.link.send({
            't': 'ships', 'ph': self.phase, 'pt': int(self.phase_time), 'sx': r(self.sx), 'sy': r(self.sy),
            'vx': round(self.vx, 5), 'vy': round(self.vy, 5), 'hull': round(self.hull, 1), 'kills': self.kills,
            'dead': self.dead, 'cx': round(self.cx), 'cy': round(self.cy), 'msg': list(self.message),
            'f': [[f.id, r(f.x), r(f.y), r(f.z), round(f.hp), round(f.max_hp), int(f.boss), int(f.dying), f.frame]
                  for f in self.flyers],
            's': [[r(sh.x), r(sh.y), r(sh.z), int(sh.boss)] for sh in self.shots],
            'e': [[r(e[0]), r(e[1]), r(e[2]), int(e[3]), e[4]] for e in self.explosions],
            'b': [[b[0], round(b[1]), round(b[2]), b[4]] for b in self.beams],
        })

    def apply_host_state(self, dt):
        net = self.game.net
        st = net.ship_remote
        if not st:
            return
        if st['ph'] != self.phase:
            if st['ph'] == 'takeoff' or (self.phase == 'takeoff' and st['ph'] != 'takeoff'):
                pass
            self.phase = st['ph']
        self.phase_time = st['pt']
        self.sx, self.sy, self.vx, self.vy = st['sx'], st['sy'], st['vx'], st['vy']
        if st['hull'] < self.hull - 0.5 and not st['dead']:          # le vaisseau encaisse un coup
            self.shield_flash = 1.0
            self.shake = 10
            self.game.sound.player_pain.play()
            self.hit_windshield(HALF_WIDTH + random.randint(-200, 200), HALF_HEIGHT - random.randint(0, 80),
                                big=st['hull'] < self.hull - 12)
        if st['dead'] and not self.dead:
            self.dead_time = pg.time.get_ticks()
            self.game.sound.space_boom.play()
        if not st['dead'] and self.dead:                  # l'hôte a relancé le vaisseau
            self.cracks.fill((0, 0, 0, 0))
            self.crack_count = 0
        self.hull, self.kills, self.dead = st['hull'], st['kills'], st['dead']
        self.mate_cross = (st['cx'], st['cy'])
        if tuple(st['msg']) != getattr(self, '_last_msg', None):
            self._last_msg = tuple(st['msg'])
            self.message_set(st['msg'][0])
        old = {f.id: f for f in self.flyers}
        flyers = []
        for fid, x, y, z, hp, mhp, boss, dying, frame in st['f']:
            f = old.get(fid)
            if f is None:
                f = Flyer(self, z=z, boss=bool(boss))
                f.id = fid
            elif hp < f.hp:
                f.hit_time = pg.time.get_ticks()
            if dying and not f.dying:
                self.boom(x, y, z, 1.6 if boss else 1.0)
                self.game.sound.space_boom.play()
            f.x, f.y, f.z, f.hp, f.max_hp, f.dying, f.frame = x, y, z, hp, mhp, dying, frame
            flyers.append(f)
        self.flyers = flyers
        shots = []
        for x, y, z, boss in st['s']:
            sh = Shot.__new__(Shot)
            sh.x, sh.y, sh.z, sh.boss = x, y, z, bool(boss)
            sh.vx = sh.vy = 0.0
            sh.speed = 0.0
            shots.append(sh)
        self.shots = shots
        now = pg.time.get_ticks()
        local_e = [e for e in self.explosions if e[3] < 900]
        self.explosions = [[x, y, z, age, size] for x, y, z, age, size in st['e']] or local_e
        self.beams = [(side, tx, ty, now, 'me' if who == 'mate' else 'mate') for side, tx, ty, who in st['b']]
        net.ship_remote = None

    def update(self, dt):
        if self.paused:
            return
        if self.coop():
            self.net_send()
        if self.mirror():                           # client : la scène vient de l'hôte
            now = pg.time.get_ticks()
            self.shake = max(0.0, self.shake - dt * 0.02)
            self.shield_flash = max(0.0, self.shield_flash - dt * 0.003)
            self.apply_host_state(dt)
            if self.phase == 'takeoff':
                self.update_takeoff(dt)
            self.update_particles(dt)
            for e in self.explosions:
                e[3] += dt
            held = (pg.mouse.get_pressed()[0] or pg.key.get_pressed()[pg.K_SPACE]) and self.phase in ('atmo', 'space')
            if held and not self.dead and now >= self.next_fire:      # retour immédiat : son et secousse
                self.next_fire = now + 110
                self.firing = True
                self.shake = min(4, self.shake + 1.2)
            self.update_phaser(held and not self.dead)
            cloud_speed = {'atmo': 0.012, 'takeoff': 0.03 if self.phase_time > 4600 else 0.0}.get(self.phase, 0.0)
            for c in self.clouds:
                c[2] -= dt * cloud_speed
            self.clouds = [c if c[2] > 0.5 else self._new_cloud() for c in self.clouds]
            return
        now = pg.time.get_ticks()
        rm = self.game.net.ship_remote if self.coop() else None     # hôte : tir du coéquipier
        if rm is not None:
            self.mate_cross = (rm['cx'], rm['cy'])
            if rm.get('fire') and self.phase in ('atmo', 'space') and not self.dead:
                self.fire_at(rm['cx'], rm['cy'], 'mate')
        self.phase_time += dt
        self.shake = max(0.0, self.shake - dt * 0.02)
        self.shield_flash = max(0.0, self.shield_flash - dt * 0.003)

        # déplacement du vaisseau (esquive)
        keys = pg.key.get_pressed()
        ax = (keys[pg.K_d] or keys[pg.K_RIGHT]) - (keys[pg.K_q] or keys[pg.K_a] or keys[pg.K_LEFT])
        ay = (keys[pg.K_s] or keys[pg.K_DOWN]) - (keys[pg.K_z] or keys[pg.K_w] or keys[pg.K_UP])
        if not self.dead:
            self.vx += (ax * 0.0032 - self.vx) * min(1, dt * 0.01)
            self.vy += (ay * 0.0026 - self.vy) * min(1, dt * 0.01)
            self.sx = max(-2.0, min(2.0, self.sx + self.vx * dt))
            self.sy = max(-1.2, min(1.2, self.sy + self.vy * dt))
            held = (pg.mouse.get_pressed()[0] or keys[pg.K_SPACE]) and self.phase in ('atmo', 'space')
            if self.phase == 'takeoff':
                self.vx *= 0.9                                  # pas encore de manoeuvre au sol
                self.vy *= 0.9
            if held:
                self.fire()
            self.update_phaser(held)

        if self.phase == 'takeoff':
            self.update_takeoff(dt)
        self.update_particles(dt)

        # apparition des démons
        if self.phase in ('atmo', 'space') and not self.dead and now > self.next_spawn:
            if self.phase == 'atmo':
                prog = min(1.0, self.phase_time / ATMO_TIME)
                gap = int(2600 - 1500 * prog)
                limit = 4 + int(prog * 5)
            else:
                gap, limit = 3200, 3
            self.next_spawn = now + int(gap * self.diff_rate)
            if sum(1 for f in self.flyers if not f.dying) < limit:
                for _ in range(random.randint(1, 2 if self.phase == 'atmo' else 1)):
                    self.flyers.append(Flyer(self))
            if self.phase == 'atmo' and not self.boss_spawned and self.phase_time > ATMO_TIME * 0.55:
                self.boss_spawned = True
                self.flyers.append(Flyer(self, z=34, boss=True))
                self.message_set("ALERTE : DEMON CUIRASSE EN APPROCHE")

        self.flyers = [f for f in self.flyers if f.update(self, dt)]
        # boules de feu
        keep = []
        for s in self.shots:
            s.update(dt)
            # traînée : fumée et braises derrière chaque boule de feu
            if random.random() < 0.9:
                self.parts.append([s.x + random.uniform(-0.05, 0.05), s.y + random.uniform(-0.05, 0.05), s.z + 0.15,
                                   random.uniform(-0.0002, 0.0002), -0.00012, 0.0, 0, random.uniform(500, 900),
                                   random.uniform(0.07, 0.12) * (1.4 if s.boss else 1), 'smoke'])
            if random.random() < 0.6:
                self.parts.append([s.x, s.y, s.z + 0.1, random.uniform(-0.0006, 0.0006), random.uniform(-0.0006, 0.0004),
                                   0.0, 0, random.uniform(250, 500), 0.02, 'ember'])
            if s.z <= 0.6:
                if not self.dead and abs(s.x - self.sx) < 0.42 and abs(s.y - self.sy) < 0.34:
                    x, y, _ = self.project(s.x, s.y, 0.9)
                    self.hit_windshield(x, y, big=s.boss)
                    self.damage(14 if s.boss else 9)
                continue
            keep.append(s)
        self.shots = keep
        # les démons trop proches percutent le vaisseau
        for f in self.flyers:
            if not f.dying and f.z < 3.2 and abs(f.x - self.sx) < 0.6 and abs(f.y - self.sy) < 0.5:
                f.dying = 1
                self.hit_windshield(HALF_WIDTH + random.randint(-120, 120), HALF_HEIGHT - 40, big=True)
                self.damage(18)
                self.boom(f.x, f.y, f.z, 1.0)
        for e in self.explosions:
            e[3] += dt
        self.explosions = [e for e in self.explosions if e[3] < 900]
        self.beams = [b for b in self.beams if now - b[3] < 90]
        cloud_speed = {'atmo': 0.012, 'takeoff': 0.03 if self.phase_time > 4600 else 0.0}.get(self.phase, 0.0)
        for c in self.clouds:
            c[2] -= dt * cloud_speed
        self.clouds = [c if c[2] > 0.5 else self._new_cloud() for c in self.clouds]

        self.update_phase()

    def update_phase(self):
        if self.dead:
            return
        if self.phase == 'takeoff' and self.phase_time > TAKEOFF_TIME:
            self.phase, self.phase_time = 'atmo', 0
            self.message_set("ABATS LES DEMONS VOLANTS !")
            return
        if self.phase == 'atmo' and (self.phase_time > ATMO_TIME or self.kills >= ATMO_KILLS) and \
                not any(f.boss and not f.dying for f in self.flyers):
            self.phase, self.phase_time = 'space', 0
            self.message_set("SORTIE DE L'ATMOSPHERE - DERNIERS POURSUIVANTS")
        elif self.phase == 'space' and self.phase_time > SPACE_TIME:
            self.phase, self.phase_time = 'jump', 0
            self.flyers.clear()
            self.shots.clear()
            self.message_set("SAUT HYPERESPACE")
            self.stop_phaser()
            self.game.sound.warp.play()
        elif self.phase == 'jump' and self.phase_time > JUMP_TIME:
            self.phase, self.phase_time = 'arrival', 0
            self.message_set("SYSTEME KEPLER - STATION ORBITALE EN VUE")
        elif self.phase == 'arrival' and self.phase_time > ARRIVAL_TIME:
            self.stop()
            self.game.ship = None
            self.game.complete_chapter(3)

    # ------------------------------------------------------------------ rendu
    def add_glow(self, screen, base, size, center, intensity=1.0, tag='g'):
        """Halo additif doux (taille et intensité mises en cache par paliers)."""
        size = max(4, min(1600, int(size)))
        q = max(1, min(8, int(round(intensity * 8))))
        key = (tag, id(base), size // 8, q)
        img = self._glow_cache.get(key)
        if img is None:
            img = pg.transform.smoothscale(base, (size, size))
            if q < 8:
                v = int(255 * q / 8)
                img.fill((v, v, v), special_flags=pg.BLEND_MULT)
            if len(self._glow_cache) > 600:
                self._glow_cache.clear()
            self._glow_cache[key] = img
        screen.blit(img, img.get_rect(center=(int(center[0]), int(center[1]))), special_flags=pg.BLEND_ADD)

    def draw_cloud(self, screen, c, ox, oy, front=False):
        x, y, k = self.project(c[0], c[1], c[2])
        w = int(c[3] * k * 0.9)
        if w < 6 or w > 2600:
            return
        img = self.cloud_imgs[c[4]]
        h = int(w * img.get_height() / img.get_width())
        key = ('cloud', c[4], w // 6)
        sc = self._scaled.get(key)
        if sc is None:
            sc = pg.transform.smoothscale(img, (max(2, w), max(2, h)))
            if len(self._scaled) > 900:
                self._scaled.clear()
            self._scaled[key] = sc
        far = min(1.0, (34 - c[2]) / 8)                         # apparaît doucement au loin
        near = min(1.0, max(0.0, (c[2] - 0.6) / 2.2))            # s'efface en passant à travers
        a = int(255 * far * near * (0.75 if front else 1.0))
        if a <= 4:
            return
        sc.set_alpha(a)
        screen.blit(sc, (int(x - w / 2) + ox, int(y - h / 2) + oy))

    def draw_fireball(self, screen, s, now, ox, oy):
        x, y, k = self.project(s.x, s.y, s.z)
        size = int(k * (0.34 if s.boss else 0.24))
        if size < 4:
            return
        self.add_glow(screen, self.glow_orange, size * 3.2, (x + ox, y + oy), 0.9, 'gf')
        i = (now // 50 + id(s)) % len(self.fire_frames)
        img = self.scaled(self.fire_frames[i], size, ('fb', i))
        screen.blit(img, img.get_rect(center=(int(x) + ox, int(y) + oy)))

    def draw_explosion(self, screen, e, ox, oy):
        x, y, k = self.project(e[0], e[1], e[2])
        t = e[3] / 900
        size = int(k * 0.9 * e[4] * (0.3 + 1.2 * t ** 0.6))
        if size < 4:
            return
        a = int(255 * (1 - t))
        self.add_glow(screen, self.glow_white if t < 0.25 else self.glow_orange, size * 3.2, (x + ox, y + oy),
                      1 - t, 'ge')
        i = min(len(self.fire_frames) - 1, int(t * len(self.fire_frames)))
        img = self.scaled(self.fire_frames[i], size, ('fb', i))
        img.set_alpha(a)
        screen.blit(img, img.get_rect(center=(int(x) + ox, int(y) + oy)))
        img.set_alpha(255)

    def draw_parts3d(self, screen, ox, oy):
        for q in sorted(self.parts, key=lambda q: -q[2]):
            x, y, k = self.project(q[0], q[1], q[2])
            life = q[6] / q[7]
            if q[9] == 'smoke':
                r = int(k * q[8] * (0.6 + life))
                if r < 2 or r > 400:
                    continue
                sm = self.scaled(self.smoke_puff(), r * 2, 'sm')
                sm.set_alpha(int(110 * (1 - life)))
                screen.blit(sm, (int(x) - r + ox, int(y) - r + oy))
            elif q[9] == 'ember':
                c = (255, int(200 * (1 - life)) + 40, 40)
                pg.draw.circle(screen, c, (int(x) + ox, int(y) + oy), max(1, int(k * q[8])))
            else:                                                     # débris sombre qui tournoie
                r = max(2, int(k * q[8]))
                ang = q[6] * 0.02
                pts = [(x + ox + math.cos(ang + j * 2.1) * r, y + oy + math.sin(ang + j * 2.1) * r) for j in range(3)]
                pg.draw.polygon(screen, (40, 26, 22), pts)
                if life < 0.4:
                    pg.draw.circle(screen, (255, 140, 40), (int(x) + ox, int(y) + oy), max(1, r // 3))

    def smoke_puff(self):
        if not hasattr(self, '_puff'):
            self._puff = fx.make_glow(48, (70, 62, 60), 230)
        return self._puff

    def draw_sparts(self, screen):
        for q in self.sparts:
            life = q[4] / q[5]
            x, y = int(q[0]), int(q[1])
            if q[6] == 'spark':
                c = q[7]
                pg.draw.line(screen, c, (x, y), (int(x - q[2] * 2), int(y - q[3] * 2)), q[8])
            elif q[6] == 'shard':                                     # éclat de verre qui tourne
                r = q[8]
                ang = q[4] * 0.03
                pts = [(x + math.cos(ang + j * 2.3) * r, y + math.sin(ang + j * 2.3) * r) for j in range(3)]
                pg.draw.polygon(screen, (200, 225, 240), pts, 1)
            else:
                r = int(q[8] * (0.6 + life * 1.4))
                sm = self.scaled(self.smoke_puff(), max(4, r * 2), 'sm2')
                c = q[7]
                sm2 = sm.copy()
                sm2.fill((*c, 255), special_flags=pg.BLEND_RGBA_MULT)
                sm2.set_alpha(int(150 * (1 - life)))
                screen.blit(sm2, (x - r, y - r))

    def draw_speed_lines(self, screen, strength):
        """Filets de vent qui fusent depuis le centre (sensation de vitesse)."""
        rng = random.Random(pg.time.get_ticks() // 40)
        for _ in range(int(26 * strength)):
            a = rng.uniform(0, math.tau)
            r0 = rng.uniform(120, 420)
            L = rng.uniform(40, 160) * strength
            c = rng.randint(150, 230)
            x0, y0 = HALF_WIDTH + math.cos(a) * r0, HALF_HEIGHT - 40 + math.sin(a) * r0 * 0.6
            pg.draw.line(screen, (c, c, c), (x0, y0), (x0 + math.cos(a) * L, y0 + math.sin(a) * L * 0.6), 1)

    def draw_sun(self, screen, ox, oy):
        sx = int(WIDTH * 0.8 - self.sx * 70) + ox
        sy = int(70 - self.sy * 40) + oy
        self.add_glow(screen, self.glow_sun, 420, (sx, sy), 0.9, 'sun')
        pg.draw.circle(screen, (255, 240, 220), (sx, sy), 9)
        cx, cy = HALF_WIDTH, HALF_HEIGHT                                # reflets de lentille
        for f, r, a in ((0.4, 22, 50), (0.75, 12, 70), (1.25, 34, 40), (1.6, 16, 60)):
            fx_, fy_ = sx + (cx - sx) * f, sy + (cy - sy) * f
            self.add_glow(screen, self.glow_orange, r * 3, (fx_, fy_), a / 160, 'lf')

    def draw_takeoff(self, screen, now, ox, oy):
        t = self.phase_time
        lift = 0.0 if t < 3600 else ((t - 3600) / 3200) ** 2           # le sol s'éloigne de plus en plus vite
        if t < 7000 and getattr(self, 'world_ok', False):
            self.render_world(lift, t)
            if t > 5600:                                                # on entre dans la brume rouge
                v = pg.Surface(RES, pg.SRCALPHA)
                v.fill((120, 50, 40, int(min(255, (t - 5600) / 1400 * 255))))
                screen.blit(v, (0, 0))
            if ox or oy:
                screen.scroll(ox, oy)
        elif t < 6800:
            y = int(lift * HEIGHT * 1.3)
            if y > 0:
                self.draw_background(screen, atmo_prog=0.0)
            screen.blit(self.spaceport, (ox, y + oy))
        else:
            self.draw_background(screen, atmo_prog=0.0)
        if t > 4600:
            for c in sorted(self.clouds, key=lambda c: -c[2]):
                self.draw_cloud(screen, c, ox, oy)
        if t >= 3200:                                                   # lueur des réacteurs sous le cockpit
            k = max(0.0, 1 - (t - 3200) / 3000)
            self.add_glow(screen, self.glow_orange, 900 * (0.7 + k), (HALF_WIDTH, HEIGHT + 120), 0.25 + 0.6 * k, 'eng')
        if t > 3800:
            self.draw_speed_lines(screen, min(1.6, (t - 3800) / 2000))
        if self.whiteout > 0:
            w = pg.Surface(RES, pg.SRCALPHA)
            w.fill((255, 228, 220, int(235 * self.whiteout)))
            screen.blit(w, (0, 0))

    def draw(self):
        screen = self.game.screen
        now = pg.time.get_ticks()
        ox = int(random.uniform(-1, 1) * self.shake)
        oy = int(random.uniform(-1, 1) * self.shake)
        if self.phase == 'takeoff':
            self.draw_takeoff(screen, now, ox, oy)
        else:
            self.draw_background(screen)
            if self.phase == 'atmo':
                self.draw_sun(screen, ox, oy)
        atmo = self.phase == 'atmo'
        if atmo:                                                        # nuages lointains
            for c in sorted(self.clouds, key=lambda c: -c[2]):
                if c[2] > 6:
                    self.draw_cloud(screen, c, ox, oy)
        items = [('f', f.z, f) for f in self.flyers] + [('s', s.z, s) for s in self.shots] + \
                [('e', e[2], e) for e in self.explosions]
        for kind, z, obj in sorted(items, key=lambda t: -t[1]):
            if kind == 'f':
                self.draw_flyer(screen, obj, now, ox, oy)
            elif kind == 's':
                self.draw_fireball(screen, obj, now, ox, oy)
            else:
                self.draw_explosion(screen, obj, ox, oy)
        self.draw_parts3d(screen, ox, oy)
        if atmo:                                                        # nuages proches : on les traverse
            for c in sorted(self.clouds, key=lambda c: -c[2]):
                if c[2] <= 6:
                    self.draw_cloud(screen, c, ox, oy, front=True)
            self.draw_speed_lines(screen, 0.6)
        # tirs laser
        by = getattr(self, 'dash_y', HEIGHT - 100) - 6
        from playerskin import color_rgb
        for beam in self.beams:
            side, tx, ty, t0 = beam[:4]
            who = beam[4] if len(beam) > 4 else 'me'
            sx = HALF_WIDTH + side * 380
            if self.coop():
                col = color_rgb(self.game.options['mp_color'] if who == 'me' else self.game.net.remote_color)
                pg.draw.circle(screen, col, (int(tx), int(ty)), 9, 2)
            glow = pg.Surface(RES, pg.SRCALPHA)
            pg.draw.line(glow, (255, 140, 40, 90), (sx, by), (tx, ty), 11)       # rayon phaser orangé
            screen.blit(glow, (0, 0), special_flags=pg.BLEND_ADD)
            pg.draw.line(screen, (255, 170, 70), (sx, by), (tx, ty), 4)
            pg.draw.line(screen, (255, 245, 210), (sx, by), (tx, ty), 2)
            pg.draw.circle(screen, (255, 230, 170), (int(tx), int(ty)), 6)
        # verrière : fissures et flash d'impact, puis le cockpit par-dessus
        if self.crack_count:
            screen.blit(self.cracks, (ox // 2, oy // 2))
        if self.impact:
            ix, iy, t0, big = self.impact
            age = now - t0
            if age < 450:
                k = 1 - age / 450
                self.add_glow(screen, self.glow_orange, (420 if big else 300) * (1 + 0.5 * (1 - k)), (ix, iy), k, 'imp')
                self.add_glow(screen, self.glow_white, 200 * k + 20, (ix, iy), k, 'impw')
        cx = int(-self.vx * 900) + ox // 2
        cy = getattr(self, 'cockpit_y', 0) + int(-self.vy * 600) + oy // 2
        screen.blit(self.cockpit, (cx, cy))
        self.draw_sparts(screen)
        if self.shield_flash > 0:
            fl = pg.Surface(RES, pg.SRCALPHA)
            fl.fill((255, 60, 30, int(110 * self.shield_flash)))
            screen.blit(fl, (0, 0))
        if self.hull < 35 and not self.dead:                             # alarme : le cockpit pulse en rouge
            al = pg.Surface(RES, pg.SRCALPHA)
            al.fill((255, 0, 0, int(35 + 30 * math.sin(now * 0.012))))
            screen.blit(al, (0, 0))
        self.draw_hud(screen, now)

    def draw_background(self, screen, atmo_prog=None):
        ph = 'atmo' if atmo_prog is not None else self.phase
        if ph == 'atmo':
            prog = min(1.0, self.phase_time / ATMO_TIME) if atmo_prog is None else atmo_prog
            top = (int(90 * (1 - prog) + 8), int(25 * (1 - prog) + 4), int(20 * (1 - prog) + 14))
            bot = (int(200 * (1 - prog) + 30), int(80 * (1 - prog) + 12), int(50 * (1 - prog) + 30))
            for i in range(0, HEIGHT, 8):
                k = i / HEIGHT
                screen.fill(tuple(int(top[c] * (1 - k) + bot[c] * k) for c in range(3)), (0, i, WIDTH, 8))
            # mer de nuages sous le vaisseau : elle s'éloigne à mesure qu'on monte
            gy = int(HEIGHT * (0.62 + prog * 0.6))
            if gy < HEIGHT:
                sea = self.cloud_sea
                off = int((pg.time.get_ticks() * 0.03 + self.sx * 120) % sea.get_width())
                screen.blit(sea, (-off, gy))
                screen.blit(sea, (sea.get_width() - off, gy))
            if prog > 0.5:
                self.draw_stars(screen, (prog - 0.5) * 2, 0)
        elif ph in ('space', 'arrival'):
            screen.fill((2, 2, 8))
            self.draw_stars(screen, 1.0, 0.0006 if ph == 'space' else 0.0002)
            if ph == 'space':     # la planète rouge, derrière nous, rapetisse
                r = int(260 * (1 - self.phase_time / SPACE_TIME) + 40)
                pg.draw.circle(screen, (110, 40, 25), (WIDTH - 140, HEIGHT + r // 3), r)
            else:                 # la nouvelle planète, bleue, grossit
                t = min(1.0, self.phase_time / ARRIVAL_TIME)
                r = int(40 + 230 * t)
                img = pg.transform.smoothscale(self.planet, (r * 2, r * 2))
                screen.blit(img, img.get_rect(center=(HALF_WIDTH, HALF_HEIGHT - 60)))
        else:                     # saut hyperespace
            self.draw_hyperspace(screen)

    def draw_hyperspace(self, screen):
        """Charge des moteurs (étoiles qui glissent, halo qui grossit), flash, tunnel de nébuleuse
        qui tourne et accélère, éclairs dans les parois, puis sortie dans un flash."""
        t = self.phase_time
        charge = 1400
        if t < charge:
            k = t / charge
            screen.fill((2, 2, 8))
            self.draw_stars(screen, 1.0, 0.0004 + 0.004 * k * k)           # les étoiles accélèrent
            size = int((120 + 700 * k ** 3) // 40 * 40)
            self.add_glow(screen, self.glow_white, size, (HALF_WIDTH, HALF_HEIGHT - 40), 0.3 + 0.7 * k, 'hyc')
            self.shake = max(self.shake, 1 + 6 * k)
            return
        tt = t - charge
        speed = 0.08 + min(0.35, tt / 3000 * 0.35)
        rot = tt * 0.00005 + 0.03 * math.sin(tt * 0.0012)
        img = self.hyper.frame(tt, rot, speed)
        screen.blit(pg.transform.smoothscale(img, (WIDTH, HEIGHT + 80)), (0, -80))
        if random.random() < 0.06:                                         # éclair dans les parois du tunnel
            a = random.uniform(0, math.tau)
            r0, r1 = random.uniform(60, 140), random.uniform(380, 600)
            pts = []
            for i in range(7):
                rr = r0 + (r1 - r0) * i / 6
                aa = a + random.uniform(-0.08, 0.08)
                pts.append((HALF_WIDTH + math.cos(aa) * rr, HALF_HEIGHT - 40 + math.sin(aa) * rr * 0.75))
            pg.draw.lines(screen, (200, 220, 255), False, pts, 3)
            pg.draw.lines(screen, (255, 255, 255), False, pts, 1)
        self.shake = max(self.shake, 2.5)
        end = JUMP_TIME - charge
        flash = max(0.0, 1 - tt / 350) + max(0.0, (tt - (end - 450)) / 450)
        if flash > 0:
            f = pg.Surface(RES)
            f.fill((235, 240, 255))
            f.set_alpha(int(255 * min(1.0, flash)))
            screen.blit(f, (0, 0))

    def draw_stars(self, screen, alpha, speed):
        dt = self.game.delta_time
        out = []
        for (x, y, d) in self.stars:
            if speed:
                x *= 1 + speed * dt * d
                y *= 1 + speed * dt * d
                if abs(x) > 1.2 or abs(y) > 1.2:
                    x, y = random.uniform(-0.2, 0.2), random.uniform(-0.2, 0.2)
            out.append((x, y, d))
            c = int(255 * alpha * d)
            screen.fill((c, c, min(255, c + 20)), (HALF_WIDTH + x * WIDTH * 0.6, HALF_HEIGHT + y * HEIGHT * 0.6,
                                                   2 if d > 0.7 else 1, 2 if d > 0.7 else 1))
        self.stars = out

    def draw_flyer(self, screen, f, now, ox, oy):
        x, y, k = self.project(f.x, f.y, f.z)
        size = k * (1.1 if f.boss else 0.62)
        if size < 3:
            return
        if f.dying and self.death_frames:
            i = min(len(self.death_frames) - 1, int(f.dying / 120))
            img = self.scaled(self.death_frames[i], size, ('d', i))
        else:
            frames = self.boss_frames if f.boss else self.frames
            i = (now // 140 + f.frame) % len(frames)
            img = self.scaled(frames[i], size, ('b' if f.boss else 'f', i))
            if now - f.hit_time < 90:
                img = img.copy()
                img.fill((255, 255, 255, 0), special_flags=pg.BLEND_RGB_ADD)
        r = img.get_rect(center=(int(x) + ox, int(y) + oy))
        screen.blit(img, r)
        f.rect = r
        if f.boss and not f.dying:
            w = r.width
            pg.draw.rect(screen, (60, 0, 0), (r.x, r.y - 10, w, 6))
            pg.draw.rect(screen, (255, 60, 40), (r.x, r.y - 10, int(w * f.hp / f.max_hp), 6))

    def draw_hud(self, screen, now):
        # viseur (pas pendant le décollage)
        cx, cy = (int(self.cx), int(self.cy)) if self.phase != 'takeoff' else (-100, -100)
        col = (90, 230, 255)
        if self.coop():                             # coop : chaque viseur dans la couleur de son joueur
            from playerskin import color_rgb
            net = self.game.net
            col = color_rgb(self.game.options['mp_color'])
            mc = getattr(self, 'mate_cross', None)
            if mc and self.phase != 'takeoff':
                mcol = color_rgb(net.remote_color)
                mx, my = int(mc[0]), int(mc[1])
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    pg.draw.line(screen, mcol, (mx + dx * 9, my + dy * 9), (mx + dx * 19, my + dy * 19), 2)
                pg.draw.circle(screen, mcol, (mx, my), 14, 1)
                screen.blit(self.font_small.render(net.remote_name, True, mcol), (mx + 18, my + 10))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pg.draw.line(screen, col, (cx + dx * 10, cy + dy * 10), (cx + dx * 22, cy + dy * 22), 2)
        pg.draw.circle(screen, col, (cx, cy), 16, 1)
        # coque
        x0, y0 = 30, HEIGHT - 34
        back = pg.Surface((WIDTH, 52), pg.SRCALPHA)
        back.fill((0, 0, 0, 150))
        screen.blit(back, (0, HEIGHT - 52))
        screen.blit(self.font_small.render('COQUE', True, (120, 200, 230)), (x0 + 230, y0 - 4))
        pg.draw.rect(screen, (30, 40, 50), (x0, y0, 220, 14))
        c = (90, 255, 140) if self.hull > 50 else (255, 200, 60) if self.hull > 25 else (255, 60, 60)
        pg.draw.rect(screen, c, (x0, y0, int(220 * self.hull / 100), 14))
        # progression
        x1 = WIDTH - 250
        label = {'takeoff': 'DECOLLAGE', 'atmo': 'ALTITUDE', 'space': 'DISTANCE', 'jump': 'SAUT',
                 'arrival': 'APPROCHE'}[self.phase]
        prog = {'takeoff': self.phase_time / TAKEOFF_TIME, 'atmo': max(self.phase_time / ATMO_TIME, self.kills / ATMO_KILLS),
                'space': self.phase_time / SPACE_TIME, 'jump': 1, 'arrival': 1}[self.phase]
        screen.blit(self.font_small.render(f"{label}   DEMONS ABATTUS : {self.kills}", True, (120, 200, 230)),
                    (x1 - 290, y0 - 4))
        pg.draw.rect(screen, (30, 40, 50), (x1, y0, 220, 14))
        pg.draw.rect(screen, (90, 200, 255), (x1, y0, int(220 * min(1, prog)), 14))
        # messages
        text, t0 = self.message
        if now - t0 < 3500:
            m = self.font.render(text, True, (255, 220, 120))
            screen.blit(m, m.get_rect(center=(HALF_WIDTH, 60)))
        if self.phase == 'takeoff' and self.phase_time > 900 and (now // 400) % 2 == 0:
            h = self.font_small.render("ARMES VERROUILLEES PENDANT LE DECOLLAGE", True, (255, 160, 90))
            screen.blit(h, h.get_rect(center=(HALF_WIDTH, 95)))
        if self.phase == 'atmo' and self.phase_time < 6000:
            h = self.font_small.render("SOURIS : viser    CLIC GAUCHE : tirer    ZQSD / FLECHES : esquiver",
                                       True, (200, 200, 200))
            screen.blit(h, h.get_rect(center=(HALF_WIDTH, 95)))
        if self.dead:
            veil = pg.Surface(RES, pg.SRCALPHA)
            veil.fill((60, 0, 0, 150))
            screen.blit(veil, (0, 0))
            t = self.font_big.render("VAISSEAU DETRUIT", True, (255, 80, 60))
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, HALF_HEIGHT - 20)))
            if now - self.dead_time > 1800:
                s = self.font.render("ENTREE / CLIC : redecoller" if not self.mirror() else
                                     "L'hote va relancer le vaisseau...", True, 'white')
                screen.blit(s, s.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 40)))
        if self.paused:
            veil = pg.Surface(RES, pg.SRCALPHA)
            veil.fill((0, 0, 0, 170))
            screen.blit(veil, (0, 0))
            t = self.font_big.render("PAUSE", True, (220, 30, 30))
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, HALF_HEIGHT - 30)))
            s = self.font.render("ECHAP : reprendre      Q : menu principal", True, 'white')
            screen.blit(s, s.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 30)))
