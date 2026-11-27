"""Cinématiques d'arrivée dans chaque niveau, jouées dans le moteur du jeu.

Chaque niveau a SA mise en scène, avec son propre langage d'image, et on y voit toujours le soldat
(ses vraies images, 8 directions, animé : repos, course, tir, sursaut) :

  1   colonie        CAMERA DE SURVEILLANCE : il entre dans le champ, remarque la caméra, tire dedans
  10  surface        SURVOL : la caméra descend du ciel en feu jusqu'à lui ; il sprinte sous les explosions
  20  Thalassa       SOUS L'EAU : image qui ondule, bulles ; il tombe de l'écoutille au ralenti
  21  laboratoires   COURT-CIRCUIT : les néons claquent, il crève une canalisation qui crache sa vapeur
  22  le nid         VISION THERMIQUE : c'est la créature qui le traque... il se retourne et tire sur nous
  30  Kepler         ARMURERIE : la caméra tourne autour de lui, fiches holographiques, tir d'essai
  31  Hadès          BLIZZARD : sa silhouette sort du blanc, gros plan sur la buée, la glace craque
  32  vaisseau       LE VAISSEAU RESPIRE : le couloir se dilate comme un poumon, il tire sur une ombre
  60  dunes de sel   MIRAGE : air qui tremble, soleil aveuglant, panoramique jusqu'à lui et la jeep
  70  Léviathan      APESANTEUR : vu à travers une visière ; il descend en flottant, les bottes claquent
  80  asile          1931 : film muet, sépia, cartons ; une comptine, il se retourne... personne
  81  étage damné    NOIR TOTAL : seuls ses tirs éclairent, et il n'est jamais au même endroit
  90  la ruche       LE COEUR : la ruche bat, l'image se dédouble, il arrose les ténèbres
  100 l'antre        RALENTI : marche du héros vers la caméra, le Dévoreur rugit, le temps reprend

ENTREE / ECHAP : passer. Le joueur reprend la main là où le soldat s'est arrêté.
"""
import math
import random

import numpy as np
import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES

GUNS = ('pistolet', 'shotgun', 'plasma', 'mitrailleur', 'sniper')


