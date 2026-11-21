"""Sas de décompression (épave du Léviathan).

Un sas = une petite pièce entre une porte intérieure et une porte extérieure (vers le vide spatial).
On entre : la porte se referme derrière soi, gyrophare rouge, la pression chute (ou remonte), puis
la lumière passe au vert et l'autre porte s'ouvre. Le panneau du sas indique qu'on va sortir dans l'espace.
"""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, RES

CYCLE = 4800          # durée du cycle (ms)


class Airlocks:
    def __init__(self, game):
        self.game = game
        self.state = {}           # (niveau, i) -> dict(phase, t0, dir)
        self.alarm_ch = None

    # ------------------------------------------------------------ outils
    def items(self):
        g = self.game
        for i, a in enumerate(g.map.cfg.get('airlocks', [])):
            yield (g.current_level, i), a

    def st(self, key):
        return self.state.setdefault(key, {'phase': 'idle', 't0': 0, 'dir': 'out', 'done_door': None})

    @staticmethod
    def inside(a, x, y):
        x0, y0, x1, y1 = a['zone']
        return x0 <= x < x1 + 1 and y0 <= y < y1 + 1

    def door_state(self, pos):
        return self.game.map.doors.get(tuple(pos), {}).get('state')

    def current(self):
        p = self.game.player
        for key, a in self.items():
            if self.inside(a, p.x, p.y):
                return key, a
        return None, None

    def sign_state(self):
        """Couleur du panneau (celui du sas où l'on se trouve, sinon vert si une porte est ouverte)."""
        key, a = self.current()
        if a is None:
            return 'red'
        s = self.st(key)
        return 'red' if s['phase'] == 'cycle' else 'green'

    # ------------------------------------------------------------ portes
    def door_request(self, pos):
        """Le joueur appuie sur E devant une porte. Renvoie None si ce n'est pas une porte de sas,
        sinon True (géré) après avoir éventuellement lancé un cycle ou refusé."""
        g = self.game
        p = g.player
        for key, a in self.items():
            if tuple(pos) not in (tuple(a['inner']), tuple(a['outer'])):
                continue
            s = self.st(key)
            r = g.object_renderer
            if s['phase'] == 'cycle':
                r.notify("SAS EN COURS DE CYCLE : PATIENTE", (255, 120, 80))
                g.sound.clunk.play()
                return True
            if self.inside(a, p.x, p.y):                 # depuis le sas : on relance un cycle vers cette porte
                self.start(key, a, 'out' if tuple(pos) == tuple(a['outer']) else 'in')
                return True
            other = a['outer'] if tuple(pos) == tuple(a['inner']) else a['inner']
            if self.door_state(other) != 'closed':
                r.notify("SAS : L'AUTRE PORTE EST OUVERTE", (255, 120, 80))
                g.sound.clunk.play()
                return True
            if g.map.open_door(tuple(pos)):
                g.sound.door.play()
            return True
        return None

    def prompt(self, pos):
        for key, a in self.items():
            if tuple(pos) in (tuple(a['inner']), tuple(a['outer'])):
                s = self.st(key)
                if s['phase'] == 'cycle':
                    return "SAS : CYCLE EN COURS"
                if self.door_state(pos) == 'closed':
                    out = tuple(pos) == tuple(a['outer'])
                    if self.inside(a, self.game.player.x, self.game.player.y):
                        return "[E] SAS : " + ("DECOMPRESSER ET SORTIR DANS L'ESPACE" if out else "REPRESSURISER ET RENTRER")
                    return "[E] OUVRIR LE SAS"
                return None
        return False

    # ------------------------------------------------------------ cycle
    def start(self, key, a, direction):
        g = self.game
        s = self.st(key)
        s.update(phase='cycle', t0=pg.time.get_ticks(), dir=direction)
        g.map.close_door(tuple(a['inner']))
        g.map.close_door(tuple(a['outer']))
        g.sound.door.play()
        g.sound.clunk.play()
        txt = "DECOMPRESSION DU SAS - SORTIE DANS L'ESPACE" if direction == 'out' else "REPRESSURISATION DU SAS"
        g.object_renderer.notify(txt, (255, 90, 70), big=True)
        snd = getattr(g.sound, 'alarm', None)
        if snd is not None:
            self.alarm_ch = snd.play(-1)
            if self.alarm_ch:
                self.alarm_ch.set_volume(0.35 * g.sound.sfx_level())
        hiss = getattr(g.sound, 'vacuum', None) or getattr(g.sound, 'hiss', None)
        if hiss is not None:
            ch = hiss.play()
            if ch:
                ch.set_volume(0.7 * g.sound.sfx_level())

    def space_fx(self):
        """Dehors, sur la coque : débris et cristaux de glace qui dérivent en apesanteur autour du joueur,
        étincelles qui jaillissent des câbles arrachés de la coque."""
        g = self.game
        gm = g.map
        p = g.player
        if not gm.void or gm.is_indoor(p.x, p.y):
            return
        cell = (int(p.x), int(p.y))
        outside = any(x0 <= cell[0] <= x1 and y0 <= cell[1] <= y1
                      for k, (x0, y0, x1, y1) in gm.cfg.get('vacuum', {}).items() if k.startswith('coque'))
        if not outside:
            return
        r = g.object_renderer
        if random.random() < 0.5:
            a = random.uniform(0, math.tau)
            d = random.uniform(1.5, 7)
            r._add(p.x + math.cos(a) * d, p.y + math.sin(a) * d, random.uniform(0.1, 1.6),
                   random.uniform(-0.0003, 0.0003), random.uniform(-0.0003, 0.0003), random.uniform(-0.0001, 0.0001),
                   random.uniform(2500, 5000), random.uniform(0.006, 0.02),
                   random.choice(((150, 150, 160), (90, 92, 100), (200, 220, 240), (120, 100, 80))), 'float')
        if random.random() < 0.02:
            a = random.uniform(0, math.tau)
            x, y = p.x + math.cos(a) * random.uniform(2, 6), p.y + math.sin(a) * random.uniform(2, 6)
            if (int(x), int(y)) not in gm.void:
                r.spawn_sparks(x, y, 0.05, random.uniform(0, math.tau), blue=True)

    def update(self, dt):
        g = self.game
        self.space_fx()
        if not g.map.cfg.get('airlocks'):
            return
        p = g.player
        now = pg.time.get_ticks()
        r = g.object_renderer
        for key, a in self.items():
            s = self.st(key)
            ins = self.inside(a, p.x, p.y)
            if s['phase'] == 'idle' and ins:
                inner_open = self.door_state(a['inner']) != 'closed'
                outer_open = self.door_state(a['outer']) != 'closed'
                if inner_open and not outer_open:
                    self.start(key, a, 'out')
                elif outer_open and not inner_open:
                    self.start(key, a, 'in')
                else:
                    s['phase'] = 'ready'
            elif s['phase'] in ('ready', 'done') and not ins:
                s['phase'] = 'idle'
            elif s['phase'] == 'cycle':
                k = (now - s['t0']) / CYCLE
                x0, y0, x1, y1 = a['zone']
                if random.random() < 0.6:                      # brume aspirée vers la porte extérieure
                    ox, oy = a['outer']
                    sx, sy = random.uniform(x0, x1 + 1), random.uniform(y0, y1 + 1)
                    dx, dy = ox + 0.5 - sx, oy + 0.5 - sy
                    d = max(0.3, math.hypot(dx, dy))
                    sp = 0.0016 if s['dir'] == 'out' else -0.0010
                    r._add(sx, sy, random.uniform(0.1, 0.9), dx / d * sp, dy / d * sp, 0.0, 900, 0.02,
                           (220, 230, 240), 'spark')
                if random.random() < 0.08:
                    r.spawn_smoke(random.uniform(x0, x1 + 1), random.uniform(y0, y1 + 1), 0.9, 1, size=(0.2, 0.4),
                                  life=(700, 1200), color=(200, 210, 220), rise=-0.0003, spread=0.2)
                g.raycasting.shake = max(g.raycasting.shake, 0.8)
                if k >= 1.0:
                    s['phase'] = 'done'
                    door = a['outer'] if s['dir'] == 'out' else a['inner']
                    g.map.open_door(tuple(door))
                    g.sound.door.play()
                    g.sound.clunk.play()
                    if self.alarm_ch:
                        self.alarm_ch.fadeout(300)
                        self.alarm_ch = None
                    if getattr(g.sound, 'beep', None):
                        g.sound.beep.play()
                    g.object_renderer.notify("SAS OUVERT : BONNE CHANCE DANS LE VIDE" if s['dir'] == 'out'
                                             else "PRESSION RETABLIE", (90, 255, 130), big=True)
                    g.checkpoint()

    # ------------------------------------------------------------ affichage
    def draw(self, screen):
        key, a = self.current()
        if a is None:
            return
        s = self.st(key)
        now = pg.time.get_ticks()
        if s['phase'] == 'cycle':
            k = min(1.0, (now - s['t0']) / CYCLE)
            beacon = 0.5 + 0.5 * math.sin(now * 0.012)          # gyrophare qui tourne
            tint = pg.Surface(RES, pg.SRCALPHA)
            tint.fill((200, 20, 10, int(40 + 50 * beacon)))
            screen.blit(tint, (0, 0))
            pressure = (1 - k) if s['dir'] == 'out' else k
            col = (255, 90, 70)
            title = "DECOMPRESSION - SORTIE DANS L'ESPACE" if s['dir'] == 'out' else "REPRESSURISATION"
        else:
            tint = pg.Surface(RES, pg.SRCALPHA)
            tint.fill((20, 200, 60, 34))
            screen.blit(tint, (0, 0))
            pressure = 0.0 if s.get('dir') == 'out' and s['phase'] == 'done' else 1.0
            col = (90, 255, 130)
            title = "SAS : PRET" if s['phase'] != 'done' else ("SAS OUVERT SUR L'ESPACE" if s['dir'] == 'out'
                                                                else "SAS OUVERT SUR LA STATION")
        f = self.game.object_renderer.font_mono
        panel = pg.Surface((380, 70), pg.SRCALPHA)
        panel.fill((10, 6, 6, 190))
        pg.draw.rect(panel, col, panel.get_rect(), 2)
        panel.blit(f.render(title, True, col), (12, 8))
        panel.blit(f.render("PRESSION", True, (220, 220, 220)), (12, 38))
        pg.draw.rect(panel, (40, 40, 40), (110, 40, 250, 14))
        pg.draw.rect(panel, col, (110, 40, int(250 * pressure), 14))
        panel.blit(f.render(f"{int(pressure * 101):3d}%", True, (240, 240, 240)), (300, 38))
        screen.blit(panel, (HALF_WIDTH - 190, 150))
