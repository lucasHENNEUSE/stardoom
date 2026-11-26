"""Menus de STARDOOM : menu principal animé, page des COMMANDES, choix de la difficulté, fond partagé.

Thème : horreur spatiale. Fond vidéo assombri et teinté de rouge, vignette, lignes de balayage,
braises qui montent, éclairs, titre qui « glitche » ; panneaux holographiques cyan comme le HUD du casque.
"""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES

RED = (220, 34, 30)
RED_DIM = (120, 18, 16)
CYAN = (90, 225, 255)
CYAN_DIM = (40, 110, 140)
BONE = (225, 214, 190)
GREY = (120, 116, 112)
AMBER = (255, 196, 90)

FONT_DIR = 'resources/fonts/'


def load_font(name, size):
    try:
        return pg.font.Font(FONT_DIR + name, size)
    except (FileNotFoundError, OSError):
        return pg.font.SysFont('arialnarrow,arial', size, bold=True)


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


TIPS = [
    "Une paroi qui sonne creux cache un tresor : approche-toi et appuie sur E.",
    "La montre tactique (TAB) affiche tous les etages, tes objectifs et tes statistiques.",
    "Espace pour sauter : franchis un rebord, un baril, ou sors d'un mauvais pas.",
    "Les bornes O2 vertes remplissent ta reserve d'air dans les zones depressurisees.",
    "Un coup de couteau (V) dans le dos d'un ennemi qui ne t'a pas vu le tue net.",
    "Tire dans la tete : les degats sont plus que doubles.",
    "Le fusil a plasma surchauffe : surveille la jauge CHALEUR.",
    "Fin de niveau : une fois les objectifs remplis, actionne le gros bouton mural.",
    "Dans la jeep, C bascule entre le poste de pilotage et la vue exterieure.",
    "Les barils explosent : attire les monstres pres d'eux.",
]

MENU_DESC = {
    'CONTINUER': "Reprendre au dernier point de passage",
    'JOUER': "Commencer la campagne : 10 chapitres",
    'NOUVELLE PARTIE': "Recommencer la campagne depuis le debut",
    'CHAPITRES': "Acceder directement a un chapitre ou a un niveau",
    'COMMANDES': "Toutes les touches : deplacements, armes, montre, jeep...",
    'TRESORS': "Ta collection d'objets maudits, caches dans les parois creuses",
    'MULTIJOUEUR': "Cooperatif a deux, ou ARENE : match a mort par manches contre ton ami et des bots",
    'PARAMETRES': "Audio, controles, video, confort",
    'QUITTER': "Retourner sur la terre ferme",
}


class MenuFX:
    """Fond animé partagé par tous les menus."""

    def __init__(self, game):
        self.game = game
        self.embers = [self._ember(True) for _ in range(70)]
        self.flash = 0.0
        self.next_flash = pg.time.get_ticks() + random.randint(5000, 9000)
        self.glitch_until = 0
        self.next_glitch = pg.time.get_ticks() + 2500
        # surfaces fixes : vignette, lignes de balayage, voile rouge
        self.vignette = pg.Surface(RES, pg.SRCALPHA)
        for i in range(40):
            k = i / 40
            a = int(220 * (1 - k) ** 2.2)
            pg.draw.rect(self.vignette, (0, 0, 0, a), (int(k * 260), int(k * 150), WIDTH - 2 * int(k * 260),
                                                        HEIGHT - 2 * int(k * 150)), 8)
        self.scan = pg.Surface(RES, pg.SRCALPHA)
        for y in range(0, HEIGHT, 3):
            pg.draw.line(self.scan, (0, 0, 0, 46), (0, y), (WIDTH, y))
        self.tint = pg.Surface(RES, pg.SRCALPHA)
        self.tint.fill((60, 0, 0, 70))
        self.fog = []
        for i in range(3):
            s = pg.Surface((WIDTH * 2, 160), pg.SRCALPHA)
            rng = random.Random(i)
            for _ in range(40):
                x, y = rng.uniform(0, WIDTH * 2), rng.uniform(40, 120)
                r = rng.uniform(40, 120)
                pg.draw.ellipse(s, (90, 20, 20, 10), (x - r, y - r / 3, 2 * r, r / 1.5))
            self.fog.append(s)

    @staticmethod
    def _ember(initial=False):
        return [random.uniform(0, WIDTH), random.uniform(0, HEIGHT) if initial else HEIGHT + 5,
                random.uniform(-0.02, 0.02), random.uniform(-0.07, -0.025), random.uniform(0, 6.28),
                random.choice((1, 2, 2, 3)), random.choice(((255, 120, 40), (255, 70, 20), (255, 190, 90)))]

    def update(self, dt):
        now = pg.time.get_ticks()
        for e in self.embers:
            e[4] += dt * 0.003
            e[0] += e[2] * dt + math.sin(e[4]) * 0.25
            e[1] += e[3] * dt
            if e[1] < -10:
                e[:] = self._ember()
        if now > self.next_flash:                    # éclair (double)
            self.flash = 1.0
            self.next_flash = now + random.randint(7000, 14000)
            self.flash2 = now + 160
        if getattr(self, 'flash2', 0) and now > self.flash2:
            self.flash = max(self.flash, 0.6)
            self.flash2 = 0
        self.flash = max(0.0, self.flash - dt * 0.004)
        if now > self.next_glitch:
            self.glitch_until = now + random.randint(90, 220)
            self.next_glitch = now + random.randint(2500, 6000)

    def glitching(self):
        return pg.time.get_ticks() < self.glitch_until

    def draw_background(self, screen, frame=None):
        now = pg.time.get_ticks()
        if frame is not None:
            screen.blit(frame, (0, 0))
            screen.blit(self.tint, (0, 0))
        else:
            screen.fill((10, 3, 4))
            glow = pg.Surface(RES, pg.SRCALPHA)
            r = 330 + 20 * math.sin(now * 0.0015)
            pg.draw.circle(glow, (110, 0, 0, 45), (HALF_WIDTH, HALF_HEIGHT + 40), int(r))
            pg.draw.circle(glow, (160, 10, 10, 30), (HALF_WIDTH, HALF_HEIGHT + 40), int(r * 0.6))
            screen.blit(glow, (0, 0))
        for i, f in enumerate(self.fog):              # brume rouge qui dérive
            off = int((now * (0.008 + i * 0.006)) % WIDTH)
            y = HEIGHT - 170 - i * 50
            screen.blit(f, (-off, y))
        for x, y, _, _, ph, sz, col in self.embers:
            a = 0.5 + 0.5 * math.sin(ph * 3)
            c = tuple(int(v * (0.5 + 0.5 * a)) for v in col)
            pg.draw.circle(screen, c, (int(x), int(y)), sz)
        screen.blit(self.vignette, (0, 0))
        screen.blit(self.scan, (0, 0))
        if self.flash > 0.02:
            fl = pg.Surface(RES, pg.SRCALPHA)
            fl.fill((200, 210, 255, int(90 * self.flash)))
            screen.blit(fl, (0, 0))


