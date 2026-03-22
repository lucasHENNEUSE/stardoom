from sprite_object import *
from collections import deque
import pygame as pg
import math

class Weapon(AnimatedSprite):
    def __init__(self, game):
        super().__init__(game=game, path='resources/sprites/weapon/shotgun/pistolet/0.png', scale=0.35, animation_time=80)
        
        self.weapon_inventory = {
            'shotgun': {'path': 'resources/sprites/weapon/shotgun', 'scale': 0.25, 'time': 90, 'damage': 50},
            'pistolet': {'path': 'resources/sprites/weapon/shotgun/pistolet', 'scale': 0.35, 'time': 80, 'damage': 20}
        }
        self.current_weapon = 'pistolet'
        self.unlocked_weapons = ['pistolet']
        self.reloading = False
        self.frame_counter = 0
        self.bob_offset = 0
        self.load_weapon(self.current_weapon)

    def load_weapon(self, name):
        conf = self.weapon_inventory[name]
        raw_images = self.get_images(conf['path'])
        
        scale = conf['scale']
        base_w = int(raw_images[0].get_width() * scale)
        base_h = int(raw_images[0].get_height() * scale)
        
        self.images = deque()
        for img in raw_images:
            scaled_img = pg.transform.smoothscale(img, (base_w, base_h))
            self.images.append(scaled_img)
        
        self.image = self.images[0]
        self.num_images = len(self.images)
        self.animation_time = conf['time']
        self.damage = conf['damage']
        # Position de base fixe
        self.base_weapon_pos = (HALF_WIDTH - base_w // 2, HEIGHT - base_h)
        self.weapon_pos = list(self.base_weapon_pos)

    def change_weapon(self):
        if not self.reloading:
            current_index = self.unlocked_weapons.index(self.current_weapon)
            next_index = (current_index + 1) % len(self.unlocked_weapons)
            if self.current_weapon == self.unlocked_weapons[next_index]:
                return # Aucune autre arme débloquée
            self.current_weapon = self.unlocked_weapons[next_index]
            self.load_weapon(self.current_weapon)
            self.frame_counter = 0

    def animate_shot(self):
        if self.reloading:
            self.game.player.shot = False
            if self.animation_trigger:
                self.images.rotate(-1)
                self.image = self.images[0]
                self.frame_counter += 1
                if self.frame_counter == self.num_images:
                    self.reloading = False
                    self.frame_counter = 0

    def weapon_bobbing(self):
        if self.game.player.moving:
            time = pg.time.get_ticks() * 0.005
            amplitude = 15
            self.bob_offset = math.sin(time) * amplitude
        else:
            self.bob_offset *= 0.9

    def draw(self):
        # On dessine avec le décalage sur l'axe X
        self.game.screen.blit(self.images[0], (self.base_weapon_pos[0] + self.bob_offset, self.base_weapon_pos[1]))

    def update(self):
        self.check_animation_time()
        self.animate_shot()
        self.weapon_bobbing()