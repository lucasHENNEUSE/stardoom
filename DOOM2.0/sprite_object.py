import pygame as pg
from settings import *
import os
from collections import deque
import math

class SpriteObject:
    def __init__(self, game, path='resources/sprites/static_sprites/candlebra.png',
                 pos=(10.5, 3.5), scale=0.7, shift=0.27):
        self.game = game
        self.x, self.y = pos
        self.image = pg.image.load(path).convert_alpha()
        self.IMAGE_WIDTH = self.image.get_width()
        self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
        self.IMAGE_RATIO = self.IMAGE_WIDTH / self.image.get_height()
        self.dx, self.dy, self.theta, self.screen_x, self.dist, self.norm_dist = 0, 0, 0, 0, 1, 1
        self.sprite_half_width = 0
        self.SPRITE_SCALE = scale
        self.SPRITE_HEIGHT_SHIFT = shift
        self._last_proj_size = (0, 0)
        self._last_proj_image = None

    def get_sprite_projection(self):
        proj = SCREEN_DIST / self.norm_dist * self.SPRITE_SCALE
        proj_width = int(proj * self.IMAGE_RATIO)
        proj_height = int(proj)
        if (proj_width, proj_height) != self._last_proj_size or self._last_proj_image is None:
            self._last_proj_size = (proj_width, proj_height)
            self._last_proj_image = pg.transform.scale(self.image, (proj_width, proj_height))
            
        image = self._last_proj_image.copy()
        shade = 255
        if shade < 255 and not getattr(self, 'emit_light', False):
            image.fill((shade, shade, shade), special_flags=pg.BLEND_RGB_MULT)
            
        self.sprite_half_width = proj_width // 2
        height_shift = proj_height * self.SPRITE_HEIGHT_SHIFT
        pos = self.screen_x - self.sprite_half_width, HALF_HEIGHT - proj_height // 2 + height_shift
        self.game.raycasting.objects_to_render.append((self.norm_dist, image, pos))

    def get_sprite(self):
        dx = self.x - self.game.player.x
        dy = self.y - self.game.player.y
        self.dx, self.dy = dx, dy
        self.theta = math.atan2(dy, dx)
        delta = self.theta - self.game.player.angle
        if (dx > 0 and self.game.player.angle > math.pi) or (dx < 0 and dy < 0):
            delta += math.tau
        delta_rays = delta / DELTA_ANGLE
        self.screen_x = (HALF_NUM_RAYS + delta_rays) * SCALE
        self.dist = math.hypot(dx, dy)
        self.norm_dist = self.dist * math.cos(delta)
        if -self.IMAGE_HALF_WIDTH < self.screen_x < (WIDTH + self.IMAGE_HALF_WIDTH) and self.norm_dist > 0.5:
            self.get_sprite_projection()

    def update(self):
        self.get_sprite()

class AnimatedSprite(SpriteObject):
    def __init__(self, game, path='resources/sprites/animated_sprites/green_light/0.png',
                 pos=(11.5, 3.5), scale=0.8, shift=0.16, animation_time=120):
        super().__init__(game, path, pos, scale, shift)
        self.animation_time = animation_time
        self.path = path.rsplit('/', 1)[0]
        self.images = self.get_images(self.path)
        self.animation_time_prev = pg.time.get_ticks()
        self.animation_trigger = False
        self._last_img_id = None

    def update(self):
        super().update()
        self.check_animation_time()
        self.animate(self.images)

    def get_sprite_projection(self):
        proj = SCREEN_DIST / self.norm_dist * self.SPRITE_SCALE
        proj_width = int(proj * self.IMAGE_RATIO)
        proj_height = int(proj)
        if (proj_width, proj_height) != self._last_proj_size or id(self.image) != getattr(self, '_last_img_id', None):
            self._last_proj_size = (proj_width, proj_height)
            self._last_img_id = id(self.image)
            self._last_proj_image = pg.transform.scale(self.image, (proj_width, proj_height))
            
        image = self._last_proj_image.copy()
        shade = 255
        if shade < 255 and not getattr(self, 'emit_light', False):
            image.fill((shade, shade, shade), special_flags=pg.BLEND_RGB_MULT)
            
        self.sprite_half_width = proj_width // 2
        height_shift = proj_height * self.SPRITE_HEIGHT_SHIFT
        pos = self.screen_x - self.sprite_half_width, HALF_HEIGHT - proj_height // 2 + height_shift
        self.game.raycasting.objects_to_render.append((self.norm_dist, image, pos))

    def animate(self, images):
        if self.animation_trigger:
            images.rotate(-1)
            self.image = images[0]

    def check_animation_time(self):
        self.animation_trigger = False
        time_now = pg.time.get_ticks()
        if time_now - self.animation_time_prev > self.animation_time:
            self.animation_time_prev = time_now
            self.animation_trigger = True

    def get_images(self, path):
        images = deque()
        files = sorted(os.listdir(path))
        for file_name in files:
            full_path = os.path.join(path, file_name)
            if os.path.isfile(full_path):
                img = pg.image.load(full_path).convert_alpha()
                images.append(img)
        return images

