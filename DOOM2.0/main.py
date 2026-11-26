import pygame as pg
import sys
import math
import os
import asyncio
import random

try:
    import cv2  # vidéos du menu et des transitions (optionnel)
except ImportError:
    cv2 = None

# --- GESTION DES CHEMINS POUR PYINSTALLER ---
if getattr(sys, 'frozen', False):
    os.chdir(sys._MEIPASS)
else:
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
# --------------------------------------------

from settings import *
from map import Map, LEVELS, ROUTES, DIRS
from player import Player
from raycasting import RayCasting
from object_renderer import ObjectRenderer
from object_handler import ObjectHandler
from weapon import Weapon
from sound import Sound
from pathfinding import PathFinding
from options import Options, OptionsMenu
from map import CHAPTER_LEVELS, CHAPTER_START, LEVEL_NEXT
from missions import Missions, Hazards
from holo import HoloMap
from campaign import Story, STORY, CHAPTERS, CHAPTER_INTRO
from ship import ShipMode


def open_video(path):
    if cv2 is None:
        return None
    cap = cv2.VideoCapture(path)
    return cap if cap.isOpened() else None


class Game:
    def __init__(self):
        os.environ['SDL_VIDEO_CENTERED'] = '1'
        # mouvements de souris bruts (pas arrondis à la résolution interne) => visée précise
        os.environ.setdefault('SDL_MOUSE_RELATIVE_SCALING', '0')
        # buffer audio modéré : pas de saccades, mais pas de retard sur les tirs
        pg.mixer.pre_init(44100, -16, 2, 2048)
        # sous WSL, X11 n'arrive pas à masquer la flèche de la souris : Wayland la masque vraiment
        # (on peut forcer l'ancien comportement avec SDL_VIDEODRIVER=x11)
        self.forced_wayland = IS_WSL and os.environ.get('WAYLAND_DISPLAY') and not os.environ.get('SDL_VIDEODRIVER')
        if self.forced_wayland:
            os.environ['SDL_VIDEODRIVER'] = 'wayland'
        pg.init()
        try:
            pg.mixer.set_num_channels(48)
        except pg.error:
            pass

        flags = pg.SCALED | (pg.FULLSCREEN if FULLSCREEN else 0)
        if self.forced_wayland and pg.display.get_init() is False:
            self.fallback_x11()
        try:
            self.screen = pg.display.set_mode(RES, flags)
        except pg.error:
            if self.forced_wayland:
                self.fallback_x11()
                try:
                    self.screen = pg.display.set_mode(RES, flags)
                except pg.error:
                    self.screen = pg.display.set_mode(RES, pg.SCALED)
            else:
                self.screen = pg.display.set_mode(RES, pg.SCALED)
        pg.display.set_caption('STARDOOM')
        self.clock = pg.time.Clock()
        self.delta_time = 16
        self.global_trigger = False
        self.global_event = pg.USEREVENT + 0
        pg.time.set_timer(self.global_event, 40)

        # --- états
        self.intro_active = False
        self.menu_active = True
        self.difficulty_menu_active = False
        self.loading_active = False
        self.is_transiting = False
        self.paused = False
        self.dialogue_active = False
        self.show_map = False
        self.dead = False
        self.victory = False

        # --- réglages
        self.mouse_sensitivity = MOUSE_SENSITIVITY
        self.mouse_captured = False
        self.helmet_active = False
        self.helmet_clac = False
        # sous WSL le mode relatif de SDL calcule des mouvements faux (voire inversés) : on suit le curseur
        # sous WSL + X11 le mode relatif de SDL calcule des mouvements faux : on suit le curseur.
        # sous WSL + Wayland, on essaie le mode relatif (la vue suit vraiment la souris) et on vérifie
        # en début de partie qu'il reçoit bien les mouvements (sinon : retour au mode curseur)
        self.wsl_wayland = IS_WSL and pg.display.get_driver() == 'wayland'
        self.mouse_mode = 'curseur' if IS_WSL and not self.wsl_wayland else 'relatif'
        self.rel_probe = self.wsl_wayland      # test du mode relatif en attente
        self.rel_probe_time = 0
        self.rel_motion_seen = False
        self.mouse_auto = True
        self.high_quality = True
        self.quality_auto = True
        self._slow_since = None
        self.mouse_dx = self.mouse_dy = 0
        self._bad_motion = 0
        self.extra_lights = {}
        self.fullscreen = FULLSCREEN
        self.invert_y = False
        self.options = Options(self)
        self.start_fov = FOV_DEG

        self.current_level = 1
        self.level_progress = {}
        self.explored = {}
        self.level_states = {}
        self.prewarmed = False
        self.difficulty = 'MEDIUM'

        self.start_time = pg.time.get_ticks()
        self.text_delay = 3000
        self.loading_start_time = 0
        self.difficulty_options = ['FACILE', 'MEDIUM', 'DIFFICILE']
        self.difficulty_desc = {
            'FACILE': "Moins d'ennemis, plus de munitions, la sante remonte jusqu'a 50.",
            'MEDIUM': "L'experience prevue. La sante ne remonte que jusqu'a 25.",
            'DIFFICILE': "Hordes, demons lourds, munitions rares. Aucune regeneration.",
        }
        self.difficulty_index = 1
        self.font_menu = pg.font.SysFont('Arial', 52, bold=True)
        self.pause_font = pg.font.SysFont('Arial', 52, bold=True)
        self.pause_text_font = pg.font.SysFont('Arial', 28, bold=True)
        self.small_font = pg.font.SysFont('Arial', 22, bold=True)
        self.pause_index = 0
        self.main_index = 0
        self.main_options = ['JOUER', 'CHAPITRES', 'PARAMETRES', 'QUITTER']
        # campagne
        self.chapter = 1
        self.story = None
        self.ship = None
        self.chapter_menu_active = False
        self.chapter_index = 0
        self.pending_chapter = 1
        self.pending_level = None
        self.menu_rects = []
        self.fps_font = pg.font.SysFont('Arial', 18, bold=True)

        # --- intro scénario
        self.intro_images = [f'resources/scenario/{i}.png' for i in range(14)]
        self.intro_texts = [
            "Le grand vaisseau d'exploration arriva au-dessus\nd'une lune rouge pleine de mystères.",
            "Les équipes débarquèrent immédiatement pour installer\nleurs machines et commencer à travailler.",
            "La base, nommée colonie Aethelred Stellar Corp,\ndevint très vite un lieu plein d'espoir.",
            "Les colons menaient une vie de travail régulière\net simple à l'intérieur des dômes.",
            "Mais une nuit, un vaisseau inconnu et menaçant\napparut au-dessus de la base pour l'attaquer.",
            "Des soldats robots étranges envahirent les couloirs\net commencèrent à capturer les habitants.",
            "Au milieu du chaos, une créature gluante et\nterrifiante sortit de l'ombre pour frapper.",
            "L'infection se propagea rapidement, transformant\nles travailleurs en monstres assoiffés de sang.",
            "Les derniers survivants durent fuir à travers\nles décombres pour tenter de s'échapper.",
            "Dans un ultime effort, un vieil homme s'enferma dans la salle\nde contrôle pour envoyer un message de secours.",
            "Loin dans l'espace, un soldat d'élite reçut cet\nappel de détresse sur l'écran de son vaisseau.",
            "Sans hésiter, il pilota son engin en direction de\ncette planète dangereuse pour répondre à l'appel.",
            "Le soldat en armure atterrit au milieu de la nuit\net sortit de son vaisseau.",
            "Prêt à affronter le pire, il s'enfonça\nseul dans la base contaminée."
        ]
        self.intro_index = 0
        self.intro_alpha = 0
        self.intro_state = 'fade_in'
        self.intro_last_time = pg.time.get_ticks()
        self.intro_hold_time = 0
        self.intro_font = pg.font.SysFont('Arial', 30, bold=True)
        self.current_intro_img = None

        # --- vidéos (si OpenCV est disponible)
        self.video = open_video('resources/sprites/doom.mp4')
        self.tunel_video = open_video('resources/textures/tunel.mp4')
        self.sub_video = open_video('resources/textures/sub.mp4')
        self.last_frame = None
        logo_img = pg.image.load('resources/sprites/l.png').convert_alpha()
        self.logo_size = 140
        self.logo_overlay = pg.transform.smoothscale(logo_img, (self.logo_size, self.logo_size))
        self.logo_pos = (WIDTH - self.logo_size + 10, HEIGHT - self.logo_size - 5)
        tm_img = pg.image.load('resources/sprites/tm.png').convert_alpha()
        self.skull_cursor = pg.transform.smoothscale(tm_img, (50, 50))

        self.sound = Sound(self)
        from menus import MenuUI
        self.menu_ui = MenuUI(self)
        self.controls_active = False
        self.treasures_active = False
        from net import Session                    # coopératif en réseau
        from menus import Lobby
        self.net = Session(self)
        self.lobby = Lobby(self)
        self.mp_lobby = False
        self.arena = None                           # mode ARENE (match à mort par manches), voir arena.py
        self.bonus = None                           # niveau bonus : l'arène des champions (bonus.py)
        self.cutscene = None                        # cinématique jouée dans le moteur (entrée dans l'arène)
        self.bonus_wave = 0
        from scope import Scope
        self.scope = Scope(self)                    # lunette du fusil de précision (vrai zoom)
        from wheel import WeaponWheel
        from fx3d import FX3D
        self.wheel = WeaponWheel(self)              # roue de sélection des armes (C / bouton du milieu)
        self.fx3d = FX3D(self)                      # traçantes, chiffres de dégâts, étincelles en 3D
        from cinema import Prologue
        self.prologue = None                        # (cinématique d'ouverture retirée : le menu s'ouvre direct)
        self.intro = None
        self.options.apply_all()
        self.options_menu = OptionsMenu(self)
        self.missions = Missions(self)
        self.hazards = Hazards(self)
        self.holo = HoloMap(self)
        self.driving = None
        self.passenger = None                       # coop : passager de la jeep conduite par le coéquipier
        from airlock import Airlocks
        self.airlocks = Airlocks(self)
        self.new_game(self.difficulty)
        if self.prologue is None:
            self.sound.play_menu_music()
        else:
            pg.mixer.music.stop()                   # la musique du menu démarre après le prologue
        self.set_mouse_capture(False)

    def fallback_x11(self):
        """Wayland indisponible : retour au pilote X11."""
        print("[affichage] Wayland indisponible, retour a X11")
        self.forced_wayland = False
        pg.display.quit()
        os.environ['SDL_VIDEODRIVER'] = 'x11'
        pg.display.init()

    # =================================================================== partie
    def new_game(self, difficulty='MEDIUM', pos=None, chapter=1):
        """Nouvelle partie (chapitre 1 par défaut, ou un chapitre déjà débloqué)."""
        self.difficulty = difficulty
        self.chapter = 1
        self.story = None
        self.bonus_wave = 0
        self.cutscene = None
        if self.ship:
            self.ship.stop()
        self.ship = None
        self.level_progress = {}
        self.explored = {}
        self.extra_lights = {}
        self.airlocks.state.clear()
        self.level_states = {}
        self.prewarmed = False
        self.missions.done_levels = set()
        self.elevator = None
        self.elevator_done = None
        self.dead = False
        self.victory = False
        self.dialogue_active = False
        self.show_map = False
        self.game_start_time = pg.time.get_ticks()
        self.player = Player(self)
        if not hasattr(self, 'object_renderer'):
            self.object_renderer = ObjectRenderer(self)
        self.weapon = Weapon(self)
        cfg = LEVELS[1]
        self.load_level(1, cfg['spawn'], cfg['angle'])
        self.checkpoint()
        if chapter > 1:
            self.give_loadout(chapter)

    # =================================================================== campagne
    def give_loadout(self, chapter):
        """Équipement de départ d'un chapitre lancé directement depuis le menu CHAPITRES."""
        p = self.player
        w = self.weapon
        if chapter >= 2 and 'shotgun' not in w.unlocked_weapons:
            w.unlocked_weapons.append('shotgun')
            p.ammo['shotgun'] = max(p.ammo['shotgun'], 24)
            p.ammo['pistolet'] = max(p.ammo['pistolet'], 80)
            p.armor = max(p.armor, 50)
        if chapter >= 4:
            self.give_new_gear()
        if chapter == 11:                           # arène des champions : tout l'arsenal
            w = self.weapon
            for name in ('mitrailleur', 'sniper'):
                if name not in w.unlocked_weapons:
                    w.unlocked_weapons.append(name)
            p.ammo['mitrailleur'] = max(p.ammo.get('mitrailleur', 0), 180)
            p.ammo['sniper'] = max(p.ammo.get('sniper', 0), 15)
            p.ammo['shotgun'] = max(p.ammo['shotgun'], 40)
            p.ammo['grenade'] = max(p.ammo.get('grenade', 0), 4)

    def give_new_gear(self):
        """Équipement reçu à la station Kepler : fusil à plasma, armure MK-V, soins."""
        p = self.player
        w = self.weapon
        if 'plasma' not in w.unlocked_weapons:
            w.unlocked_weapons.append('plasma')
        p.ammo['plasma'] = max(p.ammo.get('plasma', 0), 120)
        p.armor = 100
        p.health = p.max_health
        w.current_weapon = 'plasma'
        w.load_weapon('plasma')
        w.switch_state = None
        w.reloading = False

    def start_story(self, key_or_pages, on_done):
        pages = STORY[key_or_pages] if isinstance(key_or_pages, str) else key_or_pages
        self.set_mouse_capture(False)
        if hasattr(self, 'weapon'):
            self.weapon.stop_hum()
        self.story = Story(self, pages, on_done)

    def start_chapter(self, chapter, level=None, intro=True):
        """Lance un chapitre (ou directement l'un de ses niveaux) ; chapitre 3 = pilotage du vaisseau."""
        self.chapter = chapter
        self.victory = False
        self.dead = False
        self.paused = False
        self.show_map = False
        self.dialogue_active = False
        if chapter == 3:
            self.weapon.stop_hum()
            self.ship = ShipMode(self)
            self.ship.start()
            self.save_game(level='ship')
            return
        self.level_progress = {}
        self.explored = {}
        self.level_states = {}
        self.prewarmed = False
        # écran de chargement pendant la préparation des niveaux
        self.screen.fill((0, 0, 0))
        t = self.pause_font.render('CHARGEMENT...', True, (200, 200, 200))
        self.screen.blit(t, t.get_rect(center=(HALF_WIDTH, HALF_HEIGHT)))
        pg.display.flip()
        lvl = level if level is not None else CHAPTER_START[chapter]
        cfg = LEVELS[lvl]
        if level is not None and chapter == 1:      # test : équipement de mi-parcours
            w = self.weapon
            if 'shotgun' not in w.unlocked_weapons:
                w.unlocked_weapons.append('shotgun')
            self.player.ammo['shotgun'] = max(self.player.ammo['shotgun'], 24)
            self.player.has_key = lvl == 2          # la salle de contrôle demande la carte d'accès
            self.player.talked_to_doctor = True
        self.load_level(lvl, cfg['spawn'], cfg['angle'])
        self.player.z = self.map.floor_at(*cfg['spawn'])
        self.prewarm_levels()
        self.checkpoint()
        pg.mixer.music.stop()
        if chapter == 11 and level is None and self.bonus is not None:   # entrée dans l'arène : cinématique
            from bonus import ArenaCutscene
            self.cutscene = ArenaCutscene(self, self.bonus)
            self.clock.tick()
            return
        self.sound.play_theme()
        self.sound.start_ambience()
        self.set_mouse_capture(True)
        self.clock.tick()
        self.start_level_intro(lvl, intro)

    def start_level_intro(self, lvl, intro=True, on_done=None):
        """Cinématique d'arrivée dans le niveau (le soldat vu de l'extérieur) : en solo seulement."""
        from intros import SCRIPTS, LevelIntro
        if not intro or lvl not in SCRIPTS:                 # (en coopératif : les deux soldats sont filmés)
            if on_done:
                on_done()
            return
        self.cutscene = LevelIntro(self, lvl, on_done)

    def unlock_chapter(self, chapter):
        if chapter > self.options['chapter_max']:
            self.options['chapter_max'] = chapter
            self.options.save()

    def complete_chapter(self, chapter):
        """Fin d'un chapitre : récit, puis chapitre suivant."""
        self.net.finish('complete_chapter', [chapter])
        self.unlock_chapter(min(10, chapter + 1))
        self.sound.stop_ambience()
        if chapter == 1:
            self.start_story('end1', lambda: self.start_chapter(2))
        elif chapter == 2:
            self.start_story('end2', lambda: self.start_chapter(3))
        elif chapter == 3:
            def to_chapter4():
                self.give_new_gear()
                self.start_chapter(4)
            self.start_story('briefing', to_chapter4)
        else:
            self.start_story(STORY['end4'] + STORY['ch5'], lambda: self.start_chapter(5))

    def board_ship(self):
        if self.chapter == 2 and not self.story:
            if not self.net.gate():
                return
            self.net.finish('board_ship', [])
            self.sound.door.play()
            self.complete_chapter(2)

    def base_enemies_left(self):
        """Ennemis encore en vie dans tous les niveaux du chapitre (base sous-marine)."""
        total = 0
        for lvl in CHAPTER_LEVELS.get(self.chapter, [self.current_level]):
            oh = self.level_states.get(lvl)
            if oh is not None:
                total += oh.alive_count()
        return total

    def try_rescue(self, hostage):
        n = self.base_enemies_left() if self.map.cfg.get('rescue_needs_clear', True) else 0
        if n > 0:
            self.sound.player_pain.play()
            self.object_renderer.notify(f"IL RESTE {n} ENNEMIS DANS LA BASE !", (255, 80, 60), big=True)
            return
        if not self.map.cfg.get('missions') and not self.net.gate():
            return                              # (fin du chapitre : il faut être ensemble)
        hostage.free()
        self.sound.door.play()
        self.object_renderer.notify(f"{hostage.NAME} EST LIBRE !", (120, 255, 160), big=True)
        if self.map.cfg.get('missions'):
            self.checkpoint()                   # (la liste de missions s'en occupe)
        else:
            self.complete_chapter(4)

    # =================================================================== ascenseur du puits (Hadès)
    def start_elevator(self, level):
        """Les portes se referment, la cabine se décroche et descend dans le puits."""
        el = self.map.cfg['elevator']
        self.elevator = {'t': 0.0, 'offset': 0.0, 'speed': 0.0, 'level': level, 'stage': 'close', 'ch': None}
        self.map.close_door(tuple(el['door']))
        self.sound.door.play()
        self.object_renderer.notify("ASCENSEUR : DESCENTE VERS LE FOND DU PUITS", (120, 220, 255), big=True)

    # ----- ascenseurs à cabine à l'intérieur d'un niveau (même cabine, même descente que Hadès)
    def find_ride(self, pos):
        for i, el in enumerate(self.map.cfg.get('elevators', [])):
            for side in ('a', 'b'):
                if tuple(el[side]['dial']) == tuple(pos) or tuple(el[side].get('button', ())) == tuple(pos):
                    return i, side
        return None

    def start_ride(self, pos):
        hit = self.find_ride(pos)
        if hit is None or getattr(self, 'elevator', None):
            return False
        i, side = hit
        el = self.map.cfg['elevators'][i]
        if el.get('needs') and el['needs'] not in self.map.progress:
            self.object_renderer.notify("ASCENSEUR HORS TENSION : " + el.get('hint', "trouve le levier"), (255, 140, 90))
            self.sound.clunk.play()
            return True
        x0, y0, x1, y1 = el[side]['cabin']
        p = self.player
        if not (x0 <= p.x < x1 + 1 and y0 <= p.y < y1 + 1):
            self.object_renderer.notify("ENTRE DANS LA CABINE", (255, 200, 120))
            return True
        down = el.get('down', True) == (side == 'a')
        self.elevator = {'t': 0.0, 'offset': 0.0, 'speed': 0.0, 'level': self.current_level, 'stage': 'close',
                         'ch': None, 'ride': (i, side), 'run': el.get('run', 4800), 'sign': 1 if down else -1,
                         'label': el.get('label', 'ASCENSEUR')}
        self.map.close_door(tuple(el[side]['door']))
        self.sound.door.play()
        self.object_renderer.notify(el.get('label', 'ASCENSEUR') + (" : DESCENTE" if down else " : MONTEE"),
                                    (120, 220, 255), big=True)
        return True

    def ride_teleport(self):
        """La cabine arrive : on ressort dans la cabine jumelle (même position relative, même regard)."""
        i, side = self.elevator['ride']
        el = self.map.cfg['elevators'][i]
        src, dst = el[side], el['b' if side == 'a' else 'a']
        dirs = {'N': -math.pi / 2, 'S': math.pi / 2, 'E': 0.0, 'W': math.pi}
        rot = dirs[dst['side']] - dirs[src['side']]
        sx0, sy0, sx1, sy1 = src['cabin']
        dx0, dy0, dx1, dy1 = dst['cabin']
        p = self.player
        rx, ry = p.x - (sx0 + sx1 + 1) / 2, p.y - (sy0 + sy1 + 1) / 2
        c, s_ = math.cos(rot), math.sin(rot)
        p.x = (dx0 + dx1 + 1) / 2 + rx * c - ry * s_
        p.y = (dy0 + dy1 + 1) / 2 + rx * s_ + ry * c
        p.angle = (p.angle + rot) % math.tau
        p.z = self.map.floor_at(p.x, p.y)
        p.vx = p.vy = 0.0
        self.elevator['dst_door'] = tuple(dst['door'])

    def update_elevator(self, dt):
        e = self.elevator
        e['t'] += dt
        t = e['t']
        snd = self.sound
        if e['stage'] == 'close' and t > 1500:
            e['stage'] = 'go'
            snd.clunk.play()
            snd.boom.play()
            self.raycasting.add_shake(9)
            ls = getattr(snd, 'elevator_loop', None)
            e['ch'] = ls.play(-1, fade_ms=800) if ls is not None else None
        if e['stage'] == 'go':
            k = t - 1500
            run = e.get('run', 9500)
            e['speed'] = min(1.0, k / 1800) * min(1.0, max(0.0, (run - k) / 1800))
            e['offset'] += e['speed'] * dt * 0.55 * e.get('sign', 1)
            self.raycasting.shake = max(self.raycasting.shake, 0.6 + 2.4 * e['speed'])
            lamp = max(0.0, 1 - abs(((e['offset'] + 120) % 256) - 128) / 22)
            if lamp > 0:                                           # une lampe du puits défile : flash dans la cabine
                self.raycasting.flash = max(self.raycasting.flash, 0.4 * lamp * e['speed'])
            p = self.player
            if random.random() < 0.35 * e['speed']:                # rouille qui s'effrite du grillage
                self.object_renderer._add(p.x + random.uniform(-0.7, 0.7), p.y + random.uniform(-0.7, 0.7), 0.97,
                                          random.uniform(-0.0002, 0.0002), random.uniform(-0.0002, 0.0002), -0.0003,
                                          random.uniform(900, 1600), random.uniform(0.006, 0.012),
                                          random.choice([(120, 64, 30), (90, 50, 26), (140, 90, 50)]), 'gib')
            if e['ch']:
                e['ch'].set_volume(snd.sfx_level() * (0.3 + 0.7 * e['speed']))
            if random.random() < 0.012 * e['speed']:              # secousses des guides, poussière qui tombe
                self.raycasting.add_shake(5)
                p = self.player
                for _ in range(10):
                    self.object_renderer._add(p.x + random.uniform(-0.8, 0.8), p.y + random.uniform(-0.8, 0.8),
                                              0.98, 0, 0, -0.0005, random.uniform(700, 1300), 0.012,
                                              (130, 130, 135), 'gib')
            if k > run:
                e['stage'] = 'stop'
                e['t_stop'] = t
                if e.get('ride'):
                    self.ride_teleport()
                if e['ch']:
                    e['ch'].fadeout(400)
                snd.clunk.play()
                snd.boom.play()
                self.raycasting.add_shake(12)
        if e['stage'] == 'stop' and t - e['t_stop'] > 1400 and e.get('ride'):
            self.map.open_door(e['dst_door'])
            self.sound.door.play()
            self.elevator = None
            return
        if e['stage'] == 'stop' and t - e['t_stop'] > 1400:
            lvl = e['level']
            self.elevator = None
            self.elevator_done = lvl
            self.complete_level(lvl)

    def draw_elevator_hud(self):
        e = self.elevator
        if not e:
            return
        depth = int(e['offset'] * 0.26)
        f = self.object_renderer.font_mono
        panel = pg.Surface((340, 64), pg.SRCALPHA)
        panel.fill((4, 18, 26, 170))
        pg.draw.rect(panel, (80, 220, 255), panel.get_rect(), 1)
        panel.blit(f.render(e.get('label', "ASCENSEUR DU PUITS"), True, (80, 220, 255)), (12, 8))
        col = (255, 200, 80) if e['speed'] > 0.05 else (120, 255, 160)
        if e.get('ride'):
            txt = ("EN DESCENTE" if e['sign'] > 0 else "EN MONTEE") if e['stage'] != 'stop' else "ARRIVEE"
            panel.blit(f.render(f"{txt}   {abs(depth):3d} m", True, col), (12, 34))
        else:
            panel.blit(f.render(f"PROFONDEUR  -{depth:4d} m", True, col), (12, 34))
        self.screen.blit(panel, (HALF_WIDTH - 170, 64))

    # =================================================================== portails blindés
    def gate_faces(self, pos):
        x, y = pos
        fl = self.map.floor_cells
        if (x - 1, y) in fl or (x + 1, y) in fl:
            return [(x - 0.05, y + 0.5), (x + 1.05, y + 0.5)], (0, 1)
        return [(x + 0.5, y - 0.05), (x + 0.5, y + 1.05)], (1, 0)

    def on_gate_opening(self, pos):
        """Le portail se déverrouille : sirène hydraulique, vapeur qui fuse, étincelles, secousse."""
        now = pg.time.get_ticks()
        p = self.player
        d = math.hypot(p.x - pos[0] - 0.5, p.y - pos[1] - 0.5)
        if self.map.cfg.get('gate_tex') == 'herse':              # herse du colisée : poussière de pierre
            faces, along = self.gate_faces(pos)
            for fx, fy in faces:
                self.object_renderer.spawn_smoke(fx, fy, 0.95, 3, size=(0.2, 0.4), life=(1200, 2200),
                                                 color=(130, 112, 92), rise=-0.0001, spread=0.4)
            return
        if now - getattr(self, '_gate_snd', 0) > 800:            # (une barrière de 7 portails : un seul son)
            self._gate_snd = now
            s = getattr(self.sound, 'gate_open', None)
            if s:
                ch = s.play()
                if ch:
                    ch.set_volume(self.sound.sfx_level() * max(0.15, 1 - d / 14))
            if d < 10:
                self.raycasting.add_shake(max(1.5, 7 - d * 0.6))
        r = self.object_renderer
        faces, along = self.gate_faces(pos)
        for fx, fy in faces:
            for _ in range(5):                                    # jets de vapeur au pied du portail
                o = random.uniform(-0.45, 0.45)
                r.spawn_smoke(fx + along[0] * o, fy + along[1] * o, random.uniform(0.0, 0.15), 1, size=(0.25, 0.45),
                              life=(1100, 2000), color=(215, 220, 228), rise=0.0009, spread=0.05)

    def update_gate_fx(self):
        """Pendant la montée du portail : étincelles qui jaillissent du bas des lames, gyrophares."""
        r = self.object_renderer
        herse = self.map.cfg.get('gate_tex') == 'herse'
        for pos, off in self.map.gate_anims.items():
            if herse:                                             # la herse racle la pierre : poussière
                if random.random() < 0.15:
                    faces, along = self.gate_faces(pos)
                    fx, fy = random.choice(faces)
                    r.spawn_smoke(fx + along[0] * random.uniform(-0.45, 0.45), fy + along[1] * random.uniform(-0.45, 0.45),
                                  max(0.02, off), 1, size=(0.12, 0.25), life=(800, 1400), color=(125, 108, 90),
                                  rise=-0.00015, spread=0.05)
                continue
            if random.random() < 0.5:
                faces, along = self.gate_faces(pos)
                fx, fy = random.choice(faces)
                o = random.uniform(-0.45, 0.45)
                r.spawn_sparks(fx + along[0] * o, fy + along[1] * o, max(0.02, off * 1.0), random.uniform(0, math.tau))

    def on_gate_opened(self, pos):
        self.sound.clunk.play()
        r = self.object_renderer
        faces, along = self.gate_faces(pos)
        for fx, fy in faces:
            for _ in range(4):                                    # poussière qui tombe du linteau
                o = random.uniform(-0.45, 0.45)
                r.spawn_smoke(fx + along[0] * o, fy + along[1] * o, 0.85, 1, size=(0.2, 0.35), life=(900, 1500),
                              color=(125, 118, 108), rise=-0.0002, spread=0.05)

    def reveal_secret(self, pos):
        """La paroi coulisse : grondement, poussière, secousse... une cachette !"""
        gm = self.map
        if pos not in gm.world_map:
            return
        gm.world_map.pop(pos, None)
        gm.floor_cells.add(pos)
        gm.progress.add('s:%d,%d' % pos)
        gm.version += 1
        gm.dirty_paths = True
        gm.minimap_dirty = True
        snd = getattr(self.sound, 'secret', None)
        if snd:
            snd.play()
        self.raycasting.add_shake(6)
        self.object_renderer.spawn_smoke(pos[0] + 0.5, pos[1] + 0.5, 0.3, 10, size=(0.3, 0.6), life=(1400, 2600),
                                         color=(140, 132, 120), rise=0.0003, spread=0.45)
        self.object_renderer.notify("PASSAGE SECRET DECOUVERT !", (255, 210, 110), big=True)
        self.pathfinding = PathFinding(self)

    def on_door_opening(self, pos):
        """Une porte se déverrouille : étincelles au bord du battant, fumée / poussière qui s'échappe."""
        r = self.object_renderer
        faces, along = self.gate_faces(pos)
        for fx, fy in faces:
            for _ in range(2):
                r.spawn_sparks(fx + along[0] * random.uniform(-0.45, 0.45), fy + along[1] * random.uniform(-0.45, 0.45),
                               random.uniform(0.2, 0.9), random.uniform(0, math.tau))
            r.spawn_smoke(fx, fy, random.uniform(0.1, 0.6), 3, size=(0.22, 0.4), life=(900, 1700),
                          color=(150, 148, 144), rise=0.0004, spread=0.35)

    def complete_level(self, level):
        """Toutes les missions du niveau sont accomplies : récit, puis niveau suivant (ou fin du jeu)."""
        self.net.finish('complete_level', [level])
        if self.map.cfg.get('elevator') and getattr(self, 'elevator_done', None) != level:
            if not getattr(self, 'elevator', None):
                self.start_elevator(level)              # d'abord, la vraie descente en ascenseur
            return
        story, nxt = LEVEL_NEXT.get(level, (None, None))
        self.sound.stop_ambience()
        self.hazards.reset()
        self.leave_vehicle()
        if nxt is None:
            self.unlock_chapter(10)
            self.play_end_music()
            self.start_story(story or 'end10', self.final_victory)
        elif isinstance(nxt, tuple):                    # fin de chapitre : récit puis chapitre suivant
            ch = nxt[1]
            self.unlock_chapter(ch)
            self.start_story(story, lambda: self.start_chapter(ch))
        else:
            self.start_story(story, lambda: self.start_chapter(self.chapter, level=nxt))

    # =================================================================== véhicule, vortex, boss
    def leave_vehicle(self):
        if getattr(self, 'passenger', None):
            self.passenger = None
        if getattr(self, 'driving', None):
            self.driving.engine(False)
            self.driving = None

    def teleport(self, dest, color=(130, 80, 255)):
        """Traversée d'un vortex : on ressort par le portail jumeau."""
        p = self.player
        p.x, p.y = dest
        p.z = self.map.floor_at(*dest)
        p.vx = p.vy = 0.0
        for s in getattr(self.object_handler, 'portals', []):
            if math.hypot(s.x - dest[0], s.y - dest[1]) < 0.3:
                s.armed = False
        snd = getattr(self.sound, 'portal', None)
        if snd:
            snd.play()
        self.raycasting.add_shake(8)
        self.object_renderer.portal_fx = (pg.time.get_ticks(), color)

    def draw_portal_fx(self):
        fx = getattr(self.object_renderer, 'portal_fx', None)
        if not fx:
            return
        t0, col = fx
        k = (pg.time.get_ticks() - t0) / 700
        if k >= 1:
            self.object_renderer.portal_fx = None
            return
        layer = pg.Surface(RES, pg.SRCALPHA)
        layer.fill((*col, int(200 * (1 - k))))
        for i in range(6):                                  # anneaux qui s'élargissent depuis le centre
            r = int((k * 1.3 + i * 0.15) * WIDTH * 0.6)
            pg.draw.circle(layer, (255, 255, 255, int(160 * (1 - k))), (HALF_WIDTH, HALF_HEIGHT), r, 6)
        self.screen.blit(layer, (0, 0))

    def update_portal_hum(self):
        hum = getattr(self.sound, 'portal_hum', None)
        if hum is None:
            return
        p = self.player
        best = 99.0
        for s in getattr(self.object_handler, 'generators', []):     # ronronnement des générateurs en marche
            if s.on:
                best = min(best, math.hypot(s.x - p.x, s.y - p.y))
        ch = getattr(self, '_hum_ch', None)
        if best < 8:
            if ch is None or not ch.get_busy():
                ch = self._hum_ch = hum.play(-1, fade_ms=400)
            if ch:
                ch.set_volume((1 - best / 8) * 0.7 * self.sound.ambience_level())
        elif ch:
            ch.fadeout(300)
            self._hum_ch = None

    def draw_boss_bar(self):
        if not self.map.cfg.get('boss'):
            return
        boss = next((n for n in self.object_handler.npc_list if type(n).__name__ == 'DevourerNPC'), None)
        if boss is None or not boss.alive or not boss.roared:
            return
        w = 560
        x, y = HALF_WIDTH - w // 2, 70
        frac = max(0.0, boss.health / boss.max_health)
        pg.draw.rect(self.screen, (20, 4, 6), (x - 4, y - 4, w + 8, 26))
        pg.draw.rect(self.screen, (90, 10, 14), (x, y, w, 18))
        col = (255, 50, 40) if boss.enraged and (pg.time.get_ticks() // 200) % 2 else (200, 30, 60)
        pg.draw.rect(self.screen, col, (x, y, int(w * frac), 18))
        for th in (0.25, 0.5, 0.75):
            pg.draw.line(self.screen, (0, 0, 0), (x + int(w * th), y), (x + int(w * th), y + 18), 2)
        t = self.small_font.render("LE DEVOREUR", True, (255, 200, 190))
        self.screen.blit(t, t.get_rect(midbottom=(HALF_WIDTH, y - 6)))

    def load_level(self, level, pos, angle):
        if hasattr(self, 'fx3d'):
            self.fx3d.clear()
            self.fx3d.rings.clear()
        if self.arena is None and not getattr(self, 'prewarming', False):
            import ragdoll
            ragdoll.clear()
        self.hazards.reset()
        self.leave_vehicle()
        self.current_level = level
        self.map = Map(self, level)
        p = self.player
        p.x, p.y = pos
        p.angle = angle
        p.vx = p.vy = 0.0
        p.pitch = 0.0
        if not hasattr(self, 'raycasting'):
            self.raycasting = RayCasting(self)
        else:
            self.raycasting.set_level_params()
        if level in self.level_states:
            self.object_handler = self.level_states[level]
            # le niveau a pu changer de difficulté depuis (retour menu) : on garde l'état sauvegardé
        else:
            self.object_handler = ObjectHandler(self, self.difficulty)
            self.pathfinding = PathFinding(self)
            self.object_handler.setup()
            self.level_states[level] = self.object_handler
        self.pathfinding = PathFinding(self)
        self.object_renderer.set_level()
        self.setup_bonus()
        self.on_enter_level()
        if self.in_gameplay() and not self.paused and not getattr(self, 'prewarming', False):
            self.sound.play_level_music(level)          # chaque niveau a sa musique

    def setup_bonus(self):
        """Niveau bonus : le gestionnaire du combat de l'arène (vagues, public, Reine)."""
        if getattr(self, 'prewarming', False):
            return
        if self.map.cfg.get('bonus_arena') and self.arena is None:
            from bonus import BonusArena
            self.bonus = BonusArena(self)
        elif self.bonus is not None:
            from bonus import ArenaSounds
            ArenaSounds.get(self).stop()
            self.bonus = None

    def prewarm_levels(self):
        """Prépare tous les niveaux (monstres, objets, images, textures) pendant l'écran de consignes :
        ensuite, prendre un escalier ne provoque plus aucun à-coup."""
        p = self.player
        self.prewarming = True
        saved = (self.current_level, self.map, self.object_handler, self.pathfinding, p.x, p.y)
        for lvl in CHAPTER_LEVELS.get(self.chapter, [self.current_level]):
            cfg = LEVELS[lvl]
            if lvl in self.level_states:
                continue
            try:
                self.current_level = lvl
                self.map = Map(self, lvl)
                p.x, p.y = cfg['spawn']
                oh = ObjectHandler(self, self.difficulty)
                self.object_handler = oh
                self.pathfinding = PathFinding(self)
                oh.setup()
                self.level_states[lvl] = oh
                self.object_renderer.set_level()
            except Exception:
                import traceback
                traceback.print_exc()
        (self.current_level, self.map, self.object_handler, self.pathfinding, p.x, p.y) = saved
        self.prewarming = False
        self.raycasting.set_level_params()
        self.object_renderer.set_level()
        self.prewarmed = True

    def on_enter_level(self):
        if hasattr(self, 'holo') and not getattr(self, 'prewarming', False):
            self.holo._cache.clear()
        """Niveau plongé dans le noir : la lampe du casque s'allume d'elle-même."""
        if self.map.cfg.get('dark') and not getattr(self, 'prewarming', False):
            self.player.flashlight = True
            self.object_renderer.notify("NOIR TOTAL : LAMPE ALLUMEE  [L]", (255, 120, 90), big=True)

    def check_stairs(self):
        """Vrais escaliers : à mi-hauteur, on passe dans le niveau relié SANS coupure.
        La cage d'escalier existe à l'identique dans les deux niveaux : on garde la position
        (décalée), le regard, l'élan et la hauteur du joueur."""
        p = self.player
        sw = self.map.stair_switch_for(p.map_pos)
        if sw is None:
            return
        self.stair_switch(sw)

    def stair_switch(self, sw):
        p = self.player
        keep = (p.angle, p.pitch, p.vx, p.vy, p.step_phase, p.moving, p.recoil)
        ox, oy = sw['offset']
        level = sw['to']
        self.current_level = level
        self.map = Map(self, level)
        p.x += ox
        p.y += oy
        p.z += sw['dz']
        p.angle, p.pitch, p.vx, p.vy, p.step_phase, p.moving, p.recoil = keep
        self.raycasting.set_level_params()
        if level in self.level_states:
            self.object_handler = self.level_states[level]
        else:
            self.object_handler = ObjectHandler(self, self.difficulty)
            self.pathfinding = PathFinding(self)
            self.object_handler.setup()
            self.level_states[level] = self.object_handler
        self.pathfinding = PathFinding(self)
        self.object_renderer.set_level()
        self.on_enter_level()
        self.sound.play_level_music(level)          # l'escalier mène à un autre lieu : autre musique
        self.checkpoint()
        self.clock.tick()                   # le chargement ne compte pas comme du temps de jeu

    def checkpoint(self):
        p = self.player
        self.checkpoint_data = {
            'level': self.current_level, 'pos': (p.x, p.y), 'angle': p.angle,
            'health': p.health, 'armor': p.armor, 'ammo': dict(p.ammo), 'has_key': p.has_key,
            'talked': p.talked_to_doctor,
            'weapons': list(self.weapon.unlocked_weapons), 'current': self.weapon.current_weapon,
            'progress': set(self.level_progress.get(self.current_level, set())),
        }
        self.save_game()

    # =================================================================== sauvegarde
    def save_path(self):
        return os.path.join(os.path.dirname(OPTIONS_PATH), 'sauvegarde.json')

    def save_game(self, level=None):
        """Sauvegarde automatique au dernier point de passage (reprise via CONTINUER)."""
        if getattr(self, 'prewarming', False) or not hasattr(self, 'player') or self.arena is not None:
            return
        if level is None and (self.menu_active or self.loading_active or self.intro_active or self.helmet_active
                              or self.story or self.difficulty_menu_active or self.chapter_menu_active):
            return                              # (ex. la partie créée en fond au lancement du jeu)
        import json
        p = self.player
        data = {
            'version': 1, 'chapter': self.chapter, 'difficulty': self.difficulty,
            'level': level if level is not None else self.current_level,
            'pos': [p.x, p.y], 'angle': p.angle, 'health': p.health, 'armor': p.armor,
            'ammo': dict(p.ammo), 'has_key': p.has_key, 'talked': p.talked_to_doctor,
            'weapons': list(self.weapon.unlocked_weapons), 'current': self.weapon.current_weapon,
            'progress': {str(k): sorted(v) for k, v in self.level_progress.items()},
            'done_levels': sorted(self.missions.done_levels),
        }
        try:
            if not self.save_path().endswith('.json'):     # garde-fou : jamais écrire ailleurs qu'un .json
                return
            with open(self.save_path(), 'w', encoding='utf-8') as f:
                json.dump(data, f)
        except OSError as e:
            print(f"Sauvegarde impossible : {e}")

    def load_save(self):
        import json
        try:
            with open(self.save_path(), encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def continue_game(self):
        """Reprend la partie au dernier point de passage sauvegardé."""
        d = self.load_save()
        if not d:
            return False
        ch, lvl = d['chapter'], d['level']
        self.new_game(d.get('difficulty', 'MEDIUM'), chapter=ch)
        self.menu_active = False
        if self.video is not None:
            self.video.release()
            self.video = None
        pg.mixer.music.stop()
        if ch == 3 or lvl == 'ship':
            self.start_chapter(3)
            return True
        self.start_chapter(ch, level=lvl, intro=False)
        p = self.player
        for k, v in d.get('progress', {}).items():
            self.level_progress.setdefault(int(k), set()).update(v)
        self.missions.done_levels = set(d.get('done_levels', []))
        p.health, p.armor = d['health'], d['armor']
        p.ammo.update(d['ammo'])
        p.has_key, p.talked_to_doctor = d['has_key'], d['talked']
        w = self.weapon
        w.unlocked_weapons = list(d['weapons'])
        w.current_weapon = d['current'] if d['current'] in w.unlocked_weapons else w.unlocked_weapons[0]
        w.load_weapon(w.current_weapon)
        w.switch_state, w.reloading = None, False
        self.load_level(lvl, tuple(d['pos']), d['angle'])   # leviers / herses reconstruits avec la progression
        p.z = self.map.floor_at(p.x, p.y)
        self.checkpoint()
        self.object_renderer.notify("PARTIE REPRISE AU DERNIER POINT DE PASSAGE", (120, 220, 255), big=True)
        return True

    def menu_entries(self):
        if os.path.exists(self.save_path()):
            return ['CONTINUER', 'NOUVELLE PARTIE', 'CHAPITRES', 'MULTIJOUEUR', 'TRESORS', 'COMMANDES',
                    'PARAMETRES', 'QUITTER']
        return ['JOUER', 'CHAPITRES', 'MULTIJOUEUR', 'TRESORS', 'COMMANDES', 'PARAMETRES', 'QUITTER']

    def respawn(self):
        if self.net.connected and self.net.same_level() and not self.net.remote.get('dead'):
            self.coop_respawn()                 # coop : on revient auprès du coéquipier, le niveau continue
            return
        cp = self.checkpoint_data
        lvl = cp['level']
        self.level_states.pop(lvl, None)        # les monstres du niveau réapparaissent
        countdown = self.hazards.countdown_len if self.hazards.countdown_end is not None else 0
        self.level_progress[lvl] = set(cp['progress'])
        p = self.player
        p.health = max(cp['health'], 50)
        p.armor = cp['armor']
        p.ammo = dict(cp['ammo'])
        p.ammo['pistolet'] = max(p.ammo['pistolet'], 20)
        p.has_key = cp['has_key']
        p.talked_to_doctor = cp['talked']
        p.recoil = 0.0
        self.weapon.unlocked_weapons = list(cp['weapons'])
        self.weapon.current_weapon = cp['current']
        self.weapon.load_weapon(cp['current'])
        self.weapon.reloading = False
        self.weapon.switch_state = None
        self.load_level(lvl, cp['pos'], cp['angle'])
        if countdown:                           # mort pendant l'évacuation : le compte à rebours repart
            self.hazards.countdown_len = countdown
            self.hazards.countdown_end = pg.time.get_ticks() + countdown * 1000
        self.object_renderer.damage_alpha = 0
        self.dead = False
        self.sound.play_theme()

    # ----- coop : passager de la jeep
    def enter_passenger(self, jeep):
        self.passenger = jeep
        self.passenger_cam = 2.9
        self.sound.door.play()
        self.object_renderer.notify("PASSAGER : SOURIS POUR VISER, CLIC POUR TIRER, E POUR DESCENDRE",
                                    (255, 210, 120), big=True)

    def leave_passenger(self):
        j = self.passenger
        self.passenger = None
        if j is None:
            return
        p = self.player
        for side in (1, -1):
            a = j.heading + side * math.pi / 2
            x, y = j.x + math.cos(a) * 1.3, j.y + math.sin(a) * 1.3
            if not self.map.is_blocked(int(x), int(y)):
                p.x, p.y = x, y
                break
        p.z = self.map.floor_at(p.x, p.y)
        p.pitch = 0.0
        self.sound.door.play()

    def update_passenger(self):
        """Vue à la 3e personne derrière la jeep (on tourne la caméra à la souris), tir libre au viseur."""
        j = self.passenger
        p = self.player
        if not j.remote_driven:                     # le conducteur est descendu
            self.leave_passenger()
            self.object_renderer.notify("LE CONDUCTEUR EST DESCENDU", (255, 200, 120))
            return
        p.mouse_control()
        d = 2.9
        while d > 0.8:
            cx, cy = j.x - math.cos(p.angle) * d, j.y - math.sin(p.angle) * d
            if not self.map.is_blocked(int(cx), int(cy)):
                break
            d -= 0.15
        p.x, p.y = j.x - math.cos(p.angle) * d, j.y - math.sin(p.angle) * d
        p.z = max(self.map.floor_at(p.x, p.y), j.z) + 0.55
        p.vx = p.vy = 0.0
        p.moving = False
        if pg.mouse.get_pressed()[0] and self.mouse_captured:
            p.fire()
        p.check_interaction()

    def coop_respawn(self):
        """Coopératif : le soldat tombé réapparaît à côté de son coéquipier, avec 60 PV, sans recharger
        le niveau (les deux parties restent identiques)."""
        p = self.player
        rx, ry = self.net.remote['x'], self.net.remote['y']
        spot = (rx, ry)
        for a in range(8):
            x, y = rx + math.cos(a * math.pi / 4) * 0.9, ry + math.sin(a * math.pi / 4) * 0.9
            if not self.map.is_blocked(int(x), int(y)):
                spot = (x, y)
                break
        p.x, p.y = spot
        p.z = self.map.floor_at(*spot)
        p.health = 60
        p.ammo['pistolet'] = max(p.ammo['pistolet'], 20)
        p.recoil = 0.0
        self.object_renderer.damage_alpha = 0
        self.dead = False
        self.set_mouse_capture(True)
        self.sound.play_theme()
        self.object_renderer.notify("TON COEQUIPIER T'A RELEVE", (120, 255, 160), big=True)

    def on_player_death(self):
        if self.arena is not None:                  # arène : on devient spectateur jusqu'à la manche suivante
            self.arena.local_died()
            return
        self.holo.close_now()
        if not self.dead:
            self.dead = True
            self.dead_time = pg.time.get_ticks()
            self.dialogue_active = False
            self.show_map = False
            pg.mixer.music.fadeout(1500)

    def on_victory(self):
        """Interrupteur final du chapitre 1 : la suite de l'aventure commence."""
        if self.chapter < 4:
            self.complete_chapter(self.chapter)
        else:
            self.final_victory()

    def wipe_progress(self):
        """Nouvelle partie : la dernière sauvegarde et les trésors de collection sont effacés."""
        try:
            if self.save_path().endswith('.json'):
                os.remove(self.save_path())
        except OSError:
            pass
        self.options['treasures'] = []
        self.options.save()
        self.main_options = self.menu_entries()

    def play_end_music(self):
        """Musique de fin de jeu (épilogue puis écran de victoire)."""
        path = 'resources/music/fin.ogg'
        if getattr(self.sound, 'current_music', None) != path or not pg.mixer.music.get_busy():
            self.sound.set_music(path, 0.22, fade_ms=2500)

    def final_victory(self):
        self.play_end_music()
        try:                                    # campagne terminée : plus rien à continuer
            os.remove(self.save_path())
        except OSError:
            pass
        if not self.victory:
            self.victory = True
            self.victory_time = pg.time.get_ticks()
            self.total_time = (self.victory_time - self.game_start_time) // 1000
            self.sound.door.play()
            self.sound.stop_ambience()

    def objective_target(self):
        """Position (x, y) et nom de la prochaine étape, pour le marqueur d'objectif."""
        if self.arena is not None:
            return None                             # arène : pas d'objectif, juste survivre
        p = self.player
        gmap = self.map
        if gmap.cfg.get('missions'):
            return self.missions.target()
        route = ROUTES.get(self.current_level, {}).get('key' if p.has_key else 'nokey', [])

        def front(pos):
            d = gmap.facing.get(pos)
            if d:
                dx, dy = DIRS[d]
                return pos[0] + 0.5 + dx * 0.55, pos[1] + 0.5 + dy * 0.55
            return pos[0] + 0.5, pos[1] + 0.5
        for kind, arg, label in route:
            if kind == 'doctor':
                if not p.talked_to_doctor and self.object_handler.doctor:
                    d = self.object_handler.doctor
                    return d.x, d.y, label
            elif kind == 'lever':
                if arg not in gmap.progress:
                    pos = next((q for q, g in gmap.levers.items() if g == arg), None)
                    if pos:
                        return (*front(pos), label)
                    fires = [c for c, g in gmap.fire_cells.items() if g == arg]
                    if fires:                           # feu : d'abord l'extincteur, puis les flammes
                        if 'extincteur' not in self.weapon.unlocked_weapons:
                            it = next((q for k, q in gmap.cfg.get('items', []) if k == 'extinguisher'), None)
                            if it:
                                return it[0], it[1], 'EXTINCTEUR'
                        c = min(fires, key=lambda c: (c[0] - p.x) ** 2 + (c[1] - p.y) ** 2)
                        return c[0] + 0.5, c[1] + 0.5, 'FEU'
            elif kind == 'item':
                done = p.has_key if arg == 'key' else ('shotgun' in self.weapon.unlocked_weapons)
                if not done:
                    pos = next((q for k, q in gmap.cfg.get('items', []) if k == arg), None)
                    if pos:
                        return pos[0], pos[1], label
            elif kind == 'door':
                if arg in gmap.world_map:
                    return arg[0] + 0.5, arg[1] + 0.5, label
            elif kind == 'enemies':
                alive = [n for n in self.object_handler.npc_list if n.alive]
                if alive:
                    n = min(alive, key=lambda n: (n.x - p.x) ** 2 + (n.y - p.y) ** 2)
                    return n.x, n.y, f"{label}S ({len(alive)})"
            elif kind == 'switch':
                if not self.victory:
                    return (*front(arg), label)
            elif kind == 'link':
                return (*front(arg), label)
            elif kind == 'ship':
                return arg[0] + 0.5, arg[1] + 0.5, label
            elif kind == 'hostage':
                h = self.object_handler.hostage
                if h and not h.freed:
                    return h.x, h.y, label
            elif kind == 'stairs':
                sw = next((w for w in gmap.stairwells if w['to'] == arg), None)
                if sw:
                    # on vise l'entrée de la cage (palier du haut ou du bas selon le niveau)
                    c = sw['path'][0] if sw['role'] == 'upper' else sw['path'][-1]
                    return c[0] + 0.5, c[1] + 0.5, label
        return None

    def weapon_unlocked(self):
        return self.weapon.unlocked_weapons

    def current_objective(self):
        p = self.player
        lvl = self.current_level
        if self.map.cfg.get('missions'):
            m = self.missions.current()
            return "OBJECTIF : " + (self.missions.label(m) if m else "mission accomplie")
        if lvl == 1 and not p.talked_to_doctor:
            return "OBJECTIF : parle au Docteur Trac  [E]"
        if lvl == 2:
            if not p.has_key:
                return "OBJECTIF : il te faut la carte d'acces (au reacteur, sous le sous-sol)"
            n = self.object_handler.alive_count()
            if n:
                return f"OBJECTIF : elimine tous les ennemis ({n} restants) puis active l'interrupteur"
            return "OBJECTIF : active l'interrupteur final !"
        if lvl == 10:
            if 'spatioport' not in self.map.progress:
                return "OBJECTIF : la tour de controle (au nord) ouvre la barriere du spatioport"
            return "OBJECTIF : cours jusqu'au vaisseau a l'est et monte a bord  [E]"
        if lvl in (20, 21, 22):
            n = self.base_enemies_left()
            if lvl == 20:
                return "OBJECTIF : descends aux laboratoires (escalier du poste de controle) - evite les cables"
            if lvl == 21:
                return "OBJECTIF : la cellule est vide... suis le sang : escalier de la salle de confinement"
            if n:
                return f"OBJECTIF : elimine TOUT ce qui vit dans la base et le Nid ({n} restants)"
            return "OBJECTIF : arrache le cocon et libere le Professeur Okafor  [E]"
        if lvl == 6:
            return "BONUS : fouille l'infirmerie - le levier des dortoirs ouvre la reserve"
        if lvl == 7:
            return "BONUS : explore l'observatoire - le levier au fond du dome ouvre le local d'armes"
        if p.has_key:
            return "OBJECTIF : rejoins la salle de controle par le tunnel (secteur A)"
        if lvl == 1:
            return "OBJECTIF : descends au sous-sol (porte verte) puis au reacteur"
        if lvl == 3:
            if gmap_fire := self.map.fire_cells:
                if 'extincteur' not in self.weapon.unlocked_weapons:
                    return "OBJECTIF : trouve l'extincteur pour eteindre la vapeur enflammee"
                return "OBJECTIF : eteins le feu a l'extincteur [4], puis le levier de l'escalier"
            return "OBJECTIF : trouve l'escalier du reacteur - actionne le levier"
        if lvl == 4:
            if self.map.fire_cells and 'extincteur' not in self.weapon.unlocked_weapons:
                return "OBJECTIF : prends l'extincteur, eteins les feux, recupere la carte d'acces"
            return "OBJECTIF : eteins les feux [4] et recupere la carte d'acces"
        if lvl == 5:
            return "BONUS : ouvre l'armurerie du laboratoire"
        return ""

    # =================================================================== souris
    def set_mouse_capture(self, captured):
        """Capture de la souris.

        Mode 'relatif' (par défaut, standard des FPS) : curseur caché + confiné, SDL envoie
        les déplacements bruts (event.rel) même quand le curseur touche un bord.
        Mode 'recentrage' (secours, choisi automatiquement si le mode relatif ne marche pas
        sur cette machine, ex. WSL) : le curseur est replacé au centre régulièrement.
        """
        self.mouse_captured = captured
        self.mouse_dx = self.mouse_dy = 0
        self._bad_motion = 0
        if hasattr(self, 'player'):
            self.player.reset_mouse()
        # relatif : confiné + caché (SDL envoie les déplacements bruts)
        # curseur (WSL) : confiné mais PAS caché via SDL (sinon SDL réactive son mode relatif,
        # cassé sous WSL) -> curseur transparent à la place
        pg.event.set_grab(bool(captured) and self.wants_grab())
        self.apply_cursor(force=True)
        pg.mouse.get_rel()

    def cursor_should_hide(self):
        return not (self.menu_active or self.difficulty_menu_active or self.paused or self.victory
                    or self.options_menu.active or self.chapter_menu_active or self.controls_active
                    or self.treasures_active or self.mp_lobby)

    def wsl_soft_hide(self):
        """Sous WSL hors mode relatif, pygame active le mode relatif (cassé sous WSL) si le curseur est
        à la fois caché ET confiné. En plein écran le curseur ne peut pas sortir de l'écran :
        on le cache vraiment, sans le confiner. En fenêtre : confiné + curseur transparent."""
        return IS_WSL and self.mouse_mode != 'relatif' and not self.fullscreen

    def wants_grab(self):
        if self.mouse_mode == 'relatif':
            return True
        return self.wsl_soft_hide()

    def make_blank_cursor(self):
        """Curseur 100 % transparent. Le format monochrome (bitmap) est reconnu partout, y compris
        sous WSL / X11 où les curseurs en couleur sont parfois ignorés (la flèche restait visible)."""
        try:
            return pg.cursors.Cursor((8, 8), (0, 0), (0,) * 8, (0,) * 8)
        except (pg.error, TypeError, ValueError):
            return pg.cursors.Cursor((0, 0), pg.Surface((8, 8), pg.SRCALPHA))

    def apply_cursor(self, force=False):
        """Curseur invisible pendant tout le jeu (caché ET remplacé par un curseur transparent,
        car certains systèmes ignorent l'un ou l'autre) : seul le viseur, au centre, est visible."""
        hide = self.cursor_should_hide()
        sdl_hide = hide and not self.wsl_soft_hide()
        if not force and hide == getattr(self, '_cursor_hidden', None) \
                and self.fullscreen == getattr(self, '_cursor_fs', None):
            # certains systèmes réaffichent le curseur (plein écran, focus...) : on vérifie à chaque image
            if sdl_hide and pg.mouse.get_visible():
                pg.mouse.set_visible(False)
            return
        self._cursor_hidden = hide
        self._cursor_fs = self.fullscreen
        # sous WSL, cacher le curseur pendant qu'il est confiné basculerait en mode relatif (cassé)
        if IS_WSL and self.mouse_mode != 'relatif':
            pg.event.set_grab(bool(self.mouse_captured) and self.wants_grab())
        try:
            if hide:
                if not hasattr(self, '_blank_cursor'):
                    self._blank_cursor = self.make_blank_cursor()
                pg.mouse.set_cursor(self._blank_cursor)
            else:
                pg.mouse.set_cursor(pg.SYSTEM_CURSOR_ARROW)
        except (pg.error, AttributeError, TypeError):
            pass
        pg.mouse.set_visible(not sdl_hide)

    def check_relative_probe(self):
        """WSL + Wayland : si le mode relatif ne reçoit aucun mouvement de souris pendant 4 s de déplacement,
        c'est que WSL ne le transmet pas => retour au mode curseur (la souris reste utilisable)."""
        if not self.rel_probe:
            return
        if self.mouse_mode != 'relatif' or not self.mouse_auto:
            self.rel_probe = False
            return
        if self.rel_motion_seen:
            self.rel_probe = False
            print("[souris] mode relatif OK sous WSL/Wayland")
            return
        if self.mouse_captured and self.in_gameplay() and not (self.paused or self.dead or self.victory
                                                                or self.dialogue_active) \
                and self.player.moving:     # on ne compte que pendant que le joueur joue vraiment
            self.rel_probe_time += self.delta_time
            if self.rel_probe_time > 4000:
                self.rel_probe = False
                self.switch_mouse_mode('curseur', 'WSL ne transmet pas les mouvements relatifs')
                self.object_renderer.notify("WSL : SOURIS LIMITEE - LANCE lancer_windows.bat", (255, 90, 90),
                                            big=True)

    def switch_mouse_mode(self, mode, reason=None):
        if mode == self.mouse_mode:
            return
        self.mouse_mode = mode
        if self.mouse_captured:
            self.set_mouse_capture(True)
        if reason:
            print(f"[souris] passage en mode {mode} : {reason}")
            if hasattr(self, 'object_renderer'):
                self.object_renderer.notify(f"SOURIS : MODE {mode.upper()}", (120, 220, 255))

    def handle_mouse_event(self, event):
        """Accumule les déplacements bruts et détecte un mode relatif défaillant."""
        if not self.mouse_captured or self.mouse_mode != 'relatif':
            return
        if event.type == pg.MOUSEMOTION:
            if event.rel != (0, 0):
                self.rel_motion_seen = True
            # déplacement brut : tant que la souris bouge vers la droite, la vue tourne à droite,
            # sans limite (la position du curseur, elle, est bloquée aux bords : on l'ignore)
            self.mouse_dx += event.rel[0]
            self.mouse_dy += event.rel[1]
        elif event.type == pg.WINDOWLEAVE and self.mouse_auto and self.in_gameplay() and pg.key.get_focused() \
                and not (self.paused or self.dead or self.victory):
            self.switch_mouse_mode('curseur' if IS_WSL else 'recentrage', 'le curseur est sorti de la fenetre')

    # =================================================================== transitions
    async def fade_to_black(self, direction='out', speed=7):
        fade_surface = pg.Surface(RES)
        fade_surface.fill('black')
        if direction == 'out':
            for alpha in range(0, 256, speed):
                fade_surface.set_alpha(alpha)
                self.screen.blit(fade_surface, (0, 0))
                pg.display.flip()
                await asyncio.sleep(0.01)
        else:
            for alpha in range(255, -1, -speed):
                self.delta_time = 16
                self.update_render_only()
                fade_surface.set_alpha(max(alpha, 0))
                self.screen.blit(fade_surface, (0, 0))
                pg.display.flip()
                await asyncio.sleep(0.01)

    def update_render_only(self):
        if self.paused and self.net.connected and not self.dead:
            # coop : le menu pause ne fige pas le monde (le coéquipier continue de jouer, les monstres aussi)
            self.delta_time = min(self.clock.get_time(), 50)
            self.raycasting.update()
            self.object_handler.update()
            self.net.update_remote_sprite()
            if self.arena is not None:
                self.arena.pre_update()
                self.arena.update()
            self.map.update(self.delta_time)
            self.pathfinding.update()
            self.object_renderer.draw()
            self.fx3d.draw(self.screen)
            self.weapon.draw()
            self.object_renderer.draw_hud_layer()
            self.net.draw_overlay(self.screen)
            return
        self.raycasting.update()
        for s in self.object_handler.sprite_list:
            s.get_sprite()
        for n in self.object_handler.npc_list:
            n.get_sprite()
        if self.arena is not None:
            self.arena.update_avatars()
        self.object_renderer.draw()
        self.weapon.draw()
        self.object_renderer.draw_hud_layer()

    async def play_video(self, video_obj):
        video_obj.set(cv2.CAP_PROP_POS_FRAMES, 0)
        while True:
            pg.event.pump()
            ret, frame = video_obj.read()
            if not ret:
                break
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frame = cv2.resize(frame, RES)
            surf = pg.surfarray.make_surface(frame.swapaxes(0, 1))
            self.screen.blit(surf, (0, 0))
            pg.display.flip()
            await asyncio.sleep(0.01)

    async def play_stairs(self, going_down, target_name):
        font = self.pause_font
        small = self.small_font
        start = pg.time.get_ticks()
        steps_played = 0
        while True:
            pg.event.pump()
            t = pg.time.get_ticks() - start
            if t > 1700:
                break
            self.screen.fill((0, 0, 0))
            # marches qui défilent
            for i in range(8):
                k = ((t / 220) + i) % 8
                y = int(HALF_HEIGHT + (k - 4) * 40 * (1 if going_down else -1))
                shade = int(90 - abs(k - 4) * 20)
                if shade > 0:
                    pg.draw.rect(self.screen, (shade, shade, shade + 5), (HALF_WIDTH - 220, y, 440, 14))
            if t // 420 > steps_played:
                steps_played += 1
                self.sound.clunk.play()
            txt = font.render("VOUS DESCENDEZ..." if going_down else "VOUS MONTEZ...", True, (220, 220, 220))
            sub = small.render(target_name, True, (255, 200, 80))
            self.screen.blit(txt, txt.get_rect(center=(HALF_WIDTH, HEIGHT * 0.2)))
            self.screen.blit(sub, sub.get_rect(center=(HALF_WIDTH, HEIGHT * 0.2 + 50)))
            pg.display.flip()
            await asyncio.sleep(0.01)

    def use_link(self, pos):
        if self.is_transiting:
            return
        link = self.map.links[pos]
        going_down = self.map.world_map.get(pos) != 41
        asyncio.create_task(self.transition(link, going_down))

    async def transition(self, link, going_down=True):
        self.is_transiting = True
        self.show_map = False
        try:
            await self.fade_to_black('out', speed=15)
            video = {'tunnel': self.tunel_video, 'sub': self.sub_video}.get(link['via'])
            if video is not None:
                await self.play_video(video)
            else:
                await self.play_stairs(going_down, LEVELS[link['to']]['name'])
            self.load_level(link['to'], link['arrive'], link['angle'])
            self.checkpoint()
            pg.mouse.get_rel()
            await self.fade_to_black('in', speed=9)
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            self.clock.tick()
            self.is_transiting = False

    # =================================================================== intro
    def load_intro_image(self, index):
        try:
            img = pg.image.load(self.intro_images[index]).convert()
            return pg.transform.smoothscale(img, RES)
        except Exception:
            surf = pg.Surface(RES)
            surf.fill((20, 20, 20))
            return surf

    def start_intro(self):
        from cinema import Intro
        self.loading_active = False
        self.intro_active = True
        self.intro = Intro(self, self.intro_images)
        self.sound.set_music('resources/scenario/scenario.mp3', 0.2)

    def next_intro_slide(self):
        if self.intro:
            self.intro.advance()

    def end_intro(self):
        if self.intro:
            self.intro.finish()
        self.intro = None
        self.intro_active = False
        pg.mixer.music.stop()
        # coop : les deux joueurs partent ensemble ; en solo, on voit d'abord le soldat arriver
        self.net.sync_then('intro1', lambda: self.start_level_intro(1, True, self.begin_helmet))

    def begin_helmet(self):
        self.sound.play_theme()
        self.sound.start_ambience()
        # le soldat enfile son casque avant de partir
        self.helmet_active = True
        self.helmet_clac = False
        self.object_renderer.start_boot()
        self.clock.tick()

    def end_helmet(self):
        self.helmet_active = False
        self.object_renderer.stop_boot_sounds()
        self.checkpoint()                       # première sauvegarde : le joueur prend la main
        self.object_renderer.boot_start = None
        self.set_mouse_capture(True)
        if IS_WSL and self.mouse_mode != 'relatif':
            self.object_renderer.notify("WSL : SOURIS LIMITEE - LANCE lancer_windows.bat", (255, 90, 90), big=True)
        self.object_renderer.title_time = pg.time.get_ticks()
        self.clock.tick()

    def draw_helmet_sequence(self):
        self.delta_time = min(self.clock.tick(self.options.fps_limit()), 50)
        r = self.object_renderer
        t = r.boot_time()
        if t is None:
            self.end_helmet()
            return
        if t > r.T_CLAC and not self.helmet_clac:
            self.helmet_clac = True
            self.sound.clunk.play()
            self.sound.door.play()
            self.raycasting.add_shake(10)
        if t > 2000:                                # visière allumée : on peut déjà regarder autour de soi
            if not self.mouse_captured:
                self.set_mouse_capture(True)
            self.player.mouse_control()
        self.raycasting.update()
        for s in self.object_handler.sprite_list + self.object_handler.npc_list:
            s.get_sprite()
        r.draw()
        if r.hud_on('weapon'):
            self.weapon.update()
            self.weapon.draw()
        r.draw_hud_layer()
        r.draw_boot()
        pg.display.flip()

    def draw_intro(self):
        if self.intro is None:
            self.end_intro()
            return
        if not self.intro.done:
            self.intro.draw()
        if self.intro is not None and self.intro.done:
            self.end_intro()

    # =================================================================== menus
    def draw_option_list(self, options, index, y0, spacing, font, color_sel='white', color='gray'):
        self.menu_rects = []
        for i, option in enumerate(options):
            sel = i == index
            text = font.render(option, True, color_sel if sel else color)
            rect = text.get_rect(center=(HALF_WIDTH, y0 + i * spacing))
            self.menu_rects.append(rect.inflate(60, 10))
            self.screen.blit(text, rect)
            if sel:
                self.screen.blit(self.skull_cursor, (rect.left - 70, rect.centery - 25))

    def menu_hover(self, event, count):
        if event.type == pg.MOUSEMOTION:
            for i, r in enumerate(self.menu_rects[:count]):
                if r.collidepoint(event.pos):
                    return i
        return None

    def menu_click(self, event):
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for i, r in enumerate(self.menu_rects):
                if r.collidepoint(event.pos):
                    return i
        return None

    def draw_difficulty_menu(self):
        self.menu_ui.draw_difficulty(self.screen, self.difficulty_options, self.difficulty_index, self.difficulty_desc)
        pg.display.flip()

    def draw_menu(self):
        if self.video is not None:
            ret, frame = self.video.read()
            if not ret:
                self.video.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.video.read()
            if ret:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frame = cv2.resize(frame, RES)
                self.last_frame = pg.surfarray.make_surface(frame.swapaxes(0, 1))
        now = pg.time.get_ticks()
        self.main_options = self.menu_entries()
        self.main_index = min(self.main_index, len(self.main_options) - 1)
        self.menu_ui.draw_main(self.screen, self.main_options, self.main_index, self.last_frame,
                               reveal=now - self.start_time > self.text_delay)
        if getattr(self, 'confirm_new', False):
            self.menu_ui.draw_confirm(self.screen, os.path.exists(self.save_path()),
                                      len(self.options['treasures']), self.confirm_index)
        pg.display.flip()

    # menu CHAPITRES : pour l'instant TOUT est accessible (phase de test)
    TEST_ALL_LEVELS = True
    LEVEL_MENU = [
        ("CHAPITRE 1  -  LA COLONIE  (depuis le debut)", 1, None),
        ("      1-1  Quartiers de la colonie", 1, 1),
        ("      1-2  Salle de controle", 1, 2),
        ("      1-3  Sous-sol technique", 1, 3),
        ("      1-4  Reacteur (niveau -2)", 1, 4),
        ("      1-5  Laboratoire biologique (niveau -1)", 1, 5),
        ("      1-6  Infirmerie (niveau +1)", 1, 6),
        ("      1-7  Observatoire (niveau +2)", 1, 7),
        ("CHAPITRE 2  -  LA FUITE  (surface)", 2, None),
        ("CHAPITRE 3  -  L'EVASION  (pilotage du vaisseau)", 3, None),
        ("CHAPITRE 4  -  THALASSA  (base sous-marine)", 4, None),
        ("      4-2  Laboratoires des profondeurs", 4, 21),
        ("      4-3  LE NID  (cauchemar)", 4, 22),
        ("CHAPITRE 5  -  LA CONTRE-ATTAQUE  (station Kepler)", 5, None),
        ("      5-2  Hades, mine de glace", 5, 31),
        ("      5-3  Le vaisseau inconnu", 5, 32),
        ("CHAPITRE 6  -  LES DUNES DE SEL  (jeep)", 6, None),
        ("CHAPITRE 7  -  LE LEVIATHAN  (espace)", 7, None),
        ("CHAPITRE 8  -  L'ASILE KRONOS", 8, None),
        ("      8-2  Etage des damnes", 8, 81),
        ("CHAPITRE 9  -  LA RUCHE", 9, None),
        ("CHAPITRE 10  -  LE DEVOREUR  (boss final)", 10, None),
        ("BONUS  -  L'ARENE DES CHAMPIONS  (20 tresors)", 11, None),
        ("      B-1  Combat direct (sans video ni cinematique)", 11, 300),
        ("      B-2  La Reine directement (vague finale)", 11, 'reine'),
        ("RETOUR", None, None),
    ]

    def entry_unlocked(self, chapter):
        if chapter == 11:                           # niveau bonus : les 20 trésors de collection
            from map import SECRET_TREASURES
            return self.TEST_ALL_LEVELS or len(self.options['treasures']) >= len(SECRET_TREASURES)
        return self.TEST_ALL_LEVELS or chapter <= self.options['chapter_max']

    def draw_chapter_menu(self):
        ui = self.menu_ui
        ui.fx.update(self.clock.get_time() or 16)
        ui.fx.draw_background(self.screen, None)
        ui.glow_text(self.screen, ui.f_big, 'CHAPITRES ET NIVEAUX', (220, 34, 30), (HALF_WIDTH, 36))
        labels = []
        for text, ch, lvl in self.LEVEL_MENU:
            if ch is not None and not self.entry_unlocked(ch):
                text += '   (VERROUILLE)'
            labels.append(text)
        self.menu_rects = []
        y0, sp = 78, min(33, (HEIGHT - 120) // max(1, len(labels)))
        ui.holo_frame(self.screen, (150, y0 - 14, 700, sp * len(labels) + 20), (220, 34, 30), alpha=150)
        for i, text in enumerate(labels):
            sel = i == self.chapter_index
            chapter_row = text.startswith(('CHAPITRE', 'BONUS')) or text == 'RETOUR'
            font = ui.f_desc if chapter_row else ui.f_desc_s
            col = (255, 255, 255) if sel else ((220, 190, 140) if chapter_row else (150, 150, 150))
            t = font.render(text, True, col)
            r = t.get_rect(midleft=(190, y0 + i * sp))
            self.menu_rects.append(r.inflate(40, 6))
            if sel:
                hl = pg.Surface((r.width + 40, sp - 4), pg.SRCALPHA)
                hl.fill((150, 20, 20, 90))
                self.screen.blit(hl, (r.left - 20, r.centery - sp // 2 + 2))
                self.screen.blit(pg.transform.smoothscale(self.skull_cursor, (sp - 2, sp - 2)), (r.left - sp - 22, r.centery - sp // 2 + 1))
            self.screen.blit(t, r)
        _, ch, lvl = self.LEVEL_MENU[self.chapter_index]
        if ch is not None:
            desc = CHAPTERS[ch][1] if lvl is None else "Acces direct au niveau (test) : equipement fourni, sans recit."
            d = ui.f_desc.render(desc, True, (255, 196, 90))
            self.screen.blit(d, d.get_rect(center=(HALF_WIDTH, HEIGHT - 22)))

    def handle_chapter_menu(self, event):
        n = len(self.LEVEL_MENU)
        h = self.menu_hover(event, n)
        if h is not None:
            self.chapter_index = h
        choice = self.menu_click(event)
        if event.type == pg.KEYDOWN:
            if event.key in (pg.K_UP, pg.K_z, pg.K_w):
                self.chapter_index = (self.chapter_index - 1) % n
            elif event.key in (pg.K_DOWN, pg.K_s):
                self.chapter_index = (self.chapter_index + 1) % n
            elif event.key in (pg.K_RETURN, pg.K_SPACE):
                choice = self.chapter_index
            elif event.key == pg.K_ESCAPE:
                choice = n - 1
        if choice is None:
            return
        self.chapter_index = choice
        _, ch, lvl = self.LEVEL_MENU[choice]
        if ch is None:
            self.chapter_menu_active = False
            self.menu_rects = []
            return
        if not self.entry_unlocked(ch):
            self.sound.player_pain.play()
            return
        self.sound.npc_shot.play()
        self.pending_chapter = ch
        self.pending_level = lvl
        self.chapter_menu_active = False
        self.menu_active = False
        self.difficulty_menu_active = True
        self.menu_rects = []
        if self.video is not None:
            self.video.release()
            self.video = None

    def toggle_fullscreen(self):
        try:
            pg.display.toggle_fullscreen()
            self.fullscreen = not self.fullscreen
        except pg.error as e:
            print(f"Plein ecran indisponible : {e}")
        self.options['fullscreen'] = self.fullscreen
        self.options.save()
        if hasattr(self, 'player'):
            self.player.reset_mouse()

    def pause_options(self):
        return ['REPRENDRE', 'CARTE TACTIQUE', 'COMMANDES', 'PARAMETRES', 'MENU PRINCIPAL', 'QUITTER LE JEU']

    def draw_pause_menu(self):
        self.update_render_only()
        if self.show_map:
            self.object_renderer.draw_minimap()
            return
        surface = pg.Surface(RES, pg.SRCALPHA)
        surface.fill((0, 0, 0, 185))
        self.screen.blit(surface, (0, 0))
        title = self.pause_font.render('PAUSE', True, (220, 30, 30))
        self.screen.blit(title, title.get_rect(center=(HALF_WIDTH, HEIGHT // 5)))
        self.draw_option_list(self.pause_options(), self.pause_index, HEIGHT // 2.6, 55, self.pause_text_font)
        from map import SECRET_TREASURES                      # collection de trésors
        got = self.options['treasures']
        t = self.small_font.render(f"TRESORS DE COLLECTION : {len(got)} / {len(SECRET_TREASURES)}", True, (230, 190, 90))
        self.screen.blit(t, t.get_rect(center=(HALF_WIDTH, HEIGHT - 40)))

    def open_controls(self):
        self.controls_active = True
        self.menu_ui.controls_t = 0

    def apply_pause_choice(self, index, direction=1):
        name = self.pause_options()[index]
        if name == 'COMMANDES':
            self.open_controls()
            return
        index = {'REPRENDRE': 0, 'CARTE TACTIQUE': 1, 'PARAMETRES': 2, 'MENU PRINCIPAL': 3, 'QUITTER LE JEU': 4}[name]
        if index == 0:
            self.resume()
        elif index == 1:
            self.show_map = True
        elif index == 2:
            self.options_menu.open(from_pause=True)
        elif index == 3:
            if self.arena is not None:
                self.arena.leave()
            self.paused = False
            self.menu_active = True
            self.main_index = 0
            self.start_time = pg.time.get_ticks()
            self.set_mouse_capture(False)
            self.sound.stop_ambience()
            pg.mixer.music.stop()
            self.sound.play_menu_music()
            self.video = open_video('resources/sprites/doom.mp4')
        elif index == 4:
            self.options.save()
            pg.quit()
            sys.exit()

    def pause(self):
        self.paused = True
        self.weapon.stop_hum()
        self.pause_index = 0
        self.show_map = False
        pg.mixer.music.pause()
        self.set_mouse_capture(False)

    def resume(self):
        self.paused = False
        pg.mixer.music.unpause()
        self.set_mouse_capture(True)
        self.clock.tick()

    def in_gameplay(self):
        return not (self.menu_active or self.difficulty_menu_active or self.loading_active or self.intro_active
                    or self.helmet_active or self.story or self.ship or self.chapter_menu_active
                    or getattr(self, 'cutscene', None) is not None)

    # =================================================================== écrans de fin
    def draw_death_screen(self):
        self.update_render_only()
        t = pg.time.get_ticks() - self.dead_time
        red = pg.Surface(RES, pg.SRCALPHA)
        red.fill((120, 0, 0, min(160, t // 6)))
        self.screen.blit(red, (0, 0))
        img = self.object_renderer.game_over_image
        img.set_alpha(min(255, t // 5))
        self.screen.blit(img, (0, 0))
        if t > 1500 and (t // 450) % 2 == 0:
            msg = self.pause_text_font.render("ENTREE / CLIC : reprendre au dernier point de passage", True, 'white')
            self.screen.blit(msg, msg.get_rect(center=(HALF_WIDTH, HEIGHT - 60)))

    def draw_victory_screen(self):
        self.object_renderer.win()
        ui = self.menu_ui                                # braises, vignette et grain sur l'écran final
        ui.fx.update(self.clock.get_time() or 16)
        for x, y, _, _, ph, sz, col in ui.fx.embers:
            pg.draw.circle(self.screen, col, (int(x), int(y)), sz)
        from cinema import FilmFX
        FilmFX.get().apply(self.screen, grain=True, vignette=True)
        t = pg.time.get_ticks() - self.victory_time
        if t > 1200:
            box = pg.Surface((520, 150), pg.SRCALPHA)
            box.fill((0, 0, 0, 170))
            r = box.get_rect(center=(HALF_WIDTH, HEIGHT - 120))
            self.screen.blit(box, r)
            kills = sum(oh.kills for oh in self.level_states.values())
            m, s = divmod(self.total_time, 60)
            lines = [f"TEMPS : {m:02d}:{s:02d}", f"ENNEMIS ELIMINES : {kills}", f"DIFFICULTE : {self.difficulty}"]
            for i, line in enumerate(lines):
                txt = self.pause_text_font.render(line, True, (255, 220, 120))
                self.screen.blit(txt, txt.get_rect(center=(HALF_WIDTH, r.top + 30 + i * 40)))
        if t > 2500 and (t // 450) % 2 == 0:
            msg = self.small_font.render("ENTREE : retour au menu", True, 'white')
            self.screen.blit(msg, msg.get_rect(center=(HALF_WIDTH, HEIGHT - 20)))

    def back_to_menu(self):
        self.scope.reset()
        self.story = None
        if self.cutscene is not None:
            self.cutscene.finish()
            self.cutscene = None
        if self.bonus is not None:
            from bonus import ArenaSounds
            ArenaSounds.get(self).stop()
        self.net.waiting = None
        if self.ship:
            self.ship.stop()
            self.ship = None
        self.chapter_menu_active = False
        self.victory = False
        self.main_index = 0
        self.menu_active = True
        self.start_time = pg.time.get_ticks()
        self.set_mouse_capture(False)
        self.sound.stop_ambience()
        pg.mixer.music.stop()
        self.sound.play_menu_music()
        self.video = open_video('resources/sprites/doom.mp4')

    # =================================================================== événements
    def check_events(self):
        self.global_trigger = False
        for event in pg.event.get():
            if event.type == pg.QUIT:
                pg.quit()
                sys.exit()
            if event.type == self.global_event:
                self.global_trigger = True
            self.handle_mouse_event(event)

            # perte de focus => pause automatique
            if event.type == pg.WINDOWFOCUSLOST and self.in_gameplay() and not (
                    self.paused or self.dead or self.victory or self.is_transiting):
                self.pause()
                continue

            if event.type == pg.KEYDOWN and event.key == pg.K_F11:
                self.toggle_fullscreen()
                continue

            # --- cinématique d'ouverture
            if self.prologue is not None:
                if (event.type == pg.KEYDOWN and event.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_SPACE)) or \
                        (event.type == pg.MOUSEBUTTONDOWN and event.button == 1):
                    self.prologue.skip()
                continue

            # --- cinématique de l'arène (moteur du jeu)
            if self.cutscene is not None:
                if (event.type == pg.KEYDOWN and event.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_SPACE)) or \
                        (event.type == pg.MOUSEBUTTONDOWN and event.button == 1):
                    self.cutscene.skip()
                continue

            # --- confirmation : nouvelle partie = sauvegarde et trésors effacés
            if getattr(self, 'confirm_new', False):
                choice = None
                h = self.menu_hover(event, 2)
                if h is not None:
                    self.confirm_index = h
                c = self.menu_click(event)
                if c is not None:
                    choice = c
                if event.type == pg.KEYDOWN:
                    if event.key in (pg.K_LEFT, pg.K_RIGHT, pg.K_q, pg.K_d, pg.K_a, pg.K_UP, pg.K_DOWN):
                        self.confirm_index = 1 - self.confirm_index
                    elif event.key in (pg.K_RETURN, pg.K_SPACE):
                        choice = self.confirm_index
                    elif event.key == pg.K_ESCAPE:
                        choice = 1
                if choice is not None:
                    self.confirm_new = False
                    self.menu_rects = []
                    if choice == 0:
                        self.wipe_progress()
                        self.sound.npc_shot.play()
                        self.pending_chapter = 1
                        self.pending_level = None
                        self.menu_active = False
                        self.difficulty_menu_active = True
                        if self.video is not None:
                            self.video.release()
                            self.video = None
                    else:
                        self.sound.clunk.play()
                continue

            # --- écran MULTIJOUEUR
            if self.mp_lobby:
                self.lobby.event(event)
                continue

            # --- galerie des TRESORS
            if self.treasures_active:
                if self.menu_ui.treasures_event(event):
                    self.treasures_active = False
                    self.sound.clunk.play()
                continue

            # --- page des COMMANDES (depuis le menu principal ou la pause)
            if self.controls_active:
                if (event.type == pg.KEYDOWN and event.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_SPACE, pg.K_BACKSPACE)) \
                        or (event.type == pg.MOUSEBUTTONDOWN and event.button in (1, 3)):
                    self.controls_active = False
                    self.sound.clunk.play()
                continue

            # --- écran PARAMETRES (par-dessus le menu principal ou la pause)
            if self.options_menu.active:
                self.options_menu.handle_event(event)
                continue

            if self.is_transiting or self.net.waiting is not None:
                continue

            # --- récit entre les chapitres / pilotage du vaisseau
            if self.story:
                self.story.handle_event(event)
                continue
            if self.ship:
                self.ship.handle_event(event)
                continue
            # --- menu CHAPITRES
            if self.chapter_menu_active:
                self.handle_chapter_menu(event)
                continue

            if self.arena is not None and not self.paused and self.arena.handle_event(event):
                continue
            if not self.paused and self.wheel.handle_event(event):
                continue
            if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE and self.helmet_active:
                self.end_helmet()
                continue
            if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                if self.menu_active or self.difficulty_menu_active or self.intro_active or self.loading_active:
                    if self.difficulty_menu_active:
                        self.difficulty_menu_active = False
                        self.menu_active = True
                        if self.pending_chapter > 1:
                            self.chapter_menu_active = True
                        continue
                    pg.quit()
                    sys.exit()
                elif self.victory:
                    self.back_to_menu()
                elif self.dead:
                    pass
                elif self.dialogue_active:
                    self.dialogue_active = False
                elif self.paused and self.show_map:
                    self.show_map = False
                elif self.paused:
                    self.resume()
                else:
                    self.pause()
                continue

            # --- écrans de fin
            if self.victory:
                if pg.time.get_ticks() - self.victory_time > 2500 and (
                        (event.type == pg.KEYDOWN and event.key == pg.K_RETURN) or
                        (event.type == pg.MOUSEBUTTONDOWN and event.button == 1)):
                    self.back_to_menu()
                continue
            if self.dead:
                if pg.time.get_ticks() - self.dead_time > 1500 and (
                        (event.type == pg.KEYDOWN and event.key in (pg.K_RETURN, pg.K_SPACE)) or
                        (event.type == pg.MOUSEBUTTONDOWN and event.button == 1)):
                    self.respawn()
                continue

            # --- pause
            if self.paused:
                if self.show_map:
                    if (event.type == pg.KEYDOWN and event.key in (pg.K_RETURN, pg.K_TAB, pg.K_m)) or \
                            event.type == pg.MOUSEBUTTONDOWN:
                        self.show_map = False
                    continue
                n = len(self.pause_options())
                h = self.menu_hover(event, n)
                if h is not None:
                    self.pause_index = h
                c = self.menu_click(event)
                if c is not None:
                    self.pause_index = c
                    self.sound.clunk.play()
                    self.apply_pause_choice(c, 1)
                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_UP:
                        self.pause_index = (self.pause_index - 1) % n
                    elif event.key == pg.K_DOWN:
                        self.pause_index = (self.pause_index + 1) % n
                    elif event.key == pg.K_RETURN:
                        self.sound.clunk.play()
                        self.apply_pause_choice(self.pause_index, 1)
                continue

            # --- séquence du casque
            if self.helmet_active:
                if (event.type == pg.KEYDOWN and event.key in (pg.K_RETURN, pg.K_SPACE, pg.K_ESCAPE)) or \
                        (event.type == pg.MOUSEBUTTONDOWN and event.button == 1):
                    self.end_helmet()
                continue

            # --- intro
            if self.intro_active:
                if event.type == pg.KEYDOWN and event.key == pg.K_RETURN:
                    self.end_intro()
                elif (event.type == pg.KEYDOWN and event.key == pg.K_SPACE) or \
                        (event.type == pg.MOUSEBUTTONDOWN and event.button == 1):
                    self.next_intro_slide()
                continue

            # --- écran de chargement (consignes)
            if self.loading_active:
                ready = pg.time.get_ticks() - self.loading_start_time > 1200
                if ready and ((event.type == pg.KEYDOWN and event.key in (pg.K_RETURN, pg.K_SPACE)) or
                              (event.type == pg.MOUSEBUTTONDOWN and event.button == 1)):
                    if self.options['skip_intro']:
                        self.loading_active = False
                        self.end_intro()
                    else:
                        self.start_intro()
                continue

            # --- dialogue
            if self.dialogue_active:
                r = self.object_renderer
                max_scroll = max(0, len(r.dialogue_lines) - 6)
                if event.type == pg.MOUSEWHEEL:
                    r.dialogue_scroll = max(0, min(max_scroll, r.dialogue_scroll - event.y))
                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_UP:
                        r.dialogue_scroll = max(0, r.dialogue_scroll - 1)
                    elif event.key == pg.K_DOWN:
                        r.dialogue_scroll = min(max_scroll, r.dialogue_scroll + 1)
                if (event.type == pg.KEYDOWN and event.key in (pg.K_e, pg.K_RETURN, pg.K_f)) or \
                        (event.type == pg.MOUSEBUTTONDOWN and event.button in (1, 3)):
                    if r.dialogue_finished:
                        self.dialogue_active = False
                    else:
                        r.dialogue_char_index = sum(len(line) for line in r.dialogue_lines)
                continue

            # --- menus
            if self.menu_active:
                if pg.time.get_ticks() - self.start_time <= self.text_delay:
                    # avant l'apparition du menu : une touche / un clic le fait apparaître
                    if event.type in (pg.KEYDOWN, pg.MOUSEBUTTONDOWN):
                        self.start_time -= self.text_delay
                    continue
                n = len(self.main_options)
                h = self.menu_hover(event, n)
                if h is not None:
                    self.main_index = h
                choice = self.menu_click(event)
                if event.type == pg.KEYDOWN:
                    if event.key in (pg.K_UP, pg.K_z, pg.K_w, pg.K_LEFT, pg.K_q, pg.K_a):
                        self.main_index = (self.main_index - 1) % n
                    elif event.key in (pg.K_DOWN, pg.K_s, pg.K_RIGHT, pg.K_d):
                        self.main_index = (self.main_index + 1) % n
                    elif event.key in (pg.K_RETURN, pg.K_SPACE):
                        choice = self.main_index
                if choice is not None:
                    self.main_index = choice
                    self.sound.npc_shot.play()
                    entry = self.main_options[choice]
                    if entry == 'CONTINUER':
                        if not self.continue_game():
                            self.main_options = self.menu_entries()
                    elif entry in ('JOUER', 'NOUVELLE PARTIE') and (
                            os.path.exists(self.save_path()) or self.options['treasures']):
                        self.confirm_new = True             # on demande avant de tout effacer
                        self.confirm_index = 1
                    elif entry in ('JOUER', 'NOUVELLE PARTIE'):
                        self.pending_chapter = 1
                        self.pending_level = None
                        self.menu_active = False
                        self.difficulty_menu_active = True
                        self.menu_rects = []
                        if self.video is not None:
                            self.video.release()
                            self.video = None
                    elif entry == 'CHAPITRES':
                        self.chapter_menu_active = True
                        self.chapter_index = 0
                        self.menu_rects = []
                    elif entry == 'COMMANDES':
                        self.open_controls()
                    elif entry == 'MULTIJOUEUR':
                        self.lobby.open()
                    elif entry == 'TRESORS':
                        self.treasures_active = True
                        self.menu_ui.treasure_t = 0
                    elif entry == 'PARAMETRES':
                        self.options_menu.open(from_pause=False)
                    else:
                        self.options.save()
                        pg.quit()
                        sys.exit()
                continue

            if self.difficulty_menu_active:
                h = self.menu_hover(event, 3)
                if h is not None:
                    self.difficulty_index = h
                choice = self.menu_click(event)
                if event.type == pg.KEYDOWN:
                    if event.key in (pg.K_UP, pg.K_LEFT, pg.K_q, pg.K_a):
                        self.difficulty_index = (self.difficulty_index - 1) % 3
                    elif event.key in (pg.K_DOWN, pg.K_RIGHT, pg.K_d):
                        self.difficulty_index = (self.difficulty_index + 1) % 3
                    elif event.key in (pg.K_RETURN, pg.K_SPACE):
                        choice = self.difficulty_index
                    elif event.key == pg.K_ESCAPE:              # retour au menu principal
                        self.difficulty_menu_active = False
                        self.menu_active = True
                        self.start_time = pg.time.get_ticks() - self.text_delay
                        if self.video is None:
                            self.video = open_video('resources/sprites/doom.mp4')
                        continue
                if choice is not None:
                    self.sound.npc_shot.play()
                    self.difficulty_index = choice
                    self.difficulty_menu_active = False
                    ch = self.pending_chapter
                    lvl = self.pending_level
                    self.new_game(self.difficulty_options[choice], chapter=ch)
                    self.net.on_start_chapter(ch, lvl, self.difficulty_options[choice])
                    if lvl is not None:                 # accès direct à un niveau (test)
                        self.sound.stop_ambience()
                        pg.mixer.music.stop()
                        if lvl == 'reine':              # test : arène bonus, directement la Reine
                            lvl = 300
                            self.bonus_wave = 4
                        self.start_chapter(ch, level=lvl)
                    elif ch == 1:
                        self.loading_active = True
                        self.loading_start_time = pg.time.get_ticks()
                        self.menu_ui.controls_t = 0
                    else:
                        self.sound.stop_ambience()
                        pg.mixer.music.stop()
                        self.start_story(CHAPTER_INTRO[ch], lambda ch=ch: self.start_chapter(ch))
                continue

            # --- en jeu
            if event.type == pg.KEYDOWN:
                if event.key in (pg.K_TAB, pg.K_m):
                    self.holo.toggle()                  # montre tactique : carte holographique (sans pause)
                elif event.key == pg.K_r:
                    self.weapon.change_weapon()
                elif event.key in (pg.K_1, pg.K_KP1, pg.K_AMPERSAND):
                    self.weapon.switch_to('pistolet')
                elif event.key in (pg.K_2, pg.K_KP2, 233):  # 233 = 'é' (touche 2 en AZERTY)
                    self.weapon.switch_to('shotgun')
                elif event.key in (pg.K_3, pg.K_KP3, pg.K_QUOTEDBL):  # '"' = touche 3 en AZERTY
                    self.weapon.switch_to('plasma')
                elif event.key in (pg.K_4, pg.K_KP4, pg.K_QUOTE):     # "'" = touche 4 en AZERTY
                    self.weapon.switch_to('mitrailleur' if 'mitrailleur' in self.weapon.unlocked_weapons
                                          and self.arena is not None else 'extincteur')
                elif event.key in (pg.K_5, pg.K_KP5, pg.K_LEFTPAREN):  # '(' = touche 5 en AZERTY
                    self.weapon.switch_to('mitrailleur')
                elif event.key in (pg.K_6, pg.K_KP6, pg.K_MINUS):      # '-' = touche 6 en AZERTY
                    self.weapon.switch_to('sniper')
            if event.type == pg.MOUSEWHEEL:
                if not self.scope.cycle_zoom(1 if event.y > 0 else -1):   # dans la lunette : zoom
                    self.weapon.change_weapon(1 if event.y < 0 else -1)
            if event.type == pg.MOUSEBUTTONDOWN and not self.mouse_captured:
                self.set_mouse_capture(True)
                continue
            self.player.single_fire_event(event)

    # =================================================================== boucle
    def auto_quality(self):
        """Si le jeu rame (< 40 images/s pendant 3 s), on coupe les sols texturés : la visée reste fluide."""
        if not self.high_quality or not self.quality_auto:
            return
        fps = self.clock.get_fps()
        now = pg.time.get_ticks()
        if 0 < fps < 40:
            if self._slow_since is None:
                self._slow_since = now
            elif now - self._slow_since > 3000:
                self.high_quality = False
                self.object_renderer.notify("QUALITE REDUITE AUTOMATIQUEMENT (FLUIDITE)", (120, 220, 255))
        else:
            self._slow_since = None

    def update(self):
        self.delta_time = min(self.clock.tick(self.options.fps_limit()), 50)  # pas de "saut" après un ralentissement
        self.auto_quality()
        self.check_relative_probe()
        if self.loading_active or self.is_transiting:
            return
        self.object_renderer.action_progress = None
        if getattr(self, 'elevator', None):                  # dans la cabine : on regarde, on ne marche pas
            self.player.mouse_control()
            self.update_elevator(self.delta_time)
        elif self.passenger and not self.dead and not self.victory:     # passager de la jeep (coop)
            self.update_passenger()
        elif self.driving and not self.dead and not self.victory:       # au volant de la jeep
            self.driving.drive(self.delta_time)
            self.player.check_interaction()
        elif not self.dead and not self.victory:
            self.player.update()
            if self.arena is None:
                self.check_stairs()
        self.scope.update(self.delta_time)
        if self.arena is not None:
            self.arena.pre_update()
        self.update_gate_fx()
        self.update_portal_hum()
        self.raycasting.update()
        self.pathfinding.update()
        self.object_handler.update()
        self.net.update_remote_sprite()
        if self.arena is not None:
            self.arena.update()
        if self.arena is None:
            import ragdoll
            ragdoll.update_all(self)                # pantins 3D des soldats tués (comme dans l'arène)
        if self.bonus is not None and self.cutscene is None:
            if self.bonus.phase == 'wait':
                self.bonus.begin(skipped_intro=True)
            self.bonus.update()
        self.weapon.update()
        self.map.update(self.delta_time)
        self.airlocks.update(self.delta_time)
        self.sound.update()
        self.holo.update(self.delta_time)
        if not self.dead and not self.victory and not self.story:
            self.hazards.update(self.delta_time)
            if self.arena is None:
                self.missions.check()

    def frame(self):
        """Une image du jeu (événements, logique, rendu)."""
        self.check_events()
        self.apply_cursor()
        self.net.poll()
        if self.net.waiting is not None:            # coop : on attend que le coéquipier ait fini de lire
            self.net.draw_wait(self.screen)
            pg.display.flip()
            self.clock.tick(60)
            self.delta_time = 0
            return
        if self.mp_lobby:
            self.lobby.draw(self.screen)
            pg.display.flip()
            self.clock.tick(60)
            self.delta_time = 0
            return
        if self.prologue is not None:
            self.prologue.draw()
            pg.display.flip()
            self.clock.tick(60)
            if self.prologue.done:
                self.prologue = None
                self.sound.play_menu_music()
                self.start_time = pg.time.get_ticks() - self.text_delay + 600
            return
        if self.treasures_active:
            self.menu_ui.draw_treasures(self.screen)
            pg.display.flip()
            self.clock.tick(60)
            self.delta_time = 0
            return
        if self.controls_active:
            if self.paused:
                self.update_render_only()
            self.menu_ui.draw_controls(self.screen, footer="ENTREE / ECHAP : RETOUR")
            pg.display.flip()
            self.clock.tick(60)
            self.delta_time = 0
        elif self.options_menu.active:
            self.options_menu.draw()
            pg.display.flip()
            self.clock.tick(60)
            self.delta_time = 0
        elif self.cutscene is not None:
            self.cutscene.update_draw()
            if self.cutscene.done:
                self.cutscene = None
            pg.display.flip()
        elif self.story:
            self.story.draw()
            if self.story is not None and getattr(self.story, 'video', None) is None:
                from cinema import FilmFX
                FilmFX.get().apply(self.screen, grain=True, vignette=True)
            pg.display.flip()
            self.clock.tick(60)
        elif self.ship:
            self.delta_time = min(self.clock.tick(self.options.fps_limit()), 50)
            self.ship.update(self.delta_time)
            if self.ship:
                self.ship.draw()
                self.draw_fps()
            pg.display.flip()
        elif self.chapter_menu_active:
            self.draw_chapter_menu()
            pg.display.flip()
            self.clock.tick(60)
        elif self.menu_active:
            self.draw_menu()
            self.clock.tick(30)
        elif self.difficulty_menu_active:
            self.draw_difficulty_menu()
            self.clock.tick(60)
        elif self.loading_active:
            self.object_renderer.draw_loading_screen(pg.time.get_ticks() - self.loading_start_time > 1200)
            pg.display.flip()
            if not getattr(self, 'prewarmed', False):
                self.prewarm_levels()           # pendant que le joueur lit les consignes
            self.clock.tick(30)
        elif self.intro_active:
            self.draw_intro()
            pg.display.flip()
            self.clock.tick(60)
        elif self.helmet_active:
            self.draw_helmet_sequence()
        elif self.is_transiting:
            pass
        elif self.paused:
            self.draw_pause_menu()
            pg.display.flip()
            self.clock.tick(60)
            self.delta_time = 0
        elif self.dialogue_active:
            self.delta_time = min(self.clock.tick(self.options.fps_limit()), 50)
            self.object_renderer.draw()
            self.weapon.draw()
            self.object_renderer.draw_dialogue()
            pg.display.flip()
        elif self.victory:
            self.delta_time = min(self.clock.tick(self.options.fps_limit()), 50)
            self.draw_victory_screen()
            pg.display.flip()
        elif self.dead:
            self.update()
            self.draw_death_screen()
            pg.display.flip()
        else:
            self.update()
            self.object_renderer.draw()
            self.fx3d.draw(self.screen)
            self.apply_ads_zoom()
            if self.driving or self.passenger:           # au volant / passager : pas d'arme en main
                self.weapon.update_weld_sound(False)
                if self.driving and self.driving.inside:
                    self.driving.draw_cockpit(self.screen)
            elif not self.holo.visible and not (self.arena and not self.arena.my_alive):   # (la main tient la montre)
                self.weapon.draw()
            else:
                self.weapon.update_weld_sound(False)
            self.scope.draw(self.screen)
            self.object_renderer.draw_hud_layer()
            if self.arena is None:
                self.missions.draw(self.screen)
            self.net.draw_overlay(self.screen)
            if self.arena is not None:
                self.arena.draw(self.screen)
            if self.bonus is not None:
                self.bonus.draw(self.screen)
            self.wheel.draw(self.screen)
            self.hazards.draw(self.screen)
            self.airlocks.draw(self.screen)
            self.draw_elevator_hud()
            if self.driving:
                self.driving.draw_hud(self.screen, self.small_font)
            self.draw_boss_bar()
            self.draw_portal_fx()
            self.holo.draw(self.screen)
            if self.show_map:
                self.object_renderer.draw_minimap()
            self.draw_fps()
            pg.display.flip()
            pg.display.set_caption(f'STARDOOM  -  {self.clock.get_fps():.0f} FPS')

    ADS_ZOOM = {'pistolet': 0.22, 'shotgun': 0.16, 'plasma': 0.5}

    def apply_ads_zoom(self):
        """Visée : l'image se rapproche (grossissement de la zone centrale)."""
        a = getattr(self.player, 'ads', 0.0)
        if a < 0.02:
            return
        z = 1 + a * self.ADS_ZOOM.get(self.weapon.current_weapon, 0.2)
        w, h = int(WIDTH / z), int(HEIGHT / z)
        sub = self.screen.subsurface(((WIDTH - w) // 2, (HEIGHT - h) // 2, w, h)).copy()
        self.screen.blit(pg.transform.smoothscale(sub, RES), (0, 0))

    def draw_fps(self):
        if self.options['show_fps']:
            fps = self.clock.get_fps()
            col = (120, 255, 120) if fps >= 50 else (255, 220, 80) if fps >= 30 else (255, 80, 80)
            t = self.fps_font.render(f"{fps:.0f} FPS", True, col)
            bg = pg.Surface(t.get_rect().inflate(10, 4).size, pg.SRCALPHA)
            bg.fill((0, 0, 0, 140))
            self.screen.blit(bg, (6, 6))
            self.screen.blit(t, (11, 8))

    async def run(self):
        while True:
            self.frame()
            # pendant une transition, la coroutine de transition dessine : on lui laisse le CPU
            await asyncio.sleep(0.005 if self.is_transiting else 0)


def relaunch_on_windows():
    """Sous WSL, la souris ne peut pas tourner sans limite (la flèche Windows se bloque au bord de
    l'écran). Si Python pour Windows est installé, on relance le jeu côté Windows, où la souris
    est capturée normalement. Désactivable avec : STARDOOM_WSL=1 python main.py"""
    import shutil
    import subprocess
    if not IS_WSL or os.environ.get('STARDOOM_WSL') or getattr(sys, 'frozen', False):
        return False
    launcher = shutil.which('py.exe') or shutil.which('python.exe')
    if not launcher:
        return False
    try:
        script = subprocess.run(['wslpath', '-w', os.path.abspath(__file__)], capture_output=True,
                                text=True, check=True).stdout.strip()
        args = [launcher] + (['-3'] if launcher.endswith('py.exe') else [])
        # vérifie que les modules du jeu sont présents côté Windows
        check = subprocess.run(args + ['-c', 'import pygame, numpy'], capture_output=True, cwd='/mnt/c',
                               timeout=60)
        if check.returncode != 0:
            print("Python Windows sans pygame/numpy : lancement sous WSL (souris limitee).")
            print("Pour une souris parfaite : double-clique sur lancer_windows.bat")
            return False
        print("Lancement de STARDOOM sous Windows (souris sans limite)...")
        result = subprocess.run(args + [script] + sys.argv[1:], cwd='/mnt/c')
        sys.exit(result.returncode)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Relance sous Windows impossible ({e}) : lancement sous WSL.")
        return False


if __name__ == '__main__':
    relaunch_on_windows()
    game = Game()
    asyncio.run(game.run())
