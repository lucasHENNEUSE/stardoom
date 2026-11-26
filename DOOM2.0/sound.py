import math
import random
import pygame as pg
import procedural as proc


class _Silent:
    def play(self, *a, **k): return None
    def stop(self): pass
    def set_volume(self, v): pass
    def fadeout(self, ms): pass


class Sound:
    def __init__(self, game):
        self.game = game
        self.path = 'resources/sound/'
        self.ok = bool(pg.mixer.get_init())

        def load(name):
            if not self.ok:
                return _Silent()
            try:
                return pg.mixer.Sound(self.path + name)
            except Exception as e:  # fichier manquant : on continue sans planter
                print(f"!!! ERREUR AUDIO : {name} ({e})")
                return _Silent()

        # sons de base et armes
        self.shotgun = load('shotgun.wav')
        self.npc_pain = load('npc_pain.wav')
        self.npc_death = load('npc_death.wav')
        self.npc_shot = load('tir_pistolet.mp3')
        self.player_pain = load('player_pain.wav')
        self.feu = load('feu.mp3')
        self.tir_pistolet = load('tir_pistolet.mp3')
        self.door = load('door.mp3')
        # sons des monstres
        self.zombie = load('zombie.mp3')
        self.caco = load('caco.mp3')
        self.cyber = load('cyber.mp3')
        self.mv = load('mv.mp3')

        # sons générés (leviers, vapeur, ambiance...)
        def gen(fn):
            if not self.ok:
                return _Silent()
            try:
                return fn() or _Silent()
            except Exception as e:
                print(f"Son procédural indisponible : {e}")
                return _Silent()
        self.clunk = gen(proc.sound_clunk)
        self.hiss = gen(proc.sound_hiss)
        self.drone = gen(proc.sound_drone)
        self.crackle = gen(proc.sound_crackle)
        self.heartbeat = gen(proc.sound_heartbeat)
        self.boom = gen(proc.sound_boom)
        self.splash = gen(proc.sound_splash)
        try:
            self.steps = []                      # bruits de pas retirés (demande du joueur)
            self.steps = [s for s in self.steps if s]
        except Exception as e:
            print(f"Bruits de pas indisponibles : {e}")
            self.steps = []
        self.splat = gen(proc.sound_splat)
        self.pickup = self.clunk
        self.plasma_shots = [s for s in (gen(lambda k=k: proc.sound_plasma_v2(k)) for k in range(3))
                             if not isinstance(s, _Silent)]
        self.plasma = self.plasma_shots[0] if self.plasma_shots else _Silent()
        self.plasma_hum = gen(proc.sound_plasma_hum)
        self.overheat = gen(proc.sound_overheat)
        self.laser = gen(proc.sound_phaser_tail)        # (ancien nom, gardé pour compatibilité)
        self.phaser = gen(proc.sound_phaser_loop)
        self.phaser_tail = self.laser
        self.engine = gen(proc.sound_space_ambience)
        self.warp = gen(proc.sound_warp)
        self.space_boom = gen(proc.sound_space_explosion)
        self.leak = gen(proc.sound_leak_loop)
        self.zap = gen(proc.sound_zap)
        import sfx                                      # nouvelles armes + arène (sons synthétisés)
        sfx.install(self, gen)
        self.jeep = gen(proc.sound_jeep_loop)
        self.portal = gen(proc.sound_portal_whoosh)
        self.portal_hum = gen(proc.sound_portal_hum)
        self.boss_roar = gen(proc.sound_boss_roar)
        self.extinguisher = gen(proc.sound_extinguisher_loop)
        self.ext_start = gen(proc.sound_extinguisher_start)
        self.fire_out = gen(proc.sound_fire_out)
        self.holo_open = gen(proc.sound_holo_open)
        self.holo_close = gen(proc.sound_holo_close)
        self.holo_hum = gen(proc.sound_holo_hum)
        self.crank = gen(proc.sound_rusty_crank)
        self.water_gush = gen(proc.sound_water_gush)
        self.secret = gen(proc.sound_secret)
        self.gust = gen(proc.sound_gust)
        self.gate_open = gen(proc.sound_gate_open)
        self.elevator_loop = gen(proc.sound_elevator_loop)
        self.weld = gen(proc.sound_weld_loop)
        self.throw = gen(proc.sound_throw)
        self.clinks = [s for s in (gen(lambda k=k: proc.sound_clink(k)) for k in range(3)) if not isinstance(s, _Silent)]
        self.slash = gen(proc.sound_slash)
        # mise en service du casque
        self.helmet_breath = gen(proc.sound_helmet_breath)
        self.mag_click = gen(proc.sound_mag_click)
        self.pressurize = gen(proc.sound_pressurize)
        self.powerup = gen(proc.sound_powerup)
        self.ui_blips = [s for s in (gen(lambda k=k: proc.sound_ui_blip(k)) for k in range(4)) if not isinstance(s, _Silent)]
        self.hud_tick = gen(proc.sound_hud_tick)
        self.online_chime = gen(proc.sound_online_chime)
        self.stab = gen(proc.sound_stab)
        self.alarm = gen(proc.sound_alarm_loop)
        self.wind = gen(proc.sound_wind_loop)
        self.vacuum = gen(proc.sound_vacuum_loop)
        self.beep = gen(proc.sound_beep)
        self.leak_channel = None

        # bruits lointains (cris, hurlements, monstres qui dévorent), joués de temps en temps
        # (générés en arrière-plan : le lancement du jeu n'attend pas)
        self.distant = []

        def build_distant():
            for kind, fn, seeds in (('hurlement', proc.sound_howl, range(3)), ('festin', proc.sound_eating, range(2)),
                                    ('coque', proc.sound_hull_groan, range(3)), ('goutte', proc.sound_drip, range(3)),
                                    ('murmure', proc.sound_whisper, range(3))):
                for sd in seeds:
                    snd = gen(lambda fn=fn, sd=sd: fn(sd))
                    if not isinstance(snd, _Silent):
                        self.distant.append((kind, snd))
        if self.ok:
            import threading
            threading.Thread(target=build_distant, daemon=True).start()
        self.next_distant = pg.time.get_ticks() + random.randint(8000, 15000)
        self.last_distant_kind = None

        self.ambient_channel = None
        self.music_base = 0.15
        self.fire_channel = None
        self.heart_timer = 0
        self.apply_volumes()

    # ------------------------------------------------------------ volumes (menu PARAMETRES)
    BASE = {'shotgun': 0.2, 'npc_pain': 0.2, 'npc_death': 0.2, 'npc_shot': 0.2, 'player_pain': 0.2,
            'feu': 0.2, 'tir_pistolet': 0.2, 'door': 0.2, 'zombie': 0.7, 'caco': 0.5, 'cyber': 0.35,
            'mv': 0.7, 'clunk': 0.5, 'hiss': 0.35, 'heartbeat': 0.55, 'boom': 0.6, 'splash': 0.35, 'splat': 0.5,
            'plasma': 0.42, 'plasma_hum': 0.6, 'overheat': 0.5, 'laser': 0.3, 'engine': 0.18, 'phaser': 0.32, 'warp': 0.7, 'space_boom': 0.6,
            'helmet_breath': 0.55, 'mag_click': 0.6, 'pressurize': 0.5, 'powerup': 0.5, 'hud_tick': 0.5,
            'online_chime': 0.6,
            'leak': 1.0, 'zap': 0.5, 'jeep': 0.6, 'portal': 0.6, 'portal_hum': 1.0, 'boss_roar': 0.9, 'extinguisher': 0.55, 'ext_start': 0.6, 'fire_out': 0.6,
            'holo_open': 0.6, 'holo_close': 0.6, 'holo_hum': 0.35, 'crank': 0.6, 'water_gush': 0.6, 'secret': 0.7, 'gust': 0.8, 'gate_open': 0.7, 'elevator_loop': 0.6, 'weld': 0.55, 'throw': 0.5, 'slash': 0.5, 'stab': 0.6, 'alarm': 1.0, 'wind': 1.0, 'vacuum': 1.0, 'beep': 0.5}

    def opt(self, key, default=1.0):
        o = getattr(self.game, 'options', None)
        return o[key] if o is not None else default

    def sfx_level(self):
        return self.opt('master_volume') * self.opt('sfx_volume', 0.8)

    def ambience_level(self):
        return self.opt('master_volume') * self.opt('ambience_volume', 0.8)

    def music_level(self):
        return self.opt('master_volume') * self.opt('music_volume', 0.7)

    def apply_volumes(self):
        k = self.sfx_level()
        for name, base in self.BASE.items():
            getattr(self, name).set_volume(base * k)
        for snd in getattr(self, 'plasma_shots', []):
            snd.set_volume(self.BASE['plasma'] * k)
        for snd in getattr(self, 'clinks', []):
            snd.set_volume(0.45 * k)
        for snd in getattr(self, 'ui_blips', []):
            snd.set_volume(0.4 * k)
        for s in self.steps:
            s.set_volume(0.32 * k)
        self.drone.set_volume(1.0)      # volume réel réglé sur le canal
        self.crackle.set_volume(1.0)
        if self.ambient_channel:
            self.ambient_channel.set_volume(0.22 * self.ambience_level())
        if self.ok and pg.mixer.get_init():
            pg.mixer.music.set_volume(self.music_base * self.music_level())

    # musique de chaque niveau (resources/music, composées par tools/musique.py) ;
    # le premier niveau garde sa musique d'origine (theme.mp3)
    LEVEL_MUSIC = {2: 'controle', 3: 'soussol', 4: 'reacteur', 5: 'labo', 6: 'infirmerie', 7: 'observatoire',
                   10: 'surface', 'ship': 'evasion', 20: 'thalassa', 21: 'profondeurs', 22: 'nid',
                   30: 'kepler', 31: 'hades', 32: 'vaisseau', 60: 'desert', 70: 'neant', 80: 'asile',
                   81: 'asile', 90: 'ruche', 100: 'devoreur', 300: 'arene_metal'}

    def music_for(self, level):
        import os
        name = self.LEVEL_MUSIC.get(level)
        if name:
            for ext in ('.ogg', '.wav'):
                path = 'resources/music/' + name + ext
                if os.path.exists(path):
                    return path
        return self.path + 'theme.mp3'

    def play_level_music(self, level):
        """Joue la musique du niveau (rien ne change si elle passe déjà)."""
        path = self.music_for(level)
        if path == getattr(self, 'current_music', None) and pg.mixer.get_init() and pg.mixer.music.get_busy():
            return
        self.set_music(path, 0.12, fade_ms=2000)

    def set_music(self, path, base, fade_ms=0):
        """Charge et joue une musique en boucle, au volume choisi dans les paramètres."""
        self.music_base = base
        self.current_music = path
        try:
            pg.mixer.music.load(path)
            pg.mixer.music.set_volume(base * self.music_level())
            pg.mixer.music.play(-1, fade_ms=fade_ms)
            return True
        except Exception:
            print(f"Musique introuvable : {path}")
            return False

    # ------------------------------------------------------------ ambiance
    def start_ambience(self):
        if not self.ok:
            return
        # (le ronronnement grave de fond a été retiré : il couvrait les musiques)
        if self.fire_channel is None or not self.fire_channel.get_busy():
            self.fire_channel = self.crackle.play(-1)
        if self.ambient_channel:
            self.ambient_channel.set_volume(0.22 * self.ambience_level())
        if self.fire_channel:
            self.fire_channel.set_volume(0.0)

    def stop_ambience(self):
        if self.leak_channel:
            self.leak_channel.stop()
            self.leak_channel = None
        for ch in (self.ambient_channel, self.fire_channel):
            if ch:
                ch.stop()
        self.ambient_channel = self.fire_channel = None

    def update(self):
        """Volume du crépitement selon la distance au feu le plus proche + battements de coeur."""
        if not self.ok:
            return
        game = self.game
        p = game.player
        if self.fire_channel:
            best = 99.0
            for (fx, fy) in game.map.fire_cells:
                d = math.hypot(p.x - fx - 0.5, p.y - fy - 0.5)
                if d < best:
                    best = d
            self.fire_channel.set_volume(max(0.0, min(0.6, (7 - best) / 7 * 0.6)) * self.ambience_level())
        self.update_distant()
        self.update_leaks(p)
        if 0 < p.health <= 25 and self.opt('heartbeat', True):
            now = pg.time.get_ticks()
            if now - self.heart_timer > 1100:
                self.heart_timer = now
                self.heartbeat.play()

    def update_leaks(self, p):
        """Fuites d'eau (base sous-marine) : on les entend de plus en plus fort en s'approchant."""
        leaks = self.game.map.cfg.get('leaks')
        if not leaks or isinstance(self.leak, _Silent):
            if self.leak_channel:
                self.leak_channel.stop()
                self.leak_channel = None
            return
        if self.leak_channel is None or not self.leak_channel.get_busy():
            self.leak_channel = self.leak.play(-1)
        if self.leak_channel:
            d = min(math.hypot(p.x - x, p.y - y) for (x, y) in leaks)
            self.leak_channel.set_volume(max(0.0, (6 - d) / 6) * 0.5 * self.ambience_level())

    def update_distant(self):
        """De temps en temps, un cri humain, un hurlement ou un festin de monstre résonne au loin."""
        now = pg.time.get_ticks()
        if not self.distant or now < self.next_distant:
            return
        cfg = self.game.map.cfg
        lo, hi = cfg.get('distant_every', (18000, 40000))
        self.next_distant = now + random.randint(lo, hi)
        allowed = cfg.get('distant_kinds', ('hurlement', 'festin'))
        choices = [(k, s) for k, s in self.distant if k in allowed and k != self.last_distant_kind] or \
                  [(k, s) for k, s in self.distant if k in allowed]
        if not choices:
            return
        kind, snd = random.choice(choices)
        self.last_distant_kind = kind
        ch = pg.mixer.find_channel()
        if ch is None:
            return
        ch.play(snd)
        vol = self.ambience_level() * ({'appel': random.uniform(0.45, 0.75), 'goutte': random.uniform(0.25, 0.4)}
                                       .get(kind, random.uniform(0.28, 0.45)))
        pan = random.uniform(-1, 1)                    # vient de la gauche ou de la droite
        ch.set_volume(vol * min(1.0, 1 - pan), vol * min(1.0, 1 + pan))

    # ------------------------------------------------------------ musiques
    def play_menu_music(self):
        self.set_music(self.path + 'menu.mp3', 0.15)

    def play_theme(self):
        """Musique de jeu : celle du niveau en cours."""
        self.play_level_music(getattr(self.game, 'current_level', 1))
