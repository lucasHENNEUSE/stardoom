"""Pantin 3D (ragdoll) pour la mort des soldats de l'arène.

Le corps est un squelette physique en 3D (points reliés par des os, gravité, sol, murs, genoux et coudes
qui ne plient que dans le bon sens). Chaque membre est découpé dans les images du soldat (tête, buste,
bras, avant-bras, cuisses, tibias, de face et de dos) et redessiné à chaque image entre ses deux
articulations projetées à l'écran : le corps se voit en perspective depuis n'importe quel angle, il
n'est plus une image plate qui bascule.

Au début de la chute les « muscles » tiennent encore le corps (jambes, dos) puis lâchent selon la façon
de mourir (voir STYLES) : genoux qui cèdent, corps raide qui bascule, projeté en arrière, criblé de
balles, à genoux, tourné sur lui-même, désintégré au plasma, déchiqueté.
"""
import math
import random

import pygame as pg

import raycasting as rcmod
from settings import WIDTH, HEIGHT

H = 0.6                         # taille du soldat (comme arena.AV_H)
G = 4.6                         # gravité (cases / s²) : un soldat de 1,80 m fait 0,6 case
STEP = 1 / 120                  # pas de la simulation (s)
LIFE = 13000                    # le corps reste au sol (ms) puis s'efface
MAX_BODIES = 9

# --- squelette : (droite, avant, hauteur) en fractions de la taille, à l'arrêt
JOINTS = {
    'head': (0.0, 0.0, 0.95), 'neckh': (0.0, 0.0, 0.80), 'neck': (0.0, 0.0, 0.80),
    'sR': (0.15, 0.0, 0.77), 'sL': (-0.15, 0.0, 0.77),
    'sRa': (0.15, 0.0, 0.77), 'sLa': (-0.15, 0.0, 0.77),
    'eR': (0.19, -0.03, 0.58), 'eL': (-0.19, -0.03, 0.58),
    'wR': (0.14, 0.12, 0.45), 'wL': (-0.12, 0.14, 0.47),
    'pel': (0.0, 0.0, 0.50), 'hR': (0.08, 0.0, 0.47), 'hL': (-0.08, 0.0, 0.47),
    'hRl': (0.08, 0.0, 0.47), 'hLl': (-0.08, 0.0, 0.47),
    'kR': (0.085, 0.03, 0.26), 'kL': (-0.085, 0.03, 0.26),
    'fR': (0.09, -0.01, 0.03), 'fL': (-0.09, -0.01, 0.03),
}
# à genoux (couteau)
KNEEL = {
    'pel': (0.0, 0.0, 0.33), 'hR': (0.08, 0.0, 0.31), 'hL': (-0.08, 0.0, 0.31),
    'hRl': (0.08, 0.0, 0.31), 'hLl': (-0.08, 0.0, 0.31),
    'kR': (0.09, 0.14, 0.04), 'kL': (-0.09, 0.14, 0.04),
    'fR': (0.09, -0.16, 0.03), 'fL': (-0.09, -0.16, 0.03),
    'neck': (0.0, 0.04, 0.62), 'neckh': (0.0, 0.04, 0.62), 'head': (0.0, 0.06, 0.77),
    'sR': (0.15, 0.04, 0.59), 'sL': (-0.15, 0.04, 0.59),
}
NAMES = list(JOINTS)
IDX = {n: i for i, n in enumerate(NAMES)}
TORSO = ('neck', 'sR', 'sL', 'pel', 'hR', 'hL')
LEGS = ('hRl', 'kR', 'fR', 'hLl', 'kL', 'fL')
UPPER = TORSO + ('head', 'neckh')
HEAVY = set(TORSO)
RADIUS = {'head': 0.045, 'neck': 0.035, 'neckh': 0.035, 'sR': 0.035, 'sL': 0.035, 'pel': 0.04,
          'hR': 0.035, 'hL': 0.035}
# zéro = articulation (le membre reste accroché) ; retirées quand le corps est déchiqueté
ROOTS = (('neckh', 'neck'), ('sRa', 'sR'), ('sLa', 'sL'), ('hRl', 'hR'), ('hLl', 'hL'))
BONES = (('head', 'neckh'), ('sRa', 'eR'), ('eR', 'wR'), ('sLa', 'eL'), ('eL', 'wL'),
         ('hRl', 'kR'), ('kR', 'fR'), ('hLl', 'kL'), ('kL', 'fL'))
NECK_SOFT = (('head', 'sR'), ('head', 'sL'))

# --- morceaux dessinés : (nom, articulation du haut, du bas, allonge en haut, en bas)
PARTS = (('torso', 'neck', 'pel', 0.12, 0.2), ('head', 'head', 'neckh', 0.36, 0.06),
         ('uaR', 'sRa', 'eR', 0.02, 0.08), ('faR', 'eR', 'wR', 0.06, 0.16),
         ('uaL', 'sLa', 'eL', 0.02, 0.08), ('faL', 'eL', 'wL', 0.06, 0.16),
         ('thR', 'hRl', 'kR', 0.06, 0.08), ('shR', 'kR', 'fR', 0.06, 0.12),
         ('thL', 'hLl', 'kL', 0.06, 0.08), ('shL', 'kL', 'fL', 0.06, 0.12))
