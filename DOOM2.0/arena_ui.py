"""Affichage de l'arène : HUD, compte à rebours, annonces, fil des frags, radar, magasin en cartes,
tableau des scores et podium de fin de match."""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT

GOLD = (255, 205, 90)
WHITE = (235, 240, 245)
GREY = (150, 150, 158)
RED = (230, 60, 50)
GREEN = (120, 255, 160)
CYAN = (90, 220, 255)
DARK = (6, 12, 20)


def panel(screen, rect, border=CYAN, alpha=200, fill=DARK):
    s = pg.Surface(rect.size, pg.SRCALPHA)
    s.fill((*fill, alpha))
    screen.blit(s, rect.topleft)
    pg.draw.rect(screen, border, rect, 1)
    k = 10
    for (x, y), (dx, dy) in (((rect.left, rect.top), (1, 1)), ((rect.right - 1, rect.top), (-1, 1)),
                             ((rect.left, rect.bottom - 1), (1, -1)), ((rect.right - 1, rect.bottom - 1), (-1, -1))):
        pg.draw.line(screen, border, (x, y), (x + dx * k, y), 3)
        pg.draw.line(screen, border, (x, y), (x, y + dy * k), 3)


def bar(screen, x, y, w, h, frac, col):
    pg.draw.rect(screen, (30, 36, 44), (x, y, w, h))
    pg.draw.rect(screen, col, (x, y, int(w * max(0, min(1, frac))), h))


