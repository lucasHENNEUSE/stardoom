"""Soldat vivant en 3D : squelette animé (marche, respiration, visée, recul, sursaut) et arme en main.

Le même squelette et les mêmes morceaux d'image que le pantin de mort (ragdoll.py) : à la mort, le
pantin repart exactement de la pose du soldat.

Tenue des armes :
- fusils (pompe, assaut, plasma, précision) : crosse à l'épaule droite, joue contre la crosse, main
  gauche sur le garde-main, buste de trois-quarts, canon droit devant ;
- pistolet : à deux mains, bras tendus droit devant, à hauteur des yeux ;
- couteau : tenu devant soi, lame en avant, l'autre main en garde ; coup d'estoc quand il frappe.
"""
import math

from ragdoll import JOINTS, NAMES, IDX, H

RIFLES = ('shotgun', 'mitrailleur', 'plasma', 'sniper')


def _len(a, b):
    p, q = JOINTS[a], JOINTS[b]
    return math.sqrt(sum((p[i] - q[i]) ** 2 for i in range(3))) * H


L_UA, L_FA = _len('sR', 'eR'), _len('eR', 'wR')
L_TH, L_SH = _len('hR', 'kR'), _len('kR', 'fR')


def _ik(a, t, l1, l2, hint):
    """Deux os (cuisse-tibia, bras-avant-bras) de a vers la cible t ; hint : sens où plie l'articulation.
    Renvoie (articulation du milieu, extrémité atteinte)."""
    dx, dy, dz = t[0] - a[0], t[1] - a[1], t[2] - a[2]
    d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
    dmax = (l1 + l2) * 0.999
    if d > dmax:                                     # trop loin : bras / jambe tendu vers la cible
        k = dmax / d
        dx, dy, dz, d = dx * k, dy * k, dz * k, dmax
    ux, uy, uz = dx / d, dy / d, dz / d
    x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - x * x))
    dot = hint[0] * ux + hint[1] * uy + hint[2] * uz
    bx, by, bz = hint[0] - ux * dot, hint[1] - uy * dot, hint[2] - uz * dot
    n = math.sqrt(bx * bx + by * by + bz * bz) or 1e-6
    mid = (a[0] + ux * x + bx / n * h, a[1] + uy * x + by / n * h, a[2] + uz * x + bz / n * h)
    end = (a[0] + dx, a[1] + dy, a[2] + dz)
    return mid, end


def _add(p, v, k=1.0):
    return (p[0] + v[0] * k, p[1] + v[1] * k, p[2] + v[2] * k)


