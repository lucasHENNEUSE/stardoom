import math
import numpy as np
import pygame as pg

# =============================================================================
#  CODES DES CASES
# =============================================================================
#  False      : sol
#  1 2 3 4 10 : murs "neutres" (métal, rouille, technique, slime animé)
#  5..9       : images murales uniques (bannière, tableau, portraits)
#  12..19     : cages de spécimens  -  21..25 : cellules de prison
#  11         : interrupteur final - 20 : porte - 30 / 70 : tunnel / sous-sol
#  40 / 41    : escalier qui descend / qui monte (vers un autre niveau)
#  50 / 51    : levier (éteint / activé) - 60 : herse
#  100 + n    : mur neutre n couvert de sang
#  26         : miroir (le joueur y voit son reflet, haut du corps)
#
#  Les images murales (DECALS) ne sont visibles que sur UNE face : celle qui donne
#  sur la pièce. Les autres faces affichent le mur voisin.
#  Chaque case de sol a une hauteur (escaliers, estrades) et un plafond ;
#  les fosses de liquide toxique sont des cases plus basses qui brûlent.
# =============================================================================
STAIRS_DOWN, STAIRS_UP = 40, 41
LEVER_OFF, LEVER_ON = 50, 51
GATE = 60
DOOR = 20
FINAL_SWITCH = 11
MIRROR = 26
# vitre du miroir dans la texture murale : hauteurs (0 = sol, 1 = haut du mur) et largeur (0..1)
MIRROR_Z = (0.34, 0.90)
MIRROR_U = (0.16, 0.84)
LINK_TILES = {30, 70, STAIRS_DOWN, STAIRS_UP}
# nouveaux mondes
ROCK, HULL, SHIP_RAMP, AQUA, PORTHOLE, MOLD, CRACK, FLESH, FLESH_EYES = 81, 82, 83, 84, 85, 86, 87, 88, 89
STATION, SPACE_WINDOW, BREACH, ICE, FROZEN, BIOMECH, ALIEN_GLOW = 90, 91, 92, 93, 94, 95, 96
ELEV = 98                          # paroi de la cabine d'ascenseur (puits qui défile pendant la descente)
BREACH2 = 97                       # 2e brèche : texture à part (chaque brèche se rebouche à son rythme)
BREACH3 = 123
BREACH_CODES = (BREACH, BREACH2, BREACH3)
SANDSTONE, SHED, TILE, PADDED, BONEWALL = 124, 125, 126, 127, 128     # désert, asile, antre du boss
DUNE = 129                                                          # flanc de dune (contremarche)
VALVE_OFF, VALVE_ON = 120, 121     # vanne à volant rouillée (éteint un feu : de l'eau sort du tuyau au-dessus)
SECRET = 122                       # paroi secrète (passage vers une cachette à trésor)
VOID_WALL = 131                    # bord de carte invisible dans le vide spatial
VOIDC = 132                        # (construction) case de vide spatial
ELEV_BTN = 133                     # panneau à boutons dans la cabine d'ascenseur
AIRLOCK_SIGN = 134                 # panneau lumineux du sas de décompression (rouge / vert)
PLAIN_WALLS = {1, 2, 3, 4, 10, ROCK, HULL, AQUA, MOLD, CRACK, FLESH, FLESH_EYES, STATION, ICE, FROZEN, BIOMECH,
               ALIEN_GLOW, 98, 99, 124, 125, 126, 127, 128}
BLOODY_BASE = {1, 2, 3, 4}
PICTURES = {5, 6, 7, 8, 9} | set(range(12, 20)) | set(range(21, 26))
DECALS = PICTURES | {MIRROR, FINAL_SWITCH, 30, 70, STAIRS_DOWN, STAIRS_UP, LEVER_OFF, LEVER_ON, SHIP_RAMP, PORTHOLE,
                     SPACE_WINDOW, BREACH, BREACH2, 120, 121, 123, 99, 133}
PIT_DEPTH = -0.25
MAX_STEP = 0.3
DIRS = {'W': (-1, 0), 'E': (1, 0), 'N': (0, -1), 'S': (0, 1)}
# face d'une case vue par un rayon : 1 = face ouest, 2 = est, 3 = nord, 4 = sud
FACE_CODE = {'W': 1, 'E': 2, 'N': 3, 'S': 4}
PI = math.pi

# --- VRAIS ESCALIERS ENTRE DEUX ÉTAGES -------------------------------------------------------
# Une cage d'escalier en L : palier du haut (T), 4 marches, palier d'angle, 2 cases de palier bas.
# Elle est construite à l'IDENTIQUE dans les deux niveaux reliés (décalée d'un étage en hauteur) :
# à mi-hauteur, le jeu passe d'un niveau à l'autre sans écran de chargement ni animation.
STAIR_FLOORS = [0.0, -0.2, -0.4, -0.6, -0.8, -1.0, -1.0, -1.0]   # hauteur relative de chaque case
STAIR_HEADROOM = [1.0, 1.2, 1.2, 1.2, 1.2, 1.2, 1.0, 1.0]       # plafond au-dessus du sol de la case
STAIR_BIAS = 0.02            # jamais pile à 0 : la cage est rendue pareil dans les deux niveaux
STAIR_STOREY = 1.0           # un étage = 1 hauteur de mur
STAIR_DOWN_AT = 3            # niveau du haut : en arrivant sur la marche 3, on passe en bas
STAIR_UP_AT = 2              # niveau du bas : en remontant sur la marche 2, on passe en haut
STAIR_LIGHT = (0.78, 0.72, 0.66)   # éclairage propre à la cage (identique dans les deux niveaux)


class LevelBuilder:
    """Petit outil de construction : on creuse des salles dans un bloc de murs."""

    def __init__(self, w, h, wall=1):
        self.w, self.h = w, h
        self.t = [[wall] * w for _ in range(h)]
        self.fh = {}
        self.ch = {}
        self.liquid = set()
        self.stairwells = []
        self.extra_facing = {}

    @staticmethod
    def _rect(x0, y0, x1, y1):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                yield x, y

    def room(self, x0, y0, x1, y1, wall=None, ceil=None, floor=0.0):
        if wall is not None:
            for x, y in self._rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1):
                if 0 <= x < self.w and 0 <= y < self.h and self.t[y][x] in PLAIN_WALLS:
                    self.t[y][x] = wall
        for x, y in self._rect(x0, y0, x1, y1):
            self.t[y][x] = False
            if floor:
                self.fh[(x, y)] = floor
            if ceil:
                self.ch[(x, y)] = ceil

    def put(self, x, y, code):
        self.t[y][x] = code

    def wall(self, x0, y0, x1, y1, code):
        for x, y in self._rect(x0, y0, x1, y1):
            self.t[y][x] = code

    def floor(self, x0, y0, x1, y1, h):
        for p in self._rect(x0, y0, x1, y1):
            self.fh[p] = h
            self.liquid.discard(p)

    def pit(self, x0, y0, x1, y1):
        for p in self._rect(x0, y0, x1, y1):
            self.fh[p] = PIT_DEPTH
            self.liquid.add(p)

    def stairwell(self, top, d1, d2, role, to):
        """Cage d'escalier en L à partir du palier du haut `top` : 4 marches + angle dans la
        direction d1, puis 2 cases de palier dans la direction d2.
        role 'upper' : ce niveau est en haut (l'escalier descend vers `to`).
        role 'lower' : ce niveau est en bas (l'escalier monte vers `to`)."""
        (ax, ay), (bx, by) = DIRS[d1], DIRS[d2]
        x, y = top
        path = [(x, y)]
        for _ in range(5):
            x, y = x + ax, y + ay
            path.append((x, y))
        for _ in range(2):
            x, y = x + bx, y + by
            path.append((x, y))
        base = STAIR_BIAS + (STAIR_STOREY if role == 'lower' else 0.0)
        for (cx, cy), f, head in zip(path, STAIR_FLOORS, STAIR_HEADROOM):
            self.t[cy][cx] = False
            self.fh[(cx, cy)] = round(base + f, 3)
            self.ch[(cx, cy)] = round(base + f + head, 3)
            self.liquid.discard((cx, cy))
        self.stairwells.append({'path': path, 'role': role, 'to': to})

    def dunes(self, x0, y0, x1, y1, amp=0.6, step=0.15, seed=0):
        """Dunes de sable : relief doux (grandes longueurs d'onde), en paliers fins franchissables à pied."""
        import random as _r
        rng = _r.Random(seed)
        waves = [(rng.uniform(0.18, 0.32), rng.uniform(0.1, 0.25), rng.uniform(0, 6)) for _ in range(3)]
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if self.t[y][x]:
                    continue
                h = sum(math.sin(x * fx + y * fy + ph) for fx, fy, ph in waves) / 3
                h = max(0.0, amp * (0.5 + 0.5 * h) - 0.05)
                self.fh[(x, y)] = round(round(h / step) * step, 2)

    def vault(self, x0, y0, x1, y1, low, high):
        """Toit arrondi : le plafond monte en courbe des murs vers le centre de la pièce."""
        half = max(1.0, (min(x1 - x0, y1 - y0)) / 2)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = min(x - x0, x1 - x, y - y0, y1 - y)
                k = math.sin(min(1.0, (d + 0.5) / (half + 0.5)) * math.pi / 2)
                self.ch[(x, y)] = round(low + (high - low) * k, 2)

    def weather(self, code, new, ratio, seed=0):
        """Vieillit les murs : une partie des murs `code` qui bordent une pièce devient `new`."""
        import random as _r
        rng = _r.Random(seed)
        for y in range(1, self.h - 1):
            for x in range(1, self.w - 1):
                if self.t[y][x] == code and any(not self.t[y + dy][x + dx] for dx, dy in DIRS.values()):
                    if rng.random() < ratio:
                        self.t[y][x] = new

    def cabin(self, x0, y0, door, dial, floor=0.0):
        """Cabine d'ascenseur 2 x 2 (comme celle du puits de Hadès) : parois grillagées où le puits défile,
        porte, cadran d'étage. door / dial : côté ('N', 'S', 'E', 'W') de la porte et du cadran."""
        x1, y1 = x0 + 1, y0 + 1
        for x in range(x0 - 1, x1 + 2):
            for y in range(y0 - 1, y1 + 2):
                self.t[y][x] = ELEV
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                self.t[y][x] = False
                self.fh[(x, y)] = floor
                self.ch[(x, y)] = round(floor + 1.25, 2)
                self.liquid.discard((x, y))

        def side_cell(side, k):
            return {'N': (x0 + k, y0 - 1), 'S': (x0 + k, y1 + 1), 'W': (x0 - 1, y0 + k), 'E': (x1 + 1, y0 + k)}[side]
        dpos = side_cell(door, 0)
        self.t[dpos[1]][dpos[0]] = DOOR
        self.fh[dpos] = floor
        cpos = side_cell(dial, 1 if dial == door else 0)
        self.t[cpos[1]][cpos[0]] = 99
        bpos = side_cell(door, 1) if dial != door else side_cell(dial, 0 if dial in 'NS' else 1)
        self.t[bpos[1]][bpos[0]] = ELEV_BTN                 # boutons à côté de la porte, comme partout
        inward = {'N': 'S', 'S': 'N', 'W': 'E', 'E': 'W'}     # visibles seulement depuis l'intérieur
        self.extra_facing[bpos] = inward[door]
        self.extra_facing[cpos] = inward[dial]
        return {'cabin': (x0, y0, x1, y1), 'door': dpos, 'dial': cpos, 'button': bpos, 'side': door}

    def space_void(self, depth=-3.0, ceil=3.2):
        """Toutes les cases encore marquées VOIDC deviennent du vide spatial (infranchissable, rien n'est
        dessiné : les étoiles) ; le bord de la carte devient une paroi invisible."""
        void = []
        for y in range(self.h):
            for x in range(self.w):
                if x in (0, self.w - 1) or y in (0, self.h - 1):
                    self.t[y][x] = VOID_WALL
                elif self.t[y][x] == VOIDC:
                    self.t[y][x] = False
                    self.fh[(x, y)] = depth
                    self.ch[(x, y)] = ceil
                    void.append((x, y))
        return void

    def done(self, **cfg):
        cfg['stairwells'] = self.stairwells
        cfg['facing'] = {**self.extra_facing, **dict(cfg.get('facing', {}))}
        for el in cfg.get('elevators', []):                 # chaque cabine est éclairée
            for k in ('a', 'b'):
                x0, y0, x1, y1 = el[k]['cabin']
                cfg.setdefault('lights', [])
                cfg['lights'] = list(cfg['lights']) + [(((x0 + x1) / 2 + 0.5, (y0 + y1) / 2 + 0.5), 'candle')]
        # positions des fuites d'eau (son de fuite près d'elles)
        cfg.setdefault('leaks', [p for k, p in cfg.get('decor', []) if k == 'leak'])
        cfg['lights'] = list(cfg.get('lights', [])) + [(p, 'vortex_' + col) for a, b, col in cfg.get('portals', [])
                                                       for p in (a, b)]
        # les câbles électriques arrachés crépitent et éclairent un peu autour d'eux
        cfg['lights'] = list(cfg.get('lights', [])) + [(p, 'spark') for k, p in cfg.get('decor', []) if k == 'wire']
        cfg['grid'] = self.t
        cfg['fh'] = self.fh
        cfg['ch'] = self.ch
        cfg['liquid'] = self.liquid
        return cfg


# =============================================================================
#  NIVEAU 1 : quartiers de la colonie (hub)
# =============================================================================
def level_1():
    b = LevelBuilder(40, 28, wall=1)
    b.room(1, 1, 7, 6, wall=3)                          # bureau du docteur
    b.put(4, 0, 6)                                      # tableau
    b.put(8, 3, DOOR)
    b.put(8, 4, MIRROR)                                 # miroir face au joueur au départ
    b.room(9, 1, 24, 12, wall=1, ceil=1.8)              # grand hall
    b.put(16, 0, 5)                                     # bannière de la colonie
    b.floor(12, 4, 21, 9, 0.1)                          # estrade à trois marches
    b.floor(13, 5, 20, 8, 0.2)
    b.floor(14, 6, 19, 7, 0.3)
    for x, y in ((11, 3), (22, 3), (11, 10), (22, 10)):
        b.put(x, y, 3)                                  # colonnes
    b.put(25, 6, DOOR)
    b.room(26, 2, 32, 12, wall=2)                       # salle des déchets toxiques
    b.pit(28, 5, 30, 9)
    b.put(33, 11, 70)
    b.put(16, 13, DOOR)
    b.room(2, 14, 30, 15, wall=1)                       # couloir des quartiers
    b.floor(16, 14, 16, 15, 0.1)
    b.floor(17, 14, 30, 15, 0.2)
    b.put(6, 16, 7)                                     # portraits de l'équipe
    b.put(10, 16, 8)
    b.put(24, 16, 9)
    b.put(4, 16, False)
    b.put(4, 17, DOOR)
    b.room(1, 18, 13, 24, wall=3)                       # galerie des cellules
    for i, code in enumerate((21, 22, 23, 24, 25)):
        b.put(2 + 2 * i, 25, code)
    b.put(14, 21, GATE)
    b.put(14, 23, LEVER_OFF)                            # levier juste à côté de la herse
    b.stairwell((15, 21), 'S', 'E', role='upper', to=5)  # vrai escalier vers le laboratoire
    b.stairwell((33, 20), 'N', 'W', role='lower', to=6)  # au bout du couloir : escalier vers l'infirmerie
    b.put(20, 16, False)
    b.put(20, 17, DOOR)
    b.floor(20, 16, 20, 17, 0.2)
    b.room(17, 18, 24, 23, wall=4, floor=0.2)           # réserve
    b.room(27, 16, 28, 24, wall=1)                      # descente vers le tunnel
    b.floor(27, 16, 28, 17, 0.2)
    b.floor(27, 18, 28, 18, 0.1)
    b.put(27, 25, 30)
    return b.done(
        name='SECTEUR A  -  QUARTIERS DE LA COLONIE',
        spawn=(2.5, 3.5), angle=0.0, doctor=(5.5, 3.5),
        facing={(8, 4): 'W'},
        links={
            (27, 25): {'to': 2, 'via': 'tunnel', 'arrive': (1.5, 8.5), 'angle': 0.0},
            (33, 11): {'to': 3, 'via': 'sub', 'arrive': (1.5, 3.5), 'angle': 0.0},
        },
        levers={(14, 23): 'labo'}, gates={(14, 21): 'labo'}, fires={},
        enemies=12,
        lights=[((9.5, 1.5), 'red'), ((24.5, 1.5), 'red'), ((9.5, 12.5), 'red'), ((24.5, 12.5), 'red'),
                ((7.5, 1.5), 'green'), ((8.5, 15.5), 'red'), ((22.5, 14.5), 'red'),
                ((13.5, 18.5), 'red'), ((1.5, 18.5), 'red'), ((24.5, 18.5), 'green'), ((28.5, 24.5), 'red')],
        items=[('medkit', (7.5, 5.5)), ('medkit', (23.5, 18.5)), ('armor', (17.5, 23.5))],
        guards=[],
        decor=[
            ('candle', (1.5, 1.5)),
            ('candle', (14.5, 6.5)), ('candle', (19.5, 7.5)), ('blood', (16.8, 6.8)),
            ('hanging', (14.5, 1.6)), ('hanging', (18.5, 1.6)),
            ('corpse_colonist', (13.5, 4.6)), ('corpse_soldier', (20.5, 10.5)), ('corpse_colonist', (10.5, 11.5)),
            ('blood', (12.5, 11.3)),
            ('barrel', (26.5, 2.5)), ('barrel', (27.2, 2.5)), ('barrel', (32.5, 2.5)),
            ('barrel', (32.5, 12.5)), ('barrel', (26.5, 12.5)), ('barrel', (27.2, 12.5)),
            ('corpse_mv', (29.5, 7.5)), ('bones', (26.5, 8.5)),
            ('blood', (8.5, 14.8)), ('blood', (12.5, 15.2)), ('corpse_colonist', (13.2, 15.4)),
            ('bones', (2.5, 24.4)), ('bones', (6.5, 24.4)), ('bones', (10.5, 24.4)),
            ('corpse_colonist', (4.5, 23.6)), ('corpse_colonist', (8.5, 23.5)),
            ('hanging', (3.5, 19.5)), ('hanging', (9.5, 19.5)),
            ('blood', (5.5, 21.5)), ('blood', (11.5, 20.5)),
            ('barrel', (17.5, 18.5)), ('barrel', (18.2, 18.5)), ('barrel', (24.5, 23.5)), ('barrel', (23.8, 23.5)),
            ('corpse_soldier', (21.5, 21.5)),
            ('blood', (27.5, 20.5)),
        ],
        bloody=[(0, 22), (0, 23), (1, 17), (13, 17), (12, 16), (25, 10), (16, 24)],
        ambient=(0.62, 0.62, 0.70), fog=(14, 14, 24), floor=(62, 58, 56), ceiling=(14, 14, 20),
        riser=1, particles='dust', flicker=False,
    )


# =============================================================================
#  NIVEAU 2 : salle de contrôle (arène finale)
# =============================================================================
def level_2():
    b = LevelBuilder(26, 28, wall=2)
    b.room(1, 1, 24, 16, wall=2, ceil=1.6)
    b.floor(9, 5, 16, 12, 0.2)                          # plateforme de commandement
    for r in ((2, 2, 5, 4), (20, 2, 23, 4), (2, 13, 5, 15), (20, 13, 23, 15)):
        b.pit(*r)                                       # cuves toxiques éventrées
    for x, y in ((7, 7), (18, 7), (7, 10), (18, 10)):
        b.put(x, y, 3)
    b.put(12, 8, 1)                                     # consoles
    b.put(13, 8, 1)
    b.put(0, 8, 30)
    b.put(12, 17, DOOR)
    b.room(10, 18, 15, 24, wall=3)                      # salle de l'interrupteur
    b.put(12, 25, FINAL_SWITCH)
    return b.done(
        name='SALLE DE CONTROLE',
        spawn=(1.5, 8.5), angle=0.0,
        links={(0, 8): {'to': 1, 'via': 'tunnel', 'arrive': (27.5, 24.5), 'angle': 1.5 * PI}},
        levers={}, gates={}, fires={}, locked_doors=[(12, 17)],
        enemies=12,
        lights=[((1.5, 6.5), 'red'), ((24.5, 6.5), 'red'), ((1.5, 11.5), 'red'), ((24.5, 11.5), 'red'),
                ((10.5, 18.5), 'green'), ((15.5, 18.5), 'green')],
        items=[('medkit', (1.5, 12.5)), ('medkit', (24.5, 12.5)),
               ('ammo_shotgun', (12.5, 1.5))],
        guards=[((12.5, 10.5), 'cyber')],
        decor=[
            ('corpse_colonist', (4.5, 8.5)), ('corpse_colonist', (20.5, 6.5)), ('corpse_colonist', (13.5, 15.4)),
            ('corpse_colonist', (10.5, 2.5)), ('corpse_soldier', (6.5, 12.5)), ('corpse_soldier', (19.5, 11.5)),
            ('blood', (4.8, 8.8)), ('blood', (20.2, 6.8)), ('blood', (10.2, 2.8)), ('blood', (15.5, 9.5)),
            ('blood', (8.5, 14.5)), ('blood', (17.5, 3.5)),
            ('hanging', (11.5, 1.6)), ('hanging', (14.5, 1.6)),
            ('barrel', (6.5, 1.5)), ('barrel', (19.5, 1.5)), ('barrel', (6.5, 15.5)), ('barrel', (19.5, 15.5)),
            ('barrel', (7.1, 15.5)),
            ('candle', (9.5, 5.5)), ('candle', (16.5, 12.5)),
            ('bones', (10.5, 24.4)), ('bones', (15.5, 24.4)), ('corpse_colonist', (13.5, 22.5)),
            ('blood', (12.5, 23.5)),
        ],
        bloody=[(9, 20), (16, 22), (12, 0), (25, 9), (0, 12)],
        ambient=(0.62, 0.52, 0.52), fog=(34, 8, 8), floor=(62, 42, 38), ceiling=(18, 9, 9),
        riser=2, particles='embers', flicker=False,
    )


