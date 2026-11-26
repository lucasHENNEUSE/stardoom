"""Campagne : chapitres, écrans de récit horrifiques (images du jeu) et briefing de la mission."""
import math
import random

import pygame as pg

from settings import WIDTH, HEIGHT, HALF_WIDTH, HALF_HEIGHT, RES

CHAPTERS = {
    1: ('LA COLONIE', "Repousse l'invasion dans la colonie Aethelred et reactive la salle de controle."),
    2: ('LA FUITE', "La surface grouille de monstres : rejoins ton vaisseau au spatioport."),
    3: ('L\'EVASION', "Pilote le vaisseau, abats les demons volants et quitte la planete."),
    4: ('THALASSA', "Base sous-marine : elimine tous les ennemis et sauve le Professeur Okafor."),
    5: ('LA CONTRE-ATTAQUE', "Station Kepler, mine de glace d'Hades, puis le vaisseau inconnu lui-meme."),
    6: ('LES DUNES DE SEL', "Desert : pilote la jeep entre 3 batiments, scelle les terriers des vers."),
    7: ('LE LEVIATHAN', "Epave orbitale colossale : colmate les breches, recupere le noyau de navigation."),
    8: ("L'ASILE KRONOS", "Deux etages dans le noir : reunis les fragments du sceau, detruis l'autel."),
    9: ('LA RUCHE', "Scelle les 6 nids et extermine la ruche."),
    10: ('LE DEVOREUR', "L'antre du monstre originel. Le combat final."),
    11: ("L'ARENE DES CHAMPIONS", "BONUS (les 20 tresors) : le colisee de la Reine. Survis a ses champions, puis tue-la."),
}

SCEN = 'resources/scenario/'
SHIP = 'resources/sprites/vaisseau/'

