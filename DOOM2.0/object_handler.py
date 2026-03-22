from sprite_object import *
from npc import *
from random import choices, randrange
import cv2

class ObjectHandler:
    def __init__(self, game, difficulty='MEDIUM'):
        self.game = game
        self.sprite_list = []
        self.npc_list = []
        self.npc_positions = {}
        
        # --- CONFIGURATION SELON DIFFICULTÉ ---
        self.difficulty = difficulty
        if difficulty == 'FACILE':
            self.enemies = 10  
            self.npc_types = [SoldierNPC]
            self.weights = [100]
            self.base_hp = 150
        elif difficulty == 'MEDIUM':
            self.enemies = 20  
            self.npc_types = [SoldierNPC, CacoDemonNPC, MVNPC]
            self.weights = [50, 25, 25]
            self.base_hp = 150
        else: # DIFFICILE
            self.enemies = 25  
            self.npc_types = [SoldierNPC, CacoDemonNPC, CyberDemonNPC, MVNPC]
            self.weights = [20, 30, 20, 30] 
            self.base_hp = 150

        # On crée une large zone de sécurité (sans ennemis) dynamique autour de la 
        # position d'apparition du joueur (ici une grille de 9x9 cases centrée sur lui)
        px, py = int(self.game.player.x), int(self.game.player.y)
        self.restricted_area = {(i, j) for i in range(px - 4, px + 5) for j in range(py - 4, py + 5)}

    def setup(self):
        self.doctor = None
        if self.game.current_level == 1:
            # On le décale sur la gauche (-1.5 sur l'axe Y pour éviter le mur) et 4 pas devant
            self.doctor = DoctorNPC(self.game, pos=(self.game.player.x + 4, self.game.player.y - 1.5))
            self.add_sprite(self.doctor)
            
        if self.game.current_level == 3:
            sx, sy = self.get_random_valid_pos()
            self.add_sprite(ShotgunItem(self.game, pos=(sx + 0.5, sy + 0.5)))
            
        self.spawn_npc()
        self.spawn_ammo()
        self.spawn_key() # Appel de la génération de la clé

    def get_random_valid_pos(self):
        # On cherche la largeur maximale réelle de la map (car les lignes sont de tailles différentes)
        max_cols = max(len(row) for row in self.game.map.mini_map)
        max_rows = len(self.game.map.mini_map)
        
        while True:
            x = randrange(max_cols)
            y = randrange(max_rows)
            pos = (x, y)
            
            # Vérification : 
            # 1. La ligne existe à cet index y
            # 2. La colonne existe à cet index x dans cette ligne
            # 3. Ce n'est pas un mur (valeur False / _)
            # 4. Ce n'est pas dans la zone restreinte du spawn joueur
            if y < len(self.game.map.mini_map) and x < len(self.game.map.mini_map[y]):
                if self.game.map.mini_map[y][x] == False:
                    if pos not in self.restricted_area:
                        return x, y

    def spawn_ammo(self):
        # On définit les munitions
        ammo_configs = [
            {'path': 'resources/sprites/weapon/munition/0.png', 'type': 'shotgun', 'amount': 10},
            {'path': 'resources/sprites/weapon/munition/1.png', 'type': 'pistolet', 'amount': 20}
        ]
        
        # On fait apparaître plusieurs packs de chaque pour remplir la map
        for config in ammo_configs:
            for _ in range(8): # 8 packs de chaque type répartis sur toute la map
                x, y = self.get_random_valid_pos()
                self.add_sprite(AmmoItem(self.game, config['path'], (x + 0.5, y + 0.5), 
                                         config['type'], config['amount']))

    def spawn_key(self):
        # La clé n'apparaît que si nous sommes au Level 3
        if self.game.current_level == 3:
            # Position fixe dans le Level 3 (ajustable selon tes besoins)
            self.add_sprite(KeyItem(self.game, 'resources/textures/clé.png', (5.5, 1.5)))

    def spawn_npc(self):
        # --- MODIFICATION : MOITIÉ MOINS D'ENNEMIS EN SALLE 2 ---
        num_enemies = self.enemies
        if self.game.current_level == 2:
            num_enemies = self.enemies // 2
            
        for i in range(num_enemies):
            npc_class = choices(self.npc_types, self.weights)[0]
            x, y = self.get_random_valid_pos()
            
            enemy = npc_class(self.game, pos=(x + 0.5, y + 0.5))
            self.add_npc(enemy)

    def check_win(self):
        # --- LOGIQUE DE VICTOIRE GLOBALE ---
        # On ne gagne que si on est dans la map finale (2) et qu'il n'y a plus d'ennemis
        if self.game.current_level == 2:
            if not any(npc.alive for npc in self.npc_list):
                self.game.object_renderer.win()

    def update(self):
        self.npc_positions = {npc.map_pos for npc in self.npc_list if npc.alive}
        
        to_remove = []
        for sprite in self.sprite_list:
            sprite.update()
            if getattr(sprite, 'expired', False) or getattr(sprite, 'picked_up', False):
                to_remove.append(sprite)
                
        for s in to_remove:
            self.sprite_list.remove(s)

        [npc.update() for npc in self.npc_list]
        self.check_win()

    def add_npc(self, npc):
        self.npc_list.append(npc)

    def add_sprite(self, sprite):
        self.sprite_list.append(sprite)