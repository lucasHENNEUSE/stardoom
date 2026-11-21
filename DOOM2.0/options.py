"""Paramètres du joueur : stockage (options.json) + écran PARAMETRES (menu principal et pause)."""
import json

import pygame as pg

from settings import (WIDTH, HEIGHT, HALF_WIDTH, MOUSE_SENSITIVITY, IS_WSL, OPTIONS_PATH,
                      DEFAULT_OPTIONS, load_options)

FPS_CHOICES = [30, 60, 120, 144, 0]          # 0 = illimité
CROSSHAIR_COLORS = {
    'CYAN': (80, 220, 255), 'VERT': (90, 255, 120), 'ROUGE': (255, 70, 70),
    'JAUNE': (255, 220, 60), 'BLANC': (245, 245, 245),
}


def save_options(opts):
    try:
        with open(OPTIONS_PATH, 'w', encoding='utf-8') as f:
            json.dump(opts, f, indent=2)
    except OSError as e:          # dossier en lecture seule, navigateur... : pas grave
        print(f"Parametres non sauvegardes : {e}")


class Options:
    """Valeurs courantes + application immédiate au jeu."""

    def __init__(self, game):
        self.game = game
        self.v = load_options()

    def __getitem__(self, k):
        return self.v[k]

    def __setitem__(self, k, val):
        self.v[k] = val

    def save(self):
        save_options(self.v)

    def reset(self):
        fov = self.v['fov']                  # le FOV en cours reste celui du démarrage
        self.v = dict(DEFAULT_OPTIONS)
        self.v['fov_pending'] = self.v['fov'] != fov
        self.apply_all()

    # --- application au jeu
    def apply_all(self):
        g = self.game
        g.mouse_sensitivity = MOUSE_SENSITIVITY * self.v['sensitivity']
        g.invert_y = self.v['invert_y']
        q = self.v['quality']
        g.quality_auto = q == 'AUTO'
        g.high_quality = q != 'RAPIDE'
        if self.v['mouse_mode'] != 'AUTO':
            g.mouse_auto = False
            g.mouse_mode = self.v['mouse_mode'].lower()
        else:
            g.mouse_auto = True
        self.apply_audio()

    def apply_audio(self):
        s = getattr(self.game, 'sound', None)
        if s is not None:
            s.apply_volumes()

    def crosshair_color(self):
        return CROSSHAIR_COLORS.get(self.v['crosshair_color'], CROSSHAIR_COLORS['CYAN'])

    def fps_limit(self):
        return self.v['fps_limit']


def pct(x):
    return f"{round(x * 100)} %"