# =============================================================================
#  NIVEAU 3 : sous-sol technique (égouts toxiques)
# =============================================================================
def level_3():
    b = LevelBuilder(30, 20, wall=3)
    b.room(1, 2, 5, 4, wall=3)                          # sas d'entrée
    b.put(0, 3, 70)
    b.put(6, 3, False)
    b.room(7, 1, 17, 8, wall=10, ceil=1.5)              # salle des pompes
    b.pit(7, 4, 17, 5)                                  # canal toxique
    b.floor(11, 4, 12, 5, 0.1)                          # passerelle
    b.put(14, 9, False)
    b.put(14, 10, False)
    b.put(16, 9, LEVER_OFF)                             # coupe la vapeur enflammée (14, 9)
    b.room(1, 11, 21, 18, wall=3)                       # galeries basses
    b.wall(4, 13, 4, 14, 10)                            # simples piliers : on circule facilement
    b.wall(9, 12, 9, 13, 3)
    b.wall(15, 13, 16, 13, 3)
    b.wall(19, 13, 19, 14, 10)
    b.pit(11, 16, 16, 17)                               # bassin de décantation
    b.put(22, 15, GATE)
    b.put(22, 17, LEVER_OFF)                            # ouvre la herse juste au-dessus
    b.stairwell((23, 15), 'E', 'S', role='upper', to=4)  # vrai escalier vers le réacteur
    return b.done(
        name='SOUS-SOL TECHNIQUE',
        spawn=(1.5, 3.5), angle=0.0,
        links={
            (0, 3): {'to': 1, 'via': 'sub', 'arrive': (32.5, 11.5), 'angle': PI},
        },
        levers={(16, 9): 'vapeur', (22, 17): 'escalier'},
        gates={(22, 15): 'escalier'}, fires={(14, 9): 'vapeur'},
        enemies=10,
        lights=[((1.5, 2.5), 'green'), ((7.5, 8.5), 'green'), ((17.5, 1.5), 'green'),
                ((1.5, 18.5), 'green'), ((21.5, 18.5), 'green'), ((12.5, 11.5), 'green')],
        items=[('medkit', (16.5, 8.5)), ('medkit', (17.5, 18.5))],
        guards=[],
        decor=[
            ('barrel', (7.5, 1.5)), ('barrel', (8.2, 1.5)), ('barrel', (17.5, 7.5)),
            ('corpse_colonist', (9.5, 4.5)), ('bones', (15.5, 7.6)), ('blood', (13.5, 2.5)),
            ('corpse_colonist', (2.5, 17.5)), ('blood', (2.8, 17.2)), ('corpse_soldier', (12.5, 18.4)),
            ('bones', (7.5, 12.5)), ('barrel', (21.5, 11.5)), ('barrel', (1.5, 11.5)),
            ('hanging', (7.5, 17.5)), ('blood', (7.5, 17.6)), ('corpse_caco', (18.0, 11.5)),
        ],
        bloody=[(0, 16), (8, 19), (3, 10)],
        ambient=(0.48, 0.62, 0.50), fog=(4, 22, 10), floor=(40, 54, 40), ceiling=(8, 18, 10),
        riser=3, particles='spores', flicker=True,
    )


# =============================================================================
#  NIVEAU 4 : réacteur
# =============================================================================
def level_4():
    b = LevelBuilder(26, 22, wall=1)
    b.room(1, 8, 5, 12, wall=1)                         # palier d'arrivée
    b.stairwell((0, 5), 'E', 'S', role='lower', to=3)   # l'escalier du sous-sol arrive ici
    b.put(3, 7, LEVER_OFF)                              # éteint le mur de feu (6, 9..11)
    for y in (9, 10, 11):
        b.put(6, y, False)
    b.room(7, 2, 19, 18, wall=3, ceil=2.2)              # salle du réacteur
    b.floor(11, 7, 15, 13, 0.4)                         # plateforme du coeur
    b.pit(10, 6, 16, 6)                                 # bassin de refroidissement
    b.pit(10, 14, 16, 14)
    b.pit(16, 7, 16, 13)
    b.pit(10, 7, 10, 8)
    b.pit(10, 12, 10, 13)
    b.floor(8, 9, 8, 11, 0.1)                           # escalier vers la plateforme
    b.floor(9, 9, 9, 11, 0.2)
    b.floor(10, 9, 10, 11, 0.3)
    for x, y in ((8, 8), (9, 8), (8, 12), (9, 12)):
        b.put(x, y, 1)                                  # rambardes
    b.wall(12, 9, 14, 11, 10)                           # coeur du réacteur
    b.put(13, 9, LEVER_OFF)                             # levier du coeur : ouvre la herse (20, 4)
    b.put(20, 4, GATE)
    b.room(21, 2, 24, 6, wall=1)                        # chambre forte
    b.put(6, 17, DOOR)
    b.room(1, 14, 5, 20, wall=4)                        # local technique
    b.put(0, 17, LEVER_OFF)                             # éteint le feu de l'escalier
    return b.done(
        name='NIVEAU -2  -  REACTEUR',
        spawn=(1.5, 10.5), angle=0.0,
        links={},
        levers={(3, 7): 'feu_ouest', (0, 17): 'feu_escalier', (13, 9): 'herse'},
        gates={(20, 4): 'herse'},
        fires={(6, 9): 'feu_ouest', (6, 10): 'feu_ouest', (6, 11): 'feu_ouest',
               (8, 9): 'feu_escalier', (8, 10): 'feu_escalier', (8, 11): 'feu_escalier'},
        enemies=13,
        lights=[((19.5, 2.5), 'red'), ((7.5, 18.5), 'red'), ((19.5, 18.5), 'red'), ((7.5, 2.5), 'red'),
                ((11.5, 8.5), 'green'), ((15.5, 12.5), 'green'), ((1.5, 14.5), 'red'), ((24.5, 2.5), 'green')],
        items=[('key', (22.5, 4.5)), ('medkit', (1.5, 8.5)), ('medkit', (1.5, 20.5)),
               ('armor', (15.5, 7.5))],
        guards=[((17.5, 15.5), 'cyber'), ((23.5, 3.5), 'elite')],
        decor=[
            ('barrel', (8.5, 2.5)), ('barrel', (9.2, 2.5)), ('barrel', (18.5, 17.5)), ('barrel', (17.8, 17.5)),
            ('barrel', (18.5, 3.5)),
            ('corpse_soldier', (12.5, 16.5)), ('blood', (12.8, 16.2)), ('corpse_colonist', (11.5, 12.5)),
            ('blood', (11.6, 12.2)), ('bones', (17.5, 10.5)), ('corpse_colonist', (7.5, 14.5)),
            ('hanging', (3.5, 18.5)), ('corpse_colonist', (2.5, 16.5)), ('blood', (2.5, 16.8)),
            ('bones', (4.5, 19.5)), ('blood', (22.5, 5.5)), ('corpse_soldier', (21.5, 2.5)),
        ],
        bloody=[(0, 15), (0, 19), (25, 3), (20, 17)],
        ambient=(0.56, 0.42, 0.36), fog=(38, 10, 4), floor=(66, 38, 26), ceiling=(24, 9, 6),
        riser=1, particles='embers', flicker=False,
    )


# =============================================================================
#  NIVEAU 5 : laboratoire biologique (bonus)
# =============================================================================
def level_5():
    b = LevelBuilder(24, 19, wall=2)
    b.stairwell((1, 3), 'S', 'E', role='lower', to=1)   # l'escalier des cellules arrive ici
    b.room(4, 8, 4, 10, wall=2)                         # sas
    b.put(5, 9, False)
    b.room(6, 2, 17, 16, wall=1, ceil=1.3)              # hall des spécimens
    for (x, y), code in zip(((8, 1), (11, 1), (14, 1), (8, 17), (11, 17), (14, 17), (18, 4), (18, 13)),
                            range(12, 20)):
        b.put(x, y, code)                               # 8 cages, toutes différentes
    b.floor(9, 6, 14, 10, 0.4)                          # plateforme d'observation
    b.floor(11, 11, 12, 11, 0.3)
    b.floor(11, 12, 12, 12, 0.2)
    b.floor(11, 13, 12, 13, 0.1)
    for y in (11, 12, 13):
        b.put(10, y, 1)                                 # rambardes de l'escalier
        b.put(13, y, 1)
    b.put(12, 7, LEVER_OFF)                             # console : ouvre l'armurerie
    b.put(5, 12, LEVER_OFF)                             # éteint le feu au pied de l'escalier
    b.put(18, 9, GATE)
    b.room(19, 7, 22, 11, wall=4)                       # armurerie
    return b.done(
        name='NIVEAU -1  -  LABORATOIRE BIOLOGIQUE',
        spawn=(4.5, 9.5), angle=0.0,
        links={},
        levers={(5, 12): 'labo_feu', (12, 7): 'armurerie'},
        gates={(18, 9): 'armurerie'}, fires={(11, 13): 'labo_feu', (12, 13): 'labo_feu'},
        facing={(12, 7): 'S'},
        enemies=9,
        lights=[((6.5, 2.5), 'green'), ((17.5, 16.5), 'green'), ((6.5, 15.5), 'green'), ((17.5, 6.5), 'green'),
                ((22.5, 7.5), 'red')],
        items=[('shotgun', (21.5, 9.5)), ('ammo_shotgun', (19.5, 7.5)), ('ammo_shotgun', (19.5, 11.5)),
               ('armor', (22.5, 11.5)), ('medkit', (4.5, 10.5)), ('medkit', (9.5, 6.5))],
        guards=[((20.5, 9.5), 'caco')],
        decor=[
            ('corpse_colonist', (7.5, 3.5)), ('corpse_colonist', (16.5, 14.5)), ('corpse_colonist', (9.5, 15.5)),
            ('blood', (7.8, 3.8)), ('blood', (16.2, 14.2)), ('blood', (9.8, 15.2)), ('blood', (14.5, 4.5)),
            ('barrel', (6.5, 16.5)), ('barrel', (7.2, 16.5)), ('barrel', (17.5, 2.5)),
            ('bones', (8.5, 2.4)), ('bones', (14.5, 16.4)), ('corpse_mv', (13.5, 9.5)),
            ('hanging', (15.5, 4.5)), ('blood', (20.5, 10.5)),
        ],
        bloody=[(5, 5), (18, 15), (6, 17)],
        ambient=(0.50, 0.60, 0.64), fog=(6, 16, 24), floor=(42, 54, 60), ceiling=(10, 14, 18),
        riser=1, particles='spores', flicker=True,
    )


# =============================================================================
#  NIVEAU 6 : infirmerie et dortoirs (+1, au-dessus des quartiers)
# =============================================================================
def level_6():
    b = LevelBuilder(36, 25, wall=1)
    b.stairwell((4, 20), 'N', 'W', role='upper', to=1)   # arrivée depuis les quartiers
    b.put(5, 20, False)                                 # sortie du palier
    b.room(6, 18, 11, 22, wall=3)                       # palier de l'étage
    b.put(12, 20, DOOR)
    b.room(13, 18, 22, 22, wall=4, ceil=1.4)            # infirmerie
    b.floor(14, 19, 15, 21, 0.1)                        # lits (estrades basses)
    b.floor(18, 19, 19, 21, 0.1)
    b.put(8, 16, False)
    b.put(8, 17, DOOR)
    b.room(6, 14, 27, 15, wall=1)                       # couloir des dortoirs
    for i, x in enumerate((6, 11, 16, 21)):             # 4 dortoirs
        b.room(x, 8, x + 3, 12, wall=2)
        b.put(x + 2, 13, False if i != 1 else DOOR)
    b.put(22, 7, LEVER_OFF)                             # levier de la réserve (dernier dortoir)
    b.put(26, 16, GATE)
    b.room(24, 17, 28, 22, wall=4)                      # réserve médicale
    b.stairwell((30, 9), 'S', 'W', role='lower', to=7)  # escalier vers l'observatoire
    return b.done(
        name='NIVEAU +1  -  INFIRMERIE',
        spawn=(6.5, 20.5), angle=0.0,
        links={}, levers={(22, 7): 'reserve6'}, gates={(26, 16): 'reserve6'}, fires={},
        enemies=11,
        lights=[((6.5, 18.5), 'red'), ((22.5, 18.5), 'green'), ((13.5, 22.5), 'green'), ((6.5, 14.5), 'red'),
                ((27.5, 14.5), 'red'), ((16.5, 14.5), 'red'), ((24.5, 22.5), 'green'), ((9.5, 8.5), 'red')],
        items=[('medkit', (20.5, 18.5)), ('medkit', (25.5, 21.5)), ('armor', (27.5, 21.5)),
               ('ammo_shotgun', (24.5, 17.5)), ('ammo_shotgun', (28.5, 17.5))],
        guards=[((26.5, 19.5), 'elite')],
        decor=[
            ('corpse_colonist', (14.5, 20.0)), ('corpse_colonist', (18.5, 20.5)), ('blood', (14.8, 20.3)),
            ('blood', (18.2, 20.8)), ('blood', (16.5, 22.0)), ('corpse_soldier', (21.5, 21.5)),
            ('barrel', (13.5, 18.5)), ('barrel', (22.5, 22.5)),
            ('bones', (7.5, 9.5)), ('corpse_colonist', (8.5, 11.0)), ('hanging', (12.5, 9.5)),
            ('blood', (13.5, 11.5)), ('corpse_colonist', (17.5, 9.5)), ('bones', (18.5, 11.5)),
            ('hanging', (22.5, 10.5)), ('blood', (23.5, 9.0)), ('corpse_mv', (19.5, 14.5)),
            ('blood', (11.5, 15.0)), ('candle', (6.5, 22.5)), ('candle', (11.5, 18.5)),
        ],
        bloody=[(12, 17), (16, 23), (5, 13), (20, 16), (23, 12)],
        ambient=(0.58, 0.60, 0.66), fog=(12, 14, 22), floor=(70, 72, 76), ceiling=(20, 22, 28),
        riser=1, particles='dust', flicker=True, distant_kinds=('hurlement', 'festin'),
    )


# =============================================================================
#  NIVEAU 7 : observatoire (+2, sous le dôme)
# =============================================================================
def level_7():
    b = LevelBuilder(26, 21, wall=3)
    b.stairwell((4, 3), 'S', 'W', role='upper', to=6)    # arrivée depuis l'infirmerie
    b.put(5, 3, False)
    b.put(6, 3, False)
    b.room(7, 2, 22, 15, wall=3, ceil=2.4)              # grand dôme d'observation
    b.floor(11, 6, 18, 11, 0.15)                        # estrade du télescope
    b.floor(12, 7, 17, 10, 0.3)
    b.wall(14, 8, 15, 9, 10)                            # pied du télescope
    for x, y in ((9, 4), (20, 4), (9, 13), (20, 13)):
        b.put(x, y, 4)                                  # colonnes
    b.put(14, 16, DOOR)
    b.room(9, 17, 20, 19, wall=2)                       # salle radio
    b.put(17, 16, LEVER_OFF)                            # coupe l'alarme : ouvre le local d'armes
    b.put(23, 8, GATE)
    b.room(24, 6, 24, 10, wall=4)                       # local d'armes
    return b.done(
        name='NIVEAU +2  -  OBSERVATOIRE',
        spawn=(6.5, 3.5), angle=0.0,
        links={}, levers={(17, 16): 'armes7'}, gates={(23, 8): 'armes7'}, fires={},
        enemies=10,
        lights=[((7.5, 2.5), 'red'), ((22.5, 2.5), 'red'), ((7.5, 15.5), 'red'), ((22.5, 15.5), 'red'),
                ((14.5, 6.5), 'green'), ((9.5, 19.5), 'green'), ((20.5, 17.5), 'green')],
        items=[('armor', (24.5, 6.5)), ('ammo_shotgun', (24.5, 8.5)), ('medkit', (24.5, 10.5)),
               ('medkit', (10.5, 18.5))],
        guards=[((14.5, 12.5), 'caco'), ((19.5, 18.5), 'elite')],
        decor=[
            ('corpse_colonist', (12.5, 11.8)), ('blood', (12.8, 12.0)), ('corpse_soldier', (19.5, 7.5)),
            ('blood', (19.2, 7.8)), ('bones', (8.5, 14.5)), ('corpse_colonist', (21.5, 3.5)),
            ('hanging', (11.5, 2.6)), ('hanging', (17.5, 2.6)), ('barrel', (7.5, 15.5)), ('barrel', (22.5, 15.5)),
            ('corpse_colonist', (15.5, 18.5)), ('blood', (12.5, 18.5)), ('candle', (13.5, 7.5)),
            ('candle', (16.5, 10.5)),
        ],
        bloody=[(8, 1), (23, 12), (6, 16), (21, 20)],
        ambient=(0.52, 0.54, 0.68), fog=(8, 10, 26), floor=(52, 54, 66), ceiling=(10, 12, 24),
        riser=3, particles='dust', flicker=False, distant_kinds=('hurlement', 'festin'),
    )


# =============================================================================
#  CHAPITRE 2 - NIVEAU 10 : la surface (fuite vers le spatioport)
# =============================================================================
def level_10():
    b = LevelBuilder(60, 36, wall=ROCK)
    H = 3.0                                             # falaises : 3 hauteurs de mur
    b.room(1, 14, 8, 22, ceil=H)                        # parvis de la colonie
    b.wall(0, 17, 0, 19, 2)                             # porte de la colonie (derrière le joueur)
    b.room(9, 16, 20, 20, ceil=H)                       # canyon ouest
    b.room(12, 13, 15, 15, ceil=H)                      # renfoncement
    b.room(21, 8, 40, 28, ceil=H)                       # champ de cratères
    for x, y in ((24, 11), (25, 11), (27, 24), (33, 13), (34, 13), (34, 14), (38, 20), (30, 18), (23, 21)):
        b.put(x, y, ROCK)                               # rochers
    b.pit(28, 10, 30, 12)                               # flaques toxiques
    b.pit(35, 22, 37, 25)
    b.floor(31, 19, 33, 22, 0.15)                       # dunes
    b.floor(32, 20, 32, 21, 0.3)
    b.floor(22, 14, 24, 16, 0.2)
    b.room(29, 5, 35, 7, ceil=H)                        # chemin de la tour de contrôle
    b.room(30, 1, 34, 3, wall=2, ceil=1.2)              # tour de contrôle du spatioport
    b.put(32, 4, DOOR)
    b.put(32, 0, LEVER_OFF)                             # ouvre la barrière du spatioport
    b.room(41, 15, 47, 21, ceil=H)                      # canyon est
    for y in range(15, 22):
        b.put(48, y, GATE)                              # barrière du spatioport
    b.room(49, 8, 58, 28, ceil=H, floor=0.1)            # aire d'atterrissage
    # le vaisseau (image) est posé sur l'aire, nez au nord, porte à gauche (ouest)
    return b.done(
        name='SURFACE  -  ROUTE DU SPATIOPORT',
        spawn=(2.5, 18.5), angle=0.0,
        links={}, levers={(32, 0): 'spatioport'}, gates={(48, y): 'spatioport' for y in range(15, 22)},
        fires={(26, 17): 'epave', (36, 10): 'epave', (44, 20): 'epave'},
        facing={(32, 0): 'S'},
        ship={'pos': (54.0, 18.5), 'heading': -PI / 2, 'ramp': (52.2, 18.3), 'scale': 2.3, 'open': 'spatioport'},
        solid=[(x, y) for x in (53, 54) for y in range(16, 21)],
        enemies=16,
        lights=[((4.5, 14.5), 'red'), ((4.5, 22.5), 'red'), ((32.5, 1.5), 'green'), ((49.5, 8.5), 'blue'),
                ((49.5, 28.5), 'blue'), ((58.5, 8.5), 'blue'), ((58.5, 28.5), 'blue'), ((50.5, 18.5), 'green')],
        items=[('medkit', (13.5, 13.5)), ('ammo_shotgun', (14.5, 13.5)), ('medkit', (33.5, 2.5)),
               ('armor', (31.5, 2.5)), ('ammo_shotgun', (40.5, 27.5)), ('medkit', (21.5, 27.5))],
        guards=[((45.5, 18.5), 'cyber'), ((33.5, 6.5), 'elite')],
        decor=[
            ('barrel', (10.5, 16.5)), ('barrel', (11.2, 16.5)), ('corpse_soldier', (16.5, 19.5)),
            ('blood', (16.8, 19.2)), ('corpse_colonist', (22.5, 9.5)), ('bones', (26.5, 26.5)),
            ('corpse_colonist', (35.5, 18.5)), ('blood', (35.2, 18.8)), ('barrel', (39.5, 9.5)),
            ('barrel', (39.5, 27.5)), ('corpse_caco', (30.0, 15.5)), ('bones', (42.5, 15.5)),
            ('corpse_soldier', (50.5, 10.5)), ('blood', (50.8, 10.8)), ('barrel', (57.5, 27.5)),
        ],
        bloody=[],
        ambient=(0.74, 0.6, 0.52), fog=(70, 34, 24), floor=(120, 70, 50), ceiling=(60, 30, 25),
        riser=ROCK, particles='embers', flicker=False, sky=True,
        waves={'every': (4500, 7500), 'max_alive': 22, 'kinds': ('soldier', 'caco', 'caco', 'mv', 'soldier')},
        distant_kinds=('hurlement', 'festin'), distant_every=(12000, 25000),
    )


# =============================================================================
#  CHAPITRE 4 - NIVEAUX 20 / 21 : base sous-marine Thalassa
# =============================================================================
def level_20():
    b = LevelBuilder(34, 26, wall=AQUA)
    b.room(1, 9, 9, 17)                                 # hangar d'amarrage (le sous-marin est à quai dehors)
    b.vault(1, 9, 9, 17, 1.2, 2.2)                      # grand toit arrondi
    b.floor(3, 11, 6, 15, 0.1)                          # quai de débarquement
    b.put(0, 11, PORTHOLE)
    b.put(0, 15, PORTHOLE)
    b.put(0, 13, PORTHOLE)
    b.put(10, 13, DOOR)
    b.room(11, 12, 24, 14)                              # couloir principal (tube voûté)
    b.vault(11, 12, 24, 14, 1.15, 1.6)
    for x in (13, 17, 21):
        b.put(x, 11, PORTHOLE)                          # hublots sur l'océan
        b.put(x, 15, PORTHOLE)
    b.put(15, 15, GATE)                                 # quartiers verrouillés (levier des pompes)
    b.room(12, 16, 18, 22, wall=AQUA)                   # quartiers de l'équipage
    b.vault(12, 16, 18, 22, 1.1, 1.5)
    b.put(20, 11, False)
    b.room(18, 3, 26, 10)                               # salle des pompes
    b.vault(18, 3, 26, 10, 1.2, 1.9)
    b.wall(20, 5, 21, 6, 3)                             # pompes de cale
    b.wall(23, 5, 24, 6, 3)
    b.put(25, 13, DOOR)
    b.room(26, 11, 32, 18)                              # poste de contrôle
    b.vault(26, 11, 32, 18, 1.1, 1.6)
    b.put(33, 14, PORTHOLE)
    b.put(27, 4, LEVER_OFF)
    b.stairwell((29, 19), 'S', 'W', role='upper', to=21)  # escalier vers les laboratoires
    b.weather(AQUA, MOLD, 0.35, seed=20)                # humidité : moisissures
    b.weather(AQUA, CRACK, 0.12, seed=120)              # fissures qui suintent
    b.weather(MOLD, CRACK, 0.08, seed=121)
    debris = [(14, 12), (22, 14), (14, 19), (17, 17), (25, 8), (31, 12), (2, 16), (8, 10)]
    return b.done(
        name='THALASSA  -  HANGAR D\'AMARRAGE',
        spawn=(2.5, 10.5), angle=0.0,
        links={}, levers={(27, 4): 'pompes'}, gates={(15, 15): 'pompes'}, fires={},
        facing={(0, 13): 'E', (0, 11): 'E', (0, 15): 'E', (27, 4): 'W'},
        enemies=11,
        skylights=[(x, y) for x in (4, 5, 6) for y in (12, 13, 14)] + [(17, 13), (18, 13), (21, 13), (22, 13),
                   (22, 4), (22, 9), (21, 9), (23, 9), (29, 14), (29, 15)],
        solid=debris,
        lights=[((1.5, 9.5), 'blue'), ((9.5, 17.5), 'blue'), ((12.5, 22.5), 'red'),
                ((32.5, 11.5), 'green'), ((26.5, 18.5), 'red')],
        items=[('medkit', (17.5, 21.5)), ('ammo_plasma', (12.5, 16.5)), ('ammo_plasma', (25.5, 9.5)),
               ('armor', (31.5, 17.5)), ('medkit', (8.5, 9.5))],
        guards=[((29.5, 14.5), 'elite')],
        decor=[('debris', (x + 0.5, y + 0.5)) for x, y in debris] + [
            ('corpse_colonist', (7.5, 16.5)), ('blood', (7.8, 16.2)), ('barrel', (1.5, 17.5)),
            ('corpse_soldier', (16.5, 13.5)), ('blood', (16.2, 13.2)),
            ('bones', (13.5, 18.5)), ('corpse_colonist', (15.5, 20.5)), ('hanging', (17.5, 21.5)),
            ('corpse_colonist', (19.5, 8.5)), ('barrel', (25.5, 3.5)), ('corpse_mv', (28.5, 12.5)),
            ('blood', (30.5, 16.5)),
            ('wire', (19.5, 13.5)), ('wire', (12.5, 13.0)), ('wire', (27.5, 15.5)), ('wire', (22.5, 7.5)),
            ('wire', (6.0, 9.6)),
            ('leak', (7.5, 10.5)), ('puddle', (7.5, 10.6)), ('leak', (15.5, 13.0)), ('puddle', (15.6, 13.2)),
            ('leak', (22.0, 8.5)), ('puddle', (22.0, 8.0)), ('puddle', (19.5, 4.0)), ('leak', (30.5, 12.0)),
            ('puddle', (30.4, 12.3)), ('puddle', (16.0, 19.5)), ('puddle', (2.5, 15.5)),
        ],
        bloody=[(11, 15), (19, 2), (27, 10)],
        ambient=(0.40, 0.50, 0.58), fog=(4, 14, 22), floor=(40, 48, 52), ceiling=(14, 20, 24),
        riser=AQUA, particles='drips', flicker=True,
        distant_kinds=('festin', 'hurlement', 'coque', 'goutte'),
    )