class AmmoItem(SpriteObject):
    def __init__(self, game, path, pos, ammo_type, amount, scale=0.4, shift=0.9):
        super().__init__(game, path, pos, scale, shift)
        self.ammo_type = ammo_type
        self.amount = amount
        self.picked_up = False

    def update(self):
        super().update()
        self.check_pickup()

    def check_pickup(self):
        if math.hypot(self.game.player.x - self.x, self.game.player.y - self.y) < 0.5:
            self.game.player.ammo[self.ammo_type] += self.amount
            self.picked_up = True
            self.game.object_renderer.pickup_msg_text = "MUNITIONS RECUPEREES !"
            self.game.object_renderer.show_pickup_msg = True
            self.game.object_renderer.pickup_msg_time = pg.time.get_ticks()

class DoctorNPC(SpriteObject):
    def __init__(self, game, pos=(3.5, 5.5), scale=1.0, shift=0.20):
        super().__init__(game, 'resources/sprites/d0.png', pos, scale, shift)
        try:
            self.images = [
                pg.image.load('resources/sprites/d0.png').convert_alpha(),
                pg.image.load('resources/sprites/d1.png').convert_alpha()
            ]
        except:
            surf = pg.Surface((100, 100)); surf.fill('blue')
            self.images = [surf, surf]
            
        self.image = self.images[0]
        self.IMAGE_WIDTH = self.image.get_width()
        self.IMAGE_HALF_WIDTH = self.IMAGE_WIDTH // 2
        self.IMAGE_RATIO = self.IMAGE_WIDTH / self.image.get_height()
        
        self.anim_time = 350
        self.time_prev = pg.time.get_ticks()
        self.current_frame = 0

    def update(self):
        super().update()
        if pg.time.get_ticks() - self.time_prev > self.anim_time:
            self.time_prev = pg.time.get_ticks()
            self.current_frame = (self.current_frame + 1) % len(self.images)
            self.image = self.images[self.current_frame]
            self._last_proj_image = None

class KeyItem(SpriteObject):
    def __init__(self, game, path, pos, scale=0.5, shift=0.8):
        super().__init__(game, path, pos, scale, shift)
        self.picked_up = False

    def update(self):
        super().update()
        self.check_pickup()

    def check_pickup(self):
        if math.hypot(self.game.player.x - self.x, self.game.player.y - self.y) < 0.5:
            self.game.player.has_key = True
            self.picked_up = True
            # On utilise le système de message du renderer pour la clé
            self.game.object_renderer.show_key_msg = True
            self.game.object_renderer.key_msg_time = pg.time.get_ticks()

class ShotgunItem(SpriteObject):
    def __init__(self, game, path='resources/sprites/weapon/shotgun.png', pos=(10.5, 3.5), scale=0.5, shift=0.8):
        super().__init__(game, path, pos, scale, shift)
        self.picked_up = False

    def update(self):
        super().update()
        self.check_pickup()

    def check_pickup(self):
        if math.hypot(self.game.player.x - self.x, self.game.player.y - self.y) < 0.5:
            if 'shotgun' not in self.game.weapon.unlocked_weapons:
                self.game.weapon.unlocked_weapons.append('shotgun')
                self.game.weapon.current_weapon = 'shotgun'
                self.game.weapon.load_weapon('shotgun')
            self.picked_up = True
            self.game.object_renderer.pickup_msg_text = "FUSIL A POMPE RECUPERE !"
            self.game.object_renderer.show_pickup_msg = True
            self.game.object_renderer.pickup_msg_time = pg.time.get_ticks()