class MenuUI:
    def __init__(self, game):
        self.game = game
        self.fx = MenuFX(game)
        self.f_title = load_font('titre.ttf', 88)
        self.f_sub = load_font('hud.ttf', 15)
        self.f_item = load_font('titre.ttf', 32)
        self.f_item_small = load_font('titre.ttf', 30)
        self.f_desc = load_font('texte.ttf', 15)
        self.f_desc_s = load_font('texte.ttf', 13)
        self.f_row = load_font('titre.ttf', 32)
        self.f_hud = load_font('hud.ttf', 14)
        self.f_hud_big = load_font('hud.ttf', 18)
        self.f_key = load_font('hud.ttf', 13)
        self.f_head = load_font('titre.ttf', 26)
        self.f_big = load_font('titre.ttf', 44)
        self.sel_anim = {}
        self.last_index = None
        self.open_t = pg.time.get_ticks()
        self.tip_i = random.randrange(len(TIPS))
        self.tip_t = pg.time.get_ticks()
        self._cache = {}
        self.controls_t = 0

    # ------------------------------------------------------------ outils
    def text(self, font, s, col):
        key = (id(font), s, col)
        t = self._cache.get(key)
        if t is None:
            t = font.render(s, True, col)
            if len(self._cache) > 600:
                self._cache.clear()
            self._cache[key] = t
        return t

    def glow_text(self, screen, font, s, col, center, glow_col=None, radius=3):
        """Texte avec halo (copies décalées translucides)."""
        g = glow_col or tuple(c // 3 for c in col)
        base = font.render(s, True, g)
        base.set_alpha(90)
        r = base.get_rect(center=center)
        for dx, dy in ((-radius, 0), (radius, 0), (0, -radius), (0, radius), (-2, -2), (2, 2)):
            screen.blit(base, r.move(dx, dy))
        t = self.text(font, s, col)
        screen.blit(t, t.get_rect(center=center))
        return r

    def holo_frame(self, screen, rect, col=CYAN, alpha=150, title=None, k=1.0):
        """Panneau holographique (coins coupés, comme le HUD du casque)."""
        r = pg.Rect(rect)
        c = 12
        pts = [(r.left + c, r.top), (r.right, r.top), (r.right, r.bottom - c), (r.right - c, r.bottom),
               (r.left, r.bottom), (r.left, r.top + c)]
        bg = pg.Surface((r.w + 2, r.h + 2), pg.SRCALPHA)
        pg.draw.polygon(bg, (4, 14, 20, int(alpha * k)), [(x - r.left, y - r.top) for x, y in pts])
        screen.blit(bg, r.topleft)
        dim = tuple(int(v * 0.55) for v in col)
        pg.draw.polygon(screen, dim, pts, 1)
        pg.draw.line(screen, col, (r.left + c, r.top), (r.left + c + 60, r.top), 3)
        pg.draw.line(screen, col, (r.right - 50, r.bottom), (r.right - c, r.bottom), 3)
        if title:
            t = self.text(self.f_head, title, col)
            screen.blit(t, (r.left + 16, r.top + 6))
            pg.draw.line(screen, dim, (r.left + 16, r.top + 38), (r.right - 16, r.top + 38), 1)

    def keycap(self, screen, label, x, y):
        """Touche de clavier dessinée (relief, ombre). Renvoie la largeur."""
        t = self.text(self.f_key, label, (235, 240, 245))
        w = max(26, t.get_width() + 14)
        pg.draw.rect(screen, (8, 10, 12), (x + 1, y + 3, w, 22), border_radius=4)
        pg.draw.rect(screen, (58, 64, 72), (x, y, w, 22), border_radius=4)
        pg.draw.rect(screen, (92, 100, 110), (x + 2, y + 1, w - 4, 15), border_radius=3)
        pg.draw.rect(screen, (130, 140, 150), (x, y, w, 22), 1, border_radius=4)
        screen.blit(t, t.get_rect(center=(x + w // 2, y + 9)))
        return w

    def draw_title(self, screen, center, scale=1.0):
        """STARDOOM : lettres rouges avec halo qui pulse, coulures de sang, glitch chromatique."""
        now = pg.time.get_ticks()
        font = self.f_title
        pulse = 0.75 + 0.25 * math.sin(now * 0.003)
        title = "STARDOOM"
        glow = font.render(title, True, (int(160 * pulse), 0, 0))
        glow.set_alpha(110)
        r = glow.get_rect(center=center)
        for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5), (-3, 3), (3, -3)):
            screen.blit(glow, r.move(dx, dy))
        if self.fx.glitching():                       # décalage rouge / cyan
            off = random.randint(4, 10)
            for col, d in (((255, 0, 40), -off), ((0, 230, 255), off)):
                g = font.render(title, True, col)
                g.set_alpha(150)
                screen.blit(g, r.move(d, random.randint(-2, 2)))
        main = font.render(title, True, (235, 40, 30))
        # dégradé vertical sur les lettres (rouge vif en haut -> sang sombre en bas)
        grad = pg.Surface(main.get_size(), pg.SRCALPHA)
        h = main.get_height()
        for y in range(h):
            k = y / h
            grad.fill((255, int(255 - 150 * k), int(255 - 160 * k), 255), (0, y, main.get_width(), 1))
        main.blit(grad, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        if self.fx.glitching():                       # tranche décalée
            sl = random.randint(10, h - 20)
            band = main.subsurface((0, sl, main.get_width(), 8)).copy()
            screen.blit(main, r)
            screen.blit(band, (r.x + random.randint(-14, 14), r.y + sl))
        else:
            screen.blit(main, r)
        rng = random.Random(7)                        # coulures de sang sous les lettres
        for i in range(9):
            x = r.left + 20 + i * (r.width - 40) / 8 + rng.uniform(-8, 8)
            L = 6 + 14 * (0.5 + 0.5 * math.sin(now * 0.0007 + i * 1.7))
            pg.draw.line(screen, (120, 0, 0), (x, r.bottom - 18), (x, r.bottom - 18 + L), 3)
            pg.draw.circle(screen, (140, 0, 0), (int(x), int(r.bottom - 18 + L)), 3)
        return r

    # ------------------------------------------------------------ menu principal
    def draw_main(self, screen, options, index, frame=None, reveal=True):
        g = self.game
        dt = g.clock.get_time() or 33
        self.fx.update(dt)
        self.fx.draw_background(screen, frame)
        now = pg.time.get_ticks()
        if frame is None:                              # (sans vidéo : notre propre titre)
            tr = self.draw_title(screen, (HALF_WIDTH, 150))
            sub_y = tr.bottom
        else:                                          # la vidéo porte déjà le logo STARDOOM
            sub_y = 352
        sub = self.text(self.f_sub, "H O R R E U R   S P A T I A L E   -   1 0   C H A P I T R E S", (220, 170, 160))
        sb = pg.Surface((sub.get_width() + 40, 24), pg.SRCALPHA)
        sb.fill((0, 0, 0, 140))
        screen.blit(sb, sb.get_rect(center=(HALF_WIDTH, sub_y)))
        screen.blit(sub, sub.get_rect(center=(HALF_WIDTH, sub_y)))
        if not hasattr(self, '_face'):
            self._face = pg.transform.smoothscale(g.logo_overlay, (104, 104))
        bob = int(3 * math.sin(now * 0.002))
        screen.blit(self._face, (WIDTH - 118, 12 + bob))
        if not reveal:
            if (now // 500) % 2 == 0:
                t = self.text(self.f_hud_big, "APPUIE SUR UNE TOUCHE", BONE)
                screen.blit(t, t.get_rect(center=(HALF_WIDTH, 440)))
            g.menu_rects = []
            self.last_index = None
            return
        if self.last_index is None:
            self.open_t = now
        if index != self.last_index:
            if self.last_index is not None and g.sound.ui_blips:
                b = g.sound.ui_blips[index % len(g.sound.ui_blips)]
                b.set_volume(0.35 * g.sound.sfx_level())
                b.play()
            self.last_index = index
        # barre de menu horizontale (holographique) sous le logo
        bar_y = 418
        panel = pg.Rect(24, bar_y - 34, WIDTH - 48, 68)
        self.holo_frame(screen, panel, RED, alpha=170)
        if not hasattr(self, '_row_fonts'):
            self._row_fonts = {}
        for size in range(26, 15, -1):                 # la plus grande taille qui tient sans chevauchement
            font = self._row_fonts.get(size)
            if font is None:
                font = self._row_fonts[size] = load_font('titre.ttf', size)
            if sum(font.size(o)[0] for o in options) + 40 * (len(options) - 1) <= panel.w - 60:
                break
        widths = [font.size(o)[0] for o in options]
        gap = (panel.w - 40 - sum(widths)) / max(1, len(options) - 1) if len(options) > 1 else 0
        gap = min(gap, 70)
        total = sum(widths) + gap * (len(options) - 1)
        x = HALF_WIDTH - total / 2
        g.menu_rects = []
        for i, opt in enumerate(options):
            k = ease_out((now - self.open_t - i * 80) / 420)
            a = self.sel_anim.get(opt, 0.0)
            a += ((1.0 if i == index else 0.0) - a) * min(1.0, dt * 0.015)
            self.sel_anim[opt] = a
            w = widths[i]
            cx = x + w / 2
            yy = bar_y + int((1 - k) * 40) - int(4 * a)
            if a > 0.02:                               # lueur + soulignement qui s'étire
                hl = pg.Surface((int(w + 30), 52), pg.SRCALPHA)
                for yy2 in range(52):
                    al = int(110 * a * (1 - abs(yy2 - 26) / 26))
                    pg.draw.line(hl, (170, 14, 14, al), (0, yy2), (hl.get_width(), yy2))
                screen.blit(hl, hl.get_rect(center=(cx, bar_y)))
                lw = int((w + 16) * a)
                pg.draw.line(screen, RED, (cx - lw / 2, bar_y + 22), (cx + lw / 2, bar_y + 22), 3)
            col = (255, 255, 255) if i == index else (190, 178, 170)
            t = self.text(font, opt, col).copy()
            t.set_alpha(int(255 * k))
            screen.blit(t, t.get_rect(center=(cx, yy)))
            if i == index:                             # chevrons animés au-dessus
                ch = int(4 * math.sin(now * 0.008))
                pg.draw.polygon(screen, RED, [(cx - 8, bar_y - 40 + ch), (cx + 8, bar_y - 40 + ch), (cx, bar_y - 31 + ch)])
            g.menu_rects.append(pg.Rect(int(x - gap / 2), bar_y - 30, int(w + gap), 60))
            x += w + gap
        desc = MENU_DESC.get(options[index], "")
        d = self.text(self.f_desc, desc, AMBER)
        screen.blit(d, d.get_rect(center=(HALF_WIDTH, bar_y + 50)))
        hint = self.text(self.f_hud, "FLECHES : CHOISIR    ENTREE : VALIDER    SOURIS : CLIQUER", CYAN_DIM)
        screen.blit(hint, hint.get_rect(center=(HALF_WIDTH, bar_y + 74)))
        # astuce qui tourne en bas
        if now - self.tip_t > 6000:
            self.tip_t = now
            self.tip_i = (self.tip_i + 1) % len(TIPS)
        k = min(1.0, (now - self.tip_t) / 500) * min(1.0, (6000 - (now - self.tip_t)) / 500)
        tip = self.f_desc.render("ASTUCE  >  " + TIPS[self.tip_i], True, (200, 220, 230))
        tip.set_alpha(int(255 * max(0.0, k)))
        bar = pg.Rect(0, HEIGHT - 30, WIDTH, 30)
        sh = pg.Surface(bar.size, pg.SRCALPHA)
        sh.fill((0, 0, 0, 170))
        screen.blit(sh, bar.topleft)
        pg.draw.line(screen, CYAN_DIM, (0, bar.top), (WIDTH, bar.top), 1)
        screen.blit(tip, (24, bar.top + 7))

    # ------------------------------------------------------------ page des commandes
    SECTIONS = [
        ("DEPLACEMENT", CYAN, [
            (["Z", "Q", "S", "D"], "se deplacer"),
            (["MAJ"], "courir"),
            (["ESPACE"], "sauter, se decoincer"),
            (["SOURIS"], "regarder et viser"),
        ]),
        ("COMBAT", RED, [
            (["CLIC G"], "tirer (maintenu = rafale)"),
            (["1", "2", "3", "5", "6"], "choisir son arme"),
            (["C"], "roue des armes (ou clic milieu)"),
            (["CLIC D"], "lunette du fusil de precision"),
            (["G", "V"], "grenade / couteau"),
        ]),
        ("EQUIPEMENT", AMBER, [
            (["TAB", "M"], "MONTRE TACTIQUE"),
            ([], "carte holo des etages + stats, le jeu continue"),
            (["L"], "lampe torche du casque"),
            (["4"], "extincteur (vise le feu)"),
            (["MOLETTE"], "arme suivante / zoom lunette"),
        ]),
        ("INTERACTIONS", (120, 255, 150), [
            (["E"], "portes, leviers, boutons"),
            (["E"], "sas, bouton d'ascenseur"),
            (["E", "MAINTENU"], "souder une breche"),
            (["E", "MAINTENU"], "arene : poser / desamorcer la bombe"),
        ]),
        ("JEEP", (255, 150, 90), [
            (["E"], "monter / descendre"),
            (["Z", "S"], "accelerer / freiner"),
            (["Q", "D"], "tourner"),
            (["C"], "vue interieure / exterieure"),
        ]),
        ("SYSTEME", (190, 170, 255), [
            (["ECHAP"], "pause, parametres"),
            (["F11"], "plein ecran"),
            ([], "Paroi qui sonne creux : un tresor"),
            (["B", "TAB"], "arene : magasin / scores"),
        ]),
    ]

    def draw_controls(self, screen, footer=None, ready=True):
        """Page des commandes : 6 panneaux holographiques qui apparaissent l'un après l'autre."""
        g = self.game
        dt = g.clock.get_time() or 33
        self.fx.update(dt)
        self.fx.draw_background(screen, None)
        now = pg.time.get_ticks()
        if not self.controls_t:
            self.controls_t = now
        t = now - self.controls_t
        self.glow_text(screen, self.f_big, "COMMANDES", RED, (HALF_WIDTH, 38))
        sub = self.text(self.f_sub, "MANUEL DE SURVIE DU SOLDAT  -  CASQUE MK-V", (200, 150, 140))
        screen.blit(sub, sub.get_rect(center=(HALF_WIDTH, 74)))
        cols, pw, ph = 3, 312, 196
        gx = (WIDTH - cols * pw - 2 * 14) // 2
        for i, (title, col, rows) in enumerate(self.SECTIONS):
            k = ease_out((t - i * 110) / 420)
            if k <= 0:
                continue
            cx, cy = i % cols, i // cols
            x = gx + cx * (pw + 14)
            y = 92 + cy * (ph + 12) + int((1 - k) * 30)
            self.holo_frame(screen, (x, y, pw, ph), col, alpha=165, title=title, k=k)
            for j, (keys, label) in enumerate(rows):
                ry = y + 50 + j * 28
                kx = x + 14
                for key in keys:
                    kx += self.keycap(screen, key, kx, ry) + 4
                tx = max(kx + 6, x + 14) if keys else x + 14
                avail = x + pw - 10 - tx
                tt = self.text(self.f_desc, label, (215, 225, 232))
                if tt.get_width() > avail:
                    tt = self.text(self.f_desc_s, label, (215, 225, 232))
                if tt.get_width() > avail:
                    tt = pg.transform.smoothscale(tt, (int(avail), tt.get_height()))
                screen.blit(tt, (tx, ry + 3))
            if title == "EQUIPEMENT":                 # petite montre holographique qui pulse
                wx, wy = x + pw - 34, y + 20
                p = 0.5 + 0.5 * math.sin(now * 0.005)
                pg.draw.circle(screen, (int(40 + 60 * p), int(160 + 60 * p), 255), (wx, wy), 12, 2)
                a = now * 0.004
                pg.draw.line(screen, CYAN, (wx, wy), (wx + math.cos(a) * 9, wy + math.sin(a) * 9), 2)
        if footer:
            if ready and (now // 450) % 2 == 0 or not ready:
                f = self.text(self.f_hud_big, footer, BONE if ready else CYAN)
                screen.blit(f, f.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 10)))
        g.menu_rects = []

    # ------------------------------------------------------------ difficulté
    DIFF_INFO = {'FACILE': (1, (110, 220, 120)), 'MEDIUM': (2, AMBER), 'DIFFICILE': (3, RED)}

    def draw_difficulty(self, screen, options, index, desc):
        g = self.game
        dt = g.clock.get_time() or 16
        self.fx.update(dt)
        self.fx.draw_background(screen, None)
        now = pg.time.get_ticks()
        self.glow_text(screen, self.f_big, "CHOISIS TA DIFFICULTE", RED, (HALF_WIDTH, 70))
        g.menu_rects = []
        cw, chh = 270, 250
        x0 = (WIDTH - 3 * cw - 2 * 24) // 2
        if index != self.last_index and self.last_index is not None and g.sound.ui_blips:
            g.sound.ui_blips[0].play()
        self.last_index = index
        for i, opt in enumerate(options):
            n, col = self.DIFF_INFO.get(opt, (1, BONE))
            sel = i == index
            lift = int(10 * math.sin(now * 0.006)) if sel else 0
            r = pg.Rect(x0 + i * (cw + 24), 140 - (14 if sel else 0) + lift // 3, cw, chh)
            self.holo_frame(screen, r, col if sel else tuple(v // 2 for v in col), alpha=190 if sel else 110)
            for s in range(n):                         # crânes = niveau de danger
                sx = r.centerx + (s - (n - 1) / 2) * 50
                self.skull(screen, int(sx), r.top + 70, col if sel else tuple(v // 2 for v in col))
            t = self.text(self.f_item, opt, (255, 255, 255) if sel else GREY)
            screen.blit(t, t.get_rect(center=(r.centerx, r.top + 150)))
            lines = self.wrap(desc[opt], self.f_desc, cw - 30)
            for j, ln in enumerate(lines):
                tt = self.text(self.f_desc, ln, (215, 220, 225) if sel else (130, 130, 130))
                screen.blit(tt, tt.get_rect(center=(r.centerx, r.top + 186 + j * 18)))
            g.menu_rects.append(r)
        hint = self.text(self.f_hud, "GAUCHE/DROITE OU HAUT/BAS : CHOISIR   ENTREE : COMMENCER   ECHAP : RETOUR", CYAN_DIM)
        screen.blit(hint, hint.get_rect(center=(HALF_WIDTH, HEIGHT - 40)))

    @staticmethod
    def wrap(text, font, w):
        out, cur = [], ""
        for word in text.split():
            test = (cur + " " + word).strip()
            if font.size(test)[0] <= w:
                cur = test
            else:
                out.append(cur)
                cur = word
        if cur:
            out.append(cur)
        return out

    @staticmethod
    def skull(screen, x, y, col):
        pg.draw.ellipse(screen, col, (x - 17, y - 20, 34, 32))
        pg.draw.rect(screen, col, (x - 10, y + 6, 20, 12), border_radius=3)
        for ex in (-7, 7):
            pg.draw.ellipse(screen, (10, 6, 6), (x + ex - 6, y - 8, 12, 11))
        pg.draw.polygon(screen, (10, 6, 6), [(x, y + 3), (x - 3, y + 8), (x + 3, y + 8)])
        for tx in (-6, -2, 2, 6):
            pg.draw.line(screen, (10, 6, 6), (x + tx, y + 12), (x + tx, y + 17), 1)


# =============================================================================
#  GALERIE DES TRÉSORS
# =============================================================================
def _treasure_data():
    import procedural as pr
    from map import SECRET_TREASURES, CHAPTER_LEVELS, LEVELS
    order = []
    for ch in sorted(CHAPTER_LEVELS):
        for lvl in CHAPTER_LEVELS[ch]:
            if lvl in SECRET_TREASURES:
                order.append((SECRET_TREASURES[lvl], ch, LEVELS[lvl].get('name', '')))
    return order, pr.TREASURES


def _draw_treasures(self, screen):
    g = self.game
    dt = g.clock.get_time() or 16
    self.fx.update(dt)
    self.fx.draw_background(screen, None)
    now = pg.time.get_ticks()
    if not getattr(self, 'treasure_t', 0):
        self.treasure_t = now
        self.treasure_i = getattr(self, 'treasure_i', 0)
    if not hasattr(self, '_tdata'):
        self._tdata = _treasure_data()
        self._ticons = {}
    order, info = self._tdata
    got = set(g.options['treasures'])
    self.glow_text(screen, self.f_big, "TRESORS MAUDITS", AMBER, (HALF_WIDTH, 34))
    cnt = self.text(self.f_hud_big, "COLLECTION : %d / %d" % (len(got & {t for t, _, _ in order}), len(order)), BONE)
    screen.blit(cnt, cnt.get_rect(center=(HALF_WIDTH, 70)))
    cols, cw, chh = 5, 180, 84
    x0 = (WIDTH - cols * cw - (cols - 1) * 10) // 2
    g.menu_rects = []
    for i, (tid, ch, lname) in enumerate(order):
        k = ease_out((now - self.treasure_t - i * 35) / 350)
        cx, cy = i % cols, i // cols
        r = pg.Rect(x0 + cx * (cw + 10), 88 + cy * (chh + 6) + int((1 - k) * 20), cw, chh)
        have = tid in got
        sel = i == self.treasure_i
        col = AMBER if have else (90, 90, 96)
        self.holo_frame(screen, r, col if sel else tuple(v // 2 for v in col), alpha=190 if sel else 120, k=k)
        if have:
            ic = self._ticons.get(tid)
            if ic is None:
                import procedural as pr
                ic = self._ticons[tid] = pg.transform.smoothscale(pr.make_treasure(tid), (64, 64))
            bob = int(3 * math.sin(now * 0.004 + i)) if sel else 0
            halo = pg.Surface((80, 80), pg.SRCALPHA)
            pg.draw.circle(halo, (255, 200, 90, 40 if sel else 18), (40, 40), 36)
            screen.blit(halo, (r.left + 4, r.top + 6))
            screen.blit(ic, (r.left + 12, r.top + 10 + bob))
            name = info.get(tid, (tid.upper(), ""))[0]
            for j, ln in enumerate(self.wrap(name, self.f_desc_s, cw - 90)[:3]):
                screen.blit(self.text(self.f_desc_s, ln, (240, 230, 210)), (r.left + 82, r.top + 18 + j * 16))
        else:
            q = self.text(self.f_big, "?", (70, 70, 76))
            screen.blit(q, q.get_rect(center=(r.left + 44, r.centery)))
            screen.blit(self.text(self.f_desc_s, "CHAPITRE %d" % ch, (120, 120, 126)), (r.left + 82, r.top + 30))
            screen.blit(self.text(self.f_hud, "introuvable", (90, 90, 96)), (r.left + 82, r.top + 50))
        g.menu_rects.append(r)
    tid, ch, lname = order[self.treasure_i]
    box = pg.Rect(40, HEIGHT - 76, WIDTH - 80, 50)
    self.holo_frame(screen, box, AMBER, alpha=170)
    if tid in got:
        name, desc = info.get(tid, (tid, ""))
        a = self.text(self.f_desc, name, AMBER)
        b = self.text(self.f_desc_s, desc + "   (" + lname.title() + ")", (225, 220, 210))
    else:
        a = self.text(self.f_desc, "OBJET INCONNU", (150, 150, 156))
        b = self.text(self.f_desc_s, "Cache dans : " + lname.title() + ". Cherche une paroi qui sonne creux et appuie sur E.",
                      (190, 190, 196))
    screen.blit(a, (box.left + 16, box.top + 6))
    screen.blit(b, (box.left + 16, box.top + 27))
    h = self.text(self.f_hud, "FLECHES : PARCOURIR    ECHAP : RETOUR", CYAN_DIM)
    screen.blit(h, h.get_rect(center=(HALF_WIDTH, HEIGHT - 12)))


def _treasures_event(self, event):
    """Renvoie True quand on quitte la galerie."""
    if not hasattr(self, '_tdata'):
        self._tdata = _treasure_data()
        self._ticons = {}
    n = len(self._tdata[0])
    i = getattr(self, 'treasure_i', 0)
    if event.type == pg.MOUSEMOTION:
        for j, r in enumerate(self.game.menu_rects[:n]):
            if r.collidepoint(event.pos):
                i = j
    if event.type == pg.KEYDOWN:
        if event.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_BACKSPACE):
            return True
        step = {pg.K_LEFT: -1, pg.K_q: -1, pg.K_a: -1, pg.K_RIGHT: 1, pg.K_d: 1,
                pg.K_UP: -5, pg.K_z: -5, pg.K_w: -5, pg.K_DOWN: 5, pg.K_s: 5}.get(event.key)
        if step:
            i = (i + step) % n
    if event.type == pg.MOUSEBUTTONDOWN and event.button == 3:
        return True
    if i != getattr(self, 'treasure_i', 0) and self.game.sound.ui_blips:
        self.game.sound.ui_blips[0].play()
    self.treasure_i = i
    return False


MenuUI.draw_treasures = _draw_treasures
MenuUI.treasures_event = _treasures_event


def _draw_confirm(self, screen, has_save, n_treasures, index):
    """Boîte de confirmation : NOUVELLE PARTIE efface la sauvegarde et les trésors."""
    g = self.game
    veil = pg.Surface(RES, pg.SRCALPHA)
    veil.fill((0, 0, 0, 170))
    screen.blit(veil, (0, 0))
    box = pg.Rect(0, 0, 560, 230)
    box.center = (HALF_WIDTH, HALF_HEIGHT)
    self.holo_frame(screen, box, RED, alpha=235)
    self.glow_text(screen, self.f_head, "NOUVELLE PARTIE ?", RED, (box.centerx, box.top + 34))
    lines = []
    if has_save:
        lines.append("Ta derniere sauvegarde sera effacee.")
    if n_treasures:
        lines.append("Tes %d tresor%s de collection seront perdus." % (n_treasures, "s" if n_treasures > 1 else ""))
    lines.append("Cette action est definitive.")
    for i, ln in enumerate(lines):
        t = self.text(self.f_desc, ln, BONE if i < len(lines) - 1 else AMBER)
        screen.blit(t, t.get_rect(center=(box.centerx, box.top + 78 + i * 24)))
    g.menu_rects = []
    now = pg.time.get_ticks()
    for i, label in enumerate(("OUI, TOUT EFFACER", "NON, ANNULER")):
        r = pg.Rect(0, 0, 220, 40)
        r.center = (box.centerx + (-125 if i == 0 else 125), box.bottom - 38)
        sel = i == index
        col = RED if i == 0 else CYAN
        if sel:
            glow = pg.Surface(r.inflate(16, 16).size, pg.SRCALPHA)
            glow.fill((*col, int(40 + 25 * math.sin(now * 0.008))))
            screen.blit(glow, r.inflate(16, 16).topleft)
        pg.draw.rect(screen, (10, 12, 16), r)
        pg.draw.rect(screen, col if sel else tuple(v // 2 for v in col), r, 2)
        t = self.text(self.f_desc, label, (255, 255, 255) if sel else GREY)
        screen.blit(t, t.get_rect(center=r.center))
        g.menu_rects.append(r)


MenuUI.draw_confirm = _draw_confirm


# =============================================================================
#  ÉCRAN MULTIJOUEUR (coopératif à 2)
# =============================================================================
class Lobby:
    COOP_ROWS = ['NOM', 'COULEUR', 'MODE', 'HEBERGER', 'IP', 'REJOINDRE', 'RETOUR']
    ARENA_ROWS = ['NOM', 'COULEUR', 'MODE', 'JEU', 'CARTE', 'BOTS', 'NIVEAU', 'MANCHES', 'ALLIE', 'HEBERGER', 'IP', 'REJOINDRE',
                  'LANCER', 'RETOUR']
    CYCLE = ('COULEUR', 'MODE', 'JEU', 'CARTE', 'BOTS', 'NIVEAU', 'MANCHES', 'ALLIE')   # gauche / droite

    def __init__(self, game):
        self.game = game
        self.row = 0
        self.editing = None          # 'NOM' / 'IP' : saisie au clavier
        self.rects = {}
        self.mode = 'COOPERATIF'     # ou 'ARENE' (match à mort par manches, voir arena.py)
        self.map_i = 0
        self.bots = 3
        self.skill_i = 1
        self.rounds = 5
        self.game_i = 0              # mode de jeu de l'arène (SURVIE, MATCH A MORT...)
        self.allies = False          # modes en équipe : l'invité est mon coéquipier (sinon adversaire)

    @property
    def ROWS(self):
        return self.ARENA_ROWS if self.mode == 'ARENE' else self.COOP_ROWS

    def cycle(self, name, d):
        from arena import ARENA_MAPS, BOT_LEVELS
        if name == 'COULEUR':
            self.cycle_color(d)
        elif name == 'MODE':
            self.mode = 'ARENE' if self.mode == 'COOPERATIF' else 'COOPERATIF'
            self.row = min(self.row, len(self.ROWS) - 1)
        elif name == 'CARTE':
            self.map_i = (self.map_i + d) % len(ARENA_MAPS)
        elif name == 'BOTS':
            from playerskin import COLOR_NAMES
            self.bots = (self.bots + d) % (len(COLOR_NAMES) - 1)     # une couleur libre par bot (2 joueurs)
        elif name == 'NIVEAU':
            self.skill_i = (self.skill_i + d) % len(BOT_LEVELS)
        elif name == 'ALLIE':
            self.allies = not self.allies
        elif name == 'JEU':
            from arena import MODES, OBJECTIVES
            self.game_i = (self.game_i + d) % len(MODES)
            opts = OBJECTIVES[MODES[self.game_i]]
            self.rounds = opts[min(1, len(opts) - 1)]
        elif name == 'MANCHES':
            from arena import MODES, OBJECTIVES
            opts = OBJECTIVES[MODES[self.game_i]]
            i = opts.index(self.rounds) if self.rounds in opts else 0
            self.rounds = opts[(i + d) % len(opts)]
        if self.game.sound.ui_blips:
            self.game.sound.ui_blips[0].play()

    def launch_arena(self):
        """Hôte (ou joueur seul) : lance l'ARENE avec les réglages choisis."""
        from arena import ARENA_MAPS, BOT_LEVELS, start_host
        g = self.game
        net = g.net
        if net.role == 'client':
            net.status = "C'est l'hote qui choisit la carte et lance l'arene."
            return
        if not net.connected and self.bots == 0:
            self.bots = 1                       # seul : il faut au moins un adversaire
        from arena import MODES
        cfg = {'lvl': ARENA_MAPS[self.map_i], 'bots': self.bots, 'skill': BOT_LEVELS[self.skill_i],
               'rounds': self.rounds, 'mode': MODES[self.game_i], 'allies': self.allies}
        g.sound.npc_shot.play()
        start_host(g, cfg)

    def open(self):
        self.row = 0
        self.editing = None
        self.game.mp_lobby = True

    # ------------------------------------------------------------ actions
    def colors(self):
        from playerskin import COLOR_NAMES
        return COLOR_NAMES

    def cycle_color(self, d):
        cs = self.colors()
        o = self.game.options
        i = cs.index(o['mp_color']) if o['mp_color'] in cs else 0
        o['mp_color'] = cs[(i + d) % len(cs)]
        o.save()

    def activate(self, name):
        g = self.game
        net = g.net
        if name == 'NOM' or name == 'IP':
            self.editing = None if self.editing == name else name
        elif name in self.CYCLE:
            self.cycle(name, 1)
        elif name == 'LANCER':
            self.launch_arena()
        elif name == 'HEBERGER':
            if net.role == 'host' and net.connected:
                if self.mode == 'ARENE':
                    self.launch_arena()
                else:
                    self.launch()                   # coéquipier là : on choisit le chapitre
            elif net.role != 'host':
                net.host()
        elif name == 'REJOINDRE':
            g.options.save()
            net.join(g.options['mp_ip'])
        elif name == 'RETOUR':
            if not net.connected:
                net.close()
            g.mp_lobby = False
            g.menu_rects = []

    def launch(self):
        """Hôte : choisir le chapitre (puis la difficulté) ; le coéquipier suivra automatiquement."""
        g = self.game
        g.mp_lobby = False
        g.chapter_menu_active = True
        g.chapter_index = 0
        g.menu_rects = []

    # ------------------------------------------------------------ événements
    def event(self, event):
        g = self.game
        o = g.options
        if self.editing and event.type == pg.KEYDOWN:
            key = 'mp_name' if self.editing == 'NOM' else 'mp_ip'
            if event.key in (pg.K_RETURN, pg.K_ESCAPE, pg.K_TAB):
                self.editing = None
                o.save()
            elif event.key == pg.K_BACKSPACE:
                o[key] = o[key][:-1]
            else:
                ch = event.unicode
                if self.editing == 'NOM':
                    ok = ch.isalnum() or ch in ' -_'
                else:
                    ok = ch.isalnum() or ch in '.:-'
                lim = 14 if self.editing == 'NOM' else 40
                if ch and ok and len(o[key]) < lim:
                    o[key] += ch.upper() if self.editing == 'NOM' else ch
            return
        if event.type == pg.MOUSEMOTION:
            for i, name in enumerate(self.ROWS):
                r = self.rects.get(name)
                if r and r.collidepoint(event.pos):
                    self.row = i
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for i, name in enumerate(self.ROWS):
                r = self.rects.get(name)
                if r and r.collidepoint(event.pos):
                    self.row = i
                    if name in self.CYCLE:
                        self.cycle(name, -1 if event.pos[0] < r.centerx else 1)
                    else:
                        self.activate(name)
        if event.type == pg.KEYDOWN:
            if event.key in (pg.K_UP, pg.K_z, pg.K_w):
                self.row = (self.row - 1) % len(self.ROWS)
            elif event.key in (pg.K_DOWN, pg.K_s):
                self.row = (self.row + 1) % len(self.ROWS)
            elif event.key in (pg.K_LEFT, pg.K_q, pg.K_a) and self.ROWS[self.row] in self.CYCLE:
                self.cycle(self.ROWS[self.row], -1)
            elif event.key in (pg.K_RIGHT, pg.K_d) and self.ROWS[self.row] in self.CYCLE:
                self.cycle(self.ROWS[self.row], 1)
            elif event.key in (pg.K_RETURN, pg.K_SPACE):
                self.activate(self.ROWS[self.row])
            elif event.key == pg.K_ESCAPE:
                self.activate('RETOUR')
            if g.sound.ui_blips and event.key in (pg.K_UP, pg.K_DOWN, pg.K_z, pg.K_s, pg.K_w):
                g.sound.ui_blips[0].play()

    # ------------------------------------------------------------ affichage
    def draw(self, screen):
        g = self.game
        ui = g.menu_ui
        net = g.net
        o = g.options
        from playerskin import player_views, color_rgb
        ui.fx.update(g.clock.get_time() or 16)
        ui.fx.draw_background(screen, None)
        now = pg.time.get_ticks()
        arena = self.mode == 'ARENE'
        ui.glow_text(screen, ui.f_big, "MULTIJOUEUR  -  " + ("ARENE" if arena else "COOPERATIF"), RED, (HALF_WIDTH, 36))
        from arena import MODES as _M, MODE_INFO as _MI
        sub = ui.text(ui.f_sub, _M[self.game_i] + "  :  " + _MI[_M[self.game_i]].upper() if arena else
                      "2 JOUEURS  -  2 ORDINATEURS  -  EN TEMPS REEL", (200, 150, 140))
        screen.blit(sub, sub.get_rect(center=(HALF_WIDTH, 68)))
        # aperçu du soldat qui tourne sur lui-même, dans la couleur choisie
        col = color_rgb(o['mp_color'])
        views = player_views(o['mp_color'])
        img = views[(now // 260) % 8]
        h = 300
        im = pg.transform.smoothscale(img, (int(img.get_width() * h / img.get_height()), h))
        panel = pg.Rect(640, 96, 320, 360)
        ui.holo_frame(screen, panel, col, alpha=150)
        glow = pg.Surface((260, 60), pg.SRCALPHA)
        pg.draw.ellipse(glow, (*col, 60), (0, 0, 260, 60))
        screen.blit(glow, (panel.centerx - 130, panel.bottom - 70))
        screen.blit(im, im.get_rect(midbottom=(panel.centerx, panel.bottom - 34)))
        nm = ui.text(ui.f_head, o['mp_name'] or '...', col)
        screen.blit(nm, nm.get_rect(center=(panel.centerx, panel.top + 26)))
        # lignes de réglage
        from arena import ARENA_MAPS, BOT_LEVELS, MODES, OBJ_LABEL, MODE_INFO
        from map import LEVELS
        if arena:
            x0, y0, sp, rh = 60, 84, 28, 25
        else:
            x0, y0, sp, rh = 60, 100, 46, 38
        self.rects = {}
        for i, name in enumerate(self.ROWS):
            y = y0 + i * sp + (0 if arena else (10 if i >= 3 else 0) + (10 if i >= 6 else 0))
            sel = i == self.row
            r = pg.Rect(x0, y, 540, rh)
            self.rects[name] = r
            ui.holo_frame(screen, r, RED if sel else RED_DIM, alpha=170 if sel else 110)
            label = {'NOM': 'NOM', 'COULEUR': 'COULEUR', 'HEBERGER': 'HEBERGER UNE PARTIE',
                     'IP': "IP DE L'HOTE", 'REJOINDRE': 'REJOINDRE LA PARTIE', 'RETOUR': 'RETOUR',
                     'MODE': 'MODE', 'CARTE': 'CARTE', 'BOTS': 'BOTS', 'NIVEAU': 'NIVEAU DES BOTS',
                     'MANCHES': OBJ_LABEL[MODES[self.game_i]] + ' A GAGNER', 'JEU': 'MODE DE JEU',
                     'ALLIE': 'EN EQUIPE, L\'INVITE EST',
                     'LANCER': "LANCER L'ARENE" if net.connected else "LANCER SEUL CONTRE LES BOTS"}[name]
            if name == 'HEBERGER' and net.role == 'host' and net.connected:
                label = "LANCER L'ARENE" if arena else "CHOISIR LE CHAPITRE ET LANCER"
            lt = ui.text(ui.f_desc, label, (255, 255, 255) if sel else (190, 180, 170))
            screen.blit(lt, (r.left + 16, r.centery - lt.get_height() // 2))
            if name in ('NOM', 'IP'):
                val = o['mp_name'] if name == 'NOM' else o['mp_ip']
                cur = '_' if self.editing == name and (now // 400) % 2 == 0 else ''
                vt = ui.text(ui.f_hud_big, val + cur, AMBER if self.editing == name else BONE)
                screen.blit(vt, (r.left + 200, r.centery - vt.get_height() // 2))
                if sel and not self.editing:
                    ht = ui.text(ui.f_hud, "ENTREE : MODIFIER", CYAN_DIM)
                    screen.blit(ht, ht.get_rect(midright=(r.right - 12, r.centery)))
            if name == 'COULEUR':
                cx = r.left + 330
                pg.draw.polygon(screen, BONE, [(cx - 120, r.centery), (cx - 108, r.centery - 8), (cx - 108, r.centery + 8)])
                pg.draw.polygon(screen, BONE, [(cx + 120, r.centery), (cx + 108, r.centery - 8), (cx + 108, r.centery + 8)])
                pg.draw.rect(screen, col, (cx - 96, r.centery - 10, 20, 20))
                ct = ui.text(ui.f_hud_big, o['mp_color'], col)
                screen.blit(ct, ct.get_rect(midleft=(cx - 66, r.centery)))
            if name in ('MODE', 'JEU', 'CARTE', 'BOTS', 'NIVEAU', 'MANCHES', 'ALLIE'):
                val = {'MODE': self.mode,
                       'CARTE': LEVELS[ARENA_MAPS[self.map_i]]['name'][:30],
                       'BOTS': str(self.bots),
                       'NIVEAU': BOT_LEVELS[self.skill_i],
                       'JEU': MODES[self.game_i],
                       'ALLIE': 'COEQUIPIER' if self.allies else 'ADVERSAIRE',
                       'MANCHES': str(self.rounds) if MODES[self.game_i] != 'COURSE AUX ARMES' else '6 ARMES'}[name]
                cx = r.left + 375
                pg.draw.polygon(screen, BONE, [(cx - 155, r.centery), (cx - 145, r.centery - 7), (cx - 145, r.centery + 7)])
                pg.draw.polygon(screen, BONE, [(cx + 155, r.centery), (cx + 145, r.centery - 7), (cx + 145, r.centery + 7)])
                vt = ui.text(ui.f_hud if name == 'CARTE' else ui.f_hud_big, val, AMBER if sel else BONE)
                screen.blit(vt, vt.get_rect(center=(cx, r.centery)))
        # état de la connexion
        box = pg.Rect(60, 492, 900, 62) if arena else pg.Rect(60, 470, 900, 64)
        ui.holo_frame(screen, box, CYAN, alpha=160)
        if net.role == 'host':
            from net import local_ips, PORT
            line1 = "TON ADRESSE : " + "   ".join(local_ips()) + f"   (port {PORT})"
        elif net.role == 'client':
            line1 = "CONNEXION A " + o['mp_ip']
        else:
            line1 = "L'un HEBERGE, l'autre entre l'IP de l'hote puis REJOINT (meme reseau, ou VPN type Radmin / ZeroTier)."
        screen.blit(ui.text(ui.f_desc_s, line1, (220, 230, 235)), (box.left + 16, box.top + 8))
        st = net.status or "Pas connecte."
        c = (120, 255, 160) if net.connected else AMBER
        if (not net.connected) and net.role and (now // 500) % 2 == 0:
            st += "  ."
        screen.blit(ui.text(ui.f_desc, st, c), (box.left + 16, box.top + 32))
        g.menu_rects = []
