import pygame as pg
from sprite_object import *
from random import randint, random, uniform, choice
from collections import deque
import math


# --- PROJECTILE : boule de feu ---
class Fireball(AnimatedSprite):
    explosion_image_cache = None

    def __init__(self, game, pos, damage=12, path='resources/sprites/npc/mv/attack/1.png',
                 scale=0.4, shift=0.2, animation_time=100):
        super().__init__(game, path, pos, scale, shift, animation_time)
        self.speed = 0.0065  # cases / ms
        # visée légèrement anticipée sur le mouvement du joueur
        p = game.player
        self.target = p                       # (en coop : peut être le coéquipier)
        self.visual_only = False
        lead = math.hypot(p.x - pos[0], p.y - pos[1]) / (self.speed * 1000) * 0.5
        tx, ty = p.x + p.vx * lead * 1000, p.y + p.vy * lead * 1000
        self.angle = math.atan2(ty - pos[1], tx - pos[0])
        self.damage = damage
        self.emit_light = True
        self.hit = False
        if Fireball.explosion_image_cache is None:
            Fireball.explosion_image_cache = load_image('resources/sprites/npc/mv/attack/2.png')
        self.explosion_image = Fireball.explosion_image_cache
        self.expired = False
        self.timer = 0
        self.life = 0
        net = getattr(game, 'net', None)
        if net is not None and net.host_synced():
            net.send_fireball(self)

    def update(self):
        self.check_animation_time()
        if not self.hit:
            self.move()
            self.check_collision()
        else:
            self.timer += self.game.delta_time
            self.SPRITE_SCALE = 0.4 + self.timer / 400 * 0.4
            if self.timer > 400:
                self.expired = True
        self.get_sprite()

    def move(self):
        step = self.speed * self.game.delta_time
        self.x += math.cos(self.angle) * step
        self.y += math.sin(self.angle) * step
        self.life += self.game.delta_time
        if self.life > 6000:
            self.expired = True

    def check_collision(self):
        tgt = self.game.player if self.visual_only else self.target
        dist = math.hypot(tgt.x - self.x, tgt.y - self.y)
        if dist < 0.45 or (int(self.x), int(self.y)) in self.game.map.world_map:
            self.hit = True
            self.image = self.explosion_image
            if dist < 0.45 and not self.visual_only:
                tgt.get_damage(self.damage, source=(self.x, self.y))


