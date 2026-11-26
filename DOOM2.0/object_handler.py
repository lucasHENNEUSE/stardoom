from sprite_object import *
from npc import *
from collections import deque
import random
import math
import pygame as pg
from settings import DIFFICULTY

AMMO_PATHS = {
    'shotgun': 'resources/sprites/weapon/munition/0.png',
    'pistolet': 'resources/sprites/weapon/munition/1.png',
}

# (type, poids, profondeur minimale 0..1) : les monstres lourds sont placés loin de l'entrée
SPAWN_TABLE = {
    'FACILE':    [('soldier', 70, 0.0), ('caco', 20, 0.35), ('mv', 12, 0.5)],
    'MEDIUM':    [('soldier', 42, 0.0), ('caco', 24, 0.25), ('mv', 20, 0.35), ('elite', 10, 0.5),
                  ('cyber', 6, 0.75)],
    'DIFFICILE': [('soldier', 28, 0.0), ('caco', 24, 0.15), ('mv', 24, 0.25), ('elite', 18, 0.35),
                  ('cyber', 12, 0.6)],
}
MAX_CYBER = {'FACILE': 0, 'MEDIUM': 1, 'DIFFICILE': 2}


class ObjectHandler:
    def __init__(self, game, difficulty='MEDIUM'):
        self.game = game
        self.sprite_list = []
        self.npc_list = []
        self.npc_positions = set()
        self.difficulty = difficulty
        self.diff = DIFFICULTY[difficulty]
        self.base_hp = PLAYER_MAX_HEALTH
        self.kills = 0
        self.doctor = None
        self.hostage = None
        self.jeep = None
        self.portals = []
        self.generators = []
        self.hostages = []
        self.objectives = {}
        self.collectibles = []
        self.o2_stations = []
        self.heaters = []
        self.ship = None
        self.next_wave = 0
        self.barrels = []
        self.kill_times = []
        self.stains = []

    # ------------------------------------------------------------------ setup
    def setup(self):
        """Prépare le niveau. En coopératif, le tirage aléatoire est fixé par le niveau et la difficulté :
        les deux ordinateurs obtiennent exactement les mêmes monstres, aux mêmes places, dans le même ordre."""
        net = getattr(self.game, 'net', None)
        if net is not None and net.active:
            state = random.getstate()
            random.seed(self.game.current_level * 7919 + {'FACILE': 1, 'MEDIUM': 2, 'DIFFICILE': 3}.get(self.difficulty, 2))
            try:
                self._setup()
            finally:
                random.setstate(state)
        else:
            self._setup()
        self.ready = True

    def _setup(self):
        game = self.game
        gmap = game.map
        cfg = gmap.cfg

        if 'doctor' in cfg:
            self.doctor = DoctorNPC(game, pos=cfg['doctor'])
            self.add_sprite(self.doctor)
        self.ship = None
        if 'ship' in cfg:
            self.ship = ShipSprite(game, cfg['ship'])
            self.add_sprite(self.ship)
        if 'hostage' in cfg:
            self.hostage = HostageNPC(game, pos=cfg['hostage'], image=cfg.get('hostage_image'))
            self.add_sprite(self.hostage)
            self.hostages.append(self.hostage)
        for hid, name, pos in cfg.get('hostages', []):          # plusieurs prisonniers (missions)
            h = HostageNPC(game, pos=pos, hid=hid, name=name)
            self.hostages.append(h)
            self.add_sprite(h)
        if self.hostages and self.hostage is None:
            self.hostage = self.hostages[0]
        for a, b, col in cfg.get('portals', []):                 # vortex jumelés
            for src, dst in ((a, b), (b, a)):
                vp = VortexPortal(game, (src[0], src[1]), (dst[0], dst[1]), col)
                self.portals.append(vp)
                self.add_sprite(vp)
        for pos, group in cfg.get('generators', []):              # générateurs à tubes (éteints / allumés)
            gen = Generator(game, pos, group)
            self.generators.append(gen)
            self.add_sprite(gen)
            game.map.solid.add((int(pos[0]), int(pos[1])))
        if 'jeep' in cfg:
            from vehicle import Jeep
            self.jeep = Jeep(game, cfg['jeep'])
            self.add_sprite(self.jeep)
        for oid, kind, pos, label, needs in cfg.get('objectives', []):
            o = ObjectiveSprite(game, oid, kind, pos, label, needs)
            self.objectives[oid] = o
            self.add_sprite(o)
        for cid, pos in cfg.get('cells', []):
            c = PowerCell(game, cid, pos)
            self.collectibles.append(c)
            self.add_sprite(c)

        # (plus de lampes à flamme : les lumières du niveau éclairent sans objet visible)
        self.compute_spawn_distances()
        self.spawn_decor()

        for (x, y), group in gmap.fire_cells.items():
            for _ in range(2):
                fx = x + 0.5 + random.uniform(-0.22, 0.22)
                fy = y + 0.5 + random.uniform(-0.22, 0.22)
                self.add_sprite(FireSprite(game, (fx, fy), (x, y), group))

        for kind, pos in cfg.get('items', []):
            self.spawn_item(kind, pos)

        if cfg.get('bonus_arena'):                               # colisée : public, Reine, gardes
            from bonus import populate
            populate(game, self)
        for pos, kind in cfg.get('guards', []):
            if kind == 'cyber' and self.difficulty == 'FACILE':
                kind = 'mv'
            self.add_npc(NPC_TYPES[kind](game, pos=pos))
        self.spawn_npc()
        self.spawn_extra_items()

    def spawn_item(self, kind, pos):
        game = self.game
        if kind == 'medkit':
            self.add_sprite(MedkitItem(game, pos, 35))
        elif kind == 'medkit_small':
            item = MedkitItem(game, pos, 15)
            item.SPRITE_SCALE = 0.22
            item.SPRITE_HEIGHT_SHIFT = 1.6
            self.add_sprite(item)
        elif kind == 'ammo_pistol':
            self.add_sprite(AmmoItem(game, AMMO_PATHS['pistolet'], pos, 'pistolet', 15))
        elif kind == 'ammo_shotgun':
            self.add_sprite(AmmoItem(game, AMMO_PATHS['shotgun'], pos, 'shotgun', 6))
        elif kind == 'grenade':
            self.add_sprite(GrenadeItem(game, pos))
        elif kind == 'extinguisher':
            self.add_sprite(ExtinguisherItem(game, pos))
        elif kind.startswith('treasure:'):
            self.add_sprite(TreasureItem(game, kind.split(':', 1)[1], pos))
        elif kind == 'ammo_plasma':
            item = AmmoItem(game, AMMO_PATHS['shotgun'], pos, 'plasma', 30)
            item.image = item.image.copy()
            item.image.fill((90, 190, 255, 255), special_flags=pg.BLEND_RGBA_MULT)
            self.add_sprite(item)
        elif kind.startswith('weapon:'):
            name = kind.split(':', 1)[1]
            if name not in game.weapon.unlocked_weapons or getattr(game, 'arena', None) is not None:
                self.add_sprite(WeaponItem(game, name, pos))
        elif kind in ('ammo_mitrailleur', 'ammo_sniper'):
            t = kind[5:]
            item = AmmoItem(game, AMMO_PATHS['pistolet'], pos, t, 30 if t == 'mitrailleur' else 5)
            item.image = item.image.copy()
            item.image.fill((255, 200, 90, 255) if t == 'mitrailleur' else (120, 210, 255, 255),
                            special_flags=pg.BLEND_RGBA_MULT)
            self.add_sprite(item)
        elif kind == 'armor':
            self.add_sprite(ArmorItem(game, pos))
        elif kind == 'key' and not game.player.has_key:
            self.add_sprite(KeyItem(game, 'resources/textures/clé.png', pos))
        elif kind == 'shotgun' and 'shotgun' not in game.weapon.unlocked_weapons:
            self.add_sprite(ShotgunItem(game, pos=pos))

    # ---------------------------------------------------- placement des monstres
    def compute_spawn_distances(self):
        """Distance (en cases) depuis l'entrée du niveau, à travers feux et herses."""
        gmap = self.game.map
        passable = (set(gmap.floor_cells) | set(gmap.gates) | set(gmap.doors)) - set(gmap.void) - set(gmap.solid)
        start = self.game.player.map_pos
        net = getattr(self.game, 'net', None)
        if net is not None and net.active:                  # coop : depuis l'entrée officielle du niveau
            sx, sy = gmap.cfg.get('spawn', (start[0] + 0.5, start[1] + 0.5))
            start = (int(sx), int(sy))
        dist = {start: 0}
        q = deque([start])
        jumps = {}                                   # cabines d'ascenseur reliées entre elles
        for el in gmap.cfg.get('elevators', []):
            ca, cb = el['a']['cabin'], el['b']['cabin']
            jumps[(ca[0], ca[1])] = (cb[0], cb[1])
            jumps[(cb[0], cb[1])] = (ca[0], ca[1])
        while q:
            x, y = q.popleft()
            j = jumps.get((x, y))
            if j is not None and j not in dist:
                dist[j] = dist[(x, y)] + 4
                q.append(j)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (x + dx, y + dy)
                if n in passable and n not in dist:
                    dist[n] = dist[(x, y)] + 1
                    q.append(n)
        self.spawn_dist = dist
        self.spawn_dmax = max(dist.values()) if dist else 1

    def openness(self, cell):
        floor = self.game.map.floor_cells
        x, y = cell
        return sum((x + i, y + j) in floor for i in (-1, 0, 1) for j in (-1, 0, 1))

    def pick_type(self, depth, cyber_count):
        table = [(t, w) for t, w, dmin in SPAWN_TABLE[self.difficulty] if depth >= dmin]
        if cyber_count >= MAX_CYBER[self.difficulty]:
            table = [(t, w) for t, w in table if t != 'cyber']
        types, weights = zip(*table)
        return random.choices(types, weights)[0]

    def spawn_npc(self):
        gmap = self.game.map
        cfg = gmap.cfg
        count = max(2, round(cfg.get('enemies', 10) * self.diff['enemies']))
        blocked = set(gmap.fire_cells) | set(gmap.gates) | gmap.liquid | gmap.stair_zone
        link_zone = {(lx + i, ly + j) for (lx, ly) in gmap.links for i in (-2, -1, 0, 1, 2) for j in (-2, -1, 0, 1, 2)}
        candidates = [c for c, d in self.spawn_dist.items()
                      if d >= 7 and c in gmap.floor_cells and c not in blocked and c not in link_zone]
        random.shuffle(candidates)
        candidates.sort(key=lambda c: -(self.openness(c) + random.uniform(0, 4)))
        taken = [(n.x, n.y) for n in self.npc_list]
        cyber = 0
        for c in candidates:
            if len(taken) >= count + len(cfg.get('guards', [])):
                break
            cx, cy = c[0] + 0.5, c[1] + 0.5
            if any((cx - tx) ** 2 + (cy - ty) ** 2 < 2.6 ** 2 for tx, ty in taken):
                continue
            depth = self.spawn_dist[c] / self.spawn_dmax
            kind = self.pick_type(depth, cyber)
            if kind == 'cyber':
                cyber += 1
            self.add_npc(NPC_TYPES[kind](self.game, pos=(cx, cy)))
            taken.append((cx, cy))

    def spawn_extra_items(self):
        gmap = self.game.map
        k = self.diff['ammo']
        blocked = set(gmap.fire_cells) | set(gmap.gates) | gmap.liquid | set(gmap.stair_cells)
        cells = [c for c in self.spawn_dist if c in gmap.floor_cells and c not in blocked
                 and self.spawn_dist[c] >= 4]
        if not cells or gmap.cfg.get('stage'):          # (décor de cinématique : rien à ramasser)
            return
        # les culs-de-sac sont privilégiés : l'exploration est récompensée
        weights = [3.0 if self.openness(c) <= 4 else 1.0 for c in cells]
        plan = []   # les munitions se récupèrent désormais sur les corps des monstres
        if self.difficulty != 'DIFFICILE':
            plan += ['medkit_small']
        plan += ['armor']
        used = set()
        for kind in plan:
            for _ in range(20):
                c = random.choices(cells, weights)[0]
                if c not in used:
                    used.add(c)
                    self.spawn_item(kind, (c[0] + 0.5, c[1] + 0.5))
                    break

    # -------------------------------------------------------------- événements
    def on_npc_killed(self, npc, gibbed=False):
        self.kills += 1
        self.sprite_list.insert(0, BloodPool(self.game, (npc.x, npc.y), size=1.8 if gibbed else 1.2))
        # le sang gicle sur le mur derrière la victime
        p = self.game.player
        a = math.atan2(npc.y - p.y, npc.x - p.x)
        for dist in (0.6, 1.0, 1.4):
            cell = (int(npc.x + math.cos(a) * dist), int(npc.y + math.sin(a) * dist))
            if cell in self.game.map.world_map:
                self.game.map.bloody_wall(cell)
                break
        # séries de frags
        now = pg.time.get_ticks()
        self.kill_times = [t for t in self.kill_times if now - t < 2500] + [now]
        streak = len(self.kill_times)
        msg = {2: "DOUBLE FRAG !", 3: "TRIPLE FRAG !", 4: "MASSACRE !"}.get(streak, "CARNAGE !!" if streak > 4 else None)
        if msg:
            self.game.object_renderer.notify(msg, (255, 60, 40), big=True)
        for kind, chance in getattr(npc, 'LOOT', ()):
            if random.random() < chance:
                ox, oy = random.uniform(-0.2, 0.2), random.uniform(-0.2, 0.2)
                self.spawn_item(kind, (npc.x + ox, npc.y + oy))

    def add_stain(self, x, y, size=0.45):
        """Petite tache de sang au sol (les plus anciennes disparaissent au-delà de 70)."""
        if (int(x), int(y)) in self.game.map.world_map:
            return
        st = BloodPool(self.game, (x, y), size=size, grow=True, seed=random.randint(0, 7))
        self.sprite_list.insert(0, st)
        self.stains.append(st)
        if len(self.stains) > 70:
            old = self.stains.pop(0)
            old.expired = True

    def scatter_chunks(self, x, y, away):
        """Morceaux de chair projetés autour d'un corps déchiqueté (ils restent au sol)."""
        for _ in range(random.randint(3, 6)):
            a = away + random.uniform(-1.4, 1.4)
            d = random.uniform(0.3, 1.3)
            cx, cy = x + math.cos(a) * d, y + math.sin(a) * d
            if (int(cx), int(cy)) in self.game.map.world_map:
                continue
            self.sprite_list.insert(0, Decor(self.game, (cx, cy), proc_image('make_gib_chunk', random.randint(0, 5)), 0.09))
            self.add_stain(cx, cy, 0.35)

    # ---------------------------------------------------------- barils / explosions
    def obstacle_at(self, x, y, r, fx=None, fy=None):
        """Vrai si (x, y) chevauche un baril. On ne bloque pas un objet déjà coincé dedans."""
        for b in self.barrels:
            if b.alive:
                d2 = (b.x - x) ** 2 + (b.y - y) ** 2
                rr = (r + b.RADIUS) ** 2
                if d2 < rr:
                    if fx is not None and (b.x - fx) ** 2 + (b.y - fy) ** 2 < d2:
                        continue  # on s'éloigne déjà du baril : autorisé
                    return True
        return False

    def explode(self, x, y, radius=2.8, damage=110):
        game = self.game
        self.add_sprite(Explosion(game, (x, y)))
        self.sprite_list.insert(0, BloodPool(game, (x, y), size=1.8, grow=False, seed=99))
        self.sprite_list[0].image = proc_image('make_blood_pool', 99, 220, 60, (25, 22, 18))
        game.sound.boom.play()
        game.object_renderer.spawn_explosion_particles(x, y)
        p = game.player
        d = math.hypot(p.x - x, p.y - y)
        game.raycasting.add_shake(max(2.0, 16 - d * 2))
        game.raycasting.flash = max(game.raycasting.flash, max(0.0, 0.9 - d * 0.08))
        if d < radius:
            p.get_damage(damage * 0.55 * (1 - d / radius) * self.diff['npc_dmg'], source=(x, y))
        for npc in self.npc_list:
            dn = math.hypot(npc.x - x, npc.y - y)
            if npc.alive and dn < radius:
                npc.take_damage(damage * (1 - dn / radius) + 10, explosive=True)
        for b in self.barrels:
            if b.alive and math.hypot(b.x - x, b.y - y) < radius:
                b.take_damage(100, delay=random.randint(120, 260))
        if getattr(game, 'arena', None) is not None:
            game.arena.explosion(x, y, radius, damage)
        self.alert_noise(16)

    # ---------------------------------------------------------- décors
    THEME_OF_LEVEL = {10: 'rock', 20: 'aqua', 21: 'aqua', 22: 'flesh', 31: 'ice', 32: 'alien', 60: 'sand',
                      70: 'hull', 80: 'asylum', 81: 'asylum', 90: 'flesh', 100: 'lair',
                      300: 'arena'}

    def spawn_floor_decals(self):
        """Sème des décors au sol dans tout le niveau, assortis au lieu (stables d'une partie à l'autre)."""
        import procedural as pr
        game = self.game
        gmap = game.map
        lvl = game.current_level
        rng = random.Random(lvl * 977)
        theme = self.THEME_OF_LEVEL.get(lvl, 'station')
        avoid = set(gmap.stair_cells) | set(gmap.liquid) | set(gmap.void) | set(gmap.solid) | set(gmap.fire_cells)
        cells = sorted(c for c in self.spawn_dist if c in gmap.floor_cells and c not in avoid
                       and c not in gmap.world_map)
        rng.shuffle(cells)
        n = min(160 if theme != 'sand' else 40, max(12, len(cells) // (16 if theme != 'sand' else 40)))
        indoor = [c for c in cells if gmap.is_indoor(*c)]
        extra = indoor[:len(indoor) // 7] if theme in ('sand', 'hull') else []     # bâtiments : sol bien garni
        for (x, y) in cells[:n] + extra:
            th = theme
            if theme == 'sand' and gmap.is_indoor(x, y):
                th = 'station'
            if theme == 'hull' and not any(k.startswith('coque') and r[0] <= x <= r[2] and r[1] <= y <= r[3]
                                           for k, r in gmap.cfg.get('vacuum', {}).items()):
                th = 'station'
            kind = rng.choice(pr.FLOOR_THEMES[th])
            self.add_sprite(FloorDecal(game, (x + rng.uniform(0.25, 0.75), y + rng.uniform(0.25, 0.75)),
                                       kind, rng.randint(0, 5), rng.uniform(0.8, 1.25)))

    def spawn_decor(self):
        """Décors placés à la main dans la config de chaque niveau (cohérents avec les lieux)."""
        game = self.game
        gmap = game.map
        self.spawn_floor_decals()
        lights = game.extra_lights.setdefault(game.current_level, [])
        lights.clear()
        for kind, pos in gmap.cfg.get('decor', []):
            if kind == 'barrel':
                b = Barrel(game, pos)
                self.barrels.append(b)
                self.add_sprite(b)
            elif kind == 'blood':
                self.add_sprite(BloodPool(game, pos, size=random.uniform(0.9, 1.5), grow=False))
            elif kind == 'debris':
                self.add_sprite(Decor(game, pos, proc_image('make_debris', random.randint(0, 5)), 0.55))
            elif kind == 'wire':
                self.add_sprite(ElectricWire(game, pos))
            elif kind == 'cocoon':
                self.add_sprite(Decor(game, pos, proc_image('make_cocoon', random.randint(0, 5)), 0.6))
            elif kind == 'o2':
                st = O2Station(game, pos)
                self.o2_stations.append(st)
                self.add_sprite(st)
            elif kind == 'brazier':
                b = Brazier(game, pos)
                self.heaters.append(b)
                self.add_sprite(b)
            elif kind in ('ribcage', 'cactus', 'wreck', 'bed'):
                fn, sc = {'ribcage': ('make_ribcage', 1.1), 'cactus': ('make_alien_cactus', 0.75),
                          'wreck': ('make_wreck', 0.85), 'bed': ('make_bed', 0.45)}[kind]
                self.add_sprite(Decor(game, pos, proc_image(fn, random.randint(0, 3)), sc))
            elif kind == 'deadtree':
                self.add_sprite(Decor(game, pos, proc_image('make_dead_tree', random.randint(0, 5)), 1.25))
            elif kind == 'crate':
                self.add_sprite(Decor(game, pos, proc_image('make_crate', random.randint(0, 5)), 0.42))
            elif kind == 'console':
                self.add_sprite(AnimDecor(game, pos, proc_image('make_console_frames', 6, random.randint(0, 3)), 0.62))
            elif kind == 'pipes':
                self.add_sprite(Decor(game, pos, proc_image('make_pipes', random.randint(0, 3)), 1.15))
            elif kind == 'egg':
                self.add_sprite(EggSprite(game, pos))
            elif kind == 'floater':
                self.add_sprite(Floater(game, pos, colonist_corpse()))
            elif kind == 'icicles':
                self.add_sprite(Icicles(game, pos))
            elif kind == 'puddle':
                self.add_sprite(Puddle(game, pos))
            elif kind == 'leak':
                self.add_sprite(LeakSprite(game, pos))
            elif kind == 'bones':
                self.add_sprite(Decor(game, pos, proc_image('make_bones', random.randint(0, 3)), 0.17))
            elif kind == 'candle':
                lights.append((pos, 'candle'))      # lueur seule (plus de candélabre à flamme)
            elif kind == 'hanging':
                self.add_sprite(HangingCorpse(game, pos))
                self.add_sprite(BloodPool(game, pos, size=0.8, grow=False))
            elif kind.startswith('corpse_'):
                for spr in make_corpse(game, pos, kind[7:]):
                    if gmap.cfg.get('cold'):                # cadavres gelés, couverts de givre
                        img = spr.image.copy()
                        img.fill((175, 205, 245), special_flags=pg.BLEND_RGB_MULT)
                        img.fill((30, 40, 55), special_flags=pg.BLEND_RGB_ADD)
                        spr.image = img
                    self.add_sprite(spr)
        gmap.compute_lightmap()

    def alert_noise(self, radius):
        """Un coup de feu réveille les monstres proches (distance de chemin, pas à travers les murs)."""
        dist = self.game.pathfinding.distances
        for npc in self.npc_list:
            if npc.alive and dist.get(npc.map_pos, 999) <= radius:
                npc.alert()

    def extinguish(self, cells):
        cells = set(cells)
        for s in self.sprite_list:
            if isinstance(s, FireSprite) and s.cell in cells:
                s.extinguish()
        for (x, y) in cells:                             # grosse colonne de fumée noire qui monte
            self.sprite_list.append(SmokeEmitter(self.game, (x + 0.5, y + 0.5), 5000, 1.4))
            self.game.object_renderer.spawn_smoke(x + 0.5, y + 0.5, 0.15, 14, size=(0.7, 1.3), life=(2500, 4000),
                                                  color=(120, 117, 112), rise=0.0009, spread=0.35)

    def add_hole(self, hole):
        """Garde les 90 derniers impacts sur les murs."""
        holes = self.__dict__.setdefault('holes', [])
        holes.append(hole)
        self.sprite_list.append(hole)
        if len(holes) > 90:
            holes.pop(0).expired = True

    def alive_count(self):
        return sum(1 for n in self.npc_list if n.alive)

    def update_waves(self):
        """Monde extérieur : la zone grouille de monstres, il en arrive sans cesse (hors de vue)."""
        waves = self.game.map.cfg.get('waves')
        if not waves or getattr(self.game, 'arena', None) is not None:
            return
        if waves.get('after') and 'm:' + waves['after'] not in self.game.map.progress:
            return                              # (vagues déclenchées par une mission : l'évacuation)
        now = pg.time.get_ticks()
        if now < self.next_wave:
            return
        self.next_wave = now + random.randint(*waves['every'])
        if self.alive_count() >= waves['max_alive']:
            return
        game = self.game
        p = game.player
        gmap = game.map
        blocked = set(gmap.fire_cells) | gmap.liquid
        cells = [c for c in gmap.walkable_cells() if c not in blocked
                 and 9 <= math.hypot(c[0] + 0.5 - p.x, c[1] + 0.5 - p.y) <= 18]
        random.shuffle(cells)
        spawned = 0
        for c in cells:
            if spawned >= random.randint(1, 3):
                break
            if has_los(game, c[0] + 0.5, c[1] + 0.5):
                continue                        # jamais sous les yeux du joueur
            kind = random.choice(waves['kinds'])
            npc = NPC_TYPES[kind](game, pos=(c[0] + 0.5, c[1] + 0.5))
            npc.alerted = True                  # ils ont flairé le joueur
            self.add_npc(npc)
            spawned += 1

    # ------------------------------------------------------------------ boucle
    def update(self):
        self.update_waves()
        self.npc_positions = {npc.map_pos for npc in self.npc_list if npc.alive}
        # on parcourt une copie : les objets créés pendant l'image (explosion, flaque...) sont ajoutés ensuite
        current = self.sprite_list
        self.sprite_list = []
        keep = []
        for sprite in current:
            sprite.update()
            if not (getattr(sprite, 'expired', False) or getattr(sprite, 'picked_up', False)):
                keep.append(sprite)
        self.sprite_list = keep + self.sprite_list
        for npc in self.npc_list:
            npc.update()

    def add_npc(self, npc):
        if getattr(self.game, 'arena', None) is not None and getattr(self, 'ready', False):
            return                                  # arène : aucun monstre
        net = getattr(self.game, 'net', None)
        if net is not None and getattr(self, 'ready', False) and self.game.object_handler is self:
            if net.client_synced():
                return                              # client : seuls les monstres de l'hôte apparaissent
            self.npc_list.append(npc)
            if net.host_synced():
                net.send_spawn(npc)
            return
        self.npc_list.append(npc)

    def add_sprite(self, sprite):
        self.sprite_list.append(sprite)
