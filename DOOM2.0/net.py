"""Coopératif en réseau (2 joueurs, 2 ordinateurs) pour STARDOOM.

Un joueur HÉBERGE la partie, l'autre la REJOINT avec l'adresse IP de l'hôte (réseau local, ou Internet
via un VPN de jeu type Radmin VPN / ZeroTier / Tailscale, ou un port 50777 TCP ouvert sur la box).

Messages : lignes JSON sur une connexion TCP (sans délai de Nagle).
- hello / welcome : nom, couleur, version
- start          : l'hôte lance un chapitre (le client le suit)
- state (20/s)   : position, regard, santé, arme, tirs du joueur
- npcs  (10/s)   : l'hôte fait autorité sur les monstres du niveau où il est (position, vie, animation)
- spawn          : un monstre apparaît en cours de partie (vagues, nids, oeufs, renforts du boss)
- hit            : le client a touché un monstre -> l'hôte applique les dégâts
- dmg            : un monstre de l'hôte a touché le client
- fb             : une boule de feu tirée par un monstre (affichage chez le client)
- prog (2/s)     : avancement du niveau (leviers, herses, missions, portes, objets) mis en commun
- ready          : j'ai fini de lire le récit -> les deux joueurs lancent le niveau en même temps
- astart, around, ast, ahit... : mode ARENE (match à mort), voir arena.py
"""
import json
import math
import queue
import random
import socket
import threading

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, SCREEN_DIST, SCALE

PORT = 50777
VERSION = 2


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))                  # aucune donnée n'est envoyée (UDP) : juste la route
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    ips = {ip for ip in ips if not ip.startswith('127.')}
    return sorted(ips) or ['127.0.0.1']


class Link:
    """Connexion TCP : un fil de lecture qui découpe les lignes JSON, envoi protégé par un verrou."""

    def __init__(self, sock):
        self.sock = sock
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.inbox = queue.Queue()
        self.alive = True
        self.lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        buf = b''
        try:
            while self.alive:
                data = self.sock.recv(65536)
                if not data:
                    break
                buf += data
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    if line:
                        try:
                            self.inbox.put(json.loads(line))
                        except ValueError:
                            pass
        except OSError:
            pass
        self.alive = False

    def send(self, msg):
        if not self.alive:
            return
        data = (json.dumps(msg, separators=(',', ':')) + '\n').encode()
        try:
            with self.lock:
                self.sock.sendall(data)
        except OSError:
            self.alive = False

    def close(self):
        self.alive = False
        try:
            self.sock.close()
        except OSError:
            pass


class RemoteProxy:
    """L'autre joueur vu par les monstres de l'hôte (ils peuvent le viser, le poursuivre, le blesser)."""

    def __init__(self, session):
        self.s = session
        self.x = self.y = 0.0
        self.angle = 0.0
        self.vx = self.vy = 0.0
        self.moving = False
        self.sprinting = False
        self.health = 100

    @property
    def pos(self):
        return self.x, self.y

    @property
    def map_pos(self):
        return int(self.x), int(self.y)

    def get_damage(self, damage, source=None):
        self.s.link.send({'t': 'dmg', 'd': round(float(damage), 1), 'src': list(source) if source else None})


