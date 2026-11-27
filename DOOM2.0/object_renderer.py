import pygame as pg
import numpy as np
from settings import *
from map import LEVELS, MIRROR, LEVER_OFF, LEVER_ON, GATE, DOOR, FINAL_SWITCH, LINK_TILES, STAIRS_DOWN, STAIRS_UP, \
    ROCK, HULL, SHIP_RAMP, AQUA, PORTHOLE, MOLD, CRACK, FLESH, FLESH_EYES, STATION, SPACE_WINDOW, BREACH, BREACH2, ICE, \
    FROZEN, BIOMECH, ALIEN_GLOW, BREACH3, SANDSTONE, SHED, TILE, PADDED, BONEWALL, DUNE
import procedural as proc
import math
import random


class ObjectRenderer:
    """Rendu persistant (créé une seule fois) : textures, fond, effets, HUD."""

    def __init__(self, game):
        self.game = game
        self.screen = game.screen
        self.wall_textures = self.load_wall_textures()
        self.sky_h = HALF_HEIGHT + MAX_PITCH + 40
        self.sky_image = self.get_texture('resources/textures/sky.png', (WIDTH, self.sky_h), use_alpha=False)
        self.blood_screen = self.get_texture('resources/textures/blood_screen.png', RES)

        # --- polices
        self.font_big = pg.font.SysFont('Arial', 54, bold=True)
        self.font_title = pg.font.SysFont('Arial', 40, bold=True)
        self.font = pg.font.SysFont('Arial', 30, bold=True)
        self.font_small = pg.font.SysFont('Arial', 20, bold=True)
        self.font_tiny = pg.font.SysFont('Arial', 15, bold=True)
        self.text_font = pg.font.SysFont('Arial', 28, bold=True)
        self.load_font = pg.font.SysFont('Arial', 44, bold=True)
        self.dialogue_font = pg.font.SysFont('Arial', 26, bold=True)
        self.interact_font = self.font_small

        # --- HUD
        self.digit_size = 44
        self.digits = {str(i): self.get_texture(f'resources/textures/digits/{i}.png', (self.digit_size,) * 2)
                       for i in range(11)}
        self.face_images = self.load_face_images()
        try:
            self.face_grin_image = self.get_texture('resources/textures/face/grin.png', (62, 70))
        except Exception:
            self.face_grin_image = self.face_images[0]
        self.face_grin_time = -9999
        self.key_icon = self.get_texture('resources/textures/clé.png', (54, 54))
        self.hud_panel = proc.vertical_gradient(WIDTH, 92, (0, 0, 0, 0), (0, 0, 0, 215), alpha=True)
        self.top_panel = proc.vertical_gradient(WIDTH, 60, (0, 0, 0, 170), (0, 0, 0, 0), alpha=True)

        self.consignes_img = self.get_texture('resources/textures/consignes.png', RES)
        self.game_over_image = self.get_texture('resources/textures/game_over.png', RES)
        self.win_image = self.get_texture('resources/textures/win.png', RES)
        self.lightning_images = [self.get_texture('resources/textures/e0.png', RES),
                                 self.get_texture('resources/textures/e1.png', RES)]

        # --- effets plein écran (pré-calculés : aucun coût de génération en jeu)
        self.vignette = proc.radial_alpha(WIDTH, HEIGHT, (0, 0, 0), inner=0.55, power=1.7, strength=235)
        self.red_vignette = proc.radial_alpha(WIDTH, HEIGHT, (170, 0, 0), inner=0.35, power=1.5, strength=255)
        self.burn_vignette = proc.radial_alpha(WIDTH, HEIGHT, (255, 110, 0), inner=0.3, power=1.4, strength=255)
        self.vignette_hole = self.hole_rect(0.55)
        self.red_hole = self.hole_rect(0.35)
        self.burn_hole = self.hole_rect(0.3)
        self._text_cache = {}
        self.damage_alpha = 0.0
        self.burn_alpha = 0.0
        self.toxic_alpha = 0.0
        self.toxic_vignette = proc.radial_alpha(WIDTH, HEIGHT, (40, 255, 60), inner=0.2, power=1.2, strength=255)
        self.damage_dir = None

        # --- textures dynamiques (même objet Surface => cache de colonnes valide)
        self.wall_10 = self.get_texture('resources/textures/10.png', use_alpha=False)
        self.wall_11 = self.get_texture('resources/textures/11.png', use_alpha=False)
        self.button_off = self.get_texture('resources/textures/b0.png', use_alpha=False)
        self.button_on = self.get_texture('resources/textures/b1.png', use_alpha=False)
        self.door_image = self.get_texture('resources/textures/door/0.png')
        self.gate_image = self.wall_textures[GATE].copy()
        self.wall_textures['tex10b'] = self.wall_11
        self.wall_textures['btn_on'] = self.button_on
        self.dyn_door = pg.Surface((TEXTURE_SIZE, TEXTURE_SIZE), pg.SRCALPHA)
        self.dyn_gate = self.wall_textures[GATE]
        self.wall_textures[DOOR] = self.dyn_door
        # textures FIXES de la porte et de la herse (chaque porte a sa propre ouverture, gérée au rendu)
        self.wall_textures['door_s'] = self.door_image
        self.wall_textures['gate_s'] = self.gate_image
        self._last_door_off = -1
        self._last_gate_off = -1

        # --- messages / interface
        self.prompt = None
        self.notifications = []
        self.hitmarker_time = -9999
        self.hitmarker_kill = False
        self.lightning_trigger = False
        self.lightning_time = 0
        self.title_time = -9999
        self.action_progress = None
        self.title_text = ''
        self.victory_mode = False
        self.show_doctor_prompt = False

        # --- dialogue
        self.dialogue_lines = []
        self.dialogue_char_index = 0
        self.dialogue_scroll = 0
        self.dialogue_last_tick = 0
        self.dialogue_speed = 22
        self.dialogue_finished = False

        self.particles = []
        self._flat_tex = {}
        self.init_hud()
        self.visor_drops = []
        self.crack = None
        self.hit_dirs = []
        self.wparts = []          # particules 3D : sang, chair, étincelles, débris
        self.splatter_alpha = 0.0
        self.minimap_font = self.font_tiny

    @staticmethod
    def hole_rect(inner):
        """Rectangle central entièrement transparent d'une vignette (inutile de le blitter)."""
        a = inner / math.sqrt(0.85) * 0.7
        b = inner * 0.7
        w, h = int(WIDTH * a), int(HEIGHT * b)
        return pg.Rect(HALF_WIDTH - w // 2, HALF_HEIGHT - h // 2, w, h)

    def blit_frame(self, surf, hole):
        """Blitte une vignette en 4 bandes autour du trou central."""
        s = self.screen
        s.blit(surf, (0, 0), (0, 0, WIDTH, hole.top))
        s.blit(surf, (0, hole.bottom), (0, hole.bottom, WIDTH, HEIGHT - hole.bottom))
        s.blit(surf, (0, hole.top), (0, hole.top, hole.left, hole.height))
        s.blit(surf, (hole.right, hole.top), (hole.right, hole.top, WIDTH - hole.right, hole.height))

    def text(self, font, s, color):
        key = (id(font), s, color)
        surf = self._text_cache.get(key)
        if surf is None:
            if len(self._text_cache) > 400:
                self._text_cache.clear()
            surf = font.render(s, True, color)
            self._text_cache[key] = surf
        return surf

    # ================================================================ niveaux
    def set_level(self):
        cfg = self.game.map.cfg
        self.set_gate_texture(cfg.get('gate_tex'))
        fog = cfg['fog']
        floor = cfg['floor']
        ceil = cfg['ceiling']
        # dégradés calculés avec le MÊME brouillard (selon la distance) que les sols surélevés
        rc_fog = self.game.raycasting.fog_factor if hasattr(self.game, 'raycasting') else None
        self.ceil_h = HALF_HEIGHT + MAX_PITCH + 40

        def fogged(base, d):
            f = rc_fog(d) if rc_fog else min(0.94, d / 13)
            return tuple(min(255, int(base[i] * (1 - f) + fog[i] * f)) for i in range(3))
        # textures / dégradés du niveau : calculés une seule fois (passage d'étage instantané)
        if not hasattr(self, '_level_cache'):
            self._level_cache = {}
        cached = self._level_cache.get(self.game.current_level)
        if cached:
            (self.floor_surf, self.ceiling_grad, self.floor_tex, self.ceil_tex,
             self.game.raycasting.floor_rgb) = cached
            self.windows = False
        else:
            self.floor_surf = pg.Surface((WIDTH, self.ceil_h))
            for row in range(self.ceil_h):
                self.floor_surf.fill(fogged(floor, 0.5 * SCREEN_DIST / (row + 0.5)), (0, row, WIDTH, 1))
            self.ceiling_grad = pg.Surface((WIDTH, self.ceil_h))
            for row in range(self.ceil_h):
                d = 0.5 * SCREEN_DIST / (self.ceil_h - row + 0.5)
                self.ceiling_grad.fill(fogged(tuple(int(c * 1.15) for c in ceil), d), (0, row, WIDTH, 1))
            self.windows = False
            if cfg.get('floor_kind') == 'sand':
                self.floor_tex = proc.make_sand_floor(floor)
            elif cfg.get('floor_kind') == 'tile':
                self.floor_tex = proc.make_tile_floor()
            elif cfg.get('floor_kind') == 'ice':          # sol gelé d'Hadès
                self.floor_tex = proc.make_ice_floor(floor)
            elif cfg.get('floor_kind') == 'flesh':      # sol organique du Nid
                self.floor_tex = np.ascontiguousarray(
                    pg.surfarray.array3d(proc.make_flesh(seed=90)).transpose(1, 0, 2) * 0.55).astype(np.uint8)
            else:
                self.floor_tex = proc.make_floor_texture(floor, seed=self.game.current_level)
            self.ceil_tex = proc.make_ceiling_texture(ceil, seed=self.game.current_level + 10)
            # les sols surélevés prennent la teinte moyenne de la texture (raccord visuel)
            self.game.raycasting.floor_rgb = tuple(int(c) for c in self.floor_tex.reshape(-1, 3).mean(0))
            self._level_cache[self.game.current_level] = (self.floor_surf, self.ceiling_grad, self.floor_tex,
                                                          self.ceil_tex, self.game.raycasting.floor_rgb)
        glass_fog = pg.Surface((WIDTH, self.sky_h), pg.SRCALPHA)
        glass_fog.fill((150, 175, 210, 120))
        self.sky_fogged = self.sky_image.copy()
        self.sky_fogged.blit(glass_fog, (0, 0))
        self.ceiling_surf = pg.Surface((WIDTH, self.ceil_h))
        self.ceiling_surf.set_colorkey((255, 0, 255))
        rng = random.Random(self.game.current_level * 7919)
        floor_cells = self.game.map.floor_cells
        blocks = [(x, y) for (x, y) in floor_cells
                  if (x + 1, y) in floor_cells and (x, y + 1) in floor_cells and (x + 1, y + 1) in floor_cells]
        self.vitres = rng.sample(blocks, min(14, len(blocks))) if (blocks and self.windows) else []
        self.particle_kind = cfg.get('particles', 'dust')
        count = {'dust': 30, 'snow': 160, 'sand': 140}.get(self.particle_kind, 45)
        self.particles = [self.new_particle(initial=True) for _ in range(count)]
        self.wparts = []
        self.setup_secret_texture()
        self.title_text = cfg['name']
        self.title_time = pg.time.get_ticks()
        if not getattr(self.game, 'prewarming', False):
            self.notifications = []             # pas de vieux messages du niveau précédent
        self.prompt = None

    # ================================================================ chargement
    @staticmethod
    def get_texture(path, res=(TEXTURE_SIZE, TEXTURE_SIZE), use_alpha=True):
        texture = pg.image.load(path)
        texture = texture.convert_alpha() if use_alpha else texture.convert()
        return pg.transform.smoothscale(texture, res)

    def load_wall_textures(self):
        tex = {}
        for i in list(range(1, 11)) + list(range(12, 20)) + list(range(21, 26)):
            tex[i] = self.get_texture(f'resources/textures/{i}.png', use_alpha=False)
        tex[11] = self.get_texture('resources/textures/b0.png', use_alpha=False)
        tex[20] = self.get_texture('resources/textures/door/0.png')
        tex[30] = self.get_texture('resources/textures/tunel.png', use_alpha=False)
        tex[70] = self.get_texture('resources/textures/sub.png', use_alpha=False)
        # nouveaux éléments générés
        tex[STAIRS_DOWN] = proc.make_stairs(tex[3], down=True)
        tex[STAIRS_UP] = proc.make_stairs(tex[3], down=False)
        tex[LEVER_OFF] = proc.make_lever(tex[1], on=False)
        tex[LEVER_ON] = proc.make_lever(tex[1], on=True)
        for k in range(12):                                   # vanne rouillée : 12 positions du volant
            tex[f'valve_{k}'] = proc.make_valve(k * math.tau / 60, False, tex[1])
        tex[120] = tex['valve_0']
        tex[121] = proc.make_valve(0.3, True, tex[1])
        tex[GATE] = proc.make_blast_gate(False)
        tex['gate_on'] = proc.make_blast_gate(True)          # gyrophares allumés pendant l'ouverture
        self.elev_surface = proc.make_elevator_wall(0).convert()
        tex[98] = self.elev_surface
        self.dial_surface = proc.make_elevator_dial(0, 0, False).convert()
        tex[99] = self.dial_surface
        self.elev_roof = proc.make_elevator_roof()
        self.roof_grating = proc.make_roof_grating()
        self.elev_roof_flat = proc.compose_shaft_roof(self.roof_grating, 0.0, 0)
        self.elev_offset = 0.0
        tex[MIRROR] = proc.make_mirror(tex[3])
        for i in (1, 2, 3, 4):
            tex[100 + i] = proc.make_bloody(tex[i], seed=i)
        # nouveaux mondes : surface (roche, vaisseau) et base sous-marine
        tex[ROCK] = proc.make_rock()
        tex[HULL] = proc.make_hull()
        tex[SHIP_RAMP] = proc.make_ramp(tex[HULL])
        tex[AQUA] = proc.make_aqua_wall()
        tex[PORTHOLE] = proc.make_porthole_image(tex[AQUA])
        tex[MOLD] = proc.make_mold_wall(tex[AQUA])
        tex[CRACK] = proc.make_cracked_wall(tex[MOLD])
        tex[FLESH] = proc.make_flesh()
        tex[FLESH_EYES] = proc.make_flesh(seed=89, eyes=True)
        self.ocean_flat = proc.make_ocean_view().reshape(-1, 3).astype(np.float32)
        self.space_flat = proc.make_space_view().reshape(-1, 3).astype(np.float32)
        tex[STATION] = proc.make_station_wall()
        tex[SPACE_WINDOW] = proc.make_space_window(tex[STATION])
        tex[BREACH] = proc.make_breach(tex[STATION])
        tex[BREACH2] = tex[BREACH]
        tex[BREACH3] = tex[BREACH]
        tex[SANDSTONE] = proc.make_sandstone_wall()
        tex[SHED] = proc.make_shed_wall()
        tex[TILE] = proc.make_asylum_tile()
        tex[PADDED] = proc.make_padded_wall()
        tex[BONEWALL] = proc.make_bone_wall()
        tex[DUNE] = proc.make_dune_flank()
        tex[130] = proc.make_lift_side()             # flanc des plateformes d'ascenseur
        tex[131] = tex[1]                            # bord invisible du vide (jamais dessiné)
        tex[133] = proc.make_elevator_buttons()          # boutons de la cabine
        tex[134] = proc.make_airlock_sign('red')         # panneau du sas de décompression
        tex['airlock_red'] = tex[134]
        tex['airlock_green'] = proc.make_airlock_sign('green')
        tex['btn_up'] = proc.make_elevator_buttons('up')
        tex['btn_down'] = proc.make_elevator_buttons('down')
        for i, st in enumerate(proc.make_breach_stages(tex[STATION])):     # brèche qui se rebouche
            tex[f'breach_{i}'] = st
        tex[ICE] = proc.make_ice_wall()
        tex[FROZEN] = proc.make_frozen_metal()
        tex[BIOMECH] = proc.make_biomech()
        tex[ALIEN_GLOW] = proc.make_biomech(seed=96, glow=True)
        from tunnels import make_dock_hole, DOCK_HOLE          # trou d'arrimage (station Kepler)
        tex[DOCK_HOLE] = make_dock_hole(tex[STATION]).convert()
        return tex

    def load_face_images(self):
        faces = []
        for name in ['80_100', '60_80', '40_60', '20_40', '0_20']:
            try:
                faces.append(self.get_texture(f'resources/textures/face/{name}.png', (62, 70)))
            except Exception:
                surf = pg.Surface((62, 70)); surf.fill('red')
                faces.append(surf)
        return faces

    def set_gate_texture(self, kind):
        """Herse en fer forgé du colisée (niveau bonus) ou porte blindée habituelle."""
        if kind == getattr(self, '_gate_kind', None):
            return
        if not hasattr(self, '_gate_blast'):
            self._gate_blast = self.gate_image.copy()
        if kind == 'herse':
            from bonus import make_herse_texture
            src = make_herse_texture(self.gate_image.get_width())
        else:
            src = self._gate_blast
        self.gate_image.blit(src, (0, 0))
        self._last_gate_off = -1
        self._gate_kind = kind
        rc = getattr(self.game, 'raycasting', None)
        if rc is not None:
            rc._col_cache.clear()

    # ================================================================ textures animées
    def update_dynamic_textures(self):
        now = pg.time.get_ticks()
        alias = self.game.raycasting.alias
        alias[10] = 'tex10b' if (now // 500) % 2 else 10
        gm = self.game.map
        alias[FINAL_SWITCH] = 'btn_on' if (self.game.victory or 's:exit' in gm.progress) else FINAL_SWITCH
        if gm.cfg.get('airlocks') and hasattr(self.game, 'airlocks'):
            st = self.game.airlocks.sign_state()
            alias[134] = 'airlock_red' if (st == 'red' and (now // 300) % 2 == 0) else ('airlock_green' if st == 'green' else 'airlock_red')
        elr = getattr(self.game, 'elevator', None)
        alias[133] = ('btn_down' if elr.get('sign', 1) > 0 else 'btn_up') if (elr and elr.get('ride')) else 133
        av = getattr(gm, 'active_valve', None)                 # le volant de la vanne tourne
        alias[120] = f"valve_{int(gm.valve_prog.get(av, 0.0) * 36) % 12}" if av else 'valve_0'
        # portail en cours d'ouverture : gyrophares qui clignotent (pas sur la herse du colisée)
        if gm.gate_anims and (now // 250) % 2 == 0 and gm.cfg.get('gate_tex') != 'herse':
            alias[60] = alias['gate_s'] = 'gate_on'
        else:
            alias[60] = 'gate_s'
            alias.pop('gate_s', None)
        # cabine d'ascenseur : la paroi du puits défile derrière la grille
        el = getattr(self.game, 'elevator', None)
        off = el['offset'] if el else 0.0
        if el or getattr(self, '_elev_drawn', None) != 0.0:
            light = max(0.0, 1 - abs(((off + 120) % 256) - 128) / 22) if el else 0.0
            self.elev_surface.blit(proc.make_elevator_wall(off, light), (0, 0))
            self._elev_drawn = off
        if gm.cfg.get('elevator') or gm.cfg.get('elevators'):
            # petit cadran d'étage vissé sur la paroi grillagée (aiguille qui tremble)
            depth = abs(el['offset']) * 0.26 if el else 0.0
            light = max(0.0, 1 - abs(((off + 120) % 256) - 128) / 22) if el else 0.0
            wall = proc.make_elevator_wall(off, light)
            pg.draw.rect(wall, (36, 34, 32), (78, 50, 100, 100), border_radius=6)        # platine de fixation
            pg.draw.rect(wall, (90, 70, 50), (78, 50, 100, 100), 2, border_radius=6)
            for bx, by in ((84, 56), (172, 56), (84, 144), (172, 144)):
                pg.draw.circle(wall, (150, 140, 120), (bx, by), 3)
            dial = pg.transform.smoothscale(proc.make_elevator_dial(depth, now, bool(el and el['speed'] > 0.05)), (88, 88))
            wall.blit(dial, (84, 56))
            pg.draw.line(wall, (30, 28, 26), (128, 150), (128, 186), 3)                   # câble du cadran
            self.dial_surface.blit(wall, (0, 0))
            # plafond grillagé : le puits défile au-dessus pendant la descente
            if el or getattr(self, '_roof_drawn', None) != 0.0:
                self.elev_roof_flat = proc.compose_shaft_roof(self.roof_grating, off, now)
                self._roof_drawn = off
        for oid, code in gm.breach_tiles.items():                 # état de soudure de chaque brèche
            done = ('o:' + oid) in gm.progress
            k = proc.BREACH_STAGES if done else int(gm.breach_prog.get(oid, 0.0) * (proc.BREACH_STAGES - 1) + 0.999)
            alias[code] = f'breach_{k}'
        gmap = self.game.map
        off = 0                 # (ancienne animation partagée par toutes les portes : plus utilisée)
        if off != self._last_door_off:
            self._last_door_off = off
            self.dyn_door.fill((0, 0, 0, 0))
            self.dyn_door.blit(self.door_image, (-off, 0))
        goff = 0
        if goff != self._last_gate_off:
            self._last_gate_off = goff
            self.dyn_gate.fill((6, 6, 9))
            self.dyn_gate.blit(self.gate_image, (0, -goff))

    # ================================================================ rendu principal
    def draw(self):
        self.update_dynamic_textures()
        self.draw_background()
        self.render_game_objects()
        self.draw_world_particles()
        self.draw_particles()
        self.draw_flashlight()
        self.draw_screen_effects()
        self.apply_brightness()
        self.apply_grade()

    # ================================================================ lampe torche du casque
    def lamp(self):
        """État de la lampe pour cette image : (intensité 0..1, chaleur 0..1 = filament orangé, décalage du
        faisceau en pixels). Allumage : clic, grésillements, puis le filament chauffe de l'orange au blanc.
        Extinction : chute rapide, lueur orangée qui s'éteint. Le faisceau a de l'inertie quand on tourne."""
        g = self.game
        now = pg.time.get_ticks()
        st = self.__dict__.setdefault('_lamp', {'on': False, 't': -99999, 'tick': None, 'res': (0.0, 0.0, 0.0),
                                                 'ang': None, 'off': 0.0, 'dip': 0})
        if st['tick'] == now:
            return st['res']
        p = g.player
        on = bool(p.flashlight)
        if on != st['on']:
            st['on'] = on
            st['t'] = now
            snd = getattr(g.sound, 'hud_tick', None)
            if snd and on:
                snd.play()
        u = now - st['t']
        if on:
            seq = ((60, 0.9, 0.55), (130, 0.05, 0.7), (200, 0.75, 0.6), (290, 0.08, 0.8))
            for end, lv, wm in seq:
                if u < end:
                    level, warm = lv, wm
                    break
            else:
                if u < 1000:                                         # le filament chauffe
                    k = (u - 290) / 710
                    k = k * k * (3 - 2 * k)
                    level, warm = 0.55 + 0.45 * k, 0.85 * (1 - k)
                else:
                    level, warm = 1.0, 0.0
                    level *= 0.975 + 0.025 * math.sin(now * 0.013) * math.sin(now * 0.0071)   # frémissement
                    if now < st['dip']:
                        level *= 0.82
                    elif random.random() < 0.0015:                   # très rare micro-coupure
                        st['dip'] = now + random.randint(40, 110)
            if 60 <= u < 300 and random.random() < 0.15:
                z = getattr(g.sound, 'zap', None)
                if z:
                    ch = z.play()
                    if ch:
                        ch.set_volume(0.12 * g.sound.sfx_level())
        else:
            level = max(0.0, 1 - u / 240) ** 2 * 0.55 if u < 600 else 0.0
            warm = 1.0
        a = p.angle                                                  # inertie : le faisceau traîne en tournant
        if st['ang'] is None:
            st['ang'] = a
        da = (a - st['ang'] + math.pi) % math.tau - math.pi
        st['ang'] = a
        dt = max(1, g.delta_time or 16)
        target = max(-95.0, min(95.0, -da / dt * 9000))
        st['off'] += (target - st['off']) * min(1.0, dt * 0.012)
        st['tick'] = now
        st['res'] = (level, warm, st['off'])
        return st['res']

    def _flash_spot(self, r, bq, wq=0):
        """Tache de lumière (additive) : coeur chaud, anneau plus vif au bord du faisceau, large halo doux."""
        cache = self.__dict__.setdefault('_spot_cache', {})
        key = (r, bq, wq)
        spot = cache.get(key)
        if spot is None:
            R = int(r * 1.7)
            n = 2 * R
            yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
            d = np.sqrt((xx - R) ** 2 + (yy - R) ** 2) / r
            core = np.clip(1 - d * d, 0, 1) ** 1.4                       # le coeur du faisceau
            ring = np.exp(-((d - 0.86) / 0.09) ** 2) * 0.13              # anneau du réflecteur
            halo = np.clip(1 - d / 1.7, 0, 1) ** 2 * 0.16                # lumière diffuse autour
            k = (core * 0.62 + ring + halo) * (bq / 10.0)
            w = wq / 4.0                                                     # filament froid -> orangé
            col = np.stack([k * 255, k * (244 - 90 * w), k * (212 - 150 * w)], axis=-1)
            spot = pg.surfarray.make_surface(np.clip(col, 0, 255).astype(np.uint8).transpose(1, 0, 2))
            if len(cache) > 60:
                cache.clear()
            cache[key] = spot
        return spot

    def _flash_mask(self, r, aq):
        """Obscurité autour du faisceau (dans les niveaux sombres) : noir de plus en plus dense hors du cercle."""
        cache = self.__dict__.setdefault('_mask_cache', {})
        key = (r, aq)
        m = cache.get(key)
        if m is None:
            W2, H2 = WIDTH + 80, HEIGHT + 80
            yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)
            d = np.sqrt((xx - W2 / 2) ** 2 + (yy - H2 / 2) ** 2) / (r * 1.25)
            a = np.clip((d - 0.75) / 1.4, 0, 1) ** 1.2 * aq * 18
            m = pg.Surface((W2, H2), pg.SRCALPHA)
            m.fill((0, 0, 0, 0))
            alpha = pg.surfarray.pixels_alpha(m)
            alpha[:, :] = np.clip(a, 0, 255).astype(np.uint8).T
            del alpha
            if len(cache) > 30:
                cache.clear()
            cache[key] = m
        return m

    def draw_flashlight(self):
        g = self.game
        p = g.player
        lvl, warm, off = self.lamp()
        if lvl < 0.02 or not getattr(self, 'lamp_screen', True):
            return
        rc = g.raycasting
        amb = sum(g.map.ambient) / 3
        s = max(0.25, min(1.0, (0.62 - amb) / 0.45))                     # niveau sombre : faisceau bien visible
        try:
            d = rc.depths[HALF_NUM_RAYS]
        except (IndexError, AttributeError):
            d = 6.0
        d = max(0.4, min(12.0, d))
        sway = math.sin(getattr(p, 'step_phase', 0.0)) * 9 if p.moving else 0.0     # le faisceau suit la marche
        cx = HALF_WIDTH + sway + off
        cy = HALF_HEIGHT + abs(math.cos(getattr(p, 'step_phase', 0.0))) * 5 * p.moving - p.recoil * 0.3
        r = int(HEIGHT * 0.2 * max(0.55, min(1.3, 0.5 + d * 0.075)))   # plus le mur est loin, plus le cercle est large
        r = max(40, r - r % 12)
        b = s * max(0.25, min(1.15, 1.3 - d / 9.5)) * rc.light_mult ** 0.3 * lvl
        bq = max(1, min(12, int(round(b * 10))))
        sc = self.screen
        aq = int(round(s * 8 * min(1.0, lvl * 1.3)))
        if amb < 0.5 and aq >= 2:                                        # le reste de l'image s'enfonce dans le noir
            m = self._flash_mask(r, aq)
            sc.blit(m, (cx - m.get_width() / 2, cy - m.get_height() / 2))
        spot = self._flash_spot(r, bq, int(round(warm * 4)))
        sc.blit(spot, (cx - spot.get_width() / 2, cy - spot.get_height() / 2), special_flags=pg.BLEND_RGB_ADD)
        if d < 2.4 and lvl > 0.5:                                        # reflets : mur tout proche
            k = (2.4 - d) / 2.0 * s * lvl
            fl = pg.Surface((int(r * 2.6), int(r * 0.22) + 2))          # (couleurs prémultipliées)
            for i in range(6):                                           # traînée horizontale (reflet d'objectif)
                q = i / 6
                m = 0.05 * k * (0.4 + q)
                pg.draw.ellipse(fl, (int(255 * m), int(240 * m), int(210 * m)),
                                (fl.get_width() * q / 2, fl.get_height() * q / 2, fl.get_width() * (1 - q),
                                 fl.get_height() * (1 - q)))
            sc.blit(fl, (cx - fl.get_width() / 2, cy - fl.get_height() / 2), special_flags=pg.BLEND_RGB_ADD)
            gl = int(r * 0.16) + 2
            glint = pg.Surface((gl * 2, gl * 2))
            pg.draw.circle(glint, (int(110 * k), int(110 * k), int(100 * k)), (gl, gl), gl)
            pg.draw.circle(glint, (int(200 * k), int(200 * k), int(190 * k)), (gl, gl), max(1, gl // 3))
            sc.blit(glint, (cx - gl + r * 0.18, cy - gl - r * 0.12), special_flags=pg.BLEND_RGB_ADD)
        motes = self.__dict__.setdefault('_motes', [[random.uniform(-1, 1), random.uniform(-1, 1),
                                                     random.uniform(0, 6.28), random.uniform(0.5, 1.5)]
                                                    for _ in range(34)])
        for m_ in motes:                                                 # poussières qui flottent dans le faisceau
            m_[2] += 0.004 * g.delta_time * m_[3]
            x = cx + (m_[0] + math.sin(m_[2]) * 0.08) * r * 0.95
            y = cy + (m_[1] + math.cos(m_[2] * 0.7) * 0.06) * r * 0.95
            rr = (m_[0] ** 2 + m_[1] ** 2)
            if rr < 1:
                a = int(120 * (1 - rr) * s * lvl)
                sc.fill((a, a, int(a * 0.9)), (int(x), int(y), 2, 2), special_flags=pg.BLEND_RGB_ADD)

    def setup_secret_texture(self):
        """La paroi secrète copie le mur voisin, avec d'infimes indices (joints, éraflures, trace de main)."""
        gm = self.game.map
        sec = gm.cfg.get('secrets')
        if not sec:
            return
        from map import PLAIN_WALLS
        x, y = sec[0]
        neigh = [gm.world_map.get((x + dx, y + dy)) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        neigh = [n - 100 if isinstance(n, int) and 100 < n < 110 else n for n in neigh]
        neigh = [n for n in neigh if n in PLAIN_WALLS and n in self.wall_textures]
        base = max(set(neigh), key=neigh.count) if neigh else 1
        self.wall_textures[122] = proc.make_secret_wall(self.wall_textures[base], seed=self.game.current_level)

    def draw_treasure_card(self):
        """Fiche du trésor qu'on vient de trouver (icône, nom, description, collection)."""
        card = getattr(self, 'treasure_card', None)
        if not card:
            return
        tid, t0 = card
        age = pg.time.get_ticks() - t0
        if age > 5500:
            self.treasure_card = None
            return
        a = min(1.0, age / 300, (5500 - age) / 500)
        from procedural import TREASURES, make_treasure
        name, desc = TREASURES[tid]
        w, h = 560, 128
        panel = pg.Surface((w, h), pg.SRCALPHA)
        panel.fill((20, 14, 6, 210))
        pg.draw.rect(panel, (230, 190, 90), panel.get_rect(), 2, border_radius=6)
        icon = getattr(self, '_ticons', {}).get(tid)
        if icon is None:
            self._ticons = getattr(self, '_ticons', {})
            icon = self._ticons[tid] = pg.transform.smoothscale(make_treasure(tid), (110, 110))
        panel.blit(icon, (10, 9))
        panel.blit(self.font_mono_small.render("TRESOR DECOUVERT", True, (230, 190, 90)), (130, 14))
        panel.blit(self.font_mono.render(name, True, (255, 240, 200)), (130, 34))
        lines, cur = [], ''
        for word in desc.split():
            if len(cur) + len(word) > 48:
                lines.append(cur)
                cur = ''
            cur += word + ' '
        lines.append(cur)
        for i, ln in enumerate(lines[:3]):
            panel.blit(self.font_mono_small.render(ln, True, (210, 200, 180)), (130, 62 + i * 16))
        from map import SECRET_TREASURES
        n = len(self.game.options['treasures'])
        panel.blit(self.font_mono_small.render(f"COLLECTION  {n} / {len(SECRET_TREASURES)}", True, (230, 190, 90)),
                   (w - 190, h - 20))
        panel.set_alpha(int(255 * a))
        self.screen.blit(panel, ((WIDTH - w) // 2, HEIGHT - h - 120))

    def apply_grade(self):
        """Effets cinéma : étalonnage des couleurs propre au niveau + vignettage des bords."""
        if not self.game.options['cinema']:
            return
        if getattr(self, '_grade_level', None) != self.game.current_level:
            cfg = self.game.map.cfg
            amb = cfg.get('ambient', (0.6, 0.6, 0.6))
            m = max(amb)
            self._grade = tuple(int(205 + 50 * (c / m)) for c in amb)   # teinte douce, jamais saturée
            dark = 1 - min(1.0, sum(amb) / 3 / 0.7)                        # niveaux sombres : vignette plus forte
            self._vignette = proc.radial_alpha(WIDTH, HEIGHT, (0, 0, 0), inner=0.55, power=2.0,
                                               strength=int(120 + 90 * dark))
            self._vignette_hole = self.hole_rect(0.55)
            self._grade_level = self.game.current_level
        self.screen.fill(self._grade, special_flags=pg.BLEND_RGB_MULT)
        self.blit_frame(self._vignette, self._vignette_hole)

    def apply_brightness(self):
        """Luminosité réglable (menu PARAMETRES) : multiplie / éclaircit l'image du monde."""
        b = self.game.options['brightness']
        if abs(b - 1.0) < 0.01:
            return
        if b < 1.0:
            v = int(255 * b)
            self.screen.fill((v, v, v), special_flags=pg.BLEND_RGB_MULT)
        else:
            # éclaircit surtout les zones sombres (sans tout délaver)
            v = int(min(1.0, b - 1.0) * 70)
            self.screen.fill((v, v, v), special_flags=pg.BLEND_RGB_ADD)

    def draw_hud_layer(self):
        """Interface dessinée après l'arme (vue depuis l'intérieur du casque)."""
        t = self.boot_time()
        scoped = getattr(self.game, 'scope', None) is not None and self.game.scope.level > 0.55
        if (t is None or t >= 1950) and not scoped:     # le casque n'est visible qu'une fois enfilé
            self.draw_visor()
            self.draw_helmet()
        if not scoped:
            self.draw_crosshair()
        if self.hud_on('compass'):
            self.draw_objective_marker()
        self.draw_hud()
        self.draw_radar()
        self.draw_prompt()
        self.draw_notifications()
        self.draw_treasure_card()
        self.draw_title_card()
        self.draw_lightning_trap()

    def frame_lightmap(self):
        """Éclairage par case de la carte, calculé UNE fois par image (partagé sol / plafond)."""
        rc = self.game.raycasting
        gmap = self.game.map
        key = (id(gmap), gmap.version, rc.flash, rc.fire_flicker, len(gmap.fire_cells), id(gmap.light_static_np))
        if getattr(self, '_lm_key', None) != key:
            lm = gmap.light_static_np + np.asarray(gmap.ambient, np.float32) + rc.flash
            if gmap.fire_cells:
                lm = lm + gmap.light_fire_np * rc.fire_flicker
            self._lm = np.minimum(lm, 1.6).reshape(-1, 3).astype(np.float32)
            self._lm_key = key
        return self._lm

    def cast_plane(self, y_start, y_end, height, tex, ceiling=False, step=3, mask=None):
        """Sol / plafond texturé en perspective, éclairé par les lumières de la carte (numpy).
        Calcul directement en (colonnes, lignes) : pas de transposition avant l'affichage."""
        rc = self.game.raycasting
        horizon, eye = rc.horizon, rc.eye
        dh = (height - eye) if ceiling else (eye - height)
        if dh <= 0.02:
            return
        near_lim = dh * SCREEN_DIST / FOG_END          # au-delà : brouillard total => dégradé de fond
        if ceiling:
            y_end = min(y_end, horizon - near_lim)
        else:
            y_start = max(y_start, horizon + near_lim)
        if y_end - y_start < step:
            return
        ys = np.arange(y_start + step / 2, y_end, step, dtype=np.float32)
        dz = (dh * SCREEN_DIST) / np.abs(ys - horizon)                       # (L,)
        cos2, dx2, dy2 = rc.ray_cos[::2], rc.ray_dx[::2], rc.ray_dy[::2]      # (C,)
        p = self.game.player
        dist = dz[None, :] / cos2[:, None]                                    # (C, L)
        wx = dist * dx2[:, None]
        wx += p.x
        wy = dist * dy2[:, None]
        wy += p.y
        T = TEXTURE_SIZE
        gmap = self.game.map
        ix = (wx * T).astype(np.int32)
        iy = (wy * T).astype(np.int32)
        tex_idx = (iy & (T - 1)) * T + (ix & (T - 1))
        flat = self._flat_tex.get(id(tex)) if not isinstance(tex, tuple) else tex[0]
        if flat is None:
            flat = tex.reshape(-1, 3).astype(np.float32)
            self._flat_tex[id(tex)] = flat
        shift = T.bit_length() - 1                                            # ix // T (coordonnées > 0)
        cell = np.clip(iy >> shift, 0, gmap.rows - 1) * gmap.cols + np.clip(ix >> shift, 0, gmap.cols - 1)
        light = self.frame_lightmap()[cell]                                   # (C, L, 3)
        t = np.clip((dz - FOG_START) / (FOG_END - FOG_START), 0, 1)
        fog = t * t * (3 - 2 * t) * 0.94
        light *= ((1 - fog) * rc.light_mult)[None, :, None]
        lvl, warm, off = self.lamp()
        if lvl > 0.02 and not ceiling:
            n = cos2.size
            c0 = n / 2 + off / WIDTH * n
            cone = np.exp(-((np.arange(n, dtype=np.float32) - c0) / (n * 0.17)) ** 2)
            fl = cone[:, None] * np.clip(1.15 - dist / 9.0, 0, 1) * 1.05 * lvl * (1 - fog)[None, :]
            light += fl[:, :, None] * np.array((1.0, 0.96 - 0.35 * warm, 0.82 - 0.55 * warm), np.float32)
        out = flat[tex_idx]
        out *= light
        out += (np.asarray(rc.fog_color, np.float32)[None, :] * fog[:, None])[None, :, :]
        if ceiling and gmap.skylights:
            # verrières du toit : on voit les profondeurs de l'océan (bulles qui dérivent), armature métallique
            sky = gmap.skylight_mask.reshape(-1)[cell]
            if sky.any():
                space = gmap.cfg.get('sky_view') == 'space'
                scroll = 0 if space else int(pg.time.get_ticks() * 0.012)
                oidx = ((((iy + scroll) & (T - 1)) * T) + (ix & (T - 1)))
                ocean = (self.space_flat if space else self.ocean_flat)[oidx] * (1.0 - fog * 0.6)[None, :, None]
                fx = wx % 1.0
                fy = wy % 1.0
                bar = (fx < 0.07) | (fx > 0.93) | (fy < 0.07) | (fy > 0.93) | (np.abs(fx - 0.5) < 0.025)
                ocean[bar] = (18, 26, 30)
                out = np.where(sky[:, :, None], ocean, out)
        np.clip(out, 0, 255, out=out)
        if mask is not None:                            # seulement les cases couvertes (toit)
            out[~mask[cell]] = (255, 0, 255)
        surf = pg.surfarray.make_surface(out.astype(np.uint8))
        if mask is not None:
            surf.set_colorkey((255, 0, 255))
        self.screen.blit(pg.transform.scale(surf, (WIDTH, ys.size * step)), (0, int(y_start)))

    def draw_background(self):
        rc = self.game.raycasting
        horizon = rc.horizon
        outdoor = self.game.map.cfg.get('sky')
        if outdoor:
            self.draw_sky(horizon)
        else:
            self.screen.blit(self.ceiling_grad, (0, horizon - self.ceil_h))
        gmv = self.game.map
        void = gmv.void_mask is not None and hasattr(rc, 'ray_cos') and self.game.high_quality
        if void:                                          # dans le vide : des étoiles aussi sous l'horizon
            if getattr(self, '_stars_level', None) != self.game.current_level:
                self._stars = proc.make_starfield(WIDTH, HEIGHT)
                self._stars_level = self.game.current_level
            off = int(-(self.game.player.angle / math.tau) * WIDTH * 2) % WIDTH
            y0 = max(0, horizon)
            self.screen.blit(self._stars, (off - WIDTH, y0))
            self.screen.blit(self._stars, (off, y0))
            self.draw_meteors(horizon)
        else:
            self.screen.blit(self.floor_surf, (0, horizon))
        gm0 = self.game.map
        p0 = self.game.player
        if outdoor and gm0.cell_roofed(p0.x, p0.y) and not (hasattr(rc, 'ray_cos') and self.game.high_quality):
            # qualité rapide : plafond uni (tôle de la cabine / roche des galeries) au lieu du ciel
            in_cab = gm0.cabin_mask is not None and gm0.cabin_mask[int(p0.y) * gm0.cols + int(p0.x)]
            top = (58, 62, 70) if in_cab else (52, 58, 70)
            for y in range(0, max(0, min(HEIGHT, horizon)), 6):
                k = y / max(1, horizon)
                self.screen.fill(tuple(int(c * (0.55 + 0.45 * k)) for c in top), (0, y, WIDTH, 6))
            if in_cab and hasattr(rc, 'ray_cos'):       # même en qualité rapide : le grillage de la cabine
                self.cast_plane(0, max(0, min(HEIGHT, horizon - 1)), gm0.ceil_at(p0.x, p0.y), (self.elev_roof_flat,),
                                ceiling=True, step=4, mask=gm0.cabin_mask)
        if hasattr(rc, 'ray_cos') and self.game.high_quality:
            p = self.game.player
            vm = self.game.map.void_mask
            self.cast_plane(max(0, horizon + 1), HEIGHT, 0.0, self.floor_tex, step=3,
                            mask=None if vm is None else ~vm)
            for h, m, metal in getattr(self.game.map, 'storeys', ()):      # étages surélevés texturés
                if h < rc.eye - 0.03:
                    if metal and getattr(self, '_metal_tex', None) is None:
                        self._metal_tex = proc.make_deck_floor()
                    self.cast_plane(max(0, horizon + 1), HEIGHT, h, self._metal_tex if metal else self.floor_tex,
                                    step=3, mask=m)
            gm = self.game.map
            if not outdoor:
                self.cast_plane(0, max(0, min(HEIGHT, horizon - 1)), self.game.map.ceil_at(p.x, p.y),
                                self.ceil_tex, ceiling=True, step=4)
            else:                                       # niveau à ciel ouvert : tous les toits des bâtiments
                y1 = max(0, min(HEIGHT, horizon - 1))
                if gm.cabin_mask is not None and gm.cabin_mask.any():
                    self.cast_plane(0, y1, getattr(gm, 'cabin_h', 1.25), (self.elev_roof_flat,), ceiling=True, step=3,
                                    mask=gm.cabin_mask)
                for h, m in getattr(gm, 'roof_groups', ()):
                    if h > rc.eye + 0.03:
                        self.cast_plane(0, y1, h, self.ceil_tex, ceiling=True, step=4, mask=m)
        # sols surélevés, liquide toxique (calculés par le raycaster)
        fill = self.screen.fill
        for color, rect in rc.spans:
            fill(color, rect)

    def draw_meteors(self, horizon):
        """Vide spatial : étoiles filantes et débris enflammés qui traversent le ciel, au-dessus comme
        en dessous de l'épave (calés sur le regard du joueur)."""
        now = pg.time.get_ticks()
        if not hasattr(self, '_meteors'):
            self._meteors = []
        if random.random() < 0.03 and len(self._meteors) < 5:
            self._meteors.append([random.uniform(0, math.tau), random.uniform(-260, 260), now,
                                  random.uniform(700, 1500), random.uniform(-0.4, 0.4), random.random() < 0.3])
        pa = self.game.player.angle
        keep = []
        for m in self._meteors:
            k = (now - m[2]) / m[3]
            if k >= 1:
                continue
            keep.append(m)
            ang = m[0] + m[4] * k
            d = (ang - pa + math.pi) % math.tau - math.pi
            if abs(d) > 1.2:
                continue
            x = HALF_WIDTH + d / HALF_FOV * HALF_WIDTH
            y = horizon + m[1] + 120 * k
            L = 60 if not m[5] else 30
            dx = -m[4] * 120 - 30
            col = (255, 170, 80) if m[5] else (220, 235, 255)
            a = int(255 * math.sin(k * math.pi))
            for i in range(6):
                f = i / 6
                c = tuple(int(v * (1 - f) * a / 255) for v in col)
                pg.draw.line(self.screen, c, (x - dx * f * L / 60, y - 40 * f * L / 60),
                             (x - dx * (f + 0.17) * L / 60, y - 40 * (f + 0.17) * L / 60), 3 if m[5] else 2)
            pg.draw.circle(self.screen, col, (int(x), int(y)), 3 if m[5] else 2)
        self._meteors = keep

    def draw_sky(self, horizon):
        """Ciel de la planète (monde extérieur) : défile avec le regard, teinté par la brume."""
        lvl = self.game.current_level
        if getattr(self, '_sky_level', None) != lvl:        # ciel teinté selon la planète (rouge, glacé...)
            cfg = self.game.map.cfg
            kind = cfg.get('sky_kind')
            if kind == 'desert':                          # (un seul tour de ciel : le soleil n'est pas en double)
                sky = proc.make_desert_sky(2 * WIDTH, self.sky_h)
            elif kind == 'space':                         # (la planète n'apparaît qu'une fois)
                sky = proc.make_space_sky(2 * WIDTH, self.sky_h)
            else:
                sky = self.sky_image.copy()
                sky.fill(cfg.get('sky_tint', (255, 150, 120)), special_flags=pg.BLEND_RGB_MULT)
                haze = proc.vertical_gradient(WIDTH, self.sky_h, (0, 0, 0, 0), (*cfg['fog'], 220), alpha=True)
                sky.blit(haze, (0, 0))
            self._sky_top = sky.get_at((0, 0))[:3]
            self._sky_red = sky
            self._sky_level = lvl
        a = self.game.player.angle
        sw = self._sky_red.get_width()
        off = int(-(a / math.tau) * WIDTH * 2) % sw
        y = horizon - self.sky_h
        self.screen.blit(self._sky_red, (off - sw, y))
        self.screen.blit(self._sky_red, (off, y))
        if y > 0:
            self.screen.fill(getattr(self, '_sky_top', (20, 6, 6)), (0, 0, WIDTH, y))

    def render_game_objects(self):
        objs = self.game.raycasting.objects_to_render
        objs.sort(key=lambda t: t[0], reverse=True)
        occ = getattr(self.game.raycasting, 'occ', None)
        batch = []
        for o in objs:
            if len(o) == 4 and occ is not None:          # sprite : découpé par le relief qui le cache
                if batch:
                    self.screen.blits(batch, False)
                    batch = []
                self.blit_occluded(o[1], o[2], o[0], occ)
            else:
                batch.append((o[1], o[2]))
        if batch:
            self.screen.blits(batch, False)

    def blit_occluded(self, img, pos, dist, occ):
        """Dessine un sprite par bandes verticales en ne gardant que la partie visible : ce qui est derrière
        le rebord d'une plateforme, le sommet d'une dune ou sous le plancher de l'étage reste caché."""
        w, h = img.get_size()
        x0, y0 = int(pos[0]), int(pos[1])
        n = len(occ)
        STRIP = 6                                          # rayons par bande
        lim = dist - 0.05
        r0 = max(0, x0 // SCALE)
        r1 = min(n - 1, (x0 + w - 1) // SCALE)
        if r1 < r0:
            return
        screen = self.screen
        depths = self.game.raycasting.depths
        run_start = None
        r = r0
        while r <= r1:
            re = min(r1, r + STRIP - 1)
            mid = (r + re) // 2
            lst = occ[mid]
            yt, yb = 0.0, HEIGHT
            if dist > depths[mid] + 0.05:                  # derrière le mur de cette colonne : caché
                yt, yb = HEIGHT, 0.0
            if lst:
                for d, t, b in lst:
                    if d >= lim:
                        break
                    yt, yb = t, b
            sx = max(0, r * SCALE - x0)
            ex = min(w, (re + 1) * SCALE - x0)
            if yt <= y0 and yb >= y0 + h:                  # bande entièrement visible : on regroupe
                if run_start is None:
                    run_start = sx
            else:
                if run_start is not None:
                    screen.blit(img, (x0 + run_start, y0), (run_start, 0, sx - run_start, h))
                    run_start = None
                top = max(0, int(yt) - y0)
                bot = min(h, int(yb) - y0 + 1)
                if bot > top and ex > sx:
                    screen.blit(img, (x0 + sx, y0 + top), (sx, top, ex - sx, bot - top))
            r = re + 1
            if r > r1 and run_start is not None:
                screen.blit(img, (x0 + run_start, y0), (run_start, 0, ex - run_start, h))

    # ================================================================ particules
    def new_particle(self, initial=False):
        kind = self.particle_kind
        x = random.uniform(0, WIDTH)
        y = random.uniform(0, HEIGHT) if initial else (HEIGHT + 5 if kind == 'embers' else random.uniform(0, HEIGHT))
        if kind == 'embers':
            return [x, y, random.uniform(-0.01, 0.01), random.uniform(-0.06, -0.025), random.uniform(1500, 5000),
                    random.choice([2, 2, 3]), random.choice([(255, 140, 40), (255, 90, 20), (255, 200, 80)])]
        if kind == 'sand':                         # tempête de sable : grains qui filent à l'horizontale
            return [x, y, random.uniform(0.15, 0.3), random.uniform(-0.01, 0.03), random.uniform(1500, 3000),
                    random.choice([1, 1, 2]), random.choice([(200, 160, 110), (170, 130, 90), (220, 190, 140)])]
        if kind == 'snow':                         # blizzard : flocons poussés par le vent
            return [x, y if initial else -5, random.uniform(0.05, 0.12), random.uniform(0.08, 0.2),
                    random.uniform(3000, 6000), random.choice([1, 2, 2, 3]),
                    random.choice([(200, 210, 220), (160, 170, 185), (230, 235, 240)])]
        if kind == 'ash':                          # cendres rouges qui flottent dans le Nid
            return [x, y, random.uniform(-0.008, 0.008), random.uniform(0.004, 0.015), random.uniform(3000, 8000),
                    random.choice([1, 2, 2]), random.choice([(90, 10, 10), (60, 6, 6), (120, 30, 20)])]
        if kind == 'drips':                        # gouttes qui tombent du plafond (fuites)
            y = random.uniform(0, HEIGHT) if initial else -5
            return [x, y, 0.0, random.uniform(0.12, 0.25), random.uniform(2500, 5000),
                    random.choice([1, 2]), random.choice([(70, 110, 140), (90, 130, 160)])]
        if kind == 'bubbles':                      # bulles qui remontent (base sous-marine)
            y = random.uniform(0, HEIGHT) if initial else HEIGHT + 5
            return [x, y, random.uniform(-0.006, 0.006), random.uniform(-0.05, -0.02), random.uniform(3000, 8000),
                    random.choice([2, 2, 3, 4]), random.choice([(60, 120, 160), (90, 160, 200), (40, 90, 130)])]
        if kind == 'spores':
            return [x, y, random.uniform(-0.01, 0.01), random.uniform(-0.01, 0.01), random.uniform(3000, 8000),
                    random.choice([2, 3]), random.choice([(120, 220, 120), (90, 180, 140)])]
        return [x, y, random.uniform(-0.008, 0.008), random.uniform(0.002, 0.01), random.uniform(3000, 9000),
                random.choice([1, 1, 2]), random.choice([(90, 90, 85), (65, 65, 62)])]

    def draw_particles(self):
        pl = self.game.player
        if self.particle_kind == 'sand' and self.game.map.is_indoor(pl.x, pl.y):
            return                                          # à l'intérieur d'une centrale : pas de sable
        dt = self.game.delta_time
        rel = self.game.player.rel
        screen = self.screen
        wind = getattr(self, 'wind', 0.0)
        for i, p in enumerate(self.particles):
            p[0] += p[2] * dt - rel * 1.4 + wind * dt * 0.9           # rafale : la neige file à l'horizontale
            p[1] += abs(wind) * dt * 0.08
            p[1] += p[3] * dt
            p[4] -= dt
            if p[4] <= 0 or p[1] < -10 or p[1] > HEIGHT + 10:
                self.particles[i] = self.new_particle()
                continue
            p[0] %= WIDTH
            fade = min(1.0, p[4] / 800)
            c = p[6]
            col = (int(c[0] * fade), int(c[1] * fade), int(c[2] * fade))
            screen.fill(col, (int(p[0]), int(p[1]), p[5], p[5]), special_flags=pg.BLEND_RGB_ADD)

    # ================================================================ particules 3D
    # [x, y, z, vx, vy, vz, vie(ms), taille(cases), couleur, type]
    def _add(self, *p):
        if len(self.wparts) < 900:
            self.wparts.append(list(p))

    def spawn_blood(self, x, y, z, n, away_angle, color=(150, 0, 0)):
        for _ in range(min(n, 40)):
            a = away_angle + random.uniform(-1.1, 1.1)
            sp = random.uniform(0.0008, 0.0035)
            c = tuple(int(v * random.uniform(0.45, 0.85)) for v in color)       # sang sombre, pas rose
            self._add(x, y, z + random.uniform(-0.12, 0.12), math.cos(a) * sp, math.sin(a) * sp,
                      random.uniform(0.0, 0.004), random.uniform(500, 1100), random.uniform(0.012, 0.03), c, 'blood')

    def spawn_blood_mist(self, x, y, z, n, color=(150, 0, 0)):
        """Brume de sang qui jaillit à l'impact (volutes rouge sombre)."""
        for _ in range(n):
            self._add(x + random.uniform(-0.1, 0.1), y + random.uniform(-0.1, 0.1), z + random.uniform(-0.1, 0.15),
                      random.uniform(-0.0004, 0.0004), random.uniform(-0.0004, 0.0004), random.uniform(-0.0002, 0.0002),
                      random.uniform(450, 800), random.uniform(0.12, 0.22),
                      (int(color[0] * 0.75), int(color[1] * 0.5), int(color[2] * 0.5)), 'puff')

    def spawn_smoke(self, x, y, z, n, size=(0.2, 0.4), life=(1200, 2400), color=(140, 138, 136), rise=0.0006,
                    spread=0.15):
        """Volutes de fumée réalistes (portes, impacts, feux éteints)."""
        for _ in range(n):
            self._add(x + random.uniform(-spread, spread), y + random.uniform(-spread, spread), z,
                      random.uniform(-0.0003, 0.0003), random.uniform(-0.0003, 0.0003), rise * random.uniform(0.6, 1.4),
                      random.uniform(*life), random.uniform(*size), color, 'puff')

    def spawn_gibs(self, x, y, z, away_angle, color=(150, 0, 0)):
        self.spawn_blood(x, y, z, 40, away_angle, color)
        self.spawn_blood(x, y, z, 30, away_angle + math.pi, color)
        for _ in range(16):
            a = random.uniform(0, math.tau)
            sp = random.uniform(0.001, 0.004)
            c = random.choice([(120, 10, 10), (90, 0, 0), (140, 30, 25), (70, 5, 5)])
            self._add(x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.002, 0.007),
                      random.uniform(4000, 9000), random.uniform(0.014, 0.028), c, 'gib')

    def spawn_sparks(self, x, y, z, back_angle, blue=False):
        cols = [(150, 200, 255), (90, 150, 255), (230, 240, 255)] if blue else \
            [(255, 230, 120), (255, 180, 60), (255, 255, 220)]
        for _ in range(14 if blue else 9):
            a = back_angle + random.uniform(-0.9, 0.9)
            sp = random.uniform(0.001, 0.004)
            self._add(x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(-0.001, 0.004),
                      random.uniform(150, 380), random.uniform(0.008, 0.016),
                      random.choice(cols), 'spark')
        for _ in range(2):                                  # petite volute de poussière (et non des billes)
            a = back_angle + random.uniform(-0.4, 0.4)
            sp = random.uniform(0.0002, 0.0006)
            self._add(x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.0001, 0.0004),
                      random.uniform(500, 900), random.uniform(0.07, 0.12), (120, 116, 108), 'puff')

    def spawn_explosion_particles(self, x, y):
        for _ in range(45):
            a = random.uniform(0, math.tau)
            sp = random.uniform(0.002, 0.007)
            self._add(x, y, 0.3, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.002, 0.009),
                      random.uniform(400, 1300), random.uniform(0.01, 0.025),
                      random.choice([(255, 200, 80), (255, 120, 30), (255, 240, 180)]), 'spark')
        for _ in range(14):
            a = random.uniform(0, math.tau)
            sp = random.uniform(0.001, 0.004)
            self._add(x, y, 0.3, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.003, 0.008),
                      random.uniform(1200, 2500), random.uniform(0.012, 0.025), (35, 30, 26), 'gib')

    def draw_world_particles(self):
        if not self.wparts:
            return
        dt = self.game.delta_time
        rc = self.game.raycasting
        p = self.game.player
        px, py, pa = p.x, p.y, p.angle
        horizon = rc.horizon
        wm = self.game.map.world_map
        res = rc.ray_casting_result
        nres = len(res)
        eye = rc.eye
        floor_at = self.game.map.floor_at
        screen = self.screen
        draw_circle = pg.draw.circle
        g = 0.000018 * dt
        keep = []
        for q in self.wparts:
            q[6] -= dt
            if q[6] <= 0:
                continue
            kind = q[9]
            # physique
            if kind == 'puff':                          # volute douce : grossit, monte, s'estompe
                q[0] += q[3] * dt
                q[1] += q[4] * dt
                q[2] += q[5] * dt
                q[3] *= 0.995
                q[4] *= 0.995
                keep.append(q)
                self._draw_puff(q, px, py, pa, horizon, eye, res, nres, floor_at, rc)
                continue
            if kind == 'mist':
                # q[3], q[4] = cible (brèche), q[5] = vitesse de rotation ; aspiration qui s'accélère
                tx, ty = q[3], q[4]
                ddx, ddy = tx - q[0], ty - q[1]
                dd = math.hypot(ddx, ddy)
                if dd < 0.12:
                    continue
                pull = (0.0006 + 0.0022 / (dd + 0.25)) * dt
                swirl = q[5] * 0.0011 * dt / (dd + 0.4)
                q[0] += ddx / dd * pull - ddy / dd * swirl
                q[1] += ddy / dd * pull + ddx / dd * swirl
                q[2] += (0.53 - q[2]) * min(1.0, 0.002 * dt)
                keep.append(q)
                self._draw_mist(q, dd, px, py, pa, horizon, eye, res, nres, floor_at, rc)
                continue
            elif kind == 'float':                         # apesanteur : rien ne tombe
                pass
            elif kind != 'dust':
                q[5] -= g if kind != 'spark' else g * 0.6
            else:
                q[5] -= g * 0.05
            nx, ny = q[0] + q[3] * dt, q[1] + q[4] * dt
            if (int(nx), int(ny)) in wm:
                q[3] *= -0.3
                q[4] *= -0.3
            else:
                q[0], q[1] = nx, ny
            q[2] += q[5] * dt
            if q[2] <= 0.0:
                q[2] = 0.0
                if kind == 'gib' and abs(q[5]) > 0.002:
                    q[5] = -q[5] * 0.35
                    q[3] *= 0.6
                    q[4] *= 0.6
                else:
                    q[3] = q[4] = q[5] = 0.0
                    if kind == 'blood':
                        q[6] = min(q[6], 300)
            keep.append(q)
            # projection
            dx, dy = q[0] - px, q[1] - py
            delta = (math.atan2(dy, dx) - pa + math.pi) % math.tau - math.pi
            if abs(delta) > HALF_FOV + 0.1:
                continue
            dist = math.hypot(dx, dy) * math.cos(delta)
            if dist < 0.25:
                continue
            sx = (HALF_NUM_RAYS + delta / DELTA_ANGLE) * SCALE
            col = int(sx / SCALE)
            if 0 <= col < nres and dist > res[col][0]:
                continue  # caché par un mur
            k = SCREEN_DIST / dist
            sy = horizon + (eye - floor_at(q[0], q[1]) - q[2]) * k
            rad = max(1, min(4 if kind == 'blood' else 7, int(q[7] * k)))
            # (gouttes de sang : rondes, sans traînée)
            c = q[8]
            fade = min(1.0, q[6] / 400.0)
            if kind != 'spark':
                f = (1 - rc.fog_factor(dist)) * fade
                c = (int(c[0] * f), int(c[1] * f), int(c[2] * f))
            elif fade < 1:
                c = (int(c[0] * fade), int(c[1] * fade), int(c[2] * fade))
                rad = max(1, int(rad * fade))
            draw_circle(screen, c, (int(sx), int(sy)), rad)
        self.wparts = keep

    def _draw_puff(self, q, px, py, pa, horizon, eye, res, nres, floor_at, rc):
        dx, dy = q[0] - px, q[1] - py
        delta = (math.atan2(dy, dx) - pa + math.pi) % math.tau - math.pi
        if abs(delta) > HALF_FOV + 0.3:
            return
        dist = math.hypot(dx, dy) * math.cos(delta)
        if dist < 0.25:
            return
        sx = (HALF_NUM_RAYS + delta / DELTA_ANGLE) * SCALE
        col = int(sx / SCALE)
        if 0 <= col < nres and dist > res[col][0] + 0.1:
            return
        if not hasattr(self, '_puffs'):
            self._puffs = [proc.make_smoke_puff(96, i) for i in range(4)]
            self._puff_cache = {}
        if not hasattr(q, '__len__') or len(q) < 11:
            q.append(random.randint(0, 3))
            q.append(q[6])                                   # durée de vie initiale
        life = q[6] / q[11]                                  # 1 -> 0
        k = SCREEN_DIST / dist
        size = int(q[7] * k * (0.6 + 1.6 * (1 - life)))
        size = max(4, min(500, size - size % 4))
        alpha = int(255 * min(1.0, life * 1.6) * (1 - rc.fog_factor(dist)) * 0.9)
        alpha -= alpha % 16
        if alpha <= 0:
            return
        c = q[8]
        key = (q[10], size, c, alpha)
        img = self._puff_cache.get(key)
        if img is None:
            img = pg.transform.smoothscale(self._puffs[q[10]], (size, size))
            img.fill((*c, 255), special_flags=pg.BLEND_RGBA_MULT)
            img.set_alpha(alpha)
            if len(self._puff_cache) > 700:
                self._puff_cache.clear()
            self._puff_cache[key] = img
        sy = horizon + (eye - floor_at(q[0], q[1]) - q[2]) * k
        self.screen.blit(img, (int(sx) - size // 2, int(sy) - size // 2))

    def _mist_sprite(self, size, alpha):
        key = (size, alpha)
        cache = self.__dict__.setdefault('_mist_cache', {})
        img = cache.get(key)
        if img is None:
            img = pg.Surface((size * 2, size * 2), pg.SRCALPHA)
            for i in range(size, 0, -1):
                a = int(alpha * (1 - i / size) ** 1.6)
                pg.draw.circle(img, (255, 255, 255, a), (size, size), i)
            if len(cache) > 300:
                cache.clear()
            cache[key] = img
        return img

    def _draw_mist(self, q, dd, px, py, pa, horizon, eye, res, nres, floor_at, rc):
        """Bouffée de brume douce et translucide (plus transparente en approchant du trou)."""
        dx, dy = q[0] - px, q[1] - py
        delta = (math.atan2(dy, dx) - pa + math.pi) % math.tau - math.pi
        if abs(delta) > HALF_FOV + 0.2:
            return
        dist = math.hypot(dx, dy) * math.cos(delta)
        if dist < 0.3:
            return
        sx = (HALF_NUM_RAYS + delta / DELTA_ANGLE) * SCALE
        col = int(sx / SCALE)
        if 0 <= col < nres and dist > res[col][0] + 0.05:
            return
        k = SCREEN_DIST / dist
        sy = horizon + (eye - floor_at(q[0], q[1]) - q[2]) * k
        size = max(2, min(90, int(q[7] * k * min(1.0, dd / 0.8 + 0.25))))
        size -= size % 2
        life = min(1.0, q[6] / 500.0)
        alpha = int(120 * life * (1 - rc.fog_factor(dist)) * min(1.0, dd / 0.5))
        alpha -= alpha % 6
        if alpha <= 0:
            return
        img = self._mist_sprite(size, alpha)
        c = q[8]
        tinted = img.copy()
        tinted.fill((*c, 255), special_flags=pg.BLEND_RGBA_MULT)
        self.screen.blit(tinted, (int(sx) - size, int(sy) - size))

    def spawn_weld_sparks(self, x, y, z, back_angle):
        """Soudure : gerbe dense d'étincelles qui rebondissent au sol + gouttes de métal en fusion."""
        for _ in range(16):
            a = back_angle + random.uniform(-1.3, 1.3)
            sp = random.uniform(0.002, 0.007)
            self._add(x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(-0.002, 0.006),
                      random.uniform(300, 800), random.uniform(0.006, 0.014),
                      random.choice([(255, 240, 170), (255, 200, 90), (255, 255, 230), (180, 220, 255)]), 'spark')
        for _ in range(3):
            a = back_angle + random.uniform(-0.8, 0.8)
            sp = random.uniform(0.0008, 0.0025)
            self._add(x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.0, 0.002),
                      random.uniform(900, 1600), random.uniform(0.012, 0.02),
                      random.choice([(255, 140, 30), (255, 100, 20)]), 'gib')

    def splatter(self, amount=6):
        self.splatter_alpha = 90.0
        self.visor_blood(amount)

    def visor_blood(self, amount=6):
        """Le sang gicle sur la visière : éclaboussures réalistes qui dégoulinent puis sèchent."""
        if not self.game.options['visor_blood']:
            return
        now = pg.time.get_ticks()
        for _ in range(max(1, amount // 2)):
            size = random.randint(70, 220)
            x = random.uniform(80, WIDTH - 80)
            y = random.uniform(40, HEIGHT * 0.65)
            drips = [(random.uniform(-0.3, 0.3) * size, random.uniform(0.012, 0.035), random.uniform(1.5, 4))
                     for _ in range(random.randint(1, 4))]
            self.visor_drops.append([x, y, size, now, random.randint(0, 7), random.uniform(5000, 8000), drips])
        self.visor_drops = self.visor_drops[-14:]

    def draw_visor(self):
        now = pg.time.get_ticks()
        screen = self.screen
        keep = []
        if not hasattr(self, '_splats'):
            self._splats = [proc.make_blood_splat(i, 160) for i in range(8)]
            self._splat_cache = {}
        for d in self.visor_drops:
            if len(d) != 7 or not isinstance(d[6], list) or (d[6] and len(d[6][0]) != 3):
                continue
            x, y, size, t0, idx, life, drips = d
            age = now - t0
            if age > life:
                continue
            keep.append(d)
            a = 1.0 if age < life * 0.55 else 1 - (age - life * 0.55) / (life * 0.45)
            dry = min(1.0, age / life)                       # le sang sèche : plus sombre
            key = (idx, size // 10, int(a * 8), int(dry * 4))
            img = self._splat_cache.get(key)
            if img is None:
                img = pg.transform.smoothscale(self._splats[idx], (size, size))
                v = int(255 * (1 - 0.45 * dry))
                img.fill((v, v, v, 255), special_flags=pg.BLEND_RGBA_MULT)
                img.set_alpha(int(235 * a))
                if len(self._splat_cache) > 300:
                    self._splat_cache.clear()
                self._splat_cache[key] = img
            slide = min(1.0, age / life) * size * 0.18          # la tache glisse lentement et s'étire
            stretch = 1 + 0.25 * min(1.0, age / life)
            if stretch > 1.02:
                img = pg.transform.smoothscale(img, (size, int(size * stretch)))
            screen.blit(img, (int(x - size / 2), int(y - size / 2 + slide)))
            pass                                             # (pas de coulures en traits)
        self.visor_drops = keep
        # visière fissurée quand on est gravement blessé
        p = self.game.player
        if p.health <= 35 and p.health > 0:
            if self.crack is None:
                self.crack = self.make_crack()
            screen.blit(self.crack, (0, 0))
        elif p.health > 55:
            self.crack = None
        # indicateur de direction des dégâts
        for ang, t0 in self.hit_dirs:
            age = now - t0
            if age > 900:
                continue
            a = ang - p.angle + math.pi / 2
            alpha = 1 - age / 900
            for k in range(-3, 4):
                aa = a + k * 0.07
                x0 = HALF_WIDTH + math.cos(aa - math.pi) * 0 + math.sin(aa) * 0
                px = HALF_WIDTH + math.cos(aa - math.pi / 2) * 110
                py = HALF_HEIGHT + math.sin(aa - math.pi / 2) * 110
                pg.draw.circle(screen, (int(255 * alpha), 30, 30), (int(px), int(py)), 4)
        self.hit_dirs = [h for h in self.hit_dirs if now - h[1] < 900]

    def make_crack(self):
        s = pg.Surface(RES, pg.SRCALPHA)
        cx, cy = random.randint(150, WIDTH - 150), random.randint(80, HEIGHT - 200)
        for _ in range(9):
            a = random.uniform(0, math.tau)
            x, y = cx, cy
            for _ in range(random.randint(4, 8)):
                a += random.uniform(-0.6, 0.6)
                L = random.uniform(20, 70)
                nx, ny = x + math.cos(a) * L, y + math.sin(a) * L
                pg.draw.line(s, (220, 240, 255, 150), (x, y), (nx, ny), 2)
                pg.draw.line(s, (255, 255, 255, 60), (x + 1, y + 1), (nx + 1, ny + 1), 1)
                x, y = nx, ny
        pg.draw.circle(s, (230, 245, 255, 120), (cx, cy), 8, 2)
        return s

    # ================================================================ effets
    def on_damage(self, damage, source=None):
        self.damage_alpha = min(255.0, self.damage_alpha + 70 + damage * 6)
        if source is not None:
            p = self.game.player
            self.hit_dirs.append((math.atan2(source[1] - p.y, source[0] - p.x), pg.time.get_ticks()))
            if math.hypot(source[0] - p.x, source[1] - p.y) < 1.6:
                self.visor_blood(3)

    def player_damage(self):
        self.on_damage(10)

    def burn(self):
        self.burn_alpha = 200.0

    def toxic(self):
        self.toxic_alpha = 120.0

    def hitmarker(self, kill=False):
        self.hitmarker_time = pg.time.get_ticks()
        self.hitmarker_kill = kill
        if kill:
            self.face_grin_time = pg.time.get_ticks()

    def draw_screen_effects(self):
        dt = self.game.delta_time
        self.blit_frame(self.vignette, self.vignette_hole)
        self.splatter_alpha = 0.0
        if self.damage_alpha > 1:
            self.red_vignette.set_alpha(int(self.damage_alpha))
            self.blit_frame(self.red_vignette, self.red_hole)
            self.damage_alpha = max(0.0, self.damage_alpha - dt * 0.35)
        if self.toxic_alpha > 1:
            self.toxic_vignette.set_alpha(int(self.toxic_alpha))
            self.screen.blit(self.toxic_vignette, (0, 0))
            self.toxic_alpha = max(0.0, self.toxic_alpha - dt * 0.12)
        if self.burn_alpha > 1:
            self.burn_vignette.set_alpha(int(self.burn_alpha))
            self.blit_frame(self.burn_vignette, self.burn_hole)
            self.burn_alpha = max(0.0, self.burn_alpha - dt * 0.4)
        p = self.game.player
        if 0 < p.health <= 30:
            pulse = (math.sin(pg.time.get_ticks() * 0.008) + 1) / 2
            self.red_vignette.set_alpha(int(60 + 90 * pulse))
            self.blit_frame(self.red_vignette, self.red_hole)

    # ================================================================ HUD "casque" (holographique)
    CYAN = (80, 220, 255)
    CYAN_DIM = (40, 110, 140)
    BOOT_REVEAL = {'vital': 3100, 'ammo': 3500, 'radar': 3900, 'objective': 4300, 'compass': 4600,
                   'crosshair': 4900, 'weapon': 5100}
    BOOT_END = 7400
    T_CLAC = 1550
    BOOT_LOG = [
        "ARMURE TACTIQUE MK-IV  //  DEMARRAGE",
        "> Liaison neuronale ................ OK",
        "> Biometrie : pouls 96 bpm ......... OK",
        "> Integrite de l'armure ............ 100%",
        "> Arme : PISTOLET M-9 .............. ARMEE",
        "> Detection des menaces ............ ACTIVE",
        "> Air exterieur : contamination .... CRITIQUE",
        "> Signal de detresse : Dr TRAC ..... LOCALISE",
    ]

    def init_hud(self):
        mono = 'dejavusansmono,consolas,couriernew,monospace'
        self.font_mono_big = pg.font.SysFont(mono, 38, bold=True)
        self.font_mono = pg.font.SysFont(mono, 17, bold=True)
        self.font_mono_small = pg.font.SysFont(mono, 13, bold=True)
        self.helmet_overlay = proc.make_helmet_overlay(WIDTH, HEIGHT)
        self.helmet_hole = self.hole_rect(0.62)
        self.boot_start = None
        self.helmet_obj = None
        self.panel_vital = self.make_panel(250, 82, cut='right')
        self.panel_ammo = self.make_panel(220, 82, cut='left')
        self.panel_obj = self.make_panel(520, 46, cut='right')

    def make_panel(self, w, h, cut='right'):
        s = pg.Surface((w, h), pg.SRCALPHA)
        c = 18
        if cut == 'right':
            pts = [(0, 0), (w - c, 0), (w, c), (w, h), (0, h)]
        else:
            pts = [(c, 0), (w, 0), (w, h), (0, h), (0, c)]
        pg.draw.polygon(s, (4, 18, 26, 165), pts)
        pg.draw.polygon(s, self.CYAN + (210,), pts, 2)
        for y in range(4, h, 4):                       # lignes de balayage
            pg.draw.line(s, (80, 220, 255, 14), (2, y), (w - 2, y))
        return s

    def start_boot(self):
        self.boot_start = pg.time.get_ticks()
        self._boot_done = set()

    def boot_time(self):
        return None if self.boot_start is None else pg.time.get_ticks() - self.boot_start

    def hud_on(self, name):
        t = self.boot_time()
        if t is None:
            return True
        r = self.BOOT_REVEAL[name]
        if t < r:
            return False
        if t < r + 300:
            return (t // 45) % 3 != 0                  # apparition "glitch"
        return True

    def mono(self, s, color, font=None):
        return self.text(font or self.font_mono, s, color)

    def draw_player_face(self, x, y):
        if pg.time.get_ticks() - self.face_grin_time < 1000:
            self.screen.blit(self.face_grin_image, (x, y))
            return
        p = self.game.player
        pct = p.health / p.max_health * 100
        idx = 0 if pct > 80 else 1 if pct > 60 else 2 if pct > 40 else 3 if pct > 20 else 4
        self.screen.blit(self.face_images[idx], (x, y))

    def seg_bar(self, x, y, w, h, frac, color, n=12):
        gap = 3
        sw = (w - gap * (n - 1)) / n
        lit = frac * n
        for i in range(n):
            c = color if i < lit else (25, 45, 55)
            self.screen.fill(c, (int(x + i * (sw + gap)), y, max(1, int(sw)), h))

    def draw_hud(self):
        game = self.game
        p = game.player
        w = game.weapon
        screen = self.screen
        now = pg.time.get_ticks()
        if self.hud_on('vital'):
            x0, y0 = 14, HEIGHT - 96
            screen.blit(self.panel_vital, (x0, y0))
            self.draw_player_face(x0 + 8, y0 + 7)
            low = p.health <= 25
            col = (255, 70, 70) if low and (now // 250) % 2 == 0 else (235, 250, 255)
            screen.blit(self.mono('VITAL', self.CYAN, self.font_mono_small), (x0 + 80, y0 + 6))
            screen.blit(self.mono(f"{max(0, p.health):3d}", col, self.font_mono_big), (x0 + 78, y0 + 18))
            hcol = (255, 60, 60) if p.health <= 25 else (255, 200, 60) if p.health <= 50 else (90, 255, 140)
            self.seg_bar(x0 + 152, y0 + 30, 88, 10, p.health / p.max_health, hcol, 8)
            screen.blit(self.mono('ARMURE', self.CYAN_DIM, self.font_mono_small), (x0 + 152, y0 + 46))
            self.seg_bar(x0 + 152, y0 + 62, 88, 7, p.armor / 100, (90, 180, 255), 8)
            if p.has_key:
                screen.blit(self.key_icon, (x0 + 252, y0 + 20))
        if self.hud_on('ammo'):
            x0, y0 = WIDTH - 234, HEIGHT - 96
            screen.blit(self.panel_ammo, (x0, y0))
            ammo = int(p.ammo.get(w.current_weapon, 0))
            col = (255, 70, 70) if ammo <= 5 and (now // 250) % 2 == 0 else (235, 250, 255)
            screen.blit(self.mono(w.label, self.CYAN, self.font_mono_small), (x0 + 26, y0 + 6))
            t = self.mono(f"{ammo:3d}", col, self.font_mono_big)
            screen.blit(t, (x0 + 26, y0 + 18))
            screen.blit(self.mono('%' if w.current_weapon == 'extincteur' else 'MUN.', self.CYAN_DIM, self.font_mono_small),
                        (x0 + 26 + t.get_width() + 6, y0 + 40))
            other = [n for n in w.unlocked_weapons if n != w.current_weapon]
            if other:
                o = other[0]
                screen.blit(self.mono(f"{w.INVENTORY[o]['label']} {int(p.ammo.get(o, 0))}", self.CYAN_DIM, self.font_mono_small),
                            (x0 + 26, y0 + 62))
            ng = p.ammo.get('grenade', 0)
            gcol = self.CYAN if ng else self.CYAN_DIM
            gl = self.mono(f"GRENADES {ng} [G]  COUTEAU [V]", gcol, self.font_mono_small)
            screen.blit(gl, (WIDTH - 14 - gl.get_width(), y0 - 16))
            if w.current_weapon == 'plasma':      # jauge de chaleur des bobines
                hc = (90, 210, 255) if w.heat < 55 else (255, 150, 50) if w.heat < 85 else (255, 60, 40)
                if w.overheated and (now // 150) % 2 == 0:
                    hc = (255, 255, 255)
                screen.blit(self.mono('CHALEUR', self.CYAN_DIM, self.font_mono_small), (x0 + 152, y0 + 38))
                self.seg_bar(x0 + 152, y0 + 54, 62, 6, w.heat / 100, hc, 8)
            for i, name in enumerate(w.ORDER):
                if name in w.unlocked_weapons:
                    c = self.CYAN if name == w.current_weapon else self.CYAN_DIM
                    pg.draw.rect(screen, c, (x0 + 180 + i * 16, y0 + 10, 11, 22), 0 if name == w.current_weapon else 1)
        if self.hud_on('objective') and getattr(game, 'arena', None) is None:
            screen.blit(self.panel_obj, (14, 12))
            screen.blit(self.mono('OBJECTIF', self.CYAN, self.font_mono_small), (24, 16))
            screen.blit(self.text(self.font_small, game.current_objective()[11:] if game.current_objective().startswith('OBJECTIF')
                                  else game.current_objective(), (235, 250, 255)), (24, 28))
        if self.hud_on('compass'):
            self.draw_compass()

    def draw_objective_marker(self):
        """Marqueur holographique de la prochaine étape (visible à travers les murs)."""
        target = self.game.objective_target()
        self.obj_target = target
        if not target:
            return
        tx, ty, label = target
        p = self.game.player
        rc = self.game.raycasting
        dx, dy = tx - p.x, ty - p.y
        dist = math.hypot(dx, dy)
        delta = (math.atan2(dy, dx) - p.angle + math.pi) % math.tau - math.pi
        screen = self.screen
        pulse = 0.75 + 0.25 * math.sin(pg.time.get_ticks() * 0.006)
        col = (int(255 * pulse), int(210 * pulse), 60)
        if abs(delta) < HALF_FOV * 0.95 and dist > 0.6:
            sx = (HALF_NUM_RAYS + delta / DELTA_ANGLE) * SCALE
            nd = max(0.4, dist * math.cos(delta))
            z = self.game.map.floor_at(tx, ty) + 0.75
            sy = rc.horizon - (z - rc.eye) * SCREEN_DIST / nd
            sy = max(110, min(HEIGHT - 130, sy))
            s = 9
            pts = [(sx, sy - s), (sx + s, sy), (sx, sy + s), (sx - s, sy)]
            pg.draw.polygon(screen, (0, 0, 0), [(x + 2, y + 2) for x, y in pts])
            pg.draw.polygon(screen, col, pts, 2)
            pg.draw.circle(screen, col, (int(sx), int(sy)), 2)
            t = self.mono(f"{label}  {dist:.0f} m", col, self.font_mono_small)
            screen.blit(t, t.get_rect(center=(sx, sy - 20)))
        else:
            # hors champ : flèche sur le bord de l'écran
            side = 1 if delta > 0 else -1
            x = HALF_WIDTH + side * (HALF_WIDTH - 60)
            y = HALF_HEIGHT
            pts = [(x + side * 18, y), (x, y - 13), (x, y + 13)]
            pg.draw.polygon(screen, col, pts)
            t = self.mono(f"{label} {dist:.0f} m", col, self.font_mono_small)
            screen.blit(t, t.get_rect(center=(x - side * 20, y + 26)))

    def draw_compass(self):
        """Bande de cap en haut au centre."""
        p = self.game.player
        dv = getattr(self.game, 'driving', None)
        cx, y, half = HALF_WIDTH, (132 if (dv is not None and dv.inside) else 64), 150   # (sous le rétroviseur)
        screen = self.screen
        pg.draw.line(screen, self.CYAN_DIM, (cx - half, y + 14), (cx + half, y + 14), 1)
        deg = math.degrees(p.angle) % 360
        marks = {0: 'E', 90: 'S', 180: 'O', 270: 'N'}
        for m in range(0, 360, 15):
            dd = (m - deg + 540) % 360 - 180
            if abs(dd) > 50:
                continue
            x = cx + dd * half / 50
            if m in marks:
                t = self.mono(marks[m], self.CYAN)
                screen.blit(t, t.get_rect(center=(x, y + 2)))
            else:
                pg.draw.line(screen, self.CYAN_DIM, (x, y + 8), (x, y + 14), 1)
        pg.draw.polygon(screen, self.CYAN, [(cx, y + 16), (cx - 5, y + 23), (cx + 5, y + 23)])
        tgt = getattr(self, 'obj_target', None)
        if tgt:
            a = math.degrees(math.atan2(tgt[1] - p.y, tgt[0] - p.x)) % 360
            dd = (a - deg + 540) % 360 - 180
            x = cx + max(-50, min(50, dd)) * half / 50
            pg.draw.polygon(screen, (255, 210, 60), [(x, y - 2), (x + 5, y + 4), (x, y + 10), (x - 5, y + 4)])
        name = self.mono(self.game.map.cfg['name'], self.CYAN_DIM, self.font_mono_small)
        screen.blit(name, name.get_rect(center=(cx, y + 34)))

    def draw_crosshair(self):
        if not self.hud_on('crosshair') or not self.game.options['crosshair']:
            return
        if getattr(self.game.player, 'ads', 0.0) > 0.3 or getattr(self.game, 'driving', None):
            return                                          # en visée / au volant : pas de viseur
        if self.game.weapon.current_weapon == 'sniper':
            return                                          # fusil de précision : on vise avec la lunette
        p = self.game.player
        gap = 6 + (6 if p.moving else 0) + (8 if self.game.weapon.reloading else 0)
        cx, cy = HALF_WIDTH, HALF_HEIGHT
        c = self.game.options.crosshair_color()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a = (cx + dx * gap, cy + dy * gap)
            b = (cx + dx * (gap + 8), cy + dy * (gap + 8))
            pg.draw.line(self.screen, (0, 0, 0), a, b, 4)
            pg.draw.line(self.screen, c, a, b, 2)
        pg.draw.circle(self.screen, c, (cx, cy), 1)
        if pg.time.get_ticks() - self.hitmarker_time < 160:
            col = (255, 40, 40) if self.hitmarker_kill else (255, 255, 255)
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                pg.draw.line(self.screen, col, (cx + dx * 7, cy + dy * 7), (cx + dx * 14, cy + dy * 14), 3)

    def draw_prompt(self):
        if not self.prompt or self.game.dialogue_active:
            return
        txt = self.mono(self.prompt, (235, 250, 255))
        rect = txt.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.66)))
        box = rect.inflate(30, 14)
        s = pg.Surface(box.size, pg.SRCALPHA)
        s.fill((4, 18, 26, 175))
        self.screen.blit(s, box)
        pg.draw.rect(self.screen, self.CYAN, box, 1)
        pg.draw.line(self.screen, self.CYAN, box.topleft, (box.left + 12, box.top), 3)
        pg.draw.line(self.screen, self.CYAN, box.bottomright, (box.right - 12, box.bottom - 1), 3)
        self.screen.blit(txt, rect)

    def draw_helmet(self):
        self.blit_frame(self.helmet_overlay, self.helmet_hole)

    # ---------------------------------------------------------- séquence du casque
    HELMET_IMG = 'resources/sprites/casque/0.png'
    HELMET_HOLE = (335, 235)            # centre de l'ouverture du casque dans l'image

    def draw_helmet_put_on(self, t):
        """Les mains du soldat montent le casque devant lui puis l'enfilent (zoom dans l'ouverture)."""
        screen = self.screen
        if self.helmet_obj is None:
            try:
                self.helmet_obj = pg.image.load(self.HELMET_IMG).convert_alpha()
            except (pg.error, FileNotFoundError):
                self.helmet_obj = proc.make_helmet_object()
        img = self.helmet_obj
        iw, ih = img.get_size()
        hx, hy = self.HELMET_HOLE if img.get_width() == 669 else (iw / 2, ih * 0.6)
        base = WIDTH * 0.82 / iw                       # le casque tenu à bout de bras
        if t < 850:
            k = 1 - (1 - t / 850) ** 3                 # montée depuis le bas de l'écran
            scale = base
            ax = HALF_WIDTH + math.sin(t * 0.006) * 6
            final_y = HEIGHT - ih * base + hy * base
            ay = final_y + (1 - k) * HEIGHT * 0.9 + math.sin(t * 0.009) * 4
            dark = 0.0
        else:
            k = min(1.0, (t - 850) / 700)
            e = k ** 2.4                               # accélère en approchant du visage
            scale = base * (1 + 11 * e)
            final_y = HEIGHT - ih * base + hy * base
            ax = HALF_WIDTH
            ay = final_y + (HEIGHT * 0.42 - final_y) * min(1.0, k * 1.6)
            dark = max(0.0, (k - 0.55) / 0.45)
        # ne redimensionner que la partie de l'image visible à l'écran
        sx0 = max(0.0, hx - ax / scale)
        sy0 = max(0.0, hy - ay / scale)
        sx1 = min(iw, hx + (WIDTH - ax) / scale)
        sy1 = min(ih, hy + (HEIGHT - ay) / scale)
        if sx1 - sx0 >= 1 and sy1 - sy0 >= 1:
            sub = img.subsurface((int(sx0), int(sy0), max(1, int(sx1 - sx0)), max(1, int(sy1 - sy0))))
            dw = int(sub.get_width() * scale)
            dh = int(sub.get_height() * scale)
            if dw > 0 and dh > 0:
                part = pg.transform.smoothscale(sub, (dw, dh))
                screen.blit(part, (int(ax + (int(sx0) - hx) * scale), int(ay + (int(sy0) - hy) * scale)))
        if dark > 0:
            shade = pg.Surface(RES, pg.SRCALPHA)
            shade.fill((0, 0, 0, int(255 * min(1.0, dark ** 1.5))))
            screen.blit(shade, (0, 0))

    # ---------------------------------------------------------- mise en service du casque (v2)
    BOOT_SOUNDS = [(1640, 'mag_click'), (1700, 'pressurize'), (1760, 'mag_click'), (1880, 'mag_click'),
                   (1950, 'powerup')]
    ARMOR_PARTS = [('CASQUE', 'head'), ('TORSE', 'torso'), ('BRAS G.', 'arm_l'), ('BRAS D.', 'arm_r'),
                   ('JAMBES', 'legs'), ('SERVOMOTEURS', 'servo')]

    def boot_sfx(self, t):
        """Déclenche chaque son de la séquence une seule fois, au bon moment."""
        snd = self.game.sound
        done = self._boot_done
        if 'breath' not in done:
            done.add('breath')
            br = getattr(snd, 'helmet_breath', None)
            self._breath_ch = br.play(-1, fade_ms=300) if br is not None else None
        for when, name in self.BOOT_SOUNDS:
            if t >= when and (when, name) not in done:
                done.add((when, name))
                s = getattr(snd, name, None)
                if s is not None:
                    s.play()
        for name, when in self.BOOT_REVEAL.items():                 # tic à chaque élément du HUD
            if t >= when and ('hud', name) not in done:
                done.add(('hud', name))
                if getattr(snd, 'hud_tick', None):
                    snd.hud_tick.play()
        if t >= 5600 and 'chime' not in done:
            done.add('chime')
            if getattr(snd, 'online_chime', None):
                snd.online_chime.play()
        if t >= 4800 and 'breath_off' not in done and getattr(self, '_breath_ch', None):
            done.add('breath_off')
            self._breath_ch.fadeout(1500)

    def stop_boot_sounds(self):
        ch = getattr(self, '_breath_ch', None)
        if ch:
            ch.fadeout(300)
        self._breath_ch = None

    def boot_fog(self):
        if getattr(self, '_fog', None) is None:
            fog = proc.radial_alpha(WIDTH, HEIGHT, (210, 225, 235), inner=0.15, power=1.2, strength=235)
            rng = random.Random(7)
            for _ in range(160):                                      # gouttelettes de condensation
                x, y = rng.randrange(WIDTH), rng.randrange(HEIGHT)
                pg.draw.circle(fog, (235, 245, 250, rng.randint(60, 140)), (x, y), rng.choice([1, 2, 2, 3]))
            self._fog = fog
        return self._fog

    def draw_ecg_panel(self, t):
        """Panneau biométrique : électrocardiogramme qui défile, pouls qui se calme, armure diagnostiquée."""
        screen = self.screen
        a = min(1.0, (t - 2400) / 300) if t < 6200 else max(0.0, 1 - (t - 6200) / 700)
        if a <= 0:
            return
        x0, y0, w, h = WIDTH - 300, 172, 260, 250
        panel = pg.Surface((w, h), pg.SRCALPHA)
        panel.fill((4, 18, 26, int(150 * a)))
        pg.draw.rect(panel, self.CYAN + (int(220 * a),), panel.get_rect(), 1)
        # ECG
        bpm = 124 - 50 * min(1.0, max(0.0, (t - 2400) / 3400))       # le soldat reprend son souffle
        period = 60000 / bpm
        pts = []
        for i in range(0, w - 20, 3):
            ph = ((t - (w - 20 - i) * 9) % period) / period
            v = 0.0
            if 0.10 < ph < 0.14:
                v = (ph - 0.10) / 0.04 * 0.25
            elif 0.14 < ph < 0.17:
                v = -1.0 + (0.17 - ph) / 0.03 * 0.6
            elif 0.17 < ph < 0.21:
                v = 1.0 - (ph - 0.17) / 0.04 * 1.3
            elif 0.30 < ph < 0.40:
                v = 0.25 * math.sin((ph - 0.30) / 0.10 * math.pi)
            pts.append((10 + i, 58 - v * 26))
        if len(pts) > 1:
            pg.draw.lines(panel, (90, 255, 140, int(255 * a)), False, pts, 2)
        f = self.font_mono_small
        panel.blit(f.render("BIOMETRIE", True, self.CYAN), (10, 6))
        panel.blit(f.render(f"POULS {int(bpm):3d} BPM", True, (90, 255, 140)), (w - 118, 6))
        # silhouette de l'armure : chaque partie passe au cyan quand elle est vérifiée
        ox, oy = 50, 110
        shapes = {'head': ('c', (ox, oy + 10), 11), 'torso': ('r', (ox - 14, oy + 24, 28, 44)),
                  'arm_l': ('r', (ox - 28, oy + 26, 11, 38)), 'arm_r': ('r', (ox + 17, oy + 26, 11, 38)),
                  'legs': ('r', (ox - 13, oy + 70, 26, 50)), 'servo': ('r', (ox - 16, oy + 66, 32, 6))}
        for i, (label, key) in enumerate(self.ARMOR_PARTS):
            ok = t > 3000 + i * 230
            col = (80, 220, 255, int(255 * a)) if ok else (60, 70, 80, int(200 * a))
            sh = shapes[key]
            if sh[0] == 'c':
                pg.draw.circle(panel, col, sh[1], sh[2], 2)
            else:
                pg.draw.rect(panel, col, sh[1], 2)
            txt = f"{label:<13}{'OK' if ok else '..'}"
            panel.blit(f.render(txt, True, (210, 240, 250) if ok else (90, 110, 120)), (110, 100 + i * 20))
        panel.set_alpha(int(255 * a))
        screen.blit(panel, (x0, y0))

    def draw_calibration_rings(self, t):
        """Calibrage de la visée : des anneaux se resserrent sur le centre jusqu'au viseur."""
        if not 4100 < t < 5000:
            return
        k = (t - 4100) / 900
        for i in range(3):
            r = int(150 * (1 - k) * (1 + i * 0.35)) + 8
            pg.draw.circle(self.screen, (80, 220, 255), (HALF_WIDTH, HALF_HEIGHT), r, 1)
        m = self.mono(f"CALIBRAGE VISEE {int(k * 100):3d}%", self.CYAN_DIM, self.font_mono_small)
        self.screen.blit(m, m.get_rect(midtop=(HALF_WIDTH, HALF_HEIGHT + 40)))

    def draw_boot(self):
        """Le soldat enfile son casque : il monte devant lui, descend sur ses yeux (clac, verrous, pression),
        la visière s'allume (mise au point, buée), puis l'armure se diagnostique et l'interface démarre."""
        t = self.boot_time()
        if t is None:
            return
        if t < 60:
            self._boot_done = set()
        self.boot_sfx(t)
        screen = self.screen
        if t < 1550:
            self.draw_helmet_put_on(t)
            return
        if t < 1950:                                                 # verrouillage + pressurisation
            screen.fill((0, 0, 0))
            k = min(1.0, max(0.0, (t - 1650) / 300))
            for i, when in enumerate((1640, 1760, 1880)):            # 3 verrous
                on = t >= when
                c = (80, 220, 255) if on else (40, 60, 70)
                pg.draw.rect(screen, c, (HALF_WIDTH - 70 + i * 50, HALF_HEIGHT - 50, 40, 12), 0 if on else 1)
            m = self.mono('VERROUILLAGE DU CASQUE', self.CYAN_DIM)
            screen.blit(m, m.get_rect(center=(HALF_WIDTH, HALF_HEIGHT - 16)))
            pg.draw.rect(screen, (40, 60, 70), (HALF_WIDTH - 120, HALF_HEIGHT + 14, 240, 10), 1)
            pg.draw.rect(screen, (80, 220, 255), (HALF_WIDTH - 118, HALF_HEIGHT + 16, int(236 * k), 6))
            m2 = self.mono(f'PRESSURISATION {int(k * 100):3d}%', (120, 170, 185), self.font_mono_small)
            screen.blit(m2, m2.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 40)))
            return
        # mise au point : l'image est floue puis devient nette
        if t < 3100:
            blur = 1 - (t - 1950) / 1150
            if blur > 0.05:
                d = max(2, int(2 + 14 * blur))
                small = pg.transform.smoothscale(screen, (WIDTH // d, HEIGHT // d))
                screen.blit(pg.transform.smoothscale(small, RES), (0, 0))
        # parasites de démarrage (bandes décalées)
        if 1950 < t < 2700 and random.random() < 0.45:
            for _ in range(random.randint(2, 6)):
                y = random.randrange(0, HEIGHT - 20)
                hh = random.randint(4, 22)
                strip = screen.subsurface((0, y, WIDTH, hh)).copy()
                screen.blit(strip, (random.randint(-40, 40), y))
        # buée sur la visière : se dissipe, revient un peu à chaque expiration
        if t < 4800:
            fade = max(0.0, 1 - (t - 1950) / 2600)
            breath = max(0.0, math.sin((t - 1950) / 3400 * math.tau * 2)) * 0.25 * fade
            self.boot_fog().set_alpha(int(255 * min(1.0, fade * 0.8 + breath)))
            screen.blit(self.boot_fog(), (0, 0))
        if t < 2800:                                                 # balayage d'allumage de la visière
            self.draw_helmet()
            y = int(HEIGHT * (t - 1950) / 850)
            screen.fill((0, 0, 0), (0, y, WIDTH, HEIGHT - y))
            tint = pg.Surface((WIDTH, max(1, y)), pg.SRCALPHA)
            tint.fill((60, 200, 255, int(90 * (1 - (t - 1950) / 850))))
            screen.blit(tint, (0, 0))
            pg.draw.line(screen, (180, 245, 255), (0, y), (WIDTH, y), 3)
            pg.draw.line(screen, self.CYAN, (0, y - 4), (WIDTH, y - 4), 1)
            return
        self.draw_ecg_panel(t)
        self.draw_calibration_rings(t)
        ta = t - 600  # la suite (calibration, journal) est décalée d'autant
        if ta < 3200:                                                # balayage de calibration
            x = int(WIDTH * (ta - 2200) / 1000)
            pg.draw.line(screen, self.CYAN, (x, 30), (x, HEIGHT - 30), 2)
            for gx in range(0, x, 50):
                pg.draw.line(screen, (40, 110, 140), (gx, 30), (gx, HEIGHT - 30), 1)
        if ta < self.BOOT_END:                                       # journal tapé lettre par lettre
            alpha = 255 if ta < 5800 else max(0, int(255 * (1 - (ta - 5800) / 1000)))
            chars = int((ta - 2200) / 16)
            y = 120
            panel = pg.Surface((470, 26 + 22 * len(self.BOOT_LOG)), pg.SRCALPHA)
            panel.fill((4, 18, 26, int(150 * alpha / 255)))
            pg.draw.rect(panel, self.CYAN + (alpha,), panel.get_rect(), 1)
            screen.blit(panel, (40, y - 12))
            for i, line in enumerate(self.BOOT_LOG):
                if chars <= 0:
                    break
                if ('log', i) not in self._boot_done:              # un bip par ligne qui s'affiche
                    self._boot_done.add(('log', i))
                    blips = getattr(self.game.sound, 'ui_blips', [])
                    if blips:
                        blips[i % len(blips)].play()
                shown = line[:chars]
                chars -= len(line)
                col = (255, 90, 90) if 'CRITIQUE' in line and len(shown) == len(line) else (
                    self.CYAN if line.startswith('ARMURE') else (210, 240, 250))
                txt = self.font_mono.render(shown, True, col)
                txt.set_alpha(alpha)
                screen.blit(txt, (52, y))
                y += 22
        if 5000 < ta < 6600:
            if (ta // 60) % 7 != 0:
                big = self.font_title.render('SYSTEMES EN LIGNE', True, self.CYAN)
                r = big.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.38)))
                screen.blit(big, r)
                pg.draw.line(screen, self.CYAN, (r.left, r.bottom + 6), (r.right, r.bottom + 6), 2)
        txt = 'SOURIS : regarder autour de toi     ENTREE / CLIC : passer' if 3000 < t < 6000 else \
            'ENTREE / CLIC : passer'
        hint = self.mono(txt, (120, 160, 170), self.font_mono_small)
        screen.blit(hint, hint.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 110)))
        if ta + 600 >= self.BOOT_END:
            self.stop_boot_sounds()
            self.boot_start = None

    def notify(self, text, color=(255, 255, 255), big=False):
        now = pg.time.get_ticks()
        self.notifications = [n for n in self.notifications if n[0] != text]
        self.notifications.append([text, color, now, big])
        self.notifications = self.notifications[-4:]
        if big or 'RECUPER' in text:
            self.face_grin_time = now

    def draw_notifications(self):
        now = pg.time.get_ticks()
        self.notifications = [n for n in self.notifications if now - n[2] < 2600]
        y = int(HEIGHT * 0.22)
        for text, color, t0, big in reversed(self.notifications):
            age = now - t0
            alpha = 255 if age < 1900 else int(255 * (1 - (age - 1900) / 700))
            font = self.font if big else self.font_small
            surf = font.render(text, True, color)
            shadow = font.render(text, True, (0, 0, 0))
            surf.set_alpha(alpha); shadow.set_alpha(alpha)
            r = surf.get_rect(center=(HALF_WIDTH, y))
            self.screen.blit(shadow, r.move(2, 2))
            self.screen.blit(surf, r)
            y += r.height + 6

    def draw_title_card(self):
        if self.boot_start is not None:
            return
        age = pg.time.get_ticks() - self.title_time
        if age > 3800:
            return
        alpha = min(255, age * 0.6) if age < 800 else (255 if age < 2800 else int(255 * (1 - (age - 2800) / 1000)))
        surf = self.font_title.render(self.title_text, True, (230, 230, 230))
        surf.set_alpha(int(alpha))
        r = surf.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.3)))
        line_w = int(r.width * min(1.0, age / 700))
        pg.draw.line(self.screen, (180, 30, 30), (HALF_WIDTH - line_w // 2, r.bottom + 8),
                     (HALF_WIDTH + line_w // 2, r.bottom + 8), 3)
        self.screen.blit(surf, r)

    # ================================================================ radar / carte
    def tile_color(self, val):
        if val == DOOR:
            return (210, 150, 30)
        if val == 122:
            return (60, 140, 170)                              # (sur la carte, la paroi secrète est un mur)
        if val in (LEVER_OFF, LEVER_ON, 120, 121):
            return (255, 230, 60) if val in (LEVER_OFF, 120) else (90, 200, 90)
        if val == GATE:
            return (230, 110, 30)
        if val == FINAL_SWITCH:
            return (255, 40, 40)
        if val in LINK_TILES:
            return (40, 255, 120)
        return (60, 140, 170)

    def draw_radar(self):
        size, cell = 132, 7
        radius = size // (2 * cell)
        if not self.hud_on('radar'):
            return
        surf = pg.Surface((size, size), pg.SRCALPHA)
        surf.fill((4, 18, 26, 150))
        gmap = self.game.map
        p = self.game.player
        px, py = p.x, p.y
        ix, iy = int(px), int(py)
        explored = gmap.explored
        wm = gmap.world_map
        half = size / 2
        for x in range(ix - radius - 1, ix + radius + 2):
            for y in range(iy - radius - 1, iy + radius + 2):
                if (x, y) not in explored:
                    continue
                v = wm.get((x, y))
                sx = half + (x - px) * cell
                sy = half + (y - py) * cell
                if v:
                    surf.fill(self.tile_color(v), (sx, sy, cell, cell))
                elif (x, y) in gmap.fire_cells:
                    surf.fill((255, 90, 20), (sx, sy, cell, cell))
        a = p.angle
        tip = (half + math.cos(a) * 8, half + math.sin(a) * 8)
        l = (half + math.cos(a + 2.5) * 6, half + math.sin(a + 2.5) * 6)
        r = (half + math.cos(a - 2.5) * 6, half + math.sin(a - 2.5) * 6)
        pg.draw.polygon(surf, (235, 250, 255), [tip, l, r])
        sweep = pg.time.get_ticks() * 0.004
        pg.draw.line(surf, (80, 220, 255, 120), (half, half), (half + math.cos(sweep) * half, half + math.sin(sweep) * half), 2)
        net = getattr(self.game, 'net', None)                # coéquipier : sur le radar, ou flèche au bord
        if net is not None and net.connected and net.same_level() and getattr(self.game, 'arena', None) is None:
            mx, my = net.remote['x'] - px, net.remote['y'] - py
            if abs(mx) < radius and abs(my) < radius:
                net.mate_marker(surf, half + mx * cell, half + my * cell, 0.8, label=False)
            else:
                from playerskin import color_rgb
                ang = math.atan2(my, mx)
                ex, ey = half + math.cos(ang) * (half - 7), half + math.sin(ang) * (half - 7)
                pg.draw.circle(surf, color_rgb(net.remote_color), (int(ex), int(ey)), 4)
        for npc in self.game.object_handler.npc_list:      # corps à fouiller (munitions)
            if not npc.alive and npc.loot and abs(npc.x - px) < radius and abs(npc.y - py) < radius:
                pg.draw.circle(surf, (255, 210, 60), (int(half + (npc.x - px) * cell), int(half + (npc.y - py) * cell)), 2)
        for npc in self.game.object_handler.npc_list:      # menaces proches détectées par le casque
            if npc.alive and npc.alerted and abs(npc.x - px) < radius and abs(npc.y - py) < radius:
                pg.draw.circle(surf, (255, 60, 60), (int(half + (npc.x - px) * cell), int(half + (npc.y - py) * cell)), 3)
        pg.draw.rect(surf, (80, 220, 255), surf.get_rect(), 2)
        self.screen.blit(surf, (WIDTH - size - 12, 10))
        oh = self.game.object_handler
        total = len(oh.npc_list)
        if getattr(self.game, 'arena', None) is not None:
            return                                      # arène : pas de monstres à compter
        txt = self.mono(f"CIBLES {total - oh.alive_count()}/{total}", (255, 120, 110), self.font_mono_small)
        self.screen.blit(txt, txt.get_rect(topright=(WIDTH - 14, size + 16)))

    def draw_minimap(self):
        gmap = self.game.map
        grid = max(6, min(int((WIDTH - 80) / gmap.cols), int((HEIGHT - 110) / gmap.rows)))
        map_w, map_h = gmap.cols * grid, gmap.rows * grid
        ox = HALF_WIDTH - map_w // 2
        oy = HALF_HEIGHT - map_h // 2 + 10
        layer = pg.Surface(RES, pg.SRCALPHA)
        layer.fill((0, 0, 0, 215))
        explored = gmap.explored
        for (x, y), val in gmap.world_map.items():
            if (x, y) not in explored:
                continue
            pg.draw.rect(layer, self.tile_color(val), (ox + x * grid, oy + y * grid, grid - 1, grid - 1))
            if val in LINK_TILES and (x, y) in gmap.links:
                to = gmap.links[(x, y)]['to']
                t = self.font_tiny.render(LEVELS[to]['name'].split('-')[-1].strip(), True, (60, 255, 120))
                layer.blit(t, (ox + x * grid - t.get_width() // 2, oy + y * grid - 16))
        for (x, y) in gmap.fire_cells:
            if (x, y) in explored or any((x + i, y + j) in explored for i in (-1, 1) for j in (-1, 1)):
                pg.draw.rect(layer, (255, 90, 20), (ox + x * grid, oy + y * grid, grid - 1, grid - 1))
        for sw in gmap.stairwells:                 # cages d'escalier : marches en vert
            for (x, y) in sw['path']:
                if (x, y) in explored:
                    pg.draw.rect(layer, (30, 150, 80), (ox + x * grid, oy + y * grid, grid - 1, grid - 1))
            end = sw['path'][0] if sw['role'] == 'upper' else sw['path'][-1]
            if end in explored:
                t = self.font_tiny.render(LEVELS[sw['to']]['name'].split('-')[-1].strip(), True, (60, 255, 120))
                layer.blit(t, (ox + end[0] * grid - t.get_width() // 2, oy + end[1] * grid - 16))
        for s in self.game.object_handler.sprite_list:
            n = s.__class__.__name__
            if n in ('KeyItem', 'ShotgunItem', 'MedkitItem') and (int(s.x), int(s.y)) in explored:
                col = (255, 255, 0) if n != 'MedkitItem' else (255, 80, 80)
                pg.draw.circle(layer, col, (ox + int(s.x * grid), oy + int(s.y * grid)), 4)
        for npc in self.game.object_handler.npc_list:
            if npc.alive and npc.map_pos in explored:
                pg.draw.circle(layer, (255, 30, 30), (ox + int(npc.x * grid), oy + int(npc.y * grid)), 3)
        net = getattr(self.game, 'net', None)                # coéquipier sur la carte tactique
        if net is not None and net.connected and net.same_level():
            net.mate_marker(layer, ox + net.remote['x'] * grid, oy + net.remote['y'] * grid, 1.0, label=True,
                            font=self.font_tiny)
        p = self.game.player
        px, py = ox + int(p.x * grid), oy + int(p.y * grid)
        pg.draw.circle(layer, (60, 255, 90), (px, py), 5)
        pg.draw.line(layer, (255, 255, 0), (px, py),
                     (px + math.cos(p.angle) * grid * 1.6, py + math.sin(p.angle) * grid * 1.6), 2)
        title = self.font.render('CARTE TACTIQUE', True, (220, 220, 220))
        layer.blit(title, title.get_rect(center=(HALF_WIDTH, 26)))
        legend = self.font_tiny.render('Jaune: levier   Orange: herse / porte   Rouge vif: feu   Vert: passage',
                                       True, (190, 190, 190))
        layer.blit(legend, legend.get_rect(center=(HALF_WIDTH, HEIGHT - 16)))
        self.screen.blit(layer, (0, 0))

    # ================================================================ écrans
    def trigger_lightning_trap(self):
        self.lightning_trigger = True
        self.lightning_time = pg.time.get_ticks()

    def draw_lightning_trap(self):
        if self.lightning_trigger:
            now = pg.time.get_ticks()
            if now - self.lightning_time < 1000:
                self.screen.blit(self.lightning_images[(now // 100) % 2], (0, 0))
                msg = self.font_big.render("ELIMINE D'ABORD TOUS LES ENNEMIS !", True, 'red')
                self.screen.blit(msg, msg.get_rect(center=(HALF_WIDTH, HALF_HEIGHT)))
            else:
                self.lightning_trigger = False

    def win(self):
        self.screen.blit(self.win_image, (0, 0))

    def game_over(self):
        self.screen.blit(self.game_over_image, (0, 0))

    def draw_loading_screen(self, ready):
        """Écran de chargement : la page des COMMANDES (le temps que tout se prépare)."""
        g = self.game
        if ready:
            footer = "APPUIE SUR ENTREE POUR COMMENCER"
        else:
            footer = "CHARGEMENT" + "." * ((pg.time.get_ticks() // 400) % 4)
        g.menu_ui.draw_controls(self.screen, footer=footer, ready=ready)
        if IS_WSL:
            t = g.menu_ui.f_desc.render("WSL detecte : la souris y est limitee. Lance plutot lancer_windows.bat",
                                        True, (255, 90, 90))
            self.screen.blit(t, t.get_rect(center=(HALF_WIDTH, HEIGHT - 50)))

    # ================================================================ dialogue
    def wrap_text(self, text, font, max_width):
        lines = []
        for paragraph in text.split('\n'):
            if not paragraph.strip():
                lines.append("")
                continue
            current = []
            for word in paragraph.split(' '):
                test = ' '.join(current + [word])
                if font.size(test)[0] <= max_width:
                    current.append(word)
                else:
                    lines.append(' '.join(current))
                    current = [word]
            if current:
                lines.append(' '.join(current))
        return lines

    def start_dialogue(self):
        raw_text = (
            "Écoutez-moi... approchez ! Dieu soit loué, vous êtes encore entier. Mais regardez autour de vous... "
            "ce n'est plus une base, c'est un abattoir.\n\n"
            "Une épidémie a ravagé tout le secteur. Mes collègues, toute l'équipe de recherche... ils ont été "
            "contaminés. Ce qu'ils sont devenus... ce ne sont plus des hommes, ce sont des monstruosités affamées. "
            "Il n'y a aucun remède. La seule chose humaine qu'il reste à faire, c'est d'abréger leurs souffrances.\n\n"
            "Pour sortir d'ici, il vous faut la carte d'accès de sécurité. Elle a été emportée tout en bas, "
            "au RÉACTEUR, sous le sous-sol technique. Les systèmes anti-incendie sont devenus fous : des murs de "
            "flammes bloquent les couloirs. Cherchez les LEVIERS, ils coupent les feux et ouvrent les herses.\n\n"
            "Et si vous trouvez l'escalier vers le laboratoire, derrière la herse du grand hall... "
            "il y avait une armurerie là-dessous. Un fusil à pompe ne serait pas de trop.\n\n"
            "Une fois la carte en main, prenez le tunnel vers la salle de contrôle. Mais n'activez PAS "
            "l'interrupteur tant que ces choses respirent encore !\n\n"
            "Moi ? Je reste caché ici. Appelez les secours une fois dehors... Bonne chance, Soldat !"
        )
        self.dialogue_lines = self.wrap_text(raw_text, self.dialogue_font, WIDTH - 160)
        self.dialogue_char_index = 0
        self.dialogue_scroll = 0
        self.dialogue_last_tick = pg.time.get_ticks()
        self.dialogue_finished = False

    def draw_dialogue(self):
        box_rect = pg.Rect(50, HEIGHT - 280, WIDTH - 100, 250)
        surface = pg.Surface(box_rect.size, pg.SRCALPHA)
        surface.fill((5, 5, 8, 225))
        pg.draw.rect(surface, (150, 20, 20), surface.get_rect(), 3, border_radius=6)
        self.screen.blit(surface, box_rect.topleft)
        name = self.font_small.render("DOCTEUR TRAC", True, (120, 255, 140))
        self.screen.blit(name, (box_rect.left + 24, box_rect.top - 26))

        if not self.dialogue_finished:
            now = pg.time.get_ticks()
            while now - self.dialogue_last_tick > self.dialogue_speed:
                self.dialogue_char_index += 1
                self.dialogue_last_tick += self.dialogue_speed
        total_chars = sum(len(line) for line in self.dialogue_lines)
        if self.dialogue_char_index >= total_chars:
            self.dialogue_char_index = total_chars
            self.dialogue_finished = True

        max_lines = 6
        if not self.dialogue_finished:
            counted = 0
            current = 0
            for i, line in enumerate(self.dialogue_lines):
                counted += len(line)
                if self.dialogue_char_index <= counted:
                    current = i
                    break
            if current >= self.dialogue_scroll + max_lines:
                self.dialogue_scroll = current - max_lines + 1

        chars_left = self.dialogue_char_index
        for i in range(self.dialogue_scroll):
            chars_left -= len(self.dialogue_lines[i])
        y = box_rect.top + 20
        for i in range(self.dialogue_scroll, min(len(self.dialogue_lines), self.dialogue_scroll + max_lines)):
            line = self.dialogue_lines[i]
            if chars_left <= 0:
                break
            self.screen.blit(self.dialogue_font.render(line[:max(0, chars_left)], True, 'white'),
                             (box_rect.left + 30, y))
            chars_left -= len(line)
            y += 34

        if self.dialogue_scroll > 0:
            self.screen.blit(self.dialogue_font.render("^", True, 'yellow'), (box_rect.right - 36, box_rect.top + 8))
        if self.dialogue_scroll + max_lines < len(self.dialogue_lines):
            self.screen.blit(self.dialogue_font.render("v", True, 'yellow'), (box_rect.right - 36, box_rect.bottom - 36))
        hint = "[E] FERMER   [MOLETTE] DEFILER" if self.dialogue_finished else "[E] TOUT AFFICHER"
        cont = self.font_tiny.render(hint, True, (170, 170, 170))
        self.screen.blit(cont, cont.get_rect(bottomright=(box_rect.right - 50, box_rect.bottom - 10)))