# découpes dans les images (fractions x0, y0, x1, y1). De face, le bras droit du soldat est à gauche
# de l'image ; de dos, à droite.
CROP_FRONT = {'head': (0.28, 0.0, 0.72, 0.215), 'torso': (0.08, 0.16, 0.92, 0.56),
              'uaR': (0.0, 0.27, 0.24, 0.45), 'faR': (0.0, 0.41, 0.21, 0.67),
              'uaL': (0.76, 0.27, 1.0, 0.45), 'faL': (0.79, 0.41, 1.0, 0.67),
              'thR': (0.17, 0.51, 0.51, 0.75), 'shR': (0.13, 0.72, 0.51, 1.0),
              'thL': (0.49, 0.51, 0.83, 0.75), 'shL': (0.49, 0.72, 0.87, 1.0)}
CROP_BACK = {'head': (0.27, 0.0, 0.73, 0.215), 'torso': (0.06, 0.16, 0.94, 0.56),
             'uaL': (0.0, 0.27, 0.23, 0.45), 'faL': (0.0, 0.41, 0.2, 0.66),
             'uaR': (0.77, 0.27, 1.0, 0.45), 'faR': (0.8, 0.41, 1.0, 0.66),
             'thL': (0.2, 0.51, 0.5, 0.75), 'shL': (0.18, 0.72, 0.5, 1.0),
             'thR': (0.5, 0.51, 0.8, 0.75), 'shR': (0.5, 0.72, 0.82, 1.0)}
CROP_SIDE_HEAD = (0.0, 0.0, 0.82, 0.215)       # profil : regarde vers la gauche

_TEX = {}
_GUN_TEX = {}
BODIES = []


# =============================================================================
#  TEXTURES
# =============================================================================
def _crop(img, r):
    w, h = img.get_size()
    rect = pg.Rect(int(r[0] * w), int(r[1] * h), max(1, int((r[2] - r[0]) * w)), max(1, int((r[3] - r[1]) * h)))
    rect = rect.clip(img.get_rect())
    return img.subsurface(rect).copy()


def _torso(img, r, inner):
    """Buste avec les épaulières, mais sans les bras (ils sont des morceaux à part)."""
    t = _crop(img, r)
    w, h = t.get_size()
    y_cut = int(h * 0.38)                                # sous les épaulières
    x0 = int(w * inner)
    t.fill((0, 0, 0, 0), (0, y_cut, x0, h - y_cut))
    t.fill((0, 0, 0, 0), (w - x0, y_cut, x0, h - y_cut))
    return t


def textures(color):
    """{(morceau, 'f'|'b'|'s'): (image, largeur en cases)} pour une couleur d'armure."""
    if color in _TEX:
        return _TEX[color]
    from playerskin import player_views
    v = player_views(color)
    face, dos, side = v[0], v[4], v[5]
    out = {}
    for key, img, crops in (('f', face, CROP_FRONT), ('b', dos, CROP_BACK)):
        ih = img.get_height()
        for part, r in crops.items():
            t = _torso(img, r, 0.17) if part == 'torso' else _crop(img, r)
            out[(part, key)] = (t, t.get_width() / ih * H)
    t = _crop(side, CROP_SIDE_HEAD)
    out[('head', 's')] = (t, t.get_width() / side.get_height() * H)
    if len(_TEX) > 12:
        _TEX.clear()
    _TEX[color] = out
    return out


def gun_texture(name):
    if name not in _GUN_TEX:
        from soldier import gun_side, GUN_LEN
        img = gun_side(name if name in GUN_LEN else 'pistolet', 150)
        _GUN_TEX[name] = img
    return _GUN_TEX[name]


# =============================================================================
#  STYLES DE MORT : muscles (jambes, dos) qui lâchent + coups reçus
# =============================================================================
def _lock(style, t, leg):
    """Raideur des genoux (jambes tendues sans tenir debout)."""
    if style == 'headshot':
        return 1.0 if t < 1500 else 0.0
    return leg


def _muscles(style, t):
    """(force des jambes, force du dos, pose) à t ms."""
    if style == 'headshot':
        return 0.0, 0.0, JOINTS                          # genoux raides (voir _lock) : tombe comme une planche
    if style == 'blown' or style == 'gib':
        return 0.0, 0.0, JOINTS
    if style == 'riddled':
        leg = 1.0 if t < 520 else max(0.0, 1 - (t - 520) / 200)
        return leg, (0.75 if t < 560 else 0.0), JOINTS
    if style == 'spin':
        return (1.0 if t < 260 else 0.0), (0.45 if t < 260 else 0.0), JOINTS
    if style == 'kneel':
        k = 1.0 if t < 850 else 0.0
        return k, k, KNEEL
    if style == 'vaporize':
        return max(0.0, 1 - t / 700), max(0.0, 1 - t / 1000), JOINTS
    return max(0.0, 1 - t / 130), max(0.0, 1 - t / 460), JOINTS          # crumple


