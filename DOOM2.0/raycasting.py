import pygame as pg
import math
from settings import *


class RayCasting:
    def __init__(self, game):
        self.game = game
        self.ray_casting_result = []
        self.objects_to_render = []
        self.textures = self.game.object_renderer.wall_textures
        self._col_cache = {}

    def _get_col(self, texture_id, offset_x):
        key = (texture_id, offset_x)
        if key not in self._col_cache:
            self._col_cache[key] = self.textures[texture_id].subsurface(offset_x, 0, 1, TEXTURE_SIZE)
        return self._col_cache[key]

    def get_objects_to_render(self):
        self.objects_to_render.clear()
        append = self.objects_to_render.append
        screen_height = HEIGHT
        for ray, values in enumerate(self.ray_casting_result):
            depth, proj_height, texture, offset, hit_tile = values
            proj_height_int = int(proj_height)

            # Extraire une bande de 1 pixel de large (ultra-rapide à traiter pour Pygame)
            # au lieu d'une bande de SCALE pixels de large.
            offset_x = int(offset * (TEXTURE_SIZE - 1))
            x_pos = ray * SCALE

            # --- OMBRAGE DÉSACTIVÉ POUR DE MEILLEURES PERFORMANCES ---
            shade = 255

            if proj_height_int < screen_height:
                wall_column = self._get_col(texture, offset_x)
                wall_column = pg.transform.scale(wall_column, (SCALE, proj_height_int))
                if shade < 255:
                    wall_column.fill((shade, shade, shade), special_flags=pg.BLEND_RGB_MULT)
                wall_pos = (x_pos, HALF_HEIGHT - proj_height_int // 2)
            else:
                texture_height = int(TEXTURE_SIZE * screen_height / proj_height)
                y_start = max(0, HALF_TEXTURE_SIZE - texture_height // 2)
                texture_height = min(texture_height, TEXTURE_SIZE - y_start)
                if texture_height < 1:
                    continue
                wall_column = self.textures[texture].subsurface(offset_x, y_start, 1, texture_height)
                wall_column = pg.transform.scale(wall_column, (SCALE, screen_height))
                if shade < 255:
                    wall_column.fill((shade, shade, shade), special_flags=pg.BLEND_RGB_MULT)
                wall_pos = (x_pos, 0)

            append((depth, wall_column, wall_pos))

    def ray_cast(self):
        self.ray_casting_result.clear()
        texture_vert, texture_hor = 1, 1
        ox, oy = self.game.player.pos
        x_map, y_map = self.game.player.map_pos
        world_map = self.game.map.world_map
        player_angle = self.game.player.angle

        ray_angle = player_angle - HALF_FOV + 0.0001
        for ray in range(NUM_RAYS):
            sin_a = math.sin(ray_angle)
            cos_a = math.cos(ray_angle)

            # horizontals
            y_hor, dy = (y_map + 1, 1) if sin_a > 0 else (y_map - 1e-6, -1)

            depth_hor = (y_hor - oy) / sin_a
            x_hor = ox + depth_hor * cos_a

            delta_depth = dy / sin_a
            dx = delta_depth * cos_a

            for i in range(MAX_DEPTH):
                tile_hor = int(x_hor), int(y_hor)
                if tile_hor in world_map:
                    texture_hor = world_map[tile_hor]
                    break
                x_hor += dx
                y_hor += dy
                depth_hor += delta_depth

            # verticals
            x_vert, dx = (x_map + 1, 1) if cos_a > 0 else (x_map - 1e-6, -1)

            depth_vert = (x_vert - ox) / cos_a
            y_vert = oy + depth_vert * sin_a

            delta_depth = dx / cos_a
            dy = delta_depth * sin_a

            for i in range(MAX_DEPTH):
                tile_vert = int(x_vert), int(y_vert)
                if tile_vert in world_map:
                    texture_vert = world_map[tile_vert]
                    break
                x_vert += dx
                y_vert += dy
                depth_vert += delta_depth

            # depth, texture offset
            if depth_vert < depth_hor:
                depth, texture = depth_vert, texture_vert
                y_vert %= 1
                offset = y_vert if cos_a > 0 else (1 - y_vert)
                hit_tile = tile_vert
            else:
                depth, texture = depth_hor, texture_hor
                x_hor %= 1
                offset = (1 - x_hor) if sin_a > 0 else x_hor
                hit_tile = tile_hor

            # remove fishbowl effect
            depth *= math.cos(player_angle - ray_angle)

            # projection
            proj_height = SCREEN_DIST / (depth + 0.0001)

            # ray casting result
            self.ray_casting_result.append((depth, proj_height, texture, offset, hit_tile))

            ray_angle += DELTA_ANGLE

    def update(self):
        self.ray_cast()
        self.get_objects_to_render()