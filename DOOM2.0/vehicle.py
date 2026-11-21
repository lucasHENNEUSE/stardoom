"""Jeep pilotable (chapitre 6, désert de sel).

E près de la jeep : on monte ; E au volant : on descend ; C : vue intérieure (poste de pilotage) / extérieure.
Z/W ou flèche haut : accélérer, S ou flèche bas : freiner / marche arrière, Q/A/D ou flèches : tourner.

Vues extérieures : images de resources/sprites/jeep (côtés, avant, arrière). Sur les vues de côté, les
jantes et les pneus tournent vraiment et la caisse monte / descend sur ses suspensions par rapport aux roues.
Vue intérieure : le volant braque avec les mains, le pare-brise laisse voir le désert, et les deux
rétroviseurs (central et latéral) montrent l'arrière en temps réel (mini lancer de rayons dédié).
"""
import math
import random
from collections import deque

import numpy as np
import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH
from sprite_object import SpriteObject

MAX_SPEED = 0.0078          # cases / ms
REVERSE = -0.0028
ACCEL = 0.0000062
CAM_DIST = 2.8
RADIUS = 0.6

JEEP_DIR = 'resources/sprites/jeep/'
BASE_K = 0.6                # les images (669 px) sont réduites une fois pour toutes
# roues des vues de côté (pixels de l'image d'origine) : centre x, centre y ; rayon de la partie qui tourne
WHEELS = {'right': [(147, 283), (456, 283)], 'left': [(156, 283), (513, 283)]}
WHEEL_R = 62
BODY_SPLIT = 236            # au-dessus de cette ligne : la caisse (bouge sur les suspensions)
COCKPIT_PAD = 18            # marge verticale de l'habitacle (il tressaute sans laisser de trou)
COCKPIT_DROP = 40           # l'habitacle est descendu : le rétro central passe sous le cadre de la visière
# rétroviseurs dans l'image du poste de pilotage : graine de remplissage, tolérance, angle de vue
MIRRORS = [((440, 40), 40, 0.0, 0.62), ((45, 130), 25, 0.42, 0.55)]


def _flood(rgb, alpha, seed, tol):
    """Masque de la vitre d'un rétroviseur (remplissage par couleur voisine)."""
    w, h = alpha.shape
    c = rgb[seed].astype(int)
    seen = np.zeros((w, h), bool)
    seen[seed] = True
    q = deque([seed])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            X, Y = x + dx, y + dy
            if 0 <= X < w and 0 <= Y < h and not seen[X, Y] and alpha[X, Y] == 255 \
                    and abs(rgb[X, Y].astype(int) - c).max() < tol:
                seen[X, Y] = True
                q.append((X, Y))
    return seen


