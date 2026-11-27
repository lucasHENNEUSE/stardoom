import pygame as pg
import numpy as np
import math
import random
from settings import *
from map import MIRROR, MIRROR_Z, MIRROR_U

BLEND_MULT = pg.BLEND_RGB_MULT
MAX_STEPS = 80
RAY_IDX = np.arange(NUM_RAYS, dtype=np.float64)
SLIME = 10   # texture des parois des fosses toxiques
STAIR_RISER = 3              # contremarches / linteaux de la cage d'escalier (identiques partout)
STAIR_RGB = (74, 70, 68)     # couleur des marches (indépendante du niveau)
LIFT_SIDE = 130              # flanc de la plateforme d'ascenseur (acier à bandes de danger)
LIFT_RGB = (70, 68, 60)      # dessus de la plateforme (tôle larmée)
VOID_WALL = 131              # bord de carte invisible (niveaux dans le vide spatial : on voit les étoiles)
# teinte de chaque marche (alternée pour bien voir les nez de marche), indexée par la hauteur
# modulo 1 étage : la même marche a la même teinte dans les deux niveaux reliés
STAIR_SHADE = (1.0, 0.86, 0.72, 1.0, 0.72)


def stair_boost(cf):
    return STAIR_SHADE[int(round((cf % 1.0) * 5)) % 5]
# reflet du joueur dans les miroirs (image = haut du corps, du casque à la taille)
REFL_IMAGE = 'resources/sprites/mirroir/0.png'
REFL_H = 0.50        # hauteur (en m) de l'image dans le monde
REFL_EYE = 0.23      # position des yeux dans l'image (fraction depuis le haut)