# Chaque page : image de fond (plein écran) ou image posée sur un fond (overlay), titre, texte,
# voix lointaine éventuelle (fichier de resources/sound/voix) et battements de coeur.
STORY = {
    'end1': [
        {'title': "SALLE DE CONTROLE", 'image': SCEN + '7.png', 'heart': True, 'lines': [
            "L'interrupteur s'enclenche. Les generateurs hurlent comme des betes.",
            "Les cameras exterieures s'allument, une a une.",
            "Sur chaque ecran, la meme chose : des corps qui marchent encore.",
            "Des centaines. Des colons. Des enfants.",
            "Quelqu'un hurle dans le canal radio... puis plus rien."]},
        {'title': "DOCTEUR TRAC", 'image': SCEN + '9.png', 'heart': True, 'lines': [
            "La voix du docteur grésille, a bout de souffle :",
            "\"Soldat... ecoute-moi. La colonie est perdue.\"",
            "\"Ils sont dans les murs. Ils sont dans l'air. Ils sont en moi...\"",
            "\"Ton vaisseau est toujours au spatioport. Cours. Ne t'arrete pas.\"",
            "\"Et si tu me croises dehors... ne me laisse pas devenir comme eux.\""]},
        {'title': "CHAPITRE 2  -  LA FUITE", 'image': SCEN + '4.png', 'heart': True, 'lines': [
            "Les portes de la colonie s'ouvrent sur la plaine rouge.",
            "Au-dessus de la base, le vaisseau inconnu ne bouge pas. Il observe.",
            "La surface grouille. Ils sentent ta chaleur. Ils arrivent sans fin.",
            "Ne cherche pas a tous les tuer : c'est impossible.",
            "Active la tour de controle, ouvre le spatioport... et monte a bord."]},
    ],
    'end2': [
        {'title': "LE SPATIOPORT", 'image': SCEN + '12.png', 'heart': True, 'lines': [
            "La rampe se referme dans un fracas de metal.",
            "Des griffes raclent la coque. Quelque chose frappe. Encore. Encore.",
            "Les reacteurs toussent, puis rugissent.",
            "Dehors, quelqu'un supplie qu'on l'attende.",
            "Tu ne peux pas ouvrir. Tu ne te le pardonneras jamais."]},
        {'title': "CHAPITRE 3  -  L'EVASION", 'image': SCEN + '0.png', 'heart': True, 'lines': [
            "Le vaisseau s'arrache au sol rouge.",
            "Dans les nuages, des formes enormes battent des ailes.",
            "Les demons volants ont flaire le metal chaud.",
            "Abats-les. Esquive leur feu. Perce l'atmosphere.",
            "De l'autre cote, un saut hyperespace. Ou la mort."]},
    ],
    'briefing': [
        {'title': "LOIN DE LA PLANETE ROUGE", 'image': SCEN + '11.png', 'lines': [
            "Le silence de l'espace. Enfin.",
            "Dans le cockpit, le sang seche sur tes gants.",
            "Le saut te depose dans le systeme Kepler.",
            "Une station orbitale repond a ton signal de detresse.",
            "Ils t'attendaient. Ce n'est pas bon signe."]},
        {'title': "NOUVEAUX ORDRES", 'bg': 'space', 'overlay': 'resources/sprites/planetes/planete_eau.png', 'lines': [
            "\"La base sous-marine Thalassa ne repond plus depuis trois jours.\"",
            "OBJECTIF 1 : descendre dans la base, a trois cents metres de fond.",
            "OBJECTIF 2 : eliminer TOUT ce qui bouge encore a l'interieur.",
            "OBJECTIF 3 : liberer le Professeur Okafor, s'il est vivant.",
            "\"Il sait d'ou vient l'infection. Ramene-le. Quoi qu'il en coute.\""]},
        {'title': "EQUIPEMENT RECU", 'bg': 'space', 'overlay': 'weapon:plasma', 'gear': True, 'lines': [
            "FUSIL A PLASMA  -  tir continu, degats eleves  (touche 3)",
            "CELLULES PLASMA  x 120",
            "ARMURE TACTIQUE MK-V  -  armure rechargee a 100",
            "SOINS COMPLETS",
            "Les choses de Thalassa laissent des cellules plasma sur leurs corps."]},
        {'title': "PLANETE OCEANIQUE  -  SYSTEME KEPLER", 'video': 'resources/videos/arrivee_thalassa.mp4',
         'audio': 'arrivee_thalassa.ogg', 'lines': []},      # bande-son : procedural.thalassa_arrival_track
        {'title': "CHAPITRE 4  -  THALASSA", 'bg': 'ocean', 'overlay': 'resources/textures/hublot.png',
         'heart': True, 'lines': [
            "Le sous-marin s'enfonce dans le noir absolu.",
            "La coque gemit sous la pression. L'eau suinte par les joints.",
            "Les lumieres de la base apparaissent. La moitie sont eteintes.",
            "Les sas sont ouverts. Les couloirs sont humides, couverts de moisissure.",
            "Et derriere une porte, quelqu'un frappe. Faiblement."]},
    ],
    'end4': [
        {'title': "LIBERE", 'bg': 'ocean', 'overlay': 'resources/textures/hublot.png', 'heart': True, 'lines': [
            "Tu dechires le cocon a mains nues. Dedans, quelqu'un respire encore.",
            "\"Vous etes venu... J'ai entendu les autres mourir, un par un.\"",
            "\"L'infection ne vient pas de cette planete.\"",
            "\"Elle vient du vaisseau inconnu. Et il ne s'arretera pas.\"",
            "Derriere le hublot, quelque chose d'immense passe dans le noir."]},
    ],
}

