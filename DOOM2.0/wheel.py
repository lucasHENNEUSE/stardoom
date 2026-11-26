"""Roue de sélection des armes : maintenir C (ou le bouton du milieu de la souris), viser une arme en
déplaçant la souris, relâcher (ou clic gauche) pour la prendre en main."""
import math

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT

GOLD = (255, 205, 90)
CYAN = (90, 220, 255)
LABELS = {'pistolet': 'PISTOLET', 'shotgun': 'FUSIL A POMPE', 'plasma': 'FUSIL A PLASMA',
          'mitrailleur': "FUSIL D'ASSAUT", 'sniper': 'FUSIL DE PRECISION', 'extincteur': 'EXTINCTEUR'}
KEYS = {'pistolet': '1', 'shotgun': '2', 'plasma': '3', 'mitrailleur': '5', 'sniper': '6', 'extincteur': '4'}


class WeaponWheel:
    R_IN, R_OUT = 70, 205

    def __init__(self, game):
        self.game = game
        self.open = False
        self.vx = self.vy = 0.0
        self.sel = None
        self.opened_at = 0
        self.fonts = None

    def items(self):
        g = self.game
        w = g.weapon
        ar = getattr(g, 'arena', None)
        out = [n for n in w.ORDER if n in w.unlocked_weapons and not (ar is not None and n == 'extincteur')]
        return out

    def can_open(self):
        g = self.game
        if not hasattr(g, 'player') or not g.in_gameplay() or g.paused or g.dead or g.dialogue_active:
            return False
        if getattr(g, 'driving', None) or getattr(g, 'passenger', None):
            return False
        ar = getattr(g, 'arena', None)
        if ar is not None and (not ar.my_alive or ar.shop_open or ar.knife_only()):
            return False
        return len(self.items()) > 1

    def start(self):
        self.open = True
        self.vx = self.vy = 0.0
        cur = self.game.weapon.current_weapon
        self.sel = cur if cur in self.items() else None
        self.opened_at = pg.time.get_ticks()
        snd = getattr(self.game.sound, 'ui_blips', None)
        if snd:
            snd[0].play()

    def confirm(self):
        self.open = False
        if self.sel and self.sel != self.game.weapon.current_weapon:
            self.game.weapon.switch_to(self.sel)
            self.game.sound.clunk.play()

    def handle_event(self, event):
        """True si l'événement est pris par la roue."""
        opening = (event.type == pg.KEYDOWN and event.key == pg.K_c) or \
                  (event.type == pg.MOUSEBUTTONDOWN and event.button == 2)
        if not self.open:
            if opening and self.can_open():
                self.start()
                return True
            return False
        if (event.type == pg.KEYUP and event.key == pg.K_c) or \
                (event.type == pg.MOUSEBUTTONUP and event.button == 2) or \
                (event.type == pg.MOUSEBUTTONDOWN and event.button == 1):
            self.confirm()
            return True
        if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            self.open = False
            return True
        if event.type == pg.MOUSEMOTION:
            self.vx += event.rel[0]
            self.vy += event.rel[1]
            n = math.hypot(self.vx, self.vy)
            if n > 140:
                self.vx, self.vy = self.vx / n * 140, self.vy / n * 140
            items = self.items()
            if n > 22 and items:
                a = (math.atan2(self.vy, self.vx) + math.pi / 2) % math.tau
                step = math.tau / len(items)
                self.sel = items[int((a + step / 2) // step) % len(items)]
            return True
        if event.type == pg.MOUSEWHEEL:
            return True
        return event.type in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)

    # ------------------------------------------------------------ rendu
    def draw(self, screen):
        if not self.open:
            return
        if not self.can_open():
            self.open = False
            return
        g = self.game
        from soldier import gun_side
        if self.fonts is None:
            self.fonts = (pg.font.SysFont('dejavusansmono,consolas,monospace', 13, bold=True),
                          pg.font.SysFont('dejavusansmono,consolas,monospace', 20, bold=True))
        small, big = self.fonts
        now = pg.time.get_ticks()
        k = min(1.0, (now - self.opened_at) / 120)
        veil = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        veil.fill((0, 6, 12, int(150 * k)))
        screen.blit(veil, (0, 0))
        items = self.items()
        n = len(items)
        step = math.tau / n
        cx, cy = HALF_WIDTH, HALF_HEIGHT
        ro = int(self.R_OUT * (0.8 + 0.2 * k))
        ri = self.R_IN
        wheel = pg.Surface((ro * 2 + 20, ro * 2 + 20), pg.SRCALPHA)
        c = ro + 10
        ar = getattr(g, 'arena', None)
        for i, name in enumerate(items):
            a0 = -math.pi / 2 + i * step - step / 2 + 0.03
            a1 = a0 + step - 0.06
            sel = name == self.sel
            pts = [(c + math.cos(a0 + (a1 - a0) * t / 12) * ro, c + math.sin(a0 + (a1 - a0) * t / 12) * ro)
                   for t in range(13)]
            pts += [(c + math.cos(a1 - (a1 - a0) * t / 12) * ri, c + math.sin(a1 - (a1 - a0) * t / 12) * ri)
                    for t in range(13)]
            pg.draw.polygon(wheel, (255, 190, 70, 120) if sel else (10, 30, 44, 190), pts)
            pg.draw.polygon(wheel, (*(GOLD if sel else CYAN), 230 if sel else 110), pts, 2)
        screen.blit(wheel, (cx - c, cy - c))
        for i, name in enumerate(items):
            am = -math.pi / 2 + i * step
            rm = (ro + ri) / 2
            x, y = cx + math.cos(am) * rm, cy + math.sin(am) * rm
            sel = name == self.sel
            icon = gun_side(name, 120 if sel else 96)
            if not sel:
                icon = icon.copy()
                icon.fill((170, 190, 200, 210), special_flags=pg.BLEND_RGBA_MULT)
            screen.blit(icon, icon.get_rect(center=(x, y - 6)))
            ammo = int(g.player.ammo.get(name, 0))
            t = small.render(f"[{KEYS.get(name, '')}]  {ammo}", True, GOLD if sel else (170, 200, 210))
            screen.blit(t, t.get_rect(center=(x, y + 26)))
            if ar is not None:
                lv = ar.levels.get(name, 0)
                for j in range(lv):
                    pg.draw.circle(screen, GOLD, (int(x - (lv - 1) * 6 + j * 12), int(y - 34)), 4)
        # centre : arme choisie
        pg.draw.circle(screen, (4, 14, 22), (cx, cy), ri - 4)
        pg.draw.circle(screen, CYAN, (cx, cy), ri - 4, 2)
        if self.sel:
            lab = LABELS.get(self.sel, self.sel.upper())
            words = lab.split(' ', 1)
            for j, wd in enumerate(words):
                t = small.render(wd, True, GOLD)
                screen.blit(t, t.get_rect(center=(cx, cy - 8 + j * 16)))
        # pointeur dans la direction de la souris
        if math.hypot(self.vx, self.vy) > 22:
            a = math.atan2(self.vy, self.vx)
            p0 = (cx + math.cos(a) * (ri - 12), cy + math.sin(a) * (ri - 12))
            pg.draw.circle(screen, GOLD, (int(p0[0]), int(p0[1])), 6)
        t = small.render("BOUGE LA SOURIS VERS UNE ARME  -  RELACHE C / CLIC POUR LA PRENDRE", True, (180, 200, 210))
        screen.blit(t, t.get_rect(center=(cx, cy + ro + 24)))