# =============================================================================
#  LE PANTIN
# =============================================================================
class Ragdoll:
    def __init__(self, game, x, y, facing, color, weapon, style, away, pose=None, gun=None, vel=(0.0, 0.0)):
        """pose : points 3D du soldat vivant au moment de la mort (sinon il part debout) ;
        gun : (crosse, bouche) de son arme ; vel : sa vitesse (cases/s), que le corps garde."""
        self.game = game
        self.style = style
        self.color = color
        self.weapon = weapon
        self.t0 = pg.time.get_ticks()
        self.acc = 0.0
        self.dead = False
        self.asleep = False
        self.still = 0
        self.fired = set()
        self.alpha = 255
        self.away = away
        fz = game.map.floor_at(x, y)
        self.fz = fz
        fx, fy = math.cos(facing), math.sin(facing)
        rx, ry = -fy, fx
        self.f0 = (fx, fy)
        self.r0 = (rx, ry)
        self.base = (x, y)
        self.pts = []
        for i, n in enumerate(NAMES):
            if pose is not None:
                px, py, pz = pose[i][:3]
            else:
                r, f, z = JOINTS[n]
                px = x + (rx * r + fx * f) * H
                py = y + (ry * r + fy * f) * H
                pz = fz + z * H
            self.pts.append([px, py, pz, px - vel[0] * STEP, py - vel[1] * STEP, pz])
        self.inv = [0.45 if n in HEAVY else 1.0 for n in NAMES]
        self.rad = [RADIUS.get(n, 0.02) for n in NAMES]
        # os
        self.sticks = []
        for i, a in enumerate(TORSO):                    # buste rigide
            for b in TORSO[i + 1:]:
                self._stick(a, b, 1.0)
        for a, b in BONES:
            self._stick(a, b, 1.0)
        for a, b in NECK_SOFT:
            self._stick(a, b, 0.5)
        self.roots = [] if style == 'gib' else [(IDX[a], IDX[b]) for a, b in ROOTS]
        if style == 'gib':                               # membres et tête arrachés
            head = IDX['head']
            self.sticks = [s for s in self.sticks if not (head in s[:2] and IDX['neckh'] not in s[:2])]
        # limites : le bras et la jambe ne se replient pas complètement
        self.min_d = []
        for a, b, c in (('sRa', 'eR', 'wR'), ('sLa', 'eL', 'wL'), ('hRl', 'kR', 'fR'), ('hLl', 'kL', 'fL')):
            ia, ib, ic = IDX[a], IDX[b], IDX[c]
            full = self._d(ia, ib) + self._d(ib, ic)
            self.min_d.append((ia, ic, full * (0.62 if a.startswith('h') else 0.42)))
        self.thighs = [(IDX['hRl'], IDX['kR'], self._d(IDX['hRl'], IDX['kR'])),
                       (IDX['hLl'], IDX['kL'], self._d(IDX['hLl'], IDX['kL']))]
        self.neck_len = self._d(IDX['head'], IDX['neckh'])
        self.leg_len = [(IDX['hRl'], IDX['fR'], self._d(IDX['hRl'], IDX['fR'])),
                        (IDX['hLl'], IDX['fL'], self._d(IDX['hLl'], IDX['fL']))]
        # sens du buste (pour les genoux / coudes et le choix face / dos)
        u = self._sub(IDX['neck'], IDX['pel'])
        r = self._sub(IDX['sR'], IDX['sL'])
        c = _cross(u, r)
        self.fsign = 1.0 if c[0] * fx + c[1] * fy >= 0 else -1.0
        # l'arme tombe des mains
        self.gun = None
        if gun is not None:
            a, b = gun
            gl = math.sqrt(sum((b[i] - a[i]) ** 2 for i in range(3)))
            self.gun = [list(a) + list(a), list(b) + list(b), gl]
        elif weapon:
            from soldier import GUN_LEN
            gl = GUN_LEN.get(weapon, 0.6) * 0.5 * H
            hx, hy, hz = self.pts[IDX['wR']][:3]
            a = (hx - fx * gl * 0.35, hy - fy * gl * 0.35, hz + 0.02)
            b = (a[0] + fx * gl, a[1] + fy * gl, a[2] - 0.01)
            self.gun = [list(a) + list(a), list(b) + list(b), gl]
        self._kick()

    # ---------------------------------------------------------------- outils
    def _stick(self, a, b, stiff):
        ia, ib = IDX[a], IDX[b]
        self.sticks.append((ia, ib, self._d(ia, ib), stiff))

    def _d(self, i, j):
        p, q = self.pts[i], self.pts[j]
        return math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2)

    def _sub(self, i, j):
        p, q = self.pts[i], self.pts[j]
        return (p[0] - q[0], p[1] - q[1], p[2] - q[2])

    def push(self, name, vx, vy, vz):
        """Donne une vitesse (cases/s) à une articulation."""
        p = self.pts[IDX[name]]
        p[3] -= vx * STEP
        p[4] -= vy * STEP
        p[5] -= vz * STEP

    def forward(self):
        u = self._sub(IDX['neck'], IDX['pel'])
        r = self._sub(IDX['sR'], IDX['sL'])
        c = _cross(u, r)
        n = math.sqrt(c[0] ** 2 + c[1] ** 2 + c[2] ** 2) or 1.0
        s = self.fsign / n
        return c[0] * s, c[1] * s, c[2] * s

    def center(self):
        p = self.pts[IDX['pel']]
        return p[0], p[1], p[2]

    # ---------------------------------------------------------------- coups
    def _kick(self):
        ax, ay = math.cos(self.away), math.sin(self.away)
        fx, fy = self.f0
        st = self.style
        jit = lambda k: random.uniform(-k, k)
        if st == 'headshot':
            self.push('head', ax * 1.5, ay * 1.5, 0.3)
            self.push('neck', ax * 0.8, ay * 0.8, 0.0)
        elif st == 'blown':
            for n in TORSO + ('head', 'neckh', 'sRa', 'sLa'):
                k = 2.3 if n in ('neck', 'sR', 'sL', 'head', 'neckh', 'sRa', 'sLa') else 1.7
                self.push(n, ax * k + jit(0.25), ay * k + jit(0.25), 0.8)
            for n in ('kR', 'kL', 'hRl', 'hLl'):
                self.push(n, ax * 0.8, ay * 0.8, 0.4)
        elif st == 'spin':
            k = random.choice((-1, 1)) * 2.0
            self.push('sR', fx * k, fy * k, 0)
            self.push('sL', -fx * k, -fy * k, 0)
            self.push('neck', ax * 0.6, ay * 0.6, 0)
        elif st == 'gib':
            cx, cy, cz = self.center()
            for i, p in enumerate(self.pts):
                dx, dy, dz = p[0] - cx, p[1] - cy, p[2] - cz
                n = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                k = random.uniform(2.5, 4.5)
                self.push(NAMES[i], dx / n * k + ax * 2.2, dy / n * k + ay * 2.2, dz / n * k + random.uniform(1.5, 3.2))
        elif st == 'vaporize':
            pass
        else:                                            # crumple / riddled / kneel
            for n in ('neck', 'sR', 'sL'):
                self.push(n, ax * 0.55, ay * 0.55, 0)
        if self.gun:
            for q in self.gun[:2]:
                q[3] -= (ax * 1.2 + jit(0.8) + fx * 0.5) * STEP
                q[4] -= (ay * 1.2 + jit(0.8) + fy * 0.5) * STEP
                q[5] -= (random.uniform(0.6, 1.4)) * STEP

    def _events(self, t):
        """Coups qui arrivent pendant la chute."""
        ax, ay = math.cos(self.away), math.sin(self.away)
        if self.style == 'riddled' and t < 600:
            n = int(t // 80)
            if self._once(('rid', n)):
                who = random.choice(('neck', 'sR', 'sL', 'pel', 'head'))
                self.push(who, ax * 1.1 + random.uniform(-0.5, 0.5), ay * 1.1 + random.uniform(-0.5, 0.5),
                          random.uniform(0, 0.3))
                p = self.pts[IDX[who]]
                self.game.object_renderer.spawn_blood(p[0], p[1], p[2], 6, self.away)
                if n % 2:
                    self.game.object_handler.add_stain(p[0] + random.uniform(-0.15, 0.15),
                                                       p[1] + random.uniform(-0.15, 0.15), 0.3)
        if self.style == 'kneel' and self._once('topple', t > 850):
            self.push('neck', -ax * 0.9, -ay * 0.9, 0)
            self.push('head', -ax * 1.1, -ay * 1.1, 0)

    def _once(self, key, cond=True):
        if cond and key not in self.fired:
            self.fired.add(key)
            return True
        return False

    # ---------------------------------------------------------------- physique
    def _targets(self, pose):
        """Position que les muscles visent : la pose debout (ou à genoux) autour du bassin actuel."""
        fx, fy = self.f0
        rx, ry = self.r0
        bx, by = self.base
        px, py = self.pts[IDX['pel']][:2]
        # le bassin peut glisser ; la pose le suit à moitié
        cx, cy = (bx + px) * 0.5, (by + py) * 0.5
        out = {}
        for n, (r, f, z) in pose.items():
            out[IDX[n]] = (cx + (rx * r + fx * f) * H, cy + (ry * r + fy * f) * H, self.fz + z * H)
        if pose is not JOINTS:
            for n in JOINTS:
                if IDX[n] not in out and n in UPPER + LEGS:
                    r, f, z = JOINTS[n]
                    out[IDX[n]] = (cx + (rx * r + fx * f) * H, cy + (ry * r + fy * f) * H, self.fz + z * H)
        return out

    def _step(self, t):
        pts = self.pts
        leg, back, pose = _muscles(self.style, t)
        lock = _lock(self.style, t, leg)
        g = G * STEP * STEP
        wm = self.game.map.world_map
        floor_at = self.game.map.floor_at
        for p in pts:                                    # Verlet
            vx = (p[0] - p[3]) * 0.996
            vy = (p[1] - p[4]) * 0.996
            vz = (p[2] - p[5]) * 0.996
            p[3], p[4], p[5] = p[0], p[1], p[2]
            p[0] += vx
            p[1] += vy
            p[2] += vz - g
        if leg > 0 or back > 0:                          # muscles
            tg = self._targets(pose)
            for n in LEGS:
                i = IDX[n]
                if leg > 0 and i in tg:
                    self._pull(pts[i], tg[i], 0.22 * leg)
            for n in UPPER:
                i = IDX[n]
                if back > 0 and i in tg:
                    self._pull(pts[i], tg[i], 0.2 * back)
        inv = self.inv
        f = None
        for it in range(6):
            for ia, ib, rest, stiff in self.sticks:
                p, q = pts[ia], pts[ib]
                dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
                d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
                wa, wb = inv[ia], inv[ib]
                k = (d - rest) / (d * (wa + wb)) * stiff
                p[0] += dx * k * wa; p[1] += dy * k * wa; p[2] += dz * k * wa
                q[0] -= dx * k * wb; q[1] -= dy * k * wb; q[2] -= dz * k * wb
            for ia, ib in self.roots:                    # articulations : les deux points ne font qu'un
                p, q = pts[ia], pts[ib]
                wa, wb = inv[ia], inv[ib]
                s = wa + wb
                for c in (0, 1, 2):
                    m = (p[c] * wb + q[c] * wa) / s
                    p[c] = q[c] = m
            for ia, ic, mn in self.min_d:                # pas de membre replié sur lui-même
                p, q = pts[ia], pts[ic]
                dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
                d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
                if d < mn:
                    k = (d - mn) / d * 0.5
                    p[0] += dx * k; p[1] += dy * k; p[2] += dz * k
                    q[0] -= dx * k; q[1] -= dy * k; q[2] -= dz * k
            if lock > 0:                                 # genoux verrouillés tant que les jambes tiennent
                for ia, ib, rest in self.leg_len:
                    p, q = pts[ia], pts[ib]
                    dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
                    d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
                    want = rest if pose is JOINTS else d
                    k = (d - want) / d * 0.5 * lock
                    p[0] += dx * k; p[1] += dy * k; p[2] += dz * k
                    q[0] -= dx * k; q[1] -= dy * k; q[2] -= dz * k
            if it % 2 == 0:                              # charnières : genou vers l'avant, coude vers l'arrière
                f = self.forward()
                for a, b, c, sgn in (('hRl', 'kR', 'fR', 1), ('hLl', 'kL', 'fL', 1),
                                     ('sRa', 'eR', 'wR', -1), ('sLa', 'eL', 'wL', -1)):
                    pa, pb, pc = pts[IDX[a]], pts[IDX[b]], pts[IDX[c]]
                    off = [pb[k] - (pa[k] + pc[k]) * 0.5 for k in (0, 1, 2)]
                    dot = (off[0] * f[0] + off[1] * f[1] + off[2] * f[2]) * sgn
                    if dot < 0:
                        for k in (0, 1, 2):
                            pb[k] -= f[k] * dot * sgn * 0.6
                pn, pp = pts[IDX['neck']], pts[IDX['pel']]
                dn = [pp[k] - pn[k] for k in (0, 1, 2)]
                ln_ = math.sqrt(dn[0] ** 2 + dn[1] ** 2 + dn[2] ** 2) or 1.0
                down = [c / ln_ for c in dn]                 # axe du buste, vers les pieds
                for h, kn, ln in self.thighs:
                    ph, pk = pts[h], pts[kn]
                    v = [pk[k] - ph[k] for k in (0, 1, 2)]
                    dot = v[0] * f[0] + v[1] * f[1] + v[2] * f[2]
                    lim = -0.25 * ln                         # pas trop en arrière (pas de « pont »)
                    if dot < lim:
                        c = (lim - dot) * 0.35
                        for k in (0, 1, 2):
                            pk[k] += f[k] * c
                            ph[k] -= f[k] * c
                    dd = v[0] * down[0] + v[1] * down[1] + v[2] * down[2]
                    lim = -0.15 * ln                         # pas plus de ~100° vers l'avant (pas de chandelle)
                    if dd < lim:
                        c = (lim - dd) * 0.35
                        for k in (0, 1, 2):
                            pk[k] += down[k] * c
                            ph[k] -= down[k] * c
                # le cou ne se renverse pas complètement en arrière
                ph, pn = pts[IDX['head']], pts[IDX['neckh']]
                dot = (ph[0] - pn[0]) * f[0] + (ph[1] - pn[1]) * f[1] + (ph[2] - pn[2]) * f[2]
                if dot < -0.45 * self.neck_len:
                    c = (-0.45 * self.neck_len - dot) * 0.5
                    for k in (0, 1, 2):
                        ph[k] += f[k] * c
            for i, p in enumerate(pts):                  # sol et murs
                self._collide(p, self.rad[i], wm, floor_at)
        if self.gun:
            self._gun_step(g, wm, floor_at)

    @staticmethod
    def _pull(p, tg, k):
        p[0] += (tg[0] - p[0]) * k
        p[1] += (tg[1] - p[1]) * k
        p[2] += (tg[2] - p[2]) * k

    @staticmethod
    def _collide(p, r, wm, floor_at, bounce=0.1, friction=0.35):
        if (int(p[0]), int(p[1])) in wm:
            if (int(p[3]), int(p[1])) not in wm:
                p[0] = p[3]
            elif (int(p[0]), int(p[4])) not in wm:
                p[1] = p[4]
            else:
                p[0], p[1] = p[3], p[4]
        fz = floor_at(p[0], p[1]) + r
        if p[2] < fz:
            vz = p[2] - p[5]
            p[2] = fz
            p[5] = fz + vz * bounce
            p[3] = p[0] - (p[0] - p[3]) * friction       # frottement au sol
            p[4] = p[1] - (p[1] - p[4]) * friction

    def _gun_step(self, g, wm, floor_at):
        a, b, gl = self.gun
        for p in (a, b):
            vx, vy, vz = p[0] - p[3], p[1] - p[4], p[2] - p[5]
            p[3], p[4], p[5] = p[0], p[1], p[2]
            p[0] += vx * 0.997
            p[1] += vy * 0.997
            p[2] += vz * 0.997 - g
        for _ in range(3):
            dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
            k = (d - gl) / d * 0.5
            a[0] += dx * k; a[1] += dy * k; a[2] += dz * k
            b[0] -= dx * k; b[1] -= dy * k; b[2] -= dz * k
            self._collide(a, 0.015, wm, floor_at, 0.3, 0.5)
            self._collide(b, 0.015, wm, floor_at, 0.3, 0.5)

    # ---------------------------------------------------------------- image par image
    def update(self, now):
        t = now - self.t0
        if t > LIFE or (self.style == 'vaporize' and t > 1500):
            self.dead = True
            return
        if not self.asleep:
            self._events(t)
            self.acc += min(0.05, self.game.delta_time / 1000)
            before = [p[:3] for p in self.pts[::3]]
            while self.acc >= STEP:
                self.acc -= STEP
                self._step(t)
            moved = max(abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2])
                        for p, q in zip(self.pts[::3], before))
            self.still = self.still + 1 if moved < 0.0006 else 0
            if self.still > 40 and t > 1800:
                self.asleep = True
        self._effects(t)
        self.alpha = 255 if t < LIFE - 1000 else int(255 * (LIFE - t) / 1000)
        if self.style == 'vaporize' and t > 900:
            self.alpha = int(255 * max(0.0, 1 - (t - 900) / 550))
        self.draw(t)

    def _effects(self, t):
        g = self.game
        r = g.object_renderer
        oh = g.object_handler
        cx, cy, cz = self.center()
        fz = g.map.floor_at(cx, cy)
        if self.style == 'blown':                        # traînée de sang en glissant
            for k in (1, 2, 3):
                if self._once(('trail', k), t > 170 * k):
                    oh.add_stain(cx, cy, 0.35)
        if self.style == 'vaporize':
            n = int(t // 100)
            if 250 < t < 1450 and self._once(('ash', n)):
                r.spawn_smoke(cx, cy, cz + 0.05, 2, size=(0.08, 0.16), life=(700, 1300),
                              color=(40, 38, 36), rise=0.0009, spread=0.12)
                r.spawn_sparks(cx, cy, cz + 0.1, random.uniform(0, math.tau))
            if self._once('scorch', t > 1100):
                from sprite_object import BloodPool, proc_image
                pool = BloodPool(g, (cx, cy), size=1.2, grow=False, seed=99)
                pool.image = proc_image('make_blood_pool', 99, 220, 60, (25, 22, 18))
                oh.sprite_list.insert(0, pool)
            return
        if self.style != 'gib' and self._once('land', cz < fz + 0.12 and t > 250):
            r.spawn_smoke(cx, cy, fz + 0.04, 3, size=(0.1, 0.2), life=(500, 900), color=(120, 115, 105),
                          rise=0.0002, spread=0.2)
        if self.style != 'gib' and self._once('pool', self.asleep or t > 2200):
            from sprite_object import BloodPool
            oh.sprite_list.insert(0, BloodPool(g, (cx, cy), size=1.3))

    # ---------------------------------------------------------------- dessin
    def draw(self, t):
        g = self.game
        p = g.player
        cx, cy, cz = self.center()
        if math.hypot(cx - p.x, cy - p.y) > 24:
            return
        tint = None
        if self.style == 'vaporize':
            u = min(1.0, t / 420)
            glow = u if t < 420 else max(0.0, 1 - (t - 420) / 700)
            char = 0.3 * u if t < 420 else min(1.0, 0.3 + (t - 420) / 700)
            tint = (glow, char)
        from fx3d import shadow
        shadow(g, cx, cy, 0.3, int(90 * self.alpha / 255))
        gun = (self.weapon, self.gun[0][:3], self.gun[1][:3]) if self.gun else None
        render_body(g, self.pts, self.forward(), self.color, gun, self.alpha, tint)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


# =============================================================================
#  DESSIN D'UN CORPS (vivant ou mort) : chaque membre étiré entre ses articulations
# =============================================================================
def shade_at(game, x, y):
    """Lumière de la case + brume, comme les sprites : (multiplication, ajout)."""
    rc = game.raycasting
    d = math.hypot(x - game.player.x, y - game.player.y)
    fog = rc.fog_factor(d)
    lr, lg, lb = game.map.light_at(int(x), int(y), rc.fire_flicker)
    boost = rc.flash
    if game.player.flashlight:
        boost += max(0.0, 1.15 - d / 9.0) * 0.6
    k = (1 - fog) * 255 * rc.light_mult
    q = 16                                               # paliers : moins de variations inutiles
    mult = (min(255, int((lr + boost) * k) // q * q), min(255, int((lg + boost) * k) // q * q),
            min(255, int((lb + boost * 0.85) * k) // q * q))
    fc = rc.fog_color
    add = (int(fc[0] * fog) // q * q, int(fc[1] * fog) // q * q, int(fc[2] * fog) // q * q)
    return mult, add


FX_TINT = {'shield': ((255, 255, 255), (40, 90, 170)), 'rage': ((255, 255, 255), (90, 10, 0)),
           'ghost': ((120, 110, 160), (0, 0, 0))}


def render_body(game, pts, f, color, gun=None, alpha=255, tint=None, fx=None, depth_bias=0.0):
    """Dessine le corps (liste de points 3D rangés comme NAMES) vu par le joueur.
    f : vecteur « avant » du buste. gun : (arme, (x, y, z) crosse, (x, y, z) bouche du canon).
    Renvoie le rectangle écran qui englobe le corps (ou None s'il n'est pas visible)."""
    from fx3d import project
    p = game.player
    cam = (p.x, p.y, game.raycasting.eye)
    tex = textures(color)
    pel = pts[IDX['pel']]
    mult, add = shade_at(game, pel[0], pel[1])
    if fx in FX_TINT:
        m2, a2 = FX_TINT[fx]
        mult = tuple(a * b // 255 for a, b in zip(mult, m2))
        add = tuple(min(255, a + b) for a, b in zip(add, a2))
        if fx == 'ghost':
            alpha = min(alpha, 90)
    rect = None
    for name, a, b, ea, eb in PARTS:
        pa, pb = pts[IDX[a]], pts[IDX[b]]
        mx, my, mz = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2
        vx, vy, vz = cam[0] - mx, cam[1] - my, cam[2] - mz
        n = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
        facing = (f[0] * vx + f[1] * vy + f[2] * vz) / n     # > 0 : on voit l'avant du corps
        flip = False
        if name == 'head' and abs(facing) < 0.45:
            img, width = tex[('head', 's')]
            A = project(game, mx, my, mz)
            B = project(game, mx + f[0] * 0.1, my + f[1] * 0.1, mz + f[2] * 0.1)
            if A and B:
                flip = _side_flip(game, pa, pb, A, B)
        else:
            img, width = tex[(name, 'f' if facing >= 0 else 'b')]
            if name == 'torso':
                width *= max(0.5, min(1.0, abs(facing) * 1.3 + 0.25))   # de côté le buste est moins large
        dx, dy, dz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
        A3 = (pa[0] - dx * ea, pa[1] - dy * ea, pa[2] - dz * ea)
        B3 = (pb[0] + dx * eb, pb[1] + dy * eb, pb[2] + dz * eb)
        r = _quad(game, img, A3, B3, width, flip, mult, add, tint, alpha, depth_bias)
        rect = _union(rect, r)
    if gun:                                              # l'arme ne compte pas dans la zone touchable
        draw_gun(game, gun[0], gun[1], gun[2], mult, add, alpha, depth_bias)
    return rect


def draw_gun(game, weapon, a3, b3, mult, add, alpha=255, depth_bias=0.0):
    """L'arme en 3D : son profil étiré le long du canon. Pointée vers nous, le profil s'efface et on voit
    l'arme de face : le canon (avec son trou noir) au-dessus du corps de l'arme."""
    from fx3d import project
    img = gun_texture(weapon)
    gl = math.sqrt(sum((b3[i] - a3[i]) ** 2 for i in range(3))) or 1e-6
    w = img.get_height() / img.get_width() * gl
    A, B = project(game, *a3), project(game, *b3)
    if not A or not B:
        return None
    depth = (A[2] + B[2]) * 0.5
    k = rcmod.SCREEN_DIST / max(0.18, depth)
    q = math.hypot(B[0] - A[0], B[1] - A[1]) / max(1.0, gl * k)          # 1 = vue de profil, 0 = dans l'axe
    a_prof = int(alpha * min(1.0, max(0.0, (q - 0.12) / 0.3)))
    r = None
    if a_prof > 8:
        r = _quad(game, img, a3, b3, w, False, mult, add, None, a_prof, depth_bias - 0.004, along_x=True)
    if q < 0.42 and B[2] < A[2] and weapon != 'couteau':           # canon tourné vers nous
        hgt = max(3, int(w * k * 0.6))
        wid = max(3, int(w * k * 0.32))
        cap = pg.Surface((wid + 2, hgt + 2), pg.SRCALPHA)
        sh = lambda c: tuple(max(0, min(255, int(v * m / 255) + ad)) for v, m, ad in zip(c, mult, add))
        a = int(alpha * min(1.0, (0.42 - q) / 0.2))
        pg.draw.rect(cap, (*sh((34, 34, 38)), a), (1, 1, wid, hgt), border_radius=max(1, wid // 3))
        pg.draw.rect(cap, (*sh((70, 70, 76)), a), (1, 1, wid, hgt), 1, border_radius=max(1, wid // 3))
        rr = max(1, wid // 3)
        pg.draw.circle(cap, (*sh((80, 80, 86)), a), (wid // 2 + 1, rr + 2), rr + 1)
        pg.draw.circle(cap, (0, 0, 0, a), (wid // 2 + 1, rr + 2), max(1, rr - 1))
        pos = (int(B[0] - wid / 2), int(B[1] - rr - 2))
        game.raycasting.objects_to_render.append((B[2] + depth_bias - 0.006, cap, pos, 1))
        r = _union(r, (pos[0], pos[1], wid, hgt))
    return r


def _union(r, s):
    if s is None:
        return r
    if r is None:
        return s
    x0, y0 = min(r[0], s[0]), min(r[1], s[1])
    x1, y1 = max(r[0] + r[2], s[0] + s[2]), max(r[1] + r[3], s[1] + s[3])
    return (x0, y0, x1 - x0, y1 - y0)


def _side_flip(g, pa, pb, A, B):
    """Vrai si le visage (vu de profil) doit regarder vers la droite de l'image."""
    from fx3d import project
    P = project(g, *pa[:3])
    Q = project(g, *pb[:3])
    if not P or not Q:
        return False
    ax, ay = Q[0] - P[0], Q[1] - P[1]                  # axe tête -> cou à l'écran
    fx, fy = B[0] - A[0], B[1] - A[1]                  # avant du corps à l'écran
    return ax * fy - ay * fx < 0


def _quad(g, img, A3, B3, width, flip, mult, add, tint, alpha, depth_bias=0.0, along_x=False):
    """Étire l'image entre deux points 3D projetés (l'axe du membre), face à la caméra.
    Renvoie le rectangle dessiné à l'écran."""
    from fx3d import project
    A = project(g, *A3)
    B = project(g, *B3)
    if not A or not B:
        return None
    depth = (A[2] + B[2]) * 0.5
    if depth < 0.18:
        return None
    k = rcmod.SCREEN_DIST / depth
    wpx = width * k
    vx, vy = B[0] - A[0], B[1] - A[1]
    L = math.hypot(vx, vy)
    if wpx < 1 or wpx > HEIGHT * 2 or L > HEIGHT * 3:
        return None
    mxs, mys = (A[0] + B[0]) * 0.5, (A[1] + B[1]) * 0.5
    if mxs < -L - wpx or mxs > WIDTH + L + wpx:
        return None
    if along_x:                                          # arme : dessinée canon vers la droite
        size = (max(2, int(max(L, wpx * 0.8))), max(1, int(wpx)))
        s = pg.transform.smoothscale(img, size)
        if vx < 0:
            s = pg.transform.flip(s, False, True)        # la poignée reste en bas
        ang = -math.degrees(math.atan2(vy, vx))
    else:
        size = (max(1, int(wpx)), max(2, int(max(L, wpx * 0.45))))
        s = pg.transform.smoothscale(img, size) if size[0] * size[1] < 90000 else pg.transform.scale(img, size)
        if flip:
            s = pg.transform.flip(s, True, False)
        ang = math.degrees(math.atan2(vx, vy))
    if tint:
        glow, char = tint
        if char > 0:
            m = int(255 * (1 - 0.82 * char))
            s.fill((m, int(m * 0.92), int(m * 0.86)), special_flags=pg.BLEND_RGB_MULT)
        if glow > 0:
            s.fill((int(70 * glow), int(150 * glow), int(255 * glow)), special_flags=pg.BLEND_RGB_ADD)
    if mult != (255, 255, 255):
        s.fill(mult, special_flags=pg.BLEND_RGB_MULT)
    if add != (0, 0, 0):
        s.fill(add, special_flags=pg.BLEND_RGB_ADD)
    if alpha < 255:
        s.fill((255, 255, 255, alpha), special_flags=pg.BLEND_RGBA_MULT)
    if abs(ang) > 0.5:
        s = pg.transform.rotate(s, ang)
    w, h = s.get_size()
    pos = (int(mxs - w / 2), int(mys - h / 2))
    g.raycasting.objects_to_render.append((depth + depth_bias, s, pos, 1))
    return (pos[0], pos[1], w, h)


# =============================================================================
#  GESTION DES CORPS
# =============================================================================
def spawn(game, x, y, facing, color, weapon, style, away, pose=None, gun=None, vel=(0.0, 0.0)):
    body = Ragdoll(game, x, y, facing, color, weapon, style, away, pose, gun, vel)
    BODIES.append(body)
    while len(BODIES) > MAX_BODIES:
        BODIES.pop(0)
    return body


def update_all(game):
    now = pg.time.get_ticks()
    for b in list(BODIES):
        if b.dead:
            BODIES.remove(b)
        else:
            b.update(now)


def clear():
    BODIES.clear()
