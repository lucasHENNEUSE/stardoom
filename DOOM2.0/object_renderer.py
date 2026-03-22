import pygame as pg
from settings import *
import math
import random

class ObjectRenderer:
    def __init__(self, game):
        self.game = game
        self.screen = game.screen
        self.wall_textures = self.load_wall_textures()
        self.sky_image = self.get_texture('resources/textures/sky.png', (WIDTH, HALF_HEIGHT), use_alpha=False)
        self.sky_offset = 0
        self.blood_screen = self.get_texture('resources/textures/blood_screen.png', RES)
        
        self.digit_size = 70
        self.digit_images = [self.get_texture(f'resources/textures/digits/{i}.png', [self.digit_size] * 2)
                             for i in range(11)]
        self.digits = dict(zip(map(str, range(11)), self.digit_images))
        
        self.font = pg.font.SysFont('Arial', 50, bold=True)
        self.pickup_font = pg.font.SysFont('Arial', 40, bold=True)
        self.mission_font = pg.font.SysFont('Arial', 60, bold=True)
        
        self.consignes_img = self.get_texture('resources/textures/consignes.png', RES)
        self.text_font = pg.font.SysFont('Arial', 35, bold=True)
        self.load_font = pg.font.SysFont('Arial', 50, bold=True)
        
        self.button_off = self.get_texture('resources/textures/b0.png', use_alpha=False)
        self.button_on = self.get_texture('resources/textures/b1.png', use_alpha=False)
        self.interact_font = pg.font.SysFont('Arial', 30, bold=True)
        
        # --- SYSTEME DE DIALOGUE ---
        self.dialogue_font = pg.font.SysFont('Arial', 30, bold=True)
        self.dialogue_lines = []
        self.dialogue_char_index = 0
        self.dialogue_scroll = 0
        self.dialogue_last_tick = 0
        self.dialogue_speed = 30 # ms par caractère
        self.show_doctor_prompt = False
        self.dialogue_finished = False

        self.lightning_images = [
            self.get_texture('resources/textures/e0.png', RES),
            self.get_texture('resources/textures/e1.png', RES)
        ]
        self.lightning_trigger = False
        self.lightning_time = 0
        self.show_interact_msg = False
        self.victory_mode = False

        self.show_pickup_msg = False
        self.pickup_msg_time = 0
        self.pickup_msg_duration = 2000
        self.pickup_msg_text = "MUNITIONS RECUPEREES !"

        # --- SYSTEME DE CLE ---
        self.key_icon = self.get_texture('resources/textures/clé.png', (70, 70))
        self.show_key_msg = False
        self.key_msg_time = 0
        self.show_locked_msg = False 

        self.game_over_image = self.get_texture('resources/textures/game_over.png', RES)
        self.win_image = self.get_texture('resources/textures/win.png', RES)
        self.wall_10 = self.get_texture('resources/textures/10.png', use_alpha=False)
        self.wall_11 = self.get_texture('resources/textures/11.png', use_alpha=False)
        self.wall_anim_speed = 500

        self.door_image = self.get_texture('resources/textures/door/0.png')
        self.doors = {}  
        self.init_doors()

        self.temp_door_surface = pg.Surface((TEXTURE_SIZE, TEXTURE_SIZE), pg.SRCALPHA)

        self.face_images = self.load_face_images()
        try:
            self.face_grin_image = self.get_texture('resources/textures/face/grin.png', (80, 90))
        except:
            self.face_grin_image = self.face_images[0]
            
        self.face_grin_time = 0
        self.grin_duration = 1000
        
        # --- EFFETS VERRIERE (Brouillard et Fissures) ---
        self.glass_fog = pg.Surface((WIDTH, HALF_HEIGHT), pg.SRCALPHA)
        self.glass_fog.fill((160, 190, 220, 150)) # Bleu-gris avec une opacité de 35%
        
        self.ceiling_offset_x = 0
        self.ceiling_offset_y = 0
        self.last_player_x = None
        self.last_player_y = None
        
        # --- SURFACE DU PLAFOND ET POSITIONS DES 12 VITRES ---
        self.ceiling_surf = pg.Surface((WIDTH, HALF_HEIGHT))
        self.ceiling_surf.set_colorkey((255, 0, 255)) # Le magenta devient transparent
        
        sols = [(x, y) for y, row in enumerate(self.game.map.mini_map) for x, val in enumerate(row) if not val]
        self.vitres = random.sample(sols, min(12, len(sols))) if sols else []

    def init_doors(self):
        for pos, val in self.game.map.world_map.items():
            if val == 20:
                self.doors[pos] = {'state': 'closed', 'offset': 0, 'timer': 0}

    def load_face_images(self):
        face_paths = [
            'resources/textures/face/80_100.png',
            'resources/textures/face/60_80.png',
            'resources/textures/face/40_60.png',
            'resources/textures/face/20_40.png',
            'resources/textures/face/0_20.png'
        ]
        faces = []
        for path in face_paths:
            try:
                faces.append(self.get_texture(path, (80, 90)))
            except:
                surf = pg.Surface((80, 90))
                surf.fill('red')
                faces.append(surf)
        return faces

    def draw_player_face(self):
        pos_x = 10
        pos_y = HEIGHT - 100
        if pg.time.get_ticks() - self.face_grin_time < self.grin_duration:
            self.screen.blit(self.face_grin_image, (pos_x, pos_y))
            return
        health_percent = (self.game.player.health / self.game.object_handler.base_hp) * 100
        if health_percent > 80: idx = 0
        elif health_percent > 60: idx = 1
        elif health_percent > 40: idx = 2
        elif health_percent > 20: idx = 3
        else: idx = 4
        look_offset = 0
        keys = pg.key.get_pressed()
        if keys[pg.K_q] or keys[pg.K_LEFT]: look_offset = -10
        if keys[pg.K_d] or keys[pg.K_RIGHT]: look_offset = 10
        self.screen.blit(self.face_images[idx], (pos_x + look_offset, pos_y))

    def draw_loading_screen(self):
        self.screen.blit(self.consignes_img, (0, 0))
        lines = [
            "Pour te déplacer, sers-toi des touches : Z, Q, S, D",
            "Pour tirer : ESPACE",
            "Pour changer d'arme : R",
            "Pour interagir : E",
            "",
            "Objectif : Accomplis ta mission avant d'activer",
            "l'interrupteur, sinon tu vas le regretter !!",
        ]
        for i, line in enumerate(lines):
            color = 'yellow' if "Objectif" in line else 'white'
            txt = self.text_font.render(line, True, color)
            txt_rect = txt.get_rect(center=(WIDTH // 2, HEIGHT // 3 + i * 55))
            self.screen.blit(txt, txt_rect)
        num_dots = (pg.time.get_ticks() // 500) % 4
        dots = "." * num_dots
        load_txt = self.load_font.render(f"Chargement{dots}", True, 'white')
        load_rect = load_txt.get_rect(bottomright=(WIDTH - 50, HEIGHT - 50))
        self.screen.blit(load_txt, load_rect)

    def draw(self):
        self.update_wall_animation()
        self.draw_background()
        self.render_game_objects()
        
        self.draw_player_health()
        self.draw_player_ammo()
        self.draw_pickup_message()
        self.draw_player_face() 
        self.draw_key_inventory()
        
        if self.show_locked_msg and not self.game.player.has_key:
            msg = self.interact_font.render("PORTE VERROUILLEE : IL FAUT LA CLE", True, 'red')
            msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 50))
            self.screen.blit(msg, msg_rect)

        if self.show_interact_msg and not self.victory_mode:
            msg = self.interact_font.render("APPUYEZ SUR E POUR TERMINER", True, 'white')
            msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 100))
            self.screen.blit(msg, msg_rect)
            
        if self.show_doctor_prompt and not getattr(self.game, 'dialogue_active', False):
            msg = self.interact_font.render("APPUYEZ SUR E POUR PARLER AU DOCTEUR TRAC", True, 'green')
            msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 130))
            self.screen.blit(msg, msg_rect)
            
        self.draw_lightning_trap()
        if self.victory_mode:
            self.win()

    def draw_player_health(self):
        health = str(max(0, self.game.player.health))
        for i, char in enumerate(health):
            self.screen.blit(self.digits[char], (100 + i * self.digit_size, HEIGHT - self.digit_size - 10))

    def draw_key_inventory(self):
        if self.game.player.has_key:
            self.screen.blit(self.key_icon, (WIDTH // 2 - 35, HEIGHT - 80))
        
        if self.show_key_msg:
            time_now = pg.time.get_ticks()
            if time_now - self.key_msg_time < 2000:
                self.face_grin_time = self.key_msg_time
                msg = self.pickup_font.render("CLE RECUPEREE !", True, 'yellow')
                msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 3))
                self.screen.blit(msg, msg_rect)
            else:
                self.show_key_msg = False

    def draw_pickup_message(self):
        if self.show_pickup_msg:
            time_now = pg.time.get_ticks()
            if time_now - self.pickup_msg_time < self.pickup_msg_duration:
                self.face_grin_time = self.pickup_msg_time
                msg = self.pickup_font.render(self.pickup_msg_text, True, 'green')
                msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 4))
                self.screen.blit(msg, msg_rect)
            else:
                self.show_pickup_msg = False

    def trigger_lightning_trap(self):
        self.lightning_trigger = True
        self.lightning_time = pg.time.get_ticks()

    def draw_lightning_trap(self):
        if self.lightning_trigger:
            time_now = pg.time.get_ticks()
            if time_now - self.lightning_time < 1000:
                img = self.lightning_images[(time_now // 100) % 2]
                self.screen.blit(img, (0, 0))
                msg = self.mission_font.render("TU DOIS FINIR TA MISSION !", True, 'red')
                msg_rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2))
                self.screen.blit(msg, msg_rect)
            else:
                self.lightning_trigger = False

    def update_wall_animation(self):
        time_now = pg.time.get_ticks()
        if (time_now // self.wall_anim_speed) % 2 == 0:
            self.wall_textures[10] = self.wall_10
        else:
            self.wall_textures[10] = self.wall_11
        if not self.victory_mode:
            self.wall_textures[11] = self.button_off
        else:
            self.wall_textures[11] = self.button_on

        if hasattr(self.game, 'raycasting') and hasattr(self.game.raycasting, '_col_cache'):
            self.game.raycasting._col_cache.clear()

        keys = pg.key.get_pressed()
        active_offset = 0
        min_dist = 9999
        self.show_locked_msg = False 
        
        for pos, door in self.doors.items():
            dist = math.hypot(self.game.player.x - pos[0], self.game.player.y - pos[1])
            is_level2_door = (self.game.current_level == 2)
            
            if dist < 1.5:
                if is_level2_door and not self.game.player.has_key:
                    self.show_locked_msg = True 
                    if keys[pg.K_e]:
                        door['state'] = 'closed'
                elif keys[pg.K_e] and door['state'] == 'closed':
                    door['state'] = 'opening'
                    self.game.sound.door.play()

            if door['state'] == 'opening':
                door['offset'] += 0.02
                if door['offset'] >= 1:
                    door['offset'] = 1
                    door['state'] = 'open'
                    door['timer'] = time_now
                    if pos in self.game.map.world_map:
                        self.game.map.world_map.pop(pos)
            elif door['state'] == 'open':
                if time_now - door['timer'] > 8000:
                    door['state'] = 'closing'
                    self.game.map.world_map[pos] = 20
            elif door['state'] == 'closing':
                door['offset'] -= 0.02
                if door['offset'] <= 0:
                    door['offset'] = 0
                    door['state'] = 'closed'

            if dist < min_dist:
                min_dist = dist
                active_offset = door['offset']

        self.temp_door_surface.fill((0, 0, 0, 0))  # On efface l'ancienne frame
        offset_px = int(active_offset * TEXTURE_SIZE)
        self.temp_door_surface.blit(self.door_image, (-offset_px, 0))
        self.wall_textures[20] = self.temp_door_surface

    def draw_player_ammo(self):
        current_weapon = self.game.weapon.current_weapon
        ammo_count = self.game.player.ammo[current_weapon]
        ammo_str = str(ammo_count)
        text_surf = self.font.render("AMMO: ", True, 'white')
        text_rect = text_surf.get_rect(bottomright=(WIDTH - (len(ammo_str) * self.digit_size) - 10, HEIGHT - 10))
        self.screen.blit(text_surf, text_rect)
        color_tint = None
        if ammo_count <= 5:
            if (pg.time.get_ticks() // 250) % 2 == 0:
                color_tint = (255, 0, 0)
        for i, char in enumerate(ammo_str):
            char_img = self.digits[char].copy()
            if color_tint:
                char_img.fill(color_tint, special_flags=pg.BLEND_RGB_MULT)
            pos_x = WIDTH - (len(ammo_str) - i) * self.digit_size - 10
            self.screen.blit(char_img, (pos_x, HEIGHT - self.digit_size - 10))

    def player_damage(self):
        self.screen.blit(self.blood_screen, (0, 0))

    def draw_background(self):
        self.sky_offset = (self.sky_offset + 4.5 * self.game.player.rel) % WIDTH
        self.screen.blit(self.sky_image, (-self.sky_offset, 0))
        self.screen.blit(self.sky_image, (-self.sky_offset + WIDTH, 0))
        
        # Le brouillard cache l'espace pur
        self.screen.blit(self.glass_fog, (0, 0))
        
        # --- DESSIN DU PLAFOND AVEC 12 VITRES ---
        self.ceiling_surf.fill((10, 10, 15)) # Plafond opaque sombre
        
        px, py = self.game.player.x, self.game.player.y
        cos_a = math.cos(self.game.player.angle)
        sin_a = math.sin(self.game.player.angle)
        H = 1.2
        grid_size = 2
        
        for vx, vy in self.vitres:
            # Calcul de la profondeur (d) et position latérale (l)
            d1 = (vx - px) * cos_a + (vy - py) * sin_a
            l1 = -(vx - px) * sin_a + (vy - py) * cos_a
            d2 = (vx + grid_size - px) * cos_a + (vy - py) * sin_a
            l2 = -(vx + grid_size - px) * sin_a + (vy - py) * cos_a
            d3 = (vx + grid_size - px) * cos_a + (vy + grid_size - py) * sin_a
            l3 = -(vx + grid_size - px) * sin_a + (vy + grid_size - py) * cos_a
            d4 = (vx - px) * cos_a + (vy + grid_size - py) * sin_a
            l4 = -(vx - px) * sin_a + (vy + grid_size - py) * cos_a
            
            # Ne dessine que si la vitre est devant le joueur pour éviter les bugs visuels
            if min(d1, d2, d3, d4) > 0.5:
                sx1, sy1 = HALF_WIDTH + (l1 / d1) * SCREEN_DIST, HALF_HEIGHT - (H / d1) * SCREEN_DIST
                sx2, sy2 = HALF_WIDTH + (l2 / d2) * SCREEN_DIST, HALF_HEIGHT - (H / d2) * SCREEN_DIST
                sx3, sy3 = HALF_WIDTH + (l3 / d3) * SCREEN_DIST, HALF_HEIGHT - (H / d3) * SCREEN_DIST
                sx4, sy4 = HALF_WIDTH + (l4 / d4) * SCREEN_DIST, HALF_HEIGHT - (H / d4) * SCREEN_DIST
                
                poly = [(sx1, sy1), (sx2, sy2), (sx3, sy3), (sx4, sy4)]
                pg.draw.polygon(self.ceiling_surf, (255, 0, 255), poly) # Trou magenta (transparent)
                pg.draw.polygon(self.ceiling_surf, (30, 30, 40), poly, 2) # Cadre métallique
                
        self.screen.blit(self.ceiling_surf, (0, 0))

        # Dessin du sol
        pg.draw.rect(self.screen, FLOOR_COLOR, (0, HALF_HEIGHT, WIDTH, HEIGHT))

    def render_game_objects(self):
        list_objects = sorted(self.game.raycasting.objects_to_render, key=lambda t: t[0], reverse=True)
        # Optimisation : 'blits' dessine tout en une seule passe via le moteur C de Pygame
        self.screen.blits([(image, pos) for depth, image, pos in list_objects])

    def win(self): self.screen.blit(self.win_image, (0, 0))
    def game_over(self): self.screen.blit(self.game_over_image, (0, 0))

    def wrap_text(self, text, font, max_width):
        lines = []
        for paragraph in text.split('\n'):
            if not paragraph.strip():
                lines.append(""); continue
            words = paragraph.split(' ')
            current_line = []
            for word in words:
                test_line = ' '.join(current_line + [word])
                if font.size(test_line)[0] <= max_width: current_line.append(word)
                else:
                    lines.append(' '.join(current_line))
                    current_line = [word]
            if current_line: lines.append(' '.join(current_line))
        return lines

    def start_dialogue(self):
        raw_text = "Écoutez-moi... approchez ! Dieu soit loué, vous êtes encore entier. Mais regardez autour de vous... ce n'est plus une base, c'est un abattoir.\n\nUne épidémie a ravagé tout le secteur. Mes collègues, toute l'équipe de recherche... ils ont été contaminés. Ce qu'ils sont devenus... ce ne sont plus des hommes, ce sont des monstruosités affamées. Il n'y a aucun remède, j'ai tout essayé ! La seule chose humaine qu'il reste à faire, c'est d'abréger leurs souffrances. C'est un massacre, mais ils ne doivent pas rester comme ça.\n\nÉcoutez, pour sortir d'ici, il vous faut la carte d'accès de sécurité, mais c'est un désastre : elle a été perdue dans le chaos quand tout le monde a paniqué. Elle doit traîner quelque part dans les couloirs sombres ou sous des décombres... vous allez devoir fouiller chaque recoin de cet enfer pour la retrouver, sinon la porte de sortie restera scellée.\n\nMoi ? Non, je... je ne peux pas bouger. Je reste ici, caché. J'ai trop peur de finir dans l'estomac d'une de ces choses. Je vous en supplie, une fois dehors, appelez les secours pour qu'ils viennent me chercher quand tout sera sécurisé.\n\nTrouvez cette clé et sortez d'ici... Bonne chance Soldat!"
        self.dialogue_lines = self.wrap_text(raw_text, self.dialogue_font, WIDTH - 140)
        self.dialogue_char_index = 0
        self.dialogue_scroll = 0
        self.dialogue_last_tick = pg.time.get_ticks()
        self.dialogue_finished = False

    def draw_dialogue(self):
        box_rect = pg.Rect(50, HEIGHT - 270, WIDTH - 100, 250)
        surface = pg.Surface((box_rect.width, box_rect.height), pg.SRCALPHA)
        surface.fill((0, 0, 0, 220))
        pg.draw.rect(surface, (150, 0, 0), surface.get_rect(), 4)
        self.screen.blit(surface, box_rect.topleft)

        if not self.dialogue_finished:
            now = pg.time.get_ticks()
            if now - self.dialogue_last_tick > self.dialogue_speed:
                self.dialogue_char_index += 1
                self.dialogue_last_tick = now

        total_chars = sum(len(line) for line in self.dialogue_lines)
        if self.dialogue_char_index >= total_chars:
            self.dialogue_char_index = total_chars
            self.dialogue_finished = True

        max_lines_visible = 6
        if not self.dialogue_finished:
            current_typing_line, chars_counted = 0, 0
            for i, line in enumerate(self.dialogue_lines):
                chars_counted += len(line)
                if self.dialogue_char_index <= chars_counted: current_typing_line = i; break
            if current_typing_line >= self.dialogue_scroll + max_lines_visible:
                self.dialogue_scroll = current_typing_line - max_lines_visible + 1

        chars_left = self.dialogue_char_index
        y_offset = box_rect.top + 20
        for i in range(self.dialogue_scroll): chars_left -= len(self.dialogue_lines[i])
        for i in range(self.dialogue_scroll, min(len(self.dialogue_lines), self.dialogue_scroll + max_lines_visible)):
            line = self.dialogue_lines[i]
            if chars_left <= 0: break
            line_to_draw = line[:max(0, chars_left)]
            chars_left -= len(line)
            text_surf = self.dialogue_font.render(line_to_draw, True, 'white')
            self.screen.blit(text_surf, (box_rect.left + 30, y_offset))
            y_offset += 35

        if self.dialogue_scroll > 0: self.screen.blit(self.dialogue_font.render("▲", True, 'yellow'), (box_rect.right - 40, box_rect.top + 10))
        if self.dialogue_scroll + max_lines_visible < len(self.dialogue_lines): self.screen.blit(self.dialogue_font.render("▼", True, 'yellow'), (box_rect.right - 40, box_rect.bottom - 40))
        if self.dialogue_finished:
            cont_msg = self.interact_font.render("[E] FERMER", True, 'gray')
            self.screen.blit(cont_msg, (box_rect.right - 180, box_rect.bottom - 40))

    @staticmethod
    def get_texture(path, res=(TEXTURE_SIZE, TEXTURE_SIZE), use_alpha=True):
        texture = pg.image.load(path)
        if use_alpha:
            texture = texture.convert_alpha()
        else:
            texture = texture.convert() # Rend le blitting BEAUCOUP plus rapide pour les murs opaques
        return pg.transform.scale(texture, res)

    def load_wall_textures(self):
        return {
            1: self.get_texture('resources/textures/1.png', use_alpha=False),
            2: self.get_texture('resources/textures/2.png', use_alpha=False),
            3: self.get_texture('resources/textures/3.png', use_alpha=False),
            4: self.get_texture('resources/textures/4.png', use_alpha=False),
            5: self.get_texture('resources/textures/5.png', use_alpha=False),
            6: self.get_texture('resources/textures/6.png', use_alpha=False),
            7: self.get_texture('resources/textures/7.png', use_alpha=False),
            8: self.get_texture('resources/textures/8.png', use_alpha=False),
            9: self.get_texture('resources/textures/9.png', use_alpha=False),
            10: self.get_texture('resources/textures/10.png', use_alpha=False),
            11: self.get_texture('resources/textures/b0.png', use_alpha=False),
            12: self.get_texture('resources/textures/12.png', use_alpha=False),
            13: self.get_texture('resources/textures/13.png', use_alpha=False),
            14: self.get_texture('resources/textures/14.png', use_alpha=False),
            15: self.get_texture('resources/textures/15.png', use_alpha=False),
            16: self.get_texture('resources/textures/16.png', use_alpha=False),
            17: self.get_texture('resources/textures/17.png', use_alpha=False),
            18: self.get_texture('resources/textures/18.png', use_alpha=False),
            19: self.get_texture('resources/textures/19.png', use_alpha=False),
            20: self.get_texture('resources/textures/door/0.png'),
            21: self.get_texture('resources/textures/21.png', use_alpha=False),
            22: self.get_texture('resources/textures/22.png', use_alpha=False),
            23: self.get_texture('resources/textures/23.png', use_alpha=False),
            24: self.get_texture('resources/textures/24.png', use_alpha=False),
            25: self.get_texture('resources/textures/25.png', use_alpha=False),
            30: self.get_texture('resources/textures/tunel.png', use_alpha=False),
            70: self.get_texture('resources/textures/sub.png', use_alpha=False),
        }

    def draw_crosshair(self):
        # Dessine un petit viseur vert au centre exact de l'écran
        pg.draw.line(self.screen, 'green', (HALF_WIDTH - 8, HALF_HEIGHT), (HALF_WIDTH + 8, HALF_HEIGHT), 4)
        pg.draw.line(self.screen, 'green', (HALF_WIDTH, HALF_HEIGHT - 8), (HALF_WIDTH, HALF_HEIGHT + 8), 4)

    def draw_minimap(self):
        # Calcule une taille proportionnelle pour que la carte tienne au centre
        grid_size = 12
        map_w = self.game.map.cols * grid_size
        map_h = self.game.map.rows * grid_size
        
        offset_x = WIDTH // 2 - map_w // 2
        offset_y = HEIGHT // 2 - map_h // 2
        
        # Filtre semi-transparent noir pour bien faire ressortir la carte
        map_surf = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        map_surf.fill((0, 0, 0, 200)) 
        
        # 1. Dessine l'architecture (murs et portes)
        for pos, val in self.game.map.world_map.items():
            x, y = pos
            color = (150, 150, 150, 200) # Murs standards (gris)
            if val == 20: color = (200, 150, 0, 200) # Portes (orange)
            elif val == 11: color = (255, 0, 0, 200) # Interrupteur de fin (rouge)
            elif val in [30, 70]: color = (0, 255, 0, 200) # Passages niveaux (vert)
            
            rect_x = offset_x + x * grid_size
            rect_y = offset_y + y * grid_size
            pg.draw.rect(map_surf, color, (rect_x, rect_y, grid_size, grid_size))
            
            # Indique le texte pour les passages de niveau
            if val in [30, 70]:
                if not hasattr(self, 'minimap_font'):
                    self.minimap_font = pg.font.SysFont('Arial', 15, bold=True)
                text = self.minimap_font.render("NIVEAU SUIVANT", True, 'green')
                map_surf.blit(text, (rect_x - text.get_width() // 2 + grid_size // 2, rect_y - 20))
                
        # 1.5 Dessine les objets clés (Clé, Fusil à pompe) en jaune
        for sprite in self.game.object_handler.sprite_list:
            if sprite.__class__.__name__ in ['KeyItem', 'ShotgunItem'] and not getattr(sprite, 'picked_up', False):
                sx, sy = offset_x + int(sprite.x * grid_size), offset_y + int(sprite.y * grid_size)
                pg.draw.circle(map_surf, (255, 255, 0, 255), (sx, sy), 5)

        # 2. Dessine les monstres en vie (points rouges)
        for npc in self.game.object_handler.npc_list:
            if npc.alive:
                nx, ny = offset_x + int(npc.x * grid_size), offset_y + int(npc.y * grid_size)
                pg.draw.circle(map_surf, (255, 0, 0, 200), (nx, ny), 3)
                
        # 3. Dessine le joueur (point vert)
        px, py = offset_x + int(self.game.player.x * grid_size), offset_y + int(self.game.player.y * grid_size)
        pg.draw.circle(map_surf, 'green', (px, py), 4)
        
        # 4. Dessine la direction du regard du joueur (ligne jaune)
        dx = math.cos(self.game.player.angle) * grid_size * 1.5
        dy = math.sin(self.game.player.angle) * grid_size * 1.5
        pg.draw.line(map_surf, 'yellow', (px, py), (px + dx, py + dy), 2)

        # On applique la carte par-dessus l'écran
        self.screen.blit(map_surf, (0, 0))