class OptionsMenu:
    """Écran PARAMETRES à onglets. Navigation : haut/bas, gauche/droite, ENTREE, ECHAP, souris."""
    TABS = ['AUDIO', 'CONTROLES', 'VIDEO', 'CONFORT']

    def __init__(self, game):
        self.game = game
        self.opt = game.options
        self.active = False
        self.tab = 0
        self.row = 0                 # 0 = barre d'onglets, 1..n = réglages, n+1 = réinitialiser, n+2 = retour
        self.from_pause = False
        self.title_font = pg.font.SysFont('Arial', 44, bold=True)
        self.tab_font = pg.font.SysFont('Arial', 22, bold=True)
        self.font = pg.font.SysFont('Arial', 22, bold=True)
        self.small = pg.font.SysFont('Arial', 17, bold=True)
        self.tab_rects = []
        self.row_rects = []
        self.confirm_reset = False

    # ------------------------------------------------------------ définition des réglages
    def items(self):
        """(libellé, clé, type, paramètres, aide)."""
        o = self.opt
        tab = self.TABS[self.tab]
        if tab == 'AUDIO':
            return [
                ('VOLUME GENERAL', 'master_volume', 'slider', (0.0, 1.0, 0.05), "Volume global du jeu."),
                ('MUSIQUE', 'music_volume', 'slider', (0.0, 1.0, 0.05), "Musiques du menu, de l'intro et du jeu."),
                ('EFFETS SONORES', 'sfx_volume', 'slider', (0.0, 1.0, 0.05), "Tirs, monstres, portes, pas..."),
                ('AMBIANCE', 'ambience_volume', 'slider', (0.0, 1.0, 0.05), "Bourdonnement de la base et feux."),
                ('BATTEMENTS DE COEUR', 'heartbeat', 'bool', None, "Son du coeur quand la sante est basse."),
            ]
        if tab == 'CONTROLES':
            modes = ['AUTO', 'RELATIF', 'CURSEUR'] if IS_WSL else ['AUTO', 'RELATIF', 'RECENTRAGE']
            return [
                ('SENSIBILITE SOURIS', 'sensitivity', 'slider', (0.2, 3.0, 0.1), "Vitesse de rotation a la souris."),
                ('SENSIBILITE VERTICALE', 'pitch_sensitivity', 'slider', (0.2, 2.0, 0.1),
                 "Vitesse du regard haut / bas (relative a l'horizontale)."),
                ("INVERSER L'AXE Y", 'invert_y', 'bool', None, "Pousser la souris vers le haut = regarder en bas."),
                ('MODE SOURIS', 'mouse_mode', 'choice', modes,
                 "AUTO conseille. RELATIF = standard FPS, CURSEUR/RECENTRAGE en secours."),
                ('COURSE', 'sprint_toggle', 'choice', ['MAINTENIR', 'BASCULER'],
                 "Maj : maintenir pour courir, ou appuyer une fois pour basculer."),
            ]
        if tab == 'VIDEO':
            fov_note = "  (actif au prochain lancement)" if o['fov_pending'] else ""
            return [
                ('PLEIN ECRAN', 'fullscreen', 'bool', None, "Raccourci : F11."),
                ('QUALITE', 'quality', 'choice', ['AUTO', 'HAUTE', 'RAPIDE'],
                 "AUTO baisse la qualite si le jeu rame. RAPIDE = sols non textures."),
                ('LUMINOSITE', 'brightness', 'slider', (0.6, 1.6, 0.05), "Eclaircit ou assombrit l'image du jeu."),
                ('CHAMP DE VISION', 'fov', 'slider', (60, 100, 5), "Angle de vue en degres." + fov_note),
                ('LIMITE FPS', 'fps_limit', 'choice', FPS_CHOICES, "Images par seconde max (0 = illimite)."),
                ('AFFICHER LES FPS', 'show_fps', 'bool', None, "Compteur d'images par seconde en haut a gauche."),
            ]
        return [  # CONFORT
            ("TREMBLEMENTS D'ECRAN", 'screen_shake', 'slider', (0.0, 1.0, 0.1),
             "Secousses lors des tirs, explosions et degats."),
            ('BALANCEMENT DE LA MARCHE', 'view_bob', 'slider', (0.0, 1.0, 0.1),
             "Mouvement de la tete et de l'arme en marchant (0 = aucun)."),
            ('VISEUR', 'crosshair', 'bool', None, "Affiche le reticule au centre de l'ecran."),
            ('COULEUR DU VISEUR', 'crosshair_color', 'choice', list(CROSSHAIR_COLORS), "Couleur du reticule."),
            ('SANG SUR LA VISIERE', 'visor_blood', 'bool', None, "Gouttes de sang sur le casque lors des combats."),
            ("PASSER L'INTRO", 'skip_intro', 'bool', None, "Lance directement la partie sans le recit."),
            ('EFFETS CINEMA', 'cinema', 'bool', None, "Etalonnage des couleurs et vignettage propres a chaque niveau."),
        ]

    # ------------------------------------------------------------ ouverture / fermeture
    def open(self, from_pause=False):
        self.active = True
        self.from_pause = from_pause
        self.row = 1
        self.confirm_reset = False
        self.game.menu_rects = []

    def close(self):
        self.active = False
        self.opt.save()
        self.game.menu_rects = []

    # ------------------------------------------------------------ modification d'une valeur
    def change(self, item, direction):
        label, key, kind, params, _ = item
        o = self.opt
        if kind == 'bool':
            o[key] = not o[key]
        elif kind == 'choice':
            cur = o[key]
            i = params.index(cur) if cur in params else 0
            o[key] = params[(i + direction) % len(params)]
        else:
            lo, hi, step = params
            val = round((o[key] + direction * step) / step) * step
            val = max(lo, min(hi, val))
            o[key] = int(val) if isinstance(step, int) else round(val, 2)
        self.on_changed(key)

    def on_changed(self, key):
        g = self.game
        o = self.opt
        if key == 'fullscreen':
            if o['fullscreen'] != g.fullscreen:
                g.toggle_fullscreen()
            o['fullscreen'] = g.fullscreen
        elif key == 'fov':
            o['fov_pending'] = o['fov'] != g.start_fov
        elif key == 'mouse_mode':
            o.apply_all()
            if hasattr(g, 'player'):
                g.player.reset_mouse()
        elif key in ('master_volume', 'music_volume', 'sfx_volume', 'ambience_volume'):
            o.apply_audio()
            if key in ('sfx_volume', 'master_volume'):
                g.sound.clunk.play()
        else:
            o.apply_all()

    def value_text(self, item):
        label, key, kind, params, _ = item
        v = self.opt[key]
        if kind == 'bool':
            return 'OUI' if v else 'NON'
        if key == 'fps_limit':
            return 'ILLIMITE' if v == 0 else str(v)
        if kind == 'choice':
            return str(v)
        if key == 'fov':
            return f"{v} deg"
        if key in ('sensitivity', 'pitch_sensitivity'):
            return f"x{v:.1f}"
        return pct(v)

    # ------------------------------------------------------------ événements
    def handle_event(self, event):
        items = self.items()
        n = len(items)
        last = n + 2              # index du bouton RETOUR

        if event.type == pg.MOUSEMOTION:
            for i, r in enumerate(self.tab_rects):
                if r.collidepoint(event.pos):
                    self.row = 0
            for i, r in enumerate(self.row_rects):
                if r.collidepoint(event.pos):
                    self.row = i + 1
        if event.type == pg.MOUSEWHEEL and 1 <= self.row <= n:
            self.change(items[self.row - 1], 1 if event.y > 0 else -1)
        if event.type == pg.MOUSEBUTTONDOWN and event.button in (1, 3):
            d = 1 if event.button == 1 else -1
            for i, r in enumerate(self.tab_rects):
                if r.collidepoint(event.pos):
                    self.set_tab(i)
                    return
            for i, r in enumerate(self.row_rects):
                if r.collidepoint(event.pos):
                    self.row = i + 1
                    self.activate(items, d, mouse_x=event.pos[0])
                    return
        if event.type == pg.KEYDOWN:
            if event.key == pg.K_ESCAPE:
                if self.confirm_reset:
                    self.confirm_reset = False
                else:
                    self.close()
            elif event.key in (pg.K_UP, pg.K_z, pg.K_w):
                self.row = (self.row - 1) % (last + 1)
                self.confirm_reset = False
            elif event.key in (pg.K_DOWN, pg.K_s):
                self.row = (self.row + 1) % (last + 1)
                self.confirm_reset = False
            elif event.key in (pg.K_LEFT, pg.K_RIGHT, pg.K_q, pg.K_a, pg.K_d):
                d = 1 if event.key in (pg.K_RIGHT, pg.K_d) else -1
                if self.row == 0:
                    self.set_tab((self.tab + d) % len(self.TABS))
                elif self.row <= n:
                    self.change(items[self.row - 1], d)
            elif event.key in (pg.K_TAB,):
                self.set_tab((self.tab + 1) % len(self.TABS))
            elif event.key in (pg.K_RETURN, pg.K_SPACE):
                if self.row == 0:
                    self.set_tab((self.tab + 1) % len(self.TABS))
                else:
                    self.activate(items, 1)

    def set_tab(self, i):
        self.tab = i
        self.row = 0
        self.confirm_reset = False
        self.game.sound.clunk.play()

    def activate(self, items, direction, mouse_x=None):
        n = len(items)
        if self.row <= n:
            item = items[self.row - 1]
            # clic sur la moitié gauche d'un curseur = diminuer
            if mouse_x is not None and item[2] == 'slider' and direction == 1 and mouse_x < self.slider_mid:
                direction = -1
            self.change(item, direction)
        elif self.row == n + 1:
            if self.confirm_reset:
                self.opt.reset()
                g = self.game
                if self.opt['fullscreen'] != g.fullscreen:
                    g.toggle_fullscreen()
                self.confirm_reset = False
                g.sound.clunk.play()
            else:
                self.confirm_reset = True
        else:
            self.game.sound.clunk.play()
            self.close()

    # ------------------------------------------------------------ dessin
    def draw(self):
        screen = self.game.screen
        if self.from_pause:
            self.game.update_render_only()
            veil = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            veil.fill((0, 0, 0, 228))
            screen.blit(veil, (0, 0))
        else:
            screen.fill((6, 4, 6))
            glow = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
            pg.draw.circle(glow, (120, 0, 0, 40), (HALF_WIDTH, HEIGHT // 2), 380)
            screen.blit(glow, (0, 0))

        title = self.title_font.render('PARAMETRES', True, (220, 30, 30))
        screen.blit(title, title.get_rect(center=(HALF_WIDTH, 38)))

        # onglets
        self.tab_rects = []
        tw, th, gap = 190, 34, 12
        x0 = HALF_WIDTH - (len(self.TABS) * tw + (len(self.TABS) - 1) * gap) // 2
        for i, name in enumerate(self.TABS):
            r = pg.Rect(x0 + i * (tw + gap), 72, tw, th)
            self.tab_rects.append(r)
            sel = i == self.tab
            pg.draw.rect(screen, (150, 20, 20) if sel else (40, 30, 30), r, border_radius=4)
            if self.row == 0 and sel:
                pg.draw.rect(screen, (255, 255, 255), r, 2, border_radius=4)
            t = self.tab_font.render(name, True, 'white' if sel else (160, 150, 150))
            screen.blit(t, t.get_rect(center=r.center))

        # réglages
        items = self.items()
        self.row_rects = []
        y = 135
        spacing = 42
        left, right = 130, WIDTH - 130
        val_x = 580
        self.slider_mid = val_x + 110
        for i, item in enumerate(items):
            label, key, kind, params, _ = item
            sel = self.row == i + 1
            r = pg.Rect(left - 20, y - 17, right - left + 40, 36)
            self.row_rects.append(r)
            if sel:
                hl = pg.Surface(r.size, pg.SRCALPHA)
                hl.fill((150, 20, 20, 90))
                screen.blit(hl, r)
                pg.draw.rect(screen, (220, 40, 40), r, 1)
            col = 'white' if sel else (170, 170, 170)
            t = self.font.render(label, True, col)
            screen.blit(t, t.get_rect(midleft=(left, y)))
            if kind == 'slider':
                lo, hi, _ = params
                frac = (self.opt[key] - lo) / (hi - lo)
                bar = pg.Rect(val_x, y - 5, 220, 10)
                pg.draw.rect(screen, (50, 40, 40), bar, border_radius=5)
                fill = bar.copy()
                fill.width = max(4, int(bar.width * frac))
                pg.draw.rect(screen, (210, 40, 40) if sel else (140, 30, 30), fill, border_radius=5)
                pg.draw.circle(screen, 'white', (bar.left + int(bar.width * frac), bar.centery), 8 if sel else 6)
                v = self.font.render(self.value_text(item), True, col)
                screen.blit(v, v.get_rect(midright=(right, y)))
            else:
                txt = self.value_text(item)
                v = self.font.render(f"<  {txt}  >" if sel else txt, True, col)
                vr = v.get_rect(midright=(right, y))
                screen.blit(v, vr)
                if key == 'crosshair_color':
                    pg.draw.circle(screen, self.opt.crosshair_color(), (vr.left - 18, y), 8)
            y += spacing

        # boutons du bas
        n = len(items)
        by = HEIGHT - 120
        for j, (txt, row) in enumerate(((
                'CONFIRMER ?  (ENTREE)' if self.confirm_reset else 'REINITIALISER', n + 1), ('RETOUR', n + 2))):
            sel = self.row == row
            color = (255, 200, 60) if (self.confirm_reset and row == n + 1) else ('white' if sel else (150, 150, 150))
            t = self.font.render(txt, True, color)
            r = t.get_rect(center=(HALF_WIDTH - 160 + j * 320, by))
            box = r.inflate(40, 14)
            self.row_rects.append(box)
            pg.draw.rect(screen, (150, 20, 20) if sel else (60, 40, 40), box, 2, border_radius=4)
            screen.blit(t, r)

        # aide
        if 1 <= self.row <= n:
            help_txt = items[self.row - 1][4]
        elif self.row == 0:
            help_txt = "GAUCHE / DROITE pour changer d'onglet."
        elif self.row == n + 1:
            help_txt = "Remet tous les parametres par defaut."
        else:
            help_txt = "Les parametres sont sauvegardes automatiquement."
        h = self.small.render(help_txt, True, (200, 180, 120))
        screen.blit(h, h.get_rect(center=(HALF_WIDTH, HEIGHT - 70)))
        keys = self.small.render("FLECHES : naviguer / regler    CLIC G/D ou MOLETTE : regler    ECHAP : retour",
                                 True, (120, 120, 120))
        screen.blit(keys, keys.get_rect(center=(HALF_WIDTH, HEIGHT - 28)))
