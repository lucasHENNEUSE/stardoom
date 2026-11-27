from settings import *
from map import LEVER_OFF, LEVER_ON, DOOR, GATE, FINAL_SWITCH, LINK_TILES, SHIP_RAMP
import pygame as pg
import math
import random

FORWARD_KEYS = (pg.K_z, pg.K_w, pg.K_UP)
BACK_KEYS = (pg.K_s, pg.K_DOWN)
LEFT_KEYS = (pg.K_q, pg.K_a)
RIGHT_KEYS = (pg.K_d,)
SPRINT_KEYS = (pg.K_LSHIFT, pg.K_RSHIFT)


class Player:
    def __init__(self, game):
        self.game = game
        self.x, self.y = PLAYER_POS
        self.angle = PLAYER_ANGLE
        self.pitch = 0.0
        self.recoil = 0.0
        self.z = 0.0              # hauteur du sol sous les pieds (lissée : escaliers en douceur)
        self.toxic_timer = 0
        self.in_liquid = False
        self.flashlight = False
        self._last_step = 0
        self.vx = self.vy = 0.0
        self.max_health = PLAYER_MAX_HEALTH
        self.health = self.max_health
        self.armor = 0
        self.shot = False
        # souris
        self._mprev = None
        self._warp_pending = False
        self._warp_from = (0, 0)
        self._warp_target = (HALF_WIDTH, HALF_HEIGHT)
        self._warp_scale = [1.0, 1.0]
        self._warp_ok = 0
        self._warp_fail = 0
        self._last_motion = 0
        self._edge_dir = 0
        self.warp_broken = False
        self.rel = 0
        self.moving = False
        self.sprinting = False
        self.ammo = {'shotgun': 0, 'pistolet': 48, 'plasma': 0, 'grenade': 2, 'extincteur': 0,
                     'mitrailleur': 0, 'sniper': 0}
        self.bloom = 0.0                # fusil d'assaut : la dispersion grandit en tir continu
        self.last_shot = -9999
        self.next_throw = 0
        self.next_melee = 0
        self.ads = 0.0                  # visée (0 = hanche, 1 = à l'oeil)
        self.has_key = False
        self.talked_to_doctor = False
        self.last_damage_time = -99999
        self.regen_timer = 0
        self.burn_timer = 0
        self.step_phase = 0.0
        self.interact_target = None

    # ----------------------------------------------------------------- santé
    def recover_health(self):
        if getattr(self.game, 'arena', None) is not None:
            return                                  # arène : pas de régénération
        cap = self.game.object_handler.diff['regen_cap']
        now = pg.time.get_ticks()
        if self.health < cap and now - self.last_damage_time > 4000 and now - self.regen_timer > 500:
            self.regen_timer = now
            self.health += 1

    def get_damage(self, damage, source=None):
        if self.health <= 0 or self.game.victory:
            return
        damage = max(1, int(round(damage)))
        if self.armor > 0:
            absorbed = min(self.armor, damage // 2)
            self.armor -= absorbed
            damage -= absorbed
        self.health -= damage
        self.last_damage_time = pg.time.get_ticks()
        self.game.object_renderer.on_damage(damage, source)
        self.game.sound.player_pain.play()
        self.game.raycasting.add_shake(4 + damage * 0.6)
        if self.health < 1:
            self.health = 0
            self.game.on_player_death()

    # ------------------------------------------------------------------- tir
    def single_fire_event(self, event):
        if event.type == pg.MOUSEBUTTONDOWN:
            if event.button == 1:
                self.fire()
            # (clic droit maintenu = viser ; l'interaction se fait avec E ou F)
        if event.type == pg.KEYDOWN:
            if event.key in SPRINT_KEYS and self.game.options['sprint_toggle'] == 'BASCULER':
                self.sprint_latched = not getattr(self, 'sprint_latched', False)
            if event.key == pg.K_SPACE:
                self.jump()
            if event.key in (pg.K_e, pg.K_f):
                self.interact()
            if event.key == pg.K_g:
                self.throw_grenade()
            if event.key == pg.K_v:
                self.melee()
            if event.key == pg.K_l:
                self.flashlight = not self.flashlight
                snd = getattr(self.game.sound, 'mag_click', None) or self.game.sound.clunk
                snd.play()
                self.game.object_renderer.notify('LAMPE ' + ('ALLUMEE' if self.flashlight else 'ETEINTE'),
                                                 (120, 220, 255))

    def find_target(self, spread_px):
        best = None
        best_d = 1e9
        oh = self.game.object_handler
        corpse = None
        corpse_d = 1e9
        for npc in oh.npc_list + oh.barrels:
            if not npc.visible or npc.screen_rect is None:
                continue
            if not npc.alive and (getattr(npc, 'gibbed', True) or npc.dist > 9):
                continue
            # visée précise : le viseur (centre de l'écran) doit être SUR le monstre
            rx, ry, rw, rh = npc.screen_rect
            half = max(rw * 0.3, spread_px)
            tol = spread_px * 0.5
            if abs(npc.screen_x - HALF_WIDTH) > half:
                continue
            top = ry + rh * (0.1 if npc.alive else 0.55)   # un cadavre est au sol
            if not (top - tol <= HALF_HEIGHT <= ry + rh + tol):
                continue
            if npc.alive:
                if npc.dist < best_d and npc.ray_cast_player_npc():
                    best, best_d = npc, npc.dist
            elif npc.dist < corpse_d and npc.ray_cast_player_npc():
                corpse, corpse_d = npc, npc.dist
        if best is None or (corpse is not None and corpse_d < best_d):
            return best if corpse is None else corpse
        return best

    def fire(self):
        weapon = self.game.weapon
        if weapon.reloading or self.health <= 0:
            return
        ar = getattr(self.game, 'arena', None)
        if ar is not None and ar.knife_only():           # course aux armes, dernier palier : couteau
            self.melee()
            return
        current = weapon.current_weapon
        if getattr(self.game, 'holo', None) and self.game.holo.visible:
            return                                  # la main tient la montre
        if current == 'extincteur':
            self.spray()
            return
        if current == 'plasma' and weapon.overheated:
            return                              # bobines en surchauffe : impossible de tirer
        if self.ammo.get(current, 0) <= 0:
            if weapon.auto_switch():
                return
            self.game.object_renderer.notify("PLUS DE MUNITIONS !", (255, 80, 80))
            weapon.reloading = True  # évite de spammer le message
            weapon.dry_fire()
            return
        self.ammo[current] -= 1
        net = getattr(self.game, 'net', None)
        if net is not None:
            net.fire_count += 1                     # (le coéquipier entend le tir et voit l'éclair)
        now = pg.time.get_ticks()
        snd = self.game.sound
        if current == 'pistolet':
            self.game.sound.tir_pistolet.play()
        elif current == 'mitrailleur':
            if getattr(snd, 'rifle_shots', None):
                random.choice(snd.rifle_shots).play()
            # recul réel : la visée monte et dévie un peu à chaque balle (rafale = contrôler la souris)
            self.pitch = min(MAX_PITCH, self.pitch + 2.2 + self.bloom * 0.05)
            self.angle = (self.angle + random.uniform(-0.006, 0.006) * (1 + self.bloom / 20)) % math.tau
            self.bloom = min(26.0, (self.bloom if now - self.last_shot < 260 else 0.0) + 3.2)
        elif current == 'sniper':
            if getattr(snd, 'sniper_shot', None):
                snd.sniper_shot.play()
            self.pitch = min(MAX_PITCH, self.pitch + 9)
            self.angle = (self.angle + random.uniform(-0.01, 0.01)) % math.tau
        elif current == 'plasma':
            snd = self.game.sound
            random.choice(getattr(snd, 'plasma_shots', [snd.plasma])).play()
            weapon.add_heat()
        else:
            self.game.sound.shotgun.play()
        self.shot = True
        weapon.start_shot()
        rc = self.game.raycasting
        rc.flash = {'shotgun': 0.45, 'plasma': 0.38, 'mitrailleur': 0.3, 'sniper': 0.6}.get(current, 0.3)
        rc.add_shake({'shotgun': 6, 'plasma': 3.5, 'mitrailleur': 2.4, 'sniper': 9}.get(current, 2.5))
        self.recoil += {'shotgun': 14, 'plasma': 4, 'mitrailleur': 3.5, 'sniper': 26}.get(current, 5)  # recul visuel
        self.last_shot = now

        spread = {'shotgun': 46, 'plasma': 22, 'mitrailleur': 12 + self.bloom, 'sniper': 90}.get(current, 10)
        spread *= 1 - 0.65 * self.ads                       # en visée : tir bien plus précis
        scope = getattr(self.game, 'scope', None)
        if current == 'sniper' and scope is not None and scope.level > 0.9:
            spread = 1 + (14 if self.moving else 0) + scope.sway_amount() * 6   # dans la lunette : précis
        if current == 'sniper' and scope is not None:
            scope.on_shot()
        if getattr(self.game, 'arena', None) is not None:   # arène : on vise les autres joueurs et les bots
            self.game.arena.player_shot(current, spread, weapon.damage)
            return
        target = self.find_target(spread)
        if target:
            if current == 'shotgun':
                fall = max(0.35, min(1.0, 1.0 - (target.dist - 2.0) / 9.0))
                dmg = weapon.damage * fall * random.uniform(0.9, 1.1)
            else:
                dmg = weapon.damage * random.uniform(0.88, 1.12)
            is_npc = hasattr(target, 'attack_dist')
            if is_npc and not target.alive:
                target.gib()          # on déchiquette le cadavre
            else:
                headshot = False
                if is_npc and target.screen_rect:
                    rx, ry, rw, rh = target.screen_rect
                    headshot = HALF_HEIGHT < ry + rh * 0.32        # viseur sur le haut du corps
                if headshot:
                    dmg *= 2.2
                if is_npc and current == 'shotgun' and target.dist < 2.3:
                    dmg = max(dmg, target.health + 60)               # bout portant : déchiqueté
                self.game.last_shot = (pg.time.get_ticks(), current, headshot, (self.x, self.y))
                if is_npc and target.alive:                          # chiffre de dégâts en 3D (comme dans l'arène)
                    tz = self.game.map.floor_at(target.x, target.y) + (0.62 if headshot else 0.45)
                    self.game.fx3d.number(target.x, target.y, tz, int(min(dmg, target.health + 0.5)),
                                          (255, 70, 50) if headshot else (255, 230, 90), big=headshot)
                target.take_damage(dmg)
                if is_npc and current in ('shotgun', 'plasma', 'sniper'):   # impact lourd : le monstre recule
                    target.knockback(math.atan2(target.y - self.y, target.x - self.x),
                                     {'shotgun': 0.32, 'sniper': 0.45}.get(current, 0.18))
                if is_npc:
                    rnd = self.game.object_renderer
                    away = math.atan2(target.y - self.y, target.x - self.x)
                    if headshot:
                        rnd.spawn_blood(target.x, target.y, target.BLOOD_Z + 0.25, 30, away, target.BLOOD_COLOR)
                        if not target.alive:
                            rnd.notify('TETE EXPLOSEE !', (255, 50, 40), big=True)
                            rnd.spawn_gibs(target.x, target.y, target.BLOOD_Z + 0.3, away, target.BLOOD_COLOR)
                    if random.random() < 0.45:     # le sang éclabousse le mur derrière
                        for d in (0.7, 1.2):
                            cell = (int(target.x + math.cos(away) * d), int(target.y + math.sin(away) * d))
                            if cell in self.game.map.world_map:
                                self.game.map.bloody_wall(cell)
                                break
            if hasattr(target, 'attack_dist'):
                self.game.object_renderer.hitmarker(not target.alive)
            tz = self.game.map.floor_at(target.x, target.y) + 0.38
            self.shot_tracers(current, (target.x, target.y, tz))
            self.game.fx3d.impact(target.x, target.y, tz, (200, 40, 30), 4)
        else:
            self.wall_impact()
        self.game.object_handler.alert_noise(13)

    def throw_grenade(self):
        """Lance une grenade en cloche (G). Elle rebondit, puis explose (1,8 s ou au contact)."""
        from sprite_object import Grenade
        now = pg.time.get_ticks()
        game = self.game
        if now < self.next_throw or self.health <= 0:
            return
        if self.ammo.get('grenade', 0) <= 0:
            game.object_renderer.notify("PLUS DE GRENADES", (255, 120, 80))
            self.next_throw = now + 400
            return
        self.ammo['grenade'] -= 1
        self.next_throw = now + 750
        sx = self.x + math.cos(self.angle) * 0.35
        sy = self.y + math.sin(self.angle) * 0.35
        if game.map.is_blocked(int(sx), int(sy)):
            sx, sy = self.x, self.y
        game.object_handler.add_sprite(Grenade(game, (sx, sy), self.angle, self.pitch, (self.vx, self.vy)))
        if getattr(game.sound, 'throw', None):
            game.sound.throw.play()
        game.weapon.throw_time = now                        # le bras passe devant l'arme

    def melee(self):
        """Coup de couteau (V) : court, puissant, triplé sur un ennemi qui ne t'a pas repéré."""
        now = pg.time.get_ticks()
        game = self.game
        if now < self.next_melee or self.health <= 0:
            return
        self.next_melee = now + 520
        game.weapon.melee_time = now
        snd = game.sound
        if getattr(snd, 'slash', None):
            snd.slash.play()
        if getattr(game, 'arena', None) is not None:
            game.arena.player_melee()
            return
        best = None
        for n in game.object_handler.npc_list:
            if not n.alive:
                continue
            d = math.hypot(n.x - self.x, n.y - self.y)
            diff = (math.atan2(n.y - self.y, n.x - self.x) - self.angle + math.pi) % math.tau - math.pi
            if d < 1.55 and abs(diff) < 0.6 and (best is None or d < best[0]) and n.ray_cast_player_npc():
                best = (d, n)
        if best is None:
            return
        n = best[1]
        sneak = not n.alerted
        dmg = 55 * (3 if sneak else 1)
        game.last_shot = (now, 'couteau', False, (self.x, self.y))
        n.take_damage(dmg)
        n.knockback(math.atan2(n.y - self.y, n.x - self.x), 0.35)
        game.raycasting.add_shake(4)
        if getattr(snd, 'stab', None):
            snd.stab.play()
        game.object_renderer.hitmarker(not n.alive)
        if sneak:
            game.object_renderer.notify("EXECUTION SILENCIEUSE", (255, 60, 50), big=True)
        game.object_handler.alert_noise(4)

    def shot_tracers(self, current, end):
        """Traçantes 3D du tir (comme dans l'arène) : du canon jusqu'à l'impact ; gerbe de plombs au pompe."""
        fx = self.game.fx3d
        a = self.angle
        sx = self.x + math.cos(a) * 0.32 + math.cos(a + math.pi / 2) * 0.09
        sy = self.y + math.sin(a) * 0.32 + math.sin(a + math.pi / 2) * 0.09
        sz = self.eye_z - 0.11
        col = {'plasma': (110, 200, 255), 'sniper': (255, 240, 210)}.get(current, (255, 220, 140))
        life = {'sniper': 260, 'plasma': 140}.get(current, 100)
        fx.tracer((sx, sy, sz), end, col, life, 3 if current == 'sniper' else 2)
        if current == 'shotgun':
            d = math.hypot(end[0] - self.x, end[1] - self.y)
            for _ in range(4):
                b = a + random.uniform(-0.06, 0.06)
                fx.tracer((sx, sy, sz), (self.x + math.cos(b) * d, self.y + math.sin(b) * d, end[2] + random.uniform(-0.12, 0.12)),
                          col, 80, 1)

    def wall_impact(self):
        """Étincelles et poussière là où la balle touche le mur visé."""
        rc = self.game.raycasting
        if not rc.ray_casting_result:
            return
        depth = rc.ray_casting_result[HALF_NUM_RAYS][0]
        if depth > 18:
            d = 18.0                                        # trop loin : la traçante se perd au loin
            self.shot_tracers(self.game.weapon.current_weapon,
                              (self.x + math.cos(self.angle) * d, self.y + math.sin(self.angle) * d,
                               self.eye_z + (self.pitch + self.recoil) * d / SCREEN_DIST))
            return
        d = depth * 0.97
        x = self.x + math.cos(self.angle) * d
        y = self.y + math.sin(self.angle) * d
        z = 0.5 + (self.pitch + self.recoil) * depth / SCREEN_DIST
        z = max(0.05, min(1.5, z + self.z - self.game.map.floor_at(x, y)))
        blue = self.game.weapon.current_weapon == 'plasma'
        self.game.object_renderer.spawn_sparks(x, y, z, self.angle + math.pi, blue=blue)
        wz = self.game.map.floor_at(x, y) + z
        self.shot_tracers(self.game.weapon.current_weapon, (x, y, wz))
        self.game.fx3d.impact(x, y, wz, (150, 200, 255) if blue else (255, 210, 120), 6)
        # l'impact reste marqué sur le mur (trou de balle / brûlure de plasma)
        from sprite_object import BulletHole
        oh = self.game.object_handler
        cur = self.game.weapon.current_weapon
        hits = [(HALF_NUM_RAYS, 0.0)]
        if cur == 'shotgun':                            # plombs : plusieurs impacts groupés
            hits += [(HALF_NUM_RAYS + random.randint(-14, 14), random.uniform(-0.12, 0.12)) for _ in range(5)]
        for col, dz in hits:
            col = max(0, min(len(rc.ray_casting_result) - 1, col))
            dep = rc.ray_casting_result[col][0]
            if dep > 18:
                continue
            ang = self.angle + (col - HALF_NUM_RAYS) * DELTA_ANGLE
            dd = dep / max(0.2, math.cos(ang - self.angle)) - 0.035
            hx, hy = self.x + math.cos(ang) * dd, self.y + math.sin(ang) * dd
            hz = 0.5 + (self.pitch + self.recoil) * dep / SCREEN_DIST
            hz = max(0.04, min(1.4, hz + self.z - self.game.map.floor_at(hx, hy) + dz))
            oh.add_hole(BulletHole(self.game, (hx, hy), hz, 'plasma' if blue else 'bullet'))

    # ------------------------------------------------------------ interaction
    def ray_target(self, max_dist=INTERACT_DIST):
        cos_a, sin_a = math.cos(self.angle), math.sin(self.angle)
        wm = self.game.map.world_map
        d = 0.05
        while d <= max_dist:
            cell = (int(self.x + cos_a * d), int(self.y + sin_a * d))
            if cell in wm:
                return cell, wm[cell]
            d += 0.05
        return None, None

    def elevator_locked(self, pos):
        el = self.game.map.cfg.get('elevator')
        if not el or tuple(el['door']) != pos:
            return False
        return not all('m:' + n in self.game.map.progress for n in el['needs'])

    def spray(self):
        """Extincteur : jet épais de poudre blanche ; il étouffe les flammes qu'on vise (environ 1,2 s par case)."""
        g = self.game
        w = g.weapon
        dt = g.delta_time
        if self.ammo.get('extincteur', 0) <= 0:
            if pg.time.get_ticks() - getattr(self, '_empty_msg', 0) > 1500:
                self._empty_msg = pg.time.get_ticks()
                g.object_renderer.notify("EXTINCTEUR VIDE : IL SE REPRESSURISE...", (255, 160, 90))
            return
        now = pg.time.get_ticks()
        if now >= w.spraying_until and getattr(g.sound, 'ext_start', None):
            g.sound.ext_start.play()
        w.spraying_until = now + 120
        self.ammo['extincteur'] = max(0.0, self.ammo['extincteur'] - dt * 0.012)
        r = g.object_renderer
        ca, sa = math.cos(self.angle), math.sin(self.angle)
        z0 = 0.42 + self.pitch * 0.0016
        for _ in range(4):                                   # nuage blanc épais projeté vers l'avant
            sp = random.uniform(0.003, 0.006)
            a = self.angle + random.uniform(-0.16, 0.16)
            r._add(self.x + ca * 0.45, self.y + sa * 0.45, z0 + random.uniform(-0.05, 0.05),
                   math.cos(a) * sp, math.sin(a) * sp, random.uniform(-0.0002, 0.0005),
                   random.uniform(1200, 2000), random.uniform(0.3, 0.55), random.choice(
                       [(238, 240, 244), (225, 228, 234), (250, 250, 252)]), 'puff')
        gm = g.map
        for cell in list(gm.fire_cells):                     # flammes touchées par le jet
            fx, fy = cell[0] + 0.5, cell[1] + 0.5
            d = math.hypot(fx - self.x, fy - self.y)
            diff = abs((math.atan2(fy - self.y, fx - self.x) - self.angle + math.pi) % math.tau - math.pi)
            if d < 3.6 and diff < 0.22 + 0.45 / max(d, 0.6):
                gm.fire_hp[cell] = gm.fire_hp.get(cell, 0) + dt
                if random.random() < 0.3:
                    r.spawn_smoke(fx, fy, 0.2, 1, size=(0.3, 0.5), life=(900, 1500), color=(230, 232, 236),
                                  rise=0.0008, spread=0.3)
                if gm.fire_hp[cell] > 1200 and gm.extinguish_cell(cell):
                    if getattr(g.sound, 'fire_out', None):
                        g.sound.fire_out.play()
                    if not any(gm.fire_cells.get(c) for c in gm.fire_cells):
                        r.notify("FEU ETEINT !", (150, 220, 255))

    def update_ads(self):
        """(Mode visée au clic droit retiré à la demande du joueur.)"""
        self.ads = 0.0
        return
        g = self.game
        w = g.weapon
        now = pg.time.get_ticks()
        want = (pg.mouse.get_pressed()[2] and g.mouse_captured and w.switch_state is None and self.health > 0
                and w.current_weapon != 'extincteur' and not (getattr(g, 'holo', None) and g.holo.visible)
                and now >= w.welding_until and now >= w.placing_until and not self.sprinting)
        self.ads += ((1.0 if want else 0.0) - self.ads) * min(1.0, g.delta_time * 0.012)
        if self.ads < 0.01:
            self.ads = 0.0

    def update_valve(self):
        """Vanne rouillée : maintenir E pour forcer le volant ; l'eau jaillit du tuyau au-dessus du feu."""
        game = self.game
        gmap = game.map
        pos, tile = self.ray_target()
        snd = game.sound
        turning = tile == 120 and pg.key.get_pressed()[pg.K_e] and self.health > 0
        ch = getattr(self, '_crank_ch', None)
        if not turning:
            gmap.active_valve = None
            if ch:
                ch.fadeout(200)
                self._crank_ch = None
            if tile == 120:
                pct = int(gmap.valve_prog.get(pos, 0.0) * 100)
                game.object_renderer.prompt = "[MAINTIENS E]  TOURNER LA VANNE ROUILLEE" + (f"  ({pct}%)" if pct else "")
            return
        gmap.active_valve = pos
        prog = gmap.valve_prog.get(pos, 0.0) + game.delta_time / 3200
        gmap.valve_prog[pos] = prog
        game.object_renderer.action_progress = ("LE VOLANT GRIPPE CEDE PEU A PEU...", min(1.0, prog))
        game.object_renderer.prompt = None
        if ch is None or not ch.get_busy():
            crank = getattr(snd, 'crank', None)
            self._crank_ch = crank.play(-1) if crank is not None else None
        if random.random() < 0.05:
            game.raycasting.add_shake(1.2)
        if prog >= 1.0:
            gmap.active_valve = None
            if self._crank_ch:
                self._crank_ch.fadeout(150)
                self._crank_ch = None
            group = gmap.levers.get(pos)
            cells = [c for c, g in gmap.fire_cells.items() if g == group]
            gmap.activate_lever(pos)
            gmap.world_map[pos] = 121
            gmap.version += 1
            snd.clunk.play()
            from sprite_object import WaterStream
            for (x, y) in cells:                                     # l'eau jaillit du tuyau au-dessus du feu
                game.object_handler.add_sprite(WaterStream(game, (x + 0.5, y + 0.5)))
            gush = getattr(snd, 'water_gush', None)
            if gush is not None and cells:
                gush.play()
            game.object_renderer.notify("L'EAU JAILLIT : LES FLAMMES S'ETEIGNENT !", (120, 200, 255))

    def nearest_hostage(self, max_dist=2.0):
        best = None
        for h in self.game.object_handler.hostages:
            d = math.hypot(self.x - h.x, self.y - h.y)
            if not h.freed and d < max_dist and (best is None or d < best[0]):
                best = (d, h)
        return best[1] if best else None

    def doctor_in_reach(self):
        doc = self.game.object_handler.doctor
        if self.game.current_level == 1 and doc:
            return math.hypot(self.x - doc.x, self.y - doc.y) < 2.2
        return False

    def interact(self):
        game = self.game
        if getattr(game, 'arena', None) is not None:
            return                                  # arène : ni escaliers, ni leviers, ni missions
        if getattr(game, 'driving', None):              # au volant : E = descendre
            game.driving.exit()
            return
        if getattr(game, 'passenger', None):            # passager (coop) : E = descendre
            game.leave_passenger()
            return
        jeep = getattr(game.object_handler, 'jeep', None)
        if jeep and math.hypot(self.x - jeep.x, self.y - jeep.y) < 2.2:
            jeep.enter()
            return
        renderer = game.object_renderer
        if self.doctor_in_reach():
            game.sound.door.play()
            game.dialogue_active = True
            self.talked_to_doctor = True
            renderer.start_dialogue()
            return

        hostage = self.nearest_hostage()
        if hostage:
            game.try_rescue(hostage)
            return
        ship = game.object_handler.ship
        if ship and ship.near_ramp():
            if ship.is_open:
                game.board_ship()
            else:
                game.object_renderer.notify("VAISSEAU VERROUILLE : ACTIVE LA TOUR DE CONTROLE", (255, 120, 80))
            return
        pos, tile = self.ray_target()
        if pos is None:
            return
        gmap = game.map
        if tile == SHIP_RAMP:
            game.board_ship()
            return
        if tile in (99, 133) and game.map.cfg.get('elevators') and game.start_ride(pos):   # boutons de la cabine
            return
        if tile == LEVER_OFF:
            res = gmap.activate_lever(pos)
            game.sound.clunk.play()
            game.raycasting.add_shake(3)
            if res and res['gate']:
                game.sound.door.play()
                renderer.notify("UNE HERSE S'OUVRE QUELQUE PART...", (255, 210, 90))
            if res and res['fire']:
                game.sound.hiss.play()
                renderer.notify("LES FLAMMES S'ETEIGNENT !", (120, 200, 255))
        elif tile == LEVER_ON:
            renderer.notify("LEVIER DEJA ACTIVE", (180, 180, 180))
        elif tile == GATE:
            renderer.notify("HERSE FERMEE : TROUVE LE LEVIER", (255, 120, 80))
        elif tile == 122:
            game.reveal_secret(pos)
        elif tile == DOOR and self.elevator_locked(pos):
            game.sound.player_pain.play()
            renderer.notify("ASCENSEUR HORS TENSION : SAUVE LES MINEURS ET RAPPORTE LES CELLULES", (255, 120, 80))
        elif tile == DOOR and game.airlocks.door_request(pos):         # portes du sas de décompression
            pass
        elif tile == DOOR:
            if pos in gmap.locked_doors and not self.has_key:
                game.sound.player_pain.play()
                renderer.notify("PORTE VERROUILLEE : IL FAUT LA CARTE D'ACCES", (255, 70, 70))
            elif gmap.open_door(pos):
                game.sound.door.play()
        elif tile in LINK_TILES and pos in gmap.links:
            game.use_link(pos)
        elif tile == FINAL_SWITCH and gmap.cfg.get('exit_switch'):    # bouton de fin des niveaux à missions
            ms = game.missions
            m = next((q for q in gmap.cfg['missions'] if q['id'] == 'sortie'), None)
            if 's:exit' in gmap.progress:
                return
            if m and ms.available(m) and not game.net.gate():
                return                                  # coop : le coéquipier doit être avec toi
            if m and ms.available(m):
                gmap.progress.add('s:exit')
                game.sound.clunk.play()
                game.sound.door.play()
                game.raycasting.add_shake(4)
                renderer.notify("BOUTON ACTIVE", (120, 255, 160), big=True)
            else:
                game.sound.clunk.play()
                renderer.notify("VERROUILLE : TERMINE D'ABORD LES OBJECTIFS", (255, 120, 80))
        elif tile == FINAL_SWITCH:
            if game.object_handler.alive_count() == 0 and not game.net.gate():
                return
            if game.object_handler.alive_count() > 0:
                self.get_damage(15)
                renderer.trigger_lightning_trap()
            else:
                game.on_victory()

    def check_interaction(self):
        """Message contextuel en bas de l'écran ("[E] Activer le levier", ...)."""
        game = self.game
        gmap = game.map
        text = None
        hostage = self.nearest_hostage()
        jeep = getattr(game.object_handler, 'jeep', None)
        if getattr(game, 'passenger', None):
            game.object_renderer.prompt = "PASSAGER  -  CLIC : TIRER    E : DESCENDRE"
            return
        if getattr(game, 'driving', None):
            game.object_renderer.prompt = None
            return
        if jeep and math.hypot(self.x - jeep.x, self.y - jeep.y) < 2.2:
            game.object_renderer.prompt = ("[E] MONTER EN PASSAGER" if getattr(jeep, 'remote_driven', False)
                                           else "[E] MONTER DANS LA JEEP")
            return
        if self.doctor_in_reach() and not game.dialogue_active:
            text = "[E] PARLER AU DOCTEUR TRAC"
        elif game.object_handler.ship and game.object_handler.ship.near_ramp():
            text = "[E] MONTER A BORD DU VAISSEAU" if game.object_handler.ship.is_open else "VAISSEAU VERROUILLE"
        elif hostage:
            n = game.base_enemies_left() if game.map.cfg.get('rescue_needs_clear', True) else 0
            text = f"[E] LIBERER {hostage.NAME}" if n == 0 else f"{hostage.NAME} : ELIMINE D'ABORD LES ENNEMIS ({n})"
        else:
            pos, tile = self.ray_target()
            if tile == LEVER_OFF:
                text = "[E] ACTIVER LE LEVIER"
            elif tile == 122:
                text = "[E] EXAMINER LA PAROI (ELLE SONNE CREUX...)"
            elif tile == 133 and gmap.cfg.get('elevators') and game.find_ride(pos) and not game.elevator:
                text = "[E] APPUYER SUR LE BOUTON DE L'ASCENSEUR"
            elif tile == 99 and gmap.cfg.get('elevators') and game.find_ride(pos) and not game.elevator:
                text = "[E] ACTIVER L'ASCENSEUR"
            elif tile == DOOR and self.elevator_locked(pos):
                text = "ASCENSEUR HORS TENSION"
            elif tile == DOOR and game.airlocks.prompt(pos) is not False:
                text = game.airlocks.prompt(pos)
            elif tile == DOOR:
                if pos in gmap.locked_doors and not self.has_key:
                    text = "PORTE VERROUILLEE (CARTE D'ACCES REQUISE)"
                elif gmap.doors.get(pos, {}).get('state') == 'closed':
                    text = "[E] OUVRIR LA PORTE"
            elif tile in LINK_TILES and pos in gmap.links:
                via = gmap.links[pos]['via']
                label = {'tunnel': "[E] PRENDRE LE TUNNEL", 'sub': "[E] DESCENDRE AU SOUS-SOL"}.get(via)
                if label is None:
                    label = "[E] DESCENDRE L'ESCALIER" if tile == 40 else "[E] MONTER L'ESCALIER"
                text = label
            elif tile == SHIP_RAMP:
                text = "[E] MONTER A BORD DU VAISSEAU"
            elif tile == FINAL_SWITCH and gmap.cfg.get('exit_switch'):
                text = "[E] ACTIONNER LE BOUTON DE FIN DE NIVEAU" if 's:exit' not in gmap.progress else None
            elif tile == FINAL_SWITCH and not game.victory:
                n = game.object_handler.alive_count()
                text = "[E] ACTIVER L'INTERRUPTEUR" if n == 0 else f"[E] INTERRUPTEUR  ({n} ENNEMIS RESTANTS !)"
            elif tile == GATE:
                text = "HERSE FERMEE"
        game.object_renderer.prompt = text

    # --------------------------------------------------------------- dangers
    def check_fire_hazard(self):
        now = pg.time.get_ticks()
        if now - self.burn_timer < 350:
            return
        px, py = self.map_pos
        for (fx, fy) in self.game.map.fire_cells:
            if abs(fx - px) <= 1 and abs(fy - py) <= 1:
                if math.hypot(self.x - (fx + 0.5), self.y - (fy + 0.5)) < 0.9:
                    self.burn_timer = now
                    self.game.object_renderer.burn()
                    self.get_damage(5, source=(fx + 0.5, fy + 0.5))
                    return

    # ------------------------------------------------------------ mouvement
    def apply_look(self, rx, ry):
        game = self.game
        sens = game.mouse_sensitivity * (1 - 0.5 * getattr(self, 'ads', 0.0))   # visée : souris plus fine
        if getattr(game, 'scope', None) is not None:
            sens *= game.scope.sens_mult()               # lunette : la souris suit le grossissement
        self.rel = rx
        self.angle = (self.angle + rx * sens) % math.tau
        invert = -1 if game.invert_y else 1
        self.pitch -= ry * MOUSE_PITCH_SENS * (sens / MOUSE_SENSITIVITY) * invert * game.options['pitch_sensitivity']
        self.pitch = max(-MAX_PITCH, min(MAX_PITCH, self.pitch))

    def reset_mouse(self):
        self._edge_dir = 0
        self._mprev = None
        self._warp_pending = False
        # sous WSL, replacer le curseur est impossible : on ne perd pas d'images à essayer
        if IS_WSL or self.game.mouse_mode == 'curseur':
            self.warp_broken = True

    def mouse_control(self):
        """Visée à la souris, robuste.

        Le mouvement est mesuré entre deux positions successives du curseur (jamais par rapport
        au centre) : si le recentrage échoue (WSL, fenêtre mise à l'échelle...), la vue ne
        tourne PAS toute seule. Le curseur n'est recentré que lorsqu'il s'approche d'un bord,
        et l'endroit où il atterrit est mesuré pour corriger automatiquement le décalage.
        """
        game = self.game
        self.rel = 0
        if not game.mouse_captured:
            self._mprev = None
            return
        if getattr(game, 'wheel', None) is not None and game.wheel.open:     # la roue des armes prend la souris
            game.mouse_dx = game.mouse_dy = 0
            self._mprev = pg.mouse.get_pos()
            return
        if game.mouse_mode == 'relatif':
            # déplacements bruts accumulés depuis la dernière image : la vue suit la souris 1:1
            rx, ry = game.mouse_dx, game.mouse_dy
            game.mouse_dx = game.mouse_dy = 0
            self.apply_look(rx, ry)
            return
        pos = pg.mouse.get_pos()
        if self._mprev is None:
            self._mprev = pos
            return
        if self._warp_pending:
            self._warp_pending = False
            fx, fy = self._warp_from
            jump = abs(pos[0] - fx) + abs(pos[1] - fy)
            # réussi si le curseur a "sauté" bien plus loin qu'un mouvement de souris normal
            if jump > max(30, 3 * self._last_motion + 10):
                self._warp_ok += 1
                # calibrage : là où le curseur a vraiment atterri vs la cible demandée
                tx, ty = self._warp_target
                if abs(pos[0] - HALF_WIDTH) > 25 and pos[0] > 5:
                    self._warp_scale[0] = max(0.2, min(5.0, self._warp_scale[0] * HALF_WIDTH / pos[0]))
                if abs(pos[1] - HALF_HEIGHT) > 25 and pos[1] > 5:
                    self._warp_scale[1] = max(0.2, min(5.0, self._warp_scale[1] * HALF_HEIGHT / pos[1]))
            else:
                self._warp_fail += 1
                if self._warp_fail >= 4 and self._warp_ok == 0:
                    self.warp_broken = True
            self._mprev = pos
            return

        rx = pos[0] - self._mprev[0]
        ry = pos[1] - self._mprev[1]
        self._mprev = pos
        self._last_motion = abs(rx) + abs(ry)
        if abs(rx) > MOUSE_MAX_REL or abs(ry) > MOUSE_MAX_REL:
            rx = ry = 0  # saut aberrant (sortie/entrée du curseur) : ignoré
        self.apply_look(rx, ry)

        if self.warp_broken:
            # dernier recours : le curseur ne peut pas être recentré => rotation au bord de l'écran
            # (le curseur, confiné, reste collé au bord tant qu'on pousse la souris)
            # on ne tourne que si le joueur a POUSSÉ la souris jusqu'au bord (pas si elle y traînait)
            dt = game.delta_time
            edge = WIDTH * 0.06
            if pos[0] < edge:
                if rx < 0:
                    self._edge_dir = -1
                elif rx > 0:
                    self._edge_dir = 0
            elif pos[0] > WIDTH - edge:
                if rx > 0:
                    self._edge_dir = 1
                elif rx < 0:
                    self._edge_dir = 0
            else:
                self._edge_dir = 0
            if self._edge_dir:
                depth = (edge - pos[0]) if self._edge_dir < 0 else (pos[0] - (WIDTH - edge))
                self.angle += self._edge_dir * PLAYER_ROT_SPEED * (1.0 + max(0.0, depth) / edge) * dt
        elif abs(pos[0] - HALF_WIDTH) > WIDTH * 0.22 or abs(pos[1] - HALF_HEIGHT) > HEIGHT * 0.22:
            target = (int(HALF_WIDTH * self._warp_scale[0]), int(HALF_HEIGHT * self._warp_scale[1]))
            self._warp_from = pos
            self._warp_target = target
            self._warp_pending = True
            pg.mouse.set_pos(target)

    def movement(self):
        keys = pg.key.get_pressed()
        dt = self.game.delta_time
        fwd = any(keys[k] for k in FORWARD_KEYS) - any(keys[k] for k in BACK_KEYS)
        side = any(keys[k] for k in RIGHT_KEYS) - any(keys[k] for k in LEFT_KEYS)

        if keys[pg.K_LEFT]:
            self.angle -= PLAYER_ROT_SPEED * dt
        if keys[pg.K_RIGHT]:
            self.angle += PLAYER_ROT_SPEED * dt
        self.angle %= math.tau

        if self.game.options['sprint_toggle'] == 'BASCULER':
            if fwd <= 0:
                self.sprint_latched = False          # on s'arrête => la course se coupe
            self.sprinting = bool(getattr(self, 'sprint_latched', False) and fwd > 0)
        else:
            self.sprinting = bool(any(keys[k] for k in SPRINT_KEYS) and fwd > 0)
        speed = PLAYER_SPEED * (PLAYER_SPRINT_MULT if self.sprinting else 1.0)
        if getattr(self.game, 'arena', None) is not None:
            speed *= self.game.arena.speed_mult()       # orbe de vitesse
        speed *= 1 - 0.4 * getattr(self, 'ads', 0.0)          # en visée, on avance prudemment
        if self.in_liquid:
            speed *= 0.6  # on patauge dans le liquide toxique
        cos_a, sin_a = math.cos(self.angle), math.sin(self.angle)
        tx = fwd * cos_a - side * sin_a
        ty = fwd * sin_a + side * cos_a
        n = math.hypot(tx, ty)
        if n > 0:
            tx, ty = tx / n * speed, ty / n * speed
        # inertie : accélération / freinage en douceur
        k = min(1.0, PLAYER_ACCEL * self.game.map.cfg.get('slippery', 1.0) * dt)   # (glace : on glisse)
        self.vx += (tx - self.vx) * k
        self.vy += (ty - self.vy) * k
        if abs(self.vx) < 1e-6:
            self.vx = 0.0
        if abs(self.vy) < 1e-6:
            self.vy = 0.0
        self.moving = math.hypot(self.vx, self.vy) > speed * 0.2
        if self.moving:
            self.step_phase += math.hypot(self.vx, self.vy) * dt * 4.2
            step = int(self.step_phase / math.pi)
            if step != self._last_step:          # bruit de pas à chaque foulée
                self._last_step = step
                snd = self.game.sound
                if self.in_liquid:
                    snd.splash.play()
                elif snd.steps:
                    snd.steps[step % len(snd.steps)].play()
        self.check_wall_collision(self.vx * dt, self.vy * dt)

        # le recul se résorbe en douceur
        self.recoil *= max(0.0, 1.0 - 0.012 * dt)

    def check_wall(self, x, y):
        gmap = self.game.map
        if getattr(self, 'airborne', False):                # en plein saut : on passe au-dessus des rebords
            return not gmap.is_blocked(x, y) and gmap.floor_at(x, y) <= self.z + 0.12
        return not gmap.is_blocked(x, y) and gmap.can_step(self.map_pos, (x, y))

    JUMP_V = 0.0046                     # vitesse verticale au décollage (cases / ms) : ~0,6 de haut
    GRAVITY = 0.000018

    def jump(self):
        """Saut (barre espace) : pour franchir un rebord, un obstacle, ou se décoincer."""
        g = self.game
        if getattr(self, 'airborne', False) or getattr(g, 'driving', None) or getattr(g, 'elevator', None):
            return
        if abs(self.z - g.map.floor_at(self.x, self.y)) > 0.05:
            return
        self.airborne = True
        self.vz = self.JUMP_V
        snd = g.sound
        if snd.steps:
            snd.steps[0].play()

    def update_jump(self, dt):
        g = self.game
        self.z += self.vz * dt
        self.vz -= self.GRAVITY * dt
        floor = g.map.floor_at(self.x, self.y)
        if self.vz < 0 and self.z <= floor:
            fall = -self.vz
            self.z = floor
            self.vz = 0.0
            self.airborne = False
            g.raycasting.add_shake(min(4.0, fall * 600))
            if g.sound.steps:
                g.sound.steps[-1].play()

    @property
    def eye_z(self):
        bob = math.sin(self.step_phase * 2) * 0.012 * self.game.options['view_bob'] if self.moving else 0.0
        return self.z + 0.5 + bob

    def update_height(self):
        dt = self.game.delta_time
        if getattr(self, 'airborne', False):
            self.update_jump(dt)
            return
        target = self.game.map.floor_at(self.x, self.y)
        k = min(1.0, dt * (0.012 if target > self.z else 0.009))
        self.z += (target - self.z) * k
        if abs(target - self.z) < 0.002:
            self.z = target
        self.in_liquid = self.map_pos in self.game.map.liquid
        if self.in_liquid and self.game.map.cfg.get('liquid_kind') != 'water':
            now = pg.time.get_ticks()
            if now - self.toxic_timer > 450:
                self.toxic_timer = now
                self.game.object_renderer.toxic()
                self.get_damage(4, source=None)

    def high_in_air(self):
        """Assez haut dans un saut pour passer par-dessus un baril ou une caisse."""
        return getattr(self, 'airborne', False) and self.z - self.game.map.floor_at(self.x, self.y) > 0.3

    def check_wall_collision(self, dx, dy):
        r = PLAYER_RADIUS
        if dx:
            nx = self.x + dx
            edge = nx + (r if dx > 0 else -r)
            if self.check_wall(int(edge), int(self.y - r)) and self.check_wall(int(edge), int(self.y + r)) \
                    and (self.high_in_air() or not self.game.object_handler.obstacle_at(nx, self.y, r, self.x, self.y)):
                self.x = nx
            else:
                self.vx = 0
        if dy:
            ny = self.y + dy
            edge = ny + (r if dy > 0 else -r)
            if self.check_wall(int(self.x - r), int(edge)) and self.check_wall(int(self.x + r), int(edge)) \
                    and (self.high_in_air() or not self.game.object_handler.obstacle_at(self.x, ny, r, self.x, self.y)):
                self.y = ny
            else:
                self.vy = 0

    def update(self):
        arena = getattr(self.game, 'arena', None)
        if arena is not None and not arena.can_act():   # arène : phase d'achat, magasin ouvert ou mort
            if arena.my_alive and not arena.shop_open:
                self.mouse_control()                    # (on peut regarder autour de soi)
            self.vx = self.vy = 0.0
            self.moving = self.sprinting = False
            self.update_height()
            return
        self.mouse_control()
        self.movement()
        self.update_height()
        held = pg.mouse.get_pressed()[0]
        if held and self.game.mouse_captured and not self.game.wheel.open:
            self.fire()
        self.update_ads()
        self.recover_health()
        self.check_fire_hazard()
        self.check_interaction()

    @property
    def pos(self):
        return self.x, self.y

    @property
    def map_pos(self):
        return int(self.x), int(self.y)
