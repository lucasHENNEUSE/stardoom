"""Lunette du fusil de précision.

- Clic droit maintenu (fusil de précision en main) : l'arme monte à l'oeil, VRAI zoom optique
  (le champ de vision du moteur se resserre, l'image reste nette), x4 puis x8 avec la molette.
- Pas de viseur à la hanche avec cette arme : sans lunette, le tir part n'importe où.
- Réticule "high-tech" : mil-dots, télémètre (distance du mur ou de la cible visée),
  identification de la cible, cap, zoom, munitions, état de la culasse, jauge de souffle.
- La visée oscille (respiration) ; Maj = retenir son souffle (stable 4 s, puis essoufflé).
"""
import math
import sys
import os

import pygame as pg

import settings
from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, NUM_RAYS

BASE_FOV = settings.FOV
ZOOMS = (4.0, 8.0)
CYAN = (90, 230, 255)
RED = (255, 60, 50)
_GAME_DIR = os.path.dirname(os.path.abspath(settings.__file__))


def set_fov(fov):
    """Change le champ de vision de TOUS les modules du jeu (ils ont copié les constantes de settings)."""
    half = fov / 2
    delta = fov / NUM_RAYS
    sd = HALF_WIDTH / math.tan(half)
    for m in list(sys.modules.values()):
        f = getattr(m, '__file__', None)
        if not f or not hasattr(m, 'HALF_FOV'):
            continue
        if os.path.dirname(os.path.abspath(f)) != _GAME_DIR:
            continue
        m.FOV = fov
        m.HALF_FOV = half
        m.DELTA_ANGLE = delta
        m.SCREEN_DIST = sd


