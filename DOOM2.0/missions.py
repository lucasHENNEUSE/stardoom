"""Missions des niveaux (liste d'objectifs à cocher) et dangers d'environnement.

Missions (cfg['missions']) : liste de dicts
    id, text, kind, ... (+ needs: ids des missions à accomplir avant, opens: groupe de herses à ouvrir)
    kind 'levers'  : groups = groupes de leviers à activer
    kind 'targets' : targets = ids d'objets de mission (maintenir E : colmater, poser une charge, console)
    kind 'collect' : items = ids d'objets à ramasser
    kind 'rescue'  : hostages = ids des prisonniers à libérer
    kind 'kill_all': tuer tous les ennemis du niveau
    kind 'reach'   : zone = (x0, y0, x1, y1) à atteindre
    kind 'escape'  : zone + time : un compte à rebours démarre, il faut atteindre la zone avant la fin

Dangers : cfg['vacuum'] (zones dépressurisées : oxygène), cfg['cold'] (froid : chaleur des braseros).
"""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, RES


def in_rect(cell, rect):
    x0, y0, x1, y1 = rect
    return x0 <= cell[0] <= x1 and y0 <= cell[1] <= y1


class Missions:
    def __init__(self, game):
        self.game = game
        self.font = pg.font.SysFont('dejavusansmono,consolas,couriernew,monospace', 13, bold=True)
        self.done_levels = set()

    # ------------------------------------------------------------ état
    def list(self):
        return self.game.map.cfg.get('missions', [])

    @property
    def progress(self):
        return self.game.map.progress

    def is_done(self, m):
        return 'm:' + m['id'] in self.progress

    def available(self, m):
        return all('m:' + n in self.progress for n in m.get('needs', []))

    def counts(self, m):
        p = self.progress
        k = m['kind']
        if k == 'levers':
            return sum(g in p for g in m['groups']), len(m['groups'])
        if k == 'targets':
            return sum('o:' + t in p for t in m['targets']), len(m['targets'])
        if k == 'collect':
            return sum('c:' + c in p for c in m['items']), len(m['items'])
        if k == 'rescue':
            return sum('h:' + h in p for h in m['hostages']), len(m['hostages'])
        if k == 'kill_all':
            n = self.game.object_handler.alive_count()
            return (1, 1) if n == 0 else (0, 1)
        return None

    def condition(self, m):
        k = m['kind']
        if k in ('levers', 'targets', 'collect', 'rescue', 'kill_all'):
            a, b = self.counts(m)
            return a >= b
        cell = self.game.player.map_pos
        if k == 'switch':
            return 's:exit' in self.progress
        if k == 'reach':
            return in_rect(cell, m['zone'])
        if k == 'escape':
            hz = self.game.hazards
            if hz.countdown_end is None:
                hz.start_countdown(m['time'])
            return in_rect(cell, m['zone'])
        return False

    def current(self):
        for m in self.list():
            if not self.is_done(m) and self.available(m):
                return m
        return None

    # ------------------------------------------------------------ boucle
    def check(self):
        ms = self.list()
        if not ms:
            return
        g = self.game
        for m in ms:
            if self.is_done(m) or not self.available(m):
                continue
            if self.condition(m):
                self.complete(m)
        lvl = g.current_level
        from map import LEVEL_NEXT
        if lvl not in LEVEL_NEXT:              # étage intermédiaire (ex. rez-de-chaussée de l'asile) : pas de fin
            return
        if all(self.is_done(m) for m in ms) and lvl not in self.done_levels:
            net = getattr(g, 'net', None)
            if net is not None and not net.gate():      # coop : le coéquipier doit être là
                return
            self.done_levels.add(lvl)
            g.complete_level(lvl)

    def complete(self, m):
        g = self.game
        self.progress.add('m:' + m['id'])
        g.sound.door.play()
        g.object_renderer.notify("OBJECTIF ACCOMPLI : " + m.get('short', m['text']).upper()[:52], (120, 255, 160),
                                 big=True)
        if m.get('opens'):
            g.map.open_group(m['opens'])
        if m['kind'] == 'escape':
            g.hazards.stop_countdown()
        g.checkpoint()

    def label(self, m):
        c = self.counts(m)
        return m['text'] + (f"  ({c[0]}/{c[1]})" if c and c[1] > 1 else "")

    # ------------------------------------------------------------ marqueur d'objectif
    def target(self):
        m = self.current()
        if m is None:
            return None
        g = self.game
        p = g.player
        oh = g.object_handler
        k = m['kind']
        pts = []
        if k == 'levers':
            pts = [(x + 0.5, y + 0.5) for (x, y), grp in g.map.levers.items() if grp in m['groups']
                   and grp not in self.progress]
        elif k == 'targets':
            pts = [(s.x, s.y) for oid, s in oh.objectives.items() if oid in m['targets'] and not s.done]
        elif k == 'collect':
            pts = [(s.x, s.y) for s in oh.collectibles if s.cid in m['items'] and not s.picked_up]
        elif k == 'rescue':
            pts = [(h.x, h.y) for h in oh.hostages if h.hid in m['hostages'] and not h.freed]
        elif k == 'kill_all':
            pts = [(n.x, n.y) for n in oh.npc_list if n.alive]
        elif k == 'switch':
            pts = [m['pos']]
        elif k in ('reach', 'escape'):
            x0, y0, x1, y1 = m['zone']
            pts = [((x0 + x1) / 2 + 0.5, (y0 + y1) / 2 + 0.5)]
        if not pts:
            return None
        x, y = min(pts, key=lambda q: (q[0] - p.x) ** 2 + (q[1] - p.y) ** 2)
        return x, y, m.get('marker', 'OBJECTIF')

    # ------------------------------------------------------------ HUD : liste des missions
    def draw(self, screen):
        ms = self.list()
        if not ms:
            return
        x, y = 16, 64
        h = 8 + 17 * len(ms)
        panel = pg.Surface((326, h), pg.SRCALPHA)
        panel.fill((4, 18, 26, 150))
        screen.blit(panel, (x - 4, y - 4))
        for m in ms:
            done = self.is_done(m)
            avail = self.available(m)
            col = (110, 230, 140) if done else ((235, 250, 255) if avail else (110, 130, 140))
            box = '[X]' if done else '[ ]'
            txt = f"{box} {m.get('short', m['text'])}"
            c = self.counts(m)
            if c and c[1] > 1:
                txt += f"  {c[0]}/{c[1]}"
            t = self.font.render(txt.upper()[:40], True, col)
            screen.blit(t, (x, y))
            y += 17