class Jeep(SpriteObject):
    _CACHE = {}
    _BASE = None
    _COCKPIT = None

    def __init__(self, game, cfg):
        self.load_assets()
        img = self.view_image('back', 0, 0)
        self.scale_side, self.scale_end = 0.9, 0.95       # (agrandie : un vrai 4x4)
        super().__init__(game, pos=cfg['pos'], scale=self.scale_end, shift=0.5 / self.scale_end - 0.5, image=img)
        self.heading = cfg.get('angle', 0.0)
        self.speed = 0.0
        self.steer = 0.0
        self.wheel_a = 0.0
        self.susp = 0.0
        self.susp_v = 0.0
        self.z = game.map.floor_at(*cfg['pos'])
        self.prev_floor = self.z
        self.engine_ch = None
        self.cam = (self.x, self.y)
        self.crash_t = 0
        self.inside = True              # vue du poste de pilotage
        self._c_down = False
        self.odo = 0.0                  # distance parcourue (défilement du sable dans les rétros)
        self._mirror_imgs = [None, None]
        self._mirror_frame = 0
        self._wall_rgb = {}
        self.remote_driven = False      # coop : le coéquipier conduit (on reçoit sa position)
        self.net_pose = None

    # ------------------------------------------------------------ images
    @classmethod
    def load_assets(cls):
        if cls._BASE is not None:
            return
        base = {}
        for view, name in (('right', 'cote_droit'), ('left', 'cote_gauche'), ('back', 'arriere'), ('front', 'avant')):
            img = pg.image.load(JEEP_DIR + name + '.png').convert_alpha()
            w, h = img.get_size()
            base[view] = pg.transform.smoothscale(img, (int(w * BASE_K), int(h * BASE_K)))
        cls._BASE = base

    def view_image(self, view, wheel_step, susp_step):
        """Image de la vue : roues tournées de wheel_step (0..11) et caisse décalée de susp_step pixels."""
        key = (view, wheel_step if view in WHEELS else 0, susp_step)
        img = Jeep._CACHE.get(key)
        if img is not None:
            return img
        src = Jeep._BASE[view]
        img = src.copy()
        if view in WHEELS:
            r = int(WHEEL_R * BASE_K)
            mask = pg.Surface((2 * r, 2 * r), pg.SRCALPHA)
            pg.draw.circle(mask, (255, 255, 255, 255), (r, r), r)
            ang = wheel_step * 30.0 * (1 if view == 'left' else -1)
            for cx, cy in WHEELS[view]:
                cx, cy = int(cx * BASE_K), int(cy * BASE_K)
                disc = src.subsurface((cx - r, cy - r, 2 * r, 2 * r)).copy()
                rot = pg.transform.rotate(disc, ang)
                rr = rot.get_rect(center=(r, r))
                d2 = pg.Surface((2 * r, 2 * r), pg.SRCALPHA)
                d2.blit(rot, rr)
                d2.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
                img.blit(d2, (cx - r, cy - r))
        if susp_step:
            split = int(BODY_SPLIT * BASE_K)
            body = img.subsurface((0, 0, img.get_width(), split)).copy()
            img.blit(body, (0, susp_step))
            if susp_step < 0:                  # la caisse remonte : on ne laisse pas de trou au-dessus
                pass
        if len(Jeep._CACHE) > 160:
            Jeep._CACHE.clear()
        Jeep._CACHE[key] = img
        return img

    @classmethod
    def cockpit(cls):
        """Habitacle à la taille de l'écran (3 positions du volant), vitres rendues transparentes,
        masques et rectangles des deux rétroviseurs."""
        if cls._COCKPIT is not None:
            return cls._COCKPIT
        size = (WIDTH, HEIGHT + 2 * COCKPIT_PAD)
        imgs = {}
        mirrors = []
        for k, name in ((-1, 'volant_gauche'), (0, 'volant_centre'), (1, 'volant_droite')):
            src = pg.image.load(JEEP_DIR + name + '.png').convert_alpha()
            if k == 0:
                rgb = pg.surfarray.array3d(src)
                alpha = pg.surfarray.array_alpha(src)
                sx, sy = size[0] / src.get_width(), size[1] / src.get_height()
                for seed, tol, ang, fov in MIRRORS:
                    m = _flood(rgb, alpha, seed, tol)
                    xs, ys = np.nonzero(m)
                    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
                    rect = pg.Rect(int(x0 * sx), int(y0 * sy), int((x1 - x0) * sx) + 1, int((y1 - y0) * sy) + 1)
                    ms = pg.Surface((x1 - x0, y1 - y0), pg.SRCALPHA)
                    ms.fill((255, 255, 255, 0))
                    a = pg.surfarray.pixels_alpha(ms)
                    a[:] = np.where(m[x0:x1, y0:y1], 255, 0).astype(np.uint8)
                    del a
                    ms = pg.transform.scale(ms, rect.size)
                    mirrors.append({'rect': rect, 'mask': ms, 'ang': ang, 'fov': fov})
            img = pg.transform.scale(src, size)
            a = pg.surfarray.pixels_alpha(img)
            glass = a < 250
            a[glass] = 22                       # pare-brise et vitre latérale : on voit le désert
            del a
            rgb = pg.surfarray.pixels3d(img)
            rgb[glass] = (150, 140, 120)        # légère poussière sur les vitres
            del rgb
            imgs[k] = img
        cls._COCKPIT = {'imgs': imgs, 'mirrors': mirrors}
        return cls._COCKPIT

    def follow_remote(self, dt):
        """Coop : la jeep suit la position envoyée par le coéquipier qui conduit (lissée)."""
        x, y, h, sp, steer, wheel = self.net_pose
        if math.hypot(x - self.x, y - self.y) > 3:
            self.x, self.y = x, y
        k = min(1.0, dt * 0.012)
        self.x += (x - self.x) * k
        self.y += (y - self.y) * k
        dh = (h - self.heading + math.pi) % math.tau - math.pi
        self.heading = (self.heading + dh * k) % math.tau
        self.speed, self.steer = sp, steer
        self.wheel_a += sp * dt / 0.35
        self.dust(dt)

    def update(self):
        g = self.game
        if g.driving is self and self.inside:          # la caméra est dans l'habitacle
            return
        if self.remote_driven and self.net_pose and g.driving is not self:
            self.follow_remote(g.delta_time)
        p = g.player
        phi = math.atan2(p.y - self.y, p.x - self.x)
        rel = (phi - self.heading + math.pi) % math.tau - math.pi    # 0 = la caméra est devant le capot
        if abs(rel) < math.pi / 4:
            view = 'front'
        elif abs(rel) > 3 * math.pi / 4:
            view = 'back'
        elif rel > 0:
            view = 'right'
        else:
            view = 'left'
        wheel_step = int((self.wheel_a % (math.pi / 3)) / (math.pi / 3) * 12) % 12
        susp_step = int(round(max(-1.0, min(1.0, self.susp)) * 3))
        img = self.view_image(view, wheel_step, susp_step)
        if img is not self.image:
            self.image = img
            self.IMAGE_WIDTH = img.get_width()
            self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
            self.IMAGE_RATIO = self.IMAGE_WIDTH / img.get_height()
        s = self.scale_side if view in ('left', 'right') else self.scale_end
        self.SPRITE_SCALE = s
        self.SPRITE_HEIGHT_SHIFT = 0.5 / s - 0.5
        if g.driving is not self:                               # au repos : la suspension se stabilise
            self.update_suspension(g.delta_time)
        super().update()

    # ------------------------------------------------------------ physique
    def blocked(self, x, y):
        gm = self.game.map
        for dx, dy in ((0, 0), (RADIUS, 0), (-RADIUS, 0), (0, RADIUS), (0, -RADIUS)):
            if gm.is_blocked(int(x + dx), int(y + dy)):
                return True
        return False

    def update_suspension(self, dt):
        gm = self.game.map
        floor = gm.floor_at(self.x, self.y)
        dfz = floor - self.prev_floor
        self.prev_floor = floor
        self.z += (floor - self.z) * min(1.0, dt * 0.012)
        dts = dt / 1000
        self.susp_v += dfz * 14                                  # choc d'une marche de dune
        self.susp_v += (-130 * self.susp - 12 * self.susp_v) * dts
        self.susp += self.susp_v * dts
        self.susp = max(-1.0, min(1.0, self.susp))

    def drive(self, dt):
        g = self.game
        keys = pg.key.get_pressed()
        up = keys[pg.K_z] or keys[pg.K_w] or keys[pg.K_UP]
        down = keys[pg.K_s] or keys[pg.K_DOWN]
        left = keys[pg.K_q] or keys[pg.K_a] or keys[pg.K_LEFT]
        right = keys[pg.K_d] or keys[pg.K_RIGHT]
        c = keys[pg.K_c]
        if c and not self._c_down:                      # C : vue intérieure / extérieure
            self.inside = not self.inside
            self.cam = (self.x, self.y)
        self._c_down = c
        throttle = (1 if up else 0) - (1 if down else 0)
        if throttle > 0:
            self.speed += ACCEL * dt * (1.4 if self.speed < 0 else 1.0)
        elif throttle < 0:
            self.speed -= ACCEL * dt * (2.2 if self.speed > 0 else 0.8)
        else:
            self.speed *= max(0.0, 1 - 0.0016 * dt)
        gm = g.map
        ahead = gm.floor_at(self.x + math.cos(self.heading) * 0.6, self.y + math.sin(self.heading) * 0.6)
        slope = max(-0.3, min(0.3, ahead - gm.floor_at(self.x, self.y)))
        self.speed -= slope * 0.000011 * dt * (1 if self.speed > 0 else 0.3)   # ça grimpe moins vite en côte
        self.speed = max(REVERSE, min(MAX_SPEED, self.speed))
        target = (1 if right else 0) - (1 if left else 0)
        self.steer += (target - self.steer) * min(1.0, dt * 0.008)
        grip = max(-1.0, min(1.0, self.speed / 0.0035))
        self.heading = (self.heading + self.steer * 0.0021 * dt * grip) % math.tau
        nx = self.x + math.cos(self.heading) * self.speed * dt
        ny = self.y + math.sin(self.heading) * self.speed * dt
        if self.blocked(nx, ny):
            if abs(self.speed) > 0.003 and pg.time.get_ticks() - self.crash_t > 500:
                self.crash_t = pg.time.get_ticks()
                g.sound.clunk.play()
                g.sound.boom.play()
                g.raycasting.add_shake(10)
                g.player.get_damage(4)
            self.speed *= -0.25
        else:
            self.x, self.y = nx, ny
            self.odo += self.speed * dt
        self.wheel_a += self.speed * dt / 0.35
        self.update_suspension(dt)
        self.susp += random.uniform(-1, 1) * abs(self.speed) * 6       # vibrations du sol
        self.run_over()
        self.dust(dt)
        self.engine(True)
        self.place_camera(dt)

    def run_over(self):
        g = self.game
        if abs(self.speed) < 0.0022:
            return
        for n in g.object_handler.npc_list:
            if n.alive and math.hypot(n.x - self.x, n.y - self.y) < 1.0:
                n.take_damage(260 * abs(self.speed) / MAX_SPEED + 40)
                if hasattr(n, 'knockback'):
                    n.knockback(self.heading, 0.8)
                g.raycasting.add_shake(6)
                g.object_renderer.splatter(4)
                self.speed *= 0.8

    def dust(self, dt):
        if abs(self.speed) < 0.0015 or random.random() > 0.6:
            return
        r = self.game.object_renderer
        back = self.heading + math.pi
        for side in (-0.4, 0.4):
            a = self.heading + math.pi / 2
            x = self.x + math.cos(back) * 0.55 + math.cos(a) * side
            y = self.y + math.sin(back) * 0.55 + math.sin(a) * side
            g = random.randint(170, 205)
            r.spawn_smoke(x, y, 0.05, 1, size=(0.25, 0.5), life=(700, 1300), color=(g + 20, g - 10, g - 50),
                          rise=0.0004, spread=0.1)

    def engine(self, on):
        snd = getattr(self.game.sound, 'jeep', None)
        if snd is None:
            return
        if on:
            if self.engine_ch is None or not self.engine_ch.get_busy():
                self.engine_ch = snd.play(-1, fade_ms=300)
            if self.engine_ch:
                self.engine_ch.set_volume(self.game.sound.sfx_level() * (0.35 + 0.65 * abs(self.speed) / MAX_SPEED))
        elif self.engine_ch:
            self.engine_ch.fadeout(600)
            self.engine_ch = None

    def place_camera(self, dt):
        g = self.game
        p = g.player
        if self.inside:
            # siège du conducteur : un peu à gauche du centre, regard légèrement vers le virage
            lx, ly = math.cos(self.heading - math.pi / 2), math.sin(self.heading - math.pi / 2)
            p.x = self.x + lx * 0.14 + math.cos(self.heading) * 0.05
            p.y = self.y + ly * 0.14 + math.sin(self.heading) * 0.05
            p.angle = self.heading + self.steer * 0.06
            p.z = self.z + 0.16 + self.susp * 0.035
            p.pitch = -160.0 + self.susp * 10
        else:
            back = self.heading + math.pi
            d = CAM_DIST
            while d > 0.6:
                cx, cy = self.x + math.cos(back) * d, self.y + math.sin(back) * d
                if not g.map.is_blocked(int(cx), int(cy)):
                    break
                d -= 0.15
            cx, cy = self.x + math.cos(back) * d, self.y + math.sin(back) * d
            k = min(1.0, dt * 0.01)
            ox, oy = self.cam
            self.cam = (ox + (cx - ox) * k, oy + (cy - oy) * k)
            p.x, p.y = self.cam
            p.angle = math.atan2(self.y - p.y, self.x - p.x)
            p.z = max(g.map.floor_at(p.x, p.y), self.z) + 0.55 + self.susp * 0.03
            p.pitch = -40.0
        p.vx = p.vy = 0.0
        p.moving = False
        g.mouse_dx = g.mouse_dy = 0

    # ------------------------------------------------------------ monter / descendre
    def enter(self):
        g = self.game
        if self.remote_driven:                          # coop : le coéquipier conduit -> passager
            g.enter_passenger(self)
            return
        g.driving = self
        self.cam = (g.player.x, g.player.y)
        g.sound.door.play()
        g.object_renderer.notify("AU VOLANT : ZQSD POUR CONDUIRE, C : VUE, E POUR DESCENDRE", (255, 210, 120), big=True)

    def exit(self):
        g = self.game
        p = g.player
        for side in (-1, 1):
            a = self.heading + side * math.pi / 2
            x, y = self.x + math.cos(a) * 1.3, self.y + math.sin(a) * 1.3
            if not g.map.is_blocked(int(x), int(y)):
                p.x, p.y = x, y
                p.angle = self.heading
                p.pitch = 0.0
                p.z = g.map.floor_at(x, y)
                g.driving = None
                self.speed = 0.0
                self.engine(False)
                g.sound.door.play()
                return True
        g.object_renderer.notify("IMPOSSIBLE DE DESCENDRE ICI", (255, 120, 80))
        return False

    # ------------------------------------------------------------ rétroviseurs
    def wall_rgb(self, code):
        c = self._wall_rgb.get(code)
        if c is None:
            tex = self.game.object_renderer.wall_textures.get(code - 100 if 100 < code < 105 else code)
            c = pg.transform.average_color(tex)[:3] if isinstance(tex, pg.Surface) else (110, 96, 80)
            c = np.array(c, np.float32)
            self._wall_rgb[code] = c
        return c

    def render_mirror(self, w, h, center, fov):
        """Vue arrière (déjà inversée gauche / droite comme dans un miroir) : ciel, sable qui défile,
        bâtiments par mini lancer de rayons, monstres qui suivent, sable soulevé par les roues."""
        g = self.game
        rc = g.raycasting
        gm = g.map
        surf = pg.Surface((w, h))
        hor = int(h * 0.42)
        focal = (w / 2) / math.tan(fov / 2)          # projection réelle : tailles cohérentes avec la distance
        eye = 0.62
        # ciel : bande du ciel du niveau, prise dans la bonne direction
        orr = g.object_renderer
        sky = getattr(orr, '_sky_red', None)
        if sky is not None:
            sw = max(8, int(WIDTH * 2 * fov / math.tau))
            off = int((center / math.tau) * WIDTH * 2) % WIDTH
            strip = pg.Surface((sw, 60))
            sh = sky.get_height()
            strip.blit(sky, (-off, -(sh - 60)))
            strip.blit(sky, (WIDTH - off, -(sh - 60)))
            surf.blit(pg.transform.scale(strip, (w, hor)), (0, 0))
        else:
            surf.fill(gm.cfg.get('fog', (120, 100, 80)), (0, 0, w, hor))
        # sol : rides de sable qui défilent avec la distance parcourue
        base = np.array(gm.cfg.get('floor', (200, 165, 115)), np.float32)
        fog = np.array(gm.cfg.get('fog', (190, 150, 105)), np.float32)
        for y in range(hor + 1, h):
            d = focal * eye / (y - hor)
            k = 0.86 + 0.1 * math.sin(d * 2.2 + self.odo * 2.2) + 0.04 * math.sin(d * 7 + self.odo * 7)
            col = base * k * (1 - min(0.8, d / 22)) + fog * min(0.8, d / 22)
            surf.fill(col.clip(0, 255).astype(int).tolist(), (0, y, w, 1))
        # murs : petit lancer de rayons (pas fixe) vers l'arrière
        n = max(8, w // 3)
        grid = getattr(rc, 'grid', None)
        if grid is not None:
            angs = center + np.linspace(fov / 2, -fov / 2, n)
            T = np.arange(0.4, 26.0, 0.14, dtype=np.float32)
            xs = self.x + np.cos(angs)[:, None] * T[None, :]
            ys = self.y + np.sin(angs)[:, None] * T[None, :]
            gx = np.clip(xs.astype(np.int32) + 1, 0, grid.shape[1] - 1)
            gy = np.clip(ys.astype(np.int32) + 1, 0, grid.shape[0] - 1)
            cells = grid[gy, gx]
            hit = cells != 0
            any_hit = hit.any(axis=1)
            idx = hit.argmax(axis=1)
            cw = w / n
            for i in np.nonzero(any_hit)[0]:
                j = idx[i]
                dist = float(T[j]) * math.cos(float(angs[i]) - center)
                code = int(cells[i, j])
                fx, fy = xs[i, j] % 1.0, ys[i, j] % 1.0
                side = 0.78 if min(fx, 1 - fx) < min(fy, 1 - fy) else 1.0
                f = min(0.85, dist / 24)
                col = self.wall_rgb(code) * side * (1 - f) + fog * f
                dist = max(0.3, dist)
                bot = hor + focal * eye / dist
                top = bot - focal * 2.2 / dist
                surf.fill(col.clip(0, 255).astype(int).tolist(), (int(i * cw), int(top), int(cw) + 1, int(bot - top) + 1))
        # monstres qui suivent
        for npc in g.object_handler.npc_list:
            if not npc.alive:
                continue
            dx, dy = npc.x - self.x, npc.y - self.y
            dist = math.hypot(dx, dy)
            if dist < 0.6 or dist > 22:
                continue
            da = (math.atan2(dy, dx) - center + math.pi) % math.tau - math.pi
            if abs(da) > fov / 2:
                continue
            img = getattr(npc, 'image', None)
            if img is None:
                continue
            ph = max(2, int(focal * 0.85 * getattr(npc, 'SPRITE_SCALE', 0.7) / 0.7 / dist))
            pw = max(1, int(ph * img.get_width() / img.get_height()))
            if ph > h * 3:
                continue
            sx = int(w / 2 + math.tan(da) * focal)
            spr = pg.transform.scale(img, (pw, ph))
            surf.blit(spr, (sx - pw // 2, int(hor + focal * eye / dist) - ph))
        # sable soulevé par les roues
        sp = abs(self.speed) / MAX_SPEED
        if sp > 0.15:
            dust = pg.Surface((w, h), pg.SRCALPHA)
            t = pg.time.get_ticks()
            for i in range(5):
                k = (t / 420 + i * 0.37) % 1.0             # chaque bouffée grossit en s'éloignant puis s'efface
                r = int(h * (0.12 + 0.3 * k))
                x = int(w * (0.5 + 0.4 * math.sin(i * 2.1 + t * 0.002)))
                pg.draw.circle(dust, (215, 190, 150, int(42 * sp * (1 - k))), (x, h - r // 2), r)
            surf.blit(dust, (0, 0))
        return pg.transform.flip(surf, True, False)

    # ------------------------------------------------------------ affichage
    def draw_cockpit(self, screen):
        ck = self.cockpit()
        k = -1 if self.steer < -0.35 else (1 if self.steer > 0.35 else 0)
        img = ck['imgs'][k]
        t = pg.time.get_ticks()
        shake = abs(self.speed) / MAX_SPEED
        bob = int(self.susp * 9 + math.sin(t * 0.05) * shake * 1.5)
        oy = COCKPIT_DROP - COCKPIT_PAD + bob
        # rétroviseurs : vue arrière recalculée une image sur deux
        self._mirror_frame += 1
        for i, m in enumerate(ck['mirrors']):
            if self._mirror_imgs[i] is None or self._mirror_frame % 2 == i % 2:
                r = m['rect']
                view = self.render_mirror(r.w, r.h, self.heading + math.pi + m['ang'], m['fov'])
                view = view.convert_alpha()
                view.blit(m['mask'], (0, 0), special_flags=pg.BLEND_RGBA_MIN)
                glare = pg.Surface(r.size, pg.SRCALPHA)
                pg.draw.polygon(glare, (255, 255, 255, 34), [(r.w * 0.15, 0), (r.w * 0.32, 0), (r.w * 0.12, r.h), (0, r.h)])
                glare.blit(m['mask'], (0, 0), special_flags=pg.BLEND_RGBA_MIN)
                view.blit(glare, (0, 0))
                self._mirror_imgs[i] = view
        screen.fill((34, 33, 30), (0, 0, WIDTH, oy + 6))          # pavillon de la cabine
        screen.blit(img, (0, oy))
        for i, m in enumerate(ck['mirrors']):
            screen.blit(self._mirror_imgs[i], (m['rect'].x, m['rect'].y + oy))

    def draw_hud(self, screen, font):
        """Compteur de vitesse, rappel des commandes."""
        k = abs(self.speed) / MAX_SPEED
        if self.inside:
            # vitesse affichée sur l'écran de l'autoradio (lueur verte), tressaute avec l'habitacle
            sx, sy = WIDTH / 669, (HEIGHT + 2 * COCKPIT_PAD) / 373
            oy = COCKPIT_DROP - COCKPIT_PAD + int(self.susp * 9)
            lcd = pg.Rect(int(426 * sx), int(213 * sy) + oy, int(62 * sx), int(15 * sy))
            pg.draw.rect(screen, (8, 26, 14), lcd)
            pg.draw.rect(screen, (40, 90, 50), lcd, 1)
            t = font.render(f"{int(k * 120):3d} KM/H", True, (110, 255, 140))
            screen.blit(t, t.get_rect(center=lcd.center))
            h = font.render("ZQSD : CONDUIRE    C : VUE    E : DESCENDRE", True, (255, 220, 140))
            screen.blit(h, h.get_rect(center=(HALF_WIDTH, HEIGHT - 14)))
            return
        cx, cy, R = WIDTH - 110, HEIGHT - 170, 52
        pg.draw.circle(screen, (10, 14, 18), (cx, cy), R + 6)
        pg.draw.circle(screen, (80, 220, 255), (cx, cy), R + 6, 2)
        for i in range(9):
            a = math.radians(220 - i * 32.5)
            pg.draw.line(screen, (150, 200, 220), (cx + math.cos(a) * (R - 4), cy - math.sin(a) * (R - 4)),
                         (cx + math.cos(a) * (R - 12), cy - math.sin(a) * (R - 12)), 2)
        a = math.radians(220 - k * 260)
        pg.draw.line(screen, (255, 80, 50), (cx, cy), (cx + math.cos(a) * (R - 8), cy - math.sin(a) * (R - 8)), 3)
        pg.draw.circle(screen, (200, 200, 200), (cx, cy), 4)
        t = font.render(f"{int(k * 120):3d} km/h", True, (235, 250, 255))
        screen.blit(t, t.get_rect(center=(cx, cy + 28)))
        h = font.render("ZQSD : CONDUIRE    C : VUE    E : DESCENDRE", True, (255, 220, 140))
        screen.blit(h, h.get_rect(center=(HALF_WIDTH, HEIGHT - 120)))
