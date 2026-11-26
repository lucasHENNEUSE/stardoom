"""Mode ARENE pour STARDOOM : combats entre joueurs et bots, 4 modes de jeu.

MODES
- SURVIE            : par manches façon Counter-Strike. Phase d'achat, combat ; un joueur tué attend
                      la fin de la manche (il ne reste qu'un survivant). N manches pour gagner.
- MATCH A MORT      : réapparition 3,5 s après la mort ; le premier à N frags gagne.
- COURSE AUX ARMES  : chaque frag fait passer à l'arme suivante (pistolet, fusil d'assaut, pompe,
                      plasma, précision, couteau). Le premier à tuer au couteau gagne. Tué au couteau :
                      on recule d'une arme (humiliation).
- ROI DE LA COLLINE : une zone lumineuse ; être SEUL dedans rapporte 1 point par seconde. Elle se
                      déplace toutes les 60 s. Premier à N points.

Partout : argent à chaque frag, magasin (armes + améliorations), orbes de pouvoir (dégâts doublés,
vitesse, fantôme, bouclier, soin), séries de frags annoncées, protection à l'apparition, podium final.

L'HÔTE fait autorité (manches, argent, achats, bots, dégâts, orbes, zone). Messages réseau :
- astart / around / aspawn : lancement, nouvelle manche, réapparition du client
- ast    : 10/s, état complet (phase, chrono, combattants, bots, orbes, zone)
- ashot  : un tir (traçante, impact, son)       - ahit / admg / adie : dégâts et mort
- akill  : un frag (fil des frags, séries)      - abuy / agive : achats, objets remis au client
- aboom  : explosion                            - aend / aquit : fin du match / départ du client
"""
import math
import random
from collections import deque

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT

# ---------------------------------------------------------------- réglages
ARENA_MAPS = [200, 201, 202, 1, 2, 3, 4, 5, 6, 7, 10, 20, 21, 22, 32, 80, 81, 90, 100]
MODES = ['SURVIE', 'MATCH A MORT', 'EN EQUIPE', 'BOMBE', 'COURSE AUX ARMES', 'ROI DE LA COLLINE']
MODE_INFO = {
    'SURVIE': "Par manches : mort = spectateur jusqu'a la manche suivante",
    'MATCH A MORT': "Reapparition immediate : le premier au nombre de frags gagne",
    'EN EQUIPE': "ALPHA contre OMEGA : la premiere equipe au nombre de frags gagne",
    'BOMBE': "ALPHA pose la bombe sur A ou B, OMEGA defend et desamorce",
    'COURSE AUX ARMES': "Chaque frag = arme suivante ; gagne au couteau",
    'ROI DE LA COLLINE': "Reste SEUL dans la zone : 1 point par seconde",
}
OBJECTIVES = {'SURVIE': [3, 5, 7, 10, 15], 'MATCH A MORT': [10, 15, 20, 30, 50], 'COURSE AUX ARMES': [6],
              'EN EQUIPE': [20, 30, 50, 75, 100], 'BOMBE': [3, 5, 7, 10],
              'ROI DE LA COLLINE': [30, 60, 90, 120, 180]}
OBJ_LABEL = {'SURVIE': 'MANCHES', 'MATCH A MORT': 'FRAGS', 'COURSE AUX ARMES': 'ARMES', 'EN EQUIPE': 'FRAGS',
             'BOMBE': 'MANCHES',
             'ROI DE LA COLLINE': 'POINTS'}
BOT_LEVELS = ['FACILE', 'NORMAL', 'DIFFICILE', 'EXPERT']
BOT_SKILL = {       # précision, temps de réaction (ms), vitesse de rotation (rad/s), cadence, vitesse, tête, achats
    'FACILE':    dict(acc=0.22, react=950, turn=2.6, cd=1.6, speed=0.0021, hs=0.03, buy=0.55),
    'NORMAL':    dict(acc=0.40, react=600, turn=4.0, cd=1.25, speed=0.0025, hs=0.08, buy=0.8),
    'DIFFICILE': dict(acc=0.57, react=350, turn=6.0, cd=1.05, speed=0.0029, hs=0.15, buy=1.0),
    'EXPERT':    dict(acc=0.74, react=200, turn=9.0, cd=0.92, speed=0.0032, hs=0.25, buy=1.0),
}
BOT_NAMES = ['VIPER', 'KRAKEN', 'NOVA', 'RAZOR', 'GHOST', 'TITAN', 'ONYX', 'FURY', 'ECHO', 'BLAZE']
BOT_STYLES = ['assaut', 'brute', 'tireur']

GUNS = {            # dégâts (comme le joueur), cadence des bots (ms), distance de combat, stats affichées
    'pistolet':    {'dmg': 26, 'cd': 420, 'range': 8.0, 'label': 'PISTOLET', 'short': 'PISTOLET',
                    'stats': (0.25, 0.45, 0.45)},
    'shotgun':     {'dmg': 80, 'cd': 950, 'range': 4.0, 'label': 'FUSIL A POMPE', 'short': 'POMPE',
                    'stats': (0.75, 0.2, 0.2)},
    'mitrailleur': {'dmg': 24, 'cd': 110, 'range': 7.5, 'label': "FUSIL D'ASSAUT", 'short': 'ASSAUT',
                    'stats': (0.3, 0.95, 0.6)},
    'plasma':      {'dmg': 58, 'cd': 280, 'range': 9.0, 'label': 'FUSIL A PLASMA', 'short': 'PLASMA',
                    'stats': (0.55, 0.75, 0.7)},
    'sniper':      {'dmg': 165, 'cd': 1400, 'range': 18.0, 'label': 'FUSIL DE PRECISION', 'short': 'PRECISION',
                    'stats': (1.0, 0.1, 1.0)},
    'couteau':     {'dmg': 55, 'cd': 600, 'range': 1.2, 'label': 'COUTEAU', 'short': 'COUTEAU',
                    'stats': (0.5, 0.5, 0.05)},
}
SHOP_GUNS = ['pistolet', 'shotgun', 'mitrailleur', 'plasma', 'sniper']
GUN_PRICE = {'shotgun': 1200, 'mitrailleur': 2000, 'plasma': 2700, 'sniper': 3200}
UP_PRICE = {'pistolet': 450, 'shotgun': 700, 'mitrailleur': 800, 'plasma': 900, 'sniper': 1000}
ARMOR_PRICE, GRENADE_PRICE = 650, 300
AMMO_PRICE = 200                    # recharge de toutes les armes : achetable À TOUT MOMENT (touche B)
AMMO_REFILL = {'pistolet': 60, 'shotgun': 24, 'plasma': 90, 'mitrailleur': 120, 'sniper': 15}
GG_LADDER = ['pistolet', 'mitrailleur', 'shotgun', 'plasma', 'sniper', 'couteau']
UP_MAX = 3
UP_BONUS = 0.25                     # +25 % de dégâts par amélioration
START_MONEY = 800
KILL_REWARD = 300
WIN_REWARD = 1000
LOSS_REWARD = 450
MAX_MONEY = 16000
BUY_TIME = 9000
START_TIME = 6000
ROUND_TIME = 150000
MATCH_TIME = 600000
END_TIME = 5000
OVER_TIME = 12000
RESPAWN_MS = 3500
SHIELD_MS = 2200
BUY_WINDOW = 9000
ORB_EVERY = 22000
ORB_TIME = 15000
ORBS = {            # nom : (libellé, couleur)
    'degats': ('DEGATS x2', (255, 70, 60)),
    'vitesse': ('VITESSE', (80, 170, 255)),
    'fantome': ('FANTOME', (190, 110, 255)),
    'bouclier': ('BOUCLIER', (90, 255, 140)),
    'soin': ('SOIN', (255, 255, 255)),
}
STREAKS = {2: 'DOUBLE FRAG', 3: 'TRIPLE FRAG', 4: 'MASSACRE', 5: 'INARRETABLE', 7: 'LEGENDAIRE',
           10: 'DIVIN'}

TEAM_MODES = ('EN EQUIPE', 'BOMBE')
TEAMS = {'A': ('ALPHA', 'ROUGE', (240, 80, 64)), 'B': ('OMEGA', 'BLEU', (80, 150, 255))}
PLANT_MS = 3200
DEFUSE_MS = 5000
BOMB_TIMER = 40000
BOMB_RADIUS = 7.0
SITE_R = 2.3
BOMB_ROUND_TIME = 120000

GOLD = (255, 205, 90)
WHITE = (235, 240, 245)
GREY = (150, 150, 158)
RED = (230, 60, 50)
GREEN = (120, 255, 160)


def money_add(r, amount):
    r['money'] = min(MAX_MONEY, r['money'] + amount)


def new_entry(name, color, bot=False):
    return {'n': name, 'col': color, 'bot': bot, 'alive': True, 'hp': 100, 'money': START_MONEY,
            'k': 0, 'd': 0, 'rw': 0, 'pts': 0, 'gg': 0, 'life': 0, 'w': {'pistolet': 0}, 'armr': -1,
            'sh': False, 'pw': {}, 'cw': 'pistolet', 'tm': None,
            'st': {'hs': 0, 'dmg': 0, 'sk': 0, 'cur': 0, 'shots': 0, 'hits': 0}}


def price_of(r, item, rnd):
    """Prix d'un objet pour ce combattant, ou None s'il ne peut pas l'acheter."""
    w = r['w']
    if item in GUN_PRICE:
        return None if item in w else GUN_PRICE[item]
    if item.startswith('up_'):
        gun = item[3:]
        if gun not in w or w[gun] >= UP_MAX:
            return None
        return UP_PRICE[gun] * (w[gun] + 1)
    if item == 'armor':
        return None if r.get('armr') == rnd else ARMOR_PRICE
    if item == 'grenade':
        return GRENADE_PRICE
    if item == 'ammo':
        return AMMO_PRICE
    return None


def best_gun(owned, style='assaut'):
    order = {'assaut': ['plasma', 'mitrailleur', 'shotgun', 'sniper'],
             'brute': ['shotgun', 'plasma', 'mitrailleur', 'sniper'],
             'tireur': ['sniper', 'plasma', 'mitrailleur', 'shotgun']}.get(style, ['plasma', 'mitrailleur'])
    return next((g for g in order if g in owned), 'pistolet')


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


def ray_to_wall(gmap, x, y, a, max_d=25.0):
    """Point d'impact d'un tir dans la direction a (premier mur)."""
    ca, sa = math.cos(a), math.sin(a)
    d = 0.0
    wm = gmap.world_map
    while d < max_d:
        d += 0.1
        if (int(x + ca * d), int(y + sa * d)) in wm:
            break
    return x + ca * (d - 0.08), y + sa * (d - 0.08)


def angle_diff(a, b):
    return (a - b + math.pi) % math.tau - math.pi


# =============================================================================
#  LANCEMENT
# =============================================================================
def start_host(game, cfg):
    """L'hôte (ou un joueur seul contre des bots) lance l'arène."""
    net = game.net
    o = game.options
    cfg.setdefault('mode', 'SURVIE')
    cfg.setdefault('rounds', 5)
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
    if cfg['mode'] in TEAM_MODES:                       # deux équipes : ALPHA (rouge) / OMEGA (bleu)
        roster['h']['tm'] = 'A'
        if 'c' in roster:
            roster['c']['tm'] = 'A' if cfg.get('allies') else 'B'
        for cid, r in roster.items():
            if r['bot']:
                na = sum(1 for x in roster.values() if x['tm'] == 'A')
                nb = sum(1 for x in roster.values() if x['tm'] == 'B')
                r['tm'] = 'A' if na <= nb else 'B'
        for r in roster.values():
            r['col'] = TEAMS[r['tm']][1]
    if net.connected:
        net.link.send({'t': 'astart', 'cfg': cfg, 'r': roster})
    arena = Arena(game, cfg, 'h', roster)
    arena.enter()
    arena.begin()
    return arena


