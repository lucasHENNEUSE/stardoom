import pygame as pg

class Sound:
    def __init__(self, game):
        self.game = game
        self.path = 'resources/sound/'
        
        # Initialisation sécurisée des sons
        try:
            # Sons de base et armes
            self.shotgun = pg.mixer.Sound(self.path + 'shotgun.wav')
            self.npc_pain = pg.mixer.Sound(self.path + 'npc_pain.wav')
            self.npc_death = pg.mixer.Sound(self.path + 'npc_death.wav')
            self.npc_shot = pg.mixer.Sound(self.path + 'tir_pistolet.mp3')
            self.player_pain = pg.mixer.Sound(self.path + 'player_pain.wav')
            self.feu = pg.mixer.Sound(self.path + 'feu.mp3')
            self.tir_pistolet = pg.mixer.Sound(self.path + 'tir_pistolet.mp3')
            self.door = pg.mixer.Sound(self.path + 'door.mp3')

            # SONS SPECIFIQUES NPC
            self.zombie = pg.mixer.Sound(self.path + 'zombie.mp3')
            self.caco = pg.mixer.Sound(self.path + 'caco.mp3') 
            self.cyber = pg.mixer.Sound(self.path + 'cyber.mp3')
            self.mv = pg.mixer.Sound(self.path + 'mv.mp3')
            
        except Exception as e:
            print(f"!!! ERREUR AUDIO : Un fichier est introuvable ou illisible dans {self.path} !!!")
            print(f"Détail de l'erreur : {e}")
            # Création de sons vides pour éviter que le jeu ne plante au premier appel .play()
            empty_sound = pg.mixer.Sound(buffer=pow(2,14)*b'\x00')
            self.shotgun = self.npc_pain = self.npc_death = self.npc_shot = empty_sound
            self.player_pain = self.feu = self.tir_pistolet = self.door = empty_sound
            self.zombie = self.caco = self.cyber = self.mv = empty_sound

        # RÉGLAGE VOLUME
        self.set_volume(0.2) 

    def set_volume(self, volume):
        # Réglage groupé pour les sons standards
        sounds_list = [
            self.shotgun, self.npc_pain, self.npc_death, self.npc_shot, 
            self.player_pain, self.feu, self.tir_pistolet, self.door
        ]
        for s in sounds_list:
            s.set_volume(volume)
        
        # Réglages spécifiques boostés pour les détections de monstres
        self.zombie.set_volume(0.8)
        self.caco.set_volume(0.5) 
        self.cyber.set_volume(0.3) 
        self.mv.set_volume(0.8) 

    def play_menu_music(self):
        try:
            pg.mixer.music.load(self.path + 'menu.mp3')
            pg.mixer.music.set_volume(0.15)
            pg.mixer.music.play(-1)
        except:
            print("Musique menu.mp3 introuvable")

    def play_theme(self):
        try:
            pg.mixer.music.load(self.path + 'theme.mp3')
            pg.mixer.music.set_volume(0.15)
            pg.mixer.music.play(-1)
        except:
            print("Musique theme.mp3 introuvable")