class Session:
    def __init__(self, game):
        self.game = game
        self.role = None            # 'host' / 'client'
        self.link = None
        self.server = None
        self.status = ''
        self.remote = None          # dernier état reçu de l'autre joueur
        self.remote_name = ''
        self.remote_color = 'VERT'
        self.proxy = RemoteProxy(self)
        self.sprite = None
        self.t_state = self.t_npcs = self.t_prog = 0
        self.fire_count = 0
        self.last_prog_sig = None
        self.pf = None              # champ de flux vers l'autre joueur (monstres de l'hôte)
        self.npc_net = {}           # client : état réseau de chaque monstre (index -> liste)
        self.npc_level = None
        self.remote_fire_seen = 0
        self.flash_until = 0
        self.local_kill_t = {}
        self.applying = False       # en train d'appliquer une fin de niveau reçue (pas de renvoi)
        self.finished = {}          # (fonction, arguments) -> instant (évite les doublons)
        self.gate_msg_t = 0
        self.t_ship = 0
        self.ship_remote = None     # hôte : viseur et tir du coéquipier ; client : état du vaisseau
        self.ready_remote = set()   # étapes (récits) que le coéquipier a fini de lire
        self.waiting = None         # (clé, suite) : on attend le coéquipier avant de lancer le niveau
        self.wait_font = None

    # ------------------------------------------------------------ règles du coopératif
    NEAR = 5.0

    def partner_near(self):
        if not self.same_level() or self.remote.get('dead'):
            return False
        p = self.game.player
        return math.hypot(self.remote['x'] - p.x, self.remote['y'] - p.y) <= self.NEAR

    def gate(self):
        """Un niveau ne se termine que si le coéquipier est avec toi (à moins de 5 cases)."""
        if not self.connected or self.applying:
            return True
        if self.partner_near():
            return True
        now = pg.time.get_ticks()
        if now - self.gate_msg_t > 2500:
            self.gate_msg_t = now
            self.game.object_renderer.notify(f"ATTENDS {self.remote_name or 'TON COEQUIPIER'} : VOUS DEVEZ FINIR ENSEMBLE",
                                             (255, 200, 90), big=True)
            self.game.sound.clunk.play()
        return False

    def finish(self, name, args):
        """Appelé au début d'une fin de niveau / de chapitre : le coéquipier la fait en même temps.
        Renvoie False si c'est un doublon (déjà fait il y a peu) : il faut alors ne rien faire."""
        key = (name, tuple(args))
        now = pg.time.get_ticks()
        if self.applying:
            return True
        self.finished[key] = now
        if self.connected:
            self.link.send({'t': 'finish', 'f': name, 'a': list(args)})
        return True

    def apply_finish(self, name, args):
        g = self.game
        key = (name, tuple(args))
        now = pg.time.get_ticks()
        if now - self.finished.get(key, -10 ** 9) < 25000:
            return                                  # déjà fait de notre côté
        if name == 'complete_level' and args and args[0] in g.missions.done_levels:
            return
        self.finished[key] = now
        if name not in ('complete_level', 'complete_chapter', 'board_ship'):
            return
        if g.ship is not None and name == 'complete_chapter':
            g.ship.stop()
            g.ship = None
        if g.driving:
            g.leave_vehicle()
        if getattr(g, 'passenger', None):
            g.leave_passenger()
        self.applying = True
        try:
            if name == 'complete_level':
                g.missions.done_levels.add(args[0])
            getattr(g, name)(*args)
        finally:
            self.applying = False

    # ------------------------------------------------------------ connexion
    @property
    def connected(self):
        return self.link is not None and self.link.alive

    @property
    def active(self):
        return self.role is not None

    def host(self):
        self.close()
        self.role = 'host'
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(('0.0.0.0', PORT))
            srv.listen(1)
            self.server = srv
        except OSError as e:
            self.status = f"Impossible d'ouvrir le port {PORT} : {e}"
            self.role = None
            return False
        self.status = "En attente de ton coequipier..."
        threading.Thread(target=self._accept, daemon=True).start()
        return True

    def _accept(self):
        try:
            sock, addr = self.server.accept()
        except OSError:
            return
        self.link = Link(sock)
        self.status = f"Coequipier connecte ({addr[0]})"
        self.send_hello()

    def join(self, ip):
        self.close()
        self.role = 'client'
        self.status = f"Connexion a {ip}..."

        def run():
            try:
                sock = socket.create_connection((ip.strip(), PORT), timeout=6)
                sock.settimeout(None)
            except OSError as e:
                self.status = f"Echec de la connexion : {e}"
                self.role = None
                return
            self.link = Link(sock)
            self.status = "Connecte ! En attente du lancement par l'hote..."
            self.send_hello()
        threading.Thread(target=run, daemon=True).start()

    def send_hello(self):
        o = self.game.options
        self.link.send({'t': 'hello', 'v': VERSION, 'name': o['mp_name'], 'color': o['mp_color']})

    def close(self):
        if self.link:
            self.link.close()
        if self.server:
            try:
                self.server.close()
            except OSError:
                pass
        self.link = self.server = None
        self.role = None
        self.remote = None
        self.ready_remote = set()
        self.release_wait()
        self.sprite = None
        self.status = ''

    # ------------------------------------------------------------ lancement
    def on_start_chapter(self, chapter, level, difficulty):
        """Appelé par le jeu quand l'hôte lance un chapitre : le client suit."""
        self.waiting = None
        self.ready_remote.clear()
        if self.role == 'host' and self.connected:
            self.link.send({'t': 'start', 'ch': chapter, 'lvl': level, 'diff': difficulty})

    # ------------------------------------------------------------ attente entre deux niveaux
    def sync_then(self, key, then):
        """Fin d'un récit : la suite (lancement du niveau) n'a lieu que quand les DEUX joueurs ont fini
        de lire. Celui qui a fini le premier reste bloqué sur un écran d'attente."""
        if not self.connected:
            then()
            return
        self.link.send({'t': 'ready', 'k': key})
        if key in self.ready_remote:
            self.ready_remote.discard(key)
            then()
        else:
            self.waiting = (key, then)
            self.wait_t = pg.time.get_ticks()

    def partner_ready(self, key):
        return key in self.ready_remote

    def release_wait(self):
        """Lève l'attente et lance la suite (coéquipier prêt, ou connexion perdue)."""
        w, self.waiting = self.waiting, None
        if w is not None:
            w[1]()

    def draw_wait(self, screen):
        if self.wait_font is None:
            self.wait_font = (pg.font.SysFont('Arial', 34, bold=True), pg.font.SysFont('Arial', 19, bold=True))
        big, small = self.wait_font
        now = pg.time.get_ticks()
        screen.fill((6, 4, 8))
        for i in range(12):                                   # petit anneau qui tourne
            a = now * 0.004 + i * math.tau / 12
            k = (i / 12)
            c = int(60 + 180 * k)
            pg.draw.circle(screen, (c, c // 4, c // 6),
                           (int(HALF_WIDTH + math.cos(a) * 34), int(HALF_HEIGHT - 70 + math.sin(a) * 34)), 4)
        dots = '.' * (1 + (now // 400) % 3)
        name = (self.remote_name or 'TON COEQUIPIER').upper()
        t = big.render(f"EN ATTENTE DE {name}{dots}", True, (230, 200, 120))
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 10)))
        t = small.render("Ton coequipier lit encore le recit. Le niveau commencera pour vous deux en meme temps.",
                         True, (160, 150, 150))
        screen.blit(t, t.get_rect(center=(HALF_WIDTH, HALF_HEIGHT + 56)))

    # ------------------------------------------------------------ boucle
    def poll(self):
        """À chaque image : messages reçus, puis envois périodiques."""
        if not self.active:
            return
        g = self.game
        if self.link is not None and not self.link.alive and self.status and 'perdue' not in self.status:
            self.status = "Connexion perdue avec ton coequipier"
            if hasattr(g, 'object_renderer'):
                g.object_renderer.notify("CONNEXION PERDUE AVEC TON COEQUIPIER", (255, 90, 70), big=True)
        if self.link is None:
            return
        while True:
            try:
                m = self.link.inbox.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle(m)
            except Exception as e:                  # un message bizarre ne doit pas planter le jeu
                print("[reseau] message ignore :", m.get('t'), e)
        if self.waiting is not None and not self.connected:
            self.release_wait()                     # coéquipier parti : on n'attend plus
        if not self.connected or not self.in_game():
            return
        now = pg.time.get_ticks()
        if now - self.t_state > 50:
            self.t_state = now
            self.send_state()
        if self.role == 'host' and now - self.t_npcs > 100:
            self.t_npcs = now
            self.send_npcs()
        if now - self.t_prog > 500:
            self.t_prog = now
            self.send_progress()

    def in_game(self):
        g = self.game
        return hasattr(g, 'player') and not (g.menu_active or g.difficulty_menu_active or g.chapter_menu_active
                                             or g.loading_active or getattr(g, 'mp_lobby', False))

    def same_level(self):
        return self.remote is not None and self.remote.get('lvl') == self.game.current_level and self.in_game()

    def client_synced(self):
        """Client dans le même niveau que l'hôte : les monstres sont pilotés par l'hôte."""
        return self.role == 'client' and self.connected and self.same_level()

    def host_synced(self):
        return self.role == 'host' and self.connected and self.same_level()

    # ------------------------------------------------------------ envois
    def send_state(self):
        g = self.game
        p = g.player
        self.link.send({'t': 'state', 'lvl': g.current_level, 'x': round(p.x, 3), 'y': round(p.y, 3),
                        'z': round(p.z, 3), 'a': round(p.angle, 3), 'vx': round(p.vx, 5), 'vy': round(p.vy, 5),
                        'hp': int(p.health), 'w': g.weapon.current_weapon, 'f': self.fire_count,
                        'mv': bool(p.moving), 'sp': bool(getattr(p, 'sprinting', False)),
                        'dead': bool(g.dead), 'name': g.options['mp_name'], 'color': g.options['mp_color'],
                        'drv': bool(g.driving), 'pas': bool(getattr(g, 'passenger', None)),
                        'jp': [round(g.driving.x, 3), round(g.driving.y, 3), round(g.driving.heading, 3),
                               round(g.driving.speed, 5), round(g.driving.steer, 2), round(g.driving.wheel_a, 2)]
                        if g.driving else None})

    ANIM = {'idle': 0, 'walk': 1, 'attack': 2, 'pain': 3}

    def send_npcs(self):
        g = self.game
        out = []
        for n in g.object_handler.npc_list:
            st = 5 if getattr(n, 'gibbed', False) else (4 if not n.alive else getattr(n, 'net_anim', 0))
            out.append([round(n.x, 2), round(n.y, 2), st, round(max(0, n.health), 1), getattr(n, 'shots', 0)])
        self.link.send({'t': 'npcs', 'lvl': g.current_level, 'n': out})

    def send_progress(self):
        g = self.game
        prog = sorted(x for x in g.map.progress if not x.startswith('t:'))       # trésors : chacun les siens
        doors = sorted([list(pos) for pos, d in g.map.doors.items() if d['state'] in ('open', 'opening')])
        sig = (g.current_level, len(prog), len(doors), hash(tuple(prog)), hash(str(doors)))
        if sig == self.last_prog_sig and random.random() > 0.1:
            return
        self.last_prog_sig = sig
        self.link.send({'t': 'prog', 'lvl': g.current_level, 'p': prog, 'doors': doors})

    def send_hit(self, npc, damage, explosive):
        g = self.game
        try:
            i = g.object_handler.npc_list.index(npc)
        except ValueError:
            return
        self.link.send({'t': 'hit', 'lvl': g.current_level, 'i': i, 'd': round(float(damage), 1), 'x': bool(explosive)})

    def send_spawn(self, npc):
        from npc import NPC_TYPES
        kind = next((k for k, c in NPC_TYPES.items() if type(npc) is c), None)
        if kind is None:
            return
        g = self.game
        self.link.send({'t': 'spawn', 'lvl': g.current_level, 'i': len(g.object_handler.npc_list) - 1, 'k': kind,
                        'x': round(npc.x, 2), 'y': round(npc.y, 2)})

    def send_fireball(self, fb):
        self.link.send({'t': 'fb', 'lvl': self.game.current_level, 'x': round(fb.x, 2), 'y': round(fb.y, 2),
                        'a': round(fb.angle, 3)})

    # ------------------------------------------------------------ réception
    def handle(self, m):
        g = self.game
        t = m.get('t')
        if t == 'hello':
            self.remote_name = str(m.get('name', 'COEQUIPIER'))[:14]
            self.remote_color = m.get('color', 'VERT')
            if m.get('v') != VERSION:
                self.status = "Versions du jeu differentes : mettez-vous a jour tous les deux"
            elif self.role == 'host':
                self.status = f"{self.remote_name} a rejoint la partie ! Lance un chapitre."
        elif t == 'ready':
            k = m.get('k')
            if self.waiting is not None and self.waiting[0] == k:
                self.release_wait()
            else:
                self.ready_remote.add(k)
        elif t == 'astart' and self.role == 'client':           # l'hôte lance l'ARENE
            from arena import start_client
            start_client(g, m['cfg'], m['r'])
        elif t in self.ARENA_MSGS:
            if getattr(g, 'arena', None) is not None:
                g.arena.on_msg(m)
        elif t == 'start' and self.role == 'client':
            self.client_start(m['ch'], m.get('lvl'), m.get('diff', 'MEDIUM'))
        elif t == 'state':
            prev = self.remote
            self.remote = m
            self.remote_name = m.get('name', self.remote_name)
            self.remote_color = m.get('color', self.remote_color)
            px = self.proxy
            px.x, px.y, px.angle = m['x'], m['y'], m['a']
            px.vx, px.vy = m.get('vx', 0), m.get('vy', 0)
            px.moving, px.sprinting, px.health = m.get('mv'), m.get('sp'), m.get('hp', 100)
            if prev is None and self.in_game():
                g.object_renderer.notify(f"{self.remote_name} EST LA", (120, 255, 160))
            jeep = getattr(g.object_handler, 'jeep', None) if self.in_game() else None
            if jeep is not None:                              # la jeep conduite par le coéquipier
                jeep.remote_driven = bool(m.get('drv')) and m.get('lvl') == g.current_level
                jeep.net_pose = m.get('jp') if jeep.remote_driven else None
            if m.get('f', 0) > self.remote_fire_seen:        # l'autre joueur tire
                self.remote_fire_seen = m['f']
                self.on_remote_fire(m)
        elif t == 'npcs' and self.role == 'client':
            if self.in_game() and m['lvl'] == g.current_level:
                self.apply_npcs(m['n'])
        elif t == 'spawn' and self.role == 'client':
            if self.in_game() and m['lvl'] == g.current_level:
                self.apply_spawn(m)
        elif t == 'hit' and self.role == 'host':
            if self.in_game() and m['lvl'] == g.current_level:
                lst = g.object_handler.npc_list
                if 0 <= m['i'] < len(lst) and lst[m['i']].alive:
                    n = lst[m['i']]
                    n._net_from_remote = True
                    n.take_damage(m['d'], explosive=m.get('x', False))
                    n._net_from_remote = False
        elif t == 'dmg':
            if self.in_game() and not g.dead:
                src = tuple(m['src']) if m.get('src') else None
                g.player.get_damage(m['d'], source=src)
        elif t == 'fb' and self.role == 'client':
            if self.in_game() and m['lvl'] == g.current_level:
                from npc import Fireball
                fb = Fireball(g, (m['x'], m['y']), damage=0)
                fb.angle = m['a']
                fb.visual_only = True
                g.object_handler.add_sprite(fb)
        elif t == 'prog':
            self.apply_progress(m)
        elif t == 'finish':
            self.apply_finish(m['f'], m.get('a', []))
        elif t == 'shipc' and self.role == 'host':
            self.ship_remote = m
        elif t == 'ships' and self.role == 'client':
            self.ship_remote = m

    def client_start(self, chapter, level, difficulty):
        g = self.game
        g.mp_lobby = False
        g.menu_active = g.difficulty_menu_active = g.chapter_menu_active = False
        g.treasures_active = g.controls_active = False
        if g.video is not None:
            g.video.release()
            g.video = None
        if g.chapter == chapter and level is None and g.in_gameplay() and g.current_level in __import__('map').CHAPTER_LEVELS.get(chapter, []):
            return
        g.story = None
        self.waiting = None
        self.ready_remote.clear()
        g.new_game(difficulty, chapter=chapter)
        g.sound.stop_ambience()
        pg.mixer.music.stop()
        if level is not None:                       # accès direct à un niveau : pas de récit
            g.start_chapter(chapter, level=level)
        elif chapter == 1:                          # comme l'hôte : consignes, intro, puis casque
            g.loading_active = True
            g.loading_start_time = pg.time.get_ticks()
            g.menu_ui.controls_t = 0
        else:                                       # comme l'hôte : récit d'ouverture du chapitre
            from campaign import CHAPTER_INTRO
            g.start_story(CHAPTER_INTRO[chapter], lambda ch=chapter: g.start_chapter(ch))

    def on_remote_fire(self, m):
        g = self.game
        if getattr(g, 'arena', None) is not None:
            return                                  # arène : les tirs arrivent par 'ashot' (traçante + son)
        if not self.same_level():
            return
        self.flash_until = pg.time.get_ticks() + 90
        d = math.hypot(m['x'] - g.player.x, m['y'] - g.player.y)
        snd = {'shotgun': g.sound.shotgun, 'plasma': g.sound.plasma}.get(m.get('w'), g.sound.tir_pistolet)
        ch = snd.play()
        if ch:
            ch.set_volume(max(0.08, 1 - d / 18) * g.sound.sfx_level())

    def apply_npcs(self, data):
        oh = self.game.object_handler
        lst = oh.npc_list
        for i, st in enumerate(data):
            if i >= len(lst):
                break
            self.npc_net[id(lst[i])] = st
        self.npc_level = self.game.current_level

    def apply_spawn(self, m):
        from npc import NPC_TYPES
        g = self.game
        oh = g.object_handler
        cls = NPC_TYPES.get(m['k'])
        if cls is None:
            return
        n = cls(g, pos=(m['x'], m['y']))
        n.alerted = True
        oh.npc_list.append(n)                   # (pas add_npc : il est bloqué chez le client)

    def apply_progress(self, m):
        """Fusionne l'avancement reçu (même niveau : effets immédiats sur la carte)."""
        g = self.game
        lvl = m['lvl']
        tokens = set(m.get('p', []))
        store = g.level_progress.setdefault(lvl, set())
        new = tokens - store
        store |= tokens
        if lvl != g.current_level or not self.in_game():
            return
        gm = g.map
        from map import LEVER_OFF, LEVER_ON
        changed = False
        for pos, grp in gm.levers.items():
            if grp in store and gm.world_map.get(pos) == LEVER_OFF:
                gm.world_map[pos] = LEVER_ON
                changed = True
        for gpos, grp in gm.gates.items():
            if grp in store and gpos in gm.world_map and gpos not in gm.gate_anims:
                gm.gate_anims[gpos] = 0.0
                if hasattr(g, 'on_gate_opening'):
                    g.on_gate_opening(gpos)
                gm.dirty_paths = True
        fires = [p for p, grp in gm.fire_cells.items() if grp in store]
        for p in fires:
            del gm.fire_cells[p]
        if fires:
            gm.compute_lightmap()
            g.object_handler.extinguish(fires)
        for tok in new:
            if tok.startswith('s:') and ',' in tok:          # paroi secrète ouverte par l'autre
                x, y = (int(v) for v in tok[2:].split(','))
                if gm.world_map.pop((x, y), None) is not None:
                    gm.floor_cells.add((x, y))
                    changed = True
        oh = g.object_handler
        for c in oh.collectibles:
            if 'c:' + c.cid in store:
                c.picked_up = True
        for h in getattr(oh, 'hostages', []):
            if 'h:' + h.hid in store and not h.freed:
                h.free()
        for pos in m.get('doors', []):
            d = gm.doors.get(tuple(pos))
            if d and d['state'] == 'closed':
                gm.open_door(tuple(pos))
        if changed:
            gm.version += 1
            gm.dirty_paths = True
            gm.minimap_dirty = True
        if new:
            names = [x for x in new if x.startswith('m:')]
            if names:
                g.object_renderer.notify("TON COEQUIPIER A ACCOMPLI UN OBJECTIF", (120, 255, 160))

    # ------------------------------------------------------------ côté monstres
    def remote_target_for(self, npc):
        """Hôte : l'autre joueur est-il une meilleure cible que le joueur local pour ce monstre ?"""
        if not self.host_synced() or self.remote.get('dead'):
            return None
        g = self.game
        px = self.proxy
        d_loc = math.hypot(g.player.x - npc.x, g.player.y - npc.y)
        d_rem = math.hypot(px.x - npc.x, px.y - npc.y)
        if g.dead or d_rem < d_loc:
            return d_rem
        return None

    def remote_pathfinding(self):
        from pathfinding import PathFinding
        g = self.game
        if self.pf is None or self.pf_map is not g.map:
            self.pf = PathFinding(g)
            self.pf_map = g.map
        if g.map.dirty_paths:
            self.pf.get_graph()
        goal = self.proxy.map_pos
        now = pg.time.get_ticks()
        if goal != self.pf.last_goal or now - self.pf.last_update_time > 600:
            self.pf.bfs_flow_field(goal)
            self.pf.last_goal = goal
            self.pf.last_update_time = now
        return self.pf

    def client_npc_update(self, npc):
        """Client : le monstre suit l'état envoyé par l'hôte (pas d'IA locale)."""
        st = self.npc_net.get(id(npc))
        if st is None:
            return False
        x, y, state, hp, shots = st
        k = min(1.0, self.game.delta_time * 0.012)
        if math.hypot(x - npc.x, y - npc.y) > 2.5:
            npc.x, npc.y = x, y
        else:
            npc.x += (x - npc.x) * k
            npc.y += (y - npc.y) * k
        local_kill = self.local_kill_t.get(id(npc), -99999)
        if state >= 4:
            if npc.alive:
                npc.health = 0
                npc.alive = False
                npc.pain = False
                npc.frame_counter = 0
                self.game.sound.npc_death.play()
                self.game.object_handler.on_npc_killed(npc, state == 5)
            if state == 5 and not npc.gibbed:
                npc.gib()
            npc.animate_death()
            return True
        if not npc.alive:
            if pg.time.get_ticks() - local_kill < 1500:      # tué chez nous : on attend la confirmation
                npc.animate_death()
                return True
            npc.alive = True                                  # l'hôte dit qu'il vit encore
        npc.health = hp
        if shots > getattr(npc, '_seen_shots', 0):
            npc._seen_shots = shots
            d = math.hypot(npc.x - self.game.player.x, npc.y - self.game.player.y)
            ch = self.game.sound.npc_shot.play()
            if ch:
                ch.set_volume(max(0.1, 1 - d / 16) * self.game.sound.sfx_level())
        imgs = {0: npc.idle_images, 1: npc.walk_images, 2: npc.attack_images, 3: npc.pain_images}.get(state,
                                                                                                    npc.idle_images)
        npc.animate(imgs)
        if state:
            npc.alerted = True
        return True

    # ------------------------------------------------------------ carte / radar / montre
    def mate_marker(self, surf, x, y, scale_a=1.0, now=None, label=True, font=None):
        """Coéquipier sur une carte : flèche dans sa couleur (dans sa direction), halo qui pulse, nom."""
        if not self.same_level():
            return
        from playerskin import color_rgb
        now = now or pg.time.get_ticks()
        col = color_rgb(self.remote_color)
        a = self.remote['a']
        k = 8 * scale_a
        pts = [(x + math.cos(a) * k, y + math.sin(a) * k), (x + math.cos(a + 2.5) * k * 0.7, y + math.sin(a + 2.5) * k * 0.7),
               (x + math.cos(a - 2.5) * k * 0.7, y + math.sin(a - 2.5) * k * 0.7)]
        pg.draw.circle(surf, col, (int(x), int(y)), int(k * 1.2 + 3 * math.sin(now * 0.008)) + 2, 1)
        pg.draw.polygon(surf, col, pts)
        pg.draw.polygon(surf, (255, 255, 255), pts, 1)
        if label and font is not None:
            t = font.render(self.remote_name, True, col)
            surf.blit(t, (x + k + 4, y - t.get_height() // 2))

    # ------------------------------------------------------------ affichage de l'autre joueur
    ARENA_MSGS = ('around', 'ast', 'ahit', 'admg', 'adie', 'akill', 'abuy', 'agive', 'aboom', 'aend', 'aquit',
                  'aspawn', 'ashot', 'aorb')

    def update_remote_sprite(self):
        if getattr(self.game, 'arena', None) is not None:
            return                                  # arène : l'autre joueur est dessiné par l'arène
        if not self.same_level():
            return
        if self.remote.get('drv') or self.remote.get('pas'):      # il est dans la jeep : on voit la jeep
            if self.sprite is not None:
                self.sprite.visible = False
                self.sprite.screen_rect = None
            return
        if self.sprite is None or self.sprite.color != self.remote_color:
            self.sprite = RemotePlayerSprite(self.game, self.remote_color)
        self.sprite.follow(self.remote)

    def draw_overlay(self, screen):
        """Nom et santé de l'autre joueur au-dessus de sa tête, état de la connexion."""
        if not self.active or not self.in_game() or getattr(self.game, 'arena', None) is not None:
            return
        g = self.game
        r = g.object_renderer
        from playerskin import color_rgb
        col = color_rgb(self.remote_color)
        if self.same_level() and self.sprite is not None and self.sprite.visible and self.sprite.screen_rect:
            x, y, w, h = self.sprite.screen_rect
            if self.remote.get('dead'):
                txt = self.remote_name + "  -  A TERRE"
            else:
                txt = self.remote_name
            f = g.menu_ui.f_hud
            t = f.render(txt, True, col)
            tx = x + w / 2
            ty = max(70, y - 22)
            bg = pg.Surface((t.get_width() + 12, 30), pg.SRCALPHA)
            bg.fill((0, 0, 0, 120))
            screen.blit(bg, (tx - bg.get_width() / 2, ty - 4))
            screen.blit(t, t.get_rect(midtop=(tx, ty - 2)))
            hp = max(0, min(100, self.remote.get('hp', 100)))
            pg.draw.rect(screen, (40, 10, 10), (tx - 30, ty + 16, 60, 5))
            pg.draw.rect(screen, (80, 230, 110) if hp > 35 else (240, 70, 50), (tx - 30, ty + 16, int(60 * hp / 100), 5))
        # bandeau d'état (en haut à droite, sous le radar)
        f = g.menu_ui.f_hud
        if not self.connected:
            msg, c = "CO-OP : DECONNECTE", (255, 90, 70)
        elif self.remote is None:
            msg, c = "CO-OP : EN ATTENTE", (255, 200, 90)
        elif self.same_level():
            msg, c = f"CO-OP : {self.remote_name}  {int(self.remote.get('hp', 0))} PV", col
        else:
            from map import LEVELS
            nm = LEVELS.get(self.remote.get('lvl'), {}).get('name', '?')
            msg, c = f"CO-OP : {self.remote_name} -> {nm[:26]}", (180, 180, 190)
        t = f.render(msg, True, c)
        screen.blit(t, t.get_rect(topright=(WIDTH - 14, 172)))


class RemotePlayerSprite:
    """L'autre joueur dans le monde : 8 vues recolorées, marche (balancement), éclair de tir."""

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
        self.phase = 0.0

    def follow(self, st):
        g = self.game
        o = self.obj
        if self.x is None or math.hypot(st['x'] - self.x, st['y'] - self.y) > 3:
            self.x, self.y = st['x'], st['y']
        k = min(1.0, g.delta_time * 0.015)
        self.x += (st['x'] - self.x) * k
        self.y += (st['y'] - self.y) * k
        o.x, o.y = self.x, self.y
        if st.get('dead'):
            self.visible = False
            self.screen_rect = None
            return
        # vue selon l'angle entre son regard et la direction depuis laquelle on le regarde
        p = g.player
        to_viewer = math.atan2(p.y - self.y, p.x - self.x)
        rel = (to_viewer - st['a']) % math.tau
        idx = int((rel + math.pi / 8) / (math.pi / 4)) % 8
        from soldier import soldier_frames                 # soldat animé (course) avec son arme en main
        gun = st.get('w', 'pistolet')
        frames = soldier_frames(self.color, gun if gun in ('pistolet', 'shotgun', 'plasma', 'mitrailleur', 'sniper')
                                else 'pistolet')
        if st.get('mv'):
            self.phase += g.delta_time * 0.012
        from soldier import pick
        seq = frames['views'][idx]
        now = pg.time.get_ticks()
        hp = st.get('hp', 100)
        if hp < getattr(self, 'last_hp', 100) - 1:
            self.hit_until = now + 220
        self.last_hp = hp
        img = pick(seq, st.get('mv'), self.phase, now, firing=now < g.net.flash_until + 70,
                   hit=now < getattr(self, 'hit_until', 0))
        self.muzzle = frames['muzzle'][idx]
        o.bob = 0.0
        if img is not o.image:
            o.image = img
            o.IMAGE_WIDTH = img.get_width()
            o.IMAGE_HALF_WIDTH = o.IMAGE_WIDTH // 2
            o.IMAGE_RATIO = o.IMAGE_WIDTH / img.get_height()
        o.get_sprite()
        self.visible = o.visible
        self.screen_rect = o.screen_rect if o.visible else None
        if o.visible:
            from fx3d import shadow
            shadow(g, self.x, self.y, 0.34)
        sess = g.net
        if o.visible and pg.time.get_ticks() < sess.flash_until and o.screen_rect:   # éclair de tir
            x, y, w, h = o.screen_rect
            fx = x + w * self.muzzle[0]
            fy = y + h * self.muzzle[1]
            r = max(4, int(h * 0.06))
            surf = pg.Surface((r * 4, r * 4), pg.SRCALPHA)
            pg.draw.circle(surf, (255, 220, 120, 200), (r * 2, r * 2), r * 2)
            pg.draw.circle(surf, (255, 255, 230, 255), (r * 2, r * 2), r)
            g.raycasting.objects_to_render.append((o.norm_dist - 0.01, surf, (fx - r * 2, fy - r * 2)))