def start_client(game, cfg, roster):
    arena = Arena(game, cfg, 'c', roster)
    arena.enter()
    return arena


# =============================================================================
#  AFFICHAGE D'UN COMBATTANT (autre joueur ou bot) : soldat animé, arme en main
# =============================================================================
AV_H = 0.6          # hauteur d'un soldat (les yeux du joueur sont à 0,5 : taille humaine)


class Avatar:
    def __init__(self, game, color):
        from sprite_object import SpriteObject
        from playerskin import player_views
        self.game = game
        self.color = color
        img = player_views(color)[0]
        self.obj = SpriteObject(game, pos=(0, 0), scale=AV_H, shift=0.5 / AV_H - 0.5, image=img)
        self.x = self.y = None
        self.visible = False
        self.screen_rect = None
        self.hidden = False
        self.flash_until = 0
        self.los = False
        self.los_t = 0
        self.run = 0.0
        self.view = 0
        self.weapon = 'pistolet'
        self.fx_cache = {}
        self.last_hp = 100
        self.hit_until = 0
        self.was_alive = True
        self.dead_t = 0
        self.ragdoll = None          # pantin 3D qui tombe (voir ragdoll.py)
        from soldier3d import Soldier3D
        self.body = Soldier3D()      # squelette 3D animé du soldat vivant (voir soldier3d.py)
        import ragdoll
        ragdoll.textures(color)      # découpe les membres maintenant : pas d'à-coup au premier frag
        self.a = 0.0
        self.death = None            # façon de mourir en cours (voir soldier.death_style)
        self.death_info = None       # (instant, arme, tête, position du tueur) reçu avec le frag
        self.dead_pos = (0.0, 0.0)
        self.fall_dir = 0.0
        self.fired = set()
        self.seed = random.randrange(1000)

    @property
    def dist(self):
        if self.x is None:
            return 99.0
        p = self.game.player
        return math.hypot(self.x - p.x, self.y - p.y)

    def muzzle_world(self, a):
        """Bout du canon de l'arme 3D (départ des traçantes)."""
        if self.body.muzzle is not None and self.was_alive:
            return self.body.muzzle
        g = self.game
        x, y = (self.x, self.y) if self.x is not None else (0, 0)
        return (x + math.cos(a) * 0.22, y + math.sin(a) * 0.22, g.map.floor_at(x, y) + 0.4)

    def _fx(self, img, kind):
        key = (id(img), kind)
        out = self.fx_cache.get(key)
        if out is None:
            out = img.copy()
            if kind == 'ghost':
                out.fill((120, 110, 160, 70), special_flags=pg.BLEND_RGBA_MULT)
            elif kind == 'shield':
                out.fill((40, 90, 170), special_flags=pg.BLEND_RGB_ADD)
            elif kind == 'rage':
                out.fill((90, 10, 0), special_flags=pg.BLEND_RGB_ADD)
            if len(self.fx_cache) > 80:
                self.fx_cache.clear()
            self.fx_cache[key] = out
        return out

    # ------------------------------------------------------------------ mort
    def start_death(self, now, info=None):
        """Le soldat vient d'être tué : choisit comment il meurt et lance les effets du premier instant."""
        from soldier import death_style
        g = self.game
        p = g.player
        weapon, hs, kpos = (info[1], info[2], info[3]) if info else (None, False, None)
        if kpos is None:
            kpos = (p.x, p.y)
        dist = math.hypot(self.x - kpos[0], self.y - kpos[1])
        self.death = death_style(weapon, hs, dist)
        self.death_weapon = weapon
        self.dead_t = now
        self.dead_pos = (self.x, self.y)
        self.fired = set()
        away = math.atan2(self.y - kpos[1], self.x - kpos[0])
        self.fall_dir = away + random.uniform(-0.45, 0.45)
        if self.death == 'kneel':
            self.fall_dir = away + math.pi + random.uniform(-0.3, 0.3)     # s'écroule vers son tueur
        self.away = away
        import ragdoll
        b = self.body
        old = self.ragdoll
        if old is not None and not old.dead:             # relancé avec la bonne arme (frag arrivé après) :
            old.dead = True                              # on repart de là où le corps en est
            pose = [q[:3] for q in old.pts]
            gun = (old.gun[0][:3], old.gun[1][:3]) if old.gun else None
            vel = (0.0, 0.0)
        elif b.pts is not None:                          # on part de la pose exacte du soldat
            pose, gun, vel = b.pts, b.gun, b.vel
        else:
            pose = gun = None
            vel = (0.0, 0.0)
        self.ragdoll = ragdoll.spawn(g, self.x, self.y, self.a, self.color, self.weapon, self.death, away,
                                     pose, gun, vel)
        r = g.object_renderer
        oh = g.object_handler
        x, y = self.x, self.y
        fz = g.map.floor_at(x, y)
        d = math.hypot(x - p.x, y - p.y)
        vol = max(0.15, 1 - d / 16) * g.sound.sfx_level()
        ch = g.sound.npc_death.play()
        if ch:
            ch.set_volume(vol)
        if self.death == 'gib':                          # déchiqueté à bout portant
            r.spawn_gibs(x, y, 0.35, away)
            r.spawn_gibs(x, y, 0.2, away)
            r.spawn_blood_mist(x, y, 0.35, 10)
            oh.scatter_chunks(x, y, away)
            from sprite_object import BloodPool
            oh.sprite_list.insert(0, BloodPool(g, (x, y), size=1.9))
            self.splat_wall(away)
            self.play('splat', vol)
        elif self.death == 'headshot':
            big = weapon == 'sniper'
            r.spawn_blood(x, y, fz + 0.52, 40 if big else 22, away)
            r.spawn_blood_mist(x, y, fz + 0.52, 8 if big else 4)
            if big:
                self.splat_wall(away)
        elif self.death == 'vaporize':
            r.spawn_sparks(x, y, fz + 0.35, away + math.pi, blue=True)
            r.spawn_sparks(x, y, fz + 0.5, away, blue=True)
            self.play('zap', vol * 0.7)
            self.play('crackle', vol * 0.6)
        else:
            r.spawn_blood(x, y, fz + 0.38, 26 if self.death == 'blown' else 16, away)
            if self.death == 'blown':
                r.spawn_blood_mist(x, y, fz + 0.38, 4)
                self.splat_wall(away)

    def play(self, name, vol):
        snd = getattr(self.game.sound, name, None)
        if snd:
            ch = snd.play()
            if ch:
                ch.set_volume(vol)

    def splat_wall(self, away):
        """Le sang gicle sur le mur derrière la victime."""
        g = self.game
        for dist in (0.6, 1.0, 1.5):
            cell = (int(self.x + math.cos(away) * dist), int(self.y + math.sin(away) * dist))
            if cell in g.map.world_map:
                g.map.bloody_wall(cell)
                break

    def follow(self, x, y, a, moving, alive, weapon='pistolet', fx=None, hp=100):
        g = self.game
        o = self.obj
        if self.x is None or math.hypot(x - self.x, y - self.y) > 3:
            self.x, self.y = x, y
        k = min(1.0, g.delta_time * 0.015)
        nx = self.x + (x - self.x) * k
        ny = self.y + (y - self.y) * k
        self.run += math.hypot(nx - self.x, ny - self.y) * 4.2
        self.x, self.y = nx, ny
        if alive:
            self.a = a
        o.x, o.y = self.x, self.y
        self.visible = False
        self.screen_rect = None
        now = pg.time.get_ticks()
        if not alive:
            if self.was_alive:                               # il vient de tomber
                self.was_alive = False
                info = self.death_info
                self.start_death(now, info if info and now - info[0] < 1500 else None)
            return                                           # le pantin (ragdoll.py) prend le relais
        if not self.was_alive:                               # réapparition : taille normale
            self.was_alive = True
            self.ragdoll = None                              # le corps reste au sol, indépendant
            self.death = None
            self.death_info = None
            o.SPRITE_SCALE = AV_H
            o.SPRITE_HEIGHT_SHIFT = 0.5 / AV_H - 0.5
            self.last_hp = hp
        if hp < self.last_hp - 1:
            self.hit_until = now + 220                       # touché : il sursaute
        self.last_hp = hp
        if self.hidden:
            return
        self.weapon = weapon
        p = g.player
        fx = fx or ()
        if 'fantome' in fx and random.random() < 0.15:
            return                                       # scintille : par moments invisible
        look = 'ghost' if 'fantome' in fx else 'shield' if 'shield' in fx and (now // 90) % 2 else \
            'rage' if 'degats' in fx and (now // 160) % 2 else None
        self.draw_body(now, a, moving, weapon, look)
        if self.visible:
            from fx3d import shadow
            shadow(g, self.x, self.y, 0.24, 130 if 'fantome' not in fx else 40)
        if now - self.los_t > 150:
            self.los_t = now
            self.los = line_of_sight(g.map, p.x, p.y, self.x, self.y)

    def draw_body(self, now, a, moving, weapon, look=None):
        """Le soldat en 3D : pose animée (soldier3d) dessinée membre par membre (ragdoll.render_body)."""
        from ragdoll import render_body
        from fx3d import project
        g = self.game
        b = self.body
        fire_age = now - (self.flash_until - 70) if self.flash_until else -1
        hit_age = now - (self.hit_until - 220) if self.hit_until else -1
        b.pose(self.x, self.y, g.map.floor_at(self.x, self.y), a, weapon if weapon in GUNS else 'pistolet',
               moving, self.run, now, g.delta_time, fire_age, hit_age, self.seed % 7)
        if self.dist > 26:
            return
        self.screen_rect = render_body(g, b.pts, b.fwd, self.color, (weapon, b.gun[0], b.gun[1]), fx=look)
        self.visible = self.screen_rect is not None
        if self.visible and now < self.flash_until and weapon != 'couteau':      # éclair au bout du canon
            P = project(g, *b.muzzle)
            if P:
                r = max(4, int(rcmod_dist() / P[2] * 0.035))
                surf = pg.Surface((r * 4, r * 4), pg.SRCALPHA)
                pg.draw.circle(surf, (255, 200, 90, 150), (r * 2, r * 2), r * 2)
                pg.draw.circle(surf, (255, 240, 180, 230), (r * 2, r * 2), int(r * 1.1))
                pg.draw.circle(surf, (255, 255, 255, 255), (r * 2, r * 2), max(2, r // 2))
                g.raycasting.objects_to_render.append((P[2] - 0.02, surf, (P[0] - r * 2, P[1] - r * 2)))


def rcmod_dist():
    import raycasting
    return raycasting.SCREEN_DIST


class OrbSprite:
    """Orbe de pouvoir : sphère lumineuse qui flotte et tourne, avec son initiale."""
    _IMGS = {}

    def __init__(self, game, kind, x, y):
        from sprite_object import SpriteObject
        self.kind = kind
        img = self.image(kind)
        self.obj = SpriteObject(game, pos=(x, y), scale=0.32, shift=1.1, image=img)
        self.obj.emit_light = True
        self.obj.bob = 0.05
        self.expired = False

    @classmethod
    def image(cls, kind):
        if kind not in cls._IMGS:
            label, col = ORBS[kind]
            n = 96
            s = pg.Surface((n, n), pg.SRCALPHA)
            for r in range(46, 0, -2):
                a = int(255 * (1 - r / 46) ** 0.7)
                c = tuple(min(255, int(v * (0.5 + 0.5 * (1 - r / 46)) + 60 * (1 - r / 46))) for v in col)
                pg.draw.circle(s, (*c, a), (n // 2, n // 2), r)
            pg.draw.circle(s, (255, 255, 255, 230), (n // 2 - 12, n // 2 - 14), 7)
            f = pg.font.SysFont('dejavusansmono,consolas,monospace', 30, bold=True)
            t = f.render(label[0], True, (20, 20, 30))
            s.blit(t, t.get_rect(center=(n // 2, n // 2 + 2)))
            cls._IMGS[kind] = s
        return cls._IMGS[kind]

    def update(self):
        self.obj.get_sprite()
        if self.obj.visible:
            from fx3d import shadow
            shadow(self.obj.game, self.obj.x, self.obj.y, 0.2, 70)


class BombSprite:
    """La bombe posée ou lâchée au sol : boîtier, écran du compte à rebours, LED rouge qui clignote."""
    _IMGS = None

    def __init__(self, game):
        from sprite_object import SpriteObject
        if BombSprite._IMGS is None:
            imgs = []
            for led in (False, True):
                s = pg.Surface((80, 56), pg.SRCALPHA)
                pg.draw.rect(s, (40, 42, 38), (4, 14, 72, 40), border_radius=5)
                pg.draw.rect(s, (12, 12, 12), (4, 14, 72, 40), 2, border_radius=5)
                for i in range(3):                           # bâtons d'explosif
                    pg.draw.rect(s, (150, 60, 40), (8 + i * 22, 30, 18, 22), border_radius=4)
                pg.draw.rect(s, (8, 20, 10), (18, 16, 44, 14))
                pg.draw.rect(s, (90, 255, 120), (21, 19, 38, 8))
                pg.draw.line(s, (220, 40, 40), (10, 16), (30, 2), 2)
                pg.draw.line(s, (40, 120, 230), (70, 16), (50, 2), 2)
                pg.draw.circle(s, (255, 40, 30) if led else (80, 10, 10), (66, 22), 5)
                if led:
                    pg.draw.circle(s, (255, 120, 90, 120), (66, 22), 10)
                imgs.append(s)
            BombSprite._IMGS = imgs
        self.obj = SpriteObject(game, pos=(0, 0), scale=0.22, shift=1.75, image=BombSprite._IMGS[0])
        self.obj.emit_light = True

    def set(self, x, y, led):
        self.obj.x, self.obj.y = x, y
        self.obj.image = BombSprite._IMGS[1 if led else 0]

    def update(self):
        self.obj.get_sprite()
        if self.obj.visible:
            from fx3d import shadow
            shadow(self.obj.game, self.obj.x, self.obj.y, 0.22, 110)


class Beacon:
    """Colonne de lumière au centre de la zone (ROI DE LA COLLINE)."""

    def __init__(self, game):
        from sprite_object import SpriteObject
        w, h = 160, 400
        s = pg.Surface((w, h), pg.SRCALPHA)
        for x in range(w):
            k = 1 - abs(x - w / 2) / (w / 2)
            core = max(0.0, 1 - abs(x - w / 2) / 10)
            for y in range(0, h, 4):
                a = int(min(255, 120 * k ** 3 * (0.3 + 0.7 * (y / h)) + 230 * core))
                s.fill((255, 255, 255, a), (x, y, 1, 4))
        self.base = s
        self.obj = SpriteObject(game, pos=(0, 0), scale=2.4, shift=-0.42, image=s)
        self.obj.emit_light = True
        self.color = None

    def set(self, x, y, col):
        self.obj.x, self.obj.y = x, y
        if col != self.color:
            self.color = col
            img = self.base.copy()
            img.fill((*col, 255), special_flags=pg.BLEND_RGBA_MULT)
            self.obj.image = img

    def update(self):
        self.obj.get_sprite()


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
        self.style = random.choice(BOT_STYLES)
        self.target = None
        self.seen_since = None
        self.next_shot = 0
        self.burst = 0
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
        self.goal = None
        self.acting = False

    def spawn(self, x, y, a):
        self.x, self.y, self.angle = x, y, a
        self.last_pos = (x, y)
        self.hp = 100
        self.alive = True
        r = self.a.roster[self.id]
        self.armor = 100 if r.get('armr') == self.a.life_key(self.id) else 0
        self.weapon = self.a.weapon_for(self.id)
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

    def step_toward(self, tx, ty, step, away=False):
        a = math.atan2(ty - self.y, tx - self.x) + (math.pi if away else 0)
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
            return (int(self.x), int(self.y)) == goal_cell
        self.step_toward(nxt[0] + 0.5, nxt[1] + 0.5, step)
        return True

    def face_motion(self, dt):
        mx, my = self.x - self.last_pos[0], self.y - self.last_pos[1]
        if math.hypot(mx, my) > 1e-4:
            want = math.atan2(my, mx)
            self.angle = (self.angle + angle_diff(want, self.angle) * min(1.0, dt * 0.01)) % math.tau

    # ------------------------------------------------------------ IA
    def update(self, dt, now, frozen):
        self.moving = False
        if not self.alive or frozen:
            return
        a = self.a
        if now >= self.next_think or self.target not in a.roster or not a.roster[self.target]['alive']:
            self.next_think = now + 350
            self.target = a.pick_enemy(self)
        step = self.speed * dt * (1.45 if 'vitesse' in a.roster[self.id]['pw'] else 1.0)
        if now < self.unstick_until:                         # coincé : petit pas de côté
            self.try_move(math.cos(self.unstick_a) * step, math.sin(self.unstick_a) * step)
            self.moving = True
            self.last_pos = (self.x, self.y)
            return
        tpos = a.pos_of(self.target) if self.target else None
        d = math.hypot(tpos[0] - self.x, tpos[1] - self.y) if tpos else 99
        self.acting = a.bot_should_act(self)
        if self.acting:                                       # pose / désamorce : immobile
            self.last_pos = (self.x, self.y)
            if tpos and now - self.los_t > 150:
                self.los_t = now
                self.los = line_of_sight(a.game.map, self.x, self.y, *tpos)
            return
        if tpos and now - self.los_t > 150:
            self.los_t = now
            self.los = line_of_sight(a.game.map, self.x, self.y, *tpos)
            if self.los and 'fantome' in a.roster[self.target]['pw'] and d > 4 and random.random() < 0.7:
                self.los = False                             # un fantôme se repère mal de loin
        if tpos and self.los:
            self.fight(tpos, d, dt, now, step)
        else:
            self.seen_since = None
            goal = a.bot_goal(self, tpos)
            if goal is None or not self.path_to(goal, step):
                self.wander(step)
            self.face_motion(dt)
        self.check_stuck(now)
        self.last_pos = (self.x, self.y)

    def fight(self, tpos, d, dt, now, step):
        tx, ty = tpos
        if self.seen_since is None:
            self.seen_since = now
        want = math.atan2(ty - self.y, tx - self.x)
        diff = angle_diff(want, self.angle)
        turn = self.skill['turn'] * dt / 1000
        self.angle = (self.angle + max(-turn, min(turn, diff))) % math.tau
        gun = GUNS[self.weapon]
        rng = gun['range']
        if self.weapon == 'couteau':
            self.step_toward(tx, ty, step * 1.15)            # charge au couteau
        elif self.weapon == 'sniper' and d < 5:
            self.step_toward(tx, ty, step, away=True)        # le tireur garde ses distances
        elif d > rng:
            self.step_toward(tx, ty, step)
        else:                                                # à distance de tir : on se décale
            if now > self.strafe_t:
                self.strafe_t = now + random.randint(500, 1300)
                self.strafe_dir = random.choice((-1, 1, 0))
            if self.strafe_dir and self.weapon != 'sniper':
                sa = want + self.strafe_dir * math.pi / 2
                self.try_move(math.cos(sa) * step * 0.7, math.sin(sa) * step * 0.7)
                self.moving = True
        react = self.skill['react'] * (1.4 if self.weapon == 'sniper' else 1)
        if now - self.seen_since > react and abs(diff) < 0.22 and now >= self.next_shot:
            if self.weapon == 'couteau':
                if d < 1.3:
                    self.next_shot = now + gun['cd']
                    self.a.apply_damage(self.target, gun['dmg'], self.id, (self.x, self.y), 'couteau', False)
                    snd = getattr(self.a.game.sound, 'stab', None)
                    if snd:
                        snd.play()
            else:
                self.shoot(d, now)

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
        cd = gun['cd'] * self.skill['cd'] * random.uniform(0.85, 1.25)
        if self.weapon == 'mitrailleur':                     # rafales de 4 à 7 balles
            self.burst += 1
            if self.burst >= random.randint(4, 7):
                self.burst = 0
                cd += random.randint(350, 700)
        self.next_shot = now + cd
        r = a.roster[self.id]
        r['st']['shots'] += 1
        chance = self.skill['acc'] * max(0.2, 1.2 - d / 12)
        if self.weapon == 'shotgun':
            chance = min(0.95, chance * (1.5 if d < 3 else 0.8))
        elif self.weapon == 'sniper':
            chance = min(0.92, self.skill['acc'] * 1.35)
        elif self.weapon == 'mitrailleur':
            chance *= 0.7
        if a.is_moving(self.target):
            chance *= 0.75
        hit = random.random() < chance
        tpos = a.pos_of(self.target)
        if hit and tpos:
            end = (tpos[0] + random.uniform(-0.12, 0.12), tpos[1] + random.uniform(-0.12, 0.12))
        else:
            ex, ey = ray_to_wall(a.game.map, self.x, self.y, self.angle + random.uniform(-0.12, 0.12))
            end = (ex, ey)
        a.shot_event(self.id, (self.x, self.y), end, self.weapon, hit, self.angle)
        if not hit:
            return
        lvl = r['w'].get(self.weapon, 0)
        dmg = gun['dmg'] * (1 + UP_BONUS * lvl) * random.uniform(0.85, 1.1)
        if self.weapon == 'shotgun':
            dmg *= max(0.35, min(1.0, 1.0 - (d - 2.0) / 9.0))
        hs = random.random() < self.skill['hs'] * (1.6 if self.weapon == 'sniper' else 1)
        if hs:
            dmg *= 2.2
        a.apply_damage(self.target, dmg, self.id, (self.x, self.y), self.weapon, hs)


# =============================================================================
#  LA PARTIE
# =============================================================================
class Arena:
    def __init__(self, game, cfg, me, roster):
        self.game = game
        self.cfg = cfg
        self.mode = cfg.get('mode', 'SURVIE')
        self.goal = cfg.get('rounds', 5)
        self.me = me
        self.host = me == 'h'
        self.roster = roster
        self.avatars = {}
        self.bots = {}
        self.bot_poses = {}
        self.phase = 'buy' if self.survival else 'start'
        self.phase_end = pg.time.get_ticks() + (BUY_TIME if self.survival else START_TIME)
        self.round = 0
        self.winner = None
        self.match_winner = None
        self.feed = []
        self.levels = {'pistolet': 0}
        self.my_alive = True
        self.last_attacker = None
        self.last_hit = {}
        self.shop_open = False
        self.shop_rects = []
        self.show_scores = False
        self.spectate = None
        self.t_send = 0
        self.flows = {}
        self.spawns = []
        self.reach_list = []
        self.closing = False
        self.respawn_at = {}
        self.shield_until = {}
        self.buy_until = {}
        self.my_buy_until = 0
        self.my_death_t = 0
        self.orbs = {}              # id -> [type, x, y]
        self.orb_sprites = {}
        self.orb_seq = 0
        self.next_orb = 0
        self.zone = None            # [x, y, porteur, contesté]
        self.zone_next = 0
        self.zone_tick = 0
        self.beacon = None
        self.radar_ping = {}
        self.banner = None          # (texte, couleur, instant)
        self.first_blood = False
        self.applied_gg = None
        self.last_beep = None
        self.items0 = []
        self.items_due = {}
        self.items_check = 0
        self.confetti = []
        self.team_rw = {'A': 0, 'B': 0}     # manches gagnées par équipe (BOMBE)
        self.team_spawns = {}
        self.sites = {}             # 'A' / 'B' -> [x, y]
        self.bomb = None            # {'st': 'carried'/'dropped'/'planted', 'c', 'x', 'y', 'site', 'left', 'p', 'dp'}
        self.acting = {}            # cid -> touche E maintenue (poser / désamorcer)
        self.my_acting = False
        self.target_site = 'A'
        self.bomb_sprite = None
        self.last_bomb_beep = 0
        from arena_ui import ArenaUI
        self.ui = ArenaUI(self)

    @property
    def survival(self):
        """Modes par manches (pas de réapparition) : SURVIE et BOMBE."""
        return self.mode in ('SURVIE', 'BOMBE')

    @property
    def team_mode(self):
        return self.mode in TEAM_MODES

    @property
    def bomb_mode(self):
        return self.mode == 'BOMBE'

    def team_of(self, cid):
        r = self.roster.get(cid)
        return r.get('tm') if r else None

    def allies(self, a, b):
        return self.team_mode and a != b and self.team_of(a) is not None and self.team_of(a) == self.team_of(b)

    @property
    def gungame(self):
        return self.mode == 'COURSE AUX ARMES'

    @property
    def koth(self):
        return self.mode == 'ROI DE LA COLLINE'

    def life_key(self, cid):
        return self.round if self.survival else self.roster[cid].get('life', 0)

    def knife_only(self):
        r = self.roster.get(self.me)
        return self.gungame and r is not None and GG_LADDER[min(r['gg'], len(GG_LADDER) - 1)] == 'couteau'

    def weapon_for(self, cid):
        r = self.roster[cid]
        if self.gungame:
            return GG_LADDER[min(r['gg'], len(GG_LADDER) - 1)]
        b = self.bots.get(cid)
        return best_gun(r['w'], b.style if b else 'assaut')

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
        m.explored.update((x, y) for y in range(m.rows) for x in range(m.cols))      # carte connue de tous
        p = g.player
        p.z = m.floor_at(p.x, p.y)
        p.ammo = {'shotgun': 0, 'pistolet': AMMO_REFILL['pistolet'], 'plasma': 0, 'grenade': 0, 'extincteur': 0,
                  'mitrailleur': 0, 'sniper': 0}
        g.weapon.unlocked_weapons = ['pistolet']
        self.items0 = [(k, pos) for k, pos in L.get('items', []) if k in ('medkit', 'medkit_small', 'armor', 'grenade')]
        self.compute_spawns()
        g.sound.play_level_music(lvl)
        g.sound.start_ambience()
        g.set_mouse_capture(True)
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
        self.open_cells = cands
        if len(cands) > 2500:
            cands = random.Random(len(cands)).sample(cands, 2500)
        rng = random.Random(self.cfg['lvl'])
        pts = [rng.choice(cands)]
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
        if self.team_mode and len(self.spawns) >= 2:        # deux bases opposées
            a0 = self.spawns[0]
            b0 = max(self.spawns, key=lambda q: (q[0] - a0[0]) ** 2 + (q[1] - a0[1]) ** 2)
            half = max(2, len(self.spawns) // 2)
            for tm, base in (('A', a0), ('B', b0)):
                self.team_spawns[tm] = sorted(self.spawns, key=lambda q: (q[0] - base[0]) ** 2 + (q[1] - base[1]) ** 2)[:half]
        if self.bomb_mode:
            self.compute_sites()

    def compute_sites(self):
        """Sites de pose A et B : du côté des défenseurs (OMEGA), loin l'un de l'autre."""
        ba, bb = self.team_spawns['A'][0], self.team_spawns['B'][0]
        dab = math.hypot(ba[0] - bb[0], ba[1] - bb[1]) or 1
        cands = []
        for c in self.open_cells:
            x, y = c[0] + 0.5, c[1] + 0.5
            da, db = math.hypot(x - ba[0], y - ba[1]), math.hypot(x - bb[0], y - bb[1])
            if db > 5 and da > dab * 0.45:
                cands.append((da - db * 1.2, (x, y)))
        cands.sort(reverse=True)
        pts = [p for _, p in cands] or [bb]
        a = pts[0]
        b = next((p for p in pts if math.hypot(p[0] - a[0], p[1] - a[1]) > max(10, dab * 0.45)),
                 max(pts, key=lambda p: math.hypot(p[0] - a[0], p[1] - a[1])))
        self.sites = {'A': [round(a[0], 2), round(a[1], 2)], 'B': [round(b[0], 2), round(b[1], 2)]}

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

    # ------------------------------------------------------------ début de partie (hôte)
    def begin(self):
        if self.survival:
            self.new_round()
            return
        now = pg.time.get_ticks()
        self.phase = 'start'
        self.phase_end = now + START_TIME
        sp = self.spread_spawns(list(self.roster))
        for cid in self.roster:
            self.spawn_one(cid, sp[cid], send=False)
        net = self.game.net
        if net.connected and 'c' in self.roster:
            net.link.send({'t': 'around', 'rd': 0, 'sp': sp, 'r': self.roster, 'pe': START_TIME})
        self.next_orb = now + START_TIME + 8000
        if self.koth:
            self.move_zone()

    def spread_spawns(self, ids):
        if self.team_mode and self.team_spawns:
            sp = {}
            for tm in ('A', 'B'):
                mates = [c for c in ids if self.team_of(c) == tm]
                spots = list(self.team_spawns[tm])
                random.shuffle(spots)
                for i, cid in enumerate(mates):
                    x, y = spots[i % len(spots)]
                    if i >= len(spots):
                        x, y = x + random.uniform(-0.4, 0.4), y + random.uniform(-0.4, 0.4)
                    bx, by = self.team_spawns['B' if tm == 'A' else 'A'][0]
                    sp[cid] = [round(x, 2), round(y, 2), round(math.atan2(by - y, bx - x), 2)]
            return sp
        spots = list(self.spawns)
        random.shuffle(spots)
        sp = {}
        for i, cid in enumerate(ids):
            x, y = spots[i % len(spots)]
            if i >= len(spots):
                x, y = x + random.uniform(-0.3, 0.3), y + random.uniform(-0.3, 0.3)
            sp[cid] = [round(x, 2), round(y, 2), round(random.uniform(0, math.tau), 2)]
        return sp

    def spawn_point_for(self, cid):
        """Point d'apparition le plus éloigné des ennemis vivants."""
        enemies = [self.pos_of(c) for c, r in self.roster.items() if c != cid and r['alive']
                   and not self.allies(c, cid)]
        enemies = [e for e in enemies if e]
        best, best_d = None, -1
        pool = self.team_spawns.get(self.team_of(cid)) if self.team_mode else None
        for sx, sy in (pool or self.spawns):
            d = min((math.hypot(sx - ex, sy - ey) for ex, ey in enemies), default=99)
            d += random.uniform(0, 3)
            if d > best_d:
                best, best_d = (sx, sy), d
        x, y = best
        return [round(x, 2), round(y, 2), round(random.uniform(0, math.tau), 2)]

    def spawn_one(self, cid, sp, send=True):
        """(hôte) Fait (ré)apparaître un combattant."""
        now = pg.time.get_ticks()
        r = self.roster[cid]
        r['alive'] = True
        r['hp'] = 100
        r['life'] = r.get('life', 0) + 1
        r['sh'] = True
        r['st']['cur'] = 0
        self.shield_until[cid] = now + SHIELD_MS
        self.buy_until[cid] = now + BUY_WINDOW
        self.respawn_at.pop(cid, None)
        if r['bot']:
            b = self.bots.get(cid) or Bot(self, cid)
            self.bots[cid] = b
            if not self.gungame:
                self.bot_buy(cid)
            b.spawn(*sp)
            r['cw'] = b.weapon
        elif cid == self.me:
            self.apply_spawn(sp)
        elif send and self.game.net.connected:
            self.game.net.link.send({'t': 'aspawn', 'sp': sp, 'r': self.roster})

    def apply_spawn(self, sp):
        """Le joueur local (ré)apparaît."""
        g = self.game
        p = g.player
        p.x, p.y, p.angle = sp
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
        self.my_buy_until = pg.time.get_ticks() + BUY_WINDOW
        g.dead = False
        g.object_renderer.damage_alpha = 0
        for av in self.avatars.values():
            av.hidden = False
        g.scope.reset()
        g.set_mouse_capture(True)
        self.applied_gg = None

    # ------------------------------------------------------------ manches (SURVIE, hôte)
    def new_round(self):
        now = pg.time.get_ticks()
        self.round += 1
        self.phase = 'buy'
        self.phase_end = now + BUY_TIME
        self.winner = None
        sp = self.spread_spawns(list(self.roster))
        for cid, r in self.roster.items():
            r['alive'] = True
            r['hp'] = 100
            r['st']['cur'] = 0
        for cid, r in self.roster.items():
            if r['bot']:
                b = self.bots.get(cid) or Bot(self, cid)
                self.bots[cid] = b
                self.bot_buy(cid)
                b.spawn(*sp[cid])
                r['cw'] = b.weapon
        if self.bomb_mode:
            attackers = [c for c, r in self.roster.items() if r['tm'] == 'A']
            carrier = random.choice(attackers) if attackers else None
            x, y = sp[carrier][:2] if carrier else (0, 0)
            self.bomb = {'st': 'carried', 'c': carrier, 'x': x, 'y': y, 'site': None, 'left': BOMB_TIMER,
                         'p': 0.0, 'dp': 0.0}
            self.target_site = random.choice(['A', 'B'])
            self.acting = {}
        net = self.game.net
        if net.connected and 'c' in self.roster:
            net.link.send({'t': 'around', 'rd': self.round, 'sp': sp, 'r': self.roster, 'pe': BUY_TIME,
                           'bomb': self.bomb, 'sites': self.sites})
        self.apply_round(self.round, sp)
        self.next_orb = now + BUY_TIME + 15000

    def apply_round(self, rd, sp):
        self.round = rd
        self.phase = 'buy' if self.survival else 'start'
        self.winner = None
        me = sp.get(self.me)
        if me:
            self.apply_spawn(me)
        if self.bomb_mode:
            tm = self.team_of(self.me)
            role = "ATTAQUE : POSE LA BOMBE SUR A OU B" if tm == 'A' else "DEFENSE : PROTEGE LES SITES A ET B"
            self.game.object_renderer.notify(f"MANCHE {rd}  -  {role}", TEAMS[tm][2] if tm else GOLD, big=True)
        elif self.survival:
            self.game.object_renderer.notify(f"MANCHE {rd}  -  PHASE D'ACHAT : TOUCHE B", GOLD, big=True)

    def end_round_team(self, tm, why=''):
        """(hôte) BOMBE : une équipe remporte la manche."""
        now = pg.time.get_ticks()
        self.phase = 'end'
        self.phase_end = now + END_TIME + 1000
        self.winner = tm
        self.team_rw[tm] += 1
        for cid, r in self.roster.items():
            money_add(r, WIN_REWARD if r['tm'] == tm else LOSS_REWARD)
        if self.team_rw[tm] >= self.goal:
            self.match_winner = tm
        self.acting = {}
        self.bomb_event('win', None, tm=tm, why=why)
        self.send_state(force=True)

    def end_round(self, winner):
        now = pg.time.get_ticks()
        self.phase = 'end'
        self.phase_end = now + END_TIME
        self.winner = winner
        for cid, r in self.roster.items():
            money_add(r, WIN_REWARD if cid == winner else LOSS_REWARD)
        if winner is not None:
            self.roster[winner]['rw'] += 1
            if self.roster[winner]['rw'] >= self.goal:
                self.match_winner = winner
        self.send_state(force=True)

    def leader(self):
        if self.team_mode:
            return 'A' if self.team_score('A') >= self.team_score('B') else 'B'
        key = {'MATCH A MORT': lambda r: (r['k'], -r['d']), 'ROI DE LA COLLINE': lambda r: (r['pts'], r['k']),
               'COURSE AUX ARMES': lambda r: (r['gg'], r['k']), 'SURVIE': lambda r: (r['rw'], r['k'])}[self.mode]
        return max(self.roster, key=lambda c: key(self.roster[c])) if self.roster else None

    def finish_match(self, winner):
        now = pg.time.get_ticks()
        self.match_winner = winner
        self.phase = 'over'
        self.phase_end = now + OVER_TIME
        self.send_state(force=True)

    # ------------------------------------------------------------ cibles (bots)
    def pick_enemy(self, bot):
        best, best_d = None, 1e9
        for cid, r in self.roster.items():
            if cid == bot.id or not r['alive'] or self.allies(cid, bot.id):
                continue
            pos = self.pos_of(cid)
            if pos is None:
                continue
            d = math.hypot(pos[0] - bot.x, pos[1] - bot.y)
            if cid == bot.target:
                d *= 0.75                                    # garde sa cible (pas de va-et-vient)
            if 'fantome' in r['pw']:
                d *= 1.8
            if d < best_d:
                best, best_d = cid, d
        return best

    def bot_goal(self, bot, tpos):
        """Où va un bot qui ne voit personne : objectif de la bombe, orbe proche, zone, ou sa cible."""
        if self.bomb_mode:
            goal = self.bot_bomb_goal(bot)
            if goal is not None:
                if goal == (int(bot.x), int(bot.y)) or goal not in self.game.pathfinding.graph:
                    return None
                return goal
        for oid, (kind, ox, oy) in self.orbs.items():
            if math.hypot(ox - bot.x, oy - bot.y) < 9:
                return (int(ox), int(oy))
        if self.koth and self.zone and (tpos is None or random.random() < 0.7 or
                                        math.hypot(tpos[0] - bot.x, tpos[1] - bot.y) > 10):
            zx, zy = self.zone[0], self.zone[1]
            if math.hypot(zx - bot.x, zy - bot.y) < 1.6:
                return None
            if bot.goal is None or math.hypot(bot.goal[0] + 0.5 - zx, bot.goal[1] + 0.5 - zy) > 2.4:
                bot.goal = (int(zx + random.uniform(-1.5, 1.5)), int(zy + random.uniform(-1.5, 1.5)))
                if bot.goal not in self.game.pathfinding.graph:
                    bot.goal = (int(zx), int(zy))
            return bot.goal
        return (int(tpos[0]), int(tpos[1])) if tpos else None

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

    def angle_of(self, cid):
        g = self.game
        if cid == self.me:
            return g.player.angle
        if cid in ('h', 'c'):
            return g.net.remote['a'] if g.net.remote else None
        if self.host:
            b = self.bots.get(cid)
            return b.angle if b else None
        bp = self.bot_poses.get(cid)
        return bp[2] if bp else None

    # ------------------------------------------------------------ dégâts / frags
    def apply_damage(self, victim, dmg, attacker, src, weapon='pistolet', hs=False):
        """(hôte) Quelqu'un est touché."""
        r = self.roster.get(victim)
        if r is None or not r['alive'] or self.phase != 'fight':
            return
        now = pg.time.get_ticks()
        if now < self.shield_until.get(victim, 0):
            return                                           # protection d'apparition
        if self.allies(attacker, victim):
            return                                           # pas de tirs amis
        ar = self.roster.get(attacker)
        if ar is not None:
            if 'degats' in ar['pw']:
                dmg *= 2
            if attacker != victim:
                ar['st']['dmg'] += int(min(dmg, max(1, r.get('hp', 100))))
                ar['st']['hits'] += 1
                if hs:
                    ar['st']['hs'] += 1
                self.shield_until.pop(attacker, None)        # tirer annule sa protection
                ar['sh'] = False
        self.last_hit[victim] = (attacker, weapon, hs)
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
        now = pg.time.get_ticks()
        r['alive'] = False
        r['hp'] = 0
        r['d'] += 1
        r['st']['cur'] = 0
        r['pw'] = {}
        _, weapon, hs = self.last_hit.get(victim, (killer, 'pistolet', False))
        streak = 0
        fb = False
        if killer in self.roster and killer != victim:
            kr = self.roster[killer]
            kr['k'] += 1
            kr['st']['cur'] += 1
            streak = kr['st']['cur']
            kr['st']['sk'] = max(kr['st']['sk'], streak)
            money_add(kr, KILL_REWARD)
            if not self.first_blood:
                self.first_blood = fb = True
            if self.gungame:
                if weapon == 'couteau' and GG_LADDER[min(kr['gg'], 5)] != 'couteau':
                    r['gg'] = max(0, r['gg'] - 1)            # humiliation : la victime recule
                kr['gg'] += 1
                if kr['gg'] >= len(GG_LADDER):
                    kr['gg'] = len(GG_LADDER) - 1
                    self.finish_match(killer)
                elif killer in self.bots:
                    self.bots[killer].weapon = self.weapon_for(killer)
                    kr['cw'] = self.bots[killer].weapon
            elif self.mode == 'MATCH A MORT' and kr['k'] >= self.goal:
                self.finish_match(killer)
            elif self.mode == 'EN EQUIPE' and self.team_score(kr['tm']) >= self.goal:
                self.finish_match(kr['tm'])
        if self.bomb_mode and self.bomb and self.bomb['st'] == 'carried' and self.bomb.get('c') == victim:
            pos = self.pos_of(victim) or (self.bomb['x'], self.bomb['y'])
            if victim == self.me:
                pos = (self.game.player.x, self.game.player.y)
            self.bomb.update(st='dropped', c=None, x=pos[0], y=pos[1], p=0)
            self.bomb_event('drop', victim)
        if not self.survival and self.phase != 'over':
            self.respawn_at[victim] = now + RESPAWN_MS
        msg = {'t': 'akill', 'k': killer, 'v': victim, 'w': weapon, 'hs': hs, 'sk': streak, 'fb': fb}
        net = self.game.net
        if net.connected and 'c' in self.roster:
            net.link.send(msg)
        self.on_kill(msg)
        self.send_state(force=True)

    def on_kill(self, m):
        """(les deux) Fil des frags, sang, annonces."""
        g = self.game
        killer, victim = m.get('k'), m['v']
        now = pg.time.get_ticks()
        self.feed.append((now, killer, victim, m.get('w', ''), m.get('hs')))
        self.feed = self.feed[-6:]
        av = self.avatars.get(victim)
        pos = (av.x, av.y) if av is not None and av.x is not None else self.pos_of(victim)
        if pos and victim != self.me:
            kpos = (g.player.x, g.player.y) if killer == self.me else self.pos_of(killer) if killer else None
            info = (now, m.get('w'), bool(m.get('hs')), kpos)
            if av is not None and av.x is not None:
                av.death_info = info
                if not av.was_alive and now - av.dead_t < 400:
                    av.start_death(now, info)                # l'état « mort » est arrivé avant le frag
            else:
                from sprite_object import BloodPool
                away = math.atan2(pos[1] - g.player.y, pos[0] - g.player.x)
                g.object_renderer.spawn_blood(pos[0], pos[1], 0.35, 30, away)
                g.object_handler.sprite_list.insert(0, BloodPool(g, pos, size=1.3))
        name = self.name(victim)
        sk = m.get('sk', 0)
        if killer == self.me and victim != self.me:
            snd = getattr(g.sound, 'kill_ding', None)
            if snd:
                snd.play()
            extra = '  TETE !' if m.get('hs') else ''
            g.object_renderer.notify(f"TU AS ELIMINE {name}  +{KILL_REWARD} $" + extra, GOLD, big=True)
            g.object_renderer.hitmarker(True)
            title = STREAKS.get(sk)
            if m.get('fb'):
                title = 'PREMIER SANG'
            if title:
                self.banner = (title, (255, 90, 40), now)
                s = getattr(g.sound, 'streak', None)
                if s:
                    s.play()
            if self.gungame:
                nxt = self.roster.get(self.me, {}).get('gg', 0)
                if m.get('w') == 'couteau' and victim != self.me:
                    self.banner = ('HUMILIATION !', (255, 90, 200), now)
        elif sk >= 5 and killer in self.roster:
            g.object_renderer.notify(f"{self.name(killer)} : {STREAKS.get(sk, 'SERIE DE ' + str(sk))} !",
                                     self.color(killer), big=True)
        if victim == self.me and not self.survival:
            self.spectate = killer if killer in self.roster and killer != self.me else None

    def local_died(self):
        """Le joueur de cet ordinateur vient de mourir."""
        if not self.my_alive:
            return
        g = self.game
        self.my_alive = False
        self.my_death_t = pg.time.get_ticks()
        self.shop_open = False
        g.holo.close_now()
        g.weapon.stop_hum()
        g.scope.reset()
        killer = self.last_attacker
        msg = f"ELIMINE PAR {self.name(killer)}" if killer and killer != self.me else "TU T'ES ELIMINE TOI-MEME"
        g.object_renderer.notify(msg, RED, big=True)
        if not self.survival and killer in self.roster and killer != self.me:
            self.spectate = killer
        if self.host:
            self.kill(self.me, killer)
        elif g.net.connected:
            g.net.link.send({'t': 'adie', 'k': killer})

    def hit(self, victim, dmg, weapon='pistolet', hs=False):
        """Le joueur local touche quelqu'un."""
        g = self.game
        p = g.player
        if self.host:
            self.apply_damage(victim, dmg, self.me, (p.x, p.y), weapon, hs)
        elif g.net.connected:
            g.net.link.send({'t': 'ahit', 'v': victim, 'd': round(float(dmg), 1), 'w': weapon, 'hs': hs})

    # ------------------------------------------------------------ tirs (traçantes, impacts, sons)
    def shot_event(self, shooter, a, b, gun, hit, ang=None):
        """Un tir a eu lieu : on l'affiche ici et on prévient l'autre ordinateur."""
        self.show_shot(shooter, a, b, gun, hit, ang)
        net = self.game.net
        if net.connected and ('c' in self.roster or not self.host):
            net.link.send({'t': 'ashot', 's': shooter, 'a': [round(a[0], 2), round(a[1], 2)],
                           'b': [round(b[0], 2), round(b[1], 2)], 'w': gun, 'h': bool(hit)})

    def show_shot(self, shooter, a, b, gun, hit, ang=None):
        g = self.game
        now = pg.time.get_ticks()
        self.radar_ping[shooter] = now
        if shooter == self.me:
            return
        av = self.avatars.get(shooter)
        if ang is None:
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
        if av is not None and av.x is not None:
            start = av.muzzle_world(ang)
            av.flash_until = now + (110 if gun == 'sniper' else 70)
        else:
            start = (a[0], a[1], g.map.floor_at(*a) + 0.4)
        end_z = g.map.floor_at(*b) + (0.38 if hit else random.uniform(0.2, 0.6))
        col = {'plasma': (120, 190, 255), 'sniper': (230, 240, 255)}.get(gun, (255, 220, 140))
        if gun != 'couteau':
            g.fx3d.tracer(start, (b[0], b[1], end_z), col, 260 if gun == 'sniper' else 110,
                          3 if gun == 'sniper' else 2)
            if gun in ('mitrailleur', 'pistolet', 'sniper'):
                g.fx3d.casing(start[0], start[1], start[2] - 0.05, ang)
            dl = math.hypot(a[0] - g.player.x, a[1] - g.player.y)
            if dl < 12 and line_of_sight(g.map, g.player.x, g.player.y, a[0], a[1]):
                g.raycasting.flash = max(g.raycasting.flash, (0.22 if gun == 'sniper' else 0.12) * (1 - dl / 12))
            if not hit:
                g.fx3d.impact(b[0], b[1], end_z)
        snd = {'shotgun': g.sound.shotgun, 'plasma': g.sound.plasma, 'sniper': getattr(g.sound, 'sniper_shot', None),
               'mitrailleur': random.choice(g.sound.rifle_shots) if getattr(g.sound, 'rifle_shots', None) else None
               }.get(gun, g.sound.tir_pistolet)
        if snd is not None and gun != 'couteau':
            d = math.hypot(a[0] - g.player.x, a[1] - g.player.y)
            ch = snd.play()
            if ch:
                ch.set_volume(max(0.06, 1 - d / (30 if gun == 'sniper' else 18)) * g.sound.sfx_level())

    # ------------------------------------------------------------ tir du joueur local
    def find_target(self, spread_px):
        best, best_d = None, 1e9
        for cid, av in self.avatars.items():
            r = self.roster.get(cid)
            if r is None or not r['alive'] or not av.visible or not av.screen_rect or not av.los:
                continue
            if self.allies(cid, self.me):
                continue                                     # on ne tire pas sur ses coéquipiers
            rx, ry, rw, rh = av.screen_rect
            half = max(rw * 0.22, spread_px)
            tol = spread_px * 0.5
            if abs(rx + rw / 2 - HALF_WIDTH) > half:
                continue
            if not (ry + rh * 0.05 - tol <= HALF_HEIGHT <= ry + rh + tol):
                continue
            if av.dist < best_d:
                best, best_d = cid, av.dist
        if best is None:
            return None
        rx, ry, rw, rh = self.avatars[best].screen_rect
        return best, self.avatars[best], HALF_HEIGHT < ry + rh * 0.24

    def player_shot(self, gun, spread, base_dmg):
        g = self.game
        p = g.player
        hit = self.find_target(spread)
        if self.host:
            self.roster[self.me]['st']['shots'] += 1
        if hit is None:
            g.player.wall_impact()
            d = 20.0
            try:
                d = float(g.raycasting.depths[len(g.raycasting.depths) // 2])
            except Exception:
                pass
            ex, ey = ray_to_wall(g.map, p.x, p.y, p.angle, min(25.0, d + 0.3))
            g.fx3d.impact(ex, ey, g.map.floor_at(ex, ey) + 0.5 + p.pitch / 600)
            self.shot_event(self.me, (p.x, p.y), (ex, ey), gun, False, p.angle)
            return
        cid, av, head = hit
        lvl = self.levels.get(gun, 0)
        dmg = base_dmg * (1 + UP_BONUS * lvl) * random.uniform(0.88, 1.12)
        if gun == 'shotgun':
            dmg *= max(0.35, min(1.0, 1.0 - (av.dist - 2.0) / 9.0))
        if head:
            dmg *= 2.2
        if 'degats' in self.roster.get(self.me, {}).get('pw', {}):
            shown = dmg * 2
        else:
            shown = dmg
        r = g.object_renderer
        away = math.atan2(av.y - p.y, av.x - p.x)
        z = g.map.floor_at(av.x, av.y) + (0.54 if head else 0.36)
        r.spawn_blood(av.x, av.y, z, 12 + int(dmg / 6), away)
        hp = self.roster[cid].get('hp', 100)
        r.hitmarker(shown >= hp)
        g.fx3d.number(av.x, av.y, z + 0.25, int(shown), (255, 70, 50) if head else (255, 230, 90), big=head)
        snd = getattr(g.sound, 'hit_tick', None)
        if snd:
            snd.play()
        if head:
            r.notify("TIR A LA TETE !", (255, 80, 60))
        self.shot_event(self.me, (p.x, p.y), (av.x, av.y), gun, True, p.angle)
        self.hit(cid, dmg, gun, head)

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
        g.object_renderer.spawn_blood(av.x, av.y, g.map.floor_at(av.x, av.y) + 0.35, 18, math.atan2(av.y - p.y, av.x - p.x))
        g.object_renderer.hitmarker(self.roster[cid].get('hp', 100) <= 55)
        g.fx3d.number(av.x, av.y, g.map.floor_at(av.x, av.y) + 0.7, 55, (255, 120, 200), big=True)
        if getattr(g.sound, 'stab', None):
            g.sound.stab.play()
        self.hit(cid, 55, 'couteau', False)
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
                self.hit(cid, damage * 0.7 * (1 - d / radius) + 10, 'grenade', False)
        if g.net.connected:
            g.net.link.send({'t': 'aboom', 'x': round(x, 2), 'y': round(y, 2)})

    def speed_mult(self):
        r = self.roster.get(self.me)
        return 1.45 if r and 'vitesse' in r['pw'] else 1.0

    # ------------------------------------------------------------ achats
    def can_buy(self, cid, item=None):
        if item == 'ammo':                                   # les munitions : quand on veut
            r = self.roster.get(cid)
            return bool(r and r['alive'])
        if self.gungame:
            return False
        if self.survival:
            return self.phase == 'buy'
        if self.phase == 'start':
            return True
        if cid == self.me and not self.host:
            return pg.time.get_ticks() < self.my_buy_until
        return pg.time.get_ticks() < self.buy_until.get(cid, 0)

    def buy_time_left(self):
        if self.survival or self.phase == 'start':
            return self.time_left()
        until = self.my_buy_until if not self.host else self.buy_until.get(self.me, 0)
        return max(0, until - pg.time.get_ticks())

    def buy(self, cid, item):
        """(hôte) Achat validé par l'hôte."""
        r = self.roster.get(cid)
        if r is None or not r['alive'] or not self.can_buy(cid, item):
            return False
        price = price_of(r, item, self.life_key(cid))
        if price is None or r['money'] < price:
            return False
        r['money'] -= price
        if item in GUN_PRICE:
            r['w'][item] = 0
        elif item.startswith('up_'):
            r['w'][item[3:]] += 1
        elif item == 'armor':
            r['armr'] = self.life_key(cid)
        if cid == self.me:
            self.give(item)
        elif cid == 'c':
            self.game.net.link.send({'t': 'agive', 'item': item})
        else:
            b = self.bots.get(cid)
            if b is not None:
                if item == 'armor':
                    b.armor = 100
                b.weapon = self.weapon_for(cid)
                r['cw'] = b.weapon
        self.send_state(force=True)
        return True

    def give(self, item):
        """L'objet arrive dans les mains du joueur local."""
        g = self.game
        p = g.player
        w = g.weapon
        label = GUNS.get(item, {}).get('label', item.upper())
        if item in GUN_PRICE:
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
            label = 'GILET PARE-BALLES'
        elif item == 'grenade':
            p.ammo['grenade'] = p.ammo.get('grenade', 0) + 1
            label = 'GRENADE'
        elif item == 'ammo':                                 # toutes les armes possédées : chargeurs pleins
            for gun in w.unlocked_weapons:
                if gun in AMMO_REFILL:
                    p.ammo[gun] = max(p.ammo.get(gun, 0), AMMO_REFILL[gun])
            label = 'MUNITIONS RECHARGEES'
        elif item == 'heal':
            p.health = 100
            label = 'SOIN COMPLET'
        g.sound.pickup.play()
        g.object_renderer.notify(("ACHETE : " if item not in ('heal',) else "") + label, GOLD)

    def request_buy(self, item):
        g = self.game
        r = self.roster.get(self.me)
        if r is None:
            return
        if not self.can_buy(self.me, item):
            g.object_renderer.notify("HORS PHASE D'ACHAT : SEULES LES MUNITIONS SONT EN VENTE", RED)
            return
        if item == 'grenade' and g.player.ammo.get('grenade', 0) >= 2:
            g.object_renderer.notify("TU AS DEJA 2 GRENADES", RED)
            return
        price = price_of(r, item, self.life_key(self.me))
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
        b = self.bots.get(cid)
        style = b.style if b else 'assaut'
        skill = BOT_SKILL.get(self.cfg.get('skill'), BOT_SKILL['NORMAL'])
        pref = {'assaut': ['mitrailleur', 'plasma'], 'brute': ['shotgun', 'plasma'],
                'tireur': ['sniper', 'mitrailleur']}[style]
        wish = [g for g in pref if g not in r['w']][:1]
        best = best_gun(r['w'], style)
        wish += ['armor', 'up_' + best, 'up_' + best]
        for it in wish:
            if random.random() < skill['buy']:
                price = price_of(r, it, self.life_key(cid))
                if price is not None and r['money'] >= price:
                    r['money'] -= price
                    if it in GUN_PRICE:
                        r['w'][it] = 0
                    elif it.startswith('up_'):
                        r['w'][it[3:]] += 1
                    elif it == 'armor':
                        r['armr'] = self.life_key(cid)

    # ------------------------------------------------------------ orbes de pouvoir (hôte)
    def update_orbs(self, now, dt):
        if self.phase != 'fight':
            return
        if now >= self.next_orb and len(self.orbs) < 2 and self.open_cells:
            self.next_orb = now + ORB_EVERY + random.randint(-4000, 4000)
            c = random.choice(self.open_cells)
            kind = random.choice(list(ORBS))
            self.orb_seq += 1
            self.orbs[str(self.orb_seq)] = [kind, c[0] + 0.5, c[1] + 0.5]
            self.send_state(force=True)
        for oid, (kind, ox, oy) in list(self.orbs.items()):
            for cid, r in self.roster.items():
                if not r['alive']:
                    continue
                pos = self.pos_of(cid)
                if pos and math.hypot(pos[0] - ox, pos[1] - oy) < 0.7:
                    self.orbs.pop(oid, None)
                    self.grant_orb(cid, kind)
                    break
        for r in self.roster.values():                        # durée des pouvoirs
            for k in list(r['pw']):
                r['pw'][k] -= dt
                if r['pw'][k] <= 0:
                    del r['pw'][k]
            if r['sh']:
                pass

    def grant_orb(self, cid, kind):
        r = self.roster[cid]
        g = self.game
        if kind in ('degats', 'vitesse', 'fantome'):
            r['pw'][kind] = ORB_TIME
        elif kind == 'bouclier':
            if cid == self.me:
                g.player.armor = 100
            elif cid == 'c':
                g.net.link.send({'t': 'agive', 'item': 'armor'})
            elif cid in self.bots:
                self.bots[cid].armor = 100
        elif kind == 'soin':
            r['hp'] = 100
            if cid == self.me:
                g.player.health = 100
            elif cid == 'c':
                g.net.link.send({'t': 'agive', 'item': 'heal'})
            elif cid in self.bots:
                self.bots[cid].hp = 100
        msg = {'t': 'aorb', 'c': cid, 'k': kind}
        if g.net.connected and 'c' in self.roster:
            g.net.link.send(msg)
        self.on_orb(msg)
        self.send_state(force=True)

    def on_orb(self, m):
        g = self.game
        label, col = ORBS[m['k']]
        snd = getattr(g.sound, 'power_up', None)
        if m['c'] == self.me:
            if snd:
                snd.play()
            self.banner = (label + ' !', col, pg.time.get_ticks())
        else:
            g.object_renderer.notify(f"{self.name(m['c'])} : {label}", col)

    def sync_orb_sprites(self):
        g = self.game
        for oid in list(self.orb_sprites):
            if oid not in self.orbs:
                self.orb_sprites.pop(oid).expired = True
        for oid, (kind, x, y) in self.orbs.items():
            if oid not in self.orb_sprites:
                self.orb_sprites[oid] = OrbSprite(g, kind, x, y)
        for sp in self.orb_sprites.values():
            sp.update()

    # ------------------------------------------------------------ roi de la colline (hôte)
    def move_zone(self):
        now = pg.time.get_ticks()
        cands = self.open_cells or self.reach_list
        old = self.zone
        for _ in range(30):
            c = random.choice(cands)
            if old is None or math.hypot(c[0] - old[0], c[1] - old[1]) > 10:
                break
        self.zone = [c[0] + 0.5, c[1] + 0.5, None, False]
        self.zone_next = now + 60000
        self.send_state(force=True)
        msg = "LA ZONE SE DEPLACE !" if old else "ZONE : RESTE SEUL DEDANS POUR MARQUER"
        self.game.object_renderer.notify(msg, WHITE)

    def update_zone(self, now):
        if not self.koth or self.zone is None or self.phase != 'fight':
            return
        if now >= self.zone_next:
            self.move_zone()
        if now - self.zone_tick < 1000:
            return
        self.zone_tick = now
        inside = [c for c, r in self.roster.items() if r['alive'] and self.pos_of(c)
                  and math.hypot(self.pos_of(c)[0] - self.zone[0], self.pos_of(c)[1] - self.zone[1]) < 2.6]
        self.zone[2] = inside[0] if len(inside) == 1 else None
        self.zone[3] = len(inside) > 1
        if len(inside) == 1:
            r = self.roster[inside[0]]
            r['pts'] += 1
            if r['pts'] >= self.goal:
                self.finish_match(inside[0])

    # ------------------------------------------------------------ réseau
    def name(self, cid):
        if cid in TEAMS:
            return TEAMS[cid][0]
        r = self.roster.get(cid)
        return r['n'] if r else '???'

    def color(self, cid):
        from playerskin import color_rgb
        if cid in TEAMS:
            return TEAMS[cid][2]
        r = self.roster.get(cid)
        return color_rgb(r['col']) if r else WHITE

    def team_score(self, tm):
        if self.bomb_mode:
            return self.team_rw.get(tm, 0)
        return sum(r['k'] for r in self.roster.values() if r.get('tm') == tm)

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
        bp = {cid: [round(b.x, 3), round(b.y, 3), round(b.angle, 3), int(b.moving)]
              for cid, b in self.bots.items()}
        net.link.send({'t': 'ast', 'ph': self.phase, 'pe': max(0, self.phase_end - now), 'rd': self.round,
                       'r': self.roster, 'bp': bp, 'win': self.winner, 'mw': self.match_winner,
                       'orbs': self.orbs, 'zone': self.zone, 'bomb': self.bomb, 'sites': self.sites,
                       'trw': self.team_rw})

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
            self.orbs = m.get('orbs', {})
            self.zone = m.get('zone')
            self.bomb = m.get('bomb')
            self.sites = m.get('sites') or self.sites
            self.team_rw = m.get('trw', self.team_rw)
        elif t == 'around' and not self.host:
            self.roster = m['r']
            self.bomb = m.get('bomb')
            self.sites = m.get('sites') or self.sites
            self.phase_end = pg.time.get_ticks() + m.get('pe', BUY_TIME)
            self.apply_round(m['rd'], m['sp'])
        elif t == 'aspawn' and not self.host:
            self.roster = m.get('r', self.roster)
            self.apply_spawn(m['sp'])
        elif t == 'akill' and not self.host:
            r = self.roster.get(m['v'])
            if r:
                r['alive'] = False
            self.on_kill(m)
        elif t == 'aorb' and not self.host:
            self.on_orb(m)
        elif t == 'abomb' and not self.host:
            self.on_bomb(m)
        elif t == 'aact' and self.host:
            self.acting['c'] = bool(m.get('on'))
        elif t == 'ashot':
            if self.host and m['s'] == 'c':
                self.roster['c']['st']['shots'] += 1
            self.show_shot(m['s'], m['a'], m['b'], m.get('w', 'pistolet'), m.get('h'))
        elif t == 'agive' and not self.host:
            self.give(m['item'])
        elif t == 'admg' and not self.host:
            if self.my_alive:
                self.last_attacker = m.get('k')
                src = tuple(m['src']) if m.get('src') else None
                g.player.get_damage(m['d'], source=src)
        elif t == 'ahit' and self.host:
            self.apply_damage(m['v'], m['d'], 'c', self.pos_of('c'), m.get('w', 'pistolet'), m.get('hs', False))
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
        self.cleanup()

    def cleanup(self):
        g = self.game
        import ragdoll
        ragdoll.clear()
        for sp in self.orb_sprites.values():
            sp.expired = True
        g.fx3d.clear()
        g.fx3d.rings.clear()
        g.scope.reset()
        g.wheel.open = False
        g.arena = None

    def quit_to_lobby(self, msg=None):
        g = self.game
        if self.closing:
            return
        self.closing = True
        if self.host and g.net.connected:
            g.net.link.send({'t': 'aend'})
        self.cleanup()
        g.paused = False
        g.back_to_menu()
        if g.net.active:
            g.lobby.open()
        if msg:
            g.net.status = msg

    # ------------------------------------------------------------ boucle
    def can_act(self):
        return self.my_alive and self.phase in ('fight', 'end') and not self.shop_open and not self.busy()

    def pre_update(self):
        """Avant le rendu : spectateur (la caméra suit un survivant, ou son tueur)."""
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

    def update(self):
        g = self.game
        now = pg.time.get_ticks()
        net = g.net
        dt = g.delta_time
        if self.host:
            self.roster['h']['hp'] = max(0, int(g.player.health)) if self.my_alive else 0
            self.roster['h']['cw'] = g.weapon.current_weapon
            if 'c' in self.roster:
                if not net.connected:
                    self.drop_client()
                elif net.remote:
                    self.roster['c']['hp'] = int(net.remote.get('hp', 100)) if self.roster['c']['alive'] else 0
                    self.roster['c']['cw'] = net.remote.get('w', 'pistolet')
            for cid in list(self.shield_until):
                if now >= self.shield_until[cid]:
                    self.shield_until.pop(cid)
                    if cid in self.roster:
                        self.roster[cid]['sh'] = False
            self.update_phase(now)
            if self.closing:
                return
            for cid, t0 in list(self.respawn_at.items()):
                if now >= t0 and cid in self.roster and self.phase in ('fight', 'start'):
                    self.spawn_one(cid, self.spawn_point_for(cid))
            for b in self.bots.values():
                b.update(dt, now, self.phase not in ('fight', 'end'))
                self.roster[b.id]['cw'] = b.weapon
            self.update_orbs(now, dt)
            self.update_zone(now)
            self.send_state()
        elif not net.connected:
            self.quit_to_lobby("CONNEXION PERDUE AVEC L'HOTE")
            return
        if self.shop_open and not self.can_buy(self.me, 'ammo'):
            self.close_shop()
        self.update_local_acting()
        self.update_bomb_fx(now)
        self.apply_gungame()
        self.sync_orb_sprites()
        self.update_zone_fx()
        self.respawn_items(now)
        self.countdown_sounds()
        self.update_avatars()
        import ragdoll
        ragdoll.update_all(g)

    def update_phase(self, now):
        alive = [c for c, r in self.roster.items() if r['alive']]
        if self.phase in ('buy', 'start') and now >= self.phase_end:
            self.phase = 'fight'
            self.phase_end = now + (BOMB_ROUND_TIME if self.bomb_mode else ROUND_TIME if self.survival else MATCH_TIME)
            self.send_state(force=True)
        elif self.phase == 'fight':
            if self.bomb_mode:
                self.update_bomb(now)
            elif self.survival and (len(alive) <= 1 or now >= self.phase_end):
                self.end_round(alive[0] if len(alive) == 1 else None)
            elif not self.survival and now >= self.phase_end:
                self.finish_match(self.leader())
        elif self.phase == 'end' and now >= self.phase_end:
            if self.match_winner is not None:
                self.finish_match(self.match_winner)
            else:
                self.new_round()
        elif self.phase == 'over' and now >= self.phase_end:
            self.quit_to_lobby("MATCH TERMINE : " + self.name(self.match_winner) + " L'EMPORTE")

    # ------------------------------------------------------------ BOMBE (hôte)
    def in_site(self, x, y):
        for k, (sx, sy) in self.sites.items():
            if math.hypot(x - sx, y - sy) < SITE_R:
                return k
        return None

    def update_bomb(self, now):
        b = self.bomb
        if b is None:
            return
        dt = self.game.delta_time
        alive = {tm: [c for c, r in self.roster.items() if r['alive'] and r['tm'] == tm] for tm in ('A', 'B')}
        for cid, bot in self.bots.items():                   # les bots posent / désamorcent d'eux-mêmes
            self.acting[cid] = bot.acting
        if b['st'] == 'carried':
            c = b['c']
            pos = self.pos_of(c) if c else None
            if pos:
                b['x'], b['y'] = pos
            site = self.in_site(*pos) if pos else None
            if site and self.acting.get(c):
                b['p'] += dt / PLANT_MS
                if b['p'] >= 1:
                    b.update(st='planted', site=site, left=BOMB_TIMER, p=0.0, c=None)
                    money_add(self.roster[c], 300)
                    self.bomb_event('plant', c, site=site)
            else:
                b['p'] = 0.0
        elif b['st'] == 'dropped':
            for cid in alive['A']:                           # un attaquant ramasse la bombe
                pos = self.pos_of(cid)
                if pos and math.hypot(pos[0] - b['x'], pos[1] - b['y']) < 0.8:
                    b.update(st='carried', c=cid, p=0.0)
                    self.bomb_event('pick', cid)
                    break
        elif b['st'] == 'planted':
            b['left'] -= dt
            defuser = None
            for cid in alive['B']:
                pos = self.pos_of(cid)
                if pos and math.hypot(pos[0] - b['x'], pos[1] - b['y']) < 1.3 and self.acting.get(cid):
                    defuser = cid
                    break
            if defuser:
                b['dp'] += dt / DEFUSE_MS
                if b['dp'] >= 1:
                    b['st'] = 'defused'
                    money_add(self.roster[defuser], 300)
                    self.bomb_event('defuse', defuser)
                    self.end_round_team('B', 'BOMBE DESAMORCEE')
                    return
            else:
                b['dp'] = 0.0
            if b['left'] <= 0:
                b['st'] = 'exploded'
                self.bomb_explode()
                self.end_round_team('A', 'LA BOMBE A EXPLOSE')
                return
        # victoire à l'élimination
        if not alive['B']:
            self.end_round_team('A', 'OMEGA ELIMINE')
        elif not alive['A'] and b['st'] != 'planted':
            self.end_round_team('B', 'ALPHA ELIMINE')
        elif now >= self.phase_end and b['st'] != 'planted':
            self.end_round_team('B', 'TEMPS ECOULE')

    def bomb_explode(self):
        b = self.bomb
        x, y = b['x'], b['y']
        for cid, r in self.roster.items():
            if not r['alive']:
                continue
            pos = self.pos_of(cid)
            if pos:
                d = math.hypot(pos[0] - x, pos[1] - y)
                if d < BOMB_RADIUS:
                    self.shield_until.pop(cid, None)
                    self.last_hit[cid] = (None, 'bombe', False)
                    dmg = 260 * (1 - d / BOMB_RADIUS) + 20
                    if cid == self.me:
                        self.last_attacker = None
                        self.game.player.get_damage(dmg, source=(x, y))
                    elif cid == 'c':
                        self.game.net.link.send({'t': 'admg', 'd': round(dmg, 1), 'k': None, 'src': [x, y]})
                    elif cid in self.bots and self.bots[cid].take(dmg):
                        self.bots[cid].alive = False
                        self.kill(cid, None)
        self.bomb_event('explode', None)

    def bomb_event(self, ev, cid, **kw):
        msg = {'t': 'abomb', 'ev': ev, 'c': cid, **kw}
        net = self.game.net
        if self.host and net.connected and 'c' in self.roster:
            net.link.send(msg)
        self.on_bomb(msg)

    def on_bomb(self, m):
        """(les deux) Annonces et effets des événements de la bombe."""
        g = self.game
        now = pg.time.get_ticks()
        ev = m['ev']
        snd = g.sound
        if ev == 'plant':
            self.banner = (f"BOMBE POSEE SUR {m.get('site')} !", (255, 80, 40), now)
            if getattr(snd, 'beep_hi', None):
                snd.beep_hi.play()
        elif ev == 'defuse':
            self.banner = ("BOMBE DESAMORCEE !", TEAMS['B'][2], now)
            if getattr(snd, 'kill_ding', None):
                snd.kill_ding.play()
        elif ev == 'drop':
            g.object_renderer.notify(f"{self.name(m.get('c'))} A LACHE LA BOMBE", (255, 160, 60))
        elif ev == 'pick':
            who = 'TU AS' if m.get('c') == self.me else self.name(m.get('c')) + ' A'
            g.object_renderer.notify(f"{who} RAMASSE LA BOMBE", (255, 160, 60))
        elif ev == 'explode':
            from sprite_object import Explosion
            b = self.bomb or {}
            x, y = b.get('x', g.player.x), b.get('y', g.player.y)
            for i in range(7):
                a = i * math.tau / 7
                r = 0 if i == 0 else 1.4
                g.object_handler.add_sprite(Explosion(g, (x + math.cos(a) * r, y + math.sin(a) * r)))
            g.sound.boom.play()
            if getattr(g.sound, 'space_boom', None):
                g.sound.space_boom.play()
            d = math.hypot(x - g.player.x, y - g.player.y)
            g.raycasting.add_shake(max(4, 30 - d * 2))
            g.raycasting.flash = max(g.raycasting.flash, max(0.2, 1 - d * 0.05))
        elif ev == 'win':
            tm = m.get('tm')
            self.banner = (f"{TEAMS[tm][0]} GAGNE : {m.get('why', '')}", TEAMS[tm][2], now)

    def bot_bomb_goal(self, bot):
        """BOMBE : où va un bot (rôle selon son équipe et l'état de la bombe)."""
        b = self.bomb
        if b is None or not self.sites:
            return None
        tm = self.team_of(bot.id)
        site = self.sites.get(self.target_site)
        if tm == 'A':
            if b['st'] == 'carried' and b['c'] == bot.id:
                return (int(site[0]), int(site[1]))
            if b['st'] == 'dropped':
                return (int(b['x']), int(b['y']))
            if b['st'] == 'planted':
                return (int(b['x'] + random.uniform(-2, 2)), int(b['y'] + random.uniform(-2, 2)))
            return (int(site[0]), int(site[1])) if hash(bot.id) % 2 else None
        if b['st'] == 'planted':
            return (int(b['x']), int(b['y']))
        attackers = sum(1 for r in self.roster.values() if r['alive'] and r.get('tm') == 'A')
        elapsed = BOMB_ROUND_TIME - self.time_left()
        if b['st'] == 'dropped' or attackers <= 2 or elapsed > 40000:
            return None                                      # plus rien à garder : on chasse
        guard = self.sites['A' if hash(bot.id) % 2 else 'B']
        return (int(guard[0]), int(guard[1]))

    def bot_should_act(self, bot):
        b = self.bomb
        if not self.bomb_mode or b is None:
            return False
        if bot.los and bot.target:                           # un ennemi proche en vue : on se défend d'abord
            tp = self.pos_of(bot.target)
            if tp and math.hypot(tp[0] - bot.x, tp[1] - bot.y) < 10:
                return False
        tm = self.team_of(bot.id)
        if tm == 'A' and b['st'] == 'carried' and b['c'] == bot.id:
            return self.in_site(bot.x, bot.y) is not None
        if tm == 'B' and b['st'] == 'planted':
            return math.hypot(bot.x - b['x'], bot.y - b['y']) < 1.1
        return False

    def busy(self):
        """Le joueur local pose ou désamorce : il ne peut pas bouger."""
        b = self.bomb
        if not self.bomb_mode or b is None or not self.my_acting:
            return False
        return (b['st'] == 'carried' and b.get('c') == self.me and b.get('p', 0) > 0) or \
               (b['st'] == 'planted' and b.get('dp', 0) > 0 and self.team_of(self.me) == 'B')

    def update_local_acting(self):
        g = self.game
        on = bool(self.bomb_mode and self.my_alive and self.phase == 'fight' and not self.shop_open
                  and pg.key.get_pressed()[pg.K_e])
        if on != self.my_acting:
            self.my_acting = on
            if not self.host and g.net.connected:
                g.net.link.send({'t': 'aact', 'on': on})
        if self.host:
            self.acting[self.me] = on

    def update_bomb_fx(self, now):
        """Bombe visible au sol (lâchée ou posée), bip qui s'accélère quand elle est posée."""
        b = self.bomb
        g = self.game
        if not self.bomb_mode or b is None or b.get('st') not in ('dropped', 'planted'):
            self.bomb_sprite = None
            return
        if self.bomb_sprite is None:
            self.bomb_sprite = BombSprite(g)
        led = True
        if b['st'] == 'planted':
            left = max(0.0, b.get('left', BOMB_TIMER))
            period = max(110, int(1000 * left / BOMB_TIMER) + 90)
            led = (now % period) < period * 0.45
            if now - self.last_bomb_beep > period:
                self.last_bomb_beep = now
                snd = getattr(g.sound, 'beep_hi' if left < 8000 else 'beep', None)
                if snd:
                    d = math.hypot(b['x'] - g.player.x, b['y'] - g.player.y)
                    ch = snd.play()
                    if ch:
                        ch.set_volume(max(0.12, 1 - d / 26) * g.sound.sfx_level())
            if not self.host:                                # le client fait avancer le chrono entre 2 messages
                b['left'] = left - g.delta_time
        self.bomb_sprite.set(b['x'], b['y'], led)
        self.bomb_sprite.update()

    def apply_gungame(self):
        """Course aux armes : l'arme en main suit le niveau du joueur local."""
        if not self.gungame:
            return
        r = self.roster.get(self.me)
        if r is None or r['gg'] == self.applied_gg or not self.my_alive:
            return
        g = self.game
        first = self.applied_gg is None
        self.applied_gg = r['gg']
        gun = GG_LADDER[min(r['gg'], len(GG_LADDER) - 1)]
        w = g.weapon
        real = 'pistolet' if gun == 'couteau' else gun
        w.unlocked_weapons = [real]
        g.player.ammo[real] = 999
        if w.current_weapon != real:
            w.current_weapon = real
            w.load_weapon(real)
            w.switch_state = None
            w.reloading = False
        if not first:
            self.banner = (f"ARME {r['gg'] + 1}/{len(GG_LADDER)} : {GUNS[gun]['label']}", GOLD, pg.time.get_ticks())

    def update_zone_fx(self):
        g = self.game
        g.fx3d.rings[:] = []
        if self.bomb_mode:                                   # sites de pose A et B
            for k, (sx, sy) in self.sites.items():
                col = (255, 150, 40) if k == 'A' else (190, 110, 255)
                if self.bomb and self.bomb.get('site') == k and self.bomb.get('st') == 'planted':
                    col = (255, 50, 40) if (pg.time.get_ticks() // 250) % 2 else (255, 200, 60)
                g.fx3d.rings.append([sx, sy, SITE_R, col, None, 3])
        if not self.koth or not self.zone:
            if self.beacon is not None:
                self.beacon = None
            return
        x, y, holder, contested = self.zone
        if contested:
            col = (255, 70, 60)
        elif holder is not None:
            col = self.color(holder)
        else:
            col = (240, 240, 255)
        g.fx3d.rings.append([x, y, 2.6, col, None, 4])
        g.fx3d.rings.append([x, y, 2.45, col, None, 1])
        if self.beacon is None:
            self.beacon = Beacon(g)
        self.beacon.set(x, y, col)
        self.beacon.update()

    def respawn_items(self, now):
        """Hors SURVIE, les trousses de soin / gilets / grenades réapparaissent 25 s après."""
        if self.survival or now - self.items_check < 2000:
            return
        self.items_check = now
        oh = self.game.object_handler
        present = {(round(s.x, 1), round(s.y, 1)) for s in oh.sprite_list if hasattr(s, 'on_pickup')}
        for kind, pos in self.items0:
            key = (round(pos[0], 1), round(pos[1], 1))
            if key in present:
                self.items_due.pop(key, None)
                continue
            due = self.items_due.setdefault(key, now + 25000)
            if now >= due:
                oh.spawn_item(kind, pos)
                self.items_due.pop(key, None)

    def countdown_sounds(self):
        if self.phase not in ('buy', 'start'):
            if self.last_beep is not None and self.phase == 'fight':
                snd = getattr(self.game.sound, 'go', None)
                if snd:
                    snd.play()
                self.banner = ('COMBATTEZ !', (255, 80, 50), pg.time.get_ticks())
            self.last_beep = None
            return
        s = self.time_left() // 1000 + 1
        if s <= 3 and s != self.last_beep:
            self.last_beep = s
            snd = getattr(self.game.sound, 'beep', None)
            if snd:
                snd.play()

    def update_avatars(self):
        g = self.game
        net = g.net
        now = pg.time.get_ticks()
        for cid, r in list(self.roster.items()):
            if cid == self.me:
                continue
            av = self.avatars.get(cid)
            if av is None or av.color != r['col']:
                av = self.avatars[cid] = Avatar(g, r['col'])
            fx = list(r.get('pw', {}))
            if r.get('sh'):
                fx.append('shield')
            weapon = r.get('cw', 'pistolet')
            if self.gungame:
                weapon = GG_LADDER[min(r['gg'], 5)]
            if cid in ('h', 'c'):
                rem = net.remote
                if rem is None:
                    continue
                av.follow(rem['x'], rem['y'], rem['a'], rem.get('mv'), r['alive'], weapon, fx, r.get('hp', 100))
            elif self.host:
                b = self.bots.get(cid)
                if b:
                    av.follow(b.x, b.y, b.angle, b.moving, r['alive'], weapon, fx, r.get('hp', 100))
            else:
                bp = self.bot_poses.get(cid)
                if bp:
                    av.follow(bp[0], bp[1], bp[2], bp[3], r['alive'], weapon, fx, r.get('hp', 100))

    # ------------------------------------------------------------ événements
    def open_shop(self):
        g = self.game
        if not self.my_alive:
            return
        if not self.can_buy(self.me, 'ammo'):
            return
        self.shop_open = True
        g.set_mouse_capture(False)
        g.sound.clunk.play()

    def close_shop(self):
        self.shop_open = False
        self.game.set_mouse_capture(True)

    def handle_event(self, event):
        """Renvoie True si l'événement est pris par l'arène."""
        if event.type == pg.KEYDOWN and event.key == pg.K_TAB:
            self.show_scores = True
            return True
        if event.type == pg.KEYUP and event.key == pg.K_TAB:
            self.show_scores = False
            return True
        if self.shop_open:
            return self.ui.shop_event(event)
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

    def time_left(self):
        return max(0, self.phase_end - pg.time.get_ticks())

    def draw(self, screen):
        self.ui.draw(screen)