def level_21():
    b = LevelBuilder(34, 26, wall=AQUA)
    b.stairwell((5, 1), 'S', 'W', role='lower', to=20)   # arrivée depuis le hangar
    b.put(2, 6, False)                                   # sortie de la cage
    b.put(2, 7, False)
    b.room(1, 8, 8, 13)                                  # vestibule
    b.vault(1, 8, 8, 13, 1.1, 1.5)
    b.put(4, 14, DOOR)
    b.room(2, 15, 12, 23)                                # laboratoire des spécimens
    b.vault(2, 15, 12, 23, 1.2, 2.0)
    for (x, y), code in zip(((1, 18), (1, 21), (6, 24), (9, 24), (13, 17), (13, 20)), (12, 13, 14, 15, 16, 17)):
        b.put(x, y, code)                                # cuves de spécimens
    b.wall(7, 19, 7, 20, 3)                              # table d'expérimentation
    b.put(9, 11, False)
    b.room(10, 10, 22, 13)                               # couloir des cellules
    b.vault(10, 10, 22, 13, 1.1, 1.5)
    b.put(16, 9, PORTHOLE)
    b.put(23, 12, DOOR)
    b.room(24, 4, 32, 21)                                # salle de confinement
    b.vault(24, 4, 32, 21, 1.2, 2.2)
    b.wall(27, 9, 29, 15, AQUA)                          # bloc central
    b.put(28, 15, GATE)                                  # cellule (vide : on l'a emmené plus bas...)
    b.room(28, 12, 28, 14)
    b.put(26, 3, LEVER_OFF)
    b.put(33, 8, PORTHOLE)
    b.put(33, 17, PORTHOLE)
    b.put(33, 12, PORTHOLE)
    b.stairwell((23, 16), 'W', 'S', role='upper', to=22)  # descente vers... le Nid
    b.weather(AQUA, MOLD, 0.45, seed=21)                 # le niveau inférieur est le plus rongé
    b.weather(AQUA, CRACK, 0.14, seed=221)
    b.weather(MOLD, CRACK, 0.1, seed=222)
    debris = [(17, 10), (13, 13), (31, 9), (26, 20), (3, 12), (11, 21), (24, 6)]
    return b.done(
        name='THALASSA  -  LABORATOIRES DES PROFONDEURS',
        spawn=(3.5, 9.5), angle=0.0,
        links={}, levers={(26, 3): 'cellule'}, gates={(28, 15): 'cellule'}, fires={},
        facing={(16, 9): 'S', (33, 8): 'W', (33, 17): 'W', (33, 12): 'W', (26, 3): 'S'},
        enemies=12,
        skylights=[(6, 17), (7, 17), (8, 17), (6, 22), (7, 22), (8, 22), (15, 11), (15, 12), (19, 11), (19, 12),
                   (30, 6), (30, 7), (25, 18), (26, 18), (31, 18)],
        solid=debris,
        lights=[((1.5, 10.5), 'blue'), ((2.5, 16.5), 'green'), ((12.5, 23.5), 'green'),
                ((24.5, 4.5), 'red'), ((32.5, 21.5), 'red'), ((24.5, 16.5), 'red')],
        items=[('medkit', (11.5, 16.5)), ('ammo_plasma', (2.5, 22.5)), ('ammo_plasma', (21.5, 10.5)),
               ('medkit', (31.5, 4.5)), ('armor', (24.5, 21.5)), ('ammo_plasma', (28.5, 12.5)),
               ('medkit', (28.5, 13.5))],
        guards=[((30.5, 18.5), 'cyber'), ((25.5, 7.5), 'elite'), ((10.5, 20.5), 'caco')],
        decor=[('debris', (x + 0.5, y + 0.5)) for x, y in debris] + [
            ('corpse_colonist', (5.5, 12.5)), ('blood', (5.8, 12.2)), ('bones', (3.5, 22.5)),
            ('corpse_colonist', (10.5, 17.5)), ('blood', (10.2, 17.8)), ('hanging', (4.5, 18.5)),
            ('corpse_soldier', (14.5, 11.5)), ('blood', (18.5, 12.5)), ('corpse_colonist', (25.5, 19.5)),
            ('bones', (31.5, 11.5)), ('barrel', (32.5, 4.5)), ('corpse_mv', (30.5, 8.5)),
            ('blood', (28.5, 13.0)), ('bones', (28.5, 12.2)),
            ('wire', (12.5, 11.5)), ('wire', (20.5, 12.5)), ('wire', (25.5, 11.5)), ('wire', (31.5, 15.5)),
            ('wire', (5.5, 19.5)), ('wire', (4.5, 9.5)),
            ('leak', (5.5, 10.5)), ('puddle', (5.5, 10.8)), ('leak', (8.5, 21.5)), ('puddle', (8.3, 21.8)),
            ('puddle', (3.5, 17.5)), ('leak', (18.5, 11.0)), ('puddle', (18.4, 11.3)), ('leak', (31.5, 13.5)),
            ('puddle', (31.3, 13.8)), ('puddle', (25.5, 16.5)), ('leak', (25.0, 9.5)), ('puddle', (25.2, 9.8)),
        ],
        bloody=[(1, 15), (13, 23), (23, 9), (27, 15), (29, 15)],
        ambient=(0.36, 0.46, 0.56), fog=(2, 10, 18), floor=(36, 44, 48), ceiling=(10, 16, 20),
        riser=AQUA, particles='drips', flicker=True,
        distant_kinds=('festin', 'hurlement', 'coque', 'goutte'), distant_every=(14000, 30000),
    )


# =============================================================================
#  CHAPITRE 4 - NIVEAU 22 : LE NID (cauchemar, sous la base)
# =============================================================================
def level_22():
    b = LevelBuilder(40, 31, wall=FLESH)
    b.stairwell((8, 3), 'W', 'S', role='lower', to=21)   # on descend depuis les laboratoires
    b.room(1, 6, 7, 10, ceil=1.4)                        # première grotte : la base devient de la chair
    b.room(8, 8, 14, 9)                                  # boyau
    b.room(15, 4, 23, 12, ceil=2.0)                      # grotte des cocons
    b.pit(18, 7, 20, 9)                                  # mare de sang
    b.room(3, 11, 4, 18)                                 # boyau sud
    b.room(1, 19, 12, 26, ceil=1.6)                      # charnier
    b.put(6, 22, FLESH)
    b.put(9, 23, FLESH)
    b.room(19, 13, 20, 14)                               # passage vers le coeur
    b.room(13, 22, 15, 23)
    b.room(16, 15, 34, 28, ceil=2.6)                     # LE COEUR DU NID
    for x, y in ((20, 18), (20, 25), (30, 18), (30, 25), (25, 21)):
        b.put(x, y, FLESH_EYES)                          # piliers de chair
    b.pit(22, 19, 23, 20)
    b.pit(27, 23, 28, 25)
    b.floor(24, 20, 26, 22, 0.2)                         # amas palpitant au centre
    b.put(25, 21, FLESH_EYES)
    b.room(35, 19, 38, 24, ceil=1.6)                     # alcôve du cocon
    b.room(35, 21, 35, 22)
    b.weather(FLESH, FLESH_EYES, 0.1, seed=22)
    return b.done(
        name='NIVEAU -3  -  LE NID',
        spawn=(3.5, 7.5), angle=0.0,
        links={}, levers={}, gates={}, fires={},
        enemies=14, hostage=(37.2, 21.6), hostage_image='cocoon', liquid_kind='blood', dark=True,
        lights=[((22.5, 8.5), 'red'), ((25.5, 21.5), 'red'), ((37.5, 21.5), 'red'), ((6.5, 22.5), 'red')],
        items=[('medkit', (1.5, 26.5)), ('ammo_plasma', (12.5, 19.5)), ('ammo_plasma', (23.5, 4.5)),
               ('armor', (16.5, 28.5)), ('medkit', (33.5, 15.5)), ('ammo_plasma', (34.5, 28.5))],
        guards=[((25.5, 17.5), 'cyber'), ((31.5, 27.5), 'elite'), ((17.5, 16.5), 'elite'),
                ((21.5, 5.5), 'caco'), ((36.5, 23.5), 'caco')],
        decor=[
            ('cocoon', (16.5, 5.0)), ('cocoon', (22.5, 11.5)), ('cocoon', (15.5, 11.0)), ('cocoon', (23.0, 6.0)),
            ('cocoon', (17.0, 27.5)), ('cocoon', (33.5, 16.0)), ('cocoon', (33.5, 27.5)), ('cocoon', (19.0, 15.6)),
            ('cocoon', (38.2, 19.6)), ('cocoon', (38.2, 23.6)),
            ('hanging', (2.5, 20.5)), ('hanging', (5.5, 24.5)), ('hanging', (10.5, 20.5)), ('hanging', (8.5, 25.5)),
            ('hanging', (21.5, 16.5)), ('hanging', (29.5, 26.5)), ('hanging', (26.5, 16.5)),
            ('bones', (2.5, 25.5)), ('bones', (4.5, 21.5)), ('bones', (11.5, 24.5)), ('bones', (7.5, 19.5)),
            ('bones', (24.5, 27.5)), ('bones', (31.5, 20.5)), ('bones', (17.5, 23.5)),
            ('corpse_colonist', (3.5, 23.5)), ('corpse_colonist', (9.5, 21.5)), ('corpse_soldier', (11.0, 26.0)),
            ('corpse_colonist', (18.5, 21.5)), ('corpse_colonist', (28.5, 17.5)), ('corpse_soldier', (32.5, 23.5)),
            ('blood', (3.8, 23.2)), ('blood', (9.2, 21.8)), ('blood', (18.2, 21.8)), ('blood', (28.8, 17.2)),
            ('blood', (5.5, 8.5)), ('blood', (12.5, 8.5)), ('blood', (36.5, 21.5)), ('blood', (25.5, 26.5)),
        ],
        bloody=[],
        ambient=(0.11, 0.06, 0.06), fog=(0, 0, 0), floor=(46, 16, 16), ceiling=(22, 6, 8), floor_kind='flesh',
        riser=FLESH, particles='ash', flicker=True,
        distant_kinds=('festin', 'hurlement', 'murmure'), distant_every=(7000, 16000),
    )


# =============================================================================
#  CHAPITRE 5 - NIVEAU 30 : STATION KEPLER EN PERDITION
#  Coque percée : zones sans air (oxygène limité), générateurs à relancer, brèches à colmater.
# =============================================================================
def level_30():
    b = LevelBuilder(40, 30, wall=STATION)
    b.room(1, 12, 6, 17, ceil=1.4)                      # quai d'amarrage (ton vaisseau est arrimé dehors)
    b.put(0, 13, SPACE_WINDOW)
    b.put(0, 16, SPACE_WINDOW)
    b.room(7, 14, 9, 15)                                # sas
    # anneau principal de la station
    b.room(10, 3, 36, 4)
    b.room(10, 25, 36, 26)
    b.room(10, 3, 11, 26)
    b.room(35, 3, 36, 26)
    for x in (12, 16, 20, 28, 32):                      # baies vitrées sur l'espace
        b.put(x, 2, SPACE_WINDOW)
        b.put(x, 27, SPACE_WINDOW)
    for y in (6, 22, 24):
        b.put(37, y, SPACE_WINDOW)
    b.put(24, 2, BREACH)                                # brèche n°1 (anneau nord)
    b.put(37, 15, BREACH2)                              # brèche n°2 (anneau est)
    # générateurs
    b.room(14, 6, 19, 10)
    b.put(16, 5, DOOR)
    b.put(13, 8, LEVER_OFF)
    b.room(27, 6, 32, 10)
    b.put(29, 5, DOOR)
    b.put(33, 8, LEVER_OFF)
    b.room(14, 19, 19, 23)
    b.put(16, 24, DOOR)
    b.put(13, 21, LEVER_OFF)
    b.wall(16, 8, 17, 8, 3)                             # turbines
    b.wall(29, 8, 30, 8, 3)
    b.wall(16, 21, 17, 21, 3)
    # infirmerie, armurerie (dans la zone sans air !), hydroponie
    b.room(13, 13, 17, 16)
    b.put(12, 15, DOOR)
    b.room(29, 13, 33, 16)
    b.put(34, 14, DOOR)
    b.room(27, 19, 32, 23)
    b.put(29, 24, DOOR)
    # passerelle de commandement (dôme vitré), fermée tant que le courant n'est pas rétabli
    b.put(23, 5, False)
    b.room(23, 6, 23, 10)
    b.put(23, 11, GATE)
    b.room(20, 12, 26, 17, ceil=1.8)
    return b.done(
        name='STATION KEPLER  -  SECTEUR HABITATION',
        spawn=(2.5, 14.5), angle=0.0,
        links={}, fires={},
        levers={(13, 8): 'gen1', (33, 8): 'gen2', (13, 21): 'gen3'},
        gates={(23, 11): 'courant'},
        facing={(13, 8): 'E', (33, 8): 'W', (13, 21): 'E', (24, 2): 'S', (37, 15): 'W', (0, 13): 'E', (0, 16): 'E'},
        enemies=15,
        vacuum={'breche1': (17, 3, 31, 4), 'breche2': (35, 9, 36, 21)},
        objectives=[('breche1', 'seal', (24.5, 3.35), "COLMATER LA BRECHE NORD", ()),
                    ('breche2', 'seal', (36.4, 15.5), "COLMATER LA BRECHE EST", ())],
        missions=[
            {'id': 'courant', 'kind': 'levers', 'groups': ['gen1', 'gen2', 'gen3'], 'opens': 'courant',
             'text': "Retablis le courant : relance les 3 generateurs", 'short': "courant retabli",
             'marker': 'GENERATEUR'},
            {'id': 'breches', 'kind': 'targets', 'targets': ['breche1', 'breche2'],
             'text': "Colmate les 2 breches de la coque (maintiens E)", 'short': "coque etanche", 'marker': 'BRECHE'},
            {'id': 'passerelle', 'kind': 'reach', 'zone': (20, 12, 26, 17), 'needs': ['courant', 'breches'],
             'text': "Rejoins la passerelle de commandement", 'short': "passerelle atteinte", 'marker': 'PASSERELLE'},
        ],
        sky_view='space',
        skylights=[(x, y) for x in range(20, 27) for y in range(12, 18)] + [(x, y) for x in (12, 13, 14) for y in (3, 4)]
        + [(x, y) for x in (30, 31) for y in (25, 26)],
        lights=[((1.5, 12.5), 'blue'), ((6.5, 17.5), 'blue'), ((10.5, 3.5), 'red'), ((36.5, 26.5), 'red'),
                ((10.5, 26.5), 'red'), ((19.5, 6.5), 'green'), ((27.5, 6.5), 'green'), ((14.5, 23.5), 'green'),
                ((13.5, 13.5), 'blue'), ((32.5, 23.5), 'green'), ((23.5, 14.5), 'blue')],
        items=[('medkit', (16.5, 15.5)), ('medkit', (13.5, 16.5)), ('armor', (17.5, 13.5)),
               ('ammo_plasma', (32.5, 13.5)), ('ammo_plasma', (32.5, 16.5)), ('armor', (30.5, 16.5)),
               ('ammo_plasma', (19.5, 22.5)), ('medkit', (27.5, 22.5))],
        guards=[((23.5, 15.5), 'elite'), ((31.5, 14.5), 'cyber'), ((30.5, 8.5), 'elite')],
        decor=[('o2', (1.5, 16.6)), ('o2', (10.5, 5.6)), ('o2', (31.6, 19.4)), ('o2', (36.4, 7.6)), ('o2', (35.6, 23.4)),
               ('corpse_soldier', (20.5, 3.6)), ('blood', (20.8, 3.2)), ('corpse_colonist', (35.5, 12.5)),
               ('corpse_colonist', (18.5, 25.5)), ('blood', (18.2, 25.8)), ('bones', (11.5, 10.5)),
               ('corpse_colonist', (15.5, 9.5)), ('barrel', (14.5, 6.5)), ('barrel', (31.5, 6.5)),
               ('corpse_soldier', (28.5, 20.5)), ('hanging', (30.5, 21.5)), ('debris', (26.5, 3.5)),
               ('debris', (36.5, 18.5)), ('wire', (11.0, 18.5)), ('wire', (35.5, 25.5)), ('wire', (22.5, 25.5)),
               ('blood', (24.5, 16.5)), ('corpse_colonist', (21.5, 13.5))],
        bloody=[(12, 9), (34, 20), (9, 13)],
        ambient=(0.50, 0.54, 0.62), fog=(6, 8, 14), floor=(92, 96, 104), ceiling=(40, 44, 52),
        riser=STATION, particles='dust', flicker=True,
        distant_kinds=('hurlement', 'festin', 'coque'),
    )


# =============================================================================
#  CHAPITRE 5 - NIVEAU 31 : HADES, MINE DE GLACE
#  Le froid tue : il faut passer de brasero en brasero. Mineurs à sauver, cellules d'énergie, ascenseur.
# =============================================================================
def level_31():
    b = LevelBuilder(46, 34, wall=ICE)
    H = 3.0
    b.room(1, 1, 16, 14, ceil=H)                        # plaine glacée (blizzard), ton vaisseau s'y est posé
    for x, y in ((11, 3), (12, 3), (13, 9), (4, 11), (9, 12), (15, 5)):
        b.put(x, y, ICE)                                # blocs de glace
    b.room(17, 6, 20, 8, ceil=1.6, wall=FROZEN)         # entrée de la mine
    b.room(21, 6, 40, 8, wall=FROZEN)                   # galerie principale
    b.room(24, 1, 29, 4, wall=FROZEN)                   # refuge chauffé
    b.put(26, 5, DOOR)
    b.room(36, 1, 44, 4, ceil=1.6)                      # grotte du lac gelé
    b.put(38, 5, False)
    b.pit(38, 2, 41, 3)                                 # eau glacée
    b.room(30, 9, 32, 20, wall=FROZEN)                  # puits de descente
    b.room(22, 12, 28, 17, wall=FROZEN)                 # salle des machines
    b.put(29, 14, False)
    b.wall(24, 14, 26, 15, 3)                           # foreuse
    b.room(34, 12, 42, 17, wall=FROZEN)                 # dortoir des mineurs (chauffé)
    b.put(33, 14, DOOR)
    b.room(18, 21, 40, 31, ceil=2.2)                    # caverne profonde
    for x, y in ((22, 24), (27, 28), (33, 23), (37, 27), (24, 30)):
        b.put(x, y, ICE)                                # piliers de glace
    b.pit(29, 24, 31, 25)
    b.pit(20, 27, 21, 29)
    b.put(31, 21, False)
    # cabine de l'ascenseur du puits : on y entre par une porte, la cabine descend vraiment
    b.room(42, 25, 43, 27)
    for x in range(41, 45):
        b.put(x, 24, ELEV)
        b.put(x, 28, ELEV)
    for y in range(24, 29):
        b.put(41, y, ELEV)
        b.put(44, y, ELEV)
    b.put(41, 26, DOOR)
    b.put(44, 25, 99)                                    # cadran d'étage, à côté du pupitre
    b.extra_facing[(44, 25)] = 'W'                       # (visible seulement depuis la cabine)
    return b.done(
        name='HADES  -  MINE DE GLACE',
        spawn=(2.5, 2.5), angle=0.6,
        links={}, levers={}, gates={}, fires={},
        enemies=16, liquid_kind='water', cold={'rate': 0.0028}, rescue_needs_clear=False,
        warm=[(24, 1, 29, 4), (34, 12, 42, 17), (42, 25, 43, 27)],      # refuges + cabine d'ascenseur
        sky=True, sky_tint=(185, 205, 235),
        ship={'pos': (6.5, 6.0), 'heading': 0.4, 'ramp': (-9, -9), 'scale': 2.3, 'open': None},
        solid=[(x, y) for x in (6, 7) for y in (5, 6)],
        hostages=[('m1', 'LE MINEUR KOWALSKI', (41.5, 13.0)), ('m2', 'LA MINEUSE AYANA', (43.5, 1.5)),
                  ('m3', 'LE MINEUR DUVAL', (19.0, 30.4))],
        cells=[('c1', (37.0, 4.0)), ('c2', (22.5, 16.5)), ('c3', (39.5, 22.0)), ('c4', (25.5, 26.5))],
        objectives=[('ascenseur', 'console', (43.62, 26.5), "DEMARRER L'ASCENSEUR", ('mineurs', 'cellules'))],
        elevator={'door': (41, 26), 'needs': ['mineurs', 'cellules'], 'cabin': (42, 25, 43, 27)},
        gusts={'every': (9000, 16000), 'dur': 3200}, slippery=0.35, floor_kind='ice',
        missions=[
            {'id': 'mineurs', 'kind': 'rescue', 'hostages': ['m1', 'm2', 'm3'],
             'text': "Retrouve et libere les 3 mineurs pris au piege", 'short': "mineurs sauves", 'marker': 'MINEUR'},
            {'id': 'cellules', 'kind': 'collect', 'items': ['c1', 'c2', 'c3', 'c4'],
             'text': "Recupere les 4 cellules d'energie", 'short': "cellules recuperees", 'marker': 'CELLULE'},
            {'id': 'ascenseur', 'kind': 'targets', 'targets': ['ascenseur'], 'needs': ['mineurs', 'cellules'],
             'text': "Redemarre l'ascenseur du puits (maintiens E)", 'short': "ascenseur en marche",
             'marker': 'ASCENSEUR'},
        ],
        lights=[((26.5, 1.5), 'fire'), ((38.5, 12.5), 'fire'), ((30.5, 9.5), 'red'), ((42.5, 25.5), 'green'),
                ((36.5, 1.5), 'blue'), ((18.5, 21.5), 'blue'), ((40.5, 31.5), 'blue')],
        items=[('medkit', (28.5, 3.5)), ('ammo_plasma', (24.5, 3.5)), ('medkit', (41.5, 16.5)),
               ('armor', (35.5, 16.5)), ('ammo_plasma', (27.5, 12.5)), ('ammo_plasma', (39.5, 30.5)),
               ('medkit', (18.5, 23.5))],
        guards=[((29.5, 28.5), 'cyber'), ((40.5, 3.5), 'caco'), ((25.5, 16.5), 'elite')],
        decor=[('brazier', (4.5, 4.5)), ('brazier', (13.5, 12.5)), ('brazier', (27.0, 2.5)), ('brazier', (24.5, 12.6)),
               ('brazier', (38.5, 14.5)), ('brazier', (31.5, 19.4)), ('brazier', (25.5, 22.5)),
               ('brazier', (35.5, 30.5)), ('brazier', (39.4, 28.6)), ('brazier', (37.5, 7.4)), ('brazier', (21.5, 7.4)),
               ('corpse_colonist', (9.5, 8.5)), ('bones', (14.5, 2.5)), ('corpse_soldier', (19.5, 7.5)),
               ('blood', (19.8, 7.2)), ('corpse_colonist', (33.5, 7.5)), ('debris', (35.5, 7.5)),
               ('corpse_colonist', (23.5, 13.5)), ('hanging', (27.5, 16.5)), ('bones', (36.5, 15.5)),
               ('corpse_colonist', (28.5, 30.5)), ('blood', (28.2, 30.8)), ('bones', (34.5, 26.5)),
               ('debris', (26.5, 22.5)), ('corpse_soldier', (38.5, 29.5)), ('wire', (31.5, 13.5)),
               ('wire', (39.5, 7.0))] + [('icicles', p) for p in (
                   (22.5, 7.0), (28.5, 8.0), (34.5, 6.2), (25.5, 13.0), (31.0, 12.0), (36.5, 12.4), (40.5, 15.6),
                   (20.5, 22.0), (30.5, 21.6), (38.5, 22.2), (24.5, 30.6), (33.5, 30.6), (26.5, 4.2), (39.5, 1.4))],
        bloody=[],
        ambient=(0.70, 0.76, 0.86), fog=(170, 190, 210), floor=(190, 200, 212), ceiling=(110, 120, 135),
        riser=ICE, particles='snow', flicker=False,
        distant_kinds=('hurlement', 'festin'), distant_every=(15000, 30000),
    )