def _ease(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def _lerp(a, b, k):
    return a + (b - a) * k


def _seg(t, t0, t1):
    return _ease((t - t0) / max(1, t1 - t0))


def _wrap(a):
    return (a + math.pi) % math.tau - math.pi


# =============================================================================
#  LE SOLDAT : ses vraies images, avec une vraie marche (jambes qui basculent depuis la hanche,
#  genou qui plie) et une pose « arme épaulée » (bras tendus vers l'avant)
# =============================================================================
_CINE = {}
WALK_N = 8


def _blit_rot(dst, img, pivot, dest, angle):
    """Colle img tournée de `angle` degrés (sens direct) autour de son point `pivot`, posé sur `dest`."""
    w, h = img.get_size()
    v = pg.math.Vector2(pivot[0] - w / 2, pivot[1] - h / 2).rotate(-angle)
    r = pg.transform.rotate(img, angle)
    dst.blit(r, (dest[0] - v.x - r.get_width() / 2, dest[1] - v.y - r.get_height() / 2))


def _legs_side(ph, face_dir, amp=27.0):
    """Jambes de profil : la jambe du fond (plus sombre) et celle de devant, en opposition de phase."""
    def fn(s, legs, y0, x0):
        lw, lh = legs.get_size()
        kh = int(lh * 0.5)
        thigh, shin = legs.subsurface((0, 0, lw, kh)), legs.subsurface((0, kh - 2, lw, lh - kh + 2))
        dark_t, dark_s = thigh.copy(), shin.copy()
        for d in (dark_t, dark_s):
            d.fill((120, 120, 120, 255), special_flags=pg.BLEND_RGBA_MULT)
        hip = (x0 + lw / 2, y0 + 3)
        for (t_img, s_img), phase in (((dark_t, dark_s), ph + math.pi), ((thigh, shin), ph)):
            th = amp * math.sin(phase) * face_dir                    # la cuisse bascule d'avant en arrière
            bend = max(0.0, -math.sin(phase + 0.9)) * 48             # le genou plie quand la jambe revient
            sh = th - bend * face_dir
            knee = pg.math.Vector2(0, kh - 3).rotate(-th) + hip
            _blit_rot(s, t_img, (lw / 2, 3), hip, th)
            _blit_rot(s, s_img, (lw / 2, 2), knee, sh)
    return fn


def _legs_front(ph, face_dir):
    """Jambes de face / de dos / de trois-quarts : chaque jambe se plie et se lève à son tour."""
    def fn(s, legs, y0, x0):
        lw, lh = legs.get_size()
        half = lw // 2
        for i, (xx, w) in enumerate(((0, half), (half, lw - half))):
            phase = ph + (0 if i == 0 else math.pi)
            up = max(0.0, math.sin(phase))
            part = legs.subsurface((xx, 0, w, lh))
            hgt = max(4, int(lh * (1 - 0.3 * up)))                    # genou plié : la jambe raccourcit
            part = pg.transform.smoothscale(part, (w, hgt))
            lift = int(lh * 0.07 * up)                                # le pied quitte le sol
            ang = (math.sin(phase) * 14 * face_dir) if face_dir else 0
            if ang:
                _blit_rot(s, part, (w / 2, 0), (x0 + xx + w / 2, y0 - lift), ang)
            else:
                s.blit(part, (x0 + xx, y0 - lift))
    return fn


def _cine_set(S, back, body, front, kind, face_dir, pistol=None):
    w, h = body.get_size()
    hip = int(h * 0.58)
    side = kind == 'profil'

    def still(s, legs, y, x):
        s.blit(legs, (x, y))
    aim_dy, aim_ang = -int(h * 0.055), (8 * face_dir if face_dir else 0)
    out = {'idle': [], 'walk': [], 'aimwalk': []}
    for i in range(4):
        k = math.sin(i * math.pi / 2)
        out['idle'].append(S._compose(back, body, front, still, k * 0.9, int(round(1 + k * 1.2)), hip,
                                      gun_dy=int(round(-k)), gun_ang=-k * 0.8))
    for i in range(WALK_N):
        ph = i * math.tau / WALK_N
        legs = _legs_side(ph, face_dir) if side else _legs_front(ph, face_dir)
        bob = int(abs(math.sin(ph)) * h * 0.035)
        lean = (-5 * face_dir) if side else (-2 * face_dir)
        sway = 0 if side else int(round(math.sin(ph) * w * 0.025))
        ang = lean + math.sin(ph) * (1.5 if side else 3.0)
        if pistol is not None:                                       # pistolet à la main, bras qui balancent
            pb, pm, pf = pistol(math.sin(ph))
            out['walk'].append(S._compose(pb, pm, pf, legs, ang, bob, hip, dx=sway))
        else:
            out['walk'].append(S._compose(back, body, front, legs, ang, bob, hip, gun_dy=int(round(math.cos(2 * ph) * 2)),
                                          gun_ang=math.sin(ph) * 2.0, dx=sway))
        out['aimwalk'].append(S._compose(back, body, front, legs, lean * 0.6, bob, hip, gun_dy=aim_dy,
                                         gun_ang=aim_ang, dx=sway))
    out['aim'] = S._compose(back, body, front, still, 0, 1, hip, gun_dy=aim_dy, gun_ang=aim_ang)
    out['fire'] = S._compose(back, body, front, still, 3 * face_dir, 1, hip, gun_dy=aim_dy - 3,
                             gun_ang=aim_ang + (6 * face_dir if face_dir else 0), dx=-2 * face_dir)
    out['hit'] = S._compose(back, body, front, still, 8 * (face_dir or 1), -2, hip, gun_dy=3, gun_ang=-5 * (face_dir or 1))
    out['face_dir'] = face_dir
    out['aim_dy'] = aim_dy
    return out


def cinema_frames(color, weapon):
    """8 directions x {repos, marche, marche arme épaulée, visée, tir, touché} pour la couleur / l'arme."""
    key = (color, weapon)
    if key in _CINE:
        return _CINE[key]
    import soldier as S
    from playerskin import player_views
    views = player_views(color)
    wname = weapon if weapon in S.GUN_LEN else 'pistolet'
    gun = S.gun_side(wname, int(S.FRAME_H * S.GUN_LEN.get(wname, 0.6) * 0.56))
    layout = [('face', False), ('troisquarts', False), ('profil', True), ('profil', True),
              ('dos', False), ('profil', False), ('profil', False), ('troisquarts', True)]
    cache, out, mzs = {}, [], []
    for kind, flip in layout:
        ck = (kind, flip)
        if ck not in cache:
            src = {'face': 0, 'troisquarts': 1, 'profil': 5, 'dos': 4}[kind]
            base = S._scale_h(views[src], S.FRAME_H)
            face_src = S._scale_h(views[0], S.FRAME_H)
            back, body, front, mz = S._hold(base, gun, kind, flip, wname, face_src)
            pistol = None
            if wname == 'pistolet':                                  # mêmes dimensions que les calques de _hold
                ref = back.get_size()

                def pistol(sw, base=base, kind=kind, flip=flip, ref=ref, face_src=face_src):
                    ls = S.hold_pistol_side(base, gun, kind, flip, sw, face_src)
                    W = ls[0].get_width()
                    x0 = (W - ref[0]) // 2
                    return [l.subsurface((x0, 0, ref[0], ref[1])).copy() for l in ls]
            if kind == 'profil':
                fd = 1 if flip else -1
            elif kind == 'troisquarts':
                fd = -1 if flip else 1
            else:
                fd = 0
            fs = _cine_set(S, back, body, front, kind, fd, pistol)
            bw, bh = body.get_size()
            fw, fh = fs['idle'][0].get_size()
            cache[ck] = (fs, ((mz[0] * bw + 6) / fw, (mz[1] * bh + 8 + fs['aim_dy']) / fh))
        out.append(cache[ck][0])
        mzs.append(cache[ck][1])
    res = {'views': out, 'muzzle': mzs}
    if len(_CINE) > 12:
        _CINE.clear()
    _CINE[key] = res
    return res


class Actor:
    SCALE = 0.62

    def __init__(self, game, pos, angle, weapon, color=None):
        from sprite_object import SpriteObject, floor_shift
        self.game = game
        self.x, self.y = pos
        self.a = angle
        self.stride = 0.0
        self.moving = False
        self.aim = False              # arme épaulée, bras tendus
        self.swim = False             # il nage (corps à l'horizontale vu de profil)
        self.z_off = 0.0
        self.fire_t = -99999
        self.hit_t = -99999
        self.breath = False
        self.next_breath = 0
        self.puff_until = 0
        self.hidden = False
        if color:
            self.color = color
        else:
            try:
                self.color = game.options['mp_color'] or 'VERT'
            except (KeyError, TypeError):
                self.color = 'VERT'
        self.set_weapon(weapon)
        img = self.frames['views'][0]['idle'][0]
        self.obj = SpriteObject(game, pos=pos, scale=self.SCALE, shift=floor_shift(self.SCALE), image=img)
        self.base_shift = self.obj.SPRITE_HEIGHT_SHIFT

    def set_weapon(self, w):
        self.weapon = w
        try:
            self.frames = cinema_frames(self.color, w)
        except Exception:
            self.color = 'VERT'
            self.frames = cinema_frames('VERT', w)

    def place(self, x, y, face=None):
        d = math.hypot(x - self.x, y - self.y)
        self.moving = d > 0.0008
        self.stride += d
        if face is not None:
            self.a = face
        elif self.moving:
            self.a = math.atan2(y - self.y, x - self.x)
        self.x, self.y = x, y

    def floor(self):
        return self.game.map.floor_at(self.x, self.y)

    def head(self):
        return self.x, self.y, self.floor() + self.z_off + 0.55

    def muzzle(self):
        a = self.a
        return (self.x + math.cos(a) * 0.3 + math.cos(a + math.pi / 2) * 0.05,
                self.y + math.sin(a) * 0.3 + math.sin(a + math.pi / 2) * 0.05, self.floor() + self.z_off + 0.4)

    def flinch(self):
        self.hit_t = pg.time.get_ticks()

    def fire(self, at=None):
        """Un coup de feu : recul, éclair, traçante jusqu'au mur (ou jusqu'au point `at`), étincelles."""
        from arena import ray_to_wall
        g = self.game
        self.fire_t = pg.time.get_ticks()
        snd = g.sound
        w = self.weapon
        if w == 'plasma':
            s = random.choice(getattr(snd, 'plasma_shots', None) or [snd.shotgun])
        elif w == 'mitrailleur':
            s = random.choice(getattr(snd, 'rifle_shots', None) or [snd.shotgun])
        elif w == 'sniper':
            s = getattr(snd, 'sniper_shot', snd.shotgun)
        elif w == 'pistolet':
            s = snd.tir_pistolet
        else:
            s = snd.shotgun
        ch = s.play() if s else None
        if ch:
            ch.set_volume(snd.sfx_level() * 0.8)
        start = self.muzzle()
        if at is None:
            hx, hy = ray_to_wall(g.map, self.x, self.y, self.a, 20.0)
            end = (hx, hy, start[2] + random.uniform(-0.05, 0.08))
        else:
            end = at
        blue = w == 'plasma'
        g.fx3d.tracer(start, end, (110, 200, 255) if blue else (255, 220, 140), 140 if blue else 100, 2)
        g.fx3d.impact(end[0], end[1], end[2], (150, 200, 255) if blue else (255, 210, 120), 8)
        g.object_renderer.spawn_sparks(end[0], end[1], end[2], self.a + math.pi, blue=blue)
        g.raycasting.flash = max(g.raycasting.flash, 0.4)

    def view(self):
        """Laquelle des 8 images : selon d'où la caméra regarde le soldat (0 = de face)."""
        p = self.game.player
        to_cam = math.atan2(p.y - self.y, p.x - self.x)
        return int(round(_wrap(to_cam - self.a) / (math.tau / 8))) % 8     # (même convention que le jeu)

    def draw(self, now):
        if self.hidden:
            return
        from fx3d import shadow
        g = self.game
        v = self.view()
        fs = self.frames['views'][v]
        firing = now - self.fire_t < 90
        hit = now - self.hit_t < 240
        if hit:
            img = fs['hit']
        elif firing:
            img = fs['fire']
        elif self.moving or self.swim:
            seq = fs['aimwalk'] if self.aim else fs['walk']
            step = 0.22 if self.swim else 0.115                      # (à la nage : battements lents)
            k = self.stride / step if not self.swim else now / 160
            img = seq[int(k) % WALK_N]
        elif self.aim:
            img = fs['aim']
        else:
            img = fs['idle'][(now // 420) % 4]
        if self.swim and fs['face_dir']:                             # de profil : le corps à l'horizontale
            img = pg.transform.rotate(img, -68 * fs['face_dir'])
        o = self.obj
        if o.image is not img:
            o.image = img
            o.IMAGE_WIDTH = img.get_width()
            o.IMAGE_HALF_WIDTH = o.IMAGE_WIDTH // 2
            o.IMAGE_RATIO = o.IMAGE_WIDTH / img.get_height()
        sc = self.SCALE * getattr(self, 'size', 1.0) * (0.62 if self.swim and fs['face_dir'] else 1.0)
        o.SPRITE_SCALE = sc
        o.x, o.y = self.x, self.y
        o.SPRITE_HEIGHT_SHIFT = (0.5 / sc - 0.5) - self.z_off / sc
        o.get_sprite()
        shadow(g, self.x, self.y, 0.24 * max(0.3, 1 - self.z_off), 130)
        if now - self.fire_t < 70 and o.visible and o.screen_rect and not self.swim:      # éclair au bout du canon
            rx, ry, rw, rh = o.screen_rect
            mx, my = self.frames['muzzle'][v]
            r = max(5, int(rh * 0.07))
            surf = pg.Surface((r * 4, r * 4), pg.SRCALPHA)
            core = (170, 220, 255) if self.weapon == 'plasma' else (255, 230, 160)
            pg.draw.circle(surf, (*core, 110), (r * 2, r * 2), r * 2)
            pg.draw.circle(surf, (*core, 230), (r * 2, r * 2), int(r * 1.1))
            pg.draw.circle(surf, (255, 255, 255, 255), (r * 2, r * 2), max(2, r // 2))
            g.raycasting.objects_to_render.append((o.norm_dist - 0.03, surf, (rx + mx * rw - r * 2, ry + my * rh - r * 2)))
        if self.breath:                                             # buée (froid)
            if now > self.next_breath:
                self.next_breath = now + (900 if self.moving else 1250)
                self.puff_until = now + 420
            if now < self.puff_until:
                hx, hy, hz = self.head()
                fx, fy = math.cos(self.a), math.sin(self.a)
                k = 1 - (self.puff_until - now) / 420
                g.object_renderer.spawn_smoke(hx + fx * (0.1 + 0.09 * k), hy + fy * (0.1 + 0.09 * k), hz - 0.05, 1,
                                              size=(0.06, 0.12), life=(1100, 1800), color=(235, 240, 250),
                                              rise=0.0001, spread=0.02)


def duo_colors(game):
    """(couleur du soldat principal, couleur du coéquipier ou None). Le soldat principal est toujours l'hôte,
    pour que les deux joueurs voient la même scène."""
    net = getattr(game, 'net', None)
    try:
        mine = game.options['mp_color'] or 'VERT'
    except (KeyError, TypeError):
        mine = 'VERT'
    if net is None or not net.connected:
        return mine, None
    other = getattr(net, 'remote_color', None) or 'VERT'
    return (mine, other) if net.role == 'host' else (other, mine)


def make_partner(game, main):
    """Le second soldat (coopératif) avec la couleur de l'autre joueur, ou None en solo."""
    main_col, other = duo_colors(game)
    if other is None:
        return None
    main.color = main_col
    main.set_weapon(main.weapon)
    p = Actor(game, (main.x, main.y), main.a, main.weapon, other)
    p.lag = []                                       # il suit le chef avec un petit temps de retard
    return p


def follow(partner, main, now, side=0.75, behind=0.55):
    """Le coéquipier reste à côté du soldat principal (un peu en retrait), fait comme lui, tire juste après lui."""
    if partner is None:
        return
    g = main.game
    partner.lag.append((main.x, main.y, main.a, main.moving))
    if len(partner.lag) > 6:
        partner.lag.pop(0)
    mx, my, ma, mmov = partner.lag[0]
    for sgn in (1, -1):                              # à droite, sinon à gauche, sinon derrière
        tx = mx - math.cos(ma) * behind + math.cos(ma + math.pi / 2) * side * sgn
        ty = my - math.sin(ma) * behind + math.sin(ma + math.pi / 2) * side * sgn
        if not g.map.is_blocked(int(tx), int(ty)):
            break
    else:
        tx, ty = mx - math.cos(ma) * 0.9, my - math.sin(ma) * 0.9
    if g.map.is_blocked(int(tx), int(ty)):
        tx, ty = mx, my
    d = math.hypot(tx - partner.x, ty - partner.y)
    if d > 2.5:                                      # (changement de lieu : il est téléporté avec le chef)
        partner.x, partner.y = tx, ty
    partner.place(partner.x + (tx - partner.x) * 0.35, partner.y + (ty - partner.y) * 0.35)
    partner.moving = mmov or d > 0.05
    if not partner.moving:
        partner.a = ma
    for k in ('hidden', 'swim', 'z_off', 'size', 'aim', 'breath'):
        if hasattr(main, k):
            setattr(partner, k, getattr(main, k))
    cam = g.player
    if math.hypot(partner.x - cam.x, partner.y - cam.y) < 1.0:      # collé à la caméra : énorme, on le cache
        partner.hidden = True
    if partner.weapon != main.weapon:
        partner.set_weapon(main.weapon)
    if main.hit_t > partner.hit_t + 50:
        partner.hit_t = main.hit_t + 90
    if 0 < now - main.fire_t < 200 and main.fire_t > getattr(partner, 'echo_t', -1):
        partner.echo_t = main.fire_t
        partner.pending_fire = main.fire_t + 140
    pf = getattr(partner, 'pending_fire', None)
    if pf is not None and now >= pf:
        partner.pending_fire = None
        partner.fire()


def draw_beam(ix, sc, act, now):
    """Le faisceau de la lampe du casque, vu de l'extérieur : un cône de lumière dans la poussière, qui part
    du casque, s'élargit et vient faire une tache sur le mur ; éclat aveuglant quand il est tourné vers nous."""
    from fx3d import project
    from arena import ray_to_wall
    g = ix.game
    lvl, warm, _ = g.object_renderer.lamp()
    if lvl < 0.03:
        return
    hx, hy, hz = act.head()
    hz += 0.02
    a = act.a
    wx, wy = ray_to_wall(g.map, hx, hy, a, 7.0)
    d = max(0.5, math.hypot(wx - hx, wy - hy))
    H = project(g, hx + math.cos(a) * 0.08, hy + math.sin(a) * 0.08, hz)
    if H is None:
        return
    for _ in range(6):                                               # (le bout ne doit pas passer derrière la caméra)
        ex, ey, ez = hx + math.cos(a) * d, hy + math.sin(a) * d, hz - 0.12 * d / 3
        E = project(g, ex, ey, ez)
        if E is not None:
            break
        d *= 0.6
    else:
        return
    w = 0.12 + d * 0.3
    px, py = -math.sin(a), math.cos(a)
    L = project(g, ex + px * w, ey + py * w, ez)
    R = project(g, ex - px * w, ey - py * w, ez)
    T = project(g, ex, ey, ez + w * 0.8)
    B = project(g, ex, ey, ez - w * 0.8)
    if not (L and R and T and B):
        return
    layer = _CACHE.get('beam_layer')
    if layer is None:
        layer = pg.Surface(RES)
        _CACHE['beam_layer'] = layer
    layer.fill((0, 0, 0))
    col = (255, 244 - int(90 * warm), 212 - int(150 * warm))
    view = act.view()
    toward = view in (0, 1, 7)                                       # tourné vers nous : pas de cône, un éclat
    for i in range(0 if toward else 12):                             # cône : du plus large (pâle) au plus serré
        k = 1 - i / 12
        m = 0.028 * lvl * (0.5 + i * 0.16)
        c = tuple(min(255, int(v * m)) for v in col)
        mx, my = (L[0] + R[0]) / 2, (L[1] + R[1]) / 2
        pts = [(H[0], H[1]), (mx + (L[0] - mx) * k, my + (L[1] - my) * k), (mx + (R[0] - mx) * k, my + (R[1] - my) * k)]
        pg.draw.polygon(layer, c, pts)
    rw = max(4, abs(R[0] - L[0]) * 0.5)
    rh = max(3, abs(B[1] - T[1]) * 0.5)
    if not toward and view not in (3, 4, 5) and rw < WIDTH:          # tache douce sur le mur (dégradé lisse)
        blob = _CACHE.get('blob')
        if blob is None:
            n = 128
            yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
            dd = np.sqrt((xx - n / 2) ** 2 + (yy - n / 2) ** 2) / (n / 2)
            v = (np.clip(1 - dd, 0, 1) ** 1.8 * 150).astype(np.uint8)
            blob = pg.surfarray.make_surface(np.stack([v, v, v], -1))
            _CACHE['blob'] = blob
        bl = pg.transform.smoothscale(blob, (int(rw * 2), int(rh * 2)))
        bl.fill((int(col[0] * lvl), int(col[1] * lvl), int(col[2] * lvl)), special_flags=pg.BLEND_RGB_MULT)
        layer.blit(bl, (E[0] - rw, E[1] - rh), special_flags=pg.BLEND_RGB_ADD)
    rng = random.Random(int(now // 90))
    for _ in range(0 if toward else 18):                             # poussière qui scintille dans le faisceau
        q = rng.random()
        sx = H[0] + (E[0] - H[0]) * q + rng.uniform(-1, 1) * rw * q
        sy = H[1] + (E[1] - H[1]) * q + rng.uniform(-1, 1) * rh * q
        v = int(90 * lvl * (1 - q * 0.5))
        layer.fill((v, v, int(v * 0.85)), (int(sx), int(sy), 2, 2))
    sc.blit(layer, (0, 0), special_flags=pg.BLEND_RGB_ADD)
    if toward:                                                       # tourné vers nous : éclat de la lampe
        k = (1.0 if view == 0 else 0.55) * lvl
        o = act.obj
        r = max(4, min(14, int((o.screen_rect[3] if o.screen_rect else 100) * 0.03)))
        fl = pg.Surface((r * 8, r * 2))
        for i in range(5):
            q = i / 5
            m = 0.12 * k * (0.4 + q)
            pg.draw.ellipse(fl, tuple(int(v * m) for v in col), (fl.get_width() * q / 2, fl.get_height() * q / 2,
                                                                 fl.get_width() * (1 - q), fl.get_height() * (1 - q)))
        pg.draw.circle(fl, (int(255 * k), int(255 * k), int(240 * k)), (r * 4, r), max(2, r // 2))
        sc.blit(fl, (H[0] - r * 4, H[1] - r), special_flags=pg.BLEND_RGB_ADD)


class SlidingDoor:
    """Porte coulissante plaquée contre un mur (le temps d'une scène) : le battant glisse sur le côté et
    laisse voir le sas éclairé derrière. open_k : 0 = fermée, 1 = ouverte."""

    def __init__(self, game, pos):
        from sprite_object import SpriteObject
        self.game = game
        self.open_k = 0.0
        self.panel = game.object_renderer.door_image
        T = self.panel.get_width()
        self.T = T
        self.img = pg.Surface((T, T), pg.SRCALPHA)
        self.obj = SpriteObject(game, pos=pos, scale=1.0, shift=0.0, image=self.img)
        self.last_k = None

    def draw(self):
        T = self.T
        k = round(self.open_k, 2)
        if k != self.last_k:
            self.last_k = k
            im = pg.Surface((T, T), pg.SRCALPHA)                 # (nouvelle image : le cache du sprite suit)
            self.obj.image = im
            self.obj.__dict__.pop('_size_cache', None)
            for y in range(T):                                   # le sas éclairé derrière la porte
                v = int(40 + 70 * (y / T))
                im.fill((v, int(v * 1.05), int(v * 0.95), 255), (int(T * 0.06), y, int(T * 0.88), 1))
            pg.draw.rect(im, (230, 230, 210, 255), (int(T * 0.3), int(T * 0.05), int(T * 0.4), int(T * 0.04)))
            off = int(k * T * 0.86)
            im.blit(self.panel, (off, 0), (0, 0, T - off, T))    # le battant coulisse vers la droite
            pg.draw.rect(im, (40, 42, 46, 255), (0, 0, T, T), max(2, T // 40))   # chambranle
        self.obj.get_sprite()


class FlyingShip:
    """Le vaisseau du soldat en vol (vue choisie selon l'angle de la caméra), à une altitude donnée."""

    def __init__(self, game, pos, heading, z=0.3, scale=1.5, open_door=False):
        from sprite_object import SpriteObject, ShipSprite
        if not ShipSprite._IMAGES:
            for name in ShipSprite.VIEWS + ('gauche_ouvert',):
                img = pg.image.load('resources/sprites/vaisseau/%s.png' % name).convert_alpha()
                ShipSprite._IMAGES[name] = img.subsurface(img.get_bounding_rect()).copy()
        self.images = ShipSprite._IMAGES
        self.game = game
        self.x, self.y = pos
        self.heading = heading
        self.z = z
        self.scale = scale
        self.obj = SpriteObject(game, pos=pos, scale=scale, shift=0, image=self.images['face'])
        self.obj.emit_light = True
        self.open_door = open_door

    def draw(self):
        p = self.game.player
        rel = _wrap(math.atan2(p.y - self.y, p.x - self.x) - self.heading)
        if abs(rel) < math.pi / 4:
            view = 'face'
        elif abs(rel) > 3 * math.pi / 4:
            view = 'arriere'
        elif rel < 0:
            view = 'gauche_ouvert' if self.open_door else 'gauche'
        else:
            view = 'droit'
        o = self.obj
        img = self.images[view]
        if o.image is not img:
            o.image = img
            o.IMAGE_WIDTH = img.get_width()
            o.IMAGE_HALF_WIDTH = o.IMAGE_WIDTH // 2
            o.IMAGE_RATIO = o.IMAGE_WIDTH / img.get_height()
        o.x, o.y = self.x, self.y
        floor = self.game.map.floor_at(self.x, self.y)
        o.SPRITE_HEIGHT_SHIFT = (0.5 / self.scale - 0.5) - (self.z - floor) / self.scale
        o.get_sprite()


# =============================================================================
#  FILTRES D'IMAGE (le « langage » de chaque cinématique)
# =============================================================================
_CACHE = {}


def _scanlines():
    s = _CACHE.get('scan')
    if s is None:
        s = pg.Surface(RES, pg.SRCALPHA)
        for y in range(0, HEIGHT, 3):
            pg.draw.line(s, (0, 0, 0, 70), (0, y), (WIDTH, y))
        _CACHE['scan'] = s
    return s


def _vignette(strength=230, inner=0.5):
    key = ('vig', strength, inner)
    s = _CACHE.get(key)
    if s is None:
        s = pg.Surface(RES, pg.SRCALPHA)
        for i in range(40):
            k = i / 40
            a = int(strength * (1 - k) ** 2.2)
            pg.draw.rect(s, (0, 0, 0, a), (int(k * WIDTH * inner * 0.5), int(k * HEIGHT * inner * 0.5),
                                           WIDTH - 2 * int(k * WIDTH * inner * 0.5),
                                           HEIGHT - 2 * int(k * HEIGHT * inner * 0.5)), 10)
        _CACHE[key] = s
    return s


def _visor():
    """Bord de visière de casque (vide spatial) : ovale clair au milieu, bords noirs, reflet."""
    s = _CACHE.get('visor')
    if s is None:
        s = pg.Surface(RES, pg.SRCALPHA)
        s.fill((0, 0, 0, 255))
        hole = pg.Rect(int(WIDTH * 0.04), int(HEIGHT * 0.02), int(WIDTH * 0.92), int(HEIGHT * 0.96))
        for i in range(14):
            k = i / 14
            pg.draw.ellipse(s, (0, 0, 0, int(255 * (1 - k) ** 1.5)), hole.inflate(-int(k * 70), -int(k * 50)))
        pg.draw.ellipse(s, (0, 0, 0, 0), hole.inflate(-80, -60))
        pg.draw.arc(s, (200, 230, 255, 60), hole.inflate(-120, -90), 2.2, 2.9, 6)
        _CACHE['visor'] = s
    return s


_THERMAL_LUT = []


def thermal(sc):
    """Vision thermique de la créature : luminosité -> noir, violet, rouge, jaune, blanc."""
    if not _THERMAL_LUT:
        stops = [(0, (0, 0, 20)), (60, (40, 0, 120)), (110, (170, 0, 140)), (160, (255, 40, 0)),
                 (210, (255, 210, 0)), (255, (255, 255, 230))]
        lut = np.zeros((256, 3), np.uint8)
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            for i in range(a, b + 1):
                k = (i - a) / max(1, b - a)
                lut[i] = [int(ca[c] + (cb[c] - ca[c]) * k) for c in range(3)]
        _THERMAL_LUT.append(lut)
    arr = pg.surfarray.array3d(sc)
    lum = arr[:, :, 0] * 0.3 + arr[:, :, 1] * 0.59 + arr[:, :, 2] * 0.11
    lum = np.clip(lum * 2.0, 0, 255).astype(np.uint8)
    pg.surfarray.blit_array(sc, _THERMAL_LUT[0][lum])


def wave_distort(sc, now, amp, freq=0.03, speed=0.004, band=8):
    """Image qui ondule (sous l'eau, air brûlant)."""
    src = sc.copy()
    for y in range(0, HEIGHT, band):
        dx = int(math.sin(y * freq + now * speed) * amp)
        sc.blit(src, (dx, y), (0, y, WIDTH, band))


def chroma(sc, k):
    """L'image se dédouble en rouge / cyan."""
    k = int(k)
    if k < 1:
        return
    src = sc.copy()
    r = src.copy()
    r.fill((255, 0, 0), special_flags=pg.BLEND_RGB_MULT)
    src.fill((0, 255, 255), special_flags=pg.BLEND_RGB_MULT)
    sc.fill((0, 0, 0))
    sc.blit(r, (k, 0), special_flags=pg.BLEND_RGB_ADD)
    sc.blit(src, (-k, 0), special_flags=pg.BLEND_RGB_ADD)


def _overlay(sc, col, a):
    ov = pg.Surface(RES, pg.SRCALPHA)
    ov.fill((*col, int(max(0, min(255, a)))))
    sc.blit(ov, (0, 0))


# =============================================================================
#  LA CINÉMATIQUE
# =============================================================================
class LevelIntro:
    """Moteur commun : temps (ralenti possible), caméra, acteur, filtres, cartons, sous-titres, passer."""
    DUR = 13000

    def __init__(self, game, level, on_done=None):
        self.game = game
        self.level = level
        self.on_done = on_done
        self.done = False
        self.skip_t = None
        self.events = set()
        cfg = game.map.cfg
        p = game.player
        self.P0 = (p.x, p.y)
        self.a0 = p.angle
        w = game.weapon.current_weapon
        self.actor = Actor(game, self.P0, self.a0, w if w in GUNS else 'pistolet')
        self.partner = make_partner(game, self.actor)
        self.script = SCRIPTS.get(level, script_generic)
        self.DUR = getattr(self.script, 'dur', self.DUR)
        self.props = []               # accessoires dessinés (vaisseau en vol...)
        self.overlays = []            # dessins 2D projetés après la scène (tunnel d'arrimage)
        self.home = None              # (niveau, départ, angle) quand la scène se passe dans un décor à part
        self.ui = None                # texte d'interface (sas...)
        self.title = cfg.get('name', '')
        self.stamp = STAMPS.get(level, '')
        self.line = None
        self.line_t = 0
        self.speaker = ''
        self.style = None             # filtre d'image du moment
        self.light = None             # éclairage global imposé (None = normal)
        self.lamp_glow = False
        self.beam = False             # cône de la lampe du casque, vu de l'extérieur
        self.tint = None
        self.white = 0.0
        self.card = None              # carton plein écran (film muet, caméra morte)
        self.holo = None              # fiche holographique (armurerie)
        self.dark = False             # noir total : seuls les tirs éclairent
        self.timescale = 1.0          # ralenti
        self.t = 0.0
        self.show_title = True
        self.saved_flash = p.flashlight
        from scope import BASE_FOV
        self.base_fov = BASE_FOV
        self.fov = BASE_FOV
        self.f_title = pg.font.SysFont('Arial', 34, bold=True)
        self.f_stamp = pg.font.SysFont('Arial', 16, bold=True)
        self.f_sub = pg.font.SysFont('Arial', 23, bold=True)
        self.f_name = pg.font.SysFont('Arial', 14, bold=True)
        self.f_hint = pg.font.SysFont('Arial', 13, bold=True)
        self.f_mono = pg.font.SysFont('dejavusansmono,consolas,monospace', 17, bold=True)
        self.f_card = pg.font.SysFont('georgia,dejavuserif,times', 34, italic=True)
        self.last = pg.time.get_ticks()
        game.weapon.stop_hum()
        game.set_mouse_capture(False)

    # ------------------------------------------------------------ décors à part (dehors, fond marin, espace)
    def stage(self, level):
        """La scène se passe dans un décor de cinématique (map.STAGE_*), puis on revient dans le niveau."""
        from map import LEVELS
        g = self.game
        if self.home is None:
            self.home = (g.current_level, self.P0, self.a0)
            # on GARDE la carte du niveau (brèches, portes, progression) : elle est remise telle quelle au retour
            self.saved_world = (g.map, g.object_handler, g.pathfinding)
        cfg = LEVELS[level]
        g.load_level(level, cfg['spawn'], cfg['angle'])
        self.P0, self.a0 = cfg['spawn'], cfg['angle']
        self.actor.x, self.actor.y = self.P0
        self.actor.a = self.a0

    def back_home(self):
        if self.home is None:
            return
        g = self.game
        lvl, P0, a0 = self.home
        self.home = None
        self.overlays = []
        g.map, g.object_handler, g.pathfinding = self.saved_world
        g.current_level = lvl
        g.raycasting.set_level_params()
        g.object_renderer.set_level()
        g.map.version += 1
        g.map.dirty_paths = True
        self.P0, self.a0 = P0, a0
        self.actor.x, self.actor.y = P0
        self.actor.a = a0
        self.props = []

    def walk_abs(self, t, t0, t1, a, b, face=None):
        if t < t0:
            return
        k = min(1.0, (t - t0) / max(1, t1 - t0))
        self.actor.place(_lerp(a[0], b[0], k), _lerp(a[1], b[1], k), face)
        if t >= t1:
            self.actor.moving = False

    def look_from(self, x, y, z, lx, ly, lz, fov=None):
        """Caméra à une position absolue (z au-dessus du sol de la case)."""
        self.camera(x, y, self.game.map.floor_at(x, y) + z, lx, ly, lz, fov)

    # ------------------------------------------------------------ géométrie
    def free_dist(self, x, y, a, maxd=7.0):
        gm = self.game.map
        f0 = gm.floor_at(x, y)
        d = 0.0
        while d < maxd:
            d += 0.1
            cx, cy = x + math.cos(a) * d, y + math.sin(a) * d
            if gm.is_blocked(int(cx), int(cy)) or abs(gm.floor_at(cx, cy) - f0) > 0.35:
                return max(0.0, d - 0.1)
        return maxd

    def point(self, f, r=0.0, margin=0.45):
        """Point à f cases devant le départ et r à droite (raccourci s'il y a un mur)."""
        x0, y0 = self.P0
        if not f and not r:
            return x0, y0
        ang = self.a0 + math.atan2(r, f)
        want = math.hypot(f, r)
        dist = min(want, max(0.0, self.free_dist(x0, y0, ang, want + margin + 0.2) - margin))
        return x0 + math.cos(ang) * dist, y0 + math.sin(ang) * dist

    def cam_pos(self, tx, ty, ang, dist):
        d = min(dist, max(0.35, self.free_dist(tx, ty, ang) - 0.25))
        return tx + math.cos(ang) * d, ty + math.sin(ang) * d

    def camera(self, x, y, z_eye, lx, ly, lz, fov=None):
        import raycasting as rcm
        p = self.game.player
        p.x, p.y = x, y
        p.z = z_eye - 0.5
        p.moving = False
        p.recoil = 0.0
        d = math.hypot(lx - x, ly - y) or 1e-3
        p.angle = math.atan2(ly - y, lx - x) % math.tau
        p.pitch = max(-280, min(280, (lz - z_eye) / d * rcm.SCREEN_DIST))
        fov = fov or self.base_fov
        if abs(fov - self.fov) > 1e-4:
            from scope import set_fov
            set_fov(fov)
            self.fov = fov

    def orbit(self, ang_rel, dist, h, look_dz=0.0, fov=None):
        """Caméra autour du soldat (ang_rel = 0 : face à lui), qui le regarde."""
        A = self.actor
        cx, cy = self.cam_pos(A.x, A.y, A.a + ang_rel, dist)
        hx, hy, hz = A.head()
        self.camera(cx, cy, self.game.map.floor_at(cx, cy) + h, hx, hy, hz - 0.15 + look_dz, fov)

    def over_shoulder(self, dist=1.1, h=0.62, ahead=5.0, look_z=0.45, side=0.35, fov=None):
        A = self.actor
        cx, cy = self.cam_pos(A.x, A.y, A.a + math.pi - side, dist)
        lx, ly = A.x + math.cos(A.a) * ahead, A.y + math.sin(A.a) * ahead
        self.camera(cx, cy, self.game.map.floor_at(cx, cy) + h, lx, ly, A.floor() + look_z, fov)

    def fixed(self, f, r, z, look=None, fov=None):
        """Caméra posée dans le décor (f devant, r à droite du départ), qui regarde le soldat (ou look)."""
        cx, cy = self.point(f, r, 0.3)
        A = self.actor
        lx, ly, lz = look if look else (A.x, A.y, A.floor() + A.z_off + 0.35)
        self.camera(cx, cy, self.game.map.floor_at(cx, cy) + z, lx, ly, lz, fov)

    # ------------------------------------------------------------ outils du script
    def once(self, key, t, at):
        if t >= at and key not in self.events:
            self.events.add(key)
            return True
        return False

    def walk(self, t, t0, t1, a, b, face=None, smooth=True):
        if t < t0:
            return
        k = min(1.0, (t - t0) / max(1, t1 - t0))
        if smooth:
            k = k * k * (3 - 2 * k)
        pa, pb = self.point(*a), self.point(*b)
        self.actor.place(_lerp(pa[0], pb[0], k), _lerp(pa[1], pb[1], k), face)
        if t >= t1:
            self.actor.moving = False

    def turn(self, t, t0, t1, rel0, rel1):
        if t0 <= t <= t1 + 60:
            self.actor.a = self.a0 + _lerp(rel0, rel1, _seg(t, t0, t1))

    def say(self, text, speaker=''):
        self.line, self.line_t, self.speaker = text, pg.time.get_ticks(), speaker

    def sfx(self, name, vol=1.0):
        s = getattr(self.game.sound, name, None)
        if s:
            ch = s.play()
            if ch:
                ch.set_volume(min(1.0, vol * self.game.sound.sfx_level()))

    def shake(self, amount):
        self.game.raycasting.add_shake(amount)

    # ------------------------------------------------------------ boucle
    def skip(self):
        if self.skip_t is None:
            self.skip_t = pg.time.get_ticks()

    def update_draw(self):
        g = self.game
        now = pg.time.get_ticks()
        g.delta_time = min(g.clock.tick(g.options.fps_limit()), 50)
        real_dt = max(0, min(100, now - self.last))
        self.last = now
        self.t += real_dt * self.timescale
        t = self.t
        if self.skip_t is not None and now - self.skip_t > 450:
            self.finish()
            return
        if t > self.DUR:
            self.finish()
            return
        self.actor.moving = False
        self.card = None
        self.ui = None
        self.script(self, t)
        if self.card is None:
            rc = g.raycasting
            if getattr(self, 'light', None) is not None:          # éclairage imposé par la scène
                rc.light_mult = 1.4 if now - self.actor.fire_t < 80 else self.light
            elif self.dark:                                         # noir total : l'éclair du tir éclaire tout
                rc.light_mult = 1.4 if now - self.actor.fire_t < 80 else 0.04
            elif self.style == 'thermal':                           # la chaleur se voit même dans le noir
                rc.light_mult = 3.2
            rc.update()
            g.map.update(g.delta_time)
            oh = g.object_handler
            for s in list(oh.sprite_list):
                s.update()
            oh.sprite_list = [s for s in oh.sprite_list if not getattr(s, 'expired', False)]
            p = g.player
            A = self.actor
            for n in oh.npc_list:                                   # (pas de monstre collé au soldat ou à la caméra)
                if abs(n.x - A.x) + abs(n.y - A.y) < 4.0 or abs(n.x - p.x) + abs(n.y - p.y) < 4.0:
                    n.visible = False
                    n.screen_rect = None
                    continue
                n.get_sprite()
            follow(self.partner, self.actor, now)
            if self.partner is not None:
                self.partner.draw(now)
            self.actor.draw(now)
            # la tache de lumière « vue de la caméra » n'a de sens que si la caméra est dans le dos du soldat
            g.object_renderer.lamp_screen = not self.beam or self.actor.view() in (3, 4, 5)
            for pr in self.props:
                pr.draw()
            g.object_renderer.draw()
            g.fx3d.draw(g.screen)
            for fn in self.overlays:
                fn(g.screen, t)
            rc.light_mult = 1.0
        self.post(g.screen, t, now)

    # ------------------------------------------------------------ rendu des filtres
    def post(self, sc, t, now):
        st = self.style
        if self.card == ' ':                                         # noir entre deux lieux
            sc.fill((0, 0, 0))
            st = None
        elif self.card is not None:
            if self.card == '':                                     # neige : la caméra est morte
                noise = _CACHE.get('noise')
                if noise is None:
                    noise = []
                    for i in range(4):
                        s = pg.Surface((WIDTH // 4, HEIGHT // 4))
                        arr = np.random.default_rng(i).integers(0, 255, (WIDTH // 4, HEIGHT // 4), dtype=np.uint8)
                        pg.surfarray.blit_array(s, np.stack([arr] * 3, axis=-1))
                        noise.append(pg.transform.scale(s, RES))
                    _CACHE['noise'] = noise
                sc.blit(noise[int(now // 40) % 4], (0, 0))
                sc.blit(_scanlines(), (0, 0))
                img = self.f_mono.render("CAM 04  -  SIGNAL PERDU", True, (255, 255, 255))
                sc.blit(img, img.get_rect(center=(HALF_WIDTH, HALF_HEIGHT)))
                st = None
            else:
                self.draw_card(sc, self.card)
                st = 'film'
        elif st == 'cctv':
            gs = pg.transform.grayscale(sc)
            gs.fill((150, 255, 170), special_flags=pg.BLEND_RGB_MULT)
            sc.blit(gs, (0, 0))
            sc.blit(_scanlines(), (0, 0))
            bar = int((now * 0.12) % (HEIGHT + 120)) - 60                 # barre de défilement
            band = pg.Surface((WIDTH, 40), pg.SRCALPHA)
            band.fill((255, 255, 255, 18))
            sc.blit(band, (0, bar))
            sc.blit(_vignette(200, 0.6), (0, 0))
            self.draw_cctv_ui(sc, t, now)
        elif st == 'thermal':
            thermal(sc)
            o = self.actor.obj                                       # le soldat : la source de chaleur
            if o.visible and o.screen_rect and getattr(o, '_cache_img', None) is not None and not self.actor.hidden:
                hot = o._cache_img.copy()
                hot.fill((150, 60, 0), special_flags=pg.BLEND_RGB_ADD)
                hot.fill((255, 235, 140), special_flags=pg.BLEND_RGB_MULT)
                halo = pg.transform.smoothscale(hot, (int(o.screen_rect[2] * 1.12) + 1, int(o.screen_rect[3] * 1.06) + 1))
                halo.set_alpha(90)
                sc.blit(halo, (o.screen_rect[0] - o.screen_rect[2] * 0.06, o.screen_rect[1] - o.screen_rect[3] * 0.03))
                sc.blit(hot, o.screen_rect[:2])
            sc.blit(_vignette(240, 0.75), (0, 0))
            _overlay(sc, (80, 0, 0), 30 * (0.5 + 0.5 * math.sin(now * 0.006)))
        elif st == 'water':
            wave_distort(sc, now, 6, 0.025, 0.003, 6)
            _overlay(sc, (10, 70, 150), 40)
            for i in range(40):                                       # bulles qui montent
                x = (i * 97 + now * 0.01 * (1 + i % 3)) % WIDTH
                y = HEIGHT - ((now * (0.05 + (i % 5) * 0.02) + i * 53) % (HEIGHT + 40))
                pg.draw.circle(sc, (190, 230, 255), (int(x + math.sin(now * 0.004 + i) * 6), int(y)), 2 + i % 4, 1)
        elif st == 'heat':
            wave_distort(sc, now, 2, 0.08, 0.012, 4)
            glare = _CACHE.get('glare')
            if glare is None:
                glare = pg.Surface(RES, pg.SRCALPHA)
                for i in range(30, 0, -1):
                    pg.draw.circle(glare, (255, 240, 200, int(5 + (30 - i) * 1.3)), (int(WIDTH * 0.78), 70), i * 14)
                _CACHE['glare'] = glare
            sc.blit(glare, (0, 0))
            _overlay(sc, (255, 170, 90), 22)
        elif st == 'visor':
            _overlay(sc, (40, 90, 160), 26)
            sc.blit(_visor(), (0, 0))
            col = (120, 230, 255)
            for i, txt in enumerate(("O2  100 %", "GRAVITE  0.00 G", "PRESSION  0 KPA",
                                     "BOTTES MAG  " + ("ACTIVES" if t > 3800 else "...."))):
                sc.blit(self.f_mono.render(txt, True, col), (110, 120 + i * 24))
            pg.draw.line(sc, col, (HALF_WIDTH - 20, HALF_HEIGHT), (HALF_WIDTH + 20, HALF_HEIGHT), 1)
        elif st == 'hive':
            beat = max(0.0, math.sin(now * 0.006)) ** 6
            chroma(sc, 2 + 9 * beat)
            _overlay(sc, (140, 0, 20), 20 + 50 * beat)
            sc.blit(_vignette(250, 0.7), (0, 0))
        elif st == 'slowmo':
            gs = pg.transform.grayscale(sc)
            gs.set_alpha(int(170 * (1 - self.timescale)))
            sc.blit(gs, (0, 0))
            sc.blit(_vignette(230, 0.6), (0, 0))
        if st == 'film':                                              # 1931 : sépia, grain, rayures, saccades
            gs = pg.transform.grayscale(sc)
            gs.fill((255, 222, 170), special_flags=pg.BLEND_RGB_MULT)
            jy = random.choice((0, 0, 0, 1, -1, 2))
            sc.fill((0, 0, 0))
            sc.blit(gs, (0, jy))
            from cinema import FilmFX
            FilmFX.get().apply(sc, grain=True, vignette=True)
            for _ in range(random.randint(0, 3)):
                x = random.randrange(WIDTH)
                pg.draw.line(sc, (230, 220, 200), (x, 0), (x + random.randint(-4, 4), HEIGHT), 1)
            _overlay(sc, (0, 0, 0), random.randint(0, 50))
        if self.holo:                                                 # fiche technique holographique
            title, body, k = self.holo
            a = int(255 * min(1, k * 6, (1 - k) * 6))
            box = pg.Rect(WIDTH - 470, 120, 420, 96)
            panel = pg.Surface(box.size, pg.SRCALPHA)
            panel.fill((10, 40, 70, int(a * 0.7)))
            sc.blit(panel, box.topleft)
            pg.draw.rect(sc, (90, 220, 255), box, 1)
            pg.draw.line(sc, (90, 220, 255), box.topleft, (box.left - 60, box.top + 60), 1)
            n = int(len(body) * min(1, k * 3))
            for i, (txt, f, c) in enumerate(((title, self.f_title, (150, 235, 255)), (body[:n], self.f_mono, (200, 240, 255)))):
                img = f.render(txt, True, c)
                img.set_alpha(a)
                sc.blit(img, (box.left + 14, box.top + 8 + i * 48))
        if getattr(self, 'beam', False) and self.card is None:
            for act in (self.actor, self.partner):
                if act is not None and not act.hidden:
                    draw_beam(self, sc, act, now)
        if getattr(self, 'lamp_glow', False) and self.actor.obj.visible and self.actor.obj.screen_rect:
            rx, ry, rw, rh = self.actor.obj.screen_rect                # la lampe du casque, vue de face
            hx, hy = rx + rw * 0.5, ry + rh * 0.1
            gl = pg.Surface((min(90, int(rh * 0.25)) + 2,) * 2)
            c = gl.get_width() // 2
            for q, al in ((1.0, 18), (0.55, 45), (0.25, 120), (0.1, 230)):     # (couleurs prémultipliées)
                pg.draw.circle(gl, (255 * al // 255, 245 * al // 255, 210 * al // 255), (c, c), max(1, int(c * q)))
            sc.blit(gl, (hx - c, hy - c), special_flags=pg.BLEND_RGB_ADD)
        if self.tint:
            _overlay(sc, self.tint[0], self.tint[1])
        if self.ui:
            label, k, col = self.ui
            img = self.f_title.render(label, True, col)
            sc.blit(img, img.get_rect(center=(HALF_WIDTH, 110)))
            if k is not None:
                r = pg.Rect(HALF_WIDTH - 180, 140, 360, 14)
                pg.draw.rect(sc, col, r, 2)
                pg.draw.rect(sc, col, (r.x + 3, r.y + 3, int((r.w - 6) * max(0.0, min(1.0, k))), r.h - 6))
        if self.white > 0:                                            # blizzard : tout est blanc
            _overlay(sc, (235, 240, 250), 255 * min(1.0, self.white))
            for i in range(90):
                x = (i * 131 + now * 0.9) % (WIDTH + 200) - 100
                y = (i * 71 + now * 0.35 + i * i) % HEIGHT
                pg.draw.line(sc, (255, 255, 255), (x, y), (x - 26, y + 9), 2)
        # bandes cinéma, carton du lieu, sous-titres
        bars = 50 if st not in ('visor', 'cctv') else 28
        sc.fill((0, 0, 0), (0, 0, WIDTH, bars))
        sc.fill((0, 0, 0), (0, HEIGHT - bars, WIDTH, bars))
        if self.show_title and self.title and self.card is None:
            t0 = getattr(self, 'title_t', None)
            if t0 is None:
                self.title_t = t0 = t
            dt = t - t0
            if dt < 4200:
                a = int(255 * min(1, dt / 500, (4200 - dt) / 600))
                ti = self.f_title.render(self.title, True, (240, 225, 200))
                stp = self.f_stamp.render(self.stamp, True, (255, 110, 80))
                for img in (ti, stp):
                    img.set_alpha(a)
                y = HEIGHT - bars - 110
                sc.blit(stp, (40, y))
                sc.blit(ti, (40, y + 22))
        if self.line:
            n = int((now - self.line_t) / 30)
            text = self.line[:n]
            if n > len(self.line) + 90:
                self.line = None
            elif text:
                img = self.f_sub.render(text, True, (235, 235, 225))
                sh = self.f_sub.render(text, True, (0, 0, 0))
                r = img.get_rect(center=(HALF_WIDTH, HEIGHT - bars - 26))
                sc.blit(sh, r.move(2, 2))
                sc.blit(img, r)
                if self.speaker:
                    nm = self.f_name.render(self.speaker, True, (120, 220, 255))
                    sc.blit(nm, nm.get_rect(center=(HALF_WIDTH, r.top - 12)))
        fade = 0
        if t < 500:
            fade = 255 * (1 - t / 500)
        elif t > self.DUR - 700:
            fade = 255 * (t - (self.DUR - 700)) / 700
        if self.skip_t is not None:
            fade = max(fade, 255 * min(1.0, (now - self.skip_t) / 450))
        if fade > 1:
            v = pg.Surface(RES)
            v.set_alpha(int(min(255, fade)))
            sc.blit(v, (0, 0))
        h = self.f_hint.render("ENTREE / ECHAP : PASSER", True, (120, 120, 120))
        sc.blit(h, h.get_rect(bottomright=(WIDTH - 14, HEIGHT - 8)))

    def draw_cctv_ui(self, sc, t, now):
        """Interface de caméra de surveillance : REC, batterie, numéro de caméra, logo, horodatage, cadre."""
        col = (220, 255, 220)
        m = 40
        for (x, y), (dx, dy) in (((m, m), (1, 1)), ((WIDTH - m, m), (-1, 1)), ((m, HEIGHT - m), (1, -1)),
                                 ((WIDTH - m, HEIGHT - m), (-1, -1))):
            pg.draw.line(sc, col, (x, y), (x + dx * 46, y), 2)          # coins du cadre
            pg.draw.line(sc, col, (x, y), (x, y + dy * 34), 2)
        if (now // 500) % 2:
            pg.draw.circle(sc, (255, 30, 30), (m + 24, m + 26), 8)
        sc.blit(self.f_mono.render("REC", True, (255, 80, 80)), (m + 38, m + 16))
        sc.blit(self.f_mono.render("CAM 04  -  SAS D'ENTREE", True, col), (m + 90, m + 16))
        bx, by = WIDTH - m - 64, m + 16                                  # batterie
        pg.draw.rect(sc, col, (bx, by, 44, 20), 2)
        pg.draw.rect(sc, col, (bx + 44, by + 6, 4, 8))
        for i in range(3):
            pg.draw.rect(sc, col, (bx + 4 + i * 13, by + 4, 10, 12))
        for i in range(4):                                               # signal
            pg.draw.rect(sc, col, (bx - 40 + i * 7, by + 18 - i * 5, 5, 2 + i * 5))
        lx, ly = m + 20, HEIGHT - m - 40                                 # logo de la sécurité de la colonie
        pg.draw.ellipse(sc, col, (lx, ly, 46, 26), 2)
        pg.draw.circle(sc, col, (lx + 23, ly + 13), 7)
        pg.draw.circle(sc, (20, 40, 20), (lx + 23, ly + 13), 3)
        sc.blit(self.f_mono.render("AETHELRED SECURITE", True, col), (lx + 56, ly - 2))
        sc.blit(self.f_name.render("SYSTEME DE SURVEILLANCE  -  COLONIE", True, col), (lx + 56, ly + 18))
        secs = int(t / 1000) % 60
        img = self.f_mono.render("26/11/2187   02:58:%02d" % secs, True, col)
        sc.blit(img, img.get_rect(bottomright=(WIDTH - m - 16, HEIGHT - m - 12)))
        pg.draw.line(sc, col, (HALF_WIDTH - 12, HALF_HEIGHT), (HALF_WIDTH + 12, HALF_HEIGHT), 1)
        pg.draw.line(sc, col, (HALF_WIDTH, HALF_HEIGHT - 12), (HALF_WIDTH, HALF_HEIGHT + 12), 1)

    def draw_card(self, sc, text):
        """Carton de film muet : texte en italique dans un cadre orné, sur fond noir."""
        sc.fill((8, 6, 4))
        r = pg.Rect(int(WIDTH * 0.18), int(HEIGHT * 0.22), int(WIDTH * 0.64), int(HEIGHT * 0.56))
        pg.draw.rect(sc, (200, 190, 160), r, 3)
        pg.draw.rect(sc, (200, 190, 160), r.inflate(-16, -16), 1)
        for cx, cy in (r.topleft, r.topright, r.bottomleft, r.bottomright):
            pg.draw.circle(sc, (200, 190, 160), (cx, cy), 7, 2)
        lines = text.split('\n')
        for i, line in enumerate(lines):
            img = self.f_card.render(line, True, (225, 215, 190))
            sc.blit(img, img.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + (i - (len(lines) - 1) / 2) * 46)))

    def finish(self):
        if self.done:
            return
        self.done = True
        g = self.game
        from scope import set_fov
        set_fov(self.base_fov)
        g.object_renderer.lamp_screen = True
        ch = getattr(self, 'weld_ch', None)                          # (chalumeau encore allumé si on a passé)
        if ch:
            ch.stop()
        if self.home is not None:
            self.back_home()
        A = self.actor
        p = g.player
        if getattr(self, 'end_home', False):                        # le joueur repart du point de départ
            A.x, A.y = self.P0
            A.a = self.a0
        x, y = A.x, A.y
        net = getattr(g, 'net', None)
        if self.partner is not None and net is not None and net.role == 'client' and not getattr(self, 'end_home', False):
            x, y = self.partner.x, self.partner.y                   # le client reprend la main là où est son soldat
        if g.map.is_blocked(int(x), int(y)):
            x, y = self.P0
        p.x, p.y = x, y
        p.angle = A.a % math.tau
        p.pitch = 0.0
        p.z = g.map.floor_at(x, y)
        p.vx = p.vy = 0.0
        p.flashlight = self.saved_flash
        g.raycasting.light_mult = 1.0
        for pos in getattr(self, 'close_after', ()):
            d = g.map.doors.get(pos)
            if d:
                d['state'], d['offset'] = 'closed', 0.0
                g.map.world_map[pos] = 20
                g.map.version += 1
        if A.weapon != g.weapon.current_weapon and A.weapon in g.weapon.unlocked_weapons:
            g.weapon.switch_to(A.weapon)
        g.set_mouse_capture(True)
        g.clock.tick()
        if self.on_done:
            self.on_done()


# =============================================================================
#  LES MISES EN SCÈNE
# =============================================================================
STAMPS = {
    1: "LUNE ROUGE  -  COLONIE AETHELRED  -  02 H 58",
    10: "LUNE ROUGE  -  SURFACE  -  05 H 12",
    20: "PLANETE OCEANIQUE  -  PROFONDEUR 340 M",
    21: "THALASSA  -  NIVEAU -2  -  PROFONDEUR 410 M",
    22: "THALASSA  -  NIVEAU -3  -  ???",
    30: "STATION KEPLER  -  ORBITE HAUTE",
    31: "HADES  -  TEMPERATURE EXTERIEURE : -54 C",
    32: "VAISSEAU INCONNU  -  ORIGINE : INCONNUE",
    60: "LUNE DE SEL  -  MIDI LOCAL  -  48 C",
    70: "LEVIATHAN  -  EPAVE ORBITALE  -  VIDE SPATIAL",
    80: "TERRE  -  ASILE KRONOS",
    81: "ASILE KRONOS  -  PREMIER ETAGE",
    90: "LA RUCHE  -  MONDE D'ORIGINE",
    100: "LA RUCHE  -  LE COEUR",
}


def script_generic(ix, t):
    ix.turn(t, 600, 3600, 0.0, -0.7)
    ix.turn(t, 3600, 6000, -0.7, 0.6)
    ix.turn(t, 6000, 7200, 0.6, 0.0)
    ix.walk(t, 7200, 11500, (0, 0), (1.6, 0))
    ix.orbit(_lerp(0.6, -0.5, min(1, t / 6000)), 1.7, 0.42)


def script_1(ix, t):
    """DEHORS puis CAMÉRA DE SURVEILLANCE : il traverse le désert rouge sous les étoiles, entre dans la
    colonie par la porte du sas... et on le voit arriver sur l'écran de la caméra de sécurité."""
    from map import STAGE_COLONY
    A = ix.actor
    g = ix.game
    if ix.once('stage', t, 0):
        ix.stage(STAGE_COLONY)
        ix.props.append(FlyingShip(g, (4.3, 21.3), 0.0, z=0.0, scale=1.5, open_door=True))
        ix.sfx('hiss', 0.9)
    if t < 16800:                                                    # --- dehors, la nuit
        A.hidden = t < 1100                                          # il sort par la porte du vaisseau
        if t < 2600 and random.random() < 0.5:                       # la vapeur s'échappe de la porte
            g.object_renderer.spawn_smoke(4.3 + random.uniform(-0.3, 0.3), 20.2, 0.3, 1, size=(0.15, 0.3),
                                          life=(900, 1600), color=(200, 190, 185), rise=0.0006, spread=0.1)
        if ix.once('ramp', t, 900):
            ix.sfx('clunk', 0.8)
        ix.style = None
        ix.tint = ((90, 10, 10), 10)
        if ix.once('wind', t, 100):
            ix.sfx('wind', 0.8)
        if ix.once('gust', t, 6000):
            ix.sfx('gust', 0.7)
        ix.walk(t, 1100, 15400, (0, 0), (29.0, 0), smooth=False)
        ix.walk(t, 15400, 16700, (29.0, 0), (31.6, 0), smooth=False)
        if ix.once('radio', t, 2400):
            ix.sfx('crackle', 0.5)
            ix.say("... colonie Aethelred, ici la fregate Helios ... repondez ...", "RADIO  -  HELIOS")
        if ix.once('door', t, 13300):
            g.map.open_door((34, 19))
            ix.sfx('door', 0.9)
        if t < 5200:                                                 # plan large depuis une dune
            k = _seg(t, 0, 5200)
            ix.look_from(A.x + _lerp(9.0, 6.0, k), A.y - 8.5, _lerp(2.2, 1.4, k), A.x, A.y, A.floor() + 0.3,
                         fov=ix.base_fov * 0.85)
        elif t < 9800:                                               # travelling de profil : il marche
            ix.orbit(-math.pi / 2, 2.3, 0.4, -0.05)
        elif t < 13000:                                              # de face, la colonie dans son dos
            ix.orbit(0.35, 2.6, 0.28, 0.05)
        else:                                                        # la porte s'ouvre, il entre
            ix.look_from(29.2, 22.6, 0.5, 33.6, 19.5, 0.45)
    elif t < 17300:
        ix.card = ' '                                                # (noir)
    else:                                                            # --- à l'intérieur : la caméra de sécurité
        if ix.once('home', t, 17300):
            ix.back_home()
            ix.door = SlidingDoor(g, ix.point(-0.98, 0, 0.0))        # la porte du sas, dans le mur
            ix.props.append(ix.door)
        door = getattr(ix, 'door', None)
        if door is not None:
            door.open_k = _seg(t, 17500, 18100) * (1 - _seg(t, 19500, 20100))
            if ix.once('dopen', t, 17500) or ix.once('dclose', t, 19500):
                ix.sfx('door', 0.8)
        ix.tint = None
        ix.style = 'cctv'
        ix.show_title = False
        A.size = 1.45                                                # (à la taille du docteur Trac)
        A.hidden = t < 17800
        ix.walk(t, 17800, 22300, (-0.6, 0), (2.0, -0.9))
        ix.turn(t, 22600, 23400, 0.0, -0.8)
        ix.turn(t, 23500, 24300, -0.8, 0.5)
        cam = ix.point(5.2, -1.2, 0.3)
        lx, ly = ix.point(1.2, -0.5)
        ix.camera(cam[0], cam[1], g.map.floor_at(*cam) + 1.05, lx, ly, g.map.floor_at(lx, ly) + 0.2,
                  fov=ix.base_fov * 1.1)


script_1.dur = 25500

def script_10(ix, t):
    """SURVOL : la caméra descend du ciel en feu ; il sprinte sous les explosions."""
    A = ix.actor
    g = ix.game
    ix.tint = ((255, 90, 30), 16 + 14 * math.sin(t * 0.004))
    ix.walk(t, 2200, 11800, (0, 0), (5.5, 0), smooth=False)
    for i, at in enumerate((1500, 4300, 7400, 9600)):
        if ix.once('boom%d' % i, t, at):
            ix.sfx('boom', 1.0 if i % 2 == 0 else 0.7)
            ix.shake(8)
            g.raycasting.flash = 0.9
            bx, by = ix.point(i * 1.3 + 1.0, (-1) ** i * 1.4)
            g.object_renderer.spawn_smoke(bx, by, 0.2, 12, size=(0.3, 0.7), life=(1200, 2400), color=(70, 50, 40),
                                          rise=0.0007, spread=0.5)
            g.object_renderer.spawn_sparks(bx, by, 0.3, random.uniform(0, math.tau))
    if t < 6000:                                                     # descente depuis le ciel
        k = _seg(t, 0, 6000)
        cam = ix.point(_lerp(6.0, 3.5, k), _lerp(2.5, 1.0, k), 0.3)
        ix.camera(cam[0], cam[1], g.map.floor_at(*cam) + _lerp(4.5, 0.35, k), A.x, A.y,
                  A.floor() + 0.35, fov=ix.base_fov * _lerp(0.75, 1.0, k))
    elif t < 9200:
        if ix.once('radio', t, 6100):
            ix.sfx('beep', 0.6)
            ix.say("Ici la tour du spatioport : ton vaisseau est au bout de la route. COURS !", "TOUR DE CONTROLE")
        ix.orbit(-math.pi / 2 + 0.25, 1.6, 0.42)                    # travelling latéral
    else:
        ix.over_shoulder(1.3, 0.55, 6.0, 0.6)


def script_20(ix, t):
    """DEHORS, SOUS L'EAU : il nage vers la base de Thalassa, entre par l'écoutille ; puis il tombe dans le
    hangar inondé et Okafor appelle à l'aide."""
    from map import STAGE_SEABED
    A = ix.actor
    g = ix.game
    ix.style = 'water'
    if ix.once('stage', t, 0):
        ix.stage(STAGE_SEABED)
    if t < 12400:                                                    # --- il nage vers la base
        A.swim = True
        A.z_off = 0.55 + 0.07 * math.sin(t * 0.003)
        ix.walk(t, 200, 11200, (0, 0), (25.4, 0), smooth=False)
        ix.walk(t, 11200, 12300, (25.4, 0), (28.3, 0), smooth=False)
        A.moving = True
        if t % 600 < 40:                                             # bulles du recycleur
            hx, hy, hz = A.head()
            g.object_renderer.spawn_smoke(hx, hy, hz + 0.05, 2, size=(0.03, 0.06), life=(900, 1500),
                                          color=(200, 230, 255), rise=0.0012, spread=0.05)
        if ix.once('door', t, 10200):
            g.map.open_door((30, 15))
            ix.sfx('door', 0.8)
            ix.sfx('hiss', 0.6)
        if t < 4200:                                                 # plan large : l'océan, la base au loin
            ix.look_from(A.x + 4.5, A.y - 3.6, 1.0, A.x + 0.5, A.y, A.floor() + A.z_off + 0.3, fov=ix.base_fov * 0.9)
        elif t < 8400:                                               # de profil : il nage
            ix.orbit(-math.pi / 2, 1.9, 0.55, 0.0)
        else:                                                        # vers l'écoutille éclairée
            ix.look_from(23.0, 17.6, 0.6, 30.0, 15.5, 0.5)
    elif t < 12900:
        ix.card = ' '
    else:                                                            # --- dans le hangar
        if ix.once('home', t, 12900):
            ix.back_home()
            A.swim = False
        u = t - 12900
        if u < 2800:
            ix.timescale = 0.5 if 500 < u < 1700 else 1.0
            A.z_off = 1.0 if u < 500 else max(0.0, 1.0 * (1 - ((u - 500) / 1200) ** 2))
            if ix.once('splash', t, 13400):
                ix.sfx('splash', 0.9)
            if ix.once('land', t, 14600):
                ix.sfx('clunk', 0.7)
                ix.shake(5)
            ix.orbit(0.45, 2.1, 0.12, 0.25)
        else:
            ix.timescale = 1.0
            A.z_off = 0.0
            if ix.once('radio', t, 15900):
                ix.sfx('crackle', 0.7)
                ix.say("... ici Okafor ... ils m'ont enferme au niveau inferieur ... l'eau monte ...", "PROF. OKAFOR")
            ix.turn(t, 16000, 17200, 0.0, 0.9)
            ix.turn(t, 17600, 18500, 0.9, 0.0)
            ix.walk(t, 18500, 20400, (0, 0), (1.2, 0))
            ix.orbit(_lerp(-0.6, -1.9, _seg(t, 15700, 20400)), 1.7, 0.5)


script_20.dur = 21000

def script_21(ix, t):
    """COURT-CIRCUIT : les néons claquent, un bruit dans les tuyaux, il crève une canalisation."""
    A = ix.actor
    ix.tint = ((20, 70, 120), 18)
    flick = t < 2500 or 6800 < t < 7600
    ix.dark = flick and random.random() < 0.35
    if ix.once('buzz', t, 200):
        ix.sfx('zap', 0.6)
    ix.walk(t, 300, 2600, (0, 0), (1.0, 0))
    if ix.once('pipe', t, 3300):
        ix.sfx('clunk', 0.9)
        A.flinch()
    ix.turn(t, 3400, 3700, 0.0, -1.3)
    for i, at in enumerate((4100, 4350, 4600)):
        if ix.once('f%d' % i, t, at):
            A.fire()
    if 4700 < t < 9000 and random.random() < 0.6:                    # la canalisation crevée crache sa vapeur
        from arena import ray_to_wall
        hx, hy = ray_to_wall(ix.game.map, A.x, A.y, ix.a0 - 1.3, 12.0)
        ix.game.object_renderer.spawn_smoke(hx, hy, A.floor() + 0.4, 1, size=(0.12, 0.25), life=(800, 1400),
                                            color=(220, 230, 240), rise=0.0006, spread=0.1)
    if ix.once('gush', t, 4700):
        ix.sfx('water_gush', 1.0)
        ix.sfx('hiss', 0.8)
    ix.turn(t, 7600, 8400, -1.3, 0.0)
    ix.walk(t, 8600, 12500, (1.0, 0), (2.4, 0))
    if t < 3300:
        ix.over_shoulder(1.0, 0.62, 4.0, 0.5)
    elif t < 7600:
        ix.orbit(-0.4, 1.5, 0.3)
    else:
        ix.orbit(math.pi / 2, 1.6, 0.45)


def script_22(ix, t):
    """VISION THERMIQUE : la créature le traque... il se retourne et tire droit sur nous."""
    A = ix.actor
    g = ix.game
    if t < 7600:
        g.player.flashlight = True
        ix.style = 'thermal'
        ix.show_title = False
        for i, at in enumerate((200, 2600, 5000)):
            if ix.once('hb%d' % i, t, at):
                ix.sfx('heartbeat', 1.0)
        if ix.once('hiss', t, 4600):
            ix.sfx('hiss', 0.7)
        ix.walk(t, 300, 5200, (0, 0), (1.6, 0))                       # il avance, on le suit
        bob = math.sin(t * 0.008) * 0.04                               # la créature rampe, respire
        cx, cy = ix.cam_pos(A.x, A.y, A.a + math.pi + 0.15, _lerp(2.6, 1.7, _seg(t, 0, 6000)))
        if t >= 6000:
            cx, cy = getattr(ix, 'freeze', (cx, cy))
        else:
            ix.freeze = (cx, cy)
        ix.camera(cx, cy, g.map.floor_at(cx, cy) + 0.25 + bob, A.x, A.y, A.floor() + 0.4, fov=ix.base_fov * 1.15)
        if ix.once('fl', t, 6000):
            A.flinch()
            ix.base_a = A.a
        if t >= 6000:                                                  # il nous a entendus !
            target = math.atan2(cy - A.y, cx - A.x)
            A.a = getattr(ix, 'base_a', A.a) + _wrap(target - getattr(ix, 'base_a', A.a)) * _seg(t, 6000, 6300)
        for i, at in enumerate((6500, 6700, 6900, 7100)):
            if ix.once('f%d' % i, t, at):
                A.fire(at=(cx, cy, g.map.floor_at(cx, cy) + 0.3))
                ix.shake(5)
        if ix.once('scream', t, 7100):
            ix.sfx('mv', 1.0)
    elif t < 8000:
        ix.style = None
        ix.white = 1.0 - (t - 7600) / 400
        ix.orbit(0.4, 1.4, 0.35)
    else:
        ix.white = 0.0
        ix.show_title = True
        g.player.flashlight = True
        if ix.once('back', t, 8000):
            ix.back_a = A.a
        A.a = ix.back_a + _wrap(ix.a0 - ix.back_a) * _seg(t, 8000, 9000)
        ix.walk(t, 9300, 12500, (1.6, 0), (2.4, 0))
        ix.orbit(0.4, 1.4, 0.35)


def script_30(ix, t):
    """L'ARRIMAGE : on ne voit pas le soldat, mais son vaisseau qui approche de l'immense station Kepler
    et tire un tunnel d'arrimage pour y entrer."""
    from map import STAGE_KEPLER
    g = ix.game
    A = ix.actor
    A.hidden = True
    ix.end_home = True
    if ix.once('stage', t, 0):
        ix.stage(STAGE_KEPLER)
        ix.ship = FlyingShip(g, (6.0, 22.0), 0.0, z=0.2, scale=1.4)
        ix.props.append(ix.ship)
        ix.sfx('engine', 0.6)
    ship = getattr(ix, 'ship', None)
    if ship is None:
        return
    ship.x = _lerp(6.0, 31.2, 1 - (1 - min(1.0, t / 8600)) ** 2)        # il ralentit en approchant
    ship.z = 0.2 + 0.05 * math.sin(t * 0.002)
    hull = (35.95, 22.0, 0.45)
    ix.tube = (ship, hull, max(0.0, min(1.0, (t - 8800) / 2600)), t)
    if not getattr(ix, 'tube_on', False):
        ix.tube_on = True
        ix.cut_sparks = []
        ix.overlays.append(lambda sc, tt: draw_dock_tube(ix, sc))
    if ix.once('fire', t, 8800):
        ix.sfx('laser', 0.8)
        ix.sfx('hiss', 0.7)
    if ix.once('clamp', t, 11400):                                   # la bague se plaque contre la coque
        ix.sfx('mag_click', 1.0)
        ix.sfx('clunk', 1.0)
        ix.shake(4)
    if 11700 < t < 14300:                                            # découpe de la paroi au chalumeau
        if ix.once('weld', t, 11700):
            ix.weld_ch = None
            s_ = getattr(g.sound, 'weld', None)
            if s_:
                ix.weld_ch = s_.play(-1)
                if ix.weld_ch:
                    ix.weld_ch.set_volume(0.7 * g.sound.sfx_level())
        g.raycasting.flash = max(g.raycasting.flash, random.uniform(0.15, 0.4))
    if ix.once('cut_done', t, 14300):
        ch = getattr(ix, 'weld_ch', None)
        if ch:
            ch.fadeout(200)
        ix.sfx('boom', 0.6)                                          # la plaque découpée tombe à l'intérieur
        ix.sfx('clunk', 0.9)
        ix.shake(6)
        g.object_renderer.spawn_smoke(hull[0] - 0.1, hull[1], hull[2], 10, size=(0.12, 0.3), life=(900, 1600),
                                      color=(200, 190, 180), rise=0.0002, spread=0.15)
    if 14300 < t < 15400 and random.random() < 0.6:                  # l'air fuse à la jonction
        g.object_renderer.spawn_smoke(hull[0] - 0.1, hull[1] + random.uniform(-0.2, 0.2), hull[2], 1,
                                      size=(0.1, 0.2), life=(600, 1000), color=(220, 230, 240), rise=0.0, spread=0.1)
    if ix.once('press', t, 14900):
        ix.sfx('pressurize', 0.8)
        ix.say("Kepler, ici la fregate Helios. Passage ouvert, j'entre.", "HELIOS")
    if ix.once('reply', t, 17000):
        ix.sfx('beep', 0.6)
        ix.say("Bienvenue a bord, soldat. On a besoin de vous.", "STATION KEPLER")
    if t < 3800:                                                     # le vaisseau surgit du fond des étoiles
        ix.camera(32.0, 25.8, 0.75, ship.x, ship.y, ship.z + 0.2, fov=ix.base_fov * 0.8)
    elif t < 7200:                                                   # il défile, la caméra l'accompagne
        ix.camera(ship.x - 1.6, ship.y + 2.6, 0.55, ship.x + 0.4, ship.y, ship.z + 0.25)
    elif t < 11600:                                                  # le tunnel sort du vaisseau (de profil)
        ix.camera(33.4, 25.6, 0.5, 33.6, 22.0, 0.42, fov=ix.base_fov * 0.95)
    else:                                                            # gros plan : il se colle à la passerelle
        ix.camera(_lerp(31.6, 33.6, _seg(t, 11600, 19000)), 24.3, 0.62, 35.2, 22.0, 0.48, fov=ix.base_fov * 0.75)


script_30.dur = 19000


def draw_dock_tube(ix, sc):
    """Tunnel d'arrimage : un tube métallique en accordéon, ombré comme un vrai cylindre, qui sort du flanc du
    vaisseau, se plaque contre la coque, la DÉCOUPE au chalumeau (arc incandescent, gerbes d'étincelles)
    puis pousse la plaque à l'intérieur : on voit le trou éclairé au bout."""
    from fx3d import project
    import raycasting as rcm
    ship, hull, k, t = ix.tube
    if k <= 0:
        return
    k = _ease(k)
    a = (ship.x + 0.75, ship.y, ship.z + 0.32)
    b = (a[0] + (hull[0] - a[0]) * k, a[1] + (hull[1] - a[1]) * k, a[2] + (hull[2] - a[2]) * k)
    R = 0.14
    pa, pb = project(ix.game, *a), project(ix.game, *b)
    if not pa or not pb:
        return
    ra, rb = R * rcm.SCREEN_DIST / pa[2], R * rcm.SCREEN_DIST / pb[2]
    dx, dy = pb[0] - pa[0], pb[1] - pa[1]
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L, dx / L
    strips = 9                                                       # ombrage cylindrique (lumière en haut)
    for i in range(strips):
        u0, u1 = -1 + 2 * i / strips, -1 + 2 * (i + 1) / strips
        um = (u0 + u1) / 2
        lit = 0.25 + 0.75 * max(0.0, math.sqrt(max(0.0, 1 - um * um)) * (0.75 + 0.25 * -um))
        col = (int(90 * lit + 18), int(96 * lit + 18), int(108 * lit + 20))
        poly = [(pa[0] + nx * ra * u0, pa[1] + ny * ra * u0), (pb[0] + nx * rb * u0, pb[1] + ny * rb * u0),
                (pb[0] + nx * rb * u1, pb[1] + ny * rb * u1), (pa[0] + nx * ra * u1, pa[1] + ny * ra * u1)]
        pg.draw.polygon(sc, col, poly)
    n = max(3, int(16 * k))
    for i in range(n + 1):                                           # soufflets de l'accordéon
        u = i / n
        cx, cy = pa[0] + dx * u, pa[1] + dy * u
        r = ra + (rb - ra) * u
        w = max(2, int(r * 0.22))
        pg.draw.line(sc, (28, 30, 36), (cx + nx * r * 1.04, cy + ny * r * 1.04), (cx - nx * r * 1.04, cy - ny * r * 1.04), w)
        pg.draw.line(sc, (150, 156, 168), (cx + nx * r * 1.0 + dx / n * 0.25, cy + ny * r * 1.0 + dy / n * 0.25),
                     (cx + nx * r * 0.4 + dx / n * 0.25, cy + ny * r * 0.4 + dy / n * 0.25), max(1, w // 2))
        if i % 4 == 2:                                               # balises qui clignotent
            on = (t // 300 + i) % 2 == 0
            pg.draw.circle(sc, (255, 190, 60) if on else (90, 60, 20), (int(cx - nx * r * 0.85), int(cy - ny * r * 0.85)),
                           max(2, int(r * 0.13)))
    for cx, cy, r in ((pa[0], pa[1], ra), (pb[0], pb[1], rb)):     # colliers à bandes de danger
        for j in range(6):
            u0 = -1 + j / 3
            col = (230, 190, 40) if j % 2 == 0 else (30, 30, 30)
            p0 = (cx + nx * r * u0, cy + ny * r * u0)
            p1 = (cx + nx * r * (u0 + 1 / 3), cy + ny * r * (u0 + 1 / 3))
            pg.draw.line(sc, col, p0, p1, max(3, int(r * 0.3)))
    # --- au bout : bague, découpe, trou
    ex, ey = pb[0], pb[1]
    rx, ry = rb * 0.42, rb * 1.08
    box = pg.Rect(int(ex - rx), int(ey - ry), max(2, int(rx * 2)), max(2, int(ry * 2)))
    cut = max(0.0, min(1.0, (t - 11700) / 2600))
    if t > 14300:                                                    # trou ouvert : l'intérieur éclairé de la station
        pg.draw.ellipse(sc, (230, 236, 210), box)
        pg.draw.ellipse(sc, (255, 160, 60), box, max(2, int(rb * 0.12)))
    elif cut > 0:
        ang = -math.pi / 2 + cut * math.tau                          # point de découpe qui fait le tour
        steps = max(2, int(40 * cut))
        pts = [(ex + math.cos(-math.pi / 2 + cut * math.tau * q / steps) * rx,
                ey + math.sin(-math.pi / 2 + cut * math.tau * q / steps) * ry) for q in range(steps + 1)]
        pg.draw.lines(sc, (255, 120, 30), False, pts, max(3, int(rb * 0.16)))      # sillon incandescent
        pg.draw.lines(sc, (255, 240, 180), False, pts[-max(2, steps // 4):], max(2, int(rb * 0.08)))
        px, py = ex + math.cos(ang) * rx, ey + math.sin(ang) * ry
        glow = pg.Surface((int(rb * 1.0) + 2, int(rb * 1.0) + 2), pg.SRCALPHA)
        gc = glow.get_width() // 2
        for q, al in ((1.0, 30), (0.55, 80), (0.25, 220)):
            pg.draw.circle(glow, (255, 170, 80, al), (gc, gc), max(1, int(rb * 0.5 * q)))
        sc.blit(glow, (px - gc, py - gc), special_flags=pg.BLEND_RGBA_ADD)
        for _ in range(6):                                           # gerbes d'étincelles
            aa = random.uniform(0, math.tau)
            sp = random.uniform(2, 7)
            ix.cut_sparks.append([px, py, math.cos(aa) * sp, math.sin(aa) * sp - 2, random.randint(8, 22)])
    pg.draw.ellipse(sc, (120, 220, 255) if t < 11400 else (120, 255, 150), box.inflate(4, 4), max(2, int(rb * 0.14)))
    keep = []
    for spk in ix.cut_sparks:                                        # étincelles : gravité, refroidissement
        spk[0] += spk[2]
        spk[1] += spk[3]
        spk[3] += 0.45
        spk[4] -= 1
        if spk[4] > 0:
            c = (255, int(150 + 5 * spk[4]) if spk[4] < 21 else 255, int(60 + 8 * spk[4]) if spk[4] < 24 else 255)
            pg.draw.line(sc, c, (spk[0], spk[1]), (spk[0] - spk[2], spk[1] - spk[3]), 2)
            keep.append(spk)
    ix.cut_sparks = keep[-260:]

def script_31(ix, t):
    """BLIZZARD : sa silhouette sort du blanc ; gros plan sur la buée ; la glace craque."""
    A = ix.actor
    A.breath = True
    ix.tint = ((180, 210, 255), 24)
    if ix.once('wind', t, 50):
        ix.sfx('wind', 0.9)
    if t < 4600:
        ix.white = 1.0 - 0.75 * _seg(t, 300, 4200)
        ix.walk(t, 300, 4400, (-0.4, 0), (1.4, 0))
        ix.fixed(4.2, 0.4, 0.45)
        if ix.once('gust', t, 2000):
            ix.sfx('gust', 1.0)
    elif t < 8600:
        ix.white = 0.18 + 0.1 * math.sin(t * 0.003)
        ix.turn(t, 4700, 5600, 0.0, -0.5)
        if ix.once('crack', t, 6600):
            ix.sfx('clunk', 1.0)
            ix.sfx('boom', 0.4)
            A.flinch()
            ix.shake(6)
            ix.say("La glace est mince ici. Le puits de la mine descend a neuf cents metres.", "RADIO  -  KEPLER")
        ix.turn(t, 6700, 7300, -0.5, 0.0)
        ix.orbit(0.5, 1.15, 0.53, 0.02, fov=ix.base_fov * 0.8)
    else:
        ix.white = 0.25
        ix.walk(t, 8600, 12600, (1.4, 0), (2.8, 0))
        ix.over_shoulder(1.3, 0.5, 6.0, 0.4)


def script_32(ix, t):
    """LE VAISSEAU RESPIRE : le couloir se dilate comme un poumon ; il tire sur une ombre."""
    A = ix.actor
    beat = max(0.0, math.sin(t * 0.0045)) ** 4
    ix.tint = ((40, 160, 70), 14 + 22 * beat)
    if ix.once('drone', t, 100):
        ix.sfx('drone', 0.7)
    for i in range(5):
        if ix.once('hb%d' % i, t, 300 + i * 1400):
            ix.sfx('heartbeat', 0.5)
    fov = ix.base_fov * (1.0 + 0.09 * beat)                            # le couloir respire
    if t < 4400:
        ix.turn(t, 200, 4200, 0.0, math.tau)
        ix.orbit(0.2, 2.1, _lerp(0.25, 1.0, t / 4400), -0.1, fov=fov)
    elif t < 8200:
        ix.turn(t, 4400, 4650, 0.0, 1.1)
        if ix.once('shadow', t, 4400):
            ix.sfx('hiss', 0.9)
            A.flinch()
        for i, at in enumerate((4800, 4950, 5100, 5250, 5400, 5550)):
            if ix.once('f%d' % i, t, at):
                A.fire()
        if ix.once('radio', t, 6400):
            ix.say("Ce vaisseau... il est vivant. Je capte un battement de coeur.", "PROF. OKAFOR")
        ix.over_shoulder(1.1, 0.6, 4.0, 0.45, fov=fov)
    else:
        ix.turn(t, 8200, 8900, 1.1, 0.0)
        ix.walk(t, 8900, 12600, (0, 0), (1.6, 0))
        ix.orbit(-0.5, 1.8, 0.35, fov=fov)


def script_60(ix, t):
    """MIRAGE : l'air tremble, le soleil aveugle ; panoramique sur l'immensité jusqu'à lui, puis la jeep."""
    A = ix.actor
    g = ix.game
    ix.style = 'heat'
    if ix.once('wind', t, 50):
        ix.sfx('wind', 0.9)
    jeep = g.map.cfg.get('jeep')
    if isinstance(jeep, dict):
        jeep = jeep.get('pos')
    rel = 0.0
    if jeep:
        rel = _wrap(math.atan2(jeep[1] - ix.P0[1], jeep[0] - ix.P0[0]) - ix.a0)
    dest = (2.4 * math.cos(rel), 2.4 * math.sin(rel))
    if t < 5200:                                                     # panoramique : le désert... puis lui
        k = _seg(t, 0, 5200)
        A.a = ix.a0 + rel
        cx, cy = ix.point(4.5, -2.5, 0.3)
        to_soldier = math.atan2(A.y - cy, A.x - cx)
        a = to_soldier + _lerp(-1.9, 0.0, k)
        ix.camera(cx, cy, g.map.floor_at(cx, cy) + 0.9, cx + math.cos(a) * 6, cy + math.sin(a) * 6,
                  A.floor() + 0.35, fov=ix.base_fov * 1.05)
    elif t < 9000:
        if ix.once('line', t, 5400):
            ix.say("Trois centrales. Une jeep. Aucun renfort.", "")
        ix.walk(t, 5300, 10500, (0, 0), dest)
        ix.orbit(-math.pi / 2 - 0.2, 2.4, 0.3, 0.05)
    else:
        ix.walk(t, 5300, 10500, (0, 0), dest)
        ix.over_shoulder(1.4, 0.7, 8.0, 0.5)


def script_70(ix, t):
    """LE SAS : dehors sur la coque, il entre dans la cabine de décompression ; la porte se ferme, gyrophare,
    l'air siffle, la jauge monte... vert : la porte intérieure s'ouvre et il entre dans l'épave."""
    A = ix.actor
    g = ix.game
    ix.end_home = True
    OUT, IN = (22, 20), (18, 20)
    ix.close_after = (OUT, IN)                                       # (le sas se referme pour la partie)
    if ix.once('start', t, 0):
        A.x, A.y, A.a = 26.0, 20.5, math.pi
    if t < 4700:                                                     # --- dehors, sur la coque
        if ix.once('breath', t, 100):
            ix.sfx('helmet_breath', 0.8)
        ix.walk_abs(t, 200, 3000, (26.0, 20.5), (23.1, 20.5))
        if ix.once('open1', t, 2600):
            g.map.open_door(OUT)
            ix.sfx('door', 0.7)
        ix.walk_abs(t, 3300, 4600, (23.1, 20.5), (20.5, 20.5))
        if t < 3300:
            ix.look_from(28.2, 19.35, 0.45, 24.0, 20.5, 0.45, fov=ix.base_fov * 0.95)
        else:
            ix.orbit(math.pi * 0.85, 1.5, 0.6)
    elif t < 10200:                                                  # --- la cabine : décompression
        if ix.once('close1', t, 4700):
            g.map.close_door(OUT)
            ix.sfx('door', 0.6)
        A.a = math.pi + 0.5 * math.sin((t - 4700) * 0.0015) * (1 if t < 7500 else 0)
        beat = 0.5 + 0.5 * math.sin(t * 0.012)
        ix.tint = ((220, 20, 0), 30 + 50 * beat)
        if ix.once('alarm', t, 5000):
            ix.sfx('alarm', 0.5)
        if ix.once('press', t, 5600):
            ix.sfx('pressurize', 1.0)
            ix.sfx('hiss', 0.8)
        if 5600 < t < 9400 and random.random() < 0.5:                 # l'air qui entre : jets de vapeur
            for sx in (19.3, 21.7):
                g.object_renderer.spawn_smoke(sx, random.uniform(19.4, 21.6), 0.05, 1, size=(0.12, 0.25),
                                              life=(800, 1400), color=(225, 230, 240), rise=0.0009, spread=0.08)
        ix.ui = ("SAS  -  PRESSURISATION", _seg(t, 5600, 9600), (255, 120, 90))
        if t < 7600:
            ix.look_from(19.25, 19.25, 0.95, A.x, A.y, A.floor() + 0.35, fov=ix.base_fov * 1.1)
        else:
            ix.orbit(0.5, 0.95, 0.5, 0.0, fov=ix.base_fov * 0.9)
    else:                                                            # --- vert : il entre dans l'épave
        ix.tint = ((0, 200, 60), max(0, 50 - (t - 10200) * 0.03))
        if t < 11400:
            ix.ui = ("SAS  -  PRESSION OK", None, (120, 255, 140))
        if ix.once('green', t, 10200):
            ix.sfx('online_chime', 0.8)
            g.map.open_door(IN)
            ix.sfx('door', 0.8)
        ix.walk_abs(t, 10700, 13200, (20.5, 20.5), (16.8, 20.5))
        ix.look_from(15.0, 21.3, 0.38, A.x, A.y, A.floor() + 0.4)
        if ix.once('suit', t, 11600):
            ix.say("Pression : normale. Oxygene : 100 %. L'epave est a toi, soldat.", "COMBINAISON")


script_70.dur = 14500

def script_80(ix, t):
    """1931 : film muet, cartons ; une comptine... il se retourne d'un coup. Personne."""
    A = ix.actor
    ix.game.player.flashlight = True
    ix.beam = True
    ix.style = 'film'
    ix.show_title = False
    if t < 2200:
        ix.card = "ASILE KRONOS\nferme par decret en 1931."
    elif t < 5600:
        ix.walk(t, 2200, 5400, (0, 0), (1.3, 0))
        ix.over_shoulder(1.1, 0.62, 4.0, 0.45)
        if ix.once('murmur', t, 4200):
            ix.sfx('crackle', 0.6)
    elif t < 7000:
        ix.card = "Quelqu'un chantonne...\n\"une souris verte...\""
    elif t < 9300:
        if ix.once('turn', t, 7600):
            A.flinch()
            ix.sfx('heartbeat', 1.0)
        A.place(*ix.point(1.3, 0))
        ix.turn(t, 7600, 7900, 0.0, math.pi)                           # il se retourne d'un coup
        ix.orbit(0.25, 1.2, 0.5)
    elif t < 10600:
        ix.card = "... il n'y avait personne."
    else:
        ix.turn(t, 10600, 11400, math.pi, 0.0)
        ix.walk(t, 11400, 12800, (1.3, 0), (2.0, 0))
        ix.orbit(-math.pi / 2, 1.5, 0.45)


def script_81(ix, t):
    """NOIR TOTAL : seuls ses tirs éclairent la scène... et il n'est jamais au même endroit."""
    A = ix.actor
    g = ix.game
    ix.dark = t < 9400
    ix.show_title = t > 9400
    spots = [(0.0, 0.0, 0.0), (0.8, -0.8, -0.9), (1.5, 0.6, 0.7), (0.6, 1.0, 1.9), (2.0, -0.3, -0.3)]
    cam = ix.point(3.6, 0.5, 0.3)
    for i, (f, r, face) in enumerate(spots):
        at = 900 + i * 1700
        if t >= at and t < 9400:
            A.place(*ix.point(f, r), face=ix.a0 + face)
        for j in range(3):
            if ix.once('f%d_%d' % (i, j), t, at + 400 + j * 160):
                A.fire()
    if ix.once('roar', t, 7800):
        ix.sfx('mv', 0.8)
    if t < 9400:
        g.player.flashlight = False
        lx, ly = ix.point(1.0, 0.0)
        ix.camera(cam[0], cam[1], g.map.floor_at(*cam) + 0.55, lx, ly, g.map.floor_at(lx, ly) + 0.3)
        if ix.once('breath', t, 200):
            ix.sfx('helmet_breath', 0.8)
    else:
        g.player.flashlight = True
        ix.walk(t, 9600, 12600, spots[-1][:2], (2.8, 0))
        ix.orbit(0.5, 1.5, 0.4)


def script_90(ix, t):
    """LA LAMPE : il entre dans la Ruche plongée dans le noir, s'arrête, porte la main à son casque...
    la lampe grésille, clignote, puis s'allume et révèle les murs de chair qui battent. Quelque chose bouge :
    il arrose les ténèbres, puis avance dans le faisceau."""
    A = ix.actor
    g = ix.game
    p = g.player
    beat = max(0.0, math.sin(t * 0.006)) ** 6
    for i in range(10):
        if ix.once('hb%d' % i, t, 300 + i * 1047):
            ix.sfx('heartbeat', 0.8)
    if t < 4200:                                                     # --- dans le noir
        ix.light = 0.07 + 0.05 * beat
        p.flashlight = False
        ix.tint = ((120, 0, 20), 10 + 30 * beat)
        ix.walk(t, 300, 3800, (0, 0), (1.2, 0))
        ix.over_shoulder(1.05, 0.6, 5.0, 0.45)
        if ix.once('breath', t, 400):
            ix.sfx('helmet_breath', 0.8)
    elif t < 6300:                                                   # --- il allume sa lampe
        if ix.once('hand', t, 4200):
            A.flinch()                                               # (la main monte au casque)
        if ix.once('click', t, 4600):
            ix.sfx('mag_click', 1.0)
            ix.sfx('hud_tick', 0.8)
        u = t - 4600
        p.flashlight = u > 0                                         # (grésillement + filament : voir lamp())
        lvl = g.object_renderer.lamp()[0] if u > 0 else 0.0
        ix.light = 0.06 + 0.32 * lvl if u < 1000 else _lerp(0.38, 0.45, _seg(t, 5600, 6300))
        ix.beam = u > 0
        ix.tint = ((120, 0, 20), 8 + 20 * beat)
        ix.orbit(0.55, 1.2, 0.5, 0.0, fov=ix.base_fov * 0.85)        # de trois-quarts face : on voit la lampe
        ix.lamp_glow = lvl > 0.3
    elif t < 9600:                                                   # --- le faisceau révèle la Ruche
        p.flashlight = True
        ix.lamp_glow = False
        ix.beam = True
        ix.light = 0.45
        ix.tint = ((140, 10, 30), 6 + 26 * beat)
        ix.turn(t, 6300, 7600, 0.0, -0.7)                            # il balaie la pièce de sa lampe
        ix.turn(t, 7600, 8800, -0.7, 0.45)
        if ix.once('roar', t, 8200):
            ix.sfx('boss_roar', 0.6)
            ix.shake(6)
            A.flinch()
        for i in range(8):
            if ix.once('f%d' % i, t, 8700 + i * 120):
                A.fire()
        ix.over_shoulder(0.95, 0.6, 5.0, 0.45)
    else:                                                            # --- il avance dans le faisceau
        p.flashlight = True
        ix.beam = True
        ix.light = 0.45
        ix.turn(t, 9600, 10200, 0.45, 0.0)
        if ix.once('obj', t, 10000):
            ix.say("Six nids. Six charges. Et pas une balle de trop.", "")
        ix.walk(t, 10200, 13000, (1.2, 0), (2.4, 0))
        ix.orbit(-math.pi / 2 - 0.3, 1.6, 0.42)


script_90.dur = 13600

def script_100(ix, t):
    """RALENTI : la marche du héros vers la caméra ; le Dévoreur rugit ; le temps reprend."""
    A = ix.actor
    g = ix.game
    ix.style = 'slowmo'
    ix.tint = ((120, 0, 0), 10 + 26 * max(0.0, math.sin(t * 0.005)) ** 8)
    if t < 7400:
        ix.timescale = 0.4
        for i, at in enumerate((100, 2500, 4900)):
            if ix.once('hb%d' % i, t, at):
                ix.sfx('heartbeat', 1.0)
        ix.walk(t, 0, 7000, (0, 0), (2.4, 0), smooth=False)
        best = next((w for w in ('plasma', 'mitrailleur', 'shotgun') if w in g.weapon.unlocked_weapons), A.weapon)
        if ix.once('swap', t, 3600):
            A.set_weapon(best)
            ix.sfx('mag_click', 0.9)
        cam = ix.point(4.2, 0.3, 0.3)
        hx, hy, hz = A.head()
        ix.camera(cam[0], cam[1], g.map.floor_at(*cam) + 0.12, hx, hy, hz - 0.1, fov=ix.base_fov * 0.8)
    else:
        ix.timescale = 1.0
        if ix.once('roar', t, 7400):
            ix.sfx('boss_roar', 1.0)
            ix.shake(16)
            ix.say("C'est ici que tout se termine.", "")
        k = _seg(t, 7400, 12500)
        cx, cy = ix.cam_pos(A.x, A.y, A.a + math.pi, _lerp(1.4, 0.6, k))
        lx, ly = A.x + math.cos(A.a) * 8, A.y + math.sin(A.a) * 8
        ix.camera(cx, cy, g.map.floor_at(cx, cy) + _lerp(0.6, 1.8, k), lx, ly, _lerp(0.9, 0.4, k))


SCRIPTS = {1: script_1, 10: script_10, 20: script_20, 21: script_21, 22: script_22, 30: script_30, 31: script_31,
           32: script_32, 60: script_60, 70: script_70, 80: script_80, 90: script_90, 100: script_100}
