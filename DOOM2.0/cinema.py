"""Cinématiques de STARDOOM.

- Prologue (avant le menu) : transmission interceptée, voix du docteur Trac sur un oscilloscope,
  saut dans les étoiles vers la lune rouge, titre qui s'abat dans un flash.
- Effets de film partagés : grain, vignette, bandes cinéma, lignes de balayage, glitch.
- Introduction de la campagne : les 14 images du scénario avec mouvement de caméra lent (zoom / panoramique),
  fondu enchaîné, texte tapé à la machine, horodatage, et un effet propre à chaque scène
  (alarme rouge, contagion verte, écran qui grésille, saut hyperspatial, poussière, battements de coeur...).
"""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES

FONT_DIR = 'resources/fonts/'


def _font(name, size):
    try:
        return pg.font.Font(FONT_DIR + name, size)
    except (FileNotFoundError, OSError):
        return pg.font.SysFont('arial', size, bold=True)


class FilmFX:
    """Grain, vignette, bandes cinéma, lignes de balayage (surfaces calculées une fois)."""
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def __init__(self):
        rng = random.Random(5)
        self.grain = []
        for _ in range(4):
            s = pg.Surface((WIDTH // 2, HEIGHT // 2), pg.SRCALPHA)
            for _ in range(2600):
                v = rng.randint(0, 255)
                s.set_at((rng.randrange(WIDTH // 2), rng.randrange(HEIGHT // 2)), (v, v, v, rng.randint(18, 46)))
            self.grain.append(pg.transform.scale(s, RES))
        self.vignette = pg.Surface(RES, pg.SRCALPHA)
        for i in range(36):
            k = i / 36
            a = int(235 * (1 - k) ** 2.4)
            pg.draw.rect(self.vignette, (0, 0, 0, a), (int(k * 250), int(k * 140), WIDTH - 2 * int(k * 250),
                                                        HEIGHT - 2 * int(k * 140)), 8)
        self.scan = pg.Surface(RES, pg.SRCALPHA)
        for y in range(0, HEIGHT, 3):
            pg.draw.line(self.scan, (0, 0, 0, 55), (0, y), (WIDTH, y))

    def apply(self, screen, grain=True, vignette=True, scan=False, bars=0):
        if vignette:
            screen.blit(self.vignette, (0, 0))
        if scan:
            screen.blit(self.scan, (0, 0))
        if grain:
            screen.blit(self.grain[(pg.time.get_ticks() // 45) % 4], (0, 0))
        if bars:
            screen.fill((0, 0, 0), (0, 0, WIDTH, bars))
            screen.fill((0, 0, 0), (0, HEIGHT - bars, WIDTH, bars))

    @staticmethod
    def glitch(screen, strength=1.0):
        """Tranches d'image décalées + aberration rouge / cyan."""
        for _ in range(int(3 * strength) + 1):
            y = random.randint(0, HEIGHT - 20)
            h = random.randint(4, 18)
            band = screen.subsurface((0, y, WIDTH, h)).copy()
            screen.blit(band, (random.randint(-24, 24) * strength, y))
        tint = pg.Surface(RES, pg.SRCALPHA)
        tint.fill((255, 0, 40, int(28 * strength)))
        screen.blit(tint, (random.randint(-5, 5), 0))


# =============================================================================
#  PROLOGUE (avant le menu)
# =============================================================================
class Prologue:
    LOG = ["> TRANSMISSION INTERCEPTEE",
           "> ORIGINE : LUNE ROUGE  -  COLONIE AETHELRED",
           "> EMISE IL Y A 72 HEURES",
           "> DECODAGE..."]
    VOICE = ["... ici le docteur Trac ... colonie Aethelred ...",
             "... ils sont dans les murs ... ils prennent les gens ...",
             "... ceux qu'ils prennent ... reviennent ...",
             "... par pitie ... quelqu'un ..."]
    T_LOG, T_VOICE, T_WARP, T_TITLE, T_END = 0, 4200, 11000, 16200, 20500

    def __init__(self, game):
        self.game = game
        self.t0 = pg.time.get_ticks()
        self.done = False
        self.skip_t = None
        self.fx = FilmFX.get()
        self.f_mono = _font('hud.ttf', 18)
        self.f_voice = _font('texte.ttf', 20)
        self.f_big = _font('titre.ttf', 30)
        self.f_small = _font('hud.ttf', 13)
        self.typed = 0
        self.events = set()
        rng = random.Random(9)
        self.stars = [[rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.05, 1.0)] for _ in range(260)]
        self.moon = self.make_moon(420)
        self.last = self.t0

    @staticmethod
    def make_moon(d):
        """Lune rouge : dégradé sphérique, cratères, terminateur sombre, halo."""
        s = pg.Surface((d, d), pg.SRCALPHA)
        r = d // 2
        rng = random.Random(4)
        for i in range(r, 0, -1):
            k = i / r
            c = (int(200 - 120 * k ** 3), int(50 - 35 * k ** 3), int(30 - 20 * k ** 3))
            pg.draw.circle(s, c, (r - int((1 - k) * r * 0.35), r - int((1 - k) * r * 0.35)), i)
        for _ in range(40):                               # cratères (calque à part : vrai mélange)
            a, dd = rng.uniform(0, math.tau), rng.uniform(0, r * 0.85)
            x, y = r + math.cos(a) * dd, r + math.sin(a) * dd
            cr = rng.randint(4, 22)
            lay = pg.Surface((cr * 2 + 4, cr * 2 + 4), pg.SRCALPHA)
            c = cr + 2
            pg.draw.circle(lay, (90, 20, 12, 70), (c, c), cr)
            pg.draw.circle(lay, (40, 8, 6, 60), (c + cr // 4, c + cr // 4), max(1, int(cr * 0.7)))
            pg.draw.circle(lay, (240, 120, 90, 70), (c, c), cr, 1)
            s.blit(lay, (int(x) - c, int(y) - c))
        shade = pg.Surface((d, d), pg.SRCALPHA)
        for i in range(d):
            a = int(max(0, min(230, (i - d * 0.45) * 1.6)))
            pg.draw.line(shade, (0, 0, 0, a), (i, 0), (i, d))
        mask = pg.Surface((d, d), pg.SRCALPHA)
        pg.draw.circle(mask, (255, 255, 255, 255), (r, r), r)
        shade.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
        s.blit(shade, (0, 0))
        return s

    def play(self, name, vol=1.0):
        snd = getattr(self.game.sound, name, None)
        if snd is not None:
            ch = snd.play()
            if ch:
                ch.set_volume(vol * self.game.sound.sfx_level())

    def once(self, key, name, vol=1.0):
        if key not in self.events:
            self.events.add(key)
            self.play(name, vol)

    def skip(self):
        if self.skip_t is None:
            self.skip_t = pg.time.get_ticks()

    def typewriter(self, lines, t, speed, font, col, x, y, sp, center=False):
        """Lignes tapées lettre par lettre (petit tic à chaque caractère). Renvoie le nb de caractères."""
        n = int(max(0, t) / speed)
        shown = 0
        for i, line in enumerate(lines):
            k = max(0, min(len(line), n - shown))
            shown += len(line) + 8
            if k <= 0:
                break
            txt = font.render(line[:k], True, col)
            r = txt.get_rect(center=(x, y + i * sp)) if center else txt.get_rect(topleft=(x, y + i * sp))
            screen = self.game.screen
            screen.blit(txt, r)
            if k < len(line) and (pg.time.get_ticks() // 250) % 2 == 0:
                pg.draw.rect(screen, col, (r.right + 3, r.top + 3, 9, r.height - 6))
        if n > self.typed:
            if n % 2 == 0:
                self.play('hud_tick', 0.25)
            self.typed = n
        return n

    def draw(self):
        g = self.game
        sc = g.screen
        now = pg.time.get_ticks()
        dt = now - self.last
        self.last = now
        t = now - self.t0
        if self.skip_t is not None:
            k = (now - self.skip_t) / 450
            if k >= 1:
                self.done = True
                return
        sc.fill((0, 0, 0))
        if t < self.T_VOICE:                              # 1. journal de décodage
            self.once('static', 'crackle', 0.5)
            if (now // 70) % 9 == 0:
                FilmFX.glitch(sc, 0.4)
            self.typewriter(self.LOG, t - 300, 32, self.f_mono, (90, 255, 140), 90, 170, 40)
            sc.blit(self.f_small.render("CANAL 7G   -   CHIFFREMENT : MILITAIRE   -   QUALITE : 11 %", True,
                                        (40, 130, 70)), (90, 120))
        elif t < self.T_WARP:                             # 2. voix + oscilloscope
            tv = t - self.T_VOICE
            self.once('heart1', 'heartbeat', 0.6)
            cy = 210
            pg.draw.rect(sc, (0, 30, 16), (80, cy - 80, WIDTH - 160, 160))
            for x in range(80, WIDTH - 80, 40):
                pg.draw.line(sc, (0, 60, 30), (x, cy - 80), (x, cy + 80))
            for y in range(cy - 80, cy + 81, 40):
                pg.draw.line(sc, (0, 60, 30), (80, y), (WIDTH - 80, y))
            burst = 0.25 + 0.75 * abs(math.sin(tv * 0.004)) * (0.5 + 0.5 * math.sin(tv * 0.0013))
            pts = []
            for x in range(80, WIDTH - 80, 4):
                v = math.sin(x * 0.09 + tv * 0.03) * 0.6 + math.sin(x * 0.23 - tv * 0.05) * 0.4
                v += random.uniform(-0.5, 0.5) * burst
                pts.append((x, cy + v * 60 * burst))
            pg.draw.lines(sc, (60, 255, 140), False, pts, 2)
            pg.draw.rect(sc, (40, 140, 80), (80, cy - 80, WIDTH - 160, 160), 2)
            sc.blit(self.f_small.render("VOIX IDENTIFIEE : DR. H. TRAC  -  CHEF DU PROGRAMME BIOLOGIQUE", True,
                                        (40, 160, 90)), (80, cy - 104))
            self.typewriter(self.VOICE, tv - 300, 25, self.f_voice, (230, 230, 220), HALF_WIDTH, cy + 120, 32, center=True)
            if tv > 6200:                                  # le signal se perd
                self.once('lost', 'boom', 0.4)
                if (now // 120) % 2 == 0:
                    lost = self.f_big.render("SIGNAL PERDU", True, (255, 40, 30))
                    sc.blit(lost, lost.get_rect(center=(HALF_WIDTH, cy)))
                FilmFX.glitch(sc, 1.2)
            elif random.random() < 0.06:
                FilmFX.glitch(sc, 0.6)
        elif t < self.T_TITLE:                            # 3. saut vers la lune rouge
            tw = t - self.T_WARP
            self.once('warp', 'warp', 0.7)
            if tw % 1000 < dt:
                self.play('heartbeat', 0.7)
            k = tw / (self.T_TITLE - self.T_WARP)
            speed = 0.0006 + 0.004 * (1 - k) ** 2
            for s in self.stars:
                s[2] -= speed * dt
                if s[2] <= 0.02:
                    s[0], s[1], s[2] = random.uniform(-1, 1), random.uniform(-1, 1), 1.0
                x = HALF_WIDTH + s[0] / s[2] * 400
                y = HALF_HEIGHT + s[1] / s[2] * 260
                x2 = HALF_WIDTH + s[0] / (s[2] + speed * 60) * 400
                y2 = HALF_HEIGHT + s[1] / (s[2] + speed * 60) * 260
                c = int(255 * min(1.0, 1.2 - s[2]))
                pg.draw.line(sc, (c, c, min(255, c + 30)), (x2, y2), (x, y), 2 if s[2] < 0.3 else 1)
            d = int(30 + 520 * k ** 2.2)                    # la lune grossit
            moon = pg.transform.smoothscale(self.moon, (d, d))
            halo = pg.Surface((d * 2, d * 2), pg.SRCALPHA)
            for i in range(12):                           # halo doux : du plus large (transparent) au plus serré
                pg.draw.circle(halo, (170, 30, 14, 4 + 5 * i), (d, d), int(d * (1.05 - 0.05 * i)))
            sc.blit(halo, halo.get_rect(center=(HALF_WIDTH + 60, HALF_HEIGHT + 20)))
            sc.blit(moon, moon.get_rect(center=(HALF_WIDTH + 60, HALF_HEIGHT + 20)))
            cap = self.f_small.render("FREGATE HELIOS  -  SAUT HYPERSPATIAL  -  DESTINATION : LUNE ROUGE", True, (140, 170, 200))
            sc.blit(cap, cap.get_rect(center=(HALF_WIDTH, HEIGHT - 70)))
        else:                                             # 4. flash, titre
            tt = t - self.T_TITLE
            if 'boom' not in self.events:
                self.once('boom', 'boom', 1.0)
                self.play('space_boom', 0.6)
            sc.fill((14, 2, 2))
            glow = pg.Surface(RES, pg.SRCALPHA)
            for i in range(14):
                pg.draw.circle(glow, (130, 0, 0, 6 + 6 * i), (HALF_WIDTH, HALF_HEIGHT), 346 - i * 22)
            sc.blit(glow, (0, 0))
            shake = max(0, 12 - tt * 0.012)
            ox, oy = random.uniform(-shake, shake), random.uniform(-shake, shake)
            g.menu_ui.draw_title(sc, (HALF_WIDTH + ox, HALF_HEIGHT - 30 + oy))
            if tt > 1100:
                l1 = g.menu_ui.f_desc.render("UN SEUL SOLDAT A REPONDU.", True, (225, 214, 190))
                l1.set_alpha(min(255, int((tt - 1100) * 0.4)))
                sc.blit(l1, l1.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 70)))
            if tt < 500:
                fl = pg.Surface(RES)
                fl.fill((255, 240, 230))
                fl.set_alpha(int(255 * (1 - tt / 500)))
                sc.blit(fl, (0, 0))
            if t > self.T_END:
                self.done = True
        self.fx.apply(sc, grain=True, vignette=True, scan=t < self.T_WARP, bars=40)
        sk = self.f_small.render("ECHAP / ENTREE : PASSER", True, (110, 110, 110))
        sc.blit(sk, sk.get_rect(bottomright=(WIDTH - 14, HEIGHT - 12)))
        if self.skip_t is not None:
            k = min(1.0, (now - self.skip_t) / 450)
            v = pg.Surface(RES)
            v.set_alpha(int(255 * k))
            sc.blit(v, (0, 0))
        if t > self.T_END - 700:                         # fondu vers le menu
            v = pg.Surface(RES)
            v.set_alpha(int(255 * min(1.0, (t - (self.T_END - 700)) / 700)))
            sc.blit(v, (0, 0))


# =============================================================================
#  INTRODUCTION DE LA CAMPAGNE (14 images du scénario)
# =============================================================================
INTRO = [
    # (horodatage, texte, effet, son)
    ("AN 2187  -  ORBITE DE LA LUNE ROUGE",
     "Le cargo d'exploration Aethelred perca les nuages de cendre.\nSous lui, une lune rouge que personne n'avait jamais foulee.", 'dust', None),
    ("JOUR 1  -  SITE D'ATTERRISSAGE",
     "Trois cents colons. Des machines, des reves, des contrats.\nLa Stellar Corp leur promettait une vie nouvelle.", 'warm', None),
    ("JOUR 112  -  COLONIE AETHELRED",
     "Les domes pousserent comme des fleurs de metal.\nPour la premiere fois, la nuit n'avait plus l'air hostile.", 'warm', None),
    ("JOUR 340  -  REFECTOIRE CENTRAL",
     "On riait au refectoire. On parlait de la Terre au passe.\nPersonne n'ecoutait les bruits qui montaient du sol.", 'warm', None),
    ("JOUR 412  -  03 H 14",
     "Puis une ombre glissa sur les domes.\nUn vaisseau sans lumiere, sans signal... sans equipage humain.", 'threat', 'boom'),
    ("03 H 16  -  ALERTE GENERALE",
     "Ils entrerent par les conduits. Des soldats de chair et d'acier.\nLes portes blindees ne les ralentirent meme pas.", 'alarm', 'alarm'),
    ("03 H 21  -  SECTEUR MEDICAL",
     "Ils ne tuaient pas. Ils emportaient.\nEt ceux qu'ils emportaient... revenaient.", 'alarm', None),
    ("03 H 40  -  LABORATOIRE B",
     "La chose sortit des cuves en hurlant.\nSa contagion tordait les corps et effacait les visages.", 'infect', 'caco'),
    ("04 H 02  -  COURSIVE EST",
     "Il n'y avait plus d'ordres. Plus d'issue.\nSeulement courir, et ne jamais se retourner.", 'run', 'heartbeat'),
    ("04 H 17  -  SALLE DE CONTROLE",
     "Le docteur Trac verrouilla la salle de controle.\nAvec ses dernieres forces, il lanca un appel dans le vide.", 'screen', 'beep'),
    ("72 HEURES PLUS TARD  -  FREGATE HELIOS",
     "Un seul soldat capta le signal.\nCelui qu'on envoie quand il n'y a plus aucun espoir.", 'screen', 'beep'),
    ("SAUT HYPERSPATIAL",
     "Il ne demanda pas de renforts. Il n'attendit pas d'ordres.\nIl mit le cap sur la lune rouge.", 'warp', 'warp'),
    ("LUNE ROUGE  -  02 H 50",
     "La navette se posa dans le silence de la nuit.\nAucune lumiere dans la colonie. Aucun survivant au contact.", 'landing', 'boom'),
    ("ENTREE DE LA COLONIE",
     "Derriere la porte : l'odeur du sang et du metal brule.\nIl arma son fusil... et entra seul dans l'enfer.", 'enter', 'heartbeat'),
]
SLIDE_MS = 7600
XFADE = 900


class Intro:
    def __init__(self, game, images):
        self.game = game
        self.paths = images
        self.index = 0
        self.t0 = pg.time.get_ticks()
        self.prev = None
        self.fx = FilmFX.get()
        self.f_text = _font('texte.ttf', 21)
        self.f_stamp = _font('hud.ttf', 15)
        self.f_hint = _font('hud.ttf', 12)
        self.big = None
        self.typed = 0
        self.played = set()
        self.alarm_ch = None
        self.done = False
        self.particles = []
        self.load(0)

    def load(self, i):
        try:
            img = pg.image.load(self.paths[i]).convert()
        except Exception:
            img = pg.Surface(RES)
            img.fill((20, 10, 10))
        self.big = pg.transform.smoothscale(img, (int(WIDTH * 1.2), int(HEIGHT * 1.2)))
        rng = random.Random(i)
        self.pan = (rng.choice((-1, 1)) * rng.uniform(0.4, 1), rng.choice((-1, 1)) * rng.uniform(0.2, 0.6))
        self.zoom_in = i % 2 == 0
        self.t0 = pg.time.get_ticks()
        self.typed = 0
        self.particles = []

    def text_len(self):
        return len(INTRO[self.index][1])

    def advance(self):
        """Clic / espace : finit d'écrire le texte, sinon passe à l'image suivante."""
        if self.done or self.index >= len(INTRO):
            return
        t = pg.time.get_ticks() - self.t0
        if t < XFADE + self.text_len() * 32:
            self.t0 = pg.time.get_ticks() - (XFADE + self.text_len() * 32)
        else:
            self.next()

    def next(self):
        self.prev = self.game.screen.copy()
        self.prev_t = pg.time.get_ticks()
        self.index += 1
        if self.index >= len(INTRO):
            self.finish()
            return
        self.load(self.index)

    def finish(self):
        if self.alarm_ch:
            self.alarm_ch.fadeout(400)
        self.done = True

    SILENT = True                                     # pas de bruitages : la musique seule

    def sound(self, name, vol=1.0, loop=False):
        if self.SILENT:
            return None
        snd = getattr(self.game.sound, name, None)
        if snd is None:
            return None
        ch = snd.play(-1 if loop else 0)
        if ch:
            ch.set_volume(vol * self.game.sound.sfx_level())
        return ch

    def frame_image(self, k):
        """Mouvement de caméra lent : recadrage dans l'image agrandie (zoom avant / arrière + panoramique)."""
        z = k if self.zoom_in else 1 - k
        bw, bh = self.big.get_size()
        cw, ch = int(bw * (1 - 0.15 * z)), int(bh * (1 - 0.15 * z))
        mx, my = (bw - cw) / 2, (bh - ch) / 2
        cx = mx + self.pan[0] * mx * (k * 2 - 1)
        cy = my + self.pan[1] * my * (k * 2 - 1)
        cx = max(0, min(bw - cw, cx))
        cy = max(0, min(bh - ch, cy))
        return pg.transform.scale(self.big.subsurface((int(cx), int(cy), cw, ch)), RES)

    def draw(self):
        if self.done or self.index >= len(INTRO):
            self.done = True
            return
        g = self.game
        sc = g.screen
        now = pg.time.get_ticks()
        t = now - self.t0
        stamp, text, effect, snd = INTRO[self.index]
        k = min(1.0, t / SLIDE_MS)
        if self.index not in self.played:             # son de la scène
            self.played.add(self.index)
            if snd == 'alarm':
                if self.alarm_ch is None:
                    self.alarm_ch = self.sound('alarm', 0.35, loop=True)
            elif snd:
                self.sound(snd, 0.7)
            if effect not in ('alarm',) and self.alarm_ch and self.index > 6:
                self.alarm_ch.fadeout(800)
                self.alarm_ch = None
        img = self.frame_image(k)
        shake = 0
        if effect in ('alarm', 'threat'):
            shake = 2 if effect == 'alarm' else 1
        if effect == 'run':
            shake = 3
        if effect == 'landing' and t < 900:
            shake = 8 * (1 - t / 900)
        sc.blit(img, (random.uniform(-shake, shake), random.uniform(-shake, shake)))
        self.effect(sc, effect, t, now)
        if self.prev is not None and now - self.prev_t < XFADE:   # fondu enchaîné
            p = self.prev.copy()
            p.set_alpha(int(255 * (1 - (now - self.prev_t) / XFADE)))
            sc.blit(p, (0, 0))
        self.fx.apply(sc, grain=True, vignette=True, scan=effect == 'screen', bars=48)
        # horodatage (en haut) et texte tapé (en bas)
        if t > 300:
            st = self.f_stamp.render(stamp, True, (255, 90, 70) if effect in ('alarm', 'threat', 'infect') else (150, 200, 220))
            sc.blit(st, (34, 16))
            pg.draw.line(sc, (90, 30, 30), (34, 38), (34 + st.get_width(), 38), 1)
        n = int(max(0, t - XFADE) / 32)
        y = HEIGHT - 48 - 62
        shade = pg.Surface((WIDTH, 70), pg.SRCALPHA)
        for i in range(70):
            pg.draw.line(shade, (0, 0, 0, int(170 * i / 70)), (0, i), (WIDTH, i))
        sc.blit(shade, (0, y - 10))
        shown = 0
        for i, line in enumerate(text.split('\n')):
            kk = max(0, min(len(line), n - shown))
            shown += len(line) + 1
            if kk <= 0:
                break
            tx = self.f_text.render(line[:kk], True, (238, 232, 220))
            sh = self.f_text.render(line[:kk], True, (0, 0, 0))
            r = tx.get_rect(center=(HALF_WIDTH, y + 10 + i * 28))
            sc.blit(sh, r.move(2, 2))
            sc.blit(tx, r)
        if n > self.typed and n <= len(text):
            if n % 3 == 0:
                self.sound('hud_tick', 0.18)
            self.typed = n
        prog = pg.Rect(0, HEIGHT - 3, int(WIDTH * (self.index + k) / len(INTRO)), 3)
        sc.fill((150, 20, 20), prog)
        h = self.f_hint.render("CLIC / ESPACE : SUIVANT     ENTREE : PASSER L'INTRO", True, (110, 110, 110))
        sc.blit(h, h.get_rect(bottomright=(WIDTH - 14, HEIGHT - 14)))
        if t > SLIDE_MS:
            self.next()

    def effect(self, sc, effect, t, now):
        if effect == 'dust':                          # poussière rouge qui balaie l'image
            if len(self.particles) < 90:
                self.particles.append([random.uniform(-50, WIDTH), random.uniform(0, HEIGHT), random.uniform(0.6, 1.8),
                                       random.randint(1, 3)])
            for p in self.particles:
                p[0] += p[2]
                p[1] += math.sin(now * 0.002 + p[1]) * 0.3
                if p[0] > WIDTH:
                    p[0] = -10
                pg.draw.circle(sc, (200, 120, 90), (int(p[0]), int(p[1])), p[3])
        elif effect == 'warm':                        # lumière chaude qui respire
            v = pg.Surface(RES, pg.SRCALPHA)
            v.fill((255, 160, 80, int(14 + 10 * math.sin(now * 0.002))))
            sc.blit(v, (0, 0))
        elif effect == 'threat':                      # l'ombre s'étend, lueur rouge
            v = pg.Surface(RES, pg.SRCALPHA)
            v.fill((0, 0, 0, int(min(150, t * 0.03))))
            sc.blit(v, (0, 0))
            r = pg.Surface(RES, pg.SRCALPHA)
            r.fill((140, 0, 0, int(30 + 25 * math.sin(now * 0.004))))
            sc.blit(r, (0, 0))
        elif effect == 'alarm':                       # gyrophare rouge + éclairs stroboscopiques
            a = int(60 + 60 * max(0.0, math.sin(now * 0.012)))
            r = pg.Surface(RES, pg.SRCALPHA)
            r.fill((200, 10, 0, a))
            sc.blit(r, (0, 0))
            if random.random() < 0.025:
                w = pg.Surface(RES, pg.SRCALPHA)
                w.fill((255, 255, 255, 90))
                sc.blit(w, (0, 0))
        elif effect == 'infect':                      # contagion : pulsation verte, veines
            gk = 0.5 + 0.5 * math.sin(now * 0.006)
            r = pg.Surface(RES, pg.SRCALPHA)
            r.fill((40, 200, 40, int(25 + 40 * gk)))
            sc.blit(r, (0, 0))
            if random.random() < 0.05:
                FilmFX.glitch(sc, 0.5)
        elif effect == 'run':                         # flou de mouvement : copies décalées
            ghost = sc.copy()
            ghost.set_alpha(70)
            sc.blit(ghost, (-14, 0))
            sc.blit(ghost, (14, 0))
            if (t // 650) % 2 == 0 and t % 650 < 40:
                self.sound('heartbeat', 0.6)
        elif effect == 'screen':                      # transmission : grésillement
            if random.random() < 0.08:
                FilmFX.glitch(sc, 0.7)
            s = pg.Surface(RES, pg.SRCALPHA)
            s.fill((40, 120, 200, int(18 + 12 * math.sin(now * 0.01))))
            sc.blit(s, (0, 0))
        elif effect == 'warp':                        # traînées de lumière bleue
            for i in range(14):
                y = (i * 47 + now * 0.4) % HEIGHT
                L = 120 + (i * 37) % 200
                x = (now * (1.2 + i * 0.13) + i * 300) % (WIDTH + L) - L
                pg.draw.line(sc, (120, 190, 255), (x, y), (x + L, y), 2)
            fl = pg.Surface(RES, pg.SRCALPHA)
            fl.fill((60, 120, 255, int(20 + 20 * math.sin(now * 0.008))))
            sc.blit(fl, (0, 0))
        elif effect == 'landing':                     # poussière soulevée, projecteurs qui tremblent
            if len(self.particles) < 60:
                self.particles.append([HALF_WIDTH + random.uniform(-300, 300), HEIGHT - 120, random.uniform(-2, 2),
                                       random.uniform(-1.2, -0.3), random.randint(10, 26)])
            dust = pg.Surface(RES, pg.SRCALPHA)
            for p in self.particles:
                p[0] += p[2]
                p[1] += p[3]
                p[4] += 0.2
                pg.draw.circle(dust, (160, 120, 100, 18), (int(p[0]), int(p[1])), int(p[4]))
            sc.blit(dust, (0, 0))
            self.particles = [p for p in self.particles if p[1] > 0][-60:]
        elif effect == 'enter':                       # tout s'assombrit, battement rouge
            v = pg.Surface(RES, pg.SRCALPHA)
            beat = max(0.0, math.sin(now * 0.0075)) ** 8
            v.fill((100, 0, 0, int(20 + 60 * beat)))
            sc.blit(v, (0, 0))
            d = pg.Surface(RES, pg.SRCALPHA)
            d.fill((0, 0, 0, int(min(200, max(0, t - 4500) * 0.08))))
            sc.blit(d, (0, 0))