class Hazards:
    """Oxygène (zones dépressurisées), froid (loin des braseros), compte à rebours d'évacuation."""

    def __init__(self, game):
        self.game = game
        self.font = pg.font.SysFont('dejavusansmono,consolas,couriernew,monospace', 14, bold=True)
        self.big = pg.font.SysFont('Arial', 40, bold=True)
        self.frost = self._make_frost()
        self.channels = {}
        self.reset()

    def reset(self):
        self.o2 = 100.0
        self.temp = 100.0
        self.countdown_end = None
        self.countdown_len = 0
        self.last_hurt = 0
        self.in_vacuum = False
        self.warm = False
        self.gust = 0.0                 # force de la rafale de vent glacé en cours (0..1)
        self.gust_t0 = None
        self.gust_next = pg.time.get_ticks() + 6000
        self.gust_dir = 1
        self.breath_t = 0
        if hasattr(self.game, 'object_renderer'):
            self.game.object_renderer.wind = 0.0
        for ch in self.channels.values():
            if ch:
                ch.stop()
        self.channels = {}

    @staticmethod
    def _make_frost():
        s = pg.Surface(RES, pg.SRCALPHA)
        r = random.Random(4)
        for i in range(70):
            k = i / 70
            pg.draw.rect(s, (220, 240, 255, int(150 * (1 - k) ** 2)),
                         (int(k * WIDTH * 0.2), int(k * HEIGHT * 0.2), int(WIDTH * (1 - 0.4 * k)), int(HEIGHT * (1 - 0.4 * k))), 5)
        for _ in range(300):                                    # cristaux de givre sur la visière
            x = r.choice([r.randint(0, 160), r.randint(WIDTH - 160, WIDTH)])
            y = r.randint(0, HEIGHT)
            L = r.randint(4, 14)
            a = r.uniform(0, math.tau)
            pg.draw.line(s, (235, 248, 255, 140), (x, y), (x + math.cos(a) * L, y + math.sin(a) * L), 1)
        return s

    # ------------------------------------------------------------ compte à rebours
    def start_countdown(self, seconds):
        self.countdown_len = seconds
        self.countdown_end = pg.time.get_ticks() + seconds * 1000
        self.game.object_renderer.notify("AUTODESTRUCTION ENGAGEE : EVACUE !", (255, 60, 40), big=True)

    def stop_countdown(self):
        self.countdown_end = None
        self.loop('alarm', None)

    def on_respawn(self):
        """Après une mort pendant l'évacuation, le compte à rebours repart du début."""
        restart = self.countdown_end is not None
        self.o2 = self.temp = 100.0
        if restart:
            self.countdown_end = pg.time.get_ticks() + self.countdown_len * 1000

    # ------------------------------------------------------------ sons en boucle
    def loop(self, name, volume):
        snd = getattr(self.game.sound, name, None)
        ch = self.channels.get(name)
        if volume is None or snd is None:
            if ch:
                ch.fadeout(300)
            self.channels.pop(name, None)
            return
        if ch is None or not ch.get_busy():
            try:
                ch = snd.play(-1, fade_ms=300)
            except Exception:
                ch = None
            self.channels[name] = ch
        if ch:
            ch.set_volume(volume)

    def hurt(self, amount, text, color):
        now = pg.time.get_ticks()
        if now - self.last_hurt > 650:
            self.last_hurt = now
            self.game.player.get_damage(amount)
            self.game.object_renderer.notify(text, color)

    # ------------------------------------------------------------ boucle
    def update(self, dt):
        g = self.game
        cfg = g.map.cfg
        p = g.player
        cell = p.map_pos
        prog = g.map.progress
        amb = g.sound.ambience_level()
        oh = g.object_handler
        # --- oxygène
        vac = cfg.get('vacuum')
        if vac:
            was = self.in_vacuum
            leaks = [1.0 - g.map.breach_prog.get(sid, 0.0) for sid, r in vac.items()
                     if in_rect(cell, r) and 'o:' + sid not in prog]
            self.in_vacuum = bool(leaks)
            leak = max(leaks) if leaks else 0.0
            if self.in_vacuum and not was:
                g.object_renderer.notify("DEPRESSURISATION : OXYGENE LIMITE !", (120, 200, 255), big=True)
            if self.in_vacuum:
                self.o2 = max(0.0, self.o2 - dt * 0.0042 * (0.25 + 0.75 * leak))
            else:
                self.o2 = min(100.0, self.o2 + dt * 0.012)
            for st in oh.o2_stations:
                if math.hypot(p.x - st.x, p.y - st.y) < 1.4:
                    self.o2 = min(100.0, self.o2 + dt * 0.09)
            self.loop('vacuum', 0.5 * amb * (0.2 + 0.8 * leak) if self.in_vacuum else None)
            if self.o2 <= 0:
                self.hurt(7, "ASPHYXIE ! TROUVE UNE BORNE O2", (120, 200, 255))
        # --- froid
        cold = cfg.get('cold')
        if cold:
            self.warm = any(math.hypot(p.x - b.x, p.y - b.y) < 2.6 for b in oh.heaters) or \
                any(in_rect(cell, r) for r in cfg.get('warm', []))
            self.update_gusts(dt)
            if self.warm:
                self.temp = min(100.0, self.temp + dt * 0.03)
            else:
                self.temp = max(0.0, self.temp - dt * cold.get('rate', 0.0028) * (1 + 2.5 * self.gust))
            self.loop('wind', min(1.0, (0.4 + 0.6 * self.gust) * amb))
        elif cfg.get('gusts'):                                   # tempête de sable (sans froid)
            self.update_gusts(dt)
            self.loop('wind', min(1.0, (0.3 + 0.7 * self.gust) * amb))
            if self.temp <= 0:
                self.hurt(6, "HYPOTHERMIE ! RECHAUFFE-TOI PRES D'UN BRASERO", (200, 230, 255))
        # --- compte à rebours
        if self.countdown_end is not None:
            left = self.countdown_end - pg.time.get_ticks()
            self.loop('alarm', 0.4 * g.sound.sfx_level())
            if left <= 0 and p.health > 0:
                self.countdown_end = pg.time.get_ticks() + self.countdown_len * 1000
                g.sound.boom.play()
                g.raycasting.add_shake(16)
                g.object_renderer.notify("LE VAISSEAU A EXPLOSE...", (255, 60, 30), big=True)
                p.armor = 0
                p.get_damage(9999)

    def update_gusts(self, dt):
        """Rafales de vent glacé : la neige file à l'horizontale, le froid mord, le joueur est poussé."""
        g = self.game
        cfg = g.map.cfg.get('gusts')
        r = g.object_renderer
        if not cfg:
            self.gust = 0.0
            r.wind = 0.0
            return
        now = pg.time.get_ticks()
        if self.gust_t0 is None and now > self.gust_next:
            self.gust_t0 = now
            self.gust_dir = random.choice((-1, 1))
            snd = getattr(g.sound, 'gust', None)
            if snd:
                ch = snd.play()
                if ch:
                    ch.set_volume(0.8 * g.sound.ambience_level())
            r.notify("TEMPETE DE SABLE !" if not g.map.cfg.get('cold') else "RAFALE DE VENT GLACE !", (200, 230, 255))
        if self.gust_t0 is not None:
            k = (now - self.gust_t0) / cfg['dur']
            if k >= 1:
                self.gust_t0 = None
                self.gust = 0.0
                self.gust_next = now + random.randint(*cfg['every'])
            else:
                self.gust = math.sin(math.pi * k) ** 1.3
        shelter = 0.25 if self.warm else 1.0                    # à l'abri, la rafale est atténuée
        if g.map.is_indoor(g.player.x, g.player.y):
            shelter = 0.0                                       # dans un bâtiment : aucun vent
        self.shelter = shelter
        if getattr(g, 'elevator', None) or g.map.cabin_mask is not None and g.map.cell_roofed(g.player.x, g.player.y) \
                and g.map.cabin_mask[int(g.player.y) * g.map.cols + int(g.player.x)]:
            shelter = 0.0                                       # cabine fermée : aucun vent
        r.wind = self.gust * self.gust_dir * shelter
        if self.gust > 0.05:
            p = g.player
            ang = p.angle + math.pi / 2 * self.gust_dir         # le vent souffle de côté
            push = 0.0011 * self.gust * shelter * dt
            p.check_wall_collision(math.cos(ang) * push, math.sin(ang) * push)
            g.raycasting.shake = max(g.raycasting.shake, 2.0 * self.gust * shelter)

    def draw_cold(self, screen, now, sand=False):
        """Givre, voile blanc et neige qui fouette la visière pendant les rafales ; buée de la respiration."""
        gust = self.gust * getattr(self, 'shelter', 0.25 if self.warm else 1.0)
        if gust > 0.03:
            veil = pg.Surface(RES, pg.SRCALPHA)
            veil.fill((210, 170, 120, int(110 * gust)) if sand else (225, 235, 245, int(90 * gust)))
            screen.blit(veil, (0, 0))
            rng = random.Random(now // 30)
            d = self.gust_dir
            for _ in range(int(70 * gust)):                     # flocons qui fouettent la visière
                x = rng.uniform(0, WIDTH)
                y = rng.uniform(0, HEIGHT)
                L = rng.uniform(20, 70) * gust
                c = rng.randint(200, 255)
                col = (c, int(c * 0.78), int(c * 0.5)) if sand else (c, c, 255)
                pg.draw.line(screen, col, (x, y), (x + d * L, y + L * 0.18), rng.choice((1, 1, 2)))
        if sand:
            return
        # buée de respiration : une bouffée blanche monte devant la visière toutes les 3,2 s
        cycle = (now % 3200) / 3200
        if cycle < 0.35:
            k = cycle / 0.35
            strength = 0.5 + 0.5 * (1 - self.temp / 100)
            a = int(110 * strength * math.sin(math.pi * k))
            if a > 3:
                if not hasattr(self, '_breath'):
                    b = pg.Surface((420, 200), pg.SRCALPHA)
                    for i in range(40, 0, -1):
                        pg.draw.ellipse(b, (235, 242, 250, int(6 * (1 - i / 40) * 9)),
                                        (210 - i * 5, 100 - i * 2.3, i * 10, i * 4.6))
                    self._breath = b
                img = self._breath
                img.set_alpha(a)
                w = int(420 * (0.7 + 0.5 * k))
                h = int(200 * (0.7 + 0.5 * k))
                im2 = pg.transform.smoothscale(img, (w, h))
                screen.blit(im2, (HALF_WIDTH - w // 2, int(HEIGHT - 150 - 90 * k - h / 2)))

    # ------------------------------------------------------------ rendu
    def bar(self, screen, x, y, label, value, color):
        screen.blit(self.font.render(label, True, color), (x, y - 16))
        pg.draw.rect(screen, (20, 30, 40), (x, y, 160, 9))
        c = color if value > 25 or (pg.time.get_ticks() // 250) % 2 else (255, 60, 60)
        pg.draw.rect(screen, c, (x, y, int(160 * value / 100), 9))

    def draw(self, screen):
        g = self.game
        cfg = g.map.cfg
        now = pg.time.get_ticks()
        x = HALF_WIDTH - 80
        y = HEIGHT - 128
        if cfg.get('vacuum'):
            if self.o2 < 100 or self.in_vacuum:
                self.bar(screen, x, y, "OXYGENE" + ("  (VIDE !)" if self.in_vacuum else ""), self.o2, (120, 200, 255))
                y -= 30
            if self.o2 < 35:
                v = pg.Surface(RES, pg.SRCALPHA)
                v.fill((0, 10, 40, int((35 - self.o2) * 4 * (0.6 + 0.4 * math.sin(now * 0.006)))))
                screen.blit(v, (0, 0))
        if cfg.get('gusts') and not cfg.get('cold'):
            self.draw_cold(screen, now, sand=True)
        if cfg.get('cold'):
            self.draw_cold(screen, now)
            self.bar(screen, x, y, "TEMPERATURE" + ("  (CHALEUR)" if self.warm else ""), self.temp, (200, 230, 255))
            if self.temp < 70:
                self.frost.set_alpha(int(min(255, (70 - self.temp) * 3.6)))
                screen.blit(self.frost, (0, 0))
        if self.countdown_end is not None:
            left = max(0, self.countdown_end - now) // 1000
            pulse = pg.Surface(RES, pg.SRCALPHA)
            pulse.fill((255, 0, 0, int(40 + 35 * math.sin(now * 0.012))))
            screen.blit(pulse, (0, 0))
            t = self.big.render(f"EVACUATION  {left // 60:02d}:{left % 60:02d}", True, (255, 70, 50))
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, 140)))
        # action en cours (maintenir E)
        act = g.object_renderer.action_progress
        if act:
            label, frac = act
            w = 260
            bx, by = HALF_WIDTH - w // 2, int(HEIGHT * 0.6)
            pg.draw.rect(screen, (10, 20, 26), (bx - 4, by - 4, w + 8, 22))
            pg.draw.rect(screen, (90, 220, 255), (bx, by, int(w * frac), 14))
            t = self.font.render(label, True, (235, 250, 255))
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, by - 14)))