STORY['ch5'] = [
    {'title': "STATION KEPLER", 'image': SCEN + '11.png', 'heart': True, 'lines': [
        "Le transport remonte vers la station orbitale. Le Professeur tremble sous sa couverture.",
        "A mi-chemin, la radio s'emplit de hurlements. La station est attaquee.",
        "Le vaisseau inconnu nous a suivis. Ses creatures ont perce la coque.",
        "Des sections entieres sont ouvertes sur le vide. L'air s'echappe en sifflant.",
        "Il n'y a plus que toi pour reprendre la station."]},
    {'title': "CHAPITRE 5  -  LA CONTRE-ATTAQUE", 'bg': 'space', 'overlay': 'resources/sprites/planetes/planete_eau.png',
     'lines': [
        "OBJECTIF 1 : relancer les 3 generateurs de la station.",
        "OBJECTIF 2 : colmater les breches de la coque - surveille ton OXYGENE.",
        "OBJECTIF 3 : rejoindre la passerelle de commandement.",
        "Les bornes O2 vertes remplissent ta reserve d'air.",
        "\"Dans le vide, personne ne t'entendra mourir.\""]},
]
STORY['k30'] = [
    {'title': "PASSERELLE DE COMMANDEMENT", 'image': SCEN + '10.png', 'lines': [
        "La station respire de nouveau. Sur l'ecran principal, le Professeur trace une route.",
        "\"Le signal vient d'Hades. Une lune de glace. Une colonie miniere y vivait.\"",
        "\"Le vaisseau inconnu s'y est ecrase il y a des siecles. Il dormait sous la glace.\"",
        "\"Les mineurs l'ont reveille. Trois d'entre eux appellent encore a l'aide.\"",
        "OBJECTIF : sauver les mineurs, recuperer 4 cellules d'energie, relancer l'ascenseur."]},
    {'title': "HADES", 'image': SCEN + '12.png', 'heart': True, 'lines': [
        "Ton vaisseau se pose dans le blizzard. Moins quatre-vingt-dix degres.",
        "Ta combinaison ne tiendra pas longtemps : reste pres des BRASEROS pour te rechauffer.",
        "La neige etouffe tout. Meme les pas de ce qui te suit.",
        "Au loin, l'entree de la mine. Une lumiere vacille.",
        "Quelqu'un a allume un feu. Il y a peut-etre encore des vivants."]},
]
STORY['k31'] = [
    {'title': "LE PUITS", 'image': SCEN + '13.png', 'heart': True, 'lines': [
        "L'ascenseur s'enfonce sous la glace. Cent metres. Trois cents. Mille.",
        "Les mineurs ont fui vers la surface. Toi, tu descends.",
        "La glace laisse place a une paroi noire, cotelee, tiede.",
        "Le vaisseau inconnu. Il respire.",
        "OBJECTIF : poser une charge sur ses 3 coeurs, puis fuir avant l'explosion."]},
]
STORY['end5'] = [
    {'title': "EVASION", 'image': SCEN + '0.png', 'heart': True, 'lines': [
        "La capsule jaillit de la glace au moment ou les charges explosent.",
        "Sous toi, Hades s'illumine de l'interieur. Le vaisseau inconnu hurle.",
        "Puis le silence. La glace se referme sur ce qui reste.",
        "Sur la station, le Professeur Okafor t'attend. Il ne dit rien.",
        "Il montre seulement l'ecran : d'autres signaux. Des dizaines."]},
    {'title': "LES SIGNAUX", 'lines': [
        "Le plus proche vient d'un desert de sel, sur une lune oubliee.",
        "Trois centrales electriques au milieu de nulle part. Aucun survivant declare.",
        "Mais quelqu'un, la-bas, emet en boucle les memes coordonnees.",
        "Les coordonnees d'un endroit que personne n'a jamais trouve.",
        "\"L'origine\", murmure Okafor. \"Leur monde.\""]},
]

