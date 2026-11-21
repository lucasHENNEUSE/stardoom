"""Mode ARENE pour STARDOOM : match à mort par manches, façon Counter-Strike.

- L'HÔTE choisit la carte (un niveau de la campagne, vidé de ses monstres), le nombre de bots, leur niveau
  et le nombre de manches à gagner. Il fait autorité : manches, argent, achats, bots, dégâts.
- Chacun pour soi : joueurs et bots peuvent tous s'entre-tuer.
- Une manche : phase d'ACHAT (on ne bouge pas, B = magasin), puis COMBAT. Un joueur tué devient spectateur
  et attend la manche suivante : elle commence quand il ne reste qu'UN survivant.
- Argent : un frag rapporte de l'argent ; on achète de nouvelles armes et on les améliore (dégâts).

Messages réseau (en plus de ceux du coopératif) :
- astart  : l'hôte lance l'arène (réglages + liste des combattants)
- around  : nouvelle manche (point d'apparition de chacun)
- ast     : 10/s, état de la partie (phase, chrono, combattants, position des bots)
- ahit    : le client a touché quelqu'un  -> l'hôte applique les dégâts
- admg    : quelqu'un a touché le client
- adie    : le client est mort (et par qui)
- akill   : un combattant a été éliminé (fil des frags)
- abuy / agive : achat du client (validé par l'hôte) / objet remis au client
- aboom   : une grenade a explosé (effet visuel chez l'autre)
- aend / aquit : fin du match (hôte) / le client quitte
"""
import math
import random
from collections import deque

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES

# ---------------------------------------------------------------- réglages
ARENA_MAPS = [1, 2, 3, 4, 5, 6, 7, 10, 20, 21, 22, 32, 80, 81, 90, 100]
BOT_LEVELS = ['FACILE', 'NORMAL', 'DIFFICILE', 'EXPERT']
BOT_SKILL = {       # précision, temps de réaction (ms), vitesse de rotation (rad/s), cadence, vitesse, tête, achats
    'FACILE':    dict(acc=0.22, react=950, turn=2.6, cd=1.6, speed=0.0021, hs=0.03, buy=0.55),
    'NORMAL':    dict(acc=0.40, react=600, turn=4.0, cd=1.25, speed=0.0025, hs=0.08, buy=0.8),
    'DIFFICILE': dict(acc=0.57, react=350, turn=6.0, cd=1.05, speed=0.0029, hs=0.15, buy=1.0),
    'EXPERT':    dict(acc=0.74, react=200, turn=9.0, cd=0.92, speed=0.0032, hs=0.25, buy=1.0),
}
BOT_NAMES = ['VIPER', 'KRAKEN', 'NOVA', 'RAZOR', 'GHOST', 'TITAN', 'ONYX', 'FURY', 'ECHO', 'BLAZE']

GUNS = {            # dégâts de base (comme le joueur), cadence des bots (ms), distance de combat idéale
    'pistolet': {'dmg': 26, 'cd': 420, 'range': 8.0, 'label': 'PISTOLET'},
    'shotgun':  {'dmg': 80, 'cd': 950, 'range': 4.0, 'label': 'FUSIL A POMPE'},
    'plasma':   {'dmg': 58, 'cd': 280, 'range': 9.0, 'label': 'FUSIL A PLASMA'},
}
GUN_RANK = ['plasma', 'shotgun', 'pistolet']
AMMO_REFILL = {'pistolet': 60, 'shotgun': 24, 'plasma': 90}

SHOP = [            # (objet, libellé, prix de base)
    ('shotgun', 'FUSIL A POMPE', 1200),
    ('plasma', 'FUSIL A PLASMA', 2700),
    ('up_pistolet', 'AMELIORER LE PISTOLET', 450),
    ('up_shotgun', 'AMELIORER LE FUSIL A POMPE', 700),
    ('up_plasma', 'AMELIORER LE FUSIL A PLASMA', 900),
    ('armor', 'GILET PARE-BALLES (CETTE MANCHE)', 650),
    ('grenade', 'GRENADE (MAX 2)', 300),
]
UP_MAX = 3
UP_BONUS = 0.25                     # +25 % de dégâts par amélioration
START_MONEY = 800
KILL_REWARD = 300
WIN_REWARD = 1000
LOSS_REWARD = 450
MAX_MONEY = 16000
BUY_TIME = 9000
ROUND_TIME = 150000
END_TIME = 5000
OVER_TIME = 9000

GOLD = (255, 205, 90)
WHITE = (235, 240, 245)
GREY = (150, 150, 158)
RED = (230, 60, 50)
GREEN = (120, 255, 160)


def money_add(r, amount):
    r['money'] = min(MAX_MONEY, r['money'] + amount)


def new_entry(name, color, bot=False):
    return {'n': name, 'col': color, 'bot': bot, 'alive': True, 'hp': 100, 'money': START_MONEY,
            'k': 0, 'd': 0, 'rw': 0, 'w': {'pistolet': 0}, 'armr': -1}


def price_of(r, item, rnd):
    """Prix d'un objet pour ce combattant, ou None s'il ne peut pas l'acheter."""
    base = next((p for it, _, p in SHOP if it == item), None)
    if base is None:
        return None
    w = r['w']
    if item in ('shotgun', 'plasma'):
        return None if item in w else base
    if item.startswith('up_'):
        gun = item[3:]
        if gun not in w or w[gun] >= UP_MAX:
            return None
        return base * (w[gun] + 1)
    if item == 'armor':
        return None if r.get('armr') == rnd else base
    return base


def best_gun(owned):
    return next(g for g in GUN_RANK if g in owned or g == 'pistolet')


def line_of_sight(gmap, x0, y0, x1, y1):
    d = math.hypot(x1 - x0, y1 - y0)
    if d > 30:
        return False
    steps = int(d / 0.2) + 1
    wm = gmap.world_map
    end = (int(x1), int(y1))
    for i in range(1, steps):
        c = (int(x0 + (x1 - x0) * i / steps), int(y0 + (y1 - y0) * i / steps))
        if c != end and c in wm:
            return False
    return True


def angle_diff(a, b):
    return (a - b + math.pi) % math.tau - math.pi


# =============================================================================
#  LANCEMENT
# =============================================================================
def start_host(game, cfg):
    """L'hôte (ou un joueur seul contre des bots) lance l'arène."""
    net = game.net
    o = game.options
    roster = {'h': new_entry(o['mp_name'] or 'HOTE', o['mp_color'])}
    used = {o['mp_color']}
    if net.connected:
        roster['c'] = new_entry(net.remote_name or 'INVITE', net.remote_color)
        used.add(net.remote_color)
    from playerskin import COLOR_NAMES
    # les bots sont des soldats comme les joueurs, chacun d'une couleur qu'aucun joueur n'a choisie
    colors = [c for c in COLOR_NAMES if c not in used]
    random.shuffle(colors)
    cfg['bots'] = min(cfg['bots'], len(colors))
    for i in range(cfg['bots']):
        roster['b%d' % (i + 1)] = new_entry(BOT_NAMES[i % len(BOT_NAMES)], colors[i], bot=True)
    if net.connected:
        net.link.send({'t': 'astart', 'cfg': cfg, 'r': roster})
    arena = Arena(game, cfg, 'h', roster)
    arena.enter()
    arena.new_round()
    return arena