# --- CLASSE DE BASE NPC ---
class NPC(AnimatedSprite):
    # caractéristiques par défaut (surchargées par les sous-classes)
    HEALTH = 75
    SPEED = 0.0017          # cases / ms
    ATTACK_DIST = (3, 6)
    DAMAGE = 7
    ACCURACY = 0.55
    COOLDOWN = 1500
    SOUND = 'zombie'
    STRAFE = False
    RADIUS = 0.28
    AMMO = {'pistolet': 10}
    GRENADE_CHANCE = 0.0
    AMMO_CHANCE = 0.33                  # probabilité qu'un corps porte des munitions
    KNOCKBACK = 1.0

    def __init__(self, game, path, pos, scale, shift, animation_time):
        super().__init__(game, path, pos, scale, shift, animation_time)
        self.attack_images = self.get_images(self.path + '/attack')
        self.death_images = self.get_images(self.path + '/death')
        self.idle_images = self.get_images(self.path + '/idle')
        self.pain_images = self.get_images(self.path + '/pain')
        self.walk_images = self.get_images(self.path + '/walk')
        diff = game.object_handler.diff if hasattr(game, 'object_handler') and game.object_handler else None
        self.diff = diff or {'npc_hp': 1.0, 'npc_dmg': 1.0}
        self.health = self.HEALTH * self.diff['npc_hp']
        self.max_health = self.health
        self.attack_dist = uniform(*self.ATTACK_DIST)
        self.speed = self.SPEED * uniform(0.9, 1.1)
        self.attack_damage = self.DAMAGE * self.diff['npc_dmg']
        self.alive = True
        self.pain = False
        self.alerted = False
        self.last_seen = -99999
        self.ray_cast_value = False
        self.frame_counter = 0
        self.last_attack_time = pg.time.get_ticks() + randint(0, 800)
        self.los_timer = randint(0, 200)  # étale les calculs sur plusieurs frames
        self.cached_los = False
        self.sound_played = False
        self.strafe_dir = choice((-1, 1))
        self.strafe_timer = 0
        self.death_time = 0
        self.gibbed = False
        self.trail_timer = 0
        self.loot = None          # munitions à récupérer sur le corps

    def update(self):
        self.check_animation_time()
        self.get_sprite()
        if self.visible and not self.gibbed:              # ombre au sol (relief 3D)
            from fx3d import shadow
            shadow(self.game, self.x, self.y, 0.32 * max(0.8, self.SPRITE_SCALE / 0.6), 120 if self.alive else 60)
        net = getattr(self.game, 'net', None)
        if net is not None and net.active:
            if net.client_synced() and net.client_npc_update(self):
                return                              # client : le monstre est piloté par l'hôte
            if net.role == 'host' and self.alive:
                d = net.remote_target_for(self)
                if d is not None:                   # le coéquipier est plus proche : il devient la cible
                    g = self.game
                    real_p, real_pf, real_d = g.player, g.pathfinding, self.dist
                    g.player, g.pathfinding, self.dist = net.proxy, net.remote_pathfinding(), d
                    try:
                        self.run_logic()
                    finally:
                        g.player, g.pathfinding = real_p, real_pf
                        self.dist = real_d
                    return
        self.run_logic()

    def animate(self, images):
        """(mémorise l'animation en cours : elle est envoyée au coéquipier)"""
        if images is self.walk_images:
            self.net_anim = 1
        elif images is self.attack_images:
            self.net_anim = 2
        elif images is self.pain_images:
            self.net_anim = 3
        else:
            self.net_anim = 0
        super().animate(images)

    # ------------------------------------------------------------------ IA
    def alert(self):
        if self.alive:
            self.alerted = True
            self.last_seen = pg.time.get_ticks()

    def run_logic(self):
        if not self.alive:
            self.animate_death()
            if self.loot and self.dist < 0.8:
                self.loot_corpse()
            return
        now = pg.time.get_ticks()
        if now - self.los_timer > 180:
            self.cached_los = self.ray_cast_player_npc()
            self.los_timer = now
        self.ray_cast_value = self.cached_los

        if self.ray_cast_value and (self.dist < 14 or self.alerted):
            if not self.alerted:
                self.alerted = True
            self.last_seen = now

        if self.pain:
            self.animate(self.pain_images)
            if self.animation_trigger:
                self.pain = False
            return

        if self.alerted:
            if not self.sound_played and self.dist < 16:
                getattr(self.game.sound, self.SOUND).play()
                self.sound_played = True
            if self.ray_cast_value and self.dist < self.attack_dist:
                self.animate(self.attack_images)
                self.attack()
                if self.STRAFE:
                    self.strafe()
            elif now - self.last_seen < 9000:
                self.animate(self.walk_images)
                self.movement()
            else:
                # a perdu la trace du joueur
                self.alerted = False
                self.sound_played = False
        else:
            self.animate(self.idle_images)

    def death_physics(self):
        """Le corps projeté par l'impact glisse sur le sol, rebondit un peu, laisse une traînée de sang."""
        v = getattr(self, 'death_v', None)
        if v is None or self.gibbed:
            return
        g = self.game
        dt = g.delta_time
        vx, vy, vz, z = v
        if abs(vx) + abs(vy) > 1e-5:
            nx, ny = self.x + vx * dt, self.y + vy * dt
            if self.check_wall(int(nx), int(self.y)):
                self.x = nx
            else:
                vx = -vx * 0.25
            if self.check_wall(int(self.x), int(ny)):
                self.y = ny
            else:
                vy = -vy * 0.25
            f = math.exp(-dt * (0.004 if z > 0.01 else 0.009))
            vx, vy = vx * f, vy * f
            if abs(vx) + abs(vy) > 0.0012 and random() < 0.25:
                g.object_handler.add_stain(self.x, self.y, 0.3)
        z += vz * dt
        vz -= 0.000018 * dt
        if z <= 0.0:
            if vz < -0.0012:                                # il retombe : poussière, petit rebond
                g.object_renderer.spawn_smoke(self.x, self.y, g.map.floor_at(self.x, self.y) + 0.03, 2,
                                              size=(0.1, 0.2), life=(500, 900), color=(110, 100, 90),
                                              rise=0.0002, spread=0.2)
            z, vz = 0.0, (-vz * 0.25 if vz < -0.0012 else 0.0)
        self.SPRITE_HEIGHT_SHIFT = self.death_shift - z / max(0.1, self.SPRITE_SCALE)
        self.death_v = (vx, vy, vz, z) if (abs(vx) + abs(vy) > 1e-5 or z > 0 or vz > 0) else None

    def start_death_physics(self, away, explosive):
        shot = getattr(self.game, 'last_shot', None)
        weapon = shot[1] if shot and pg.time.get_ticks() - shot[0] < 400 else None
        imp = 0.009 if explosive else {'shotgun': 0.0065 if self.dist < 3 else 0.004, 'sniper': 0.007,
                                       'plasma': 0.0045, 'mitrailleur': 0.003, 'pistolet': 0.0022}.get(weapon, 0.0025)
        imp *= self.KNOCKBACK / max(0.7, self.SPRITE_SCALE / 0.7)
        if imp <= 0:
            return
        self.death_shift = self.SPRITE_HEIGHT_SHIFT
        self.death_v = (math.cos(away) * imp, math.sin(away) * imp, imp * 0.45, 0.0)

    def animate_death(self):
        self.death_physics()
        if self.gibbed:
            return
        if self.game.global_trigger and self.frame_counter < len(self.death_images) - 1:
            self.death_images.rotate(-1)
            self.image = self.death_images[0]
            self.frame_counter += 1

    @property
    def map_pos(self):
        return int(self.x), int(self.y)

    def ray_cast_player_npc(self):
        if self.game.player.map_pos == self.map_pos:
            return True
        if self.dist > 22:
            return False
        ox, oy = self.game.player.pos
        dist = math.hypot(ox - self.x, oy - self.y)
        steps = int(dist / 0.25) + 1
        sx = (ox - self.x) / steps
        sy = (oy - self.y) / steps
        x, y = self.x, self.y
        wm = self.game.map.world_map
        for _ in range(steps):
            x += sx
            y += sy
            if (int(x), int(y)) in wm:
                return False
        return True

    BLOOD_Z = 0.5
    BLOOD_COLOR = (150, 0, 0)

    def take_damage(self, damage, explosive=False):
        if not self.alive:
            return
        net = getattr(self.game, 'net', None)
        if net is not None and net.client_synced() and not getattr(self, '_net_from_remote', False):
            net.send_hit(self, damage, explosive)
            if damage >= self.health:
                net.local_kill_t[id(self)] = pg.time.get_ticks()
        renderer = self.game.object_renderer
        p = self.game.player
        away = math.atan2(self.y - p.y, self.x - p.x)
        renderer.spawn_blood(self.x, self.y, self.BLOOD_Z, int(8 + damage / 5), away, self.BLOOD_COLOR)
        renderer.spawn_blood_mist(self.x, self.y, self.BLOOD_Z, 1 + int(damage / 40), self.BLOOD_COLOR)
        from sprite_object import BloodBurst
        bx, by = self.x - math.cos(away) * 0.35, self.y - math.sin(away) * 0.35     # devant le monstre
        self.game.object_handler.add_sprite(BloodBurst(self.game, (bx, by), self.BLOOD_Z + random() * 0.15,
                                                       big=damage > 60))
        self.game.sound.npc_pain.play()
        self.pain = True
        overkill = damage - self.health
        self.health -= damage
        self.alert()
        if self.health < 1:
            self.alive = False
            self.pain = False
            self.frame_counter = 0
            self.death_time = pg.time.get_ticks()
            self.game.sound.npc_death.play()
            gibbed = explosive or overkill > 45
            self.start_death_physics(away, explosive)
            if self.dist < 2.2:
                renderer.splatter(10 if gibbed else 5)
            k = self.game.object_handler.diff.get('ammo', 1.0)
            # tous les corps ne portent pas de munitions : environ 1 sur 3, et en petite quantité
            self.loot = {}
            if random() < self.AMMO_CHANCE * k:
                self.loot = {t: max(1, round(a * k * 0.55)) for t, a in self.AMMO.items()}
                if 'plasma' in self.game.weapon.unlocked_weapons:
                    self.loot['plasma'] = max(3, round((self.HEALTH / 18) * k))
                if 'mitrailleur' in self.game.weapon.unlocked_weapons and random() < 0.6:
                    self.loot['mitrailleur'] = max(8, round((self.HEALTH / 6) * k))
                if 'sniper' in self.game.weapon.unlocked_weapons and random() < 0.25:
                    self.loot['sniper'] = 2
            if random() < self.GRENADE_CHANCE * 0.6:              # certains portaient des grenades
                self.loot['grenade'] = 1
            if not self.loot:
                self.loot = None
            # gerbe de sang à la mort
            renderer.spawn_blood(self.x, self.y, self.BLOOD_Z, 34, away, self.BLOOD_COLOR)
            renderer.spawn_blood_mist(self.x, self.y, self.BLOOD_Z, 5, self.BLOOD_COLOR)
            from sprite_object import BloodBurst
            for _ in range(2):
                self.game.object_handler.add_sprite(BloodBurst(self.game, (self.x, self.y), self.BLOOD_Z, big=True))
            self.game.object_handler.on_npc_killed(self, gibbed)
            if gibbed:
                self.gib()
        elif random() < 0.5:
            # tache de sang au sol derrière la cible
            self.game.object_handler.add_stain(self.x + math.cos(away) * 0.4, self.y + math.sin(away) * 0.4)

    def loot_corpse(self):
        """Le joueur fouille le corps et récupère ses munitions."""
        p = self.game.player
        parts = []
        for t, a in self.loot.items():
            p.ammo[t] = p.ammo.get(t, 0) + a
            parts.append(f"+{a} {({'shotgun': 'CARTOUCHES', 'plasma': 'PLASMA', 'grenade': 'GRENADE(S)', 'mitrailleur': 'BALLES FA', 'sniper': 'BALLES SNIPER'}).get(t, 'BALLES')}")
        self.loot = None
        self.game.object_renderer.notify('FOUILLE : ' + '  '.join(parts), (255, 220, 90))
        self.game.sound.pickup.play()

    def gib(self):
        """Le corps explose en morceaux : il ne reste qu'un tas de chair et des débris."""
        if self.gibbed:
            return
        self.gibbed = True
        self.alive = False
        p = self.game.player
        away = math.atan2(self.y - p.y, self.x - p.x)
        self.game.object_renderer.spawn_gibs(self.x, self.y, self.BLOOD_Z, away, self.BLOOD_COLOR)
        self.game.sound.splat.play()
        self.game.sound.npc_death.play()
        self.image = proc_image('make_gib_pile', randint(0, 3))
        self.IMAGE_RATIO = self.image.get_width() / self.image.get_height()
        self.SPRITE_SCALE = 0.2
        self.SPRITE_HEIGHT_SHIFT = floor_shift(0.2)
        self.game.object_handler.scatter_chunks(self.x, self.y, away)
        if self.dist < 2.2:
            self.game.object_renderer.splatter(8)

    # ------------------------------------------------------------- déplacement
    def check_wall(self, x, y):
        gmap = self.game.map
        return not gmap.is_blocked(x, y) and gmap.can_step(self.map_pos, (x, y))

    def knockback(self, angle, dist):
        """Recul sous un impact lourd (fusil à pompe, plasma, couteau, souffle d'explosion)."""
        if not self.alive:
            return
        dist *= self.KNOCKBACK
        for _ in range(4):
            dx, dy = math.cos(angle) * dist / 4, math.sin(angle) * dist / 4
            if self.check_wall(int(self.x + dx), int(self.y)):
                self.x += dx
            if self.check_wall(int(self.x), int(self.y + dy)):
                self.y += dy

    def check_wall_collision(self, dx, dy):
        r = self.RADIUS
        oh = self.game.object_handler
        if dx:
            nx = self.x + dx
            edge = nx + (r if dx > 0 else -r)
            if self.check_wall(int(edge), int(self.y - r)) and self.check_wall(int(edge), int(self.y + r)) \
                    and not oh.obstacle_at(nx, self.y, r, self.x, self.y):
                self.x = nx
        if dy:
            ny = self.y + dy
            edge = ny + (r if dy > 0 else -r)
            if self.check_wall(int(self.x - r), int(edge)) and self.check_wall(int(self.x + r), int(edge)) \
                    and not oh.obstacle_at(self.x, ny, r, self.x, self.y):
                self.y = ny

    def separation(self):
        """Pousse légèrement les monstres pour qu'ils ne s'empilent pas."""
        sx = sy = 0.0
        for other in self.game.object_handler.npc_list:
            if other is self or not other.alive:
                continue
            ddx = self.x - other.x
            ddy = self.y - other.y
            d2 = ddx * ddx + ddy * ddy
            if 1e-6 < d2 < 0.5:
                d = math.sqrt(d2)
                sx += ddx / d * (0.7 - d)
                sy += ddy / d * (0.7 - d)
        return sx, sy

    def movement(self):
        step = self.speed * self.game.delta_time
        if self.health < self.max_health * 0.6:
            now = pg.time.get_ticks()
            if now - self.trail_timer > 220:      # le monstre blessé saigne en marchant
                self.trail_timer = now
                self.game.object_renderer.spawn_blood(self.x, self.y, self.BLOOD_Z * 0.7, 2, uniform(0, 6.28),
                                                      self.BLOOD_COLOR)
        next_pos = self.game.pathfinding.get_path(self.map_pos)
        if next_pos:
            tx, ty = next_pos[0] + 0.5, next_pos[1] + 0.5
            # si on voit le joueur et qu'il est proche, on fonce droit sur lui
            if self.ray_cast_value and self.dist < 2.5:
                tx, ty = self.game.player.x, self.game.player.y
            angle = math.atan2(ty - self.y, tx - self.x)
            sx, sy = self.separation()
            dx = math.cos(angle) * step + sx * step
            dy = math.sin(angle) * step + sy * step
            self.check_wall_collision(dx, dy)

    def strafe(self):
        now = pg.time.get_ticks()
        if now > self.strafe_timer:
            self.strafe_timer = now + randint(600, 1400)
            self.strafe_dir = choice((-1, 1, 0))
        if self.strafe_dir:
            angle = math.atan2(self.game.player.y - self.y, self.game.player.x - self.x) + self.strafe_dir * math.pi / 2
            step = self.speed * 0.6 * self.game.delta_time
            self.check_wall_collision(math.cos(angle) * step, math.sin(angle) * step)

    # ---------------------------------------------------------------- attaque
    def hit_chance(self):
        p = self.game.player
        chance = self.ACCURACY * max(0.25, 1.25 - self.dist / 10)
        if p.sprinting:
            chance *= 0.55
        elif p.moving:
            chance *= 0.8
        return chance

    def attack(self):
        now = pg.time.get_ticks()
        if self.animation_trigger and now - self.last_attack_time > self.COOLDOWN:
            self.last_attack_time = now
            self.shots = getattr(self, 'shots', 0) + 1
            self.do_attack()

    TRACER = False

    def muzzle_point(self):
        return (self.x, self.y, self.game.map.floor_at(self.x, self.y) + self.BLOOD_Z * 0.85)

    def do_attack(self):
        self.game.sound.npc_shot.play()
        hit = random() < self.hit_chance()
        if self.TRACER and self.dist < 24:                 # traçante jusqu'au joueur (ou à côté s'il est raté)
            g = self.game
            p = g.player
            sx, sy, sz = self.muzzle_point()
            ex, ey, ez = p.x, p.y, p.eye_z - 0.12
            if not hit:
                a = math.atan2(ey - sy, ex - sx) + math.pi / 2
                o = uniform(0.25, 0.6) * choice((-1, 1))
                ex, ey, ez = ex + math.cos(a) * o, ey + math.sin(a) * o, ez + uniform(-0.15, 0.25)
            g.fx3d.tracer((sx, sy, sz), (ex, ey, ez), (255, 200, 120), 90, 2)
        if hit:
            self.game.player.get_damage(self.attack_damage, source=(self.x, self.y))