# =============================================================================
#  CHAPITRE 5 - NIVEAU 32 : LE VAISSEAU INCONNU (sous la glace d'Hadès)
#  Poser des charges sur les 3 coeurs du vaisseau, puis s'évader avant l'explosion.
# =============================================================================
def level_32():
    b = LevelBuilder(46, 34, wall=BIOMECH)
    b.room(1, 14, 6, 19, wall=FROZEN)                   # arrivée : l'ascenseur a percé la coque
    b.room(7, 16, 14, 17)                               # boyau organique
    b.room(15, 10, 27, 23, ceil=2.4)                    # chambre centrale
    for x, y in ((18, 13), (24, 13), (18, 20), (24, 20)):
        b.put(x, y, ALIEN_GLOW)                         # colonnes vivantes
    b.pit(20, 15, 22, 18)                               # bassin d'acide
    b.room(21, 8, 22, 9)
    b.room(18, 1, 26, 7, ceil=2.0)                      # coeur n°1 (nord)
    b.room(21, 24, 22, 25)
    b.room(17, 26, 27, 32, ceil=2.0)                    # coeur n°2 (sud)
    b.pit(18, 30, 19, 31)
    b.room(28, 16, 31, 17)
    b.room(32, 8, 44, 26, ceil=3.0)                     # arène du GARDIEN, coeur n°3
    for x, y in ((35, 11), (41, 11), (35, 23), (41, 23)):
        b.put(x, y, ALIEN_GLOW)
    b.pit(37, 14, 38, 15)
    b.pit(40, 20, 41, 21)
    for x in range(38, 42):
        b.put(x, 27, GATE)                              # sas d'évacuation (s'ouvre après les charges)
    b.room(36, 28, 44, 32, wall=FROZEN)                 # baie des capsules de sauvetage
    b.weather(BIOMECH, ALIEN_GLOW, 0.12, seed=32)
    return b.done(
        name='LE VAISSEAU INCONNU',
        spawn=(2.5, 16.5), angle=0.0,
        links={}, levers={}, fires={},
        gates={(x, 27): 'evacuation' for x in range(38, 42)},
        enemies=16,
        objectives=[('coeur1', 'core', (22.0, 3.0), "POSER UNE CHARGE SUR LE COEUR", ()),
                    ('coeur2', 'core', (22.0, 30.0), "POSER UNE CHARGE SUR LE COEUR", ()),
                    ('coeur3', 'core', (40.5, 17.0), "POSER UNE CHARGE SUR LE COEUR", ())],
        missions=[
            {'id': 'charges', 'kind': 'targets', 'targets': ['coeur1', 'coeur2', 'coeur3'], 'opens': 'evacuation',
             'text': "Pose une charge sur les 3 coeurs du vaisseau (maintiens E)", 'short': "charges posees",
             'marker': 'COEUR'},
            {'id': 'evasion', 'kind': 'escape', 'zone': (36, 28, 44, 32), 'time': 100, 'needs': ['charges'],
             'text': "EVACUATION : rejoins les capsules avant l'explosion !", 'short': "evade", 'marker': 'CAPSULES'},
        ],
        waves={'every': (2500, 4500), 'max_alive': 24, 'kinds': ('caco', 'mv', 'soldier', 'elite', 'caco'),
               'after': 'charges'},
        lights=[((22.0, 3.0), 'green'), ((22.0, 30.0), 'green'), ((40.5, 17.0), 'green'), ((15.5, 10.5), 'green'),
                ((27.5, 23.5), 'green'), ((2.5, 14.5), 'blue'), ((40.5, 30.5), 'blue')],
        items=[('medkit', (5.5, 18.5)), ('ammo_plasma', (5.5, 14.5)), ('armor', (26.5, 10.5)),
               ('ammo_plasma', (25.5, 1.5)), ('medkit', (18.5, 1.5)), ('ammo_plasma', (26.5, 31.5)),
               ('medkit', (32.5, 8.5)), ('armor', (44.5, 8.5)), ('ammo_plasma', (32.5, 26.5))],
        guards=[((40.5, 19.0), 'boss'), ((22.5, 5.5), 'elite'), ((22.5, 28.0), 'elite'), ((26.5, 16.5), 'cyber')],
        decor=[('cocoon', (19.0, 2.0)), ('cocoon', (25.5, 6.5)), ('cocoon', (17.5, 31.5)), ('cocoon', (26.5, 27.0)),
               ('cocoon', (33.0, 9.0)), ('cocoon', (44.0, 25.5)), ('hanging', (16.5, 22.5)), ('hanging', (26.5, 11.5)),
               ('bones', (8.5, 16.5)), ('bones', (30.5, 16.5)), ('corpse_soldier', (12.5, 17.2)),
               ('blood', (12.8, 16.8)), ('corpse_colonist', (34.5, 24.5)), ('bones', (42.5, 9.5)),
               ('debris', (3.5, 14.5)), ('debris', (5.5, 19.5)), ('wire', (4.5, 16.5)), ('corpse_soldier', (39.5, 31.0))],
        bloody=[],
        ambient=(0.24, 0.32, 0.26), fog=(2, 10, 6), floor=(40, 52, 44), ceiling=(14, 22, 16),
        riser=BIOMECH, particles='spores', flicker=True,
        distant_kinds=('hurlement', 'murmure', 'festin'), distant_every=(9000, 18000),
    )


# =============================================================================
#  CHAPITRE 6 - NIVEAU 60 : LES DUNES DE SEL (désert, jeep pilotable, 3 bâtiments)
# =============================================================================
def level_60():
    """Désert immense : rien que des dunes à perte de vue ; les seuls murs sont trois grandes centrales
    électriques (halls, couloirs, salle des turbines, étage relié par un escalier ET un ascenseur)."""
    W, H = 128, 104
    b = LevelBuilder(W, H, wall=SANDSTONE)
    OPEN = 3.2
    b.room(4, 4, W - 5, H - 5, ceil=OPEN)
    b.dunes(4, 4, W - 5, H - 5, amp=0.42, step=0.25, seed=60)   # dunes douces : peu de marches
    lifts, gens, indoor, levers, facing, lights, doors_gate = [], [], [], {}, {}, [], {}
    elevators = []
    metal = set()
    decor, items, guards = [], [], []
    CW, CH = 30, 22
    TOP = 2.6                                     # plafond des centrales (le même partout : toit plat)

    def central(ox, oy, group, gate=None):
        """Centrale électrique de 30 x 22 cases, porte au nord.
        Rez-de-chaussée : hall, vestiaires, atelier, couloir, salle des turbines (7 générateurs).
        Étage (+1) : salle de contrôle (sectionneur) et bureau, par l'escalier du couloir ou l'ascenseur."""
        def R(x0, y0, x1, y1, **kw):
            b.room(ox + x0, oy + y0, ox + x1, oy + y1, **kw)

        def F(x0, y0, x1, y1, h, head=None):
            for x in range(ox + x0, ox + x1 + 1):
                for y in range(oy + y0, oy + y1 + 1):
                    b.fh[(x, y)] = h
                    b.ch[(x, y)] = TOP          # plafond unique dans tout le bâtiment
                    metal.add((x, y))
        b.floor(ox - 3, oy - 3, ox + CW + 2, oy + CH + 2, 0.0)      # terrain aplani autour
        b.wall(ox, oy, ox + CW - 1, oy + CH - 1, SHED)
        R(11, 1, 18, 5, ceil=TOP)                                  # hall d'entrée
        b.put(ox + 14, oy, GATE if gate else DOOR)
        if gate:
            doors_gate[(ox + 14, oy)] = gate
        R(1, 1, 9, 5, ceil=TOP)                                    # vestiaires
        b.put(ox + 10, oy + 3, False)
        R(20, 1, 28, 5, ceil=TOP)                                  # atelier
        b.put(ox + 19, oy + 3, DOOR)
        R(1, 7, 28, 8, ceil=TOP)                                   # grand couloir
        b.put(ox + 14, oy + 6, False)
        b.put(ox + 15, oy + 6, False)
        b.put(ox + 5, oy + 6, False)
        for i, x in enumerate(range(21, 26)):                      # escalier montant vers l'étage
            F(x, 7, x, 8, round(0.2 * (i + 1), 2))
        F(26, 7, 28, 8, 1.0)
        R(1, 10, 17, 20, ceil=TOP)                                 # salle des turbines (haute)
        b.put(ox + 4, oy + 9, DOOR)
        b.put(ox + 12, oy + 9, False)
        R(20, 10, 28, 15)                                          # étage : salle de contrôle
        F(20, 10, 28, 15, 1.0, 1.5)
        b.put(ox + 27, oy + 9, False)
        F(27, 9, 27, 9, 1.0)
        R(20, 17, 28, 20)                                          # étage : bureau / archives
        F(20, 17, 28, 20, 1.0, 1.4)
        b.put(ox + 24, oy + 16, False)
        F(24, 16, 24, 16, 1.0)
        b.put(ox + 21, oy + 9, LEVER_OFF)                          # sectionneur (salle de contrôle)
        levers[(ox + 21, oy + 9)] = group
        facing[(ox + 21, oy + 9)] = 'S'
        for gx, gy in ((3, 13), (7, 13), (11, 13), (15, 13), (3, 17), (7, 17), (11, 17)):
            gens.append(((ox + gx + 0.5, oy + gy + 0.5), group))
        indoor.append((ox, oy, ox + CW - 1, oy + CH - 1))
        lights.extend([((ox + 14.5, oy + 2.5), 'red'), ((ox + 24.5, oy + 12.5), 'green'),
                       ((ox + 24.5, oy + 18.5), 'candle'), ((ox + 21.5, oy + 14.5), 'candle'),
                       ((ox + 27.5, oy + 7.5), 'candle'), ((ox + 9.5, oy + 7.5), 'candle'),
                       ((ox + 2.5, oy + 7.5), 'red')])
        A = lambda x, y: (ox + x, oy + y)
        decor.extend([('barrel', A(1.6, 1.6)), ('barrel', A(9.4, 5.4)), ('barrel', A(27.4, 1.6)),
                      ('corpse_soldier', A(16.5, 3.5)), ('blood', A(16.2, 3.8)), ('bones', A(6.5, 3.5)),
                      ('wire', A(9.5, 7.5)), ('debris', A(26.5, 4.5)), ('barrel', A(1.6, 19.4)),
                      ('corpse_colonist', A(9.5, 19.4)), ('blood', A(9.2, 19.0)), ('hanging', A(5.5, 11.5)),
                      ('bones', A(16.4, 10.6)), ('debris', A(26.5, 19.4)), ('corpse_colonist', A(26.5, 13.5)),
                      ('blood', A(26.2, 13.2)), ('barrel', A(27.4, 20.4)), ('wire', A(13.5, 20.4)),
                      ('console', A(23.5, 10.6)), ('console', A(25.5, 10.6)), ('console', A(27.4, 12.5)),
                      ('pipes', A(1.6, 10.6)), ('pipes', A(17.4, 10.6)), ('pipes', A(17.4, 20.4)),
                      ('crate', A(21.0, 1.6)), ('crate', A(22.0, 1.6)), ('crate', A(21.5, 2.4)), ('crate', A(28.4, 5.4)),
                      ('crate', A(1.6, 5.4)), ('bed', A(4.0, 2.0)), ('console', A(20.6, 17.6)),
                      ('crate', A(27.4, 17.6)), ('crate', A(27.4, 18.6)), ('pipes', A(9.5, 10.6))])
        items.extend([('medkit', A(2.5, 2.5)), ('ammo_plasma', A(23.5, 2.5)), ('armor', A(27.5, 11.5)),
                      ('ammo_plasma', A(25.5, 19.5)), ('ammo_shotgun', A(1.5, 15.5))])
        guards.append((A(24.5, 13.5), 'elite'))

    central(12, 30, 'alpha')                       # CENTRALE ALPHA (ouest)
    central(86, 24, 'beta')                        # CENTRALE BETA (est)
    central(49, 72, 'gamma', gate='gamma_porte')   # CENTRALE GAMMA (sud) - fermée jusqu'au bout
    b.floor(58, 4, 70, 10, 0.0)                    # zone de départ aplanie
    burrows = [(40.5, 20.5), (78.5, 54.5), (24.5, 82.5), (104.5, 78.5)]
    for x, y in burrows:
        b.floor(int(x) - 1, int(y) - 1, int(x) + 1, int(y) + 1, 0.0)
    rng = __import__('random').Random(606)
    for _ in range(26):                            # carcasses, cages thoraciques, cactus : le désert vit
        x, y = rng.uniform(6, W - 7), rng.uniform(6, H - 7)
        if any(r[0] - 4 <= x <= r[2] + 4 and r[1] - 4 <= y <= r[3] + 4 for r in indoor):
            continue
        decor.append((rng.choice(('ribcage', 'cactus', 'deadtree', 'wreck', 'bones', 'corpse_soldier')), (x, y)))
    for _ in range(34):                            # arbres morts, seuls ou en bosquets
        x, y = rng.uniform(6, W - 7), rng.uniform(6, H - 7)
        if any(r[0] - 4 <= x <= r[2] + 4 and r[1] - 4 <= y <= r[3] + 4 for r in indoor) or abs(x - 64) + abs(y - 7) < 8:
            continue
        for k in range(rng.choice((1, 1, 2, 3))):
            decor.append(('deadtree', (x + rng.uniform(-1.5, 1.5), y + rng.uniform(-1.5, 1.5))))
    return b.done(
        name='LES DUNES DE SEL',
        spawn=(63.5, 6.5), angle=math.pi / 2,
        links={}, levers=levers, gates=doors_gate, fires={}, facing=facing,
        enemies=24,
        jeep={'pos': (66.5, 7.0), 'angle': math.pi / 2},
        elevators=elevators, generators=gens, indoor=indoor, metal_floor=metal,
        indoor_ambient=(0.22, 0.21, 0.23), indoor_fog=(10, 8, 8),
        objectives=[(f'ver{i}', 'burrow', p, None, ()) for i, p in enumerate(burrows)],
        missions=[
            {'id': 'alpha', 'kind': 'levers', 'groups': ['alpha'],
             'text': "Centrale ALPHA (ouest) : rallume les generateurs (salle de controle, a l'etage)",
             'short': "centrale ALPHA en marche", 'marker': 'ALPHA'},
            {'id': 'beta', 'kind': 'levers', 'groups': ['beta'],
             'text': "Centrale BETA (est) : rallume les generateurs (salle de controle, a l'etage)",
             'short': "centrale BETA en marche", 'marker': 'BETA'},
            {'id': 'terriers', 'kind': 'targets', 'targets': [f'ver{i}' for i in range(len(burrows))],
             'text': "Scelle les 4 terriers des vers (maintiens E)", 'short': "terriers scelles", 'marker': 'TERRIER'},
            {'id': 'acces', 'kind': 'reach', 'zone': (59, 66, 69, 71), 'needs': ['alpha', 'beta'], 'opens': 'gamma_porte',
             'text': "Rejoins la centrale GAMMA (sud) : le courant ouvre sa grille", 'short': "grille de GAMMA ouverte",
             'marker': 'GAMMA'},
            {'id': 'gamma', 'kind': 'levers', 'groups': ['gamma'], 'needs': ['acces', 'terriers'],
             'text': "Centrale GAMMA : relance le reacteur (salle de controle, a l'etage)",
             'short': "reacteur relance", 'marker': 'REACTEUR'},
        ],
        burrow_kinds=('caco', 'caco', 'soldier'), burrow_cap=26,
        lights=lights,
        items=items + [('medkit', (63.5, 9.5)), ('ammo_plasma', (61.5, 8.5)), ('medkit', (40.5, 60.5)),
                       ('ammo_plasma', (100.5, 60.5)), ('armor', (64.5, 50.5))],
        guards=guards + [((63.5, 82.5), 'cyber')],
        decor=decor,
        bloody=[],
        ambient=(0.86, 0.74, 0.6), fog=(196, 156, 110), floor=(205, 170, 120), ceiling=(70, 60, 52),
        riser=DUNE, particles='sand', flicker=False, sky=True, sky_kind='desert', floor_kind='sand',
        view_steps=30,
        gusts={'every': (13000, 21000), 'dur': 3600},
        distant_kinds=('hurlement',), distant_every=(16000, 30000),
    )