class Scope:
    def __init__(self, game):
        self.game = game
        self.level = 0.0            # 0 = à la hanche, 1 = oeil dans la lunette
        self.zoom_i = 0
        self.fov = BASE_FOV
        self.breath = 1.0           # réserve de souffle (Maj)
        self.holding = False
        self.gasp_until = 0
        self.t = 0.0
        self.sway_prev = (0.0, 0.0)
        self.mask = None
        self.font = None
        self.small = None
        self.target = None
        self.target_t = 0
        self.kick = 0.0

    # ------------------------------------------------------------ état
    def wanted(self):
        g = self.game
        if not hasattr(g, 'weapon') or g.weapon.current_weapon != 'sniper' or g.weapon.switch_state:
            return False
        if not g.mouse_captured or g.paused or g.dead or getattr(g, 'menu_active', False):
            return False
        if getattr(g, 'driving', None) or getattr(g, 'passenger', None) or g.holo.visible:
            return False
        ar = getattr(g, 'arena', None)
        if ar is not None and (not ar.my_alive or ar.shop_open):
            return False
        if getattr(g, 'wheel', None) is not None and g.wheel.open:
            return False
        return bool(pg.mouse.get_pressed()[2])

    def zoom(self):
        return ZOOMS[self.zoom_i]

    def sens_mult(self):
        return self.fov / BASE_FOV

    def sway_amount(self):
        """0 = parfaitement stable ; ~1 = oscillation normale ; >1 essoufflé."""
        if self.holding:
            return 0.08
        return 2.2 if pg.time.get_ticks() < self.gasp_until else 1.0

    def cycle_zoom(self, d):
        if self.level > 0.5:
            old = self.zoom_i
            self.zoom_i = max(0, min(len(ZOOMS) - 1, self.zoom_i + d))
            if old != self.zoom_i:
                snd = getattr(self.game.sound, 'zoom', None)
                if snd:
                    snd.play()
            return True
        return False

    def on_shot(self):
        self.kick = 1.0

    def reset(self):
        self.level = 0.0
        self.holding = False
        if abs(self.fov - BASE_FOV) > 1e-6:
            self.fov = BASE_FOV
            set_fov(BASE_FOV)

    # ------------------------------------------------------------ boucle
    def update(self, dt):
        g = self.game
        want = self.wanted()
        prev = self.level
        speed = dt / 170.0
        self.level = min(1.0, self.level + speed) if want else max(0.0, self.level - speed * 1.4)
        if want and prev == 0.0:
            snd = getattr(g.sound, 'zoom', None)
            if snd:
                snd.play()
        if self.level <= 0:
            self.zoom_i = 0 if not want else self.zoom_i
        e = self.level * self.level * (3 - 2 * self.level)
        fov = BASE_FOV + (BASE_FOV / self.zoom() - BASE_FOV) * e
        if abs(fov - self.fov) > 1e-5:
            self.fov = fov
            set_fov(fov)
        self.kick = max(0.0, self.kick - dt / 260)
        # souffle : Maj retient la respiration
        keys = pg.key.get_pressed()
        now = pg.time.get_ticks()
        hold = self.level > 0.9 and (keys[pg.K_LSHIFT] or keys[pg.K_RSHIFT]) and now >= self.gasp_until \
            and self.breath > 0
        self.holding = hold
        if hold:
            self.breath = max(0.0, self.breath - dt / 4000)
            if self.breath <= 0:
                self.gasp_until = now + 2500          # à bout de souffle : la visée tremble fort
                hb = getattr(g.sound, 'heartbeat', None)
                if hb:
                    hb.play()
        else:
            self.breath = min(1.0, self.breath + dt / 5000)
        # oscillation de la visée (vraie : le tir part là où pointe le réticule)
        self.t += dt / 1000
        if self.level > 0.3 and hasattr(g, 'player'):
            amp = 0.0045 * self.sway_amount() * (1 + self.zoom_i * 0.4) * (1.8 if g.player.moving else 1)
            sx = math.sin(self.t * 1.3) * amp + math.sin(self.t * 2.9) * amp * 0.35
            sy = math.sin(self.t * 1.7 + 1) * amp * 260
            px, py = self.sway_prev
            g.player.angle = (g.player.angle + sx - px) % math.tau
            g.player.pitch += sy - py
            self.sway_prev = (sx, sy)
        else:
            self.sway_prev = (0.0, 0.0)

    # ------------------------------------------------------------ cible visée
    def find_target(self):
        """Ce qu'il y a sous le réticule : (nom, distance, ennemi ?)."""
        g = self.game
        ar = getattr(g, 'arena', None)
        best = None
        if ar is not None:
            for cid, av in ar.avatars.items():
                r = ar.roster.get(cid)
                if not r or not r['alive'] or not av.visible or not av.screen_rect or not av.los:
                    continue
                x, y, w, h = av.screen_rect
                if x <= HALF_WIDTH <= x + w and y <= HALF_HEIGHT <= y + h:
                    if best is None or av.dist < best[1]:
                        best = (r['n'], av.dist, True, HALF_HEIGHT < y + h * 0.3)
        else:
            for n in g.object_handler.npc_list:
                if not n.alive or not n.visible or not n.screen_rect:
                    continue
                x, y, w, h = n.screen_rect
                if x <= HALF_WIDTH <= x + w and y <= HALF_HEIGHT <= y + h:
                    if best is None or n.dist < best[1]:
                        best = (type(n).__name__.replace('NPC', '').upper(), n.dist, True, HALF_HEIGHT < y + h * 0.32)
        return best

    def wall_distance(self):
        rc = self.game.raycasting
        try:
            return float(rc.depths[NUM_RAYS // 2])
        except Exception:
            return 0.0

    # ------------------------------------------------------------ rendu
    def build_mask(self):
        R = int(HEIGHT * 0.47)
        m = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        m.fill((0, 0, 0, 255))
        pg.draw.circle(m, (0, 0, 0, 0), (HALF_WIDTH, HALF_HEIGHT), R)
        for i in range(26):                              # assombrissement du bord de la lentille
            a = int(200 * (1 - i / 26) ** 2)
            pg.draw.circle(m, (0, 0, 0, a), (HALF_WIDTH, HALF_HEIGHT), R - i, 2)
        pg.draw.circle(m, (30, 34, 40, 255), (HALF_WIDTH, HALF_HEIGHT), R + 3, 6)     # bague métallique
        pg.draw.circle(m, (70, 78, 90, 255), (HALF_WIDTH, HALF_HEIGHT), R + 1, 1)
        self.mask = m
        self.R = R
        self.font = pg.font.SysFont('dejavusansmono,consolas,monospace', 15, bold=True)
        self.small = pg.font.SysFont('dejavusansmono,consolas,monospace', 11, bold=True)
        self.big = pg.font.SysFont('dejavusansmono,consolas,monospace', 22, bold=True)

    def draw(self, screen):
        if self.level <= 0.02:
            return
        if self.mask is None:
            self.build_mask()
        g = self.game
        now = pg.time.get_ticks()
        lv = self.level
        if lv < 0.999:                                   # l'oeil s'approche : tunnel noir qui se resserre
            veil = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            r = int(self.R + (WIDTH - self.R) * (1 - lv) ** 1.5)
            veil.fill((0, 0, 0, int(255 * min(1, lv * 1.6))))
            pg.draw.circle(veil, (0, 0, 0, 0), (HALF_WIDTH, HALF_HEIGHT), r)
            screen.blit(veil, (0, 0))
            if lv < 0.55:
                return
        ky = int(self.kick * 40)
        cx, cy = HALF_WIDTH, HALF_HEIGHT + ky
        R = self.R
        # verre teinté + reflets + lignes de balayage
        glass = pg.Surface((R * 2, R * 2), pg.SRCALPHA)
        pg.draw.circle(glass, (40, 120, 140, 26), (R, R), R)
        for yy in range(0, R * 2, 3):
            pg.draw.line(glass, (0, 20, 30, 18), (0, yy), (R * 2, yy))
        pg.draw.arc(glass, (200, 240, 255, 40), (R * 0.25, R * 0.2, R * 1.3, R * 1.3), 1.9, 2.8, 6)
        screen.blit(glass, (cx - R, cy - R))
        # réticule fin (noir) avec poteaux épais et mil-dots
        black = (8, 10, 12)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pg.draw.line(screen, black, (cx + dx * 18, cy + dy * 18), (cx + dx * (R - 60), cy + dy * (R - 60)), 2)
            pg.draw.line(screen, black, (cx + dx * (R - 60), cy + dy * (R - 60)), (cx + dx * R, cy + dy * R), 7)
            for i in range(1, 6):
                d = 18 + i * 22
                px, py = cx + dx * d, cy + dy * d
                pg.draw.circle(screen, black, (px, py), 3)
                if i % 2 == 0:
                    pg.draw.line(screen, black, (px - dy * 6, py - dx * 6), (px + dy * 6, py + dx * 6), 1)
        tgt = self.find_target()
        col = RED if tgt else CYAN
        pg.draw.circle(screen, col, (cx, cy), 2)              # point illuminé
        pg.draw.circle(screen, (*col, ), (cx, cy), 9, 1)
        # anneaux high-tech qui tournent
        hud = pg.Surface((R * 2, R * 2), pg.SRCALPHA)
        rot = now * 0.0006
        for i in range(12):
            a0 = rot + i * math.tau / 12
            pg.draw.arc(hud, (*CYAN, 120), (R * 0.32, R * 0.32, R * 1.36, R * 1.36), a0, a0 + 0.32, 2)
        for i in range(36):
            a = -rot * 0.5 + i * math.tau / 36
            r1, r2 = R * 0.9, R * (0.86 if i % 3 else 0.82)
            pg.draw.line(hud, (*CYAN, 90), (R + math.cos(a) * r1, R + math.sin(a) * r1),
                         (R + math.cos(a) * r2, R + math.sin(a) * r2), 1)
        # jauge de souffle (arc à gauche)
        b = self.breath
        bc = (120, 255, 160) if self.holding else (CYAN if now >= self.gasp_until else RED)
        pg.draw.arc(hud, (*bc, 60), (R * 0.12, R * 0.12, R * 1.76, R * 1.76), 2.4, 3.9, 6)
        pg.draw.arc(hud, (*bc, 220), (R * 0.12, R * 0.12, R * 1.76, R * 1.76), 3.9 - 1.5 * b, 3.9, 6)
        screen.blit(hud, (cx - R, cy - R))
        # crochets de verrouillage autour d'une cible
        if tgt:
            if self.target != tgt[0]:
                self.target, self.target_t = tgt[0], now
            k = max(0.0, 1 - (now - self.target_t) / 220)
            s = int(26 + 40 * k)
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                x0, y0 = cx + sx * s, cy + sy * s
                pg.draw.line(screen, RED, (x0, y0), (x0 - sx * 12, y0), 2)
                pg.draw.line(screen, RED, (x0, y0), (x0, y0 - sy * 12), 2)
        else:
            self.target = None
        # textes : distance, cible, zoom, cap, munitions, culasse
        dist = tgt[1] if tgt else self.wall_distance()
        m = dist * 2.0                                   # 1 case = 2 m
        txt = [(f"DIST {m:6.1f} m", CYAN), (f"ZOOM x{int(self.zoom())}", CYAN)]
        for i, (t, c) in enumerate(txt):
            s = self.font.render(t, True, c)
            screen.blit(s, (cx + R * 0.38, cy + R * 0.42 + i * 18))
        if tgt:
            name = self.big.render(tgt[0][:14], True, RED)
            screen.blit(name, name.get_rect(midbottom=(cx, cy - 70)))
            if tgt[3]:
                hs = self.small.render("TETE", True, RED)
                screen.blit(hs, hs.get_rect(midbottom=(cx, cy - 52)))
        heading = math.degrees(g.player.angle) % 360
        for k in range(-3, 4):
            v = (round(heading / 10) * 10 + k * 10) % 360
            off = ((v - heading + 540) % 360 - 180) * 6
            x = cx + off
            if abs(off) < R * 0.5:
                pg.draw.line(screen, CYAN, (x, cy - R + 24), (x, cy - R + (34 if v % 30 == 0 else 30)), 1)
                if v % 30 == 0:
                    lab = {0: 'E', 90: 'S', 180: 'O', 270: 'N'}.get(v, str(v))
                    t = self.small.render(lab, True, CYAN)
                    screen.blit(t, t.get_rect(midtop=(x, cy - R + 36)))
        pg.draw.polygon(screen, CYAN, [(cx, cy - R + 22), (cx - 4, cy - R + 16), (cx + 4, cy - R + 16)])
        w = g.weapon
        ammo = g.player.ammo.get('sniper', 0)
        t = self.font.render(f"MUN {ammo:02d}", True, CYAN if ammo > 2 else RED)
        screen.blit(t, (cx - R * 0.38 - t.get_width(), cy + R * 0.42))
        if w.reloading:
            t = self.font.render("CULASSE ...", True, RED if (now // 150) % 2 else CYAN)
            screen.blit(t, (cx - R * 0.38 - t.get_width(), cy + R * 0.42 + 18))
        if self.holding:
            t = self.small.render("SOUFFLE RETENU", True, (120, 255, 160))
            screen.blit(t, t.get_rect(midtop=(cx, cy + R * 0.62)))
        elif now < self.gasp_until:
            t = self.small.render("ESSOUFFLE", True, RED)
            screen.blit(t, t.get_rect(midtop=(cx, cy + R * 0.62)))
        else:
            t = self.small.render("MAJ : RETENIR SON SOUFFLE   MOLETTE : ZOOM", True, (90, 150, 170))
            screen.blit(t, t.get_rect(midtop=(cx, cy + R * 0.62)))
        screen.blit(self.mask, (0, ky))
        if ky > 0:
            screen.fill((0, 0, 0), (0, 0, WIDTH, ky))