class RayCasting:
    """Lancer de rayons vectorisé (numpy) avec hauteurs de sol / plafond par case.

    1. DDA numpy : les 500 rayons avancent en parallèle ; on note chaque changement
       de hauteur rencontré (marche, estrade, fosse, plafond) et le mur final.
    2. Pour chaque colonne, on parcourt ces changements du plus proche au plus lointain
       avec une "fenêtre" verticale (ytop..ybot) qui se referme : contremarches,
       dessus d'estrades, liquide toxique et plafonds sont dessinés sans se chevaucher.
    """
    DYNAMIC = (20, 60, 98, 99, 133, 134)  # portes / herses / cabine d'ascenseur : contenu animé => pas de cache

    def __init__(self, game):
        self.game = game
        self.ray_casting_result = []
        self.depths = [MAX_DEPTH] * NUM_RAYS
        self.objects_to_render = []
        self.spans = []
        self.textures = self.game.object_renderer.wall_textures
        self._col_cache = {}
        self._q_cache = {}
        self._c_cache = {}
        self.horizon = HALF_HEIGHT
        self.eye = 0.5
        self.flash = 0.0
        self.shake = 0.0
        self.shake_offset = (0.0, 0.0)
        self.fire_flicker = 1.0
        self.light_mult = 1.0
        self._flicker_until = 0
        self.fog_color = (0, 0, 0)
        self.alias = {20: 'door_s', 60: 'gate_s'}      # portes / herses vues comme murs : textures fixes
        self.door_rays = {}
        self._grid_version = None
        self._grid_map = None
        self._reflections = {}
        self._refl_cache = {}
        try:
            img = pg.image.load(REFL_IMAGE).convert_alpha()
            img = img.subsurface(img.get_bounding_rect()).copy()
            self._refl_base = pg.transform.flip(img, True, False)   # un miroir inverse gauche / droite
        except Exception:
            self._refl_base = None
        self.set_level_params()

    def set_level_params(self):
        cfg = self.game.map.cfg
        self.fog_color = cfg.get('fog', (0, 0, 0))
        self.floor_rgb = cfg.get('floor', (60, 60, 60))
        self.ceil_rgb = cfg.get('ceiling', (15, 15, 20))
        self.riser_tex = cfg.get('riser', 1)
        self.water = cfg.get('liquid_kind') == 'water'
        self.blood = cfg.get('liquid_kind') == 'blood'
        self.pit_tex = cfg.get('riser', 1) if (self.water or self.blood) else SLIME
        self._col_cache.clear()                 # (la paroi secrète change d'aspect selon le niveau)
        self._grid_version = None

    def rebuild_grid(self):
        gmap = self.game.map
        grid = np.zeros((gmap.rows + 2, gmap.cols + 2), np.int16)
        for (x, y), v in gmap.world_map.items():
            grid[y + 1, x + 1] = v if isinstance(v, int) else 1
        self.grid = grid
        self._grid_version = gmap.version
        self._grid_map = gmap

    # --------------------------------------------------------------- effets
    @staticmethod
    def fog_factor(depth):
        t = (depth - FOG_START) / (FOG_END - FOG_START)
        if t <= 0:
            return 0.0
        if t >= 1:
            return 0.94
        return t * t * (3 - 2 * t) * 0.94

    def add_shake(self, amount):
        amount *= self.game.options['screen_shake']
        if amount <= 0:
            return
        self.shake = min(16.0 * self.game.options['screen_shake'], self.shake + amount)

    def update_effects(self):
        dt = self.game.delta_time
        now = pg.time.get_ticks()
        self.flash = max(0.0, self.flash - dt * 0.004)
        self.shake = max(0.0, self.shake - dt * 0.03)
        if self.shake > 0.1:
            self.shake_offset = (random.uniform(-1, 1) * self.shake, random.uniform(-1, 1) * self.shake)
        else:
            self.shake_offset = (0.0, 0.0)
        f = 0.82 + 0.12 * math.sin(now * 0.017) + 0.06 * math.sin(now * 0.041 + 1.3)
        self.fire_flicker = round(f * 16) / 16
        if self.game.map.cfg.get('flicker'):
            if now < self._flicker_until:
                self.light_mult = 0.35 if (now // 70) % 3 == 0 else 1.0
            else:
                self.light_mult = 1.0
                if random.random() < dt * 0.00012:
                    self._flicker_until = now + random.randint(250, 900)
        else:
            self.light_mult = 1.0
        p = self.game.player
        cfg = self.game.map.cfg
        ind = cfg.get('indoor_fog')
        if ind:                                       # dans un bâtiment : brouillard sombre, pas de sable
            inside = any(x0 <= p.x < x1 + 1 and y0 <= p.y < y1 + 1 for x0, y0, x1, y1 in cfg.get('indoor', []))
            want = tuple(ind) if inside else tuple(cfg.get('fog', (0, 0, 0)))
            if want != tuple(self.fog_color):
                self.fog_color = want
                self._c_cache.clear()
                self._q_cache.clear()
                self._col_cache.clear()
        self.horizon = int(HALF_HEIGHT + p.pitch + p.recoil + self.shake_offset[1])
        self.eye = p.eye_z

    # --------------------------------------------------------------- lancer de rayons
    def ray_cast(self):
        gmap = self.game.map
        if self._grid_version != gmap.version or self._grid_map is not gmap:
            self.rebuild_grid()
        grid = self.grid
        fh_np, ch_np, liq_np = gmap.fh_np, gmap.ch_np, gmap.liq_np
        facing_np, base_np = gmap.facing_np, gmap.base_np
        rows, cols = grid.shape
        player = self.game.player
        ox, oy = player.x, player.y
        pa = player.angle

        angles = pa - HALF_FOV + 0.0001 + RAY_IDX * DELTA_ANGLE
        dx = np.cos(angles)
        dy = np.sin(angles)
        dx = np.where(np.abs(dx) < 1e-9, 1e-9, dx)
        dy = np.where(np.abs(dy) < 1e-9, 1e-9, dy)
        ddx = np.abs(1.0 / dx)
        ddy = np.abs(1.0 / dy)
        step_x = np.where(dx > 0, 1, -1).astype(np.int32)
        step_y = np.where(dy > 0, 1, -1).astype(np.int32)
        mx0, my0 = int(ox), int(oy)
        map_x = np.full(NUM_RAYS, mx0, np.int32)
        map_y = np.full(NUM_RAYS, my0, np.int32)
        side_x = np.where(dx > 0, (mx0 + 1 - ox) * ddx, (ox - mx0) * ddx)
        side_y = np.where(dy > 0, (my0 + 1 - oy) * ddy, (oy - my0) * ddy)
        side = np.zeros(NUM_RAYS, np.int8)
        tex = np.ones(NUM_RAYS, np.int16)
        decal = np.zeros(NUM_RAYS, bool)
        wbase = np.zeros(NUM_RAYS, np.int16)
        f0 = float(fh_np[my0 + 1, mx0 + 1])
        c0 = float(ch_np[my0 + 1, mx0 + 1])
        l0 = int(liq_np[my0 + 1, mx0 + 1])
        pf = np.full(NUM_RAYS, f0, np.float32)
        pc = np.full(NUM_RAYS, c0, np.float32)
        pl = np.full(NUM_RAYS, l0, np.uint8)
        wall_f = np.zeros(NUM_RAYS, np.float32)
        wall_c = np.ones(NUM_RAYS, np.float32)
        # portes / herses : le rayon les note puis CONTINUE (on voit la pièce derrière pendant l'ouverture)
        door_d = np.full(NUM_RAYS, -1.0)
        door_side = np.zeros(NUM_RAYS, np.int8)
        door_tex = np.zeros(NUM_RAYS, np.int16)
        door_cx = np.zeros(NUM_RAYS, np.int32)
        door_cy = np.zeros(NUM_RAYS, np.int32)
        door_pf = np.zeros(NUM_RAYS, np.float32)
        ev = [[] for _ in range(9)]

        active = np.arange(NUM_RAYS)
        steps_max = gmap.cfg.get('view_steps', MAX_STEPS)      # (désert : l'horizon se perd dans la brume)
        for _ in range(steps_max):
            go_x = side_x[active] < side_y[active]
            ax = active[go_x]
            ay = active[~go_x]
            side_x[ax] += ddx[ax]
            map_x[ax] += step_x[ax]
            side[ax] = 0
            side_y[ay] += ddy[ay]
            map_y[ay] += step_y[ay]
            side[ay] = 1
            mxa = map_x[active]
            mya = map_y[active]
            gx = np.clip(mxa + 1, 0, cols - 1)
            gy = np.clip(mya + 1, 0, rows - 1)
            outside = (mxa < -1) | (mxa > cols - 2) | (mya < -1) | (mya > rows - 2)
            val = grid[gy, gx]
            h = (val > 0) | outside
            dh = ((val == 20) | (val == 60)) & ~outside & (door_d[active] < 0)
            if dh.any():
                di = active[dh]
                sd = side[di]
                door_d[di] = np.where(sd == 0, side_x[di] - ddx[di], side_y[di] - ddy[di])
                door_side[di] = sd
                door_tex[di] = val[dh]
                door_cx[di] = mxa[dh]
                door_cy[di] = mya[dh]
                door_pf[di] = fh_np[gy[dh], gx[dh]]       # (sol de la case de la porte, pas celui d'où vient le rayon)
                h = h & ~dh
            opn = ~h
            if opn.any():
                ia = active[opn]
                gyo, gxo = gy[opn], gx[opn]
                nf = fh_np[gyo, gxo]
                nc = ch_np[gyo, gxo]
                nl = liq_np[gyo, gxo]
                chg = (nf != pf[ia]) | (nc != pc[ia]) | (nl != pl[ia])
                if chg.any():
                    ic = ia[chg]
                    sa = side[ic]
                    dcross = np.where(sa == 0, side_x[ic] - ddx[ic], side_y[ic] - ddy[ic])
                    cross = np.where(sa == 0, (oy + dy[ic] * dcross) % 1.0, (ox + dx[ic] * dcross) % 1.0)
                    toff = (cross * (TEXTURE_SIZE - 1)).astype(np.int32)
                    for lst, arr in zip(ev, (ic, dcross, pf[ic], pc[ic], pl[ic], nf[chg], nc[chg], nl[chg], toff)):
                        lst.append(arr)
                    pf[ic] = nf[chg]
                    pc[ic] = nc[chg]
                    pl[ic] = nl[chg]
            if h.any():
                hi = active[h]
                hv = val[h]
                hv = np.where(hv > 0, hv, 1)
                # une image murale ne s'affiche que sur sa face "avant"
                fcode = facing_np[gy[h], gx[h]]
                sh = side[hi]
                face = np.where(sh == 0, np.where(step_x[hi] > 0, 1, 2), np.where(step_y[hi] > 0, 3, 4))
                is_front = (fcode > 0) & (fcode == face)
                wrong = (fcode > 0) & (fcode != face)
                hv = np.where(wrong, base_np[gy[h], gx[h]], hv)
                tex[hi] = hv
                # images, portes, herses : hautes d'1 m seulement, mur neutre au-dessus
                decal[hi] = is_front | (hv == 20) | (hv == 60)
                wbase[hi] = base_np[gy[h], gx[h]]
                wall_f[hi] = pf[hi]
                wall_c[hi] = pc[hi]
                active = active[~h]
                if active.size == 0:
                    break

        dist = np.where(side == 0, side_x - ddx, side_y - ddy)
        lost = None
        if steps_max < MAX_STEPS and active.size:           # rayons perdus dans la brume : mur noyé de brouillard
            dist[active] = np.maximum(dist[active], FOG_END + 2)
            lost = active.copy()
        dist = np.maximum(dist, 1e-4)
        hit_x = ox + dx * dist
        hit_y = oy + dy * dist
        frac = np.where(side == 0, hit_y % 1.0, hit_x % 1.0)
        offset = np.where(side == 0, np.where(dx > 0, frac, 1 - frac), np.where(dy > 0, 1 - frac, frac))
        off_x = np.clip((offset * (TEXTURE_SIZE - 1)).astype(np.int32), 0, TEXTURE_SIZE - 1)
        cosv = np.cos(pa - angles)
        depth = dist * cosv
        self.ray_dx, self.ray_dy, self.ray_cos = dx.astype(np.float32), dy.astype(np.float32), cosv.astype(np.float32)

        lx = np.clip((hit_x - dx * 0.02).astype(np.int32), 0, gmap.cols - 1)
        ly = np.clip((hit_y - dy * 0.02).astype(np.int32), 0, gmap.rows - 1)
        light = (np.asarray(gmap.ambient, np.float32) + self.flash
                 + gmap.light_static_np[ly, lx] + gmap.light_fire_np[ly, lx] * self.fire_flicker)
        lvl, warm, off = self.game.object_renderer.lamp()
        if lvl > 0.02:
            # lampe torche du casque : cône lumineux (qui traîne un peu quand on tourne), faiblit avec la distance
            cone = np.exp(-((RAY_IDX - HALF_NUM_RAYS - off / SCALE) / (NUM_RAYS * 0.15)) ** 2)
            fl = (cone * np.clip(1.25 - dist / 10.0, 0, 1) * 1.25 * lvl).astype(np.float32)
            light = light + fl[:, None] * np.array((1.0, 0.96 - 0.35 * warm, 0.82 - 0.55 * warm), np.float32)
        t = np.clip((depth - FOG_START) / (FOG_END - FOG_START), 0, 1)
        fog = t * t * (3 - 2 * t) * 0.94
        k = (1.0 - fog) * self.light_mult * 255 * np.where(side == 1, SIDE_SHADE, 1.0)
        rgb = np.minimum(light * k[:, None], 255).astype(np.int32)
        rgb = np.where(rgb > 243, 255, rgb & 0xF0)
        q = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]

        self.compute_doors(door_d, door_side, door_tex, door_cx, door_cy, door_pf, dx, dy, ox, oy, cosv,
                           light_base=(gmap, player), depth=depth)

        ex, ey = map_x.copy(), map_y.copy()               # une porte fermée arrête aussi l'exploration
        for ray, info in self.door_rays.items():
            if info[6]:
                ex[ray], ey[ray] = info[3]
        gmap.explored.update(zip(ex.tolist(), ey.tolist()))
        self.hit_mx, self.hit_my = map_x, map_y
        wall_depths = depth.tolist()                     # vraie distance du mur (pour le dessiner)
        self.depths = list(wall_depths)                  # distance d'occultation (sprites, particules)
        for ray, info in self.door_rays.items():         # une porte fermée cache ce qui est derrière
            if info[6]:
                self.depths[ray] = min(self.depths[ray], info[0])
        self.ray_casting_result = [(d,) for d in self.depths]
        if lost is not None:                              # rien au bout : pas de mur noir, juste l'horizon
            tex[lost] = VOID_WALL
        self.cols_data = list(zip(wall_depths, tex.tolist(), off_x.tolist(), q.tolist(),
                                  wall_f.tolist(), wall_c.tolist(), decal.tolist(), wbase.tolist()))
        self.player_cell = (f0, c0, l0)

        # événements triés par rayon puis par distance
        if ev[0]:
            er = np.concatenate(ev[0])
            ed = np.concatenate(ev[1]) * cosv[er]
            order = np.lexsort((ed, er))
            er = er[order]
            self.ev = [er.tolist(), ed[order].tolist()] + [np.concatenate(a)[order].tolist() for a in ev[2:]]
            counts = np.bincount(er, minlength=NUM_RAYS)
            self.ev_start = np.concatenate(([0], np.cumsum(counts))).tolist()
        else:
            self.ev = None
            self.ev_start = None

    # --------------------------------------------------------------- colonnes
    def _shaded_col(self, texture_id, offset_x, q, reps=1):
        """Colonne 1 x (256 x reps) déjà ombrée (et répétée pour les murs hauts)."""
        target = self.alias.get(texture_id, texture_id)
        key = (target, offset_x, q, reps)
        col = self._col_cache.get(key)
        if col is None:
            base = self.textures[target].subsurface(offset_x, 0, 1, TEXTURE_SIZE)
            if reps == 1:
                col = base.copy()
            else:
                col = pg.Surface((1, TEXTURE_SIZE * reps), 0, base)
                for i in range(reps):
                    col.blit(base, (0, i * TEXTURE_SIZE))
            m = (q >> 16, (q >> 8) & 255, q & 255)
            if m != (255, 255, 255):
                col.fill(m, special_flags=BLEND_MULT)
            if texture_id not in self.DYNAMIC:
                if len(self._col_cache) > 60000:
                    self._col_cache.clear()
                self._col_cache[key] = col
        return col

    def _textured(self, x, tex_id, off_x, q, z_top, z_bot, d, ytop, ybot, reps=1):
        """Colonne texturée entre deux hauteurs, découpée dans la fenêtre visible."""
        k = SCREEN_DIST / d
        horizon, eye = self.horizon, self.eye
        yt = horizon - (z_top - eye) * k
        yb = horizon - (z_bot - eye) * k
        vt = yt if yt > ytop else ytop
        vb = yb if yb < ybot else ybot
        if vb - vt < 1:
            return
        src = self._shaded_col(tex_id, off_x, q, reps)
        total = TEXTURE_SIZE * reps
        span = yb - yt
        ty0 = int((vt - yt) / span * total)
        if ty0 > total - 1:
            ty0 = total - 1
        th = int((vb - yt) / span * total) - ty0 + 1
        if th > total - ty0:
            th = total - ty0
        if th < 1:
            th = 1
        if ty0 == 0 and th == total:
            col = pg.transform.scale(src, (SCALE, int(vb - vt) + 1))
        else:
            col = pg.transform.scale(src.subsurface(0, ty0, 1, th), (SCALE, int(vb - vt) + 1))
        self.objects_to_render.append((d, col, (x, int(vt))))

    def compute_doors(self, door_d, door_side, door_tex, door_cx, door_cy, door_pf, dx, dy, ox, oy, cosv,
                      light_base, depth):
        """Infos de dessin des portes / herses vues par chaque rayon :
        ray -> (profondeur, texture, u, case, sol, q, pleine)  (pleine = la porte cache ce qui est derrière)"""
        self.door_rays = {}
        idx = np.nonzero(door_d >= 0)[0]
        if idx.size == 0:
            return
        gmap, player = light_base
        dd = np.maximum(door_d[idx], 1e-4)
        hx = ox + dx[idx] * dd
        hy = oy + dy[idx] * dd
        sd = door_side[idx]
        frac = np.where(sd == 0, hy % 1.0, hx % 1.0)
        u = np.where(sd == 0, np.where(dx[idx] > 0, frac, 1 - frac), np.where(dy[idx] > 0, 1 - frac, frac))
        pdepth = dd * cosv[idx]
        lx = np.clip((hx - dx[idx] * 0.02).astype(np.int32), 0, gmap.cols - 1)
        ly = np.clip((hy - dy[idx] * 0.02).astype(np.int32), 0, gmap.rows - 1)
        light = (np.asarray(gmap.ambient, np.float32) + self.flash
                 + gmap.light_static_np[ly, lx] + gmap.light_fire_np[ly, lx] * self.fire_flicker)
        lvl, warm, off = self.game.object_renderer.lamp()
        if lvl > 0.02:
            cone = np.exp(-((idx - HALF_NUM_RAYS - off / SCALE) / (NUM_RAYS * 0.15)) ** 2)
            fl = (cone * np.clip(1.25 - dd / 10.0, 0, 1) * 1.25 * lvl).astype(np.float32)
            light = light + fl[:, None] * np.array((1.0, 0.96, 0.82), np.float32)
        t = np.clip((pdepth - FOG_START) / (FOG_END - FOG_START), 0, 1)
        fog = t * t * (3 - 2 * t) * 0.94
        k = (1.0 - fog) * self.light_mult * 255 * np.where(sd == 1, SIDE_SHADE, 1.0)
        rgb = np.minimum(light * k[:, None], 255).astype(np.int32)
        rgb = np.where(rgb > 243, 255, rgb & 0xF0)
        q = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]
        doors = gmap.doors
        anims = gmap.gate_anims
        for j, ray in enumerate(idx.tolist()):
            cell = (int(door_cx[ray]), int(door_cy[ray]))
            tex = int(door_tex[ray])
            if tex == 20:
                ue = float(u[j]) + doors.get(cell, {}).get('offset', 0.0)
                solid = ue < 1.0
            else:
                ue = float(u[j])
                solid = anims.get(cell, 0.0) < 0.05
            self.door_rays[ray] = (float(pdepth[j]), tex, ue, cell, float(door_pf[ray]), int(q[j]), solid)

    def _draw_door(self, x, door, ytop, ybot):
        """Porte qui coulisse sur le côté / herse qui monte : seule la partie encore fermée est dessinée,
        le reste laisse voir la pièce derrière."""
        depth, tex, u, cell, wf, q, solid = door
        gmap = self.game.map
        if cell not in gmap.world_map:
            return
        T = TEXTURE_SIZE
        if tex == 20:
            if u >= 1.0:
                return
            self._textured(x, 'door_s', min(T - 1, int(u * (T - 1))), q, wf + 1.0, wf, depth, ytop, ybot)
        else:
            g = gmap.gate_anims.get(cell, 0.0)
            self._textured_part(x, 'gate_s', min(T - 1, int(u * (T - 1))), q, wf + 1.0, wf + g, depth,
                                ytop, ybot, g)

    def _textured_part(self, x, tex_id, off_x, q, z_top, z_bot, d, ytop, ybot, v0):
        """Comme _textured, mais seules les lignes de texture v0..1 sont étirées entre z_top et z_bot."""
        k = SCREEN_DIST / d
        yt = self.horizon - (z_top - self.eye) * k
        yb = self.horizon - (z_bot - self.eye) * k
        vt = yt if yt > ytop else ytop
        vb = yb if yb < ybot else ybot
        if vb - vt < 1 or yb - yt < 0.5:
            return
        src = self._shaded_col(tex_id, off_x, q)
        T = TEXTURE_SIZE
        r0 = v0 * T
        span = yb - yt
        ty0 = int(r0 + (vt - yt) / span * (T - r0))
        ty0 = min(ty0, T - 1)
        th = max(1, min(T - ty0, int(r0 + (vb - yt) / span * (T - r0)) - ty0 + 1))
        col = pg.transform.scale(src.subsurface(0, ty0, 1, th), (SCALE, int(vb - vt) + 1))
        self.objects_to_render.append((d, col, (x, int(vt))))

    def _simple_q(self, d, mult=1.0):
        key = (int(d * 6), mult, self.light_mult, self.flash > 0.05)
        q = self._q_cache.get(key)
        if q is not None:
            return q
        d = key[0] / 6 + 0.08
        fog = self.fog_factor(d)
        ar, ag, ab = self.game.map.ambient
        s = (1.0 - fog) * self.light_mult * 255 * mult
        r = min(255, int((ar + self.flash) * s)) & 0xF8
        g = min(255, int((ag + self.flash) * s)) & 0xF8
        b = min(255, int((ab + self.flash) * s)) & 0xF8
        q = (r << 16) | (g << 8) | b
        if len(self._q_cache) > 2000:
            self._q_cache.clear()
        self._q_cache[key] = q
        return q

    def _surface_color(self, rgb, d, boost=1.0):
        key = (rgb, int(d * 5), boost, self.light_mult)
        c = self._c_cache.get(key)
        if c is not None:
            return c
        d = key[1] / 5 + 0.1
        fog = self.fog_factor(d)
        fr, fg, fb = self.fog_color
        k = (1.0 - fog) * self.light_mult * boost
        c = (min(255, int(rgb[0] * k + fr * fog)), min(255, int(rgb[1] * k + fg * fog)),
             min(255, int(rgb[2] * k + fb * fog)))
        if len(self._c_cache) > 4000:
            self._c_cache.clear()
        self._c_cache[key] = c
        return c

    def _liquid_color(self, x, d):
        t = pg.time.get_ticks() * 0.004
        w = 0.72 + 0.28 * math.sin(t + x * 0.045 + d * 1.9) * math.sin(t * 0.7 + d * 3.1)
        fog = self.fog_factor(d) * 0.55
        if self.water:            # eau de mer : bleu profond
            return (int(10 * w * (1 - fog)), int(70 * w * (1 - fog) + 20), int(120 * w * (1 - fog) + 30))
        if self.blood:            # mares de sang du Nid
            return (int(90 * w * (1 - fog) + 15), int(4 * w * (1 - fog)), int(8 * w * (1 - fog)))
        return (int(20 * w * (1 - fog)), int(150 * w * (1 - fog) + 25), int(40 * w * (1 - fog)))

    # --------------------------------------------------------------- miroirs
    def _make_reflection(self, cell):
        """Image virtuelle du joueur derrière le miroir : symétrique par rapport au plan du mur."""
        if self._refl_base is None:
            return None
        face = self.game.map.facing.get(cell)
        p = self.game.player
        mx, my = cell
        if face == 'W':
            rx, ry = 2 * mx - p.x, p.y
        elif face == 'E':
            rx, ry = 2 * (mx + 1) - p.x, p.y
        elif face == 'N':
            rx, ry = p.x, 2 * my - p.y
        else:
            rx, ry = p.x, 2 * (my + 1) - p.y
        dx, dy = rx - p.x, ry - p.y
        delta = (math.atan2(dy, dx) - p.angle + math.pi) % math.tau - math.pi
        dist = math.hypot(dx, dy) * math.cos(delta)
        if dist < 0.15:
            return None
        k = SCREEN_DIST / dist
        h = REFL_H * k
        step = max(2.0, h * 0.04)
        h = int(round(h / step) * step)
        bw, bh = self._refl_base.get_size()
        w = int(h * bw / bh)
        if h < 2 or w < 2 or h > HEIGHT * 3:
            return None
        img = self._refl_cache.get((w, h))
        if img is None:
            if len(self._refl_cache) > 40:
                self._refl_cache.clear()
            img = pg.transform.smoothscale(self._refl_base, (w, h))
            self._refl_cache[(w, h)] = img
        sx = (HALF_NUM_RAYS + delta / DELTA_ANGLE) * SCALE
        # les yeux du reflet sont à la hauteur des yeux du joueur
        sy = self.horizon - REFL_EYE * h
        return img, int(sx - w / 2), int(sy)

    def _draw_reflection(self, ray, x, d, off_x, q, wf, ytop, ybot):
        """Tranche verticale du reflet, découpée dans la vitre (mi-hauteur) du miroir."""
        u = off_x / (TEXTURE_SIZE - 1)
        if not (MIRROR_U[0] <= u <= MIRROR_U[1]):
            return
        cell = (int(self.hit_mx[ray]), int(self.hit_my[ray]))
        if cell not in self._reflections:
            self._reflections[cell] = self._make_reflection(cell)
        ref = self._reflections[cell]
        if ref is None:
            return
        img, sx0, sy0 = ref
        w, h = img.get_size()
        u0 = x - sx0
        cx0 = max(0, u0)
        cx1 = min(w, u0 + SCALE)
        if cx1 <= cx0:
            return
        k = SCREEN_DIST / d
        gt = self.horizon - (wf + MIRROR_Z[1] - self.eye) * k
        gb = self.horizon - (wf + MIRROR_Z[0] - self.eye) * k
        y0 = int(max(sy0, gt, ytop, 0))
        y1 = int(min(sy0 + h, gb, ybot, HEIGHT))
        if y1 - y0 < 1:
            return
        piece = img.subsurface((cx0, y0 - sy0, cx1 - cx0, y1 - y0)).copy()
        m = (min(255, (q >> 16) * 5 // 4), min(255, ((q >> 8) & 255) * 5 // 4), min(255, (q & 255) * 5 // 4))
        piece.fill(m, special_flags=BLEND_MULT)
        self.objects_to_render.append((d - 0.002, piece, (sx0 + cx0, y0)))

    def get_objects_to_render(self):
        self.objects_to_render.clear()
        self._reflections.clear()
        spans = self.spans
        spans.clear()
        horizon, eye = self.horizon, self.eye
        SD = SCREEN_DIST
        Hf = float(HEIGHT)
        floor_rgb, ceil_rgb = self.floor_rgb, self.ceil_rgb
        riser = self.riser_tex
        textured = self._textured
        surface_color = self._surface_color
        ev, starts = self.ev, self.ev_start
        f0, c0, l0 = self.player_cell
        T = TEXTURE_SIZE
        cache = self._col_cache
        alias = self.alias
        dynamic = self.DYNAMIC
        scale = pg.transform.scale
        append = self.objects_to_render.append
        doors = self.door_rays
        tex_h = getattr(self.game.map, 'storey_heights', set()) if self.game.high_quality else set()
        # fenêtre visible (ytop, ybot) de chaque colonne au-delà de chaque changement de hauteur :
        # sert à cacher les sprites derrière un rebord de plateforme, une dune ou le plancher d'un étage
        self.occ = occ = [None] * len(self.cols_data)

        for ray, (D, texture, off_x, q, wf, wc, is_decal, wb) in enumerate(self.cols_data):
            x = ray * SCALE
            ytop, ybot = 0.0, Hf
            cf, cc, cl = f0, c0, l0
            dp = 0.05
            hidden = False
            door = doors.get(ray)
            if ev is not None:
                for i in range(starts[ray], starts[ray + 1]):
                    d = ev[1][i]
                    if door is not None and d > door[0] + 1e-3:
                        self._draw_door(x, door, ytop, ybot)
                        door = None
                    if d < 0.06:
                        d = 0.06
                    k = SD / d
                    kp = SD / dp
                    # sol / plafond de la zone courante (si ce n'est pas le sol "de base")
                    if cl == 1:
                        yn = horizon - (cf - eye) * kp
                        yf = horizon - (cf - eye) * k
                        t = yf if yf > ytop else ytop
                        b = yn if yn < ybot else ybot
                        if b > t:
                            spans.append((self._liquid_color(x, d), (x, int(t), SCALE, int(b - t) + 1)))
                    elif cf != 0.0 and cl != 4 and not (cl != 1 and round(cf, 3) in tex_h):
                        yn = horizon - (cf - eye) * kp
                        yf = horizon - (cf - eye) * k
                        t = yf if yf > ytop else ytop
                        b = yn if yn < ybot else ybot
                        if b > t:
                            if cl:
                                boost = stair_boost(cf)
                            else:
                                boost = (0.95 + cf * 0.6) * (0.9 if int(round(cf * 10)) % 2 else 1.0)
                            spans.append((surface_color(((LIFT_RGB if cl == 3 else STAIR_RGB) if cl else floor_rgb), (dp + d) * 0.5, boost),
                                          (x, int(t), SCALE, int(b - t) + 1)))
                    nf, nc, nl = ev[5][i], ev[6][i], ev[7][i]
                    # transition de sol : contremarche (ou bord d'une fosse)
                    if nf > cf:
                        tx = self.pit_tex if cl == 1 else (STAIR_RISER if (cl == 2 or nl == 2) else (LIFT_SIDE if (cl == 3 or nl == 3) else riser))
                        textured(x, tx, ev[8][i], self._simple_q(d, 0.8), nf, cf, d, ytop, ybot)
                        y_new = horizon - (nf - eye) * k
                        if y_new < ybot:
                            ybot = y_new
                    else:
                        y_cur = horizon - (cf - eye) * k
                        if y_cur < ybot:
                            ybot = y_cur
                    # transition de plafond : linteau
                    if nc < cc:
                        textured(x, STAIR_RISER if (cl == 2 or nl == 2) else (LIFT_SIDE if (cl == 3 or nl == 3) else riser), ev[8][i], self._simple_q(d, 0.7), cc, nc, d, ytop, ybot)
                        y_new = horizon - (nc - eye) * k
                        if y_new > ytop:
                            ytop = y_new
                    else:
                        y_cur = horizon - (cc - eye) * k
                        if y_cur > ytop:
                            ytop = y_cur
                    cf, cc, cl = nf, nc, nl
                    dp = d
                    lst = occ[ray]
                    if lst is None:
                        lst = occ[ray] = []
                    lst.append((d, ytop, ybot))
                    if ytop >= ybot - 0.5:
                        hidden = True
                        break
            if hidden:
                continue
            if door is not None:
                self._draw_door(x, door, ytop, ybot)
            # dernière zone jusqu'au mur
            k = SD / D
            if (cl or cf != 0.0) and cl != 4 and not (cl != 1 and round(cf, 3) in tex_h):
                kp = SD / dp
                if cl or cf != 0.0:
                    yn = horizon - (cf - eye) * kp
                    yf = horizon - (cf - eye) * k
                    t = yf if yf > ytop else ytop
                    b = yn if yn < ybot else ybot
                    if b > t:
                        if cl == 1:
                            c = self._liquid_color(x, D)
                        else:
                            if cl:
                                boost = stair_boost(cf)
                            else:
                                boost = (0.95 + cf * 0.6) * (0.9 if int(round(cf * 10)) % 2 else 1.0)
                            c = surface_color(((LIFT_RGB if cl == 3 else STAIR_RGB) if cl else floor_rgb), (dp + D) * 0.5, boost)
                        spans.append((c, (x, int(t), SCALE, int(b - t) + 1)))
            if texture == VOID_WALL:                    # vide spatial : pas de mur, les étoiles
                continue
            # mur
            hgt = wc - wf
            if not is_decal and hgt < 1.4 and ytop <= 0 and ybot >= Hf and texture not in dynamic:
                # cas le plus fréquent : mur standard sans découpe, chemin rapide
                src = cache.get((alias.get(texture, texture), off_x, q, 1)) or self._shaded_col(texture, off_x, q)
                yt = horizon - (wc - eye) * k
                yb = horizon - (wf - eye) * k
                h = yb - yt
                if h < Hf:
                    append((D, scale(src, (SCALE, int(h) + 1)), (x, int(yt))))
                    continue
                textured(x, texture, off_x, q, wc, wf, D, ytop, ybot)
                continue
            if is_decal and hgt > 1.05:
                # image murale : en bas du mur, mur neutre au-dessus
                textured(x, texture, off_x, q, wf + 1.0, wf, D, ytop, ybot)
                reps = max(1, round(hgt - 1.0))
                textured(x, wb or riser, off_x, q, wc, wf + 1.0, D, ytop, ybot, reps)
            else:
                reps = max(1, round(hgt)) if hgt > 1.4 else 1
                textured(x, texture, off_x, q, wc, wf, D, ytop, ybot, reps)
            if is_decal and texture == MIRROR:
                self._draw_reflection(ray, x, D, off_x, q, wf, ytop, ybot)

    def update(self):
        self.update_effects()
        self.ray_cast()
        self.get_objects_to_render()
