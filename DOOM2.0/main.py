import pygame as pg
import sys
import cv2 
import math
import os
import asyncio

# --- GESTION DES CHEMINS POUR PYINSTALLER ---
if getattr(sys, 'frozen', False):
    # Si compilé, on se place dans le dossier contenant les ressources (_internal)
    os.chdir(sys._MEIPASS)
else:
    # Sinon, on se place dans le dossier du script
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
# --------------------------------------------

from settings import *
from map import *
from player import *
from raycasting import *
from object_renderer import *
from sprite_object import *
from object_handler import *
from weapon import *
from sound import *
from pathfinding import *

class Game:
    def __init__(self):
        os.environ['SDL_VIDEO_CENTERED'] = '1'
        # Augmentation drastique du buffer (de 1024 à 4096) pour éliminer les saccades audio
        pg.mixer.pre_init(44100, -16, 2, 4096)
        pg.init()
        pg.mixer.set_num_channels(64)
        
        pg.mouse.set_visible(True)
        
        # Ajout de pg.SCALED et pg.HWSURFACE pour déléguer le rafraîchissement au GPU
        self.screen = pg.display.set_mode(RES, pg.DOUBLEBUF | pg.HWSURFACE | pg.SCALED)
        self.clock = pg.time.Clock()
        self.delta_time = 1
        self.global_trigger = False
        self.global_event = pg.USEREVENT + 0
        pg.time.set_timer(self.global_event, 40)
        
        self.intro_active = False
        self.menu_active = True
        self.difficulty_menu_active = False
        self.loading_active = False 
        self.is_transiting = False 
        self.paused = False
        self.dialogue_active = False
        self.show_map = False
        
        self.current_level = 1  
        
        self.start_time = pg.time.get_ticks() 
        self.text_delay = 8000 
        self.loading_start_time = 0 
        self.difficulty_options = ['FACILE', 'MEDIUM', 'DIFFICILE']
        self.difficulty_index = 0
        self.font_menu = pg.font.SysFont('Arial', 55, bold=True)
        self.pause_font = pg.font.SysFont('Arial', 55, bold=True)
        self.pause_text_font = pg.font.SysFont('Arial', 30, bold=True)
        self.pause_options = ['REPRENDRE', 'CARTE TACTIQUE', 'MENU PRINCIPAL', 'QUITTER LE JEU']
        self.pause_index = 0
        
        # --- INTRO SCENARIO ---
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
        self.intro_font = pg.font.SysFont('Arial', 30, bold=True)
        self.current_intro_img = None

        # Vidéos
        self.video = cv2.VideoCapture('resources/sprites/doom.mp4')
        self.tunel_video = cv2.VideoCapture('resources/textures/tunel.mp4')
        self.sub_video = cv2.VideoCapture('resources/textures/sub.mp4')
        
        self.last_frame = None 
        logo_img = pg.image.load('resources/sprites/l.png').convert_alpha()
        self.logo_size = 140
        self.logo_overlay = pg.transform.smoothscale(logo_img, (self.logo_size, self.logo_size))
        self.logo_pos = (WIDTH - self.logo_size + 10, HEIGHT - self.logo_size - 5)
        
        tm_img = pg.image.load('resources/sprites/tm.png').convert_alpha()
        self.skull_cursor = pg.transform.scale(tm_img, (60, 60))

        # --- INITIALISATION DU SON UNIQUE ---
        self.sound = Sound(self)
        
        self.new_game()
        
        self.sound.play_menu_music()

    def new_game(self, difficulty='MEDIUM', pos=None):
        # Sauvegarde de l'état du joueur s'il existe (pour les transitions)
        previous_player = getattr(self, 'player', None)
        previous_weapon = getattr(self, 'weapon', None)

        # Si on démarre depuis le menu, 'pos' est vide, on force le reset du niveau
        is_transition = previous_player and previous_player.health > 0 and pos is not None
        
        if not is_transition:
            self.level_states = {} # Réinitialise les monstres au Game Over / Lancement

        # On ne recrée PAS self.sound ici, on utilise celui de l'init
        # La Map et le Pathfinding sont toujours recréés à neuf (les portes se referment)
        self.map = Map(self)
        self.pathfinding = PathFinding(self)
        self.player = Player(self)
        
        if pos:
            self.player.x, self.player.y = pos
            
        if is_transition:
            self.player.health = previous_player.health
            self.player.ammo = previous_player.ammo
            self.player.has_key = previous_player.has_key

        # Restauration UNIQUEMENT des ennemis/objets si on a déjà visité le niveau
        if is_transition and self.current_level in self.level_states:
            self.object_handler = self.level_states[self.current_level]
        else:
            self.object_handler = ObjectHandler(self, difficulty)
            self.object_handler.setup()
            self.level_states[self.current_level] = self.object_handler

        if not is_transition:
            self.player.health = self.object_handler.base_hp

        self.object_renderer = ObjectRenderer(self)
        self.raycasting = RayCasting(self)
        self.weapon = Weapon(self)

        if is_transition and previous_weapon:
            self.weapon.unlocked_weapons = previous_weapon.unlocked_weapons.copy()
            self.weapon.current_weapon = previous_weapon.current_weapon
            self.weapon.load_weapon(self.weapon.current_weapon)

    async def fade_to_black(self, direction='out', speed=7):
        fade_surface = pg.Surface(RES)
        fade_surface.fill('black')
        
        if direction == 'out':
            for alpha in range(0, 255, speed):
                fade_surface.set_alpha(alpha)
                self.screen.blit(fade_surface, (0, 0))
                pg.display.flip()
                await asyncio.sleep(0.01)
        else:
            for alpha in range(255, -1, -speed):
                fade_surface.set_alpha(max(alpha, 0))
                self.update_render_only()
                self.screen.blit(fade_surface, (0, 0))
                pg.display.flip()
                await asyncio.sleep(0.01)

    def update_render_only(self):
        self.object_renderer.draw()
        self.weapon.draw()
        self.object_renderer.draw_crosshair()

    async def play_video_transition(self, video_obj, next_level, spawn_pos):
        self.is_transiting = True
        await self.fade_to_black('out', speed=15)
        
        self.current_level = next_level
        video_obj.set(cv2.CAP_PROP_POS_FRAMES, 0)
        
        while True:
            ret, frame = video_obj.read()
            if not ret: break
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frame = cv2.resize(frame, RES)
            surf = pg.surfarray.make_surface(frame.swapaxes(0, 1))
            self.screen.blit(surf, (0, 0))
            pg.display.flip()
            await asyncio.sleep(0.01)
        
        self.new_game(self.object_handler.difficulty, pos=spawn_pos)
        await self.fade_to_black('in', speed=5)
        self.is_transiting = False

    def load_intro_image(self, index):
        try:
            img = pg.image.load(self.intro_images[index]).convert()
            return pg.transform.scale(img, RES)
        except Exception as e:
            print(f"Image introuvable : {self.intro_images[index]}")
            surf = pg.Surface(RES)
            surf.fill((20, 20, 20))
            return surf

    def end_intro(self):
        self.intro_active = False
        pg.mixer.music.stop()
        self.sound.play_theme()
        pg.mouse.set_visible(False)
        pg.event.set_grab(True)

    def draw_intro(self):
        if self.current_intro_img is None:
            self.current_intro_img = self.load_intro_image(self.intro_index)

        time_now = pg.time.get_ticks()
        dt = time_now - self.intro_last_time
        self.intro_last_time = time_now
        
        fade_speed = 0.1 # Règle la lenteur du fondu (0.1 = environ 2.5 secondes par fondu)

        if self.intro_state == 'fade_in':
            self.intro_alpha += fade_speed * dt
            if self.intro_alpha >= 255:
                self.intro_alpha = 255
                self.intro_state = 'hold'
                self.intro_hold_time = time_now
        elif self.intro_state == 'hold':
            if time_now - self.intro_hold_time > 5000: # Laisse l'image et le texte 5 secondes
                self.intro_state = 'fade_out'
        elif self.intro_state == 'fade_out':
            self.intro_alpha -= fade_speed * dt
            if self.intro_alpha <= 0:
                self.intro_alpha = 0
                self.intro_index += 1
                if self.intro_index >= len(self.intro_images):
                    self.end_intro()
                    return
                else:
                    self.current_intro_img = self.load_intro_image(self.intro_index)
                    self.intro_state = 'fade_in'

        self.screen.fill('black')
        self.current_intro_img.set_alpha(int(self.intro_alpha))
        self.screen.blit(self.current_intro_img, (0, 0))

        if self.intro_alpha > 0:
            lines = self.intro_texts[self.intro_index].split('\n')
            for i, line in enumerate(lines):
                text_surf = self.intro_font.render(line, True, 'white')
                text_surf.set_alpha(int(self.intro_alpha))
                rect = text_surf.get_rect(center=(WIDTH // 2, HEIGHT - 100 + i * 40))
                
                # Fond légèrement noir pour que le texte se détache bien de l'image
                bg_rect = rect.inflate(20, 10)
                bg_surf = pg.Surface((bg_rect.width, bg_rect.height))
                bg_surf.set_alpha(int(self.intro_alpha * 0.5))
                bg_surf.fill((0, 0, 0))
                self.screen.blit(bg_surf, bg_rect)
                self.screen.blit(text_surf, rect)

    def draw_difficulty_menu(self):
        self.screen.fill('black')
        title = self.font_menu.render('CHOISIS TA DIFFICULTÉ', True, 'red')
        self.screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 6))
        for i, option in enumerate(self.difficulty_options):
            color = 'white' if i == self.difficulty_index else 'gray'
            text = self.font_menu.render(option, True, color)
            pos_y = HEIGHT // 2.5 + i * 110
            pos_x = WIDTH // 2 - text.get_width() // 2
            self.screen.blit(text, (pos_x, pos_y))
            if i == self.difficulty_index:
                self.screen.blit(self.skull_cursor, (pos_x - 90, pos_y + 5))
        pg.display.flip()

    def draw_menu(self):
        if self.video:
            ret, frame = self.video.read()
            if ret:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frame = cv2.resize(frame, RES)
                self.last_frame = pg.surfarray.make_surface(frame.swapaxes(0, 1))
        if self.last_frame:
            self.screen.blit(self.last_frame, (0, 0))
        self.screen.blit(self.logo_overlay, self.logo_pos)
        current_time = pg.time.get_ticks()
        if current_time - self.start_time > self.text_delay:
            if math.sin(current_time * 0.005) > 0:
                msg = self.font_menu.render('APPUYEZ SUR ENTRÉE', True, 'white')
                msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2))
                self.screen.blit(msg, msg_rect)
        pg.display.flip()

    def draw_pause_menu(self):
        # On redessine le jeu en arrière-plan pour ne pas avoir d'écran noir
        self.object_renderer.draw()
        self.weapon.draw()
        
        # Si le joueur a ouvert la carte depuis le menu pause
        if self.show_map:
            self.object_renderer.draw_minimap()
            msg = self.pause_text_font.render("ECHAP POUR RETOURNER AU MENU", True, 'white')
            msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT - 50))
            self.screen.blit(msg, msg_rect)
            return

        # Assombrit l'écran avec un filtre semi-transparent
        surface = pg.Surface(RES, pg.SRCALPHA)
        surface.fill((0, 0, 0, 180))
        self.screen.blit(surface, (0, 0))

        title = self.pause_font.render('PAUSE', True, 'red')
        self.screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 3))

        for i, option in enumerate(self.pause_options):
            color = 'white' if i == self.pause_index else 'gray'
            text = self.pause_text_font.render(option, True, color)
            pos_y = HEIGHT // 2 + i * 80
            pos_x = WIDTH // 2 - text.get_width() // 2
            self.screen.blit(text, (pos_x, pos_y))
            if i == self.pause_index:
                # On réutilise le crâne comme curseur !
                self.screen.blit(self.skull_cursor, (pos_x - 70, pos_y - 10))

    def check_events(self):
        self.global_trigger = False
        for event in pg.event.get():
            if event.type == pg.QUIT:
                pg.quit()
                sys.exit()
                
            # Appui sur ECHAP
            if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                # Dans le menu, Echap quitte le jeu
                if self.intro_active or self.menu_active or self.difficulty_menu_active:
                    pg.quit()
                    sys.exit()
                # En pleine partie, Echap met en Pause
                elif not self.loading_active and not self.is_transiting:
                    # Si la carte est ouverte dans le menu pause, Echap la ferme juste
                    if self.paused and self.show_map:
                        self.show_map = False
                    else:
                        self.paused = not self.paused
                        if self.paused: 
                            pg.mixer.music.pause()
                            self.pause_index = 0 # Remet le curseur sur 'REPRENDRE'
                            self.show_map = False # Sécurité pour cacher la carte
                        else: 
                            pg.mixer.music.unpause()
            
            # Si en Pause, bloquer le reste des contrôles
            if self.paused:
                if self.show_map:
                    if event.type == pg.KEYDOWN and (event.key == pg.K_RETURN or event.key == pg.K_TAB or event.key == pg.K_m):
                        self.show_map = False
                    continue

                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_UP:
                        self.pause_index = (self.pause_index - 1) % len(self.pause_options)
                    elif event.key == pg.K_DOWN:
                        self.pause_index = (self.pause_index + 1) % len(self.pause_options)
                    elif event.key == pg.K_RETURN:
                        self.sound.npc_shot.play()
                        if self.pause_index == 0: # REPRENDRE
                            self.paused = False
                            pg.mixer.music.unpause()
                        elif self.pause_index == 1: # CARTE TACTIQUE
                            self.show_map = True
                        elif self.pause_index == 2: # MENU PRINCIPAL
                            self.paused = False
                            self.menu_active = True
                            self.start_time = pg.time.get_ticks()
                            pg.mouse.set_visible(True) # Rendre la souris au retour au menu principal
                            pg.event.set_grab(False)
                            pg.mixer.music.stop()
                            self.sound.play_menu_music()
                            self.video = cv2.VideoCapture('resources/sprites/doom.mp4')
                        elif self.pause_index == 3: # QUITTER LE JEU
                            pg.quit()
                            sys.exit()
                continue # Ignore les clics de tirs ou mouvements
                
            # Si en Intro
            if self.intro_active:
                if event.type == pg.KEYDOWN and event.key == pg.K_RETURN:
                    self.end_intro()
                continue
                
            # Si en Dialogue
            if self.dialogue_active:
                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_UP:
                        self.object_renderer.dialogue_scroll = max(0, self.object_renderer.dialogue_scroll - 1)
                    elif event.key == pg.K_DOWN:
                        max_scroll = max(0, len(self.object_renderer.dialogue_lines) - 6)
                        self.object_renderer.dialogue_scroll = min(max_scroll, self.object_renderer.dialogue_scroll + 1)
                    elif event.key == pg.K_e or event.key == pg.K_RETURN:
                        if self.object_renderer.dialogue_finished:
                            self.dialogue_active = False
                        else:
                            # Appuyer sur Entrée affiche tout d'un coup
                            total_chars = sum(len(line) for line in self.object_renderer.dialogue_lines)
                            self.object_renderer.dialogue_char_index = total_chars
                continue

            if self.menu_active:
                if event.type == pg.KEYDOWN and event.key == pg.K_RETURN:
                    self.sound.npc_shot.play()
                    self.menu_active = False
                    self.difficulty_menu_active = True
                    if self.video: self.video.release()
            
            elif self.difficulty_menu_active:
                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_UP:
                        self.difficulty_index = (self.difficulty_index - 1) % len(self.difficulty_options)
                    elif event.key == pg.K_DOWN:
                        self.difficulty_index = (self.difficulty_index + 1) % len(self.difficulty_options)
                    elif event.key == pg.K_RETURN:
                        self.sound.npc_shot.play()
                        selected_diff = self.difficulty_options[self.difficulty_index]
                        self.difficulty_menu_active = False
                        self.new_game(selected_diff)
                        self.loading_active = True
                        self.loading_start_time = pg.time.get_ticks()
                        pg.mouse.set_visible(False)
                        pg.event.set_grab(True)
            
            elif not self.loading_active and not self.is_transiting:
                if event.type == self.global_event:
                    self.global_trigger = True
                
                if event.type == pg.KEYDOWN and event.key == pg.K_e:
                    sin_a = math.sin(self.player.angle)
                    cos_a = math.cos(self.player.angle)
                    check_pos = (int(self.player.x + cos_a * 0.5), int(self.player.y + sin_a * 0.5))
                    tile = self.map.world_map.get(check_pos)
                    
                    if tile == 30:
                        if self.current_level == 1:
                            next_lvl = 2
                            pos = (1.5, 5.5)
                        else:
                            next_lvl = 1
                            pos = (11.5, 35.5) # Retour devant l'image 30
                        asyncio.create_task(self.play_video_transition(self.tunel_video, next_lvl, pos))
                    
                    elif tile == 70:
                        if self.current_level == 1:
                            next_lvl = 3
                            pos = (1.5, 4.5)
                        else:
                            next_lvl = 1
                            pos = (32.5, 29.5) # Retour devant l'image 70
                        asyncio.create_task(self.play_video_transition(self.sub_video, next_lvl, pos))
                        
                if event.type == pg.KEYDOWN and (event.key == pg.K_TAB or event.key == pg.K_m):
                    self.show_map = not self.show_map

                if event.type == pg.KEYDOWN and event.key == pg.K_r:
                    self.weapon.change_weapon()
                self.player.single_fire_event(event)

    def update(self):
        self.delta_time = self.clock.tick(FPS)
        
        if self.loading_active:
            if pg.time.get_ticks() - self.loading_start_time > 10000:
                self.loading_active = False
                self.intro_active = True
                self.intro_index = 0
                self.intro_alpha = 0
                self.intro_state = 'fade_in'
                self.intro_last_time = pg.time.get_ticks()
                self.current_intro_img = None
                try:
                    pg.mixer.music.load('resources/scenario/scenario.mp3')
                    pg.mixer.music.set_volume(0.2)
                    pg.mixer.music.play(-1)
                except:
                    print("Musique scenario introuvable")
        elif not self.is_transiting:
            self.player.update()
            self.raycasting.update()
            self.pathfinding.update()
            self.object_handler.update()
            self.weapon.update()
        
        pg.display.set_caption(f'FPS: {self.clock.get_fps() :.1f}')

    async def run(self):
        while True:
            self.check_events()
            if self.menu_active:
                self.draw_menu()
                self.clock.tick(21)
            elif self.difficulty_menu_active:
                self.draw_difficulty_menu()
                self.clock.tick(60)
            elif self.loading_active:
                self.update() 
                self.object_renderer.draw_loading_screen()
                pg.display.flip()
            elif self.intro_active:
                self.draw_intro()
                pg.display.flip()
                self.clock.tick(60)
            elif self.paused:
                self.draw_pause_menu()
                pg.display.flip()
                self.clock.tick(60)
            elif self.dialogue_active:
                self.object_renderer.draw()
                self.weapon.draw()
                self.object_renderer.draw_dialogue()
                pg.display.flip()
                self.clock.tick(60)
            elif self.is_transiting:
                pass
            else:
                self.update()
                self.object_renderer.draw()
                self.weapon.draw()
                self.object_renderer.draw_crosshair()
                
                # Affiche la carte tactique de manière persistante
                if self.show_map:
                    self.object_renderer.draw_minimap()
                    
                pg.display.flip()
            await asyncio.sleep(0)

if __name__ == '__main__':
    game = Game()
    asyncio.run(game.run())