# --- CLASSES SPÉCIFIQUES ---
class SoldierNPC(NPC):
    HEALTH = 75
    SPEED = 0.0017
    ATTACK_DIST = (3.5, 7)
    DAMAGE = 7
    ACCURACY = 0.5
    COOLDOWN = 1400
    SOUND = 'zombie'
    STRAFE = True
    LOOT = (('medkit_small', 0.12),)
    TRACER = True                       # ses balles laissent une traînée (comme dans l'arène)
    AMMO = {'pistolet': 12}
    GRENADE_CHANCE = 0.25

    def __init__(self, game, pos=(10.5, 5.5)):
        super().__init__(game, path='resources/sprites/npc/soldier/0.png', pos=pos, scale=0.8, shift=0.25,
                         animation_time=170)


class CacoDemonNPC(NPC):
    HEALTH = 130
    SPEED = 0.0024
    ATTACK_DIST = (1.1, 1.3)
    DAMAGE = 10
    ACCURACY = 0.85
    COOLDOWN = 750
    SOUND = 'caco'
    LOOT = (('medkit_small', 0.25),)
    AMMO = {'shotgun': 4, 'pistolet': 6}

    def __init__(self, game, pos=(10.5, 6.5)):
        super().__init__(game, path='resources/sprites/npc/caco_demon/0.png', pos=pos, scale=0.7, shift=0.27,
                         animation_time=200)

    def hit_chance(self):
        return self.ACCURACY  # corps à corps : on ne rate presque jamais