def start_client(game, cfg, roster):
    arena = Arena(game, cfg, 'c', roster)
    arena.enter()
    return arena


# =============================================================================
#  AFFICHAGE D'UN COMBATTANT (autre joueur ou bot)
# =============================================================================
class Avatar:
    def __init__(self, game, color):
        from playerskin import player_views
        from sprite_object import SpriteObject
        self.game = game
        self.color = color
        self.views = player_views(color)
        self.obj = SpriteObject(game, pos=(0, 0), scale=0.92, shift=0.5 / 0.92 - 0.5, image=self.views[0])
        self.x = self.y = None
        self.visible = False
        self.screen_rect = None
        self.hidden = False
        self.flash_until = 0
        self.los = False
        self.los_t = 0

    @property
    def dist(self):
        return self.obj.dist

    def follow(self, x, y, a, moving, alive):
        g = self.game
        o = self.obj
        if self.x is None or math.hypot(x - self.x, y - self.y) > 3:
            self.x, self.y = x, y
        k = min(1.0, g.delta_time * 0.015)
        self.x += (x - self.x) * k
        self.y += (y - self.y) * k
        o.x, o.y = self.x, self.y
        self.visible = False
        self.screen_rect = None
        if not alive or self.hidden:
            return
        p = g.player
        to_viewer = math.atan2(p.y - self.y, p.x - self.x)
        idx = int(((to_viewer - a) % math.tau + math.pi / 8) / (math.pi / 4)) % 8
        img = self.views[idx]
        o.bob = 0.012 if moving else 0.0
        if img is not o.image:
            o.image = img
            o.IMAGE_WIDTH = img.get_width()
            o.IMAGE_HALF_WIDTH = o.IMAGE_WIDTH // 2
            o.IMAGE_RATIO = o.IMAGE_WIDTH / img.get_height()
        o.get_sprite()
        self.visible = o.visible
        self.screen_rect = o.screen_rect if o.visible else None
        now = pg.time.get_ticks()
        if now - self.los_t > 150:
            self.los_t = now
            self.los = line_of_sight(g.map, p.x, p.y, self.x, self.y)
        if self.visible and now < self.flash_until and self.screen_rect:      # éclair de tir
            rx, ry, w, h = self.screen_rect
            fx = rx + w * (0.72 if idx in (0, 1, 7) else 0.5)
            fy = ry + h * 0.42
            r = max(4, int(h * 0.06))
            surf = pg.Surface((r * 4, r * 4), pg.SRCALPHA)
            pg.draw.circle(surf, (255, 220, 120, 200), (r * 2, r * 2), r * 2)
            pg.draw.circle(surf, (255, 255, 230, 255), (r * 2, r * 2), r)
            g.raycasting.objects_to_render.append((o.norm_dist - 0.01, surf, (fx - r * 2, fy - r * 2)))