def _dist(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


class Soldier3D:
    """Calcule la pose 3D d'un combattant à chaque image."""

    def __init__(self):
        self.prev = None
        self.move = 0.0                      # 0 = immobile, 1 = court (lissé)
        self.dir = (0.0, 1.0)                # sens du déplacement dans le repère du corps (droite, avant)
        self.vel = (0.0, 0.0)                # vitesse dans le monde (cases/s)
        self.twist = 0.0
        self.pts = None
        self.gun = None
        self.muzzle = None
        self.fwd = (1.0, 0.0, 0.0)

    def pose(self, x, y, fz, a, weapon, moving, run, now, dt, fire_age=-1, hit_age=-1, seed=0):
        """Remplit self.pts (points 3D rangés comme NAMES), self.gun (crosse, bouche) et self.muzzle."""
        dt = max(1, dt)
        F = (math.cos(a), math.sin(a), 0.0)
        R = (-F[1], F[0], 0.0)
        U = (0.0, 0.0, 1.0)
        # --- déplacement : vitesse et sens, dans le repère du corps
        if self.prev is not None and math.hypot(x - self.prev[0], y - self.prev[1]) > 1.0:
            self.prev = None                         # téléporté (réapparition) : pas d'élan
            self.vel = (0.0, 0.0)
        if self.prev is not None:
            vx, vy = (x - self.prev[0]) / dt * 1000, (y - self.prev[1]) / dt * 1000
            k = min(1.0, dt * 0.012)
            self.vel = (self.vel[0] + (vx - self.vel[0]) * k, self.vel[1] + (vy - self.vel[1]) * k)
        self.prev = (x, y)
        sp = math.hypot(*self.vel)
        target = 1.0 if (moving or sp > 0.4) else 0.0
        self.move += (target - self.move) * min(1.0, dt * 0.01)
        m = self.move
        if sp > 0.2:
            lr = (self.vel[0] * R[0] + self.vel[1] * R[1]) / sp
            lf = (self.vel[0] * F[0] + self.vel[1] * F[1]) / sp
            k = min(1.0, dt * 0.01)
            self.dir = (self.dir[0] + (lr - self.dir[0]) * k, self.dir[1] + (lf - self.dir[1]) * k)
        n = math.hypot(*self.dir) or 1.0
        mr, mf = self.dir[0] / n, self.dir[1] / n

        def P(r, f, z):                              # repère du corps -> monde
            return (x + (R[0] * r + F[0] * f) * H, y + (R[1] * r + F[1] * f) * H, fz + z * H)

        def rot(r, f, ang):                          # rotation autour de la verticale
            c, s = math.cos(ang), math.sin(ang)
            return r * c - f * s, r * s + f * c

        ph = run * math.tau / 4 + seed
        t = now * 0.001 + seed
        rifle = weapon in RIFLES
        knife = weapon == 'couteau'
        # --- recul / coup / sursaut
        rec = math.exp(-fire_age / 70) if 0 <= fire_age < 400 else 0.0
        stab = math.sin(math.pi * min(1.0, fire_age / 260)) if knife and 0 <= fire_age < 260 else 0.0
        flinch = math.sin(math.pi * min(1.0, hit_age / 240)) if 0 <= hit_age < 240 else 0.0
        # --- bassin et jambes
        stride = 0.21 * m
        bob = 0.022 * m * (1 - abs(math.sin(ph)))
        crouch = 0.025 if rifle else 0.012                     # genoux un peu fléchis, en position de tir
        pel_z = 0.50 - crouch - 0.025 * m + bob - 0.02 * flinch + 0.004 * math.sin(t * 2.1)
        sway = 0.012 * m * math.sin(ph) + 0.006 * (1 - m) * math.sin(t * 0.9)
        lean = 0.03 + 0.06 * m * max(0.0, mf) + (0.03 if rifle else 0.0) - 0.07 * flinch
        twist_t = (-0.42 if rifle else -0.18 if knife else -0.05) + 0.06 * m * math.sin(ph)
        self.twist += (twist_t - self.twist) * min(1.0, dt * 0.01)
        tw = self.twist
        pel = P(sway, -0.02 * flinch, pel_z)
        hip_r = rot(0.08, 0.0, tw * 0.4)
        hR = _add(pel, R, hip_r[0] * H); hR = _add(hR, F, hip_r[1] * H); hR = (hR[0], hR[1], hR[2] - 0.03 * H)
        hL = _add(pel, R, -hip_r[0] * H); hL = _add(hL, F, -hip_r[1] * H); hL = (hL[0], hL[1], hL[2] - 0.03 * H)
        feet = {}
        for side, hip, off in ((1, hR, 0.0), (-1, hL, math.pi)):
            p = ph + off
            stance_f = (-0.05 if side > 0 else 0.07) if rifle else (0.0 if side > 0 else 0.03)
            fr = side * 0.095 + mr * math.sin(p) * stride
            ff = stance_f * (1 - m) + mf * math.sin(p) * stride
            lift = max(0.0, math.cos(p)) * 0.1 * m
            tgt = P(fr, ff, 0.03 + lift)
            hint = _add(F, U, 0.15)
            knee, foot = _ik(hip, tgt, L_TH, L_SH, hint)
            feet[side] = (knee, foot)
        # --- buste, épaules, tête
        neck = _add(pel, U, 0.30 * H)
        neck = _add(neck, F, lean * H)
        neck = _add(neck, R, -sway * 0.5 * H)
        neck = (neck[0], neck[1], neck[2] + 0.005 * H * math.sin(t * 2.1))       # respiration
        sh_r = rot(0.15, 0.0, tw)
        sR = (neck[0] + (R[0] * sh_r[0] + F[0] * sh_r[1]) * H, neck[1] + (R[1] * sh_r[0] + F[1] * sh_r[1]) * H,
              neck[2] - 0.03 * H)
        sL = (neck[0] - (R[0] * sh_r[0] + F[0] * sh_r[1]) * H, neck[1] - (R[1] * sh_r[0] + F[1] * sh_r[1]) * H,
              neck[2] - 0.03 * H)
        head = _add(neck, U, 0.15 * H)
        if rifle:                                    # la joue se pose sur la crosse
            head = _add(head, R, 0.025 * H)
            head = _add(head, F, 0.02 * H)
            head = (head[0], head[1], head[2] - 0.012 * H)
        else:
            head = _add(head, F, 0.012 * H)
        # --- arme et mains
        bobz = 0.012 * m * math.sin(2 * ph)
        swing = 0.015 * m * math.sin(ph)
        aim = _add(_add(F, R, swing), U, bobz - 0.012 * flinch)
        na = math.sqrt(sum(c * c for c in aim))
        aim = tuple(c / na for c in aim)
        from soldier import GUN_LEN
        gl = GUN_LEN.get(weapon, 0.6) * 0.5 * H * (1.5 if knife else 1.0)
        kick_up = 0.0
        if rifle:
            rear = _add(sR, F, 0.03 * H)
            rear = _add(rear, R, -0.045 * H)
            rear = (rear[0], rear[1], rear[2] - 0.03 * H)
            rear = _add(rear, aim, -0.035 * H * rec)
            kick_up = 0.05 * rec * (1.6 if weapon in ('shotgun', 'sniper') else 1.0)
            gdir = _add(aim, U, kick_up)
            g2 = math.sqrt(sum(c * c for c in gdir))
            gdir = tuple(c / g2 for c in gdir)
            muzzle = _add(rear, gdir, gl)
            handR = _add(rear, gdir, gl * 0.27)
            handR = (handR[0], handR[1], handR[2] - 0.035 * H)
            u = 0.62
            while u > 0.35:                          # main gauche sur le garde-main, aussi loin qu'elle va
                handL = _add(rear, gdir, gl * u)
                handL = (handL[0], handL[1], handL[2] - 0.022 * H)
                if _dist(sL, handL) < (L_UA + L_FA) * 0.97:
                    break
                u -= 0.04
        elif knife:
            handR = P(0.11, 0.24 + 0.2 * stab, 0.6 + 0.04 * stab)
            handR = _add(handR, R, sway * H)
            gdir = _add(aim, U, 0.25 - 0.2 * stab)
            g2 = math.sqrt(sum(c * c for c in gdir))
            gdir = tuple(c / g2 for c in gdir)
            rear = _add(handR, gdir, -0.035 * H)
            muzzle = _add(rear, gdir, gl)
            handL = P(-0.07, 0.2 - 0.06 * stab, 0.68)
        else:                                        # pistolet à deux mains, bras tendus
            grip = P(0.02, 0.31 - 0.03 * rec, 0.735)
            grip = _add(grip, R, swing * H)
            grip = (grip[0], grip[1], grip[2] + bobz * H)
            kick_up = 0.12 * rec
            gdir = _add(aim, U, kick_up)
            g2 = math.sqrt(sum(c * c for c in gdir))
            gdir = tuple(c / g2 for c in gdir)
            rear = _add(grip, gdir, -gl * 0.3)
            rear = (rear[0], rear[1], rear[2] + 0.03 * H)
            muzzle = _add(rear, gdir, gl)
            handR = _add(grip, R, 0.012 * H)
            handL = _add(grip, R, -0.012 * H)
        elbow_hint_R = (R[0] * 0.8 - F[0] * 0.1, R[1] * 0.8 - F[1] * 0.1, -1.0)
        elbow_hint_L = (-R[0] * 0.8 - F[0] * 0.1, -R[1] * 0.8 - F[1] * 0.1, -1.0)    # coudes vers le bas
        if rifle:                                    # coude droit levé, coude gauche sous le fusil
            elbow_hint_R = (R[0] * 1.0, R[1] * 1.0, -0.35)
            elbow_hint_L = (-R[0] * 0.25, -R[1] * 0.25, -1.0)
        eR, wR = _ik(sR, handR, L_UA, L_FA, elbow_hint_R)
        eL, wL = _ik(sL, handL, L_UA, L_FA, elbow_hint_L)
        # --- remplissage
        pts = [None] * len(NAMES)
        put = lambda n, v: pts.__setitem__(IDX[n], v)
        put('head', head); put('neck', neck); put('neckh', neck)
        put('sR', sR); put('sL', sL); put('sRa', sR); put('sLa', sL)
        put('eR', eR); put('eL', eL); put('wR', wR); put('wL', wL)
        put('pel', pel); put('hR', hR); put('hL', hL); put('hRl', hR); put('hLl', hL)
        put('kR', feet[1][0]); put('fR', feet[1][1]); put('kL', feet[-1][0]); put('fL', feet[-1][1])
        self.pts = pts
        self.gun = (rear, muzzle)
        self.muzzle = muzzle
        c, s = math.cos(tw), math.sin(tw)                # le buste est tourné de trois-quarts
        self.fwd = (F[0] * c - R[0] * s, F[1] * c - R[1] * s, 0.0)
        return pts