class CyberDemonNPC(NPC):
    TRACER = True
    HEALTH = 450
    SPEED = 0.0012
    ATTACK_DIST = (5, 8)
    DAMAGE = 18
    ACCURACY = 0.55
    COOLDOWN = 1100
    SOUND = 'cyber'
    STRAFE = True
    LOOT = (('medkit', 1.0), ('armor', 1.0))
    AMMO = {'shotgun': 12, 'pistolet': 24}
    GRENADE_CHANCE = 1.0
    KNOCKBACK = 0.25

    BLOOD_Z = 0.7

    def __init__(self, game, pos=(11.5, 6.0)):
        super().__init__(game, path='resources/sprites/npc/cyber_demon/0.png', pos=pos, scale=1.0, shift=0.04,
                         animation_time=210)


class MVNPC(NPC):
    HEALTH = 100
    SPEED = 0.002
    ATTACK_DIST = (5, 9)
    DAMAGE = 13
    COOLDOWN = 2300
    SOUND = 'mv'
    LOOT = (('medkit_small', 0.2),)
    AMMO = {'pistolet': 10, 'shotgun': 2}

    def __init__(self, game, pos=(12.5, 7.5)):
        super().__init__(game, path='resources/sprites/npc/mv/0.png', pos=pos, scale=0.8, shift=0.15,
                         animation_time=200)

    def do_attack(self):
        self.game.sound.feu.play()
        self.game.object_handler.add_sprite(Fireball(self.game, pos=(self.x, self.y), damage=self.attack_damage))


