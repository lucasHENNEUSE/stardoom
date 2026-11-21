import json
import math
import os
import platform
import sys

# Sous WSL, la souris ne peut pas être capturée (limite de WSL) : on le signale au joueur
IS_WSL = 'microsoft' in platform.release().lower()

# --- PARAMÈTRES DU JOUEUR (menu PARAMETRES, sauvegardés dans options.json) ---
if getattr(sys, 'frozen', False):           # exécutable PyInstaller : à côté du .exe
    _OPT_DIR = os.path.dirname(sys.executable)
else:
    _OPT_DIR = os.path.dirname(os.path.abspath(__file__))
OPTIONS_PATH = os.path.join(_OPT_DIR, 'options.json')

DEFAULT_OPTIONS = {
    # audio
    'master_volume': 1.0, 'music_volume': 0.7, 'sfx_volume': 0.8, 'ambience_volume': 0.8, 'heartbeat': True,
    # contrôles
    'sensitivity': 1.0, 'pitch_sensitivity': 1.0, 'invert_y': False, 'mouse_mode': 'AUTO',
    'sprint_toggle': 'MAINTENIR',
    # vidéo
    'fullscreen': True, 'quality': 'AUTO', 'brightness': 1.0, 'fov': 75, 'fps_limit': 60, 'show_fps': False,
    # confort
    'screen_shake': 1.0, 'view_bob': 1.0, 'crosshair': True, 'crosshair_color': 'CYAN', 'visor_blood': True,
    'skip_intro': False,
    'cinema': True,
    # campagne : dernier chapitre débloqué
    'chapter_max': 1,
    # trésors de collection trouvés dans les cachettes (gardés d'une partie à l'autre)
    'treasures': [],
    # multijoueur coopératif
    'mp_name': 'SOLDAT', 'mp_color': 'VERT', 'mp_ip': '192.168.1.',
    # interne
    'fov_pending': False,
}


def load_options():
    opts = dict(DEFAULT_OPTIONS)
    try:
        with open(OPTIONS_PATH, encoding='utf-8') as f:
            data = json.load(f)
        for k, v in data.items():
            if k in opts and type(v) is type(opts[k]) or (k in opts and isinstance(opts[k], float)
                                                          and isinstance(v, (int, float))):
                opts[k] = v
    except (OSError, ValueError):
        pass
    opts['fov_pending'] = False
    return opts


_STARTUP_OPTIONS = load_options()

# --- RÉSOLUTION ---
# Résolution interne modeste : l'écran est étiré proprement grâce à pg.SCALED dans main.py.
RES = WIDTH, HEIGHT = 1000, 562
HALF_WIDTH = WIDTH // 2
HALF_HEIGHT = HEIGHT // 2
# Limite d'images par seconde (laisse respirer le thread audio)
FPS = 60
FULLSCREEN = _STARTUP_OPTIONS['fullscreen']   # F11 pour basculer en jeu

# --- PARAMÈTRES JOUEUR ---
PLAYER_POS = 1.5, 5
PLAYER_ANGLE = 0
PLAYER_SPEED = 0.0034          # cases / ms
PLAYER_SPRINT_MULT = 1.65      # Maj = course
PLAYER_ACCEL = 0.012           # inertie (plus petit = plus glissant)
PLAYER_ROT_SPEED = 0.0025      # rotation clavier (flèches)
PLAYER_RADIUS = 0.22           # rayon de collision
PLAYER_MAX_HEALTH = 100
INTERACT_DIST = 1.3            # portée pour les leviers / portes / escaliers

# --- SOURIS ---
MOUSE_SENSITIVITY = 0.0018     # radians par pixel (réglable dans le menu pause)
MOUSE_PITCH_SENS = 0.55        # pixels de regard vertical par pixel souris
MAX_PITCH = 130                # amplitude max du regard haut / bas (pixels)
MOUSE_MAX_REL = 300

# --- RENDU (FOV et Raycasting) ---
FOV_DEG = max(60, min(100, int(_STARTUP_OPTIONS['fov'])))   # réglable dans PARAMETRES (au lancement)
FOV = math.radians(FOV_DEG)
HALF_FOV = FOV / 2
SCALE = 2                      # largeur (px) d'une colonne de rayon (2 = net, 3 = plus rapide)
NUM_RAYS = WIDTH // SCALE
HALF_NUM_RAYS = NUM_RAYS // 2
DELTA_ANGLE = FOV / NUM_RAYS
MAX_DEPTH = 40

SCREEN_DIST = HALF_WIDTH / math.tan(HALF_FOV)

# --- BROUILLARD / LUMIÈRE ---
FOG_START = 5.0                # distance où le brouillard commence
FOG_END = 30.0                 # distance où tout est noyé dans le brouillard (on voit loin)
SIDE_SHADE = 0.78              # les faces Nord/Sud sont un peu plus sombres (relief)

# --- TEXTURES ET COULEURS ---
TEXTURE_SIZE = 256
HALF_TEXTURE_SIZE = TEXTURE_SIZE // 2
FLOOR_COLOR = (30, 30, 30)

# --- DIFFICULTÉ ---
DIFFICULTY = {
    'FACILE':    {'enemies': 0.6, 'npc_hp': 0.8, 'npc_dmg': 0.65, 'regen_cap': 50, 'ammo': 1.4},
    'MEDIUM':    {'enemies': 1.0, 'npc_hp': 1.0, 'npc_dmg': 1.0,  'regen_cap': 25, 'ammo': 1.0},
    'DIFFICILE': {'enemies': 1.4, 'npc_hp': 1.2, 'npc_dmg': 1.35, 'regen_cap': 0,  'ammo': 0.75},
}