# =============================================================================
#  CHAPITRE 7 - NIVEAU 70 : LE LEVIATHAN (épave colossale dans l'espace)
# =============================================================================
def level_70():
    """L'épave flotte dans le vide : 4 modules isolés. Pour passer de l'un à l'autre, on sort par un sas
    et on marche sur la coque et les passerelles, sous les étoiles, sans aucun mur autour (vide spatial).
    L'infirmerie (pont inférieur) se rejoint par l'ascenseur à cabine du sas."""
    W, H = 70, 52
    b = LevelBuilder(W, H, wall=VOIDC)

    def module(x0, y0, x1, y1):
        """Bloc de module : coque extérieure (HULL) doublée d'une cloison intérieure (STATION)."""
        b.wall(x0, y0, x1, y1, HULL)
        b.wall(x0 + 1, y0 + 1, x1 - 1, y1 - 1, STATION)
    # ---------------- MODULE 1 : sas d'abordage + coursive vitrée (ouest)
    module(2, 15, 22, 27)
    b.room(4, 17, 9, 23, ceil=1.6)                       # sas d'abordage (départ)
    b.room(11, 19, 17, 21, ceil=1.4)                     # coursive vitrée
    b.put(10, 20, False)
    for x in (12, 14):
        b.put(x, 18, SPACE_WINDOW)
        b.put(x, 22, SPACE_WINDOW)
    b.put(16, 18, BREACH)                                # brèche n°1
    b.put(18, 20, DOOR)                                  # SAS DE DECOMPRESSION n°1
    b.room(19, 19, 21, 21, ceil=1.2)
    b.put(20, 18, AIRLOCK_SIGN)
    b.put(20, 22, AIRLOCK_SIGN)
    b.put(22, 20, DOOR)                                  # porte extérieure (vers le vide)
    cab_a = b.cabin(6, 24, door='N', dial='E')           # ascenseur vers le pont inférieur
    # ---------------- MODULE 2 : pont de navigation (nord)
    module(30, 1, 42, 9)
    b.room(32, 3, 40, 5, ceil=1.6)
    b.put(36, 6, DOOR)                                   # SAS n°2
    b.room(35, 7, 37, 8, ceil=1.2)
    b.put(34, 7, AIRLOCK_SIGN)
    b.put(38, 7, AIRLOCK_SIGN)
    b.put(36, 9, DOOR)
    for y in (3, 5):
        b.put(31, y, SPACE_WINDOW)
        b.put(41, y, SPACE_WINDOW)
    # ---------------- MODULE 3 : soute (est)
    module(54, 13, 67, 28)
    b.room(58, 15, 65, 26, ceil=1.6)
    b.put(57, 20, DOOR)                                  # SAS n°3
    b.room(55, 19, 56, 21, ceil=1.2)
    b.put(55, 18, AIRLOCK_SIGN)
    b.put(55, 22, AIRLOCK_SIGN)
    b.put(54, 20, DOOR)
    b.put(60, 14, BREACH2)                               # brèche n°2
    b.wall(60, 17, 61, 18, 3)                            # conteneurs
    b.wall(62, 22, 63, 24, 3)
    # ---------------- MODULE 4 : infirmerie + baie de la navette (sud-ouest, par l'ascenseur seulement)
    module(2, 33, 26, 49)
    b.room(4, 35, 20, 40, ceil=1.5)                      # infirmerie de bord
    b.room(9, 42, 15, 47, ceil=1.6)                      # baie de la navette (sortie)
    b.put(12, 41, GATE)
    b.put(15, 41, LEVER_OFF)                             # levier de la herse de la navette
    b.put(13, 34, BREACH3)                               # brèche n°3
    for y in (36, 38):
        b.put(3, y, SPACE_WINDOW)
    cab_b = b.cabin(17, 42, door='N', dial='E')           # même orientation que la cabine du haut
    # ---------------- DEHORS : coque et passerelles au-dessus du vide
    OUT = 4.0                                            # dehors : plafond hors de vue (le ciel)
    b.room(23, 19, 30, 21, ceil=OUT)                     # passerelle du sas
    b.room(31, 14, 41, 27, ceil=OUT)                     # grande plaque de coque
    b.room(35, 10, 37, 13, ceil=OUT)                     # passerelle nord -> pont de navigation
    b.room(42, 19, 53, 21, ceil=OUT)                     # passerelle est -> soute
    b.room(35, 28, 37, 32, ceil=OUT)                     # passerelle sud -> plate-forme d'antennes
    b.room(32, 33, 40, 38, ceil=OUT)
    for r in ((33, 16, 34, 17), (39, 16, 39, 17), (39, 23, 40, 24), (36, 36, 36, 36)):
        b.wall(*r, HULL)                                 # superstructures, tourelles mortes, mât d'antenne
    b.floor(32, 23, 35, 26, 1.0)                         # passerelle d'observation surélevée
    for i, x in enumerate((36, 37, 38)):
        b.floor(x, 25, x, 26, round(0.75 - 0.25 * i, 2))
    void = b.space_void(ceil=OUT)
    outside = [(23, 19, 30, 21), (31, 14, 41, 27), (35, 10, 37, 13), (42, 19, 53, 21), (35, 28, 37, 32), (32, 33, 40, 38)]
    vac = {'breche1': (11, 19, 17, 21), 'breche2': (58, 15, 65, 26), 'breche3': (4, 35, 20, 40)}
    for i, r in enumerate(outside):
        vac['coque%d' % i] = r
    metal = [(x, y) for x in range(32, 39) for y in range(23, 27)]
    return b.done(
        name='LE LEVIATHAN  -  EPAVE ORBITALE',
        spawn=(5.5, 20.5), angle=0.0,
        links={}, levers={(15, 41): 'navette'}, fires={}, gates={(12, 41): 'navette'},
        facing={(16, 18): 'S', (60, 14): 'S', (13, 34): 'S', (15, 41): 'N',
                (12, 18): 'S', (14, 18): 'S', (12, 22): 'N', (14, 22): 'N',
                (31, 3): 'E', (31, 5): 'E', (41, 3): 'W', (41, 5): 'W', (3, 36): 'E', (3, 38): 'E'},
        airlocks=[{'zone': (19, 19, 21, 21), 'inner': (18, 20), 'outer': (22, 20)},
                  {'zone': (35, 7, 37, 8), 'inner': (36, 6), 'outer': (36, 9)},
                  {'zone': (55, 19, 56, 21), 'inner': (57, 20), 'outer': (54, 20)}],
        enemies=16, void=void, metal_floor=metal,
        elevators=[{'a': cab_a, 'b': cab_b, 'down': True, 'label': 'ASCENSEUR DU PONT INFERIEUR'}],
        vacuum=vac,
        objectives=[('breche1', 'seal', (16.5, 19.4), "COLMATER LA BRECHE", ()),
                    ('breche2', 'seal', (60.5, 15.4), "COLMATER LA BRECHE", ()),
                    ('breche3', 'seal', (13.5, 35.4), "COLMATER LA BRECHE", ())],
        cells=[('nav', (36.5, 4.5))], cell_kind='core',
        missions=[
            {'id': 'breches', 'kind': 'targets', 'targets': ['breche1', 'breche2', 'breche3'],
             'text': "Colmate les 3 breches de l'epave (maintiens E)", 'short': "breches colmatees", 'marker': 'BRECHE'},
            {'id': 'noyau', 'kind': 'collect', 'items': ['nav'],
             'text': "Recupere le noyau de navigation (pont de navigation : passe par la coque)",
             'short': "noyau recupere", 'marker': 'NOYAU'},
            {'id': 'navette', 'kind': 'reach', 'zone': (9, 42, 15, 47), 'needs': ['breches', 'noyau'], 'opens': None,
             'text': "Rejoins la navette (ascenseur du sas, puis levier de la herse)", 'short': "navette atteinte",
             'marker': 'NAVETTE'},
        ],
        sky=True, sky_kind='space', sky_view='space',
        lights=[((4.5, 17.5), 'blue'), ((9.5, 23.5), 'red'), ((36.5, 3.5), 'green'), ((58.5, 15.5), 'red'), ((20.5, 20.5), 'red'), ((36.5, 7.5), 'red'), ((55.5, 20.5), 'red'),
                ((64.5, 25.5), 'red'), ((4.5, 35.5), 'red'), ((20.5, 40.5), 'blue'), ((12.5, 46.5), 'green'),
                ((23.5, 20.5), 'blue'), ((36.5, 10.5), 'blue'), ((53.5, 20.5), 'blue'), ((36.5, 32.5), 'red'),
                ((36.5, 35.5), 'red')],
        items=[('medkit', (8.5, 22.5)), ('ammo_plasma', (4.5, 22.5)), ('armor', (39.5, 6.5)),
               ('ammo_plasma', (59.5, 25.5)), ('medkit', (19.5, 39.5)), ('ammo_plasma', (47.5, 20.5)),
               ('medkit', (32.5, 3.5)), ('armor', (33.5, 24.5)), ('ammo_plasma', (34.5, 25.5)),
               ('grenade', (39.5, 37.5)), ('medkit', (64.5, 15.5))],
        guards=[((62.5, 17.5), 'cyber'), ((39.5, 4.5), 'elite'), ((17.5, 37.5), 'elite'), ((36.5, 34.5), 'soldier')],
        decor=[('o2', (4.6, 17.7)), ('o2', (24.5, 19.4)), ('o2', (31.6, 14.6)), ('o2', (40.4, 14.6)), ('o2', (32.6, 3.6)),
               ('o2', (58.6, 25.4)), ('o2', (4.6, 35.6)), ('o2', (32.6, 37.4)), ('o2', (52.4, 19.4)),
               ('console', (39.5, 3.6)), ('console', (37.5, 3.6)), ('console', (33.5, 5.4)), ('crate', (58.6, 16.5)),
               ('crate', (59.4, 15.8)), ('crate', (64.4, 20.0)), ('crate', (64.4, 21.0)), ('crate', (59.5, 22.5)),
               ('pipes', (9.4, 17.6)), ('pipes', (20.4, 35.6)), ('console', (7.5, 35.6)), ('crate', (4.6, 22.6)),
               ('debris', (37.5, 19.5)), ('debris', (33.5, 21.5)), ('debris', (48.5, 20.5)), ('debris', (38.5, 36.5)),
               ('wire', (18.5, 20.0)), ('wire', (60.5, 20.5)), ('wire', (10.0, 37.5)),
               ('corpse_soldier', (6.5, 18.5)), ('blood', (6.8, 18.2)), ('bones', (62.5, 25.5)),
               ('corpse_colonist', (34.5, 4.5)), ('blood', (34.8, 4.8)), ('hanging', (15.5, 38.5)),
               ('corpse_soldier', (36.0, 11.5)), ('bones', (34.5, 35.5)), ('bed', (6.5, 38.5)), ('bed', (10.5, 38.5)),
               ('bed', (14.5, 36.5)), ('corpse_colonist', (10.6, 38.2)), ('blood', (10.2, 38.0))],
        bloody=[],
        ambient=(0.4, 0.44, 0.56), fog=(4, 4, 12), floor=(80, 84, 92), ceiling=(30, 32, 40),
        riser=HULL, particles='dust', flicker=True,
        distant_kinds=('coque', 'hurlement', 'murmure'), distant_every=(12000, 24000),
    )


# =============================================================================
#  CHAPITRE 8 - NIVEAUX 80 / 81 : L'ASILE KRONOS (deux étages, noir total)
# =============================================================================
def level_80():
    b = LevelBuilder(40, 30, wall=TILE)
    b.room(2, 12, 8, 17, ceil=1.4)                       # hall d'admission (départ)
    b.room(9, 14, 30, 15, ceil=1.2)                      # long couloir
    for i, x in enumerate((11, 16, 21, 26)):             # cellules capitonnées
        b.wall(x - 1, 7, x + 3, 12, PADDED)
        b.room(x, 8, x + 2, 11, ceil=1.2)
        b.put(x + 1, 13, False if i % 2 == 0 else DOOR)
        b.wall(x - 1, 17, x + 3, 22, PADDED)
        b.room(x, 18, x + 2, 21, ceil=1.2)
        b.put(x + 1, 16, DOOR if i % 2 == 0 else False)
    b.room(31, 10, 37, 20, ceil=2.2)                     # salle de soins (haute, avec galerie)
    b.put(31, 15, False)
    b.floor(35, 10, 37, 12, 0.8)                         # galerie des gardiens (on domine la salle)
    for i, y in enumerate((13, 14, 15)):
        b.floor(37, y, 37, y, round(0.6 - 0.2 * i, 2))
    b.put(34, 21, GATE)                                  # grille de l'escalier
    b.put(30, 19, LEVER_OFF)
    b.stairwell((34, 28), 'N', 'E', role='lower', to=81)  # escalier vers l'étage
    b.put(34, 22, False)
    return b.done(
        name="L'ASILE KRONOS  -  REZ-DE-CHAUSSEE",
        spawn=(3.5, 14.5), angle=0.0,
        links={}, fires={}, levers={(30, 19): 'escalier80'}, gates={(34, 21): 'escalier80'},
        facing={(30, 19): 'E'}, enemies=14, dark=True,
        lights=[((2.5, 12.5), 'red'), ((37.5, 10.5), 'red'), ((19.5, 14.5), 'red')],
        items=[('medkit', (2.5, 17.5)), ('ammo_plasma', (12.5, 9.5)), ('ammo_shotgun', (22.5, 20.5)),
               ('armor', (36.5, 19.5)), ('medkit', (27.5, 10.5)), ('ammo_plasma', (35.5, 10.5)),
               ('grenade', (36.5, 10.5))],
        guards=[((34.5, 15.5), 'elite'), ((36.0, 11.0), 'soldier')],
        metal_floor=[(x, y) for x in (35, 36, 37) for y in (10, 11, 12)] + [(37, 13), (37, 14), (37, 15)],
        missions=[
            {'id': 'escalier80', 'kind': 'levers', 'groups': ['escalier80'],
             'text': "Trouve le levier qui deverrouille la grille de l'escalier", 'short': "grille ouverte",
             'marker': 'LEVIER'},
            {'id': 'etage', 'kind': 'reach', 'zone': (33, 21, 35, 24), 'needs': ['escalier80'],
             'text': "Monte a l'etage des damnes (escalier derriere la salle de soins)", 'short': "escalier atteint",
             'marker': 'ESCALIER'},
        ],
        decor=[('bed', (12.0, 9.0)), ('bed', (17.0, 20.5)), ('bed', (22.0, 9.0)), ('bed', (27.0, 20.5)),
               ('bed', (33.5, 11.5)), ('bed', (36.0, 13.5)), ('hanging', (13.5, 10.5)), ('hanging', (23.5, 19.5)),
               ('corpse_colonist', (17.5, 9.5)), ('blood', (17.2, 9.8)), ('corpse_colonist', (27.5, 19.5)),
               ('blood', (14.5, 14.8)), ('blood', (24.5, 15.2)), ('bones', (5.5, 16.5)), ('candle', (3.0, 12.5)),
               ('candle', (8.0, 17.4)), ('corpse_soldier', (32.5, 18.5)), ('blood', (32.8, 18.2)), ('bones', (29.5, 14.6)),
               ('console', (31.6, 10.6)), ('pipes', (37.4, 19.4)), ('crate', (2.6, 12.6)), ('crate', (3.4, 12.6)),
               ('console', (8.4, 12.6)), ('pipes', (29.5, 15.4)), ('crate', (31.6, 20.4)), ('wire', (19.5, 15.0))],
        bloody=[(10, 13), (20, 16), (31, 9), (38, 16)],
        ambient=(0.18, 0.16, 0.15), fog=(0, 0, 0), floor=(120, 116, 104), ceiling=(30, 28, 26),
        riser=TILE, particles='dust', flicker=True, floor_kind='tile',
        distant_kinds=('murmure', 'hurlement', 'festin'), distant_every=(8000, 16000),
    )


def level_81():
    b = LevelBuilder(44, 34, wall=TILE)
    b.stairwell((33, 20), 'N', 'E', role='upper', to=80)   # arrivée depuis le rez-de-chaussée
    b.put(33, 21, False)
    b.room(28, 22, 38, 27, ceil=1.4)                     # palier de l'étage
    b.room(10, 24, 27, 25, ceil=1.2)                     # couloir ouest
    b.room(3, 18, 9, 30, ceil=1.4)                       # dortoir des patients
    b.room(29, 28, 30, 31)
    b.room(18, 29, 36, 32, ceil=1.6)                     # salle d'hydrothérapie
    b.pit(22, 30, 25, 31)
    b.room(12, 6, 13, 23, ceil=2.4)                      # escalier de service (monte d'un demi-étage)
    for i, y in enumerate((11, 10, 9, 8, 7)):
        b.floor(12, y, 13, y, round(0.2 * (i + 1), 2))
    b.floor(12, 6, 13, 6, 1.0)
    b.room(4, 2, 24, 5, ceil=3.0)                        # chapelle profanée (en hauteur, voûte haute)
    b.floor(4, 2, 24, 5, 1.0)
    b.wall(13, 3, 15, 3, PADDED)                         # autel (coeur de chair posé dessus)
    b.room(26, 2, 40, 12, ceil=2.6)                      # bureau du directeur (même hauteur que la chapelle)
    b.floor(26, 2, 40, 12, 1.0)
    b.put(25, 4, False)
    b.floor(25, 4, 25, 4, 1.0)
    b.room(38, 13, 39, 21, ceil=2.4)                     # couloir du directeur : escalier palier -> bureau
    for i, y in enumerate((20, 19, 18, 17, 16)):
        b.floor(38, y, 39, y, round(0.2 * (i + 1), 2))
    b.floor(38, 13, 39, 15, 1.0)
    return b.done(
        name="L'ASILE KRONOS  -  ETAGE DES DAMNES",
        spawn=(33.5, 22.5), angle=math.pi / 2,
        links={}, levers={}, gates={}, fires={}, enemies=16, dark=True,
        cells=[('f1', (5.5, 29.5)), ('f2', (35.5, 31.5)), ('f3', (39.5, 3.5))], cell_kind='fragment',
        objectives=[('autel', 'core', (14.0, 4.6), "POSER UNE CHARGE SUR L'AUTEL", ('fragments',))],
        missions=[
            {'id': 'fragments', 'kind': 'collect', 'items': ['f1', 'f2', 'f3'],
             'text': "Retrouve les 3 fragments du sceau", 'short': "fragments reunis", 'marker': 'FRAGMENT'},
            {'id': 'autel', 'kind': 'targets', 'targets': ['autel'], 'needs': ['fragments'],
             'text': "Detruis l'autel de la chapelle (maintiens E)", 'short': "autel detruit", 'marker': 'AUTEL'},
        ],
        lights=[((28.5, 22.5), 'red'), ((14.0, 2.5), 'red'), ((3.5, 18.5), 'red'), ((36.5, 29.5), 'blue')],
        items=[('medkit', (3.5, 20.5)), ('ammo_plasma', (27.5, 24.5)), ('armor', (26.5, 11.5)),
               ('ammo_plasma', (19.5, 31.5)), ('medkit', (23.5, 2.5)), ('ammo_shotgun', (8.5, 3.5))],
        guards=[((14.5, 4.0), 'cyber'), ((33.5, 6.5), 'elite'), ((6.5, 24.5), 'elite')],
        decor=[('bed', (4.0, 20.0)), ('bed', (8.0, 20.0)), ('bed', (4.0, 24.0)), ('bed', (8.0, 24.0)),
               ('bed', (4.0, 28.0)), ('hanging', (6.5, 22.5)), ('hanging', (6.5, 26.5)), ('candle', (5.5, 2.6)),
               ('candle', (22.5, 2.6)), ('candle', (10.5, 4.6)), ('candle', (17.5, 4.6)), ('corpse_colonist', (9.5, 4.0)),
               ('corpse_colonist', (19.5, 4.0)), ('blood', (14.0, 4.2)), ('blood', (11.5, 4.5)), ('cocoon', (24.5, 3.6)),
               ('cocoon', (4.5, 3.6)), ('bones', (30.5, 10.5)), ('corpse_soldier', (35.5, 9.5)), ('blood', (35.2, 9.8)),
               ('bones', (20.5, 30.5)), ('corpse_colonist', (34.5, 30.5)), ('candle', (12.2, 8.5)),
               ('blood', (13.0, 9.6)),
               ('corpse_colonist', (27.5, 3.5)), ('blood', (27.8, 3.2)), ('bones', (36.5, 11.4)),
               ('console', (30.5, 2.6)), ('console', (32.5, 2.6)), ('crate', (26.6, 11.4)), ('crate', (27.4, 11.4)),
               ('pipes', (18.4, 29.6)), ('pipes', (35.6, 29.6)), ('candle', (6.5, 2.6)), ('candle', (20.5, 2.6)),
               ('crate', (28.6, 22.6)), ('console', (37.4, 22.6))],
        bloody=[(12, 1), (25, 6), (2, 25), (37, 33)],
        ambient=(0.16, 0.13, 0.13), fog=(0, 0, 0), floor=(120, 116, 104), ceiling=(30, 28, 26),
        riser=TILE, particles='ash', flicker=True, floor_kind='tile', liquid_kind='blood',
        distant_kinds=('murmure', 'hurlement', 'festin'), distant_every=(7000, 14000),
    )


# =============================================================================
#  CHAPITRE 9 - NIVEAU 90 : LA RUCHE
# =============================================================================
def level_90():
    b = LevelBuilder(48, 40, wall=FLESH)
    b.room(2, 17, 8, 22, ceil=1.6)                       # entrée : la chair a avalé un hangar
    b.room(9, 19, 16, 20)
    b.room(17, 10, 31, 29, ceil=2.6)                     # grande alvéole centrale
    for x, y in ((20, 13), (28, 13), (20, 26), (28, 26), (24, 19)):
        b.put(x, y, ALIEN_GLOW)
    b.pit(22, 16, 26, 17)
    b.pit(22, 22, 26, 23)
    b.room(23, 4, 25, 9)
    b.room(18, 1, 32, 3, ceil=1.6)                       # couvain nord
    b.room(23, 30, 25, 34)
    b.room(16, 35, 34, 38, ceil=1.6)                     # couvain sud
    b.room(32, 19, 36, 20)
    b.room(37, 12, 45, 27, ceil=2.0)                     # chambre de la reine (vide... pour l'instant)
    b.pit(40, 18, 42, 21)
    b.room(3, 5, 12, 12, ceil=1.6)                       # nids ouest
    b.room(7, 13, 8, 16)
    b.room(3, 27, 12, 35, ceil=1.6)
    b.room(7, 23, 8, 26)
    b.floor(17, 10, 18, 12, 0.6)                         # terrasses de chair dans l'alvéole centrale
    b.floor(19, 10, 19, 12, 0.3)
    b.floor(30, 27, 31, 29, 0.6)
    b.floor(29, 27, 29, 29, 0.3)
    b.floor(37, 12, 45, 13, 0.9)                         # surplomb de la reine (on y monte par le côté)
    b.floor(37, 14, 37, 14, 0.6)
    b.floor(37, 15, 37, 15, 0.3)
    b.weather(FLESH, FLESH_EYES, 0.12, seed=90)
    nests = [(6.5, 8.5), (25.5, 2.0), (41.0, 14.5), (43.0, 25.0), (25.5, 37.0), (6.5, 31.5)]
    return b.done(
        name='LA RUCHE',
        spawn=(3.5, 19.5), angle=0.0,
        links={}, levers={}, gates={}, fires={}, enemies=14, dark=True, liquid_kind='blood', floor_kind='flesh',
        objectives=[(f'nid{i}', 'burrow', p, None, ()) for i, p in enumerate(nests)],
        missions=[
            {'id': 'nids', 'kind': 'targets', 'targets': [f'nid{i}' for i in range(6)],
             'text': "Scelle les 6 nids de la ruche (maintiens E)", 'short': "nids scelles", 'marker': 'NID'},
            {'id': 'purge', 'kind': 'kill_all', 'needs': ['nids'],
             'text': "Extermine tout ce qui reste dans la ruche", 'short': "ruche purgee", 'marker': 'CREATURE'},
        ],
        burrow_kinds=('caco', 'mv', 'caco'), burrow_cap=24,
        lights=[((24.5, 19.5), 'green'), ((2.5, 17.5), 'red'), ((25.0, 1.5), 'green'), ((25.0, 37.5), 'green'),
                ((41.0, 19.5), 'red')],
        items=[('medkit', (2.5, 22.5)), ('ammo_plasma', (8.5, 17.5)), ('armor', (18.5, 28.5)),
               ('ammo_plasma', (30.5, 11.5)), ('medkit', (32.5, 2.5)), ('ammo_plasma', (16.5, 37.5)),
               ('medkit', (44.5, 12.5)), ('ammo_plasma', (11.5, 34.5)), ('grenade', (30.5, 28.5))],
        guards=[((41.0, 22.5), 'cyber'), ((24.5, 11.5), 'elite'), ((24.5, 27.5), 'elite')],
        decor=[('egg', (18.5, 11.5)), ('egg', (30.0, 11.0)), ('egg', (18.0, 28.0)), ('egg', (30.5, 28.5)),
               ('egg', (19.5, 2.0)), ('egg', (31.0, 2.5)), ('egg', (17.5, 36.5)), ('egg', (33.0, 37.0)),
               ('egg', (38.5, 13.0)), ('egg', (44.5, 20.0)), ('egg', (4.0, 6.0)), ('egg', (11.0, 11.0)),
               ('egg', (4.0, 34.0)), ('egg', (11.0, 28.0)),
               ('cocoon', (21.5, 11.0)), ('cocoon', (27.5, 28.5)), ('cocoon', (39.0, 26.0)), ('cocoon', (44.0, 13.0)),
               ('hanging', (19.5, 24.5)), ('hanging', (29.5, 15.5)), ('bones', (5.5, 20.5)), ('bones', (13.5, 19.5)),
               ('corpse_soldier', (10.5, 19.7)), ('blood', (10.8, 19.4)), ('corpse_colonist', (35.5, 19.6)),
               ('blood', (21.0, 20.0)), ('blood', (28.0, 18.0)), ('egg', (39.5, 25.5)), ('egg', (43.5, 14.5)),
               ('egg', (22.5, 36.5)), ('egg', (28.5, 37.5)), ('egg', (20.5, 2.5)), ('egg', (29.5, 1.5)),
               ('cocoon', (5.0, 8.0)), ('cocoon', (10.0, 30.0)), ('hanging', (24.5, 32.0)), ('hanging', (24.5, 7.0)),
               ('bones', (33.5, 19.6)), ('bones', (8.0, 14.5)), ('corpse_soldier', (19.5, 37.5)), ('blood', (19.8, 37.2)),
               ('crate', (3.4, 17.6)), ('crate', (3.4, 18.4)), ('wire', (5.5, 21.0))],
        bloody=[],
        ambient=(0.18, 0.12, 0.1), fog=(4, 0, 0), floor=(60, 22, 20), ceiling=(24, 6, 8),
        riser=FLESH, particles='spores', flicker=True,
        distant_kinds=('festin', 'hurlement', 'murmure'), distant_every=(6000, 12000),
    )