# =============================================================================
#  BOT (joueur fictif, simulé chez l'hôte)
# =============================================================================
class Bot:
    RADIUS = 0.25

    def __init__(self, arena, bid):
        self.a = arena
        self.id = bid
        self.x = self.y = 0.0
        self.angle = 0.0
        self.hp = 100
        self.armor = 0
        self.alive = True
        self.weapon = 'pistolet'
        self.skill = BOT_SKILL.get(arena.cfg.get('skill'), BOT_SKILL['NORMAL'])
        self.speed = self.skill['speed'] * random.uniform(0.92, 1.08)
        self.target = None
        self.seen_since = None
        self.next_shot = 0
        self.shots = 0
        self.moving = False
        self.next_think = 0
        self.los = False
        self.los_t = 0
        self.strafe_dir = 1
        self.strafe_t = 0
        self.stuck_t = 0
        self.unstick_until = 0
        self.unstick_a = 0.0
        self.last_pos = (0.0, 0.0)
        self.roam = None

    def spawn(self, x, y, a):
        self.x, self.y, self.angle = x, y, a
        self.hp = 100
        self.alive = True
        r = self.a.roster[self.id]
        self.armor = 100 if r.get('armr') == self.a.round else 0
        self.weapon = best_gun(r['w'])
        self.target = None
        self.seen_since = None
        self.roam = None
        self.next_shot = pg.time.get_ticks() + random.randint(200, 700)

    def take(self, dmg):
        dmg = max(1, int(round(dmg)))
        if self.armor > 0:
            absorbed = min(self.armor, dmg // 2)
            self.armor -= absorbed
            dmg -= absorbed
        self.hp -= dmg
        self.a.roster[self.id]['hp'] = max(0, self.hp)
        return self.hp <= 0

    # ------------------------------------------------------------ déplacement
    def free(self, x, y):
        m = self.a.game.map
        c = (int(x), int(y))
        return not m.is_blocked(*c) and m.can_step((int(self.x), int(self.y)), c)

    def try_move(self, dx, dy):
        r = self.RADIUS
        if dx:
            nx = self.x + dx
            e = nx + (r if dx > 0 else -r)
            if self.free(e, self.y - r) and self.free(e, self.y + r):
                self.x = nx
        if dy:
            ny = self.y + dy
            e = ny + (r if dy > 0 else -r)
            if self.free(self.x - r, e) and self.free(self.x + r, e):
                self.y = ny

    def step_toward(self, tx, ty, step):
        a = math.atan2(ty - self.y, tx - self.x)
        sx = sy = 0.0
        for b in self.a.bots.values():                       # les bots ne s'empilent pas
            if b is not self and b.alive:
                dx, dy = self.x - b.x, self.y - b.y
                d2 = dx * dx + dy * dy
                if 1e-6 < d2 < 0.5:
                    d = math.sqrt(d2)
                    sx += dx / d * (0.7 - d)
                    sy += dy / d * (0.7 - d)
        self.try_move(math.cos(a) * step + sx * step, math.sin(a) * step + sy * step)
        self.moving = True

    def path_to(self, goal_cell, step):
        flow = self.a.flow_to(goal_cell)
        nxt = flow.get((int(self.x), int(self.y)))
        if nxt is None:
            return False
        self.step_toward(nxt[0] + 0.5, nxt[1] + 0.5, step)
        return True

    # ------------------------------------------------------------ IA
    def update(self, dt, now, frozen):
        self.moving = False
        if not self.alive or frozen:
            return
        a = self.a
        if now >= self.next_think or self.target not in a.roster or not a.roster[self.target]['alive']:
            self.next_think = now + 350
            self.target = a.pick_enemy(self)
        step = self.speed * dt
        if now < self.unstick_until:                         # coincé : petit pas de côté
            self.try_move(math.cos(self.unstick_a) * step, math.sin(self.unstick_a) * step)
            self.moving = True
            return
        tpos = a.pos_of(self.target) if self.target else None
        if tpos is None:
            self.wander(step)
            return
        tx, ty = tpos
        d = math.hypot(tx - self.x, ty - self.y)
        if now - self.los_t > 150:
            self.los_t = now
            self.los = line_of_sight(a.game.map, self.x, self.y, tx, ty)
        if self.los:
            if self.seen_since is None:
                self.seen_since = now
            want = math.atan2(ty - self.y, tx - self.x)
            diff = angle_diff(want, self.angle)
            turn = self.skill['turn'] * dt / 1000
            self.angle = (self.angle + max(-turn, min(turn, diff))) % math.tau
            rng = GUNS[self.weapon]['range']
            if d > rng:
                self.step_toward(tx, ty, step)
            else:                                            # à distance de tir : on se décale
                if now > self.strafe_t:
                    self.strafe_t = now + random.randint(500, 1300)
                    self.strafe_dir = random.choice((-1, 1, 0))
                if self.strafe_dir:
                    sa = want + self.strafe_dir * math.pi / 2
                    self.try_move(math.cos(sa) * step * 0.7, math.sin(sa) * step * 0.7)
                    self.moving = True
            if now - self.seen_since > self.skill['react'] and abs(diff) < 0.22 and now >= self.next_shot:
                self.shoot(d, now)
        else:
            self.seen_since = None
            if not self.path_to((int(tx), int(ty)), step):
                self.wander(step)
            else:
                want = math.atan2(ty - self.y, tx - self.x)
                if self.moving:                              # regarde là où il marche
                    mv = math.atan2(self.y - self.last_pos[1], self.x - self.last_pos[0])
                    want = mv if math.hypot(self.x - self.last_pos[0], self.y - self.last_pos[1]) > 1e-4 else want
                self.angle = (self.angle + angle_diff(want, self.angle) * min(1.0, dt * 0.01)) % math.tau
        self.check_stuck(now)
        self.last_pos = (self.x, self.y)

    def check_stuck(self, now):
        if not self.moving:
            self.stuck_t = now
            return
        if math.hypot(self.x - self.last_pos[0], self.y - self.last_pos[1]) > 0.0004:
            self.stuck_t = now
        elif now - self.stuck_t > 900:
            self.unstick_until = now + 500
            self.unstick_a = random.uniform(0, math.tau)
            self.stuck_t = now

    def wander(self, step):
        cells = self.a.reach_list
        if not cells:
            return
        if self.roam is None or (int(self.x), int(self.y)) == self.roam:
            self.roam = random.choice(cells)
        if not self.path_to(self.roam, step):
            self.roam = None

    def shoot(self, d, now):
        a = self.a
        gun = GUNS[self.weapon]
        self.next_shot = now + gun['cd'] * self.skill['cd'] * random.uniform(0.85, 1.25)
        self.shots += 1
        a.shot_fx(self.id, self.x, self.y, self.weapon)
        chance = self.skill['acc'] * max(0.2, 1.2 - d / 12)
        if self.weapon == 'shotgun':
            chance = min(0.95, chance * (1.5 if d < 3 else 0.8))
        if a.is_moving(self.target):
            chance *= 0.75
        if random.random() >= chance:
            return
        lvl = a.roster[self.id]['w'].get(self.weapon, 0)
        dmg = gun['dmg'] * (1 + UP_BONUS * lvl) * random.uniform(0.85, 1.1)
        if self.weapon == 'shotgun':
            dmg *= max(0.35, min(1.0, 1.0 - (d - 2.0) / 9.0))
        if random.random() < self.skill['hs']:
            dmg *= 2.2
        a.apply_damage(self.target, dmg, self.id, (self.x, self.y))


# =============================================================================
#  LA PARTIE
# =============================================================================
class Arena:
    def __init__(self, game, cfg, me, roster):
        self.game = game
        self.cfg = cfg
        self.me = me
        self.host = me == 'h'
        self.roster = roster
        self.avatars = {}
        self.bots = {}
        self.bot_poses = {}
        self.bot_shots_seen = {}
        self.phase = 'buy'
        self.phase_end = pg.time.get_ticks() + BUY_TIME
        self.round = 0
        self.winner = None
        self.match_winner = None
        self.feed = []
        self.levels = {'pistolet': 0}
        self.my_alive = True
        self.last_attacker = None
        self.shop_open = False
        self.shop_rects = []
        self.show_scores = False
        self.spectate = None
        self.t_send = 0
        self.flows = {}
        self.spawns = []
        self.reach_list = []
        self.closing = False

    # ------------------------------------------------------------ mise en place
    def enter(self):
        from map import LEVELS
        g = self.game
        g.arena = self                                  # (avant new_game : pas de sauvegarde de campagne)
        g.mp_lobby = False
        g.menu_active = g.difficulty_menu_active = g.chapter_menu_active = False
        g.treasures_active = g.controls_active = False
        g.loading_active = g.intro_active = g.helmet_active = False
        g.paused = False
        g.net.waiting = None
        if g.video is not None:
            g.video.release()
            g.video = None
        g.new_game('MEDIUM')
        lvl = self.cfg['lvl']
        L = LEVELS[lvl]
        g.level_states = {}
        g.level_progress = {lvl: set(L.get('gates', {}).values()) | set(L.get('fires', {}).values())}
        g.sound.stop_ambience()
        pg.mixer.music.stop()
        g.load_level(lvl, L['spawn'], L['angle'])
        m = g.map
        for pos, d in m.doors.items():                  # toutes les portes ouvertes, rien n'est verrouillé
            d['state'] = 'open'
            d['offset'] = 1.0
            m.world_map.pop(pos, None)
            m.floor_cells.add(pos)
        m.locked_doors.clear()
        m.version += 1
        m.minimap_dirty = True
        oh = g.object_handler
        oh.npc_list.clear()
        oh.npc_positions = set()
        g.pathfinding.get_graph()
        m.dirty_paths = False
        p = g.player
        p.z = m.floor_at(p.x, p.y)
        p.ammo = {'shotgun': 0, 'pistolet': AMMO_REFILL['pistolet'], 'plasma': 0, 'grenade': 0, 'extincteur': 0}
        g.weapon.unlocked_weapons = ['pistolet']
        self.compute_spawns()
        g.sound.play_level_music(lvl)
        g.sound.start_ambience()
        g.set_mouse_capture(True)
        g.object_renderer.notify("ARENE : " + L['name'], GOLD, big=True)
        g.clock.tick()

    def compute_spawns(self):
        g = self.game
        m = g.map
        graph = g.pathfinding.graph
        sx, sy = m.cfg['spawn']
        start = (int(sx), int(sy))
        reach = {start}
        q = deque([start])
        while q:
            c = q.popleft()
            for n in graph.get(c, ()):
                if n not in reach:
                    reach.add(n)
                    q.append(n)
        links = {(lx + i, ly + j) for (lx, ly) in m.links for i in range(-2, 3) for j in range(-2, 3)}
        bad = set(m.liquid) | m.stair_zone | links | set(m.fire_cells)
        self.reach_list = [c for c in reach if c not in bad] or [start]
        floor = m.floor_cells

        def openness(c):
            return sum((c[0] + i, c[1] + j) in floor for i in (-1, 0, 1) for j in (-1, 0, 1))

        cands = [c for c in self.reach_list if openness(c) >= 7] or self.reach_list
        if len(cands) > 2500:
            cands = random.sample(cands, 2500)
        pts = [random.choice(cands)]
        best = {c: (c[0] - pts[0][0]) ** 2 + (c[1] - pts[0][1]) ** 2 for c in cands}
        while len(pts) < min(16, len(cands)):
            c = max(best, key=best.get)
            if best[c] < 9:
                break
            pts.append(c)
            for o in best:
                d = (o[0] - c[0]) ** 2 + (o[1] - c[1]) ** 2
                if d < best[o]:
                    best[o] = d
        self.spawns = [(c[0] + 0.5, c[1] + 0.5) for c in pts]

    def flow_to(self, goal):
        """Champ de flux vers une case (partagé par les bots qui visent la même cible)."""
        now = pg.time.get_ticks()
        hit = self.flows.get(goal)
        if hit is not None and now - hit[0] < 800:
            return hit[1]
        graph = self.game.pathfinding.graph
        visited = {goal: None}
        q = deque([goal])
        while q:
            cur = q.popleft()
            for n in graph.get(cur, ()):
                if n not in visited:
                    visited[n] = cur
                    q.append(n)
        if len(self.flows) > 24:
            self.flows.clear()
        self.flows[goal] = (now, visited)
        return visited

    # ------------------------------------------------------------ manches (hôte)
    def new_round(self):
        now = pg.time.get_ticks()
        self.round += 1
        self.phase = 'buy'
        self.phase_end = now + BUY_TIME
        self.winner = None
        ids = list(self.roster)
        spots = list(self.spawns)
        random.shuffle(spots)
        sp = {}
        for i, cid in enumerate(ids):
            x, y = spots[i % len(spots)]
            if i >= len(spots):                              # plus de joueurs que de points : petit décalage
                x, y = x + random.uniform(-0.3, 0.3), y + random.uniform(-0.3, 0.3)
            sp[cid] = [round(x, 2), round(y, 2), round(random.uniform(0, math.tau), 2)]
        for cid, r in self.roster.items():
            r['alive'] = True
            r['hp'] = 100
        for cid, r in self.roster.items():
            if r['bot']:
                b = self.bots.get(cid) or Bot(self, cid)
                self.bots[cid] = b
                self.bot_buy(cid)
                b.spawn(*sp[cid])
        net = self.game.net
        if net.connected and 'c' in self.roster:
            net.link.send({'t': 'around', 'rd': self.round, 'sp': sp, 'r': self.roster, 'pe': BUY_TIME})
        self.apply_round(self.round, sp)

    def apply_round(self, rd, sp):
        g = self.game
        p = g.player
        self.round = rd
        self.phase = 'buy'
        self.winner = None
        me = sp.get(self.me)
        if me:
            p.x, p.y, p.angle = me
            p.z = g.map.floor_at(p.x, p.y)
        p.vx = p.vy = 0.0
        p.pitch = 0.0
        p.health = 100
        p.armor = 0
        p.recoil = 0.0
        w = g.weapon
        for gun, n in AMMO_REFILL.items():
            if gun in w.unlocked_weapons:
                p.ammo[gun] = n
        w.heat = 0.0
        w.overheat_until = 0
        w.reloading = False
        self.my_alive = True
        self.spectate = None
        self.last_attacker = None
        g.dead = False
        g.object_renderer.damage_alpha = 0
        for av in self.avatars.values():
            av.hidden = False
            av.x = None
        g.set_mouse_capture(True)
        g.object_renderer.notify(f"MANCHE {rd}  -  PHASE D'ACHAT : TOUCHE B", GOLD, big=True)

    def end_round(self, winner):
        now = pg.time.get_ticks()
        self.phase = 'end'
        self.phase_end = now + END_TIME
        self.winner = winner
        for cid, r in self.roster.items():
            money_add(r, WIN_REWARD if cid == winner else LOSS_REWARD)
        if winner is not None:
            self.roster[winner]['rw'] += 1
            if self.roster[winner]['rw'] >= self.cfg['rounds']:
                self.match_winner = winner
        self.send_state(force=True)

    def pick_enemy(self, bot):
        best, best_d = None, 1e9
        for cid, r in self.roster.items():
            if cid == bot.id or not r['alive']:
                continue
            pos = self.pos_of(cid)
            if pos is None:
                continue
            d = math.hypot(pos[0] - bot.x, pos[1] - bot.y)
            if cid == bot.target:
                d *= 0.75                                    # garde sa cible (pas de va-et-vient)
            if d < best_d:
                best, best_d = cid, d
        return best

    def pos_of(self, cid):
        g = self.game
        if cid == self.me:
            return (g.player.x, g.player.y) if self.my_alive else None
        if self.host:
            if cid == 'c':
                rem = g.net.remote
                return (rem['x'], rem['y']) if rem else None
            b = self.bots.get(cid)
            return (b.x, b.y) if b else None
        if cid == 'h':
            rem = g.net.remote
            return (rem['x'], rem['y']) if rem else None
        bp = self.bot_poses.get(cid)
        return (bp[0], bp[1]) if bp else None

    def is_moving(self, cid):
        g = self.game
        if cid == self.me:
            return g.player.moving
        if cid in ('h', 'c'):
            return bool(g.net.remote and g.net.remote.get('mv'))
        b = self.bots.get(cid)
        return bool(b and b.moving)

    # ------------------------------------------------------------ dégâts / frags
    def apply_damage(self, victim, dmg, attacker, src):
        """(hôte) Quelqu'un est touché."""
        r = self.roster.get(victim)
        if r is None or not r['alive'] or self.phase != 'fight':
            return
        g = self.game
        if victim == self.me:
            self.last_attacker = attacker
            g.player.get_damage(dmg, source=src)
        elif victim == 'c':
            if g.net.connected:
                g.net.link.send({'t': 'admg', 'd': round(float(dmg), 1), 'k': attacker,
                                 'src': [round(src[0], 2), round(src[1], 2)] if src else None})
        else:
            b = self.bots.get(victim)
            if b is not None and b.alive and b.take(dmg):
                b.alive = False
                self.kill(victim, attacker)

    def kill(self, victim, killer):
        """(hôte) Un combattant est éliminé."""
        r = self.roster.get(victim)
        if r is None or not r['alive']:
            return
        r['alive'] = False
        r['hp'] = 0
        r['d'] += 1
        if killer in self.roster and killer != victim:
            self.roster[killer]['k'] += 1
            money_add(self.roster[killer], KILL_REWARD)
        net = self.game.net
        if net.connected and 'c' in self.roster:
            net.link.send({'t': 'akill', 'k': killer, 'v': victim})
        self.on_kill(killer, victim)
        self.send_state(force=True)

    def on_kill(self, killer, victim):
        """(les deux) Fil des frags, sang, messages."""
        g = self.game
        now = pg.time.get_ticks()
        self.feed.append((now, killer, victim))
        self.feed = self.feed[-5:]
        pos = self.pos_of(victim) if victim != self.me else (g.player.x, g.player.y)
        av = self.avatars.get(victim)
        if av is not None and av.x is not None:
            pos = (av.x, av.y)
        if pos and victim != self.me:
            from sprite_object import BloodPool
            r = g.object_renderer
            away = math.atan2(pos[1] - g.player.y, pos[0] - g.player.x)
            r.spawn_blood(pos[0], pos[1], 0.5, 30, away)
            r.spawn_gibs(pos[0], pos[1], 0.5, away)
            g.object_handler.sprite_list.insert(0, BloodPool(g, pos, size=1.3))
            d = math.hypot(pos[0] - g.player.x, pos[1] - g.player.y)
            ch = g.sound.npc_death.play()
            if ch:
                ch.set_volume(max(0.15, 1 - d / 16) * g.sound.sfx_level())
        name = self.name(victim)
        if killer == self.me and victim != self.me:
            g.object_renderer.notify(f"TU AS ELIMINE {name}  +{KILL_REWARD} $", GOLD, big=True)
            g.object_renderer.hitmarker(True)

    def local_died(self):
        """Le joueur de cet ordinateur vient de mourir : il devient spectateur."""
        if not self.my_alive:
            return
        g = self.game
        self.my_alive = False
        self.shop_open = False
        g.holo.close_now()
        g.weapon.stop_hum()
        killer = self.last_attacker
        msg = f"ELIMINE PAR {self.name(killer)}" if killer and killer != self.me else "TU T'ES ELIMINE TOI-MEME"
        g.object_renderer.notify(msg, RED, big=True)
        if self.host:
            self.kill(self.me, killer)
        elif g.net.connected:
            g.net.link.send({'t': 'adie', 'k': killer})

    def hit(self, victim, dmg):
        """Le joueur local touche quelqu'un."""
        g = self.game
        p = g.player
        if self.host:
            self.apply_damage(victim, dmg, self.me, (p.x, p.y))
        elif g.net.connected:
            g.net.link.send({'t': 'ahit', 'v': victim, 'd': round(float(dmg), 1)})

    # ------------------------------------------------------------ tir du joueur local
    def find_target(self, spread_px):
        best, best_d = None, 1e9
        for cid, av in self.avatars.items():
            r = self.roster.get(cid)
            if r is None or not r['alive'] or not av.visible or not av.screen_rect or not av.los:
                continue
            rx, ry, rw, rh = av.screen_rect
            half = max(rw * 0.3, spread_px)
            tol = spread_px * 0.5
            if abs(rx + rw / 2 - HALF_WIDTH) > half:
                continue
            if not (ry + rh * 0.1 - tol <= HALF_HEIGHT <= ry + rh + tol):
                continue
            if av.dist < best_d:
                best, best_d = cid, av.dist
        if best is None:
            return None
        rx, ry, rw, rh = self.avatars[best].screen_rect
        return best, self.avatars[best], HALF_HEIGHT < ry + rh * 0.3

    def player_shot(self, gun, spread, base_dmg):
        g = self.game
        hit = self.find_target(spread)
        if hit is None:
            g.player.wall_impact()
            return
        cid, av, head = hit
        lvl = self.levels.get(gun, 0)
        dmg = base_dmg * (1 + UP_BONUS * lvl) * random.uniform(0.88, 1.12)
        if gun == 'shotgun':
            dmg *= max(0.35, min(1.0, 1.0 - (av.dist - 2.0) / 9.0))
        if head:
            dmg *= 2.2
        r = g.object_renderer
        away = math.atan2(av.y - g.player.y, av.x - g.player.x)
        r.spawn_blood(av.x, av.y, 0.75 if head else 0.5, 12 + int(dmg / 6), away)
        hp = self.roster[cid].get('hp', 100)
        r.hitmarker(dmg >= hp)
        if head:
            r.notify("TIR A LA TETE !", (255, 80, 60))
        self.hit(cid, dmg)

    def player_melee(self):
        g = self.game
        p = g.player
        best = None
        for cid, av in self.avatars.items():
            r = self.roster.get(cid)
            if r is None or not r['alive'] or av.x is None:
                continue
            d = math.hypot(av.x - p.x, av.y - p.y)
            diff = angle_diff(math.atan2(av.y - p.y, av.x - p.x), p.angle)
            if d < 1.55 and abs(diff) < 0.6 and (best is None or d < best[0]):
                best = (d, cid, av)
        if best is None:
            return False
        _, cid, av = best
        g.object_renderer.spawn_blood(av.x, av.y, 0.5, 18, math.atan2(av.y - p.y, av.x - p.x))
        g.object_renderer.hitmarker(self.roster[cid].get('hp', 100) <= 55)
        if getattr(g.sound, 'stab', None):
            g.sound.stab.play()
        self.hit(cid, 55)
        return True

    def explosion(self, x, y, radius, damage):
        """Une grenade (ou un baril) a explosé chez nous : on blesse les autres, on prévient l'autre écran."""
        g = self.game
        for cid, av in self.avatars.items():
            r = self.roster.get(cid)
            if r is None or not r['alive'] or av.x is None:
                continue
            d = math.hypot(av.x - x, av.y - y)
            if d < radius and line_of_sight(g.map, x, y, av.x, av.y):
                self.hit(cid, damage * 0.7 * (1 - d / radius) + 10)
        if g.net.connected:
            g.net.link.send({'t': 'aboom', 'x': round(x, 2), 'y': round(y, 2)})

    def shot_fx(self, cid, x, y, gun):
        """Son (selon la distance) et éclair du tir d'un bot."""
        g = self.game
        snd = {'shotgun': g.sound.shotgun, 'plasma': g.sound.plasma}.get(gun, g.sound.tir_pistolet)
        d = math.hypot(x - g.player.x, y - g.player.y)
        ch = snd.play()
        if ch:
            ch.set_volume(max(0.06, 1 - d / 18) * g.sound.sfx_level())
        av = self.avatars.get(cid)
        if av is not None:
            av.flash_until = pg.time.get_ticks() + 90

    # ------------------------------------------------------------ achats
    def buy(self, cid, item):
        """(hôte) Achat validé par l'hôte."""
        r = self.roster.get(cid)
        if r is None or self.phase != 'buy' or not r['alive']:
            return False
        price = price_of(r, item, self.round)
        if price is None or r['money'] < price:
            return False
        r['money'] -= price
        if item in ('shotgun', 'plasma'):
            r['w'][item] = 0
        elif item.startswith('up_'):
            r['w'][item[3:]] += 1
        elif item == 'armor':
            r['armr'] = self.round
        if cid == self.me:
            self.give(item)
        elif cid == 'c':
            self.game.net.link.send({'t': 'agive', 'item': item})
        else:
            b = self.bots.get(cid)
            if b is not None:
                if item == 'armor':
                    b.armor = 100
                b.weapon = best_gun(r['w'])
        self.send_state(force=True)
        return True

    def give(self, item):
        """L'objet acheté arrive dans les mains du joueur local."""
        g = self.game
        p = g.player
        w = g.weapon
        label = next((lb for it, lb, _ in SHOP if it == item), item)
        if item in ('shotgun', 'plasma'):
            if item not in w.unlocked_weapons:
                w.unlocked_weapons.append(item)
            p.ammo[item] = AMMO_REFILL[item]
            self.levels[item] = 0
            w.switch_to(item)
        elif item.startswith('up_'):
            gun = item[3:]
            self.levels[gun] = self.levels.get(gun, 0) + 1
            label = f"{GUNS[gun]['label']} NIVEAU {self.levels[gun]}"
        elif item == 'armor':
            p.armor = 100
        elif item == 'grenade':
            p.ammo['grenade'] = p.ammo.get('grenade', 0) + 1
        g.sound.pickup.play()
        g.object_renderer.notify("ACHETE : " + label, GOLD)

    def request_buy(self, item):
        g = self.game
        r = self.roster.get(self.me)
        if r is None:
            return
        if self.phase != 'buy':
            g.object_renderer.notify("ACHATS SEULEMENT PENDANT LA PHASE D'ACHAT", RED)
            return
        if item == 'grenade' and g.player.ammo.get('grenade', 0) >= 2:
            g.object_renderer.notify("TU AS DEJA 2 GRENADES", RED)
            return
        price = price_of(r, item, self.round)
        if price is None:
            g.object_renderer.notify("DEJA ACHETE / AU MAXIMUM", GREY)
            return
        if r['money'] < price:
            g.object_renderer.notify("PAS ASSEZ D'ARGENT", RED)
            g.sound.clunk.play()
            return
        if self.host:
            self.buy(self.me, item)
        elif g.net.connected:
            g.net.link.send({'t': 'abuy', 'item': item})

    def bot_buy(self, cid):
        r = self.roster[cid]
        skill = BOT_SKILL.get(self.cfg.get('skill'), BOT_SKILL['NORMAL'])
        wish = []
        if 'plasma' not in r['w']:
            wish.append('plasma')
            if 'shotgun' not in r['w'] and r['money'] < 2700:
                wish.append('shotgun')
        wish += ['armor', 'up_' + best_gun(r['w']), 'up_' + best_gun(r['w'])]
        for it in wish:
            if random.random() < skill['buy']:
                self.buy(cid, it)

    # ------------------------------------------------------------ réseau
    def name(self, cid):
        r = self.roster.get(cid)
        return r['n'] if r else '???'

    def color(self, cid):
        from playerskin import color_rgb
        r = self.roster.get(cid)
        return color_rgb(r['col']) if r else WHITE

    def send_state(self, force=False):
        g = self.game
        net = g.net
        if not self.host or not net.connected or 'c' not in self.roster:
            return
        now = pg.time.get_ticks()
        if not force and now - self.t_send < 100:
            return
        self.t_send = now
        self.roster['h']['hp'] = max(0, int(g.player.health)) if self.my_alive else 0
        bp = {cid: [round(b.x, 3), round(b.y, 3), round(b.angle, 3), int(b.moving), b.shots]
              for cid, b in self.bots.items()}
        net.link.send({'t': 'ast', 'ph': self.phase, 'pe': max(0, self.phase_end - now), 'rd': self.round,
                       'r': self.roster, 'bp': bp, 'win': self.winner, 'mw': self.match_winner})

    def on_msg(self, m):
        g = self.game
        t = m.get('t')
        if t == 'ast' and not self.host:
            self.phase = m['ph']
            self.phase_end = pg.time.get_ticks() + m.get('pe', 0)
            self.round = m.get('rd', self.round)
            self.roster = m['r']
            self.winner = m.get('win')
            self.match_winner = m.get('mw')
            self.bot_poses = m.get('bp', {})
            for cid, bp in self.bot_poses.items():          # tirs des bots : son et éclair
                if bp[4] > self.bot_shots_seen.get(cid, 0):
                    if cid in self.bot_shots_seen:
                        gun = best_gun(self.roster.get(cid, {}).get('w', {}))
                        self.shot_fx(cid, bp[0], bp[1], gun)
                    self.bot_shots_seen[cid] = bp[4]
        elif t == 'around' and not self.host:
            self.roster = m['r']
            self.phase_end = pg.time.get_ticks() + m.get('pe', BUY_TIME)
            self.apply_round(m['rd'], m['sp'])
        elif t == 'akill' and not self.host:
            r = self.roster.get(m['v'])
            if r:
                r['alive'] = False
            self.on_kill(m.get('k'), m['v'])
        elif t == 'agive' and not self.host:
            self.give(m['item'])
        elif t == 'admg' and not self.host:
            if self.my_alive:
                self.last_attacker = m.get('k')
                src = tuple(m['src']) if m.get('src') else None
                g.player.get_damage(m['d'], source=src)
        elif t == 'ahit' and self.host:
            self.apply_damage(m['v'], m['d'], 'c', self.pos_of('c'))
        elif t == 'adie' and self.host:
            self.kill('c', m.get('k'))
        elif t == 'abuy' and self.host:
            self.buy('c', m['item'])
        elif t == 'aboom':
            from sprite_object import Explosion
            g.object_handler.add_sprite(Explosion(g, (m['x'], m['y'])))
            d = math.hypot(m['x'] - g.player.x, m['y'] - g.player.y)
            ch = g.sound.boom.play()
            if ch:
                ch.set_volume(max(0.1, 1 - d / 22) * g.sound.sfx_level())
        elif t == 'aend' and not self.host:
            if self.match_winner is not None and self.phase == 'over':
                self.quit_to_lobby("MATCH TERMINE : " + self.name(self.match_winner) + " L'EMPORTE")
            else:
                self.quit_to_lobby("L'HOTE A ARRETE LE MATCH")
        elif t == 'aquit' and self.host:
            self.drop_client()

    def drop_client(self):
        if 'c' in self.roster:
            self.roster.pop('c', None)
            self.avatars.pop('c', None)
            self.game.object_renderer.notify("TON ADVERSAIRE A QUITTE L'ARENE", RED, big=True)

    def leave(self):
        """Le joueur local quitte l'arène (menu pause)."""
        g = self.game
        if g.net.connected:
            g.net.link.send({'t': 'aend'} if self.host else {'t': 'aquit'})
        g.arena = None

    def quit_to_lobby(self, msg=None):
        g = self.game
        if self.closing:
            return
        self.closing = True
        if self.host and g.net.connected:
            g.net.link.send({'t': 'aend'})
        g.arena = None
        g.paused = False
        g.back_to_menu()
        if g.net.active:
            g.lobby.open()
        if msg:
            g.net.status = msg

    # ------------------------------------------------------------ boucle
    def can_act(self):
        return self.my_alive and self.phase in ('fight', 'end') and not self.shop_open

    def pre_update(self):
        """Avant le rendu : spectateur (la caméra suit un survivant)."""
        if self.my_alive:
            return
        g = self.game
        alive = [c for c, r in self.roster.items() if r['alive'] and c != self.me and self.pos_of(c)]
        if self.spectate not in alive:
            self.spectate = alive[0] if alive else None
        for cid, av in self.avatars.items():
            av.hidden = cid == self.spectate
        if self.spectate is None:
            return
        pos = self.pos_of(self.spectate)
        p = g.player
        p.x, p.y = pos
        p.z = g.map.floor_at(*pos)
        a = self.angle_of(self.spectate)
        if a is not None:
            p.angle = a
        p.vx = p.vy = 0.0

    def angle_of(self, cid):
        g = self.game
        if cid in ('h', 'c'):
            return g.net.remote['a'] if g.net.remote else None
        if self.host:
            b = self.bots.get(cid)
            return b.angle if b else None
        bp = self.bot_poses.get(cid)
        return bp[2] if bp else None

    def update(self):
        g = self.game
        now = pg.time.get_ticks()
        net = g.net
        if self.host:
            self.roster['h']['hp'] = max(0, int(g.player.health)) if self.my_alive else 0
            if 'c' in self.roster:
                if not net.connected:
                    self.drop_client()
                elif net.remote:
                    self.roster['c']['hp'] = int(net.remote.get('hp', 100)) if self.roster['c']['alive'] else 0
            alive = [c for c, r in self.roster.items() if r['alive']]
            if self.phase == 'buy' and now >= self.phase_end:
                self.phase = 'fight'
                self.phase_end = now + ROUND_TIME
                self.send_state(force=True)
            elif self.phase == 'fight' and (len(alive) <= 1 or now >= self.phase_end):
                self.end_round(alive[0] if len(alive) == 1 else None)
            elif self.phase == 'end' and now >= self.phase_end:
                if self.match_winner is not None:
                    self.phase = 'over'
                    self.phase_end = now + OVER_TIME
                    self.send_state(force=True)
                else:
                    self.new_round()
            elif self.phase == 'over' and now >= self.phase_end:
                self.quit_to_lobby("MATCH TERMINE : " + self.name(self.match_winner) + " L'EMPORTE")
                return
            dt = g.delta_time
            for b in self.bots.values():
                b.update(dt, now, self.phase not in ('fight', 'end'))
            self.send_state()
        elif not net.connected:
            self.quit_to_lobby("CONNEXION PERDUE AVEC L'HOTE")
            return
        if self.phase == 'fight' and self.shop_open:
            self.close_shop()
        self.update_avatars()

    def update_avatars(self):
        g = self.game
        net = g.net
        for cid, r in list(self.roster.items()):
            if cid == self.me:
                continue
            av = self.avatars.get(cid)
            if av is None or av.color != r['col']:
                av = self.avatars[cid] = Avatar(g, r['col'])
            if cid in ('h', 'c'):
                rem = net.remote
                if rem is None:
                    continue
                if pg.time.get_ticks() < net.flash_until:
                    av.flash_until = net.flash_until
                av.follow(rem['x'], rem['y'], rem['a'], rem.get('mv'), r['alive'])
            elif self.host:
                b = self.bots.get(cid)
                if b:
                    av.follow(b.x, b.y, b.angle, b.moving, r['alive'])
            else:
                bp = self.bot_poses.get(cid)
                if bp:
                    av.follow(bp[0], bp[1], bp[2], bp[3], r['alive'])

    # ------------------------------------------------------------ événements
    def open_shop(self):
        g = self.game
        if not self.my_alive:
            return
        if self.phase != 'buy':
            g.object_renderer.notify("ACHATS SEULEMENT PENDANT LA PHASE D'ACHAT", RED)
            return
        self.shop_open = True
        g.set_mouse_capture(False)
        g.sound.clunk.play()

    def close_shop(self):
        self.shop_open = False
        self.game.set_mouse_capture(True)

    def handle_event(self, event):
        """Renvoie True si l'événement est pris par l'arène."""
        g = self.game
        if event.type == pg.KEYDOWN and event.key == pg.K_TAB:
            self.show_scores = True
            return True
        if event.type == pg.KEYUP and event.key == pg.K_TAB:
            self.show_scores = False
            return True
        if self.shop_open:
            if event.type == pg.KEYDOWN:
                if event.key in (pg.K_b, pg.K_ESCAPE, pg.K_RETURN):
                    self.close_shop()
                else:
                    keys = [(pg.K_1, pg.K_KP1, pg.K_AMPERSAND), (pg.K_2, pg.K_KP2, 233),
                            (pg.K_3, pg.K_KP3, pg.K_QUOTEDBL), (pg.K_4, pg.K_KP4, pg.K_QUOTE),
                            (pg.K_5, pg.K_KP5, pg.K_LEFTPAREN), (pg.K_6, pg.K_KP6, pg.K_MINUS),
                            (pg.K_7, pg.K_KP7, 232)]
                    for i, ks in enumerate(keys):
                        if event.key in ks and i < len(SHOP):
                            self.request_buy(SHOP[i][0])
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                for rect, item in self.shop_rects:
                    if rect.collidepoint(event.pos):
                        self.request_buy(item)
                        break
            return True
        if event.type == pg.KEYDOWN and event.key == pg.K_b:
            self.open_shop()
            return True
        if not self.my_alive:
            if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:      # spectateur : joueur suivant
                alive = [c for c, r in self.roster.items() if r['alive'] and c != self.me and self.pos_of(c)]
                if alive:
                    i = alive.index(self.spectate) if self.spectate in alive else -1
                    self.spectate = alive[(i + 1) % len(alive)]
                return True
            if event.type in (pg.MOUSEBUTTONDOWN, pg.KEYDOWN) and getattr(event, 'key', None) != pg.K_ESCAPE:
                return True
        return False

    # ------------------------------------------------------------ affichage
    def time_left(self):
        return max(0, self.phase_end - pg.time.get_ticks())

    def draw(self, screen):
        g = self.game
        ui = g.menu_ui
        now = pg.time.get_ticks()
        # étiquettes au-dessus des combattants visibles
        for cid, av in self.avatars.items():
            if av.visible and av.screen_rect and av.los and self.roster.get(cid, {}).get('alive'):
                x, y, w, h = av.screen_rect
                t = ui.f_hud.render(self.name(cid), True, self.color(cid))
                screen.blit(t, t.get_rect(midbottom=(x + w / 2, max(60, y - 4))))
        # bandeau du haut : manche, chrono, score
        tl = self.time_left() // 1000
        if self.phase == 'buy':
            top, col = f"PHASE D'ACHAT  {tl + 1}s   -   B : MAGASIN", GOLD
        elif self.phase == 'fight':
            top, col = f"{tl // 60}:{tl % 60:02d}", WHITE
        else:
            top, col = "FIN DE LA MANCHE", GREY
        alive = sum(1 for r in self.roster.values() if r['alive'])
        bar = pg.Surface((420, 46), pg.SRCALPHA)
        bar.fill((0, 0, 0, 140))
        screen.blit(bar, (HALF_WIDTH - 210, 6))
        t = ui.f_hud_big.render(top, True, col)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, 20)))
        t = ui.f_hud.render(f"MANCHE {self.round}   -   EN VIE : {alive}/{len(self.roster)}   -   "
                            f"{self.cfg['rounds']} MANCHES POUR GAGNER", True, GREY)
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, 40)))
        # argent
        me = self.roster.get(self.me, {})
        t = ui.f_hud_big.render(f"$ {me.get('money', 0)}", True, GOLD)
        screen.blit(t, (20, HEIGHT - 124))
        lv = self.levels.get(g.weapon.current_weapon, 0)
        if lv:
            t = ui.f_hud.render(f"{GUNS.get(g.weapon.current_weapon, {}).get('label', '')} +{lv}", True, GOLD)
            screen.blit(t, t.get_rect(bottomright=(WIDTH - 20, HEIGHT - 124)))
        # fil des frags (sous le radar)
        y = 176
        for t0, k, v in self.feed:
            if now - t0 > 6000:
                continue
            parts = [(self.name(k) if k and k != v else '', self.color(k) if k else GREY),
                     ('  >  ', GREY), (self.name(v), self.color(v))]
            surfs = [ui.f_hud.render(s, True, c) for s, c in parts if s]
            wsum = sum(s.get_width() for s in surfs)
            bg = pg.Surface((wsum + 14, 20), pg.SRCALPHA)
            bg.fill((0, 0, 0, 130))
            x = WIDTH - 14 - wsum - 14
            screen.blit(bg, (x, y))
            x += 7
            for s in surfs:
                screen.blit(s, (x, y + 2))
                x += s.get_width()
            y += 23
        # messages de fin de manche / de match
        if self.phase in ('end', 'over'):
            if self.phase == 'over' and self.match_winner is not None:
                msg = f"{self.name(self.match_winner)} REMPORTE LE MATCH !"
                c = self.color(self.match_winner)
            elif self.winner is not None:
                msg = f"{self.name(self.winner)} REMPORTE LA MANCHE"
                c = self.color(self.winner)
            else:
                msg, c = "MANCHE NULLE : PERSONNE NE SURVIT", GREY
            t = ui.f_big.render(msg, True, c)
            sh = ui.f_big.render(msg, True, (0, 0, 0))
            screen.blit(sh, sh.get_rect(center=(HALF_WIDTH + 3, int(HEIGHT * 0.32) + 3)))
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.32))))
        # spectateur
        if not self.my_alive:
            veil = pg.Surface((WIDTH, 64), pg.SRCALPHA)
            veil.fill((40, 0, 0, 150))
            screen.blit(veil, (0, HEIGHT - 150))
            t = ui.f_hud_big.render("TU ES MORT  -  EN ATTENTE DE LA FIN DE LA MANCHE", True, RED)
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, HEIGHT - 132)))
            who = self.name(self.spectate) if self.spectate else '...'
            t = ui.f_hud.render(f"SPECTATEUR : {who}   -   CLIC : JOUEUR SUIVANT   -   TAB : SCORES", True, WHITE)
            screen.blit(t, t.get_rect(center=(HALF_WIDTH, HEIGHT - 106)))
        if self.shop_open:
            self.draw_shop(screen)
        if self.show_scores or self.phase == 'over':
            self.draw_scores(screen)

    def draw_shop(self, screen):
        g = self.game
        ui = g.menu_ui
        r = self.roster.get(self.me, {})
        panel = pg.Rect(HALF_WIDTH - 290, 70, 580, 400)
        ui.holo_frame(screen, panel, GOLD, alpha=215)
        t = ui.f_head.render("MAGASIN", True, GOLD)
        screen.blit(t, t.get_rect(midtop=(panel.centerx, panel.top + 10)))
        t = ui.f_hud_big.render(f"ARGENT : $ {r.get('money', 0)}      TEMPS : {self.time_left() // 1000 + 1}s",
                                True, WHITE)
        screen.blit(t, t.get_rect(midtop=(panel.centerx, panel.top + 46)))
        self.shop_rects = []
        mx, my = pg.mouse.get_pos()
        y = panel.top + 82
        for i, (item, label, _) in enumerate(SHOP):
            price = price_of(r, item, self.round) if r else None
            if item == 'grenade' and g.player.ammo.get('grenade', 0) >= 2:
                price = None
            row = pg.Rect(panel.left + 20, y, panel.width - 40, 36)
            hover = row.collidepoint(mx, my)
            ok = price is not None and r.get('money', 0) >= price
            bg = pg.Surface(row.size, pg.SRCALPHA)
            bg.fill((255, 200, 90, 50) if hover and ok else (0, 0, 0, 90))
            screen.blit(bg, row.topleft)
            col = WHITE if ok else GREY
            if item.startswith('up_') and item[3:] in r.get('w', {}):
                label += f"  ({r['w'][item[3:]]}/{UP_MAX})"
            screen.blit(ui.f_hud_big.render(f"{i + 1}", True, GOLD), (row.left + 10, row.top + 8))
            screen.blit(ui.f_desc.render(label, True, col), (row.left + 44, row.top + 9))
            if price is None:
                owned = item in r.get('w', {}) or item == 'armor'
                pt = "ACHETE" if owned and not item.startswith('up_') else "MAX" if item.startswith('up_') and \
                    item[3:] in r.get('w', {}) else "-"
            else:
                pt = f"$ {price}"
            pts = ui.f_hud_big.render(pt, True, GOLD if ok else GREY)
            screen.blit(pts, pts.get_rect(midright=(row.right - 12, row.centery)))
            self.shop_rects.append((row, item))
            y += 41
        t = ui.f_hud.render("CHIFFRE / CLIC : ACHETER      B / ECHAP : FERMER      ARMES ET AMELIORATIONS GARDEES",
                            True, GREY)
        screen.blit(t, t.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))

    def draw_scores(self, screen):
        ui = self.game.menu_ui
        rows = sorted(self.roster.items(), key=lambda kv: (-kv[1]['rw'], -kv[1]['k'], kv[1]['d']))
        h = 70 + 28 * len(rows)
        panel = pg.Rect(HALF_WIDTH - 260, max(60, HALF_HEIGHT - h // 2), 520, h)
        ui.holo_frame(screen, panel, (120, 200, 255), alpha=215)
        cols = [(panel.left + 24, 'JOUEUR'), (panel.left + 250, 'MANCHES'), (panel.left + 340, 'FRAGS'),
                (panel.left + 410, 'MORTS'), (panel.left + 470, '$')]
        for x, lb in cols:
            screen.blit(ui.f_hud.render(lb, True, GREY), (x, panel.top + 14))
        y = panel.top + 42
        for cid, r in rows:
            c = self.color(cid) if r['alive'] else tuple(v // 2 for v in self.color(cid))
            name = r['n'] + ('  (BOT)' if r['bot'] else '') + ('  <' if cid == self.me else '')
            vals = [name, str(r['rw']), str(r['k']), str(r['d']), str(r['money'])]
            for (x, _), v in zip(cols, vals):
                screen.blit(ui.f_hud_big.render(v, True, c), (x, y))
            y += 28