STORY['ch6'] = [
    {'title': "LUNE DE SEL  -  ARRIVEE", 'video': 'resources/videos/desert.mp4', 'audio': 'arrivee_desert.ogg',
     'lines': []},
    {'title': "CHAPITRE 6  -  LES DUNES DE SEL", 'heart': True, 'lines': [
        "La navette se pose au bord d'un ocean de dunes blanches.",
        "Une vieille jeep militaire attend, les cles sur le contact. Comme si on t'attendait.",
        "OBJECTIF : rallumer les centrales ALPHA et BETA, sceller les terriers des vers,",
        "puis relancer le reacteur de la centrale GAMMA, au sud.",
        "Sous le sable, quelque chose se retourne dans son sommeil."]},
]
STORY['k60'] = [
    {'title': "LA CENTRALE GAMMA", 'heart': True, 'lines': [
        "Le reacteur rugit. Dans la salle de controle, un ecran poussiereux s'allume tout seul.",
        "Les coordonnees. Et une image : une epave colossale en orbite.",
        "Le LEVIATHAN. Le premier vaisseau qui les a rencontres, il y a cent ans.",
        "Son noyau de navigation sait ou ils sont nes.",
        "La navette decolle avant meme que tu aies attache ta ceinture."]},
]
STORY['ch7'] = [
    {'title': "CHAPITRE 7  -  LE LEVIATHAN", 'bg': 'space', 'lines': [
        "L'epave fait douze kilometres. Elle tourne lentement sur elle-meme.",
        "Des corps derivent dans les coursives, en apesanteur, les yeux ouverts.",
        "OBJECTIF : colmater les 3 breches, recuperer le noyau de navigation sur la coque.",
        "Dehors, il n'y a pas d'air. Seulement les etoiles. Et ce qui marche dessus.",
        "Surveille ton oxygene. Les vortex relient les sections eloignees."]},
]
STORY['k70'] = [
    {'title': "LE NOYAU", 'bg': 'space', 'lines': [
        "Le noyau de navigation s'allume entre tes mains.",
        "Une route se dessine. Elle ne mene pas a une planete.",
        "Elle mene a un asile psychiatrique, sur Terre, ferme depuis 1931.",
        "L'Asile Kronos. C'est la qu'ils ont ouvert la premiere porte.",
        "Le vortex de la navette t'y projette dans un hurlement de lumiere."]},
]
STORY['ch8'] = [
    {'title': "CHAPITRE 8  -  L'ASILE KRONOS", 'heart': True, 'lines': [
        "Il fait noir. Ta lampe ne porte pas loin, comme si l'obscurite la mangeait.",
        "Les murs sont carreles de blanc. Les carreaux sont tiedes.",
        "OBJECTIF : trouver l'escalier, reunir les 3 fragments du sceau a l'etage,",
        "puis detruire l'autel de la chapelle.",
        "Quelqu'un chantonne une comptine, quelque part dans les murs."]},
]
STORY['k81'] = [
    {'title': "LE SCEAU EST BRISE", 'heart': True, 'lines': [
        "L'autel explose. Le sceau se reforme... a l'envers.",
        "La chapelle s'ouvre sur une gorge de chair qui palpite.",
        "Ce n'etait pas une prison. C'etait une porte. Et tu viens de l'ouvrir.",
        "De l'autre cote : la Ruche. Des millions d'oeufs.",
        "Tu sautes dans la gorge avant qu'elle ne se referme."]},
]
STORY['ch9'] = [
    {'title': "LA RUCHE  -  LE COUVAIN", 'video': 'resources/videos/oeuf.mp4', 'audio': 'arrivee_ruche.ogg',
     'lines': []},
    {'title': "CHAPITRE 9  -  LA RUCHE", 'heart': True, 'lines': [
        "Tout respire ici. Le sol, les murs, l'air lui-meme.",
        "Des nids crachent des creatures sans fin.",
        "OBJECTIF : sceller les 6 nids avec tes charges,",
        "puis exterminer tout ce qui reste.",
        "Au centre, une chambre vide. Taillee pour quelque chose d'enorme."]},
]
STORY['k90'] = [
    {'title': "IL SE REVEILLE", 'heart': True, 'lines': [
        "Le dernier nid s'effondre. Le silence tombe sur la Ruche.",
        "Puis le sol se souleve. Un battement. Un seul. Assourdissant.",
        "Tout ce que tu as combattu n'etait que ses cellules.",
        "Le Devoreur. L'origine. Il t'attend dans son antre.",
        "Recharge tes armes. Il n'y aura pas de retour."]},
]
STORY['ch10'] = [
    {'title': "CHAPITRE 10  -  LE DEVOREUR", 'heart': True, 'lines': [
        "Une arene d'os, sous une voute de chair qui suinte.",
        "Au centre, sur un trone de cranes, il ouvre les yeux. Tous ses yeux.",
        "OBJECTIF : tuer le Devoreur.",
        "Il crache le feu en eventail, ecrase tout ce qui l'approche,",
        "et appelle ses enfants quand il souffre. Utilise les vortex pour fuir."]},
]
STORY['end10'] = [
    {'title': "LE SILENCE", 'heart': True, 'lines': [
        "Le Devoreur s'effondre. L'arene tremble, puis se tait.",
        "Les murs de chair grisaillent, se fendillent, tombent en poussiere.",
        "Partout dans la galaxie, les creatures s'arretent net. Et meurent.",
        "Tu restes seul, a genoux, dans la cendre.",
        "Ton casque capte un dernier signal : la voix du Professeur Okafor."]},
    {'title': "FIN", 'lines': [
        "\"C'est fini, soldat. Rentre a la maison.\"",
        "",
        "Merci d'avoir joue a",
        "",
        "                                        STARDOOM"]},
]