# =============================================================================
#  CHAPITRE 10 - NIVEAU 100 : L'ANTRE DU DEVOREUR (boss final)
# =============================================================================
def level_100():
    b = LevelBuilder(44, 44, wall=BONEWALL)
    b.room(19, 37, 24, 41, ceil=1.6)                     # tunnel d'arrivée
    b.room(21, 33, 22, 36)
    b.room(5, 5, 38, 32, ceil=3.0)                       # L'ARENE
    for x, y in ((11, 11), (32, 11), (11, 26), (32, 26), (21, 8), (21, 29)):
        b.wall(x, y, x + 1, y + 1, FLESH_EYES)           # piliers vivants
    b.pit(15, 15, 17, 17)
    b.pit(26, 15, 28, 17)
    b.pit(15, 20, 17, 22)
    b.pit(26, 20, 28, 22)
    b.floor(5, 12, 7, 25, 0.9)                           # balcons d'os (abri contre le piétinement)
    b.floor(8, 18, 8, 19, 0.6)
    b.floor(9, 18, 9, 19, 0.3)
    b.floor(36, 12, 38, 25, 0.9)
    b.floor(35, 18, 35, 19, 0.6)
    b.floor(34, 18, 34, 19, 0.3)
    b.floor(19, 17, 24, 20, 0.3)                         # trône d'os au centre
    b.floor(20, 18, 23, 19, 0.6)
    return b.done(
        name="L'ANTRE DU DEVOREUR",
        spawn=(21.5, 39.5), angle=-math.pi / 2,
        links={}, levers={}, gates={}, fires={}, enemies=0, boss=True, liquid_kind='blood', floor_kind='flesh',
        missions=[{'id': 'devoreur', 'kind': 'kill_all', 'text': "Tue le Devoreur", 'short': "le Devoreur est mort",
                   'marker': 'DEVOREUR'}],
        lights=[((21.5, 18.5), 'red'), ((5.5, 5.5), 'red'), ((38.5, 5.5), 'red'), ((5.5, 32.5), 'red'),
                ((38.5, 32.5), 'red'), ((21.5, 40.5), 'green')],
        items=[('medkit', (20.5, 40.5)), ('ammo_plasma', (23.5, 40.5)), ('armor', (21.5, 38.5)),
               ('medkit', (8.5, 18.5)), ('medkit', (35.5, 18.5)), ('ammo_plasma', (8.5, 8.5)),
               ('ammo_plasma', (35.5, 8.5)), ('ammo_plasma', (8.5, 29.5)), ('ammo_plasma', (35.5, 29.5)),
               ('armor', (21.5, 6.5)), ('grenade', (14.5, 30.5)), ('grenade', (29.5, 30.5)),
               ('ammo_shotgun', (29.5, 6.5)), ('ammo_shotgun', (14.5, 6.5))],
        guards=[((21.5, 13.5), 'devoreur')],
        decor=[('bones', (9.5, 14.5)), ('bones', (34.5, 14.5)), ('bones', (9.5, 23.5)), ('bones', (34.5, 23.5)),
               ('cocoon', (6.0, 15.0)), ('cocoon', (37.5, 15.0)), ('cocoon', (6.0, 22.0)), ('cocoon', (37.5, 22.0)),
               ('hanging', (13.5, 6.5)), ('hanging', (29.5, 6.5)), ('hanging', (13.5, 31.0)), ('hanging', (29.5, 31.0)),
               ('ribcage', (21.5, 6.0)), ('corpse_soldier', (18.5, 30.5)), ('blood', (18.8, 30.2)),
               ('corpse_colonist', (25.5, 9.5)), ('blood', (25.2, 9.8)), ('candle', (19.0, 36.0)), ('candle', (24.0, 36.0)),
               ('ribcage', (9.0, 9.0)), ('ribcage', (34.0, 29.0)), ('cocoon', (13.5, 28.5)), ('cocoon', (30.5, 9.0)),
               ('bones', (19.5, 22.5)), ('bones', (24.0, 15.0)), ('corpse_soldier', (6.5, 13.0)), ('corpse_soldier', (37.4, 24.5)),
               ('blood', (6.8, 13.3)), ('blood', (37.0, 24.2)), ('hanging', (8.5, 28.0)), ('hanging', (35.5, 8.5)),
               ('candle', (6.0, 12.4)), ('candle', (37.6, 12.4)), ('candle', (6.0, 25.6)), ('candle', (37.6, 25.6))],
        bloody=[],
        ambient=(0.34, 0.14, 0.14), fog=(20, 0, 2), floor=(70, 24, 22), ceiling=(30, 6, 8),
        riser=BONEWALL, particles='embers', flicker=True,
        distant_kinds=('hurlement', 'murmure'), distant_every=(9000, 16000),
    )


# =============================================================================
#  NIVEAU BONUS 300 : L'ARENE DES CHAMPIONS (les 20 trésors) - colisée de la Reine
# =============================================================================
BONUS_LEVEL = 300
BONUS_CENTER = (25.5, 25.5)
BONUS_R = 11.0                      # rayon de la piste de sable
BONUS_ROWS = 6                      # rangées de gradins
BONUS_ROW_W = 1.35                  # profondeur d'une rangée (cases)
BONUS_PODIUM = 1.0                  # hauteur du mur du podium (= hauteur de la herse)
BONUS_STEP = 0.45                   # hauteur de chaque rangée de gradins
BONUS_SKY = 7.5                     # ciel ouvert : les murs extérieurs montent jusque-là
BONUS_LOGE_Z = 1.75                 # plancher de la loge royale
BONUS_QUEEN = (25.5, 7.6)
BONUS_GATES = [(24, 13), (25, 13), (26, 13)]
BONUS_TRENCH = [(x, y) for x in (24, 25, 26) for y in (11, 12)]


def bonus_row(cell):
    """Rangée de gradins d'une case (0 = podium), ou None (piste, mur)."""
    r = math.hypot(cell[0] + 0.5 - BONUS_CENTER[0], cell[1] + 0.5 - BONUS_CENTER[1])
    if r <= BONUS_R:
        return None
    k = int((r - BONUS_R) / BONUS_ROW_W)
    return k if k < BONUS_ROWS else None


def level_300():
    """Colisée à ciel ouvert, de nuit : piste de sable circulaire, mur de podium, 6 rangées de gradins
    bondées de monstres, murs extérieurs immenses. Au nord, la loge royale de la Reine (canopée, gardes)
    et, sous elle, la herse d'où sortent ses champions. Au sud, la porte des gladiateurs."""
    b = LevelBuilder(52, 52, wall=SANDSTONE)
    cx, cy = BONUS_CENTER
    for y in range(1, 51):
        for x in range(1, 51):
            r = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            if r <= BONUS_R:
                b.room(x, y, x, y, ceil=BONUS_SKY)
            elif bonus_row((x, y)) is not None:
                b.room(x, y, x, y, ceil=BONUS_SKY, floor=round(BONUS_PODIUM + BONUS_STEP * bonus_row((x, y)), 2))
    # --- loge royale (nord) : plancher surélevé sous une canopée, encadrée de deux tours
    b.wall(20, 4, 30, 5, BONEWALL)
    b.wall(20, 4, 20, 12, BONEWALL)
    b.wall(30, 4, 30, 12, BONEWALL)
    for y in range(6, 13):
        for x in range(21, 30):
            b.room(x, y, x, y, ceil=BONUS_LOGE_Z + 1.65, floor=BONUS_LOGE_Z)
    b.floor(24, 6, 26, 8, BONUS_LOGE_Z + 0.2)                      # estrade du trône
    # --- fosse des champions sous la loge, fermée par la herse (portail qui se lève)
    for (x, y) in BONUS_TRENCH:
        b.room(x, y, x, y, ceil=BONUS_SKY)
        b.fh.pop((x, y), None)
    for x in range(23, 28):                                          # parvis de sable devant la herse
        b.room(x, 14, x, 14, ceil=BONUS_SKY)
        b.fh.pop((x, 14), None)
    for (x, y) in BONUS_GATES:
        b.put(x, y, GATE)
        b.fh.pop((x, y), None)
        b.ch[(x, y)] = BONUS_SKY
    b.put(23, 13, BONEWALL)                                         # deux piliers : la porte des champions
    b.put(27, 13, BONEWALL)
    # --- porte des gladiateurs (sud) : tunnel couvert dans une tour
    b.wall(23, 36, 27, 47, SANDSTONE)
    b.room(24, 36, 26, 45, ceil=1.4)
    for y in range(36, 46):
        for x in (24, 25, 26):
            b.fh.pop((x, y), None)
    # --- 4 obélisques sur la piste (abris)
    for ox, oy in ((19, 19), (31, 19), (19, 31), (31, 31)):
        b.put(ox, oy, BONEWALL)
    # --- le public : des grappes de monstres sur une rangée sur deux (hors loge et tour sud)
    crowd = []
    for row in range(1, BONUS_ROWS):
        r = BONUS_R + (row + 0.5) * BONUS_ROW_W
        n = int(math.tau * r / 2.1)
        for i in range(n):
            a = i * math.tau / n + row * 0.37
            x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
            cell = (int(x), int(y))
            if b.t[cell[1]][cell[0]] or bonus_row(cell) != row:
                continue
            if 19 <= x <= 31 and y <= 14:                             # loge royale
                continue
            if 22 <= x <= 28.5 and y >= 35:                           # tour des gladiateurs
                continue
            crowd.append((round(x, 2), round(y, 2), row))
    lights = [((cx + math.cos(a) * 10.2, cy + math.sin(a) * 10.2), 'fire')
              for a in [k * math.tau / 8 + math.pi / 8 for k in range(8)]]
    lights += [(BONUS_QUEEN, 'green'), ((22.5, 9.5), 'fire'), ((28.5, 9.5), 'fire'), ((25.5, 12.0), 'red'),
               ((23.0, 15.0), 'fire'), ((28.0, 15.0), 'fire'),
               ((25.5, 44.0), 'candle'), ((25.5, 38.5), 'orange')]
    decor = [('brazier', p) for p, k in lights if k == 'fire']
    decor += [('blood', (27.0, 22.0)), ('blood', (22.0, 28.0)), ('blood', (29.5, 30.5)), ('blood', (20.5, 21.0)),
              ('ribcage', (16.0, 21.0)), ('ribcage', (35.0, 30.0)), ('ribcage', (31.0, 16.8)),
              ('bones', (21.5, 23.0)), ('bones', (29.0, 28.5)), ('bones', (24.0, 31.5)), ('bones', (33.0, 22.0)),
              ('bones', (18.5, 29.0)), ('candle', (24.2, 44.5)), ('candle', (26.8, 44.5))]
    # décors de l'arène (bonus.py) : squelettes au sol, pieux à crânes, bannières de la Ruche
    import random as _r
    rng = _r.Random(300)
    props = []
    while len([p for p in props if p[0] == 'skeleton']) < 22:
        a, d = rng.uniform(0, math.tau), rng.uniform(3.0, 9.6)
        x, y = cx + math.cos(a) * d, cy + math.sin(a) * d
        if b.t[int(y)][int(x)] or any(math.hypot(x - q[1][0], y - q[1][1]) < 1.4 for q in props):
            continue
        props.append(('skeleton', (round(x, 2), round(y, 2)), rng.randint(0, 7)))
    for k in range(12):
        a = k * math.tau / 12
        if abs(math.sin(a) + 1) < 0.3 or abs(math.sin(a) - 1) < 0.3:     # ni devant la loge, ni devant le tunnel
            continue
        props.append(('banner', (round(cx + math.cos(a) * 10.75, 2), round(cy + math.sin(a) * 10.75, 2)), k))
        a2 = a + math.tau / 24
        props.append(('pike', (round(cx + math.cos(a2) * 10.1, 2), round(cy + math.sin(a2) * 10.1, 2)), k))
    props += [('pike', (23.3, 14.9), 20), ('pike', (27.7, 14.9), 21), ('pike', (24.0, 35.4), 22),
              ('pike', (27.0, 35.4), 23)]
    items = [('medkit', (24.5, 43.5)), ('armor', (26.5, 43.5)), ('ammo_shotgun', (25.5, 42.0))]
    return b.done(
        name="L'ARENE DES CHAMPIONS",
        spawn=(25.5, 26.5), angle=-math.pi / 2,
        links={}, levers={}, gates={p: 'herse' for p in BONUS_GATES}, fires={}, locked_doors=[],
        enemies=0, bonus_arena=True, gate_tex='herse', gate_speed=0.00021,
        missions=[{'id': 'reine', 'kind': 'switch', 'text': "Survis aux champions et tue la Reine",
                   'short': "la Reine est morte", 'pos': BONUS_QUEEN, 'marker': 'LA REINE'}],
        lights=lights, items=items, guards=[], decor=decor, bloody=[], crowd=crowd, bonus_props=props,
        dark_cells=[((x, y), 0.32 if y == 11 else 0.42) for (x, y) in BONUS_TRENCH]
        + [(p, 0.24) for p in BONUS_GATES] + [((x, 14), 0.5) for x in range(24, 27)],
        ambient=(0.78, 0.64, 0.6), fog=(40, 18, 24), floor=(132, 100, 72), ceiling=(60, 34, 36),
        riser=SANDSTONE, particles='embers', flicker=False, sky=True, sky_tint=(150, 70, 110),
        distant_kinds=('hurlement',), distant_every=(14000, 22000),
    )


# =============================================================================
#  DÉCORS DE CINÉMATIQUES (intros.py) : jamais jouables, seulement filmés
# =============================================================================
STAGE_COLONY, STAGE_SEABED, STAGE_KEPLER = 400, 401, 402


def stage_colony():
    """Dehors, la nuit : un désert de sable rouge sous les étoiles ; au bout, la colonie et sa porte."""
    b = LevelBuilder(56, 40, wall=SANDSTONE)
    b.room(1, 1, 54, 38, ceil=3.0)
    b.dunes(1, 1, 30, 38, amp=0.45, step=0.15, seed=21)
    for y in range(16, 24):                                      # piste damée jusqu'à la porte
        for x in range(1, 34):
            b.fh.pop((x, y), None)
    b.wall(34, 9, 48, 30, STATION)                               # le bâtiment de la colonie
    b.room(36, 17, 46, 21, ceil=1.3)                             # le sas d'entrée, éclairé
    b.put(34, 19, DOOR)
    b.room(35, 19, 35, 19, ceil=1.3)
    for y in range(40):                                          # bord du monde invisible : les étoiles
        for x in range(56):
            if x in (0, 55) or y in (0, 39):
                b.t[y][x] = VOID_WALL
    lights = [((33.0, 18.0), 'orange'), ((33.0, 20.8), 'orange'), ((40.5, 19.5), 'white'), ((20.0, 8.0), 'red'),
              ((14.0, 30.0), 'red')]
    decor = [('wreck', (18.0, 12.0)), ('cactus', (10.0, 27.0)), ('cactus', (24.0, 29.5)), ('deadtree', (27.0, 10.0)),
             ('crate', (31.5, 16.2)), ('crate', (31.8, 22.6)), ('barrel', (32.5, 23.2)), ('bones', (13.0, 21.5)),
             ('debris', (22.0, 17.0)), ('wreck', (8.0, 9.0))]
    return b.done(
        name="LUNE ROUGE  -  COLONIE AETHELRED", spawn=(4.5, 19.5), angle=0.0,
        links={}, levers={}, gates={}, fires={}, locked_doors=[], enemies=0, guards=[], items=[], bloody=[],
        lights=lights, decor=decor, stage=True,
        ambient=(0.66, 0.42, 0.38), fog=(34, 10, 12), floor=(160, 64, 44), ceiling=(20, 6, 8),
        riser=DUNE, particles='sand', flicker=False, sky=True, sky_kind='space', floor_kind='sand',
        view_steps=40,
    )


def stage_seabed():
    """Le fond de l'océan de Thalassa : sable bleu, épaves, et la base sous-marine avec son écoutille."""
    b = LevelBuilder(48, 32, wall=AQUA)
    b.room(1, 1, 46, 30, ceil=4.5)
    b.dunes(1, 1, 26, 30, amp=0.35, step=0.15, seed=33)
    for y in range(13, 19):
        for x in range(1, 30):
            b.fh.pop((x, y), None)
    b.wall(30, 6, 44, 26, AQUA)                                  # la base
    b.room(32, 14, 42, 17, ceil=1.2)
    b.put(30, 15, DOOR)
    b.room(31, 15, 31, 15, ceil=1.2)
    lights = [((29.0, 14.0), 'cyan'), ((29.0, 17.0), 'cyan'), ((36.5, 15.5), 'white'), ((12.0, 8.0), 'blue'),
              ((16.0, 25.0), 'blue'), ((29.0, 9.0), 'white'), ((29.0, 22.0), 'white'), ((20.0, 15.5), 'cyan')]
    decor = [('wreck', (14.0, 9.0)), ('pipes', (27.0, 11.0)), ('pipes', (27.5, 20.0)), ('bones', (10.0, 17.0)),
             ('deadtree', (20.0, 24.0)), ('deadtree', (8.0, 6.0)), ('wreck', (22.0, 26.0)), ('debris', (18.0, 14.0))]
    return b.done(
        name="THALASSA  -  FOND OCEANIQUE", spawn=(3.5, 15.5), angle=0.0,
        links={}, levers={}, gates={}, fires={}, locked_doors=[], enemies=0, guards=[], items=[], bloody=[],
        lights=lights, decor=decor, stage=True,
        ambient=(0.5, 0.7, 0.9), fog=(10, 40, 70), floor=(80, 110, 125), ceiling=(14, 40, 70),
        riser=AQUA, particles='drips', flicker=False, liquid_kind='water', view_steps=34,
    )


def stage_kepler():
    """L'espace : la station Kepler, immense, illuminée ; le vaisseau du soldat vient s'y amarrer."""
    b = LevelBuilder(60, 44, wall=VOIDC)
    b.wall(1, 1, 58, 42, VOIDC)
    b.wall(36, 8, 52, 36, STATION)                               # la station (énorme bloc)
    b.wall(36, 20, 36, 24, SPACE_WINDOW)                         # baies vitrées éclairées
    b.wall(44, 8, 46, 8, SPACE_WINDOW)
    void = b.space_void(depth=-3.0, ceil=3.4)
    lights = [((35.0, 22.0), 'white'), ((35.0, 12.0), 'red'), ((35.0, 32.0), 'red'), ((44.0, 7.0), 'cyan')]
    return b.done(
        name="STATION KEPLER  -  ORBITE HAUTE", spawn=(8.5, 22.0), angle=0.0,
        links={}, levers={}, gates={}, fires={}, locked_doors=[], enemies=0, guards=[], items=[], bloody=[],
        lights=lights, decor=[], stage=True, void=void,
        ambient=(0.55, 0.58, 0.7), fog=(2, 3, 8), floor=(30, 30, 40), ceiling=(5, 5, 10),
        riser=HULL, particles='dust', flicker=False, sky=True, sky_kind='space', sky_view='space',
    )


# =============================================================================
#  CARTES D'ARENE (mode multijoueur ARENE) : grandes, symétriques, sans monstres
# =============================================================================
def _arena_cfg(b, name, spawn, angle, lights, decor, **kw):
    cfg = dict(name=name, spawn=spawn, angle=angle, links={}, levers={}, gates={}, fires={}, locked_doors=[],
               enemies=0, lights=lights, items=kw.pop('items', []), guards=[], decor=decor, bloody=[],
               arena=True)
    cfg.update(kw)
    return b.done(**cfg)


def arena_colisee():
    """Colisée à ciel ouvert : plateforme centrale en gradins, 4 tours d'angle, piliers, galerie couverte."""
    b = LevelBuilder(56, 56, wall=SANDSTONE)
    H = 2.6
    b.room(6, 6, 49, 49, ceil=H)                                   # l'arène
    for x0, y0, x1, y1 in ((2, 2, 53, 3), (2, 52, 53, 53), (2, 2, 3, 53), (52, 2, 53, 53)):
        b.room(x0, y0, x1, y1, ceil=1.4)                           # galerie couverte tout autour
    for k in (13, 27, 41):                                          # arches entre la galerie et l'arène
        b.room(k, 4, k + 1, 5, ceil=1.4)
        b.room(k, 50, k + 1, 51, ceil=1.4)
        b.room(4, k, 5, k + 1, ceil=1.4)
        b.room(50, k, 51, k + 1, ceil=1.4)
    b.floor(21, 21, 34, 34, 0.15)                                   # gradins de la plateforme centrale
    b.floor(23, 23, 32, 32, 0.3)
    b.floor(25, 25, 30, 30, 0.45)
    b.floor(26, 26, 29, 29, 0.6)
    for cx, cy in ((16, 16), (38, 16), (16, 38), (38, 38), (26, 12), (26, 42), (12, 26), (42, 26)):
        b.wall(cx, cy, cx + 1, cy + 1, SANDSTONE)                  # piliers 2 x 2
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):            # tours d'angle + rampes
        tx = 7 if sx > 0 else 44
        ty = 7 if sy > 0 else 44
        b.floor(tx, ty, tx + 4, ty + 4, 0.9)
        for i, h in enumerate((0.75, 0.6, 0.45, 0.3, 0.15)):
            rx = tx + 5 + i if sx > 0 else tx - 1 - i
            b.floor(rx, ty + 1, rx, ty + 2, h)
    for x0, y0, x1, y1 in ((20, 9, 22, 9), (33, 9, 35, 9), (20, 46, 22, 46), (33, 46, 35, 46),
                           (9, 20, 9, 22), (9, 33, 9, 35), (46, 20, 46, 22), (46, 33, 46, 35)):
        b.wall(x0, y0, x1, y1, SANDSTONE)                          # murets de couverture
    lights = [((27.5, 27.5), 'fire'), ((8.5, 8.5), 'fire'), ((46.5, 8.5), 'fire'), ((8.5, 46.5), 'fire'),
              ((46.5, 46.5), 'fire'), ((27.5, 3.0), 'candle'), ((27.5, 52.5), 'candle'), ((3.0, 27.5), 'candle'),
              ((52.5, 27.5), 'candle'), ((19.5, 27.5), 'orange'), ((35.5, 27.5), 'orange')]
    decor = [('brazier', (27.5, 27.5)), ('brazier', (9.5, 9.5)), ('brazier', (45.5, 9.5)), ('brazier', (9.5, 45.5)),
             ('brazier', (45.5, 45.5)), ('crate', (24.5, 15.5)), ('crate', (30.5, 39.5)), ('crate', (15.5, 30.5)),
             ('crate', (39.5, 24.5)), ('bones', (20.5, 30.5)), ('bones', (34.5, 24.5)), ('barrel', (13.5, 40.5)),
             ('barrel', (41.5, 13.5))]
    items = [('medkit', (27.5, 27.5)), ('medkit', (3.0, 3.0)), ('medkit', (52.5, 52.5)), ('armor', (9.0, 9.0)),
             ('armor', (46.0, 46.0)), ('grenade', (3.0, 52.5)), ('grenade', (52.5, 3.0))]
    return _arena_cfg(b, 'ARENE  -  LE COLISEE', (27.5, 8.5), 0.5 * PI, lights, decor, items=items,
                      ambient=(0.78, 0.66, 0.54), fog=(96, 66, 44), floor=(140, 110, 80), ceiling=(70, 50, 40),
                      riser=SANDSTONE, particles='sand', flicker=False, sky=True)