class EliteSoldierNPC(SoldierNPC):
    """Soldat d'élite : armure rouge, plus résistant, tire en rafales de 3."""
    HEALTH = 170
    SPEED = 0.0021
    DAMAGE = 6
    ACCURACY = 0.55
    COOLDOWN = 1600
    LOOT = (('armor', 0.25), ('medkit_small', 0.3))
    AMMO = {'pistolet': 18, 'shotgun': 4}
    GRENADE_CHANCE = 0.45
    _TINTED = {}

    def __init__(self, game, pos=(10.5, 5.5)):
        super().__init__(game, pos)
        for name in ('attack_images', 'death_images', 'idle_images', 'pain_images', 'walk_images', 'images'):
            setattr(self, name, deque(self.tint(img) for img in getattr(self, name)))
        self.image = self.idle_images[0]
        self.burst = 0
        self.burst_time = 0

    @classmethod
    def tint(cls, img):
        out = cls._TINTED.get(id(img))
        if out is None:
            out = img.copy()
            out.fill((255, 105, 95), special_flags=pg.BLEND_RGB_MULT)
            out.fill((45, 0, 0), special_flags=pg.BLEND_RGB_ADD)
            cls._TINTED[id(img)] = out
        return out

    def attack(self):
        now = pg.time.get_ticks()
        if self.burst and now - self.burst_time > 140:
            self.burst -= 1
            self.burst_time = now
            self.do_attack()
        elif self.animation_trigger and now - self.last_attack_time > self.COOLDOWN:
            self.last_attack_time = now
            self.burst = 2
            self.burst_time = now
            self.do_attack()


