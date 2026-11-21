"""Montre tactique : le soldat lève le poignet, l'écran de la montre s'allume et projette, par un faisceau bleu,
une grande carte holographique du niveau et de tous les étages du secteur. Le jeu continue pendant ce temps."""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, RES

WATCH_IMG = 'resources/sprites/montre/montre.png'
WATCH_SCREEN = (242, 97, 54, 50)          # écran de la montre dans l'image (669 x 373)
CYAN = (90, 220, 255)

T_RISE, T_SCREEN, T_BEAM, T_UNFOLD = 350, 500, 800, 1250   # chronologie de l'ouverture (ms)
T_CLOSE = 420


class HoloMap:
    def __init__(self, game):
        self.game = game
        self.state = 'off'                 # off / opening / open / closing
        self.t = 0.0
        self.close_t = 0.0
        self.hum_ch = None
        self._watch = None
        self._cache = {}
        self.font = pg.font.SysFont('dejavusansmono,consolas,monospace', 13, bold=True)
        self.font_big = pg.font.SysFont('dejavusansmono,consolas,monospace', 17, bold=True)
        self.particles = []

    # ------------------------------------------------------------ état
    @property
    def visible(self):
        return self.state != 'off'

    def toggle(self):
        snd = self.game.sound
        if self.state in ('off', 'closing'):
            self.state, self.t = 'opening', 0.0
            if getattr(snd, 'holo_open', None):
                snd.holo_open.play()
        else:
            self.state, self.close_t = 'closing', 0.0
            if getattr(snd, 'holo_close', None):
                snd.holo_close.play()

    def close_now(self):
        self.state = 'off'
        if self.hum_ch:
            self.hum_ch.stop()
            self.hum_ch = None

    def update(self, dt):
        if self.state == 'off':
            return
        g = self.game
        if g.dead or g.paused and False:
            self.close_now()
            return
        if self.state == 'opening':
            self.t += dt
            if self.t >= T_UNFOLD:
                self.state = 'open'
        elif self.state == 'open':
            self.t += dt
        else:
            self.close_t += dt
            if self.close_t >= T_CLOSE:
                self.close_now()
                return
        hum = getattr(g.sound, 'holo_hum', None)
        if hum is not None and self.state in ('opening', 'open') and self.t > T_SCREEN:
            if self.hum_ch is None or not self.hum_ch.get_busy():
                self.hum_ch = hum.play(-1, fade_ms=300)
        elif self.hum_ch:
            self.hum_ch.fadeout(200)
            self.hum_ch = None

    # ------------------------------------------------------------ cartes
    def watch(self):
        if self._watch is None:
            img = pg.image.load(WATCH_IMG).convert_alpha()
            k = WIDTH * 0.8 / img.get_width()
            self._watch = (pg.transform.smoothscale(img, (int(img.get_width() * k), int(img.get_height() * k))), k)
        return self._watch

    def level_surface(self, lvl, size, live=False):
        """Plan d'un étage (cyan holographique). live : niveau courant, mis à jour (portes, feux, herses)."""
        from map import LEVELS, PLAIN_WALLS, DOOR, GATE, STAIRS_DOWN, STAIRS_UP, SECRET
        g = self.game
        key = (lvl, size)
        if live:
            key = (lvl, size, g.map.version, len(g.map.fire_cells), int(pg.time.get_ticks() / 400))
        img = self._cache.get(key)
        if img is not None:
            return img
        cfg = LEVELS[lvl]
        if live:
            gm = g.map
            cols, rows = gm.cols, gm.rows
            wall = dict(gm.world_map)
            floor = set(gm.floor_cells)
            fires = set(gm.fire_cells)
            stairs = set(gm.stair_cells)
            liquid = set(gm.liquid)
        else:
            grid = cfg['grid']
            rows, cols = len(grid), len(grid[0])
            wall = {(x, y): grid[y][x] for y in range(rows) for x in range(cols) if grid[y][x]}
            floor = {(x, y) for y in range(rows) for x in range(cols) if not grid[y][x]}
            fires = set(cfg.get('fires', {}))
            stairs = {c for sw in cfg.get('stairwells', []) for c in sw['path']}
            liquid = set(cfg.get('liquid', set()))
        w, h = size
        cell = max(2, min(w // cols, h // rows))
        wall_px = cell
        s = pg.Surface((cols * cell, rows * cell), pg.SRCALPHA)
        for (x, y) in floor:
            col = (36, 120, 165, 255)
            if (x, y) in liquid:
                col = (30, 160, 90, 150)
            if (x, y) in stairs:
                col = (40, 200, 120, 190)
            s.fill(col, (x * cell, y * cell, cell, cell))
        for (x, y), v in wall.items():
            if not any((x + dx, y + dy) in floor for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                continue
            if v == DOOR:
                c = (255, 190, 70, 240)
            elif v == GATE:
                c = (255, 120, 40, 240)
            elif v in (STAIRS_DOWN, STAIRS_UP):
                c = (60, 255, 140, 240)
            else:
                c = (170, 245, 255, 255)          # (la paroi secrète apparaît comme un mur ordinaire)
            s.fill(c, (x * cell, y * cell, cell, cell))
        for (x, y) in fires:
            s.fill((255, 100, 30, 240), (x * cell, y * cell, cell, cell))
        self._cache[key] = s
        if len(self._cache) > 60:
            for k in list(self._cache)[:20]:
                del self._cache[k]
        return s

    def draw_markers(self, surf, ox, oy, cell, now):
        g = self.game
        p = g.player
        for n in g.object_handler.npc_list:                       # menaces (points rouges qui pulsent)
            if n.alive:
                r = 2 + int(1.5 * (1 + math.sin(now * 0.008 + n.x)))
                pg.draw.circle(surf, (255, 60, 50), (int(ox + n.x * cell), int(oy + n.y * cell)), r)
        tgt = g.objective_target()                                # objectif (losange jaune)
        if tgt:
            tx, ty = ox + tgt[0] * cell, oy + tgt[1] * cell
            k = 6 + 2 * math.sin(now * 0.01)
            pg.draw.polygon(surf, (255, 220, 60), [(tx, ty - k), (tx + k, ty), (tx, ty + k), (tx - k, ty)], 2)
            surf.blit(self.font.render(tgt[2], True, (255, 220, 60)), (tx + 9, ty - 8))
        cfg = g.map.cfg                                           # cachette : signal inconnu, imprécis
        for (sx, sy) in cfg.get('secrets', []):
            tid = next((k.split(':', 1)[1] for k, _ in cfg.get('items', []) if str(k).startswith('treasure:')), None)
            if tid and 't:' + tid not in g.map.progress:
                rr = random.Random(sx * 97 + sy)
                cx = ox + (sx + 0.5 + rr.uniform(-1.6, 1.6)) * cell
                cy = oy + (sy + 0.5 + rr.uniform(-1.6, 1.6)) * cell
                r = int(cell * (2.6 + 0.4 * math.sin(now * 0.004)))
                pg.draw.circle(surf, (200, 120, 255), (int(cx), int(cy)), r, 1)
                if (now // 500) % 2:
                    surf.blit(self.font.render("SIGNAL ?", True, (200, 120, 255)), (cx - 28, cy + r + 2))
        net = getattr(g, 'net', None)                             # coéquipier (coop) : pour le retrouver
        if net is not None and net.connected and net.same_level():
            net.mate_marker(surf, ox + net.remote['x'] * cell, oy + net.remote['y'] * cell, 1.2, now, True, self.font)
        px, py = ox + p.x * cell, oy + p.y * cell                 # joueur
        a = p.angle
        pts = [(px + math.cos(a) * 9, py + math.sin(a) * 9), (px + math.cos(a + 2.5) * 6, py + math.sin(a + 2.5) * 6),
               (px + math.cos(a - 2.5) * 6, py + math.sin(a - 2.5) * 6)]
        pg.draw.polygon(surf, (255, 255, 255), pts)
        pg.draw.circle(surf, (255, 255, 255), (int(px), int(py)), int(10 + 4 * math.sin(now * 0.006)), 1)

    def stats_lines(self):
        """Statistiques consultables sur la projection."""
        from map import SECRET_TREASURES
        g = self.game
        p = g.player
        oh = g.object_handler
        secs = (pg.time.get_ticks() - getattr(g, 'game_start_time', 0)) // 1000
        sec = g.map.cfg.get('secrets', [])
        found = bool(sec) and ('s:%d,%d' % tuple(sec[0])) in g.map.progress
        tid = next((k.split(':', 1)[1] for k, _ in g.map.cfg.get('items', []) if str(k).startswith('treasure:')), None)
        got = bool(tid) and ('t:' + tid) in g.map.progress
        kills = sum(o.kills for o in g.level_states.values()) if g.level_states else oh.kills
        return [
            ("SANTE", f"{max(0, p.health)}", (90, 255, 140) if p.health > 50 else (255, 90, 70)),
            ("ARMURE", f"{p.armor}", (120, 190, 255)),
            ("ENNEMIS ABATTUS", f"{kills}", (230, 240, 250)),
            ("MENACES ICI", f"{oh.alive_count()}", (255, 110, 90)),
            ("FEUX ACTIFS", f"{len(g.map.fire_cells)}", (255, 150, 60)),
            ("TEMPS", f"{secs // 60:02d}:{secs % 60:02d}", (230, 240, 250)),
            ("CACHETTE ICI", "TROUVEE" if found else "INCONNUE", (200, 150, 255)),
            ("TRESOR ICI", "PRIS" if got else "MANQUANT", (230, 190, 90)),
            ("COLLECTION", f"{len(g.options['treasures'])} / {len(SECRET_TREASURES)}", (230, 190, 90)),
        ]

    def compose(self, now):
        """La projection complète (avant effets d'apparition) : plan lisible + statistiques + étages."""
        from map import LEVELS, CHAPTER_LEVELS
        g = self.game
        W, H = 780, 340
        holo = pg.Surface((W, H), pg.SRCALPHA)
        holo.fill((4, 20, 34, 250))                              # fond sombre : le plan ressort bien
        lvl = g.current_level
        floors = [l for l in CHAPTER_LEVELS.get(g.chapter, [lvl]) if l in LEVELS] or [lvl]
        others = [l for l in floors if l != lvl]
        side = 230
        big_w, big_h = W - side - 24, H - 58
        big = self.level_surface(lvl, (big_w, big_h), live=True)
        cell = big.get_width() // g.map.cols
        bx, by = 12 + (big_w - big.get_width()) // 2, 32 + (big_h - big.get_height()) // 2
        pg.draw.rect(holo, (10, 40, 62, 255), (bx - 4, by - 4, big.get_width() + 8, big.get_height() + 8))
        holo.blit(big, (bx, by))
        self.draw_markers(holo, bx, by, cell, now)
        holo.blit(self.font_big.render(LEVELS[lvl]['name'], True, CYAN), (12, 7))
        lg = [((170, 245, 255), "MUR"), ((255, 190, 70), "PORTE"), ((60, 255, 140), "ESCALIER"),
              ((255, 100, 30), "FEU"), ((255, 60, 50), "MENACE"), ((255, 220, 60), "OBJECTIF"),
              ((200, 150, 255), "SIGNAL")]
        x = 12
        for col, txt in lg:                                       # légende
            pg.draw.rect(holo, col, (x, H - 18, 9, 9))
            t = self.font.render(txt, True, (170, 210, 225))
            holo.blit(t, (x + 12, H - 21))
            x += 24 + t.get_width()
        x0 = W - side
        pg.draw.line(holo, (60, 160, 200), (x0 - 8, 8), (x0 - 8, H - 10), 1)
        holo.blit(self.font_big.render("STATISTIQUES", True, CYAN), (x0, 7))
        y = 30
        for label, val, col in self.stats_lines():
            holo.blit(self.font.render(label, True, (140, 190, 210)), (x0, y))
            v = self.font.render(val, True, col)
            holo.blit(v, (W - 12 - v.get_width(), y))
            y += 16
        if others:                                                # les autres étages du secteur
            y += 6
            holo.blit(self.font.render("AUTRES ETAGES", True, CYAN), (x0, y))
            y += 16
            per_row = 2
            tw = (side - 14) // per_row
            th = max(28, min(50, (H - 26 - y) // ((len(others) + 1) // per_row) - 14))
            for i, l in enumerate(others[:6]):
                cx = x0 + (i % per_row) * (tw + 6)
                cy = y + (i // per_row) * (th + 14)
                if cy + th > H - 26:
                    break
                holo.blit(self.font.render(LEVELS[l]['name'].split('-')[-1].strip()[:14], True, (150, 220, 240)), (cx, cy))
                holo.blit(self.level_surface(l, (tw, th)), (cx, cy + 12))
        holo.blit(self.font.render("[TAB] FERMER", True, (120, 170, 190)), (W - 100, H - 21))
        fx = pg.Surface((W, H), pg.SRCALPHA)                      # (calque séparé : ne pas effacer l'opacité)
        for yy in range(0, H, 4):                                 # lignes de balayage (discrètes)
            pg.draw.line(fx, (0, 0, 0, 22), (0, yy), (W, yy))
        band = int((now * 0.25) % (H + 60)) - 30
        pg.draw.rect(fx, (140, 230, 255, 26), (0, band, W, 14))
        holo.blit(fx, (0, 0))
        L = 18
        for cx, cy, dx, dy in ((0, 0, 1, 1), (W - 1, 0, -1, 1), (0, H - 1, 1, -1), (W - 1, H - 1, -1, -1)):
            pg.draw.line(holo, CYAN, (cx, cy), (cx + dx * L, cy), 2)
            pg.draw.line(holo, CYAN, (cx, cy), (cx, cy + dy * L), 2)
        return holo

    # ------------------------------------------------------------ rendu
    def draw(self, screen):
        if self.state == 'off':
            return
        now = pg.time.get_ticks()
        img, k = self.watch()
        t = self.t
        close = self.close_t / T_CLOSE if self.state == 'closing' else 0.0
        rise = min(1.0, t / T_RISE) * (1 - close)
        rise = 1 - (1 - rise) ** 3
        wx = 40
        wy = HEIGHT - img.get_height() + 170 + (1 - rise) * 320
        lit = self.game.weapon.tinted(img)
        screen.blit(lit, (wx, int(wy)))
        sx, sy, sw, sh = WATCH_SCREEN
        scr = pg.Rect(wx + sx * k, wy + sy * k, sw * k, sh * k)
        on = t > T_SCREEN and close < 0.6
        if t > T_RISE:                                            # écran de la montre qui s'allume
            glow = pg.Surface(scr.size, pg.SRCALPHA)
            a = 230 if on else int(230 * min(1.0, max(0.0, (t - T_RISE) / (T_SCREEN - T_RISE))) * (1 - close))
            glow.fill((40, 170, 230, a))
            for y in range(0, scr.height, 3):
                pg.draw.line(glow, (150, 240, 255, 90), (0, y), (scr.width, y))
            pg.draw.rect(glow, (200, 250, 255, 255), glow.get_rect(), 1)
            screen.blit(glow, scr.topleft)
        if not on:
            return
        # faisceau de projection
        hw, hh = 780, 340
        hx, hy = HALF_WIDTH - hw // 2 + 10, 6
        beam = min(1.0, (t - T_SCREEN) / (T_BEAM - T_SCREEN)) * (1 - close)
        unfold = max(0.0, min(1.0, (t - T_BEAM + 150) / (T_UNFOLD - T_BEAM + 150))) * (1 - close * 1.4)
        unfold = max(0.0, unfold)
        top_y = scr.top - (scr.top - (hy + hh)) * beam
        spread = beam
        lx = scr.left + (hx - scr.left) * spread
        rx = scr.right + (hx + hw - scr.right) * spread
        layer = pg.Surface(RES, pg.SRCALPHA)
        fl = 0.85 + 0.15 * math.sin(now * 0.05) + random.uniform(-0.05, 0.05)
        pg.draw.polygon(layer, (70, 170, 255, int(55 * fl)), [(scr.left, scr.top), (scr.right, scr.top), (rx, top_y), (lx, top_y)])
        mid = scr.centerx
        pg.draw.polygon(layer, (150, 220, 255, int(70 * fl)),
                        [(mid - 8, scr.top), (mid + 8, scr.top), (mid + (rx - mid) * 0.4, top_y), (mid + (lx - mid) * 0.4, top_y)])
        for _ in range(3):                                        # filaments lumineux dans le faisceau
            u = random.random()
            pg.draw.line(layer, (190, 240, 255, 90), (scr.left + scr.width * u, scr.top),
                         (lx + (rx - lx) * u, top_y), 1)
        if random.random() < 0.7:                                 # particules qui montent dans le faisceau
            self.particles.append([random.random(), 0.0, random.uniform(0.0012, 0.003)])
        keep = []
        for q in self.particles:
            q[1] += q[2] * self.game.delta_time
            if q[1] < 1:
                yy = scr.top + (top_y - scr.top) * q[1]
                xl = scr.left + (lx - scr.left) * q[1]
                xr = scr.right + (rx - scr.right) * q[1]
                layer.fill((210, 245, 255, 200), (xl + (xr - xl) * q[0], yy, 2, 2))
                keep.append(q)
        self.particles = keep[-80:]
        screen.blit(layer, (0, 0))
        if unfold <= 0:
            return
        holo = self.compose(now)
        w = max(2, int(hw * (0.25 + 0.75 * unfold)))
        h = max(2, int(hh * unfold))
        img2 = pg.transform.smoothscale(holo, (w, h))
        alpha = min(250, int((235 + 15 * fl) * min(1.0, unfold * 1.5)))
        if random.random() < 0.02:                                # parasite : la projection décroche
            alpha = alpha * 3 // 4
        img2.set_alpha(alpha)
        x = HALF_WIDTH + 10 - w // 2 + (random.randint(-3, 3) if random.random() < 0.05 else 0)
        screen.blit(img2, (x, hy + hh - h))
        if unfold < 1:                                            # ligne de déploiement
            pg.draw.line(screen, (220, 250, 255), (x, hy + hh - h), (x + w, hy + hh - h), 2)