def arena_citadelle():
    """Citadelle : cour centrale et donjon surélevé, deux longues galeries (tireurs d'élite), deux ailes."""
    b = LevelBuilder(64, 48, wall=1)
    b.room(18, 12, 45, 35, wall=4, ceil=2.2)                       # grande cour
    b.vault(18, 12, 45, 35, 1.6, 2.6)
    b.wall(27, 19, 36, 28, 4)                                      # donjon
    b.room(28, 20, 35, 27, ceil=1.5, floor=0.3)
    for x0, y0, x1, y1 in ((31, 19, 32, 19), (31, 28, 32, 28), (27, 23, 27, 24), (36, 23, 36, 24)):
        b.room(x0, y0, x1, y1, ceil=1.5, floor=0.15)               # 4 portes du donjon
    b.wall(30, 22, 30, 22, 4)
    b.wall(33, 25, 33, 25, 4)
    b.room(4, 3, 59, 6, ceil=1.3)                                  # galerie nord
    b.room(4, 41, 59, 44, ceil=1.3)                                # galerie sud
    for k in (21, 31, 41):
        b.room(k, 7, k + 1, 11, ceil=1.3)
        b.room(k, 36, k + 1, 40, ceil=1.3)
    b.room(3, 12, 13, 35, ceil=1.6)                                # aile ouest
    b.room(50, 12, 60, 35, ceil=1.6)                               # aile est
    for y in (16, 30):
        b.room(14, y, 17, y + 2, ceil=1.3)
        b.room(46, y, 49, y + 2, ceil=1.3)
    for x0 in (3, 57):                                             # escaliers d'angle vers les galeries
        b.room(x0, 7, x0 + 3, 11, ceil=1.3)
        b.room(x0, 36, x0 + 3, 40, ceil=1.3)
    for tx in (5, 55):                                             # postes de tir surélevés dans les ailes
        b.floor(tx - 1, 21, tx + 2, 26, 0.9)
        for i, h in enumerate((0.75, 0.6, 0.45, 0.3, 0.15)):
            b.floor(tx - 1, 27 + i, tx + 2, 27 + i, h)
    for x, y in ((8, 15), (9, 32), (54, 15), (53, 32), (22, 15), (41, 15), (22, 32), (41, 32)):
        b.wall(x, y, x, y, 3)                                      # colonnes
    lights = [((31.5, 23.5), 'red'), ((22.5, 16.5), 'candle'), ((41.5, 16.5), 'candle'), ((22.5, 31.5), 'candle'),
              ((41.5, 31.5), 'candle'), ((8.5, 23.5), 'blue'), ((55.5, 23.5), 'blue'), ((10.5, 4.5), 'green'),
              ((31.5, 4.5), 'candle'), ((53.5, 4.5), 'green'), ((10.5, 42.5), 'green'), ((31.5, 42.5), 'candle'),
              ((53.5, 42.5), 'green')]
    decor = [('crate', (6.5, 14.5)), ('crate', (7.3, 14.5)), ('crate', (11.5, 33.5)), ('crate', (56.5, 33.5)),
             ('crate', (52.5, 14.5)), ('barrel', (24.5, 13.5)), ('barrel', (39.5, 34.5)), ('console', (31.5, 21.5)),
             ('candle', (22.5, 16.5)), ('candle', (41.5, 31.5)), ('debris', (35.5, 14.5)), ('debris', (28.5, 33.5))]
    items = [('medkit', (31.5, 26.5)), ('medkit', (8.5, 4.5)), ('medkit', (55.5, 42.5)), ('armor', (5.5, 23.5)),
             ('armor', (56.5, 23.5)), ('grenade', (31.5, 13.5)), ('grenade', (31.5, 34.5))]
    return _arena_cfg(b, 'ARENE  -  LA CITADELLE', (31.5, 4.5), 0.5 * PI, lights, decor, items=items,
                      ambient=(0.6, 0.56, 0.6), fog=(20, 18, 26), floor=(70, 62, 60), ceiling=(24, 20, 26),
                      riser=3, particles='dust', flicker=False)


def arena_station():
    """Station orbitale : couloir en anneau, 4 rayons vers le moyeu central, 4 modules d'angle."""
    b = LevelBuilder(60, 60, wall=HULL)
    b.room(23, 23, 36, 36, wall=STATION, ceil=1.9)                 # moyeu
    b.floor(27, 27, 32, 32, 0.25)
    b.wall(29, 29, 30, 30, STATION)                                # colonne centrale
    for x0, y0, x1, y1 in ((10, 10, 49, 12), (10, 47, 49, 49), (10, 10, 12, 49), (47, 10, 49, 49)):
        b.room(x0, y0, x1, y1, ceil=1.2)                           # anneau
    for x0, y0, x1, y1 in ((29, 13, 30, 22), (29, 37, 30, 46), (13, 29, 22, 30), (37, 29, 46, 30)):
        b.room(x0, y0, x1, y1, ceil=1.1)                           # rayons
    for mx, my in ((3, 3), (51, 3), (3, 51), (51, 51)):            # modules d'angle
        b.room(mx, my, mx + 5, my + 5, wall=STATION, ceil=1.5)
        b.floor(mx + 1, my + 1, mx + 4, my + 4, 0.15)
    for x0, y0, x1, y1 in ((7, 9, 11, 10), (48, 9, 52, 10), (7, 49, 11, 50), (48, 49, 52, 50)):
        b.room(x0, y0, x1, y1, ceil=1.2)                           # sas vers les modules d'angle
    for x0, y0, x1, y1 in ((16, 16, 21, 21), (38, 16, 43, 21), (16, 38, 21, 43), (38, 38, 43, 43)):
        b.room(x0, y0, x1, y1, wall=STATION, ceil=1.4)             # salles de maintenance
    for x0, y0, x1, y1 in ((13, 18, 15, 18), (18, 13, 18, 15), (44, 18, 46, 18), (41, 13, 41, 15),
                           (13, 41, 15, 41), (18, 44, 18, 46), (44, 41, 46, 41), (41, 44, 41, 46)):
        b.room(x0, y0, x1, y1, ceil=1.2)                           # portes des salles de maintenance
    lights = [((29.5, 25.5), 'violet'), ((29.5, 34.5), 'violet'), ((25.5, 29.5), 'cyan'), ((34.5, 29.5), 'cyan'),
              ((11.5, 11.5), 'blue'), ((48.5, 11.5), 'blue'), ((11.5, 48.5), 'blue'), ((48.5, 48.5), 'blue'),
              ((6.0, 6.0), 'red'), ((54.0, 6.0), 'red'), ((6.0, 54.0), 'red'), ((54.0, 54.0), 'red'),
              ((29.5, 11.5), 'white'), ((29.5, 48.5), 'white'), ((11.5, 29.5), 'white'), ((48.5, 29.5), 'white')]
    decor = [('console', (24.5, 24.5)), ('console', (35.5, 35.5)), ('crate', (18.5, 18.5)), ('crate', (41.5, 41.5)),
             ('crate', (41.5, 18.5)), ('crate', (18.5, 41.5)), ('barrel', (5.5, 5.5)), ('barrel', (54.5, 54.5))]
    items = [('medkit', (25.0, 25.0)), ('medkit', (35.0, 35.0)), ('armor', (6.0, 54.0)), ('armor', (54.0, 6.0)),
             ('grenade', (19.0, 19.0)), ('grenade', (41.0, 41.0))]
    return _arena_cfg(b, 'ARENE  -  STATION ORBITALE', (29.5, 11.5), 0.5 * PI, lights, decor, items=items,
                      ambient=(0.55, 0.6, 0.72), fog=(8, 12, 26), floor=(52, 58, 70), ceiling=(18, 22, 32),
                      riser=HULL, particles='dust', flicker=True)


LEVELS = {1: level_1(), 2: level_2(), 3: level_3(), 4: level_4(), 5: level_5(), 6: level_6(), 7: level_7(),
          10: level_10(), 20: level_20(), 21: level_21(), 22: level_22(),
          30: level_30(), 31: level_31(), 32: level_32(),
          60: level_60(), 70: level_70(), 80: level_80(), 81: level_81(), 90: level_90(), 100: level_100(),
          BONUS_LEVEL: level_300(),
          STAGE_COLONY: stage_colony(), STAGE_SEABED: stage_seabed(), STAGE_KEPLER: stage_kepler(),
          200: arena_colisee(), 201: arena_citadelle(), 202: arena_station()}


def add_dock_hole(levels):
    """Station Kepler : derrière le point de départ, le trou découpé par le tunnel d'arrimage du vaisseau."""
    cfg = levels[30]
    x, y = int(cfg['spawn'][0]) - 2, int(cfg['spawn'][1])
    cfg['grid'][y][x] = 135
    cfg['lights'] = list(cfg.get('lights', [])) + [((x + 1.2, y + 0.5), 'cyan')]


add_dock_hole(LEVELS)


def add_grenade_crates(levels, ids):
    """Pose une caisse de grenades à côté du premier médikit de chaque niveau listé."""
    for lvl in ids:
        items = levels[lvl].setdefault('items', [])
        med = next((p for k, p in items if k == 'medkit'), None)
        if med:
            items.append(('grenade', med))


def link_stairwells(levels):
    """Relie les cages d'escalier deux à deux et rend leurs abords identiques dans les deux niveaux
    (mêmes murs, même sang), pour que le passage d'un niveau à l'autre soit invisible."""
    for lvl, cfg in levels.items():
        for sw in cfg['stairwells']:
            peer = next(p for p in levels[sw['to']]['stairwells'] if p['to'] == lvl)
            (x0, y0), (x1, y1) = sw['path'][0], peer['path'][0]
            sw['offset'] = (x1 - x0, y1 - y0)
            sw['dz'] = STAIR_STOREY if sw['role'] == 'upper' else -STAIR_STOREY
    for lvl, cfg in levels.items():
        for sw in cfg['stairwells']:
            if sw['role'] != 'upper':
                continue
            low = levels[sw['to']]
            ox, oy = sw['offset']
            path = set(sw['path'])
            ring = {(x + i, y + j) for (x, y) in path for i in (-1, 0, 1) for j in (-1, 0, 1)} - path
            up_grid, low_grid = cfg['grid'], low['grid']
            up_bloody = set(cfg.get('bloody', []))
            for (x, y) in ring:
                lx, ly = x + ox, y + oy
                if not (0 <= y < len(up_grid) and 0 <= x < len(up_grid[0])):
                    continue
                if not (0 <= ly < len(low_grid) and 0 <= lx < len(low_grid[0])):
                    continue
                u, v = up_grid[y][x], low_grid[ly][lx]
                if not v or v not in PLAIN_WALLS:
                    continue            # le niveau du bas garde ses ouvertures et ses décors
                low_grid[ly][lx] = u if u in PLAIN_WALLS else 3
                if (x, y) in up_bloody:
                    low.setdefault('bloody', []).append((lx, ly))


link_stairwells(LEVELS)
add_grenade_crates(LEVELS, (1, 3, 4, 5, 6, 10, 20, 21, 22, 30, 31, 32))


# --- cachettes secrètes : une par niveau, chacune avec un trésor de collection ---------------------
SECRET_TREASURES = {1: 'plaque', 2: 'medaille', 3: 'journal', 4: 'fossile', 5: 'oeuf', 6: 'holo', 7: 'carte',
                    10: 'insigne', 20: 'harmonica', 21: 'disque', 22: 'crane', 30: 'montre', 31: 'idole',
                    32: 'figurine', 60: 'boussole', 70: 'masque', 80: 'poupee', 81: 'cle', 90: 'dent',
                    100: 'coeur'}


SECRET_WEAPONS = {3: 'mitrailleur', 6: 'sniper'}       # fusil d'assaut : sous-sol ; précision : infirmerie


def add_secrets(levels):
    """Creuse derrière une paroi ordinaire une petite cachette (2 x 3 cases) totalement isolée,
    fermée par une paroi secrète (SECRET) qui s'ouvre avec E, et y dépose un trésor."""
    import random as _r
    for lvl, tid in SECRET_TREASURES.items():
        cfg = levels[lvl]
        grid = cfg['grid']
        h, w = len(grid), len(grid[0])
        floor = {(x, y) for y in range(h) for x in range(w) if not grid[y][x]}
        busy = set()
        for sw in cfg.get('stairwells', []):
            busy |= {(x + i, y + j) for (x, y) in sw['path'] for i in (-2, -1, 0, 1, 2) for j in (-2, -1, 0, 1, 2)}
        for key in ('links', 'levers', 'gates', 'fires'):
            busy |= {(x + i, y + j) for (x, y) in cfg.get(key, {}) for i in (-1, 0, 1) for j in (-1, 0, 1)}
        busy |= set(cfg.get('solid', [])) | set(cfg.get('skylights', []))
        cands = []
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                v = grid[y][x]
                if v not in PLAIN_WALLS or (x, y) in busy:
                    continue
                for dx, dy in DIRS.values():
                    if (x - dx, y - dy) not in floor:
                        continue
                    px, py = -dy, dx
                    room = [(x + dx * k + px * j, y + dy * k + py * j) for k in (1, 2) for j in (-1, 0, 1)]
                    if any(not (1 <= rx < w - 1 and 1 <= ry < h - 1) or not grid[ry][rx] or (rx, ry) in busy
                           for rx, ry in room):
                        continue
                    ring = {(rx + i, ry + j) for rx, ry in room for i in (-1, 0, 1) for j in (-1, 0, 1)}
                    ring -= set(room) | {(x, y)}
                    if any((c in floor) or not (0 <= c[0] < w and 0 <= c[1] < h) for c in ring):
                        continue
                    if (x - dx - px, y - dy - py) in floor or (x - dx + px, y - dy + py) in floor:
                        cands.append(((x, y), (dx, dy), room))
                    else:
                        cands.append(((x, y), (dx, dy), room))
        if not cands:
            print(f"[cachettes] aucun emplacement dans le niveau {lvl}")
            continue
        (x, y), (dx, dy), room = _r.Random(lvl * 31).choice(cands)
        for rx, ry in room:
            grid[ry][rx] = False
        grid[y][x] = SECRET
        cfg['secrets'] = [(x, y)]
        cfg['secret_base'] = None
        tx, ty = x + dx * 2 + 0.5, y + dy * 2 + 0.5
        cfg.setdefault('items', []).append(('treasure:' + tid, (tx, ty)))
        cfg['items'].append((('ammo_plasma' if lvl >= 20 else 'ammo_shotgun'), (x + dx + 0.5 - dy * 0.6, y + dy + 0.5 + dx * 0.6)))
        gun = SECRET_WEAPONS.get(lvl)
        if gun:                                         # arme secrète au fond de la cachette, à côté du trésor
            px, py = -dy, dx
            cfg['items'].append(('weapon:' + gun, (x + dx * 2 + px + 0.5, y + dy * 2 + py + 0.5)))
            cfg['items'].append(('ammo_' + gun, (x + dx * 2 - px + 0.5, y + dy * 2 - py + 0.5)))
            cfg['lights'].append(((x + dx * 2 + px + 0.5, y + dy * 2 + py + 0.5),
                                  'green' if gun == 'mitrailleur' else 'blue'))
        cfg.setdefault('lights', []).append(((tx, ty), 'candle'))


def add_exit_switch(lvl, rect, needs, text="Actionne le bouton de fin de niveau"):
    """Fin de niveau comme au premier chapitre : un gros bouton mural (FINAL_SWITCH), posé sur un mur
    ordinaire qui borde la zone `rect`, à actionner (E) une fois les autres objectifs accomplis."""
    cfg = LEVELS[lvl]
    grid = cfg['grid']
    fh = cfg['fh']
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    busy = set(cfg.get('levers', {})) | set(cfg.get('gates', {}))
    best = None
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if grid[y][x]:
                continue
            for d, (dx, dy) in DIRS.items():
                wx, wy = x + dx, y + dy
                if not (0 <= wy < len(grid) and 0 <= wx < len(grid[0])) or grid[wy][wx] not in PLAIN_WALLS \
                        or (wx, wy) in busy:
                    continue
                face = {'W': 'E', 'E': 'W', 'N': 'S', 'S': 'N'}[d]
                score = -abs(wx - cx) - abs(wy - cy)
                if best is None or score > best[0]:
                    best = (score, (wx, wy), face)
    if best is None:
        print("[sortie] aucun mur pour le bouton du niveau", lvl)
        return
    _, (wx, wy), face = best
    grid[wy][wx] = FINAL_SWITCH
    cfg.setdefault('facing', {})[(wx, wy)] = face
    cfg['exit_switch'] = (wx, wy)
    cfg['missions'].append({'id': 'sortie', 'kind': 'switch', 'needs': list(needs), 'pos': (wx + 0.5, wy + 0.5),
                            'text': text, 'short': "niveau termine", 'marker': 'BOUTON'})


add_exit_switch(30, (20, 12, 26, 17), ['courant', 'breches', 'passerelle'], "Passerelle : actionne le bouton d'amarrage")
add_exit_switch(60, (49 + 20, 72 + 10, 49 + 28, 72 + 15), ['gamma'], "Reacteur relance : actionne le bouton de la salle de controle")
add_exit_switch(70, (9, 42, 15, 47), ['navette'], "Navette : actionne le bouton de lancement")
add_exit_switch(81, (17, 2, 23, 2), ['autel'], "Chapelle : actionne le bouton pour fuir l'asile")
add_exit_switch(90, (37, 14, 45, 27), ['purge'], "Chambre de la reine : actionne le bouton de sortie")
add_exit_switch(100, (19, 37, 24, 41), ['devoreur'], "Tunnel d'arrivee : actionne le bouton pour quitter l'antre")

add_secrets(LEVELS)

# extincteurs à ramasser (là où il y a des feux)
for _lvl, _pos in ((3, (4.5, 2.5)), (4, (4.5, 11.5)), (5, (4.5, 8.4)), (10, (6.5, 15.5))):
    LEVELS[_lvl].setdefault('items', []).append(('extinguisher', _pos))

# Étapes guidées par le marqueur d'objectif (la première non accomplie est affichée)
ROUTES = {
    1: {'nokey': [('doctor', None, 'DOCTEUR TRAC'), ('link', (33, 11), 'SOUS-SOL')],
        'key': [('link', (27, 25), 'TUNNEL')]},
    2: {'nokey': [('link', (0, 8), 'RETOUR')],
        'key': [('door', (12, 17), 'PORTE'), ('enemies', None, 'ENNEMI'), ('switch', (12, 25), 'INTERRUPTEUR')]},
    3: {'nokey': [('lever', 'vapeur', 'LEVIER'), ('lever', 'escalier', 'LEVIER'), ('stairs', 4, 'ESCALIER')],
        'key': [('link', (0, 3), 'SORTIE')]},
    4: {'nokey': [('lever', 'feu_ouest', 'LEVIER'), ('lever', 'feu_escalier', 'LEVIER'), ('lever', 'herse', 'LEVIER'),
                  ('item', 'key', "CARTE D'ACCES")],
        'key': [('stairs', 3, 'ESCALIER')]},
    5: {'nokey': [('lever', 'labo_feu', 'LEVIER'), ('lever', 'armurerie', 'LEVIER'), ('item', 'shotgun', 'FUSIL'),
                  ('stairs', 1, 'SORTIE')]},
}
ROUTES[5]['key'] = ROUTES[5]['nokey']
ROUTES[6] = {'nokey': [('lever', 'reserve6', 'LEVIER'), ('stairs', 1, 'ESCALIER')]}
ROUTES[6]['key'] = ROUTES[6]['nokey']
ROUTES[7] = {'nokey': [('lever', 'armes7', 'LEVIER'), ('stairs', 6, 'ESCALIER')]}
ROUTES[7]['key'] = ROUTES[7]['nokey']
ROUTES[10] = {'nokey': [('lever', 'spatioport', 'TOUR DE CONTROLE'), ('ship', (52, 18), 'VAISSEAU')]}
ROUTES[10]['key'] = ROUTES[10]['nokey']
ROUTES[20] = {'nokey': [('lever', 'pompes', 'LEVIER'), ('stairs', 21, 'ESCALIER')]}
ROUTES[20]['key'] = ROUTES[20]['nokey']
ROUTES[21] = {'nokey': [('lever', 'cellule', 'LEVIER'), ('stairs', 22, 'ESCALIER')]}
ROUTES[22] = {'nokey': [('enemies', None, 'ENNEMI'), ('hostage', None, 'COCON')]}
ROUTES[22]['key'] = ROUTES[22]['nokey']
ROUTES[21]['key'] = ROUTES[21]['nokey']

# chapitres : niveaux jouables de chaque chapitre (le chapitre 3 est le pilotage du vaisseau)
CHAPTER_LEVELS = {1: [1, 2, 3, 4, 5, 6, 7], 2: [10], 4: [20, 21, 22], 5: [30, 31, 32], 6: [60], 7: [70],
                  8: [80, 81], 9: [90], 10: [100], 11: [BONUS_LEVEL]}
CHAPTER_START = {1: 1, 2: 10, 4: 20, 5: 30, 6: 60, 7: 70, 8: 80, 9: 90, 10: 100, 11: BONUS_LEVEL}
# enchaînement des niveaux à missions : niveau terminé -> récit -> niveau suivant (None = fin du jeu)
LEVEL_NEXT = {30: ('k30', 31), 31: ('k31', 32), 32: ('end5', ('ch', 6)), 60: ('k60', ('ch', 7)),
              70: ('k70', ('ch', 8)), 81: ('k81', ('ch', 9)), 90: ('k90', ('ch', 10)), 100: ('end10', None),
              BONUS_LEVEL: ('bonus_end', None)}
ROUTES[80] = {'nokey': [('lever', 'escalier80', 'LEVIER'), ('stairs', 81, 'ESCALIER')]}
ROUTES[80]['key'] = ROUTES[80]['nokey']

LIGHT_COLORS = {
    'green': ((0.25, 0.75, 0.38), 4.0),
    'red': ((0.85, 0.22, 0.14), 4.0),
    'fire': ((1.0, 0.55, 0.18), 4.5),
    'candle': ((0.75, 0.5, 0.25), 3.5),
    'toxic': ((0.1, 0.45, 0.12), 2.2),
    'water': ((0.05, 0.25, 0.45), 2.4),
    'blue': ((0.2, 0.45, 0.9), 4.0),
    'spark': ((0.45, 0.6, 0.95), 2.6),
    'vortex_violet': ((0.55, 0.3, 1.0), 4.0), 'vortex_rouge': ((1.0, 0.35, 0.15), 4.0),
    'vortex_vert': ((0.25, 1.0, 0.5), 4.0), 'vortex_bleu': ((0.25, 0.6, 1.0), 4.0),
    'sun': ((0.5, 0.42, 0.3), 6.0),
    'sky': ((0.05, 0.22, 0.42), 2.2),
    'blood': ((0.35, 0.02, 0.03), 2.0),
    'violet': ((0.6, 0.3, 0.95), 4.5), 'cyan': ((0.2, 0.8, 0.9), 4.0), 'orange': ((1.0, 0.5, 0.15), 4.0),
    'white': ((0.75, 0.78, 0.85), 4.5),
}