class BossNPC(CyberDemonNPC):
    """LE GARDIEN : colosse du vaisseau inconnu, protège le dernier coeur."""
    HEALTH = 1500
    SPEED = 0.0011
    DAMAGE = 22
    COOLDOWN = 900
    LOOT = (('medkit', 1.0), ('armor', 1.0))
    KNOCKBACK = 0.0
    _TINTED = {}

    def __init__(self, game, pos=(11.5, 6.0)):
        NPC.__init__(self, game, path='resources/sprites/npc/cyber_demon/0.png', pos=pos, scale=1.4, shift=-0.1,
                     animation_time=230)
        for name in ('attack_images', 'death_images', 'idle_images', 'pain_images', 'walk_images', 'images'):
            setattr(self, name, deque(self.tint(img) for img in getattr(self, name)))
        self.image = self.idle_images[0]

    @classmethod
    def tint(cls, img):
        out = cls._TINTED.get(id(img))
        if out is None:
            out = img.copy()
            out.fill((140, 255, 160), special_flags=pg.BLEND_RGB_MULT)
            out.fill((0, 30, 10), special_flags=pg.BLEND_RGB_ADD)
            cls._TINTED[id(img)] = out
        return out


class DevourerNPC(CyberDemonNPC):
    """LE DEVOREUR : boss final, colossal. Volées de boules de feu en éventail, piétinement qui fait trembler
    l'arène, invocations à 75 / 50 / 25 % de vie, enragé sous 40 %."""
    HEALTH = 5200
    SPEED = 0.0009
    ATTACK_DIST = (2.0, 16)
    DAMAGE = 14
    RADIUS = 0.62
    KNOCKBACK = 0.0
    AMMO_CHANCE = 1.0
    AMMO = {'plasma': 60, 'shotgun': 12}
    LOOT = (('medkit', 1.0), ('armor', 1.0))
    SCALE = 2.9
    _TINTED = {}
    _RAGE = {}

    def __init__(self, game, pos=(11.5, 6.0)):
        s = self.SCALE
        NPC.__init__(self, game, path='resources/sprites/npc/cyber_demon/0.png', pos=pos, scale=s,
                     shift=0.5 / s - 0.5, animation_time=260)
        self.base_imgs = {}
        for name in ('attack_images', 'death_images', 'idle_images', 'pain_images', 'walk_images', 'images'):
            setattr(self, name, deque(self.tint(img) for img in getattr(self, name)))
        self.image = self.idle_images[0]
        self.next_volley = pg.time.get_ticks() + 2500
        self.next_stomp = 0
        self.summoned = set()
        self.enraged = False
        self.roared = False
        self.death_fx = 0

    @classmethod
    def tint(cls, img, rage=False):
        cache = cls._RAGE if rage else cls._TINTED
        out = cache.get(id(img))
        if out is None:
            out = img.copy()
            if rage:
                out.fill((255, 120, 110), special_flags=pg.BLEND_RGB_MULT)
                out.fill((70, 0, 10), special_flags=pg.BLEND_RGB_ADD)
            else:
                out.fill((190, 120, 210), special_flags=pg.BLEND_RGB_MULT)
                out.fill((30, 0, 30), special_flags=pg.BLEND_RGB_ADD)
            cache[id(img)] = out
        return out

    def take_damage(self, damage, explosive=False):
        super().take_damage(damage * 0.85, explosive)
        self.pain = False                               # trop massif pour broncher
        g = self.game
        frac = self.health / self.max_health
        for th in (0.75, 0.5, 0.25):                     # invocations
            if frac < th and th not in self.summoned and self.alive:
                self.summoned.add(th)
                self.summon(3 if th > 0.3 else 5)
        if frac < 0.4 and not self.enraged and self.alive:
            self.enraged = True
            self.speed *= 1.6
            for name in ('attack_images', 'idle_images', 'walk_images'):
                setattr(self, name, deque(self.tint(img, rage=True) for img in getattr(self, name)))
            g.object_renderer.notify("LE DEVOREUR ENTRE EN RAGE !", (255, 60, 40), big=True)
            if getattr(g.sound, 'boss_roar', None):
                g.sound.boss_roar.play()
            g.raycasting.add_shake(16)
        if not self.alive and not self.death_fx:
            self.death_fx = pg.time.get_ticks()
            if getattr(g.sound, 'boss_roar', None):
                g.sound.boss_roar.play()

    def summon(self, n):
        g = self.game
        oh = g.object_handler
        g.object_renderer.notify("IL APPELLE SES ENFANTS...", (255, 120, 90), big=True)
        if getattr(g.sound, 'boss_roar', None):
            g.sound.boss_roar.play()
        g.raycasting.add_shake(10)
        for i in range(n):
            a = i / n * math.tau + random()
            x, y = self.x + math.cos(a) * 2.2, self.y + math.sin(a) * 2.2
            if g.map.is_blocked(int(x), int(y)):
                continue
            kind = choice(('caco', 'mv', 'caco', 'soldier'))
            npc = NPC_TYPES[kind](g, pos=(x, y))
            npc.alerted = True
            oh.add_npc(npc)
            g.object_renderer.spawn_blood(x, y, 0.3, 20, a, (120, 0, 20))

    def run_logic(self):
        g = self.game
        if not self.alive:
            if self.death_fx and pg.time.get_ticks() - self.death_fx < 2600 and randint(0, 3) == 0:
                g.object_handler.explode(self.x + uniform(-1, 1), self.y + uniform(-1, 1), radius=0.1, damage=0)
                g.object_renderer.spawn_gibs(self.x, self.y, 1.2, uniform(0, 6.28), (120, 0, 20))
            return super().run_logic()
        if not self.roared and self.dist < 18:
            self.roared = True
            self.alerted = True
            if getattr(g.sound, 'boss_roar', None):
                g.sound.boss_roar.play()
            g.raycasting.add_shake(14)
        super().run_logic()

    def attack(self):
        g = self.game
        now = pg.time.get_ticks()
        p = g.player
        if self.dist < 2.4 and now > self.next_stomp:          # piétinement
            self.next_stomp = now + 1600
            g.raycasting.add_shake(16)
            g.sound.boom.play()
            g.object_renderer.spawn_smoke(self.x, self.y, 0.05, 8, size=(0.4, 0.8), life=(900, 1600),
                                          color=(90, 70, 60), rise=0.0004, spread=0.8)
            p.get_damage(22 * self.diff['npc_dmg'], source=(self.x, self.y))
            return
        if now > self.next_volley:                             # volée de boules de feu en éventail
            self.next_volley = now + (1300 if self.enraged else 2100)
            g.sound.feu.play()
            n = 7 if self.enraged else 5
            for i in range(n):
                fb = Fireball(g, pos=(self.x, self.y), damage=self.attack_damage)
                fb.angle += (i - (n - 1) / 2) * 0.16
                fb.speed *= 0.85
                fb.SPRITE_SCALE *= 1.4
                g.object_handler.add_sprite(fb)


NPC_TYPES = {'soldier': SoldierNPC, 'caco': CacoDemonNPC, 'cyber': CyberDemonNPC, 'mv': MVNPC,
             'elite': EliteSoldierNPC, 'boss': BossNPC, 'devoreur': DevourerNPC}