class ArenaUI:
    def __init__(self, arena):
        self.a = arena
        self.f = None
        self.shop_hover = None

    def fonts(self):
        if self.f is None:
            ui = self.a.game.menu_ui
            mono = 'dejavusansmono,consolas,monospace'
            self.f = {'hud': ui.f_hud, 'hud_big': ui.f_hud_big, 'head': ui.f_head, 'big': ui.f_big,
                      'desc': ui.f_desc, 'huge': pg.font.SysFont(mono, 110, bold=True),
                      'mono': pg.font.SysFont(mono, 13, bold=True), 'mono_b': pg.font.SysFont(mono, 17, bold=True)}
        return self.f

    # ================================================================ HUD
    def draw(self, screen):
        a = self.a
        F = self.fonts()
        now = pg.time.get_ticks()
        from arena import GUNS, ORBS, GG_LADDER, OBJ_LABEL
        # étiquettes au-dessus des combattants visibles
        for cid, av in a.avatars.items():
            r = a.roster.get(cid, {})
            ally = a.allies(cid, a.me)
            if av.visible and av.screen_rect and (av.los or ally) and r.get('alive') and (av.dist < 16 or ally):
                x, y, w, h = av.screen_rect
                lab = ('> ' if ally else '') + a.name(cid)
                t = F['hud'].render(lab, True, a.color(cid))
                screen.blit(t, t.get_rect(midbottom=(x + w / 2, max(60, y - 4))))
                b = a.bomb
                if b and b.get('st') == 'carried' and b.get('c') == cid and a.team_of(a.me) == 'A':
                    tb = F['mono'].render("BOMBE", True, (255, 150, 40))
                    screen.blit(tb, tb.get_rect(midbottom=(x + w / 2, max(60, y - 4) - 14)))
                icons = [ORBS[k][1] for k in r.get('pw', {}) if k in ORBS]
                if r.get('sh'):
                    icons.append((120, 200, 255))
                for i, c in enumerate(icons):
                    pg.draw.circle(screen, c, (int(x + w / 2 - (len(icons) - 1) * 7 + i * 14), int(max(60, y - 4) - 22)), 5)
        self.draw_top(screen, F, now)
        self.draw_radar_pings(screen, now)
        if a.team_mode:
            self.draw_team_radar(screen, now)
        if a.bomb_mode:
            self.draw_bomb_hud(screen, F, now)
        me = a.roster.get(a.me, {})
        # argent / pouvoirs / arme améliorée (au-dessus des panneaux du casque)
        if not a.gungame:
            t = F['hud_big'].render(f"$ {me.get('money', 0)}", True, GOLD)
            screen.blit(t, (20, HEIGHT - 124))
        x = 120
        for k, ms in me.get('pw', {}).items():
            if k in ORBS:
                lab, col = ORBS[k]
                t = F['hud'].render(f"{lab} {int(ms // 1000) + 1}s", True, col)
                screen.blit(t, (x, HEIGHT - 122))
                x += t.get_width() + 14
        if me.get('sh'):
            t = F['hud'].render("PROTECTION", True, (120, 200, 255))
            screen.blit(t, (x, HEIGHT - 122))
        cur = a.game.weapon.current_weapon
        lv = a.levels.get(cur, 0)
        if lv:
            t = F['hud'].render(f"{GUNS.get(cur, {}).get('label', '')}  +{lv}", True, GOLD)
            screen.blit(t, t.get_rect(bottomright=(WIDTH - 20, HEIGHT - 124)))
        if a.can_buy(a.me) and a.my_alive and not a.shop_open:
            t = F['hud'].render(f"B : MAGASIN  ({a.buy_time_left() // 1000 + 1}s)", True, GOLD)
            screen.blit(t, t.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 110)))
        elif a.my_alive and not a.shop_open:
            t = F['hud'].render("B : MUNITIONS ($200)", True, (200, 180, 120))
            screen.blit(t, t.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 110)))
        self.draw_feed(screen, F, now)
        self.draw_mode_panel(screen, F, now)
        self.draw_countdown(screen, F, now)
        self.draw_banner(screen, F, now)
        self.draw_round_end(screen, F)
        if not a.my_alive and a.phase != 'over':
            self.draw_dead(screen, F, now)
        if a.shop_open:
            self.draw_shop(screen)
        if a.phase == 'over':
            self.draw_podium(screen, F, now)
        elif a.show_scores:
            self.draw_scores(screen, F)

    def draw_top(self, screen, F, now):
        a = self.a
        from arena import OBJ_LABEL
        tl = a.time_left() // 1000
        if a.phase == 'buy':
            top, col = f"PHASE D'ACHAT  {tl + 1}s", GOLD
        elif a.phase == 'start':
            top, col = f"DEPART DANS {tl + 1}s", GOLD
        elif a.phase == 'fight':
            top, col = f"{tl // 60}:{tl % 60:02d}", WHITE if tl > 30 else RED
        else:
            top, col = "FIN DE LA MANCHE" if a.phase == 'end' else "FIN DU MATCH", GREY
        alive = sum(1 for r in a.roster.values() if r['alive'])
        rect = pg.Rect(HALF_WIDTH - 230, 6, 460, 48)
        panel(screen, rect, (90, 140, 170), 150)
        t = F['hud_big'].render(top, True, col)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, 21)))
        if a.team_mode:
            from arena import TEAMS
            sa, sb = a.team_score('A'), a.team_score('B')
            na = sum(1 for r in a.roster.values() if r['alive'] and r.get('tm') == 'A')
            nb = sum(1 for r in a.roster.values() if r['alive'] and r.get('tm') == 'B')
            ta = F['hud_big'].render(f"ALPHA {sa}", True, TEAMS['A'][2])
            tb = F['hud_big'].render(f"{sb} OMEGA", True, TEAMS['B'][2])
            screen.blit(ta, ta.get_rect(midright=(rect.left - 10, 21)))
            screen.blit(tb, tb.get_rect(midleft=(rect.right + 10, 21)))
            for i in range(na):
                pg.draw.rect(screen, TEAMS['A'][2], (rect.left - 14 - i * 9, 36, 6, 12))
            for i in range(nb):
                pg.draw.rect(screen, TEAMS['B'][2], (rect.right + 8 + i * 9, 36, 6, 12))
            me_tm = a.team_of(a.me)
            sub = (f"MANCHE {a.round}  -  " if a.bomb_mode else "") + \
                  f"TU ES {TEAMS[me_tm][0] if me_tm else '?'}  -  {a.goal} {OBJ_LABEL[a.mode]} POUR GAGNER"
        elif a.survival:
            sub = f"MANCHE {a.round}  -  EN VIE {alive}/{len(a.roster)}  -  {a.goal} {OBJ_LABEL[a.mode]} POUR GAGNER"
        else:
            sub = f"{a.mode}  -  OBJECTIF : {a.goal if not a.gungame else 6} {OBJ_LABEL[a.mode]}"
        t = F['hud'].render(sub, True, GREY)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, 41)))

    def draw_mode_panel(self, screen, F, now):
        """Panneau à gauche : classement en direct adapté au mode."""
        a = self.a
        from arena import GG_LADDER, GUNS
        if (a.survival and not a.koth) or a.team_mode:
            return
        if a.mode == 'MATCH A MORT':
            rows = sorted(a.roster.items(), key=lambda kv: (-kv[1]['k'], kv[1]['d']))[:4]
            vals = [(cid, f"{r['k']}") for cid, r in rows]
            title = "FRAGS"
        elif a.koth:
            rows = sorted(a.roster.items(), key=lambda kv: -kv[1]['pts'])[:4]
            vals = [(cid, f"{r['pts']}") for cid, r in rows]
            title = "POINTS DE ZONE"
        else:
            rows = sorted(a.roster.items(), key=lambda kv: (-kv[1]['gg'], -kv[1]['k']))[:4]
            vals = [(cid, GUNS[GG_LADDER[min(r['gg'], 5)]]['short']) for cid, r in rows]
            title = "COURSE AUX ARMES"
        rect = pg.Rect(14, 70, 190, 26 + 20 * len(vals))
        panel(screen, rect, (90, 140, 170), 140)
        screen.blit(F['mono'].render(title, True, CYAN), (rect.x + 10, rect.y + 6))
        for i, (cid, v) in enumerate(vals):
            y = rect.y + 24 + i * 20
            c = a.color(cid)
            nm = a.name(cid)[:10] + (' <' if cid == a.me else '')
            screen.blit(F['mono'].render(nm, True, c), (rect.x + 10, y))
            t = F['mono'].render(v, True, WHITE)
            screen.blit(t, (rect.right - 10 - t.get_width(), y))
        if a.koth and a.zone:                            # état de la zone
            x, y, holder, contested = a.zone
            if contested:
                st, c = "ZONE CONTESTEE !", RED
            elif holder == a.me:
                st, c = "TU TIENS LA ZONE  +1/s", GREEN
            elif holder:
                st, c = f"ZONE TENUE PAR {a.name(holder)}", a.color(holder)
            else:
                st, c = "ZONE LIBRE", WHITE
            p = a.game.player
            d = math.hypot(x - p.x, y - p.y)
            t = F['hud_big'].render(f"{st}   ({d * 2:.0f} m)", True, c)
            zr = t.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 132)).inflate(20, 8)
            panel(screen, zr, c, 160)
            screen.blit(t, t.get_rect(center=zr.center))
        if a.gungame:                                     # échelle des armes du joueur local
            r = a.roster.get(a.me, {})
            lvl = r.get('gg', 0)
            from soldier import gun_side
            x0 = HALF_WIDTH - len(GG_LADDER) * 34
            for i, gn in enumerate(GG_LADDER):
                rc = pg.Rect(x0 + i * 68, HEIGHT - 162, 62, 26)
                col = GOLD if i == lvl else (GREEN if i < lvl else (70, 80, 90))
                pg.draw.rect(screen, (*DARK,), rc)
                pg.draw.rect(screen, col, rc, 2 if i == lvl else 1)
                icon = gun_side(gn, 54)
                if i > lvl:
                    icon = icon.copy()
                    icon.fill((90, 90, 100, 140), special_flags=pg.BLEND_RGBA_MULT)
                screen.blit(icon, icon.get_rect(center=rc.center))

    def draw_radar_pings(self, screen, now):
        """Les ennemis qui tirent apparaissent un instant en rouge sur le radar."""
        a = self.a
        p = a.game.player
        size, cell = 132, 7
        ox, oy = WIDTH - size - 12, 10
        half = size / 2
        for cid, t0 in list(a.radar_ping.items()):
            age = now - t0
            if age > 1600 or cid == a.me:
                continue
            pos = a.pos_of(cid)
            if not pos:
                continue
            dx, dy = (pos[0] - p.x) * cell, (pos[1] - p.y) * cell
            if abs(dx) > half - 3 or abs(dy) > half - 3:
                ang = math.atan2(dy, dx)
                dx, dy = math.cos(ang) * (half - 5), math.sin(ang) * (half - 5)
            k = 1 - age / 1600
            pg.draw.circle(screen, (255, 60, 50), (int(ox + half + dx), int(oy + half + dy)), int(3 + 3 * k))
            pg.draw.circle(screen, (255, 160, 140), (int(ox + half + dx), int(oy + half + dy)), int(6 + 10 * (1 - k)), 1)

    def draw_team_radar(self, screen, now):
        """Coéquipiers (toujours visibles) et sites A / B sur le radar."""
        a = self.a
        p = a.game.player
        size, cell = 132, 7
        ox, oy = WIDTH - size - 12, 10
        half = size / 2

        def to_radar(x, y):
            dx, dy = (x - p.x) * cell, (y - p.y) * cell
            if abs(dx) > half - 4 or abs(dy) > half - 4:
                ang = math.atan2(dy, dx)
                dx, dy = math.cos(ang) * (half - 6), math.sin(ang) * (half - 6)
            return int(ox + half + dx), int(oy + half + dy)
        for cid, r in a.roster.items():
            if cid != a.me and r['alive'] and a.allies(cid, a.me):
                pos = a.pos_of(cid)
                if pos:
                    pg.draw.circle(screen, a.color(cid), to_radar(*pos), 4)
                    pg.draw.circle(screen, WHITE, to_radar(*pos), 4, 1)
        F = self.fonts()
        for k, (sx, sy) in a.sites.items():
            t = F['mono'].render(k, True, (255, 150, 40) if k == 'A' else (190, 110, 255))
            screen.blit(t, t.get_rect(center=to_radar(sx, sy)))
        b = a.bomb
        if b and (b.get('st') == 'planted' or (b.get('st') == 'dropped' and a.team_of(a.me) == 'A')):
            if (now // 300) % 2:
                pg.draw.circle(screen, (255, 60, 40), to_radar(b['x'], b['y']), 5)

    def draw_bomb_hud(self, screen, F, now):
        a = self.a
        from arena import TEAMS, PLANT_MS, DEFUSE_MS
        from fx3d import project
        g = a.game
        b = a.bomb or {}
        # lettres des sites, visibles de loin (comme des repères)
        for k, (sx, sy) in a.sites.items():
            q = project(g, sx, sy, g.map.floor_at(sx, sy) + 1.25)
            if q and 0 < q[0] < WIDTH:
                col = (255, 150, 40) if k == 'A' else (190, 110, 255)
                d = math.hypot(sx - g.player.x, sy - g.player.y)
                t = F['head'].render(k, True, col)
                screen.blit(t, t.get_rect(center=(q[0], max(70, min(HEIGHT - 150, q[1])))))
                td = F['mono'].render(f"{d * 2:.0f} m", True, col)
                screen.blit(td, td.get_rect(center=(q[0], max(70, min(HEIGHT - 150, q[1])) + 20)))
        if b.get('st') == 'planted':
            q = project(g, b['x'], b['y'], g.map.floor_at(b['x'], b['y']) + 0.6)
            if q and 0 < q[0] < WIDTH and (now // 250) % 2:
                pg.draw.circle(screen, (255, 50, 40), (int(q[0]), int(max(70, min(HEIGHT - 150, q[1])))), 7, 2)
        # ligne d'état
        tm = a.team_of(a.me)
        st = b.get('st')
        if st == 'planted':
            left = max(0, b.get('left', 0)) / 1000
            msg = f"BOMBE POSEE SUR {b.get('site')}  -  {left:4.1f} s"
            msg += "  :  DESAMORCE-LA (MAINTIENS E) !" if tm == 'B' else "  :  PROTEGE-LA !"
            col = (255, 60, 40) if (now // 300) % 2 or left > 10 else WHITE
        elif st == 'carried' and b.get('c') == a.me:
            msg, col = "TU AS LA BOMBE : VA SUR A OU B ET MAINTIENS E", (255, 160, 60)
        elif st == 'dropped':
            msg = "LA BOMBE EST AU SOL : RAMASSE-LA !" if tm == 'A' else "LA BOMBE EST AU SOL"
            col = (255, 160, 60)
        elif tm == 'A':
            msg, col = f"ESCORTE {a.name(b.get('c')) if b.get('c') else 'LE PORTEUR'} JUSQU'A UN SITE", TEAMS['A'][2]
        else:
            msg, col = "DEFENDS LES SITES A ET B", TEAMS['B'][2]
        if a.phase == 'fight':
            t = F['hud_big'].render(msg, True, col)
            r = t.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 132)).inflate(16, 6)
            panel(screen, r, col, 150)
            screen.blit(t, t.get_rect(center=r.center))
        # barre de pose / désamorçage
        prog, lab = 0, ''
        if st == 'carried' and b.get('c') == a.me and b.get('p', 0) > 0:
            prog, lab = b['p'], 'POSE DE LA BOMBE'
        elif st == 'planted' and tm == 'B' and b.get('dp', 0) > 0 and a.my_acting:
            prog, lab = b['dp'], 'DESAMORCAGE'
        elif a.my_acting and st == 'carried' and b.get('c') == a.me and a.in_site(g.player.x, g.player.y) is None:
            t = F['hud'].render("IL FAUT ETRE DANS UN SITE (A OU B)", True, RED)
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 60)))
        if prog > 0:
            w = 260
            x, y = HALF_WIDTH - w // 2, HALF_HEIGHT + 50
            panel(screen, pg.Rect(x - 8, y - 22, w + 16, 40), GOLD, 190)
            screen.blit(F['mono'].render(lab, True, GOLD), (x, y - 18))
            bar(screen, x, y, w, 10, prog, GOLD)

    def draw_feed(self, screen, F, now):
        a = self.a
        from arena import GUNS
        y = 176
        for t0, k, v, w, hs in a.feed:
            if now - t0 > 6500:
                continue
            parts = []
            if k and k != v and k in a.roster:
                parts.append((a.name(k), a.color(k)))
            parts.append(('  [' + GUNS.get(w, {}).get('short', {'grenade': 'GRENADE', 'bombe': 'BOMBE'}.get(w, '?')) +
                          (' + TETE' if hs else '') + ']  ', GOLD if hs else GREY))
            parts.append((a.name(v), a.color(v)))
            surfs = [F['hud'].render(s, True, c) for s, c in parts]
            wsum = sum(s.get_width() for s in surfs)
            bg = pg.Surface((wsum + 14, 20), pg.SRCALPHA)
            bg.fill((0, 0, 0, 150) if a.me not in (k, v) else (60, 30, 0, 170))
            x = WIDTH - 14 - wsum - 14
            screen.blit(bg, (x, y))
            x += 7
            for s in surfs:
                screen.blit(s, (x, y + 2))
                x += s.get_width()
            y += 23

    def draw_countdown(self, screen, F, now):
        a = self.a
        if a.phase not in ('buy', 'start'):
            return
        ms = a.time_left()
        s = ms // 1000 + 1
        if s > 3:
            return
        frac = (ms % 1000) / 1000
        sc = 1 + frac * 0.8
        t = F['huge'].render(str(s), True, (255, 220, 120))
        t = pg.transform.smoothscale(t, (int(t.get_width() * sc), int(t.get_height() * sc)))
        t.set_alpha(int(255 * min(1, (1 - frac) * 3)))
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.38))))

    def draw_banner(self, screen, F, now):
        a = self.a
        if not a.banner:
            return
        text, col, t0 = a.banner
        age = now - t0
        if age > 2200:
            a.banner = None
            return
        sc = 1 + max(0, 1 - age / 160) * 0.7
        alpha = int(255 * min(1, (2200 - age) / 400))
        t = F['big'].render(text, True, col)
        sh = F['big'].render(text, True, (0, 0, 0))
        if sc > 1.01:
            t = pg.transform.smoothscale(t, (int(t.get_width() * sc), int(t.get_height() * sc)))
            sh = pg.transform.smoothscale(sh, t.get_size())
        t.set_alpha(alpha)
        sh.set_alpha(alpha)
        y = int(HEIGHT * 0.66)
        screen.blit(sh, sh.get_rect(center=(HALF_WIDTH + 3, y + 3)))
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, y)))

    def draw_round_end(self, screen, F):
        a = self.a
        if a.phase != 'end':
            return
        if a.winner is not None:
            msg, c = f"{a.name(a.winner)} REMPORTE LA MANCHE", a.color(a.winner)
            if a.team_mode and a.winner == a.team_of(a.me):
                msg = f"VICTOIRE ! {a.name(a.winner)} REMPORTE LA MANCHE"
        else:
            msg, c = "MANCHE NULLE : PERSONNE NE SURVIT", GREY
        t = F['big'].render(msg, True, c)
        sh = F['big'].render(msg, True, (0, 0, 0))
        screen.blit(sh, sh.get_rect(center=(HALF_WIDTH + 3, int(HEIGHT * 0.34) + 3)))
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.34))))

    def draw_dead(self, screen, F, now):
        a = self.a
        veil = pg.Surface((WIDTH, 70), pg.SRCALPHA)
        veil.fill((50, 0, 0, 160))
        screen.blit(veil, (0, HEIGHT - 160))
        if a.survival:
            line1 = "TU ES MORT  -  EN ATTENTE DE LA FIN DE LA MANCHE"
        else:
            left = max(0, 3500 - (now - a.my_death_t))
            line1 = f"TU ES MORT  -  REAPPARITION DANS {left // 1000 + 1}s"
        t = F['hud_big'].render(line1, True, RED)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, HEIGHT - 140)))
        who = a.name(a.spectate) if a.spectate else '...'
        sub = f"SPECTATEUR : {who}   -   CLIC : JOUEUR SUIVANT   -   TAB : SCORES" if a.survival else \
            f"CAMERA SUR TON TUEUR : {who}"
        t = F['hud'].render(sub, True, WHITE)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, HEIGHT - 114)))
        k = a.last_attacker
        if k in a.roster and k != a.me and now - a.my_death_t < 4000:        # carte du tueur
            r = a.roster[k]
            from soldier import soldier_frames
            from arena import GUNS
            rect = pg.Rect(WIDTH - 250, HEIGHT - 280, 230, 110)
            panel(screen, rect, a.color(k), 200)
            try:
                img = soldier_frames(r['col'], r.get('cw', 'pistolet'))['views'][0][0]
                img = pg.transform.smoothscale(img, (int(img.get_width() * 96 / img.get_height()), 96))
                screen.blit(img, (rect.x + 6, rect.y + 7))
            except Exception:
                pass
            screen.blit(F['mono'].render("TUE PAR", True, GREY), (rect.x + 90, rect.y + 10))
            screen.blit(F['mono_b'].render(r['n'][:12], True, a.color(k)), (rect.x + 90, rect.y + 26))
            screen.blit(F['mono'].render(GUNS.get(r.get('cw'), {}).get('label', '')[:16], True, WHITE),
                        (rect.x + 90, rect.y + 50))
            screen.blit(F['mono'].render(f"IL LUI RESTE {r.get('hp', 0)} PV", True, GOLD), (rect.x + 90, rect.y + 70))

    # ================================================================ MAGASIN
    def shop_layout(self):
        from arena import SHOP_GUNS
        rect = pg.Rect(HALF_WIDTH - 400, 56, 800, 440)
        cards = []
        cw, ch = 148, 250
        for i, gname in enumerate(SHOP_GUNS):
            r = pg.Rect(rect.x + 18 + i * (cw + 8), rect.y + 66, cw, ch)
            cards.append((r, gname))
        util = [(pg.Rect(rect.x + 18, rect.y + 330, 248, 60), 'armor'),
                (pg.Rect(rect.x + 276, rect.y + 330, 248, 60), 'grenade'),
                (pg.Rect(rect.x + 534, rect.y + 330, 248, 60), 'ammo')]
        return rect, cards, util

    def shop_event(self, event):
        a = self.a
        from arena import SHOP_GUNS
        if event.type == pg.KEYDOWN:
            if event.key in (pg.K_b, pg.K_ESCAPE, pg.K_RETURN):
                a.close_shop()
                return True
            keys = [(pg.K_1, pg.K_KP1, pg.K_AMPERSAND), (pg.K_2, pg.K_KP2, 233), (pg.K_3, pg.K_KP3, pg.K_QUOTEDBL),
                    (pg.K_4, pg.K_KP4, pg.K_QUOTE), (pg.K_5, pg.K_KP5, pg.K_LEFTPAREN), (pg.K_6, pg.K_KP6, pg.K_MINUS),
                    (pg.K_7, pg.K_KP7, 232), (pg.K_8, pg.K_KP8, pg.K_UNDERSCORE)]
            for i, ks in enumerate(keys):
                if event.key in ks:
                    if i < len(SHOP_GUNS):
                        g = SHOP_GUNS[i]
                        owned = g in a.roster.get(a.me, {}).get('w', {})
                        a.request_buy(('up_' + g) if owned else g)
                    else:
                        a.request_buy(['armor', 'grenade', 'ammo'][i - len(SHOP_GUNS)])
            return True
        if event.type == pg.MOUSEMOTION:
            self.shop_hover = None
            for rr, item in a.shop_rects:
                if rr.collidepoint(event.pos):
                    self.shop_hover = item
            return True
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for rr, item in a.shop_rects:
                if rr.collidepoint(event.pos):
                    a.request_buy(item)
                    break
            return True
        return True

    def draw_shop(self, screen):
        a = self.a
        F = self.fonts()
        from arena import GUNS, price_of, UP_MAX
        from soldier import gun_side
        me = a.roster.get(a.me, {})
        money = me.get('money', 0)
        rect, cards, util = self.shop_layout()
        veil = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        veil.fill((0, 0, 0, 120))
        screen.blit(veil, (0, 0))
        panel(screen, rect, GOLD, 225)
        screen.blit(F['head'].render("ARMURERIE", True, GOLD), (rect.x + 20, rect.y + 12))
        t = F['hud_big'].render(f"$ {money}", True, GOLD)
        screen.blit(t, t.get_rect(topright=(rect.right - 20, rect.y + 14)))
        open_buy = a.can_buy(a.me)
        t = F['hud'].render(f"FERMETURE DANS {a.buy_time_left() // 1000 + 1}s" if open_buy else
                            "HORS PHASE D'ACHAT : MUNITIONS SEULEMENT", True, GREY if open_buy else (255, 150, 90))
        screen.blit(t, t.get_rect(topright=(rect.right - 20, rect.y + 38)))
        a.shop_rects = []
        lk = a.life_key(a.me)
        mx, my = pg.mouse.get_pos()
        for i, (r, gname) in enumerate(cards):
            owned = gname in me.get('w', {})
            lvl = me.get('w', {}).get(gname, 0)
            hover = r.collidepoint(mx, my)
            if hover:
                pg.draw.rect(screen, GOLD, r.inflate(6, 6), 2, border_radius=8)
            pg.draw.rect(screen, (24, 34, 46) if not hover else (44, 54, 66), r, border_radius=6)
            pg.draw.rect(screen, GOLD if owned else (80, 100, 120), r, 2 if owned else 1, border_radius=6)
            screen.blit(F['hud_big'].render(str(i + 1), True, GOLD), (r.x + 8, r.y + 6))
            icon = gun_side(gname, r.width - 20)
            screen.blit(icon, icon.get_rect(center=(r.centerx, r.y + 62)))
            lab = GUNS[gname]['label']
            for j, wd in enumerate(lab.split(' ', 1) if len(lab) > 13 else [lab]):
                t = F['mono'].render(wd, True, WHITE)
                screen.blit(t, t.get_rect(center=(r.centerx, r.y + 104 + j * 15)))
            for j, (nm, v) in enumerate(zip(('DEGATS', 'CADENCE', 'PORTEE'), GUNS[gname]['stats'])):
                y = r.y + 138 + j * 20
                screen.blit(F['mono'].render(nm, True, GREY), (r.x + 8, y))
                bar(screen, r.x + 74, y + 4, r.width - 84, 7, v * (1 + 0.25 * lvl * (j == 0)),
                    GOLD if j == 0 and lvl else CYAN)
            # bouton : acheter, ou améliorer
            item = ('up_' + gname) if owned else gname
            price = price_of(me, item, lk) if me and open_buy else None
            btn = pg.Rect(r.x + 8, r.bottom - 46, r.width - 16, 38)
            can = price is not None and money >= price
            hov = btn.collidepoint(mx, my)
            pg.draw.rect(screen, (90, 70, 20) if can and hov else ((50, 44, 24) if can else (34, 36, 40)), btn,
                         border_radius=5)
            pg.draw.rect(screen, GOLD if can else (70, 70, 76), btn, 1, border_radius=5)
            if owned and price is None:
                txt = "MAXIMUM" if lvl >= UP_MAX else "ACHETE"
            elif owned:
                txt = f"AMELIORER ${price}"
            elif price is not None:
                txt = f"ACHETER ${price}"
            else:
                txt = "-"
            t = F['mono'].render(txt, True, GOLD if can else GREY)
            screen.blit(t, t.get_rect(center=btn.center))
            for j in range(UP_MAX):                     # niveau d'amélioration
                c = GOLD if j < lvl else (60, 64, 72)
                pg.draw.circle(screen, c, (r.right - 14 - j * 12, r.y + 14), 4)
            a.shop_rects.append((btn, item))
            a.shop_rects.append((r, item))
        labels = {'armor': ('GILET', "Armure 100", 6),
                  'grenade': ('GRENADE', "Touche G (max 2)", 7),
                  'ammo': ('MUNITIONS', "Toutes armes - a tout moment", 8)}
        for r, item in util:
            price = price_of(me, item, lk) if me and (open_buy or item == 'ammo') else None
            if item == 'grenade' and a.game.player.ammo.get('grenade', 0) >= 2:
                price = None
            can = price is not None and money >= price
            hover = r.collidepoint(mx, my)
            pg.draw.rect(screen, (44, 54, 66) if hover else (24, 34, 46), r, border_radius=6)
            pg.draw.rect(screen, GOLD if can else (80, 100, 120), r, 1, border_radius=6)
            name, desc, key = labels[item]
            screen.blit(F['hud_big'].render(str(key), True, GOLD), (r.x + 10, r.y + 8))
            screen.blit(F['hud_big'].render(name, True, WHITE), (r.x + 34, r.y + 8))
            screen.blit(F['mono'].render(desc, True, GREY), (r.x + 34, r.y + 34))
            t = F['hud_big'].render(f"${price}" if price is not None else "-", True, GOLD if can else GREY)
            screen.blit(t, t.get_rect(midright=(r.right - 14, r.y + 18)))
            a.shop_rects.append((r, item))
        t = F['hud'].render("CLIC OU CHIFFRE : ACHETER / AMELIORER   -   B, ECHAP : FERMER   -   "
                            "ARMES ET AMELIORATIONS GARDEES TOUTE LA PARTIE", True, GREY)
        screen.blit(t, t.get_rect(midbottom=(rect.centerx, rect.bottom - 12)))
        self.draw_cursor(screen, mx, my)

    def draw_cursor(self, screen, mx, my):
        """Pointeur de la souris (logo doré) pour choisir les armes : le curseur du système est caché en jeu."""
        now = pg.time.get_ticks()
        a = self.a
        over = any(r.collidepoint(mx, my) for r, _ in a.shop_rects)
        pts = [(mx, my), (mx, my + 22), (mx + 6, my + 16), (mx + 11, my + 26), (mx + 15, my + 24), (mx + 10, my + 14),
               (mx + 18, my + 14)]
        pg.draw.polygon(screen, (0, 0, 0), [(x + 2, y + 2) for x, y in pts])
        pg.draw.polygon(screen, GOLD if over else WHITE, pts)
        pg.draw.polygon(screen, (60, 40, 0), pts, 1)
        if over:                                         # anneau qui tourne : on peut cliquer ici
            r = 16 + int(2 * math.sin(now * 0.01))
            for i in range(3):
                a0 = now * 0.006 + i * math.tau / 3
                pg.draw.arc(screen, GOLD, (mx - r + 6, my - r + 10, r * 2, r * 2), a0, a0 + 1.2, 2)

    # ================================================================ SCORES / PODIUM
    def sorted_rows(self):
        a = self.a
        key = {'SURVIE': lambda r: (-r['rw'], -r['k'], r['d']), 'MATCH A MORT': lambda r: (-r['k'], r['d']),
               'EN EQUIPE': lambda r: (r.get('tm') or 'Z', -r['k'], r['d']),
               'BOMBE': lambda r: (r.get('tm') or 'Z', -r['k'], r['d']),
               'COURSE AUX ARMES': lambda r: (-r['gg'], -r['k']), 'ROI DE LA COLLINE': lambda r: (-r['pts'], -r['k'])}
        return sorted(a.roster.items(), key=lambda kv: key[a.mode](kv[1]))

    def draw_scores(self, screen, F):
        a = self.a
        rows = self.sorted_rows()
        main_col = {'SURVIE': ('MANCHES', 'rw'), 'MATCH A MORT': ('FRAGS', 'k'), 'COURSE AUX ARMES': ('ARME', 'gg'),
                    'EN EQUIPE': ('EQUIPE', 'k'), 'BOMBE': ('EQUIPE', 'k'),
                    'ROI DE LA COLLINE': ('POINTS', 'pts')}[a.mode]
        h = 76 + 28 * len(rows)
        rect = pg.Rect(HALF_WIDTH - 330, max(60, HALF_HEIGHT - h // 2), 660, h)
        panel(screen, rect, (120, 200, 255), 220)
        screen.blit(F['hud_big'].render(f"{a.mode}", True, CYAN), (rect.x + 20, rect.y + 10))
        cols = [(rect.x + 20, 'JOUEUR'), (rect.x + 250, main_col[0]), (rect.x + 340, 'FRAGS'), (rect.x + 410, 'MORTS'),
                (rect.x + 480, 'TETES'), (rect.x + 550, '$')]
        for x, lb in cols:
            screen.blit(F['mono'].render(lb, True, GREY), (x, rect.y + 40))
        y = rect.y + 60
        for cid, r in rows:
            c = a.color(cid) if r['alive'] else tuple(v // 2 for v in a.color(cid))
            if cid == a.me:
                pg.draw.rect(screen, (40, 50, 30), (rect.x + 10, y - 2, rect.width - 20, 26))
            name = r['n'] + ('  (BOT)' if r['bot'] else '')
            main = r[main_col[1]] + (1 if main_col[1] == 'gg' else 0)
            if a.team_mode:
                from arena import TEAMS
                main = TEAMS[r['tm']][0] if r.get('tm') else '-'
            vals = [name, str(main), str(r['k']), str(r['d']), str(r['st']['hs']), str(r['money'])]
            for (x, _), v in zip(cols, vals):
                screen.blit(F['hud_big'].render(v, True, c), (x, y))
            y += 28

    def draw_podium(self, screen, F, now):
        a = self.a
        from soldier import soldier_frames
        rows = self.sorted_rows()
        veil = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        veil.fill((4, 6, 12, 215))
        screen.blit(veil, (0, 0))
        w = a.match_winner
        title = f"VICTOIRE DE {a.name(w)} !" if w else "FIN DU MATCH"
        if a.team_mode and w:
            title = f"VICTOIRE DE L'EQUIPE {a.name(w)} !"
            rows = sorted([kv for kv in rows if kv[1].get('tm') == w], key=lambda kv: -kv[1]['k']) + \
                [kv for kv in rows if kv[1].get('tm') != w]
        t = F['big'].render(title, True, a.color(w) if w else WHITE)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, 40)))
        # confettis
        if len(a.confetti) < 140:
            for _ in range(4):
                a.confetti.append([random.uniform(0, WIDTH), -10, random.uniform(-0.5, 0.5), random.uniform(1.5, 3.5),
                                   random.choice([GOLD, (255, 90, 90), (90, 200, 255), (140, 255, 140), WHITE])])
        for c in a.confetti:
            c[0] += c[2]
            c[1] += c[3]
            if c[1] > HEIGHT:
                c[1] = -10
            pg.draw.rect(screen, c[4], (int(c[0]), int(c[1]), 4, 7))
        # podium (3 premiers)
        if w in a.roster:                                # le vainqueur toujours sur la plus haute marche
            rows = [(w, a.roster[w])] + [kv for kv in rows if kv[0] != w]
        places = [(0, HALF_WIDTH, 120, GOLD), (1, HALF_WIDTH - 170, 90, (200, 205, 215)),
                  (2, HALF_WIDTH + 170, 64, (205, 130, 70))]
        base_y = 330
        for idx, cx, hgt, col in places:
            if idx >= len(rows):
                continue
            cid, r = rows[idx]
            ped = pg.Rect(cx - 70, base_y - hgt, 140, hgt)
            pg.draw.rect(screen, (30, 34, 44), ped)
            pg.draw.rect(screen, col, ped, 3)
            t = F['big'].render(str(idx + 1), True, col)
            screen.blit(t, t.get_rect(center=ped.center))
            try:
                img = soldier_frames(r['col'], r.get('cw', 'pistolet'))['views'][0][0]
                sh = 150 if idx == 0 else 125
                img = pg.transform.smoothscale(img, (int(img.get_width() * sh / img.get_height()), sh))
                bob = int(math.sin(now * 0.004 + idx) * 3)
                screen.blit(img, img.get_rect(midbottom=(cx, ped.top + bob)))
            except Exception:
                pass
            t = F['hud_big'].render(r['n'], True, a.color(cid))
            screen.blit(t, t.get_rect(center=(cx, base_y + 16)))
        # distinctions
        def best(fn):
            return max(a.roster, key=lambda c: fn(a.roster[c])) if a.roster else None
        awards = [("TIREUR D'ELITE", best(lambda r: r['st']['hs']), lambda r: f"{r['st']['hs']} tirs a la tete"),
                  ("MACHINE DE GUERRE", best(lambda r: r['st']['dmg']), lambda r: f"{r['st']['dmg']} degats"),
                  ("SERIE INFERNALE", best(lambda r: r['st']['sk']), lambda r: f"{r['st']['sk']} frags d'affilee"),
                  ("INTOUCHABLE", best(lambda r: (-r['d'], r['k'])), lambda r: f"{r['d']} morts seulement")]
        for i, (lab, cid, fn) in enumerate(awards):
            if cid is None:
                continue
            r = a.roster[cid]
            rr = pg.Rect(30 + i * 240, 380, 220, 64)
            panel(screen, rr, a.color(cid), 200)
            screen.blit(F['mono'].render(lab, True, GOLD), (rr.x + 10, rr.y + 6))
            screen.blit(F['mono_b'].render(r['n'][:14], True, a.color(cid)), (rr.x + 10, rr.y + 22))
            screen.blit(F['mono'].render(fn(r), True, WHITE), (rr.x + 10, rr.y + 44))
        # tableau final compact
        y = 458
        for i, (cid, r) in enumerate(rows[:6]):
            acc = int(100 * r['st']['hits'] / max(1, r['st']['shots']))
            line = f"{i + 1}. {r['n'][:10]:<10} F{r['k']:>3} M{r['d']:>3} TETES{r['st']['hs']:>3} PREC.{acc:>3}%"
            t = F['mono'].render(line, True, a.color(cid))
            screen.blit(t, (20 + (i // 3) * (WIDTH // 2), y + (i % 3) * 18))
        t = F['hud'].render(f"RETOUR AU SALON DANS {a.time_left() // 1000 + 1}s", True, GREY)
        screen.blit(t, t.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 6)))