# --- NIVEAU BONUS (les 20 trésors) : l'arène des champions de la Reine
STORY['bonus'] = [
    {'title': "L'ARENE DES CHAMPIONS", 'video': 'resources/videos/bonus.mp4', 'audio': 'arrivee_bonus.ogg',
     'lines': []},
]
STORY['bonus_end'] = [
    {'title': "LA REINE EST MORTE", 'heart': True, 'lines': [
        "La Reine s'effondre dans le sable. Sa bave verte fume encore.",
        "Dans les gradins, des milliers de monstres se taisent d'un coup... puis s'enfuient en hurlant.",
        "Le colisee se vide. Il ne reste que le vent, les braseros, et toi.",
        "Sans Roi et sans Reine, la Ruche n'a plus de coeur.",
        "Les oeufs qu'elle couvait ne s'ouvriront jamais."]},
    {'title': "LES VINGT TRESORS", 'heart': True, 'lines': [
        "Tu poses les vingt objets sur le trone vide, un par un.",
        "La plaque, la medaille, le journal, la poupee... tous ceux qu'ils avaient emportes.",
        "Ils ne reviendront pas. Mais ils ne seront pas oublies.",
        "Pour la premiere fois depuis la lune rouge, tu enleves ton casque.",
        "L'air de la Ruche sent la cendre. Et, tres loin, la pluie."]},
    {'title': "FIN ALTERNATIVE", 'lines': [
        "\"Soldat... ici Okafor. Les signaux se sont tus. Tous. Partout.\"",
        "\"Tu n'as pas seulement gagne une guerre. Tu l'as empechee de recommencer.\"",
        "",
        "Merci d'avoir trouve tous les tresors de",
        "",
        "                                        STARDOOM"]},
]

# introduction de chaque chapitre quand on le lance depuis le menu CHAPITRES
CHAPTER_INTRO = {2: STORY['end1'][2:], 3: STORY['end2'][1:], 4: STORY['briefing'], 5: STORY['ch5'],
                 6: STORY['ch6'], 7: STORY['ch7'], 8: STORY['ch8'], 9: STORY['ch9'], 10: STORY['ch10'],
                 11: STORY['bonus']}
# récit d'entrée d'un chapitre quand on l'enchaîne depuis le précédent
for _k, _ch in (('end5', 'ch6'), ('k60', 'ch7'), ('k70', 'ch8'), ('k81', 'ch9'), ('k90', 'ch10')):
    STORY[_k] = STORY[_k] + STORY[_ch]

_IMG_CACHE = {}


def _load(path):
    img = _IMG_CACHE.get(path)
    if img is None:
        try:
            if path == 'weapon:plasma':
                from sprite_object import load_folder
                raw = list(load_folder('resources/sprites/weapon/shotgun'))[0]
                img = raw.copy()
                img.fill((150, 205, 255, 255), special_flags=pg.BLEND_RGBA_MULT)
                img.fill((8, 26, 60, 0), special_flags=pg.BLEND_RGB_ADD)
            else:
                img = pg.image.load(path).convert_alpha()
                img = img.subsurface(img.get_bounding_rect()).copy()
        except (pg.error, FileNotFoundError, IndexError):
            img = None
        _IMG_CACHE[path] = img
    return img