class Map:
    def __init__(self, game, level=None):
        self.game = game
        self.level = level if level is not None else game.current_level
        self.cfg = LEVELS[self.level]
        self.mini_map = self.cfg['grid']
        self.rows = len(self.mini_map)
        self.cols = max(len(row) for row in self.mini_map)
        self.links = self.cfg.get('links', {})
        self.levers = dict(self.cfg.get('levers', {}))
        self.gates = dict(self.cfg.get('gates', {}))
        self.locked_doors = set(self.cfg.get('locked_doors', []))
        self.progress = game.level_progress.setdefault(self.level, set())
        self.explored = game.explored.setdefault(self.level, set())
        self.fh = dict(self.cfg.get('fh', {}))
        self.liquid = set(self.cfg.get('liquid', set()))
        self.solid = set(self.cfg.get('solid', []))      # obstacles sans mur (coque du vaisseau, décombres)
        self.skylights = set(self.cfg.get('skylights', []))   # verrières au toit (vue sur l'océan)
        self.breach_prog = {}          # avancement de la soudure de chaque brèche (0..1)
        self.roof_mask = None          # niveaux à ciel ouvert : cases couvertes d'un toit (galeries, cabine)
        self.cabin_mask = None
        self.breach_tiles = {}         # brèche -> code de sa case de mur
        # cases d'escalier : case -> (cage, indice de la case dans la cage)
        self.stairwells = self.cfg.get('stairwells', [])
        self.stair_cells = {c: (sw, i) for sw in self.stairwells for i, c in enumerate(sw['path'])}
        # zone où aucun monstre n'apparaît (la cage et ses abords)
        self.stair_zone = {(x + i, y + j) for (x, y) in self.stair_cells for i in (-2, -1, 0, 1, 2)
                           for j in (-2, -1, 0, 1, 2)}

        self.world_map = {}
        self.version = 0
        self.get_map()
        for pos in self.cfg.get('bloody', []):
            v = self.world_map.get(pos)
            if v in BLOODY_BASE:
                self.world_map[pos] = 100 + v

        self.fire_cells = {pos: g for pos, g in self.cfg.get('fires', {}).items() if g not in self.progress}
        self.doors = {pos: {'state': 'closed', 'offset': 0.0, 'timer': 0}
                      for pos, v in self.world_map.items() if v == DOOR}
        self.gate_anims = {}
        self.door_anim_offset = 0.0
        self.gate_anim_offset = 0.0
        self.dirty_paths = False
        self.minimap_dirty = True

        self.compute_floor_cells()
        self.compute_heights()
        self.init_lifts()
        self.compute_storeys()
        self.compute_facing()
        self.compute_lightmap()
        self.compute_roofs()

    def compute_roofs(self):
        self.roof_groups = []
        if not self.cfg.get('sky'):
            return
        roof = np.zeros((self.rows, self.cols), bool)
        for (x, y) in self.floor_cells:
            if 0 <= x < self.cols and 0 <= y < self.rows and self.ch.get((x, y), 3.0) - self.fh.get((x, y), 0.0) < 2.0:
                roof[y, x] = True
        for x0, y0, x1, y1 in self.cfg.get('indoor', []):        # intérieurs des bâtiments : toujours un toit
            roof[y0:y1 + 1, x0:x1 + 1] = True
        cab = np.zeros_like(roof)
        el = self.cfg.get('elevator')
        if el:
            x0, y0, x1, y1 = el['cabin']
            cab[y0:y1 + 1, x0:x1 + 1] = True
        for el in self.cfg.get('elevators', []):
            for k in ('a', 'b'):
                x0, y0, x1, y1 = el[k]['cabin']
                cab[y0:y1 + 1, x0:x1 + 1] = True
                roof[y0:y1 + 1, x0:x1 + 1] = True
        self.roof_mask = roof.reshape(-1)
        self.cabin_mask = cab.reshape(-1)
        # toits groupés par hauteur de plafond : on les dessine tous, même vus de dehors (par une porte)
        from collections import Counter
        cnt = Counter()
        for y, x in zip(*np.nonzero(roof & ~cab)):
            cnt[round(self.ch.get((int(x), int(y)), 1.0), 2)] += 1
        cy_, cx_ = np.nonzero(cab)
        self.cabin_h = round(self.ch.get((int(cx_[0]), int(cy_[0])), 1.0), 2) if cx_.size else 1.0
        self.roof_groups = []
        for h, n in cnt.most_common(5):
            m = np.zeros_like(roof)
            for y, x in zip(*np.nonzero(roof & ~cab)):
                if round(self.ch.get((int(x), int(y)), 1.0), 2) == h:
                    m[y, x] = True
            self.roof_groups.append((h, m.reshape(-1)))

    def is_indoor(self, x, y):
        """Dans un bâtiment d'un niveau à ciel ouvert (pas de vent, pas de sable, brouillard sombre)."""
        return any(x0 <= x < x1 + 1 and y0 <= y < y1 + 1 for x0, y0, x1, y1 in self.cfg.get('indoor', []))

    def cell_roofed(self, x, y):
        if self.roof_mask is None:
            return False
        x, y = int(x), int(y)
        return 0 <= x < self.cols and 0 <= y < self.rows and bool(self.roof_mask[y * self.cols + x])

    # ------------------------------------------------------------------ build
    def get_map(self):
        for j, row in enumerate(self.mini_map):
            for i, value in enumerate(row):
                if value:
                    self.world_map[(i, j)] = value
        for pos, group in self.levers.items():
            if group in self.progress:
                self.world_map[pos] = LEVER_ON
        # les feux ne s'éteignent plus avec un levier : il faut l'EXTINCTEUR (le levier redevient un mur)
        fire_groups = set(self.cfg.get('fires', {}).values())
        self.valves = set()
        self.valve_prog = {}
        self.active_valve = None
        self.fire_hp = {}                    # temps de pulvérisation reçu par chaque case en feu
        for pos in [q for q, g in self.levers.items() if g in fire_groups]:
            del self.levers[pos]
            neigh = [self.world_map.get((pos[0] + dx, pos[1] + dy)) for dx, dy in DIRS.values()]
            neigh = [n for n in neigh if n in PLAIN_WALLS]
            self.world_map[pos] = max(set(neigh), key=neigh.count) if neigh else 1
        for pos in self.cfg.get('secrets', []):          # passages secrets déjà découverts
            if 's:%d,%d' % pos in self.progress:
                self.world_map.pop(tuple(pos), None)
        for pos, group in self.gates.items():
            if group in self.progress:
                self.world_map.pop(pos, None)

    def compute_floor_cells(self):
        self.floor_cells = set()
        for j, row in enumerate(self.mini_map):
            for i, value in enumerate(row):
                if not value:
                    self.floor_cells.add((i, j))
        for pos in self.gates:
            if pos not in self.world_map:
                self.floor_cells.add(pos)
        for pos in self.cfg.get('secrets', []):
            if tuple(pos) not in self.world_map:
                self.floor_cells.add(tuple(pos))

    def compute_heights(self):
        """Hauteur de sol / plafond par case + grilles numpy pour le raycaster."""
        ch_cfg = self.cfg.get('ch', {})
        self.metal_floor = set(self.cfg.get('metal_floor', ()))     # étages des bâtiments : tôle sombre
        self.void = set(self.cfg.get('void', ()))                   # vide spatial autour de l'épave
        self.solid |= self.void
        self.void_mask = None
        if self.void:
            vm = np.zeros((self.rows, self.cols), bool)
            for (x, y) in self.void:
                vm[y, x] = True
            self.void_mask = vm.reshape(-1)
        self.ch = {}
        R, C = self.rows + 2, self.cols + 2
        self.fh_np = np.zeros((R, C), np.float32)
        self.ch_np = np.ones((R, C), np.float32)
        self.liq_np = np.zeros((R, C), np.uint8)
        for (x, y) in set(self.floor_cells) | set(self.doors) | set(self.gates):
            f = self.fh.get((x, y), 0.0)
            c = max(ch_cfg.get((x, y), 1.0), f + 1.0)
            self.ch[(x, y)] = c
            self.fh_np[y + 1, x + 1] = f
            self.ch_np[y + 1, x + 1] = c
            if (x, y) in self.liquid:
                self.liq_np[y + 1, x + 1] = 1
            elif (x, y) in self.void:
                self.liq_np[y + 1, x + 1] = 4          # vide spatial (rien n'est dessiné : les étoiles)
            elif (x, y) in self.stair_cells or (x, y) in self.metal_floor:
                self.liq_np[y + 1, x + 1] = 2          # matériau "escalier" (même rendu dans les 2 niveaux)

    def compute_storeys(self):
        """Étages / plateformes surélevés assez grands : ils seront texturés et éclairés comme le sol
        (au lieu d'une couleur unie). storeys : liste (hauteur, masque des cases, métal ?)."""
        from collections import Counter
        self.storeys = []
        dunes = self.cfg.get('floor_kind') == 'sand'
        cnt = Counter()
        metal_cnt = Counter()
        for (x, y) in self.floor_cells:
            if (x, y) in self.stair_cells or (x, y) in self.liquid or (x, y) in self.void:
                continue
            h = round(self.fh.get((x, y), 0.0), 3)
            if h <= 0.05:
                continue
            if dunes and (x, y) not in self.metal_floor:
                continue
            cnt[h] += 1
            if (x, y) in self.metal_floor:
                metal_cnt[h] += 1
        for h, n in cnt.most_common(4):
            if n < 4:
                continue
            m = np.zeros((self.rows, self.cols), bool)
            for (x, y) in self.floor_cells:
                if round(self.fh.get((x, y), 0.0), 3) == h and (x, y) not in self.stair_cells \
                        and (x, y) not in self.liquid and (not dunes or (x, y) in self.metal_floor):
                    m[y, x] = True
            self.storeys.append((h, m.reshape(-1), metal_cnt[h] > n / 2))
        self.storey_heights = {h for h, _, _ in self.storeys}

    # ------------------------------------------------------------- ascenseurs
    def init_lifts(self):
        """Plateformes d'ascenseur : leurs cases changent vraiment de hauteur (le joueur monte avec)."""
        self.lifts = []
        self._lift_ch = None
        for cfg in self.cfg.get('lifts', []):
            x0, y0, x1, y1 = cfg['rect']
            cells = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
            z = cfg['high'] if cfg.get('start') == 'high' else cfg['low']
            lift = dict(cfg, cells=cells, z=z, target=z, stop_t=0, idle_t=None, warned=False)
            self.lifts.append(lift)
            for (x, y) in cells:
                self.liq_np[y + 1, x + 1] = 3
                c = max(self.ch.get((x, y), 1.0), cfg['high'] + 1.1)
                self.ch[(x, y)] = c
                self.ch_np[y + 1, x + 1] = c
            self._set_lift(lift)

    def _set_lift(self, lift):
        z = round(lift['z'], 3)
        for (x, y) in lift['cells']:
            self.fh[(x, y)] = z
            self.fh_np[y + 1, x + 1] = z

    def update_lifts(self, dt):
        if not self.lifts:
            return
        g = self.game
        p = g.player
        now = pg.time.get_ticks()
        pc = (int(p.x), int(p.y))
        moving_any = False
        for L in self.lifts:
            low, high = L['low'], L['high']
            if L['z'] != L['target']:
                moving_any = True
                step = 0.00055 * dt
                d = L['target'] - L['z']
                L['z'] = L['target'] if abs(d) <= step else L['z'] + math.copysign(step, d)
                self._set_lift(L)
                if L['z'] == L['target']:
                    L['stop_t'] = now
                    L['ride_lock'] = pc in L['cells']        # il faut descendre de la plateforme pour la renvoyer
                    g.sound.clunk.play()
                    g.raycasting.add_shake(2)
                continue
            if L.get('needs') and L['needs'] not in self.progress:
                if pc in L['cells'] and not L['warned']:
                    L['warned'] = True
                    g.object_renderer.notify("ASCENSEUR HORS TENSION : " + L.get('hint', "trouve le levier"),
                                             (255, 140, 90))
                continue
            other = high if abs(L['z'] - low) < 0.01 else low
            if pc in L['cells'] and L.get('ride_lock'):
                continue
            if pc in L['cells']:
                if L['idle_t'] is None:
                    L['idle_t'] = now
                elif now - L['idle_t'] > 650 and now - L['stop_t'] > 1400:
                    L['target'] = other
                    L['idle_t'] = None
                    g.sound.gate_open.play()
                    g.object_renderer.notify("ASCENSEUR : " + ("MONTEE" if other > L['z'] else "DESCENTE"),
                                             (255, 220, 120))
            else:
                L['idle_t'] = None
                L['ride_lock'] = False
                x0, y0, x1, y1 = L['rect']
                near = x0 - 2 <= p.x < x1 + 3 and y0 - 2 <= p.y < y1 + 3
                if near and abs(p.z - other) < 0.25 and now - L['stop_t'] > 1000:
                    L['target'] = other                     # on appelle l'ascenseur depuis l'autre palier
                    g.sound.gate_open.play()
        snd = getattr(g.sound, 'elevator_loop', None)
        if snd is not None:
            if moving_any and (self._lift_ch is None or not self._lift_ch.get_busy()):
                self._lift_ch = snd.play(-1, fade_ms=200)
                if self._lift_ch:
                    self._lift_ch.set_volume(0.6 * g.sound.sfx_level())
            elif not moving_any and self._lift_ch is not None:
                self._lift_ch.fadeout(250)
                self._lift_ch = None

    def compute_facing(self):
        """Une image murale n'est dessinée que sur la face qui donne sur la pièce."""
        R, C = self.rows + 2, self.cols + 2
        self.facing_np = np.zeros((R, C), np.int8)
        self.base_np = np.zeros((R, C), np.int16)
        self.facing = {}
        explicit = self.cfg.get('facing', {})
        open_cells = set(self.floor_cells) | set(self.doors) | set(self.gates)
        default_wall = next((v for row in self.mini_map for v in row if v in PLAIN_WALLS), 1)
        for (x, y), v in self.world_map.items():
            if v in (DOOR, GATE):
                # porte / herse : 1 m de haut, mur voisin au-dessus (sous un haut plafond)
                neigh = [self.world_map.get((x + dx, y + dy)) for dx, dy in DIRS.values()]
                plain = [n - 100 if isinstance(n, int) and n >= 100 else n for n in neigh]
                plain = [n for n in plain if n in PLAIN_WALLS]
                self.base_np[y + 1, x + 1] = max(set(plain), key=plain.count) if plain else default_wall
                continue
            if v not in DECALS:
                continue
            if (x, y) in explicit:
                d = explicit[(x, y)]
            else:
                dirs = [k for k, (dx, dy) in DIRS.items() if (x + dx, y + dy) in open_cells]
                d = dirs[0] if dirs else 'S'
            self.facing[(x, y)] = d
            self.facing_np[y + 1, x + 1] = FACE_CODE[d]
            neigh = [self.world_map.get((x + dx, y + dy)) for dx, dy in DIRS.values()]
            plain = [n - 100 if isinstance(n, int) and n >= 100 else n for n in neigh]
            plain = [n for n in plain if n in PLAIN_WALLS]
            self.base_np[y + 1, x + 1] = max(set(plain), key=plain.count) if plain else default_wall

    def walkable_cells(self):
        return {c for c in self.floor_cells if c not in self.world_map and c not in self.fire_cells
                and c not in self.solid}

    def floor_at(self, x, y):
        return self.fh.get((int(x), int(y)), 0.0)

    def ceil_at(self, x, y):
        return self.ch.get((int(x), int(y)), 1.0)

    def stair_switch_for(self, cell):
        """Si le joueur a franchi le milieu d'une cage d'escalier : la cage concernée, sinon None."""
        hit = self.stair_cells.get(cell)
        if hit is None:
            return None
        sw, i = hit
        if sw['role'] == 'upper' and i >= STAIR_DOWN_AT:
            return sw
        if sw['role'] == 'lower' and i <= STAIR_UP_AT:
            return sw
        return None

    def can_step(self, from_cell, to_cell):
        return self.fh.get(to_cell, 0.0) - self.fh.get(from_cell, 0.0) <= MAX_STEP + 1e-6

    # ------------------------------------------------------------- lumière
    def compute_lightmap(self):
        self.ambient = self.cfg.get('ambient', (0.6, 0.6, 0.6))
        self.light_static = {}
        self.light_fire = {}
        lights = list(self.cfg.get('lights', [])) + list(self.game.extra_lights.get(self.level, []))
        sources = [(p, LIGHT_COLORS[k]) for p, k in lights]
        liquid_light = {'water': 'water', 'blood': 'blood'}.get(self.cfg.get('liquid_kind'), 'toxic')
        sources += [((x + 0.5, y + 0.5), LIGHT_COLORS[liquid_light]) for (x, y) in self.liquid]
        # lueur bleutée de l'océan qui tombe des verrières du toit
        sources += [((x + 0.5, y + 0.5), LIGHT_COLORS['sky']) for (x, y) in self.skylights]
        for target, srcs in ((self.light_static, sources),
                             (self.light_fire, [((x + 0.5, y + 0.5), LIGHT_COLORS['fire'])
                                                for (x, y) in self.fire_cells])):
            for (lx, ly), (col, radius) in srcs:
                r = int(radius) + 1
                for x in range(int(lx) - r, int(lx) + r + 1):
                    for y in range(int(ly) - r, int(ly) + r + 1):
                        d = math.hypot(x + 0.5 - lx, y + 0.5 - ly)
                        if d >= radius:
                            continue
                        k = (1 - d / radius) ** 2
                        old = target.get((x, y), (0.0, 0.0, 0.0))
                        target[(x, y)] = (old[0] + col[0] * k, old[1] + col[1] * k, old[2] + col[2] * k)
        # intérieurs des bâtiments (niveaux à ciel ouvert) : bien plus sombres que le dehors
        ia = self.cfg.get('indoor_ambient')
        if ia:
            for x0, y0, x1, y1 in self.cfg.get('indoor', []):
                for x in range(x0, x1 + 1):
                    for y in range(y0, y1 + 1):
                        o = self.light_static.get((x, y), (0.0, 0.0, 0.0))
                        self.light_static[(x, y)] = tuple(o[c] + ia[c] - self.ambient[c] for c in range(3))
        # cases à l'éclairage imposé (ex. le tunnel noir des champions sous la loge de la Reine)
        for (x, y), lv in self.cfg.get('dark_cells', []):
            self.light_static[(x, y)] = tuple(lv - self.ambient[c] for c in range(3))
        # la cage d'escalier a son propre éclairage, identique dans les deux niveaux reliés
        for (x, y), (sw, i) in self.stair_cells.items():
            k = 1.0 - 0.035 * i
            self.light_static[(x, y)] = tuple(STAIR_LIGHT[c] * k - self.ambient[c] for c in range(3))
        self.skylight_mask = np.zeros((self.rows, self.cols), bool)
        for (x, y) in self.skylights:
            if 0 <= x < self.cols and 0 <= y < self.rows:
                self.skylight_mask[y, x] = True
        self.light_static_np = np.zeros((self.rows, self.cols, 3), np.float32)
        self.light_fire_np = np.zeros((self.rows, self.cols, 3), np.float32)
        for d, arr in ((self.light_static, self.light_static_np), (self.light_fire, self.light_fire_np)):
            for (x, y), c in d.items():
                if 0 <= x < self.cols and 0 <= y < self.rows:
                    arr[y, x] = c

    def light_at(self, x, y, fire_flicker=1.0):
        a = self.ambient
        s = self.light_static.get((x, y))
        f = self.light_fire.get((x, y))
        r, g, b = a
        if s:
            r += s[0]; g += s[1]; b += s[2]
        if f:
            r += f[0] * fire_flicker; g += f[1] * fire_flicker; b += f[2] * fire_flicker
        return min(r, 1.25), min(g, 1.25), min(b, 1.25)

    # ------------------------------------------------------------- requêtes
    def is_blocked(self, x, y):
        return (x, y) in self.world_map or (x, y) in self.fire_cells or (x, y) in self.solid

    def bloody_wall(self, pos):
        """Éclabousse un mur neutre de sang (devient sa variante sanglante)."""
        v = self.world_map.get(pos)
        if v in BLOODY_BASE:
            self.world_map[pos] = 100 + v
            self.version += 1

    # ------------------------------------------------------------- actions
    def activate_lever(self, pos):
        group = self.levers.get(pos)
        if group is None or group in self.progress:
            return None
        self.progress.add(group)
        self.world_map[pos] = LEVER_ON
        self.version += 1
        opened_gate = False
        for gpos, g in self.gates.items():
            if g == group and gpos in self.world_map:
                self.gate_anims[gpos] = 0.0
                if hasattr(self.game, 'on_gate_opening'):
                    self.game.on_gate_opening(gpos)
                opened_gate = True
        fires = [p for p, g in self.fire_cells.items() if g == group]
        for p in fires:
            del self.fire_cells[p]
        if fires:
            self.compute_lightmap()
            self.game.object_handler.extinguish(fires)
        self.dirty_paths = True
        self.minimap_dirty = True
        return {'gate': opened_gate, 'fire': bool(fires)}

    def extinguish_cell(self, cell):
        """Une case en feu est noyée sous la poudre de l'extincteur."""
        group = self.fire_cells.pop(cell, None)
        if group is None:
            return False
        self.compute_lightmap()
        self.game.object_handler.extinguish([cell])
        self.dirty_paths = True
        self.minimap_dirty = True
        if group not in self.fire_cells.values():
            self.progress.add(group)                # (le feu ne revient pas au chargement)
        return True

    def open_group(self, group):
        """Ouvre les herses d'un groupe (mission accomplie)."""
        if group in self.progress:
            return
        self.progress.add(group)
        for gpos, g in self.gates.items():
            if g == group and gpos in self.world_map:
                self.gate_anims[gpos] = 0.0
                if hasattr(self.game, 'on_gate_opening'):
                    self.game.on_gate_opening(gpos)
        self.dirty_paths = True
        self.minimap_dirty = True

    def close_door(self, pos):
        """Referme une porte ouverte (portes de l'ascenseur)."""
        door = self.doors.get(pos)
        if door and door['state'] in ('open', 'opening'):
            door['state'] = 'closing'
            self.world_map[pos] = DOOR
            self.version += 1
            self.dirty_paths = True

    def open_door(self, pos):
        door = self.doors.get(pos)
        if door and door['state'] == 'closed':
            door['state'] = 'opening'
            if hasattr(self.game, 'on_door_opening'):
                self.game.on_door_opening(pos)
            return True
        return False

    def update(self, dt):
        self.update_lifts(min(dt, 60))
        time_now = pg.time.get_ticks()
        px, py = self.game.player.x, self.game.player.y
        occupied = {self.game.player.map_pos}
        occupied |= self.game.object_handler.npc_positions
        best = 9999
        self.door_anim_offset = 0.0
        step = dt * 0.00085           # ouverture lente (~1,2 s) : on voit la pièce se dévoiler
        for pos, door in self.doors.items():
            st = door['state']
            if st == 'opening':
                door['offset'] = min(1.0, door['offset'] + step)
                if door['offset'] >= 1.0:
                    door['state'] = 'open'
                    door['timer'] = time_now
                    self.world_map.pop(pos, None)
                    self.floor_cells.add(pos)
                    self.dirty_paths = True
                    self.version += 1
            elif st == 'open':
                pass   # une porte ouverte reste ouverte : on circule librement
            elif st == 'closing':
                if pos in occupied:
                    door['state'] = 'opening'
                else:
                    door['offset'] = max(0.0, door['offset'] - step)
                    if door['offset'] <= 0:
                        door['state'] = 'closed'
            d = (pos[0] + 0.5 - px) ** 2 + (pos[1] + 0.5 - py) ** 2
            if d < best:
                best = d
                self.door_anim_offset = door['offset']
        self.gate_anim_offset = 0.0
        for pos in list(self.gate_anims):
            off = self.gate_anims[pos] + dt * self.cfg.get('gate_speed', 0.0009)
            if off >= 1.0:
                del self.gate_anims[pos]
                if hasattr(self.game, 'on_gate_opened'):
                    self.game.on_gate_opened(pos)
                self.world_map.pop(pos, None)
                self.version += 1
                self.floor_cells.add(pos)
                self.dirty_paths = True
                self.minimap_dirty = True
            else:
                self.gate_anims[pos] = off
                self.gate_anim_offset = off