class Story:
    """Pages de récit : le texte s'écrit lettre par lettre ; ENTREE / clic = suite, ECHAP = passer."""

    def __init__(self, game, pages, on_done):
        self.game = game
        self.pages = pages
        self.on_done = on_done
        self.index = 0
        self.start = pg.time.get_ticks()
        self.title_font = pg.font.SysFont('Arial', 42, bold=True)
        self.font = pg.font.SysFont('Arial', 22, bold=True)
        self.small = pg.font.SysFont('Arial', 17, bold=True)
        self.stars = [(random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(0.2, 1)) for _ in range(160)]
        self.bubbles = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(2, 6)] for _ in range(50)]
        self.finished = False
        self.next_beat = 0
        self.typed = 0
        self.voice_ch = None
        self.grain = self._make_grain()
        self.vignette = self._make_vignette()
        self.flicker_until = 0
        self.sync_key = 'story:' + '|'.join(str(pg_.get('title', '')) for pg_ in pages)
        self.page_started()

    # ------------------------------------------------------------ ambiance
    @staticmethod
    def _make_grain():
        frames = []
        for _ in range(4):
            s = pg.Surface((WIDTH // 2, HEIGHT // 2), pg.SRCALPHA)
            for _ in range(2200):
                c = random.randint(0, 255)
                s.fill((c, c, c, random.randint(10, 35)), (random.randrange(WIDTH // 2), random.randrange(HEIGHT // 2), 1, 1))
            frames.append(pg.transform.scale(s, RES))
        return frames

    @staticmethod
    def _make_vignette():
        s = pg.Surface(RES, pg.SRCALPHA)
        for i in range(60):
            k = i / 60
            a = int(230 * (1 - k) ** 2)
            pg.draw.rect(s, (12, 0, 0, a), (int(k * WIDTH * 0.25), int(k * HEIGHT * 0.25),
                                            int(WIDTH - 2 * k * WIDTH * 0.25), int(HEIGHT - 2 * k * HEIGHT * 0.25)), 6)
        return s

    # ------------------------------------------------------------ vidéo (cinématique)
    def start_video(self, p):
        """Ouvre la vidéo de la page (OpenCV) et lance sa bande-son. Sans OpenCV : page sautée."""
        self.video = None
        self.video_frame = None
        try:
            import cv2
            cap = cv2.VideoCapture(p['video'])
            if not cap.isOpened():
                return False
        except Exception:
            return False
        self.cv2 = cv2
        self.video = cap
        self.video_fps = cap.get(cv2.CAP_PROP_FPS) or 24
        self.video_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        self.video_index = -1
        self.video_start = pg.time.get_ticks()
        snd = self.game.sound
        self.music_paused = False
        if p.get('audio') and pg.mixer.get_init():     # (seulement si la vidéo a sa propre bande-son)
            pg.mixer.music.pause()
            self.music_paused = True
        if p.get('audio') and snd.ok:
            try:
                a = pg.mixer.Sound(snd.path + p['audio'])
                a.set_volume(snd.opt('master_volume') * max(snd.opt('music_volume', 0.7), snd.opt('sfx_volume', 0.8)))
                self.voice_ch = a.play()
            except (pg.error, FileNotFoundError):
                pass
        return True

    def stop_video(self):
        if getattr(self, 'video', None) is not None:
            self.video.release()
            self.video = None
            if self.voice_ch:
                self.voice_ch.fadeout(300)
                self.voice_ch = None
            if getattr(self, 'music_paused', False):
                pg.mixer.music.unpause()
                self.music_paused = False

    def draw_video(self, now):
        """Affiche l'image de la vidéo correspondant au temps écoulé (reste calée sur le son)."""
        cv2 = self.cv2
        target = int((now - self.video_start) / 1000 * self.video_fps)
        if target >= self.video_count - 1:
            return False
        while self.video_index < target:
            ok, frame = self.video.read()
            if not ok:
                return False
            self.video_index += 1
            if self.video_index >= target:
                frame = cv2.cvtColor(cv2.resize(frame, RES), cv2.COLOR_BGR2RGB)
                self.video_frame = pg.surfarray.make_surface(frame.swapaxes(0, 1))
        screen = self.game.screen
        if self.video_frame is not None:
            screen.blit(self.video_frame, (0, 0))
        t = now - self.video_start
        fade = 255 - min(255, t // 3)                       # fondu d'ouverture
        left = (self.video_count - self.video_index) / self.video_fps * 1000
        fade = max(fade, 255 - min(255, int(left / 3)))     # fondu de fermeture
        if fade > 0:
            veil = pg.Surface(RES, pg.SRCALPHA)
            veil.fill((0, 0, 0, fade))
            screen.blit(veil, (0, 0))
        # bandeaux cinéma + titre discret
        screen.fill((0, 0, 0), (0, 0, WIDTH, 34))
        screen.fill((0, 0, 0), (0, HEIGHT - 34, WIDTH, 34))
        if 600 < t < 5200:
            title = self.small.render(self.page()['title'], True, (200, 220, 235))
            screen.blit(title, title.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 9)))
        h = self.small.render("ENTREE : passer", True, (110, 110, 110))
        screen.blit(h, h.get_rect(topright=(WIDTH - 14, 8)))
        return True

    def page_started(self):
        p = self.page()
        self.typed = 0
        if p.get('video'):
            if not self.start_video(p):
                self.advance_page()             # pas de vidéo possible : on passe à la suite
            return
        voice = p.get('voice')
        snd = self.game.sound
        if voice and snd.ok:
            try:
                v = pg.mixer.Sound(snd.path + 'voix/' + voice + '.ogg')
                v.set_volume(0.55 * snd.ambience_level())
                self.voice_ch = v.play()
            except (pg.error, FileNotFoundError):
                pass

    def page(self):
        return self.pages[self.index]

    def chars(self):
        return int((pg.time.get_ticks() - self.start) / 28)

    def total(self):
        return sum(len(line) for line in self.page()['lines'])

    def advance(self):
        if self.page().get('video'):
            self.advance_page()
            return
        if self.chars() < self.total():
            self.start = -10 ** 9            # affiche tout d'un coup
            return
        self.game.sound.clunk.play()
        self.advance_page()

    def advance_page(self):
        self.stop_video()
        self.index += 1
        self.start = pg.time.get_ticks()
        if self.index >= len(self.pages):
            self.finish()
        else:
            self.page_started()

    def finish(self):
        if not self.finished:
            self.stop_video()
            self.finished = True
            if self.voice_ch:
                self.voice_ch.fadeout(400)
            self.game.story = None
            self.game.net.sync_then(self.sync_key, self.on_done)    # coop : on attend l'autre lecteur

    def handle_event(self, event):
        if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            self.finish()
        elif (event.type == pg.KEYDOWN and event.key in (pg.K_RETURN, pg.K_SPACE)) or \
                (event.type == pg.MOUSEBUTTONDOWN and event.button == 1):
            self.advance()

    # ------------------------------------------------------------ rendu
    def draw_bg(self, p, now):
        screen = self.game.screen
        t = (now - self.start) / 1000
        if False and p.get('image'):                    # (plus d'image en fond derrière le texte)
            img = _load(p['image'])
            if img is not None:
                # lent zoom avant (effet "documentaire") + voile sombre et rougeâtre
                z = 1.04 + 0.05 * min(1.0, t / 14)
                w, h = int(WIDTH * z), int(WIDTH * z * img.get_height() / img.get_width())
                h = max(h, int(HEIGHT * z))
                key = (p['image'], w // 4)
                big = _IMG_CACHE.get(key)
                if big is None:
                    big = pg.transform.smoothscale(img, (w, h)).convert()
                    big.fill((150, 115, 110), special_flags=pg.BLEND_RGB_MULT)
                    _IMG_CACHE[key] = big
                screen.blit(big, big.get_rect(center=(HALF_WIDTH + int(math.sin(t * 0.3) * 8), HALF_HEIGHT)))
                return
        kind = p.get('bg', 'red')
        if kind == 'space':
            screen.fill((3, 4, 12))
            for x, y, d in self.stars:
                c = int(200 * d)
                screen.fill((c, c, min(255, c + 30)), (x, y, 2 if d > 0.8 else 1, 2 if d > 0.8 else 1))
        elif kind == 'ocean':
            for i in range(0, HEIGHT, 8):
                k = i / HEIGHT
                screen.fill((int(2 + 4 * (1 - k)), int(18 * (1 - k) + 5), int(34 * (1 - k) + 10)), (0, i, WIDTH, 8))
            for b in self.bubbles:
                b[1] -= b[2] * 0.3
                if b[1] < -10:
                    b[1] = HEIGHT + 10
                    b[0] = random.uniform(0, WIDTH)
                pg.draw.circle(screen, (40, 90, 120), (int(b[0] + math.sin(now * 0.002 + b[0]) * 6), int(b[1])),
                               int(b[2]), 1)
        else:                                           # fond sombre animé : braises qui montent, pulsation
            pulse = 0.5 + 0.5 * math.sin(now * 0.0015)
            for i in range(0, HEIGHT, 8):
                k = i / HEIGHT
                screen.fill((int(8 + 26 * k * (0.7 + 0.3 * pulse)), int(2 + 3 * k), int(3 + 2 * k)), (0, i, WIDTH, 8))
            for b in self.bubbles:
                b[1] -= b[2] * 0.25
                if b[1] < -10:
                    b[1] = HEIGHT + 10
                    b[0] = random.uniform(0, WIDTH)
                x = int(b[0] + math.sin(now * 0.0015 + b[0]) * 10)
                c = int(120 + 100 * (b[1] / HEIGHT))
                screen.fill((min(255, c + 60), c // 3, 10), (x, int(b[1]), 2, 2))
        ov = None                                       # (plus d'image superposée derrière le texte)
        if ov:
            img = _load(ov)
            if img is not None:
                hmax = int(HEIGHT * (0.5 if ov.startswith('weapon') else 0.62))
                w = int(img.get_width() * hmax / img.get_height())
                key = (ov, 'ov')
                s = _IMG_CACHE.get(key)
                if s is None:
                    s = pg.transform.smoothscale(img, (w, hmax))
                    _IMG_CACHE[key] = s
                bob = int(math.sin(t * 0.8) * 6)
                screen.blit(s, s.get_rect(center=(HALF_WIDTH, int(HEIGHT * 0.36) + bob)))

    def draw(self):
        if self.finished:
            return
        now = pg.time.get_ticks()
        p = self.page()
        screen = self.game.screen
        if p.get('video'):
            if getattr(self, 'video', None) is None or not self.draw_video(now):
                self.advance_page()             # fin de la cinématique
            return
        self.draw_bg(p, now)
        # bas de l'écran assombri pour le texte
        shade = pg.Surface((WIDTH, 250), pg.SRCALPHA)
        for i in range(250):
            shade.fill((0, 0, 0, min(225, int(i * 1.4))), (0, i, WIDTH, 1))
        screen.blit(shade, (0, HEIGHT - 250))
        top = pg.Surface((WIDTH, 110), pg.SRCALPHA)
        for i in range(110):
            top.fill((0, 0, 0, max(0, 190 - i * 2)), (0, i, WIDTH, 1))
        screen.blit(top, (0, 0))
        screen.blit(self.vignette, (0, 0))
        # titre "glitché" couleur sang
        red = (200, 20, 15)
        title = self.title_font.render(p['title'], True, red)
        jx = random.randint(-2, 2) if random.random() < 0.15 else 0
        ghost = self.title_font.render(p['title'], True, (90, 0, 0))
        screen.blit(ghost, ghost.get_rect(center=(HALF_WIDTH + 3 + jx, 48 + 2)))
        screen.blit(title, title.get_rect(center=(HALF_WIDTH + jx, 48)))
        # texte qui s'écrit, avec un petit clic de machine
        left = self.chars()
        if left > self.typed and left <= self.total() and left % 3 == 0:
            self.typed = left
        y = HEIGHT - 220
        for line in p['lines']:
            shown = line[:max(0, left)]
            left -= len(line)
            if shown:
                col = (255, 210, 120) if p.get('gear') else (225, 215, 210)
                if line.startswith('OBJECTIF'):
                    col = (255, 190, 80)
                if line.startswith('"'):
                    col = (210, 225, 235)
                sh = self.font.render(shown, True, (0, 0, 0))
                screen.blit(sh, sh.get_rect(midleft=(102, y + 2)))
                t = self.font.render(shown, True, col)
                screen.blit(t, t.get_rect(midleft=(100, y)))
            y += 34
        # battements de coeur sur les pages angoissantes
        if p.get('heart') and now > self.next_beat:
            self.next_beat = now + 1000
            self.game.sound.heartbeat.play()
        # grain de film + coupures de lumière
        screen.blit(self.grain[(now // 60) % len(self.grain)], (0, 0))
        if now > self.flicker_until and random.random() < 0.004:
            self.flicker_until = now + random.randint(60, 180)
        if now < self.flicker_until:
            dark = pg.Surface(RES, pg.SRCALPHA)
            dark.fill((0, 0, 0, 170))
            screen.blit(dark, (0, 0))
        if left >= 0 and (now // 500) % 2 == 0:
            more = "ENTREE : continuer" if self.index < len(self.pages) - 1 else "ENTREE : commencer"
            h = self.small.render(more + "      ECHAP : passer", True, (150, 140, 140))
            screen.blit(h, h.get_rect(bottomright=(WIDTH - 20, HEIGHT - 12)))
        net = self.game.net
        if net.connected and net.partner_ready(self.sync_key) and (now // 700) % 2 == 0:
            w = self.small.render(f"{(net.remote_name or 'TON COEQUIPIER').upper()} T'ATTEND  -  ECHAP : passer",
                                  True, (255, 200, 90))
            screen.blit(w, w.get_rect(topright=(WIDTH - 20, 14)))
        dots = "  ".join("o" if i == self.index else "." for i in range(len(self.pages)))
        d = self.small.render(dots, True, (140, 120, 120))
        screen.blit(d, d.get_rect(midbottom=(HALF_WIDTH, HEIGHT - 12)))
