# STARDOOM - FPS raycasting en Python (pygame)

![doom](/sreenshots/0.jpg)

## Lancer le jeu

**Sous Windows (recommandé)** : double-cliquer sur `lancer_windows.bat` (installe les dépendances puis lance le jeu).
Sous WSL, `python main.py` relance automatiquement le jeu avec le Python de Windows s'il est installé (avec pygame et numpy) : la souris y est capturée normalement. Pour forcer le lancement sous WSL : `STARDOOM_WSL=1 python main.py` (visée limitée : la flèche Windows se bloque au bord de l'écran).

Sous Linux / macOS :

```bash
pip install -r requirements.txt
python main.py
```

## Commandes

| Action | Touches |
|---|---|
| Avancer / reculer / pas de côté | Z Q S D (ou W A S D, ou flèches) |
| Courir | Maj |
| Viser | Souris (horizontal + vertical) |
| Tirer | Clic gauche (maintenir = tir continu) |
| Sauter (franchir un rebord, un obstacle, se décoincer) | Espace |
| Interagir (portes, leviers, tunnels, docteur) | E ou F |
| Extincteur (à ramasser) : viser le feu et tirer | 4 puis clic gauche |
| Montre tactique : carte holographique de tous les étages (le jeu continue) | Tab ou M |
| Changer d'arme | Molette, 1 / 2, R |
| Carte tactique | TAB ou M |
| Lampe torche du casque | L |
| Plein écran | F11 |
| Lancer une grenade (en cloche, rebondit) | G |
| Coup de couteau (exécution silencieuse si l'ennemi ne t'a pas vu) | V |
| Monter dans la jeep / en descendre (chapitre 6) | E près de la jeep / E au volant |
| Conduire la jeep | Z accélérer, S freiner / marche arrière, Q D tourner |
| Vue de la jeep : poste de pilotage (rétroviseurs) / extérieure | C |
| Pause (accès aux PARAMETRES) | Échap |

## Menus

Menu principal animé (`menus.py`) : la vidéo de fond est assombrie et teintée de rouge, avec vignette, lignes de balayage, brume qui dérive, braises qui montent et éclairs. Le choix se fait dans une barre holographique sous le logo (soulignement qui s'étire, chevrons, bip à chaque déplacement), avec une description de l'entrée et des astuces qui défilent en bas. L'entrée **COMMANDES** (aussi dans le menu pause et sur l'écran de chargement) présente toutes les touches en 6 panneaux : déplacement, combat, équipement (montre tactique), interactions, jeep, système. La difficulté se choisit sur 3 cartes (Échap pour revenir). Polices embarquées dans `resources/fonts/`.

## Cinématiques et immersion (`cinema.py`)

- **Prologue** au lancement, avant le menu (Échap / Entrée pour passer) : transmission interceptée tapée à l'écran, voix du docteur Trac sur un oscilloscope qui se brouille jusqu'au « SIGNAL PERDU », saut hyperspatial vers la lune rouge qui grossit, puis flash et titre qui s'abat : « UN SEUL SOLDAT A REPONDU. »
- **Introduction de la campagne** réécrite (14 scènes horodatées, de l'arrivée des colons à l'entrée du soldat dans la colonie) : mouvement de caméra lent sur chaque image (zoom et panoramique), fondu enchaîné, bandes cinéma, grain de film, vignette, texte tapé à la machine, et un effet par scène (poussière, lumière chaude, ombre qui s'étend, alarme rouge et stroboscope, contagion verte, flou de course, écran qui grésille, traînées hyperspatiales, poussière d'atterrissage, battements de coeur), avec ses sons.
- Grain et vignette aussi sur les récits entre les chapitres et sur l'écran de victoire.
- Menu **TRESORS** : galerie des 20 trésors de collection (icône, nom, description et lieu ; ceux qui manquent indiquent leur chapitre et leur niveau).

## Multijoueur coopératif (2 joueurs, 2 ordinateurs)

Menu **MULTIJOUEUR** (`net.py`, `menus.py`, `playerskin.py`) :
1. Chacun choisit son **NOM** et sa **COULEUR** (10 teintes : seule l'armure du soldat change, le sang et la peau restent ; aperçu du soldat qui tourne sur lui-même).
2. Le premier clique **HEBERGER UNE PARTIE** : son adresse IP s'affiche en bas.
3. L'autre tape cette adresse dans **IP DE L'HOTE** puis **REJOINDRE LA PARTIE**.
4. Une fois le coéquipier connecté, l'hôte clique **CHOISIR LE CHAPITRE ET LANCER**, puis la difficulté : le coéquipier est emmené automatiquement dans le même chapitre.

En jeu : chacun voit l'autre en temps réel (8 directions, dans sa couleur, éclair et son de ses tirs) avec son nom et sa barre de vie au-dessus de la tête ; l'état du coéquipier s'affiche sous le radar. L'hôte fait autorité sur les monstres : ils sont identiques sur les deux écrans, visent le joueur le plus proche, et les tirs du coéquipier les blessent vraiment. Leviers, herses, portes, missions, objets de mission et passages secrets sont partagés. Un joueur tombé est relevé à côté de son coéquipier (60 PV) sans recharger le niveau ; en coop, le menu pause ne fige pas le jeu. Les trésors de collection restent personnels.

Règles du coopératif :
- **Finir ensemble** : aucun joueur ne peut terminer un niveau (bouton de fin, interrupteur final, rampe du vaisseau, libération du professeur, dernière mission) si son coéquipier n'est pas avec lui (à moins de 5 cases). Quand l'un termine, la fin se déclenche au même moment chez l'autre.
- **Vaisseau (chapitre 3)** : les deux joueurs voient exactement la même scène depuis le cockpit ; l'hôte pilote (esquive), chacun tire avec son propre viseur, dans sa couleur, et voit le viseur de l'autre avec son nom. Les démons abattus par l'un le sont aussi chez l'autre ; c'est l'hôte qui relance le vaisseau s'il est détruit.
- **Jeep (chapitre 6)** : le premier qui monte conduit. Le second qui monte (E près de la jeep : « MONTER EN PASSAGER ») voit la jeep à la 3e personne, tourne la caméra à la souris et tire au viseur, sans conduire ; E pour descendre (il descend aussi tout seul si le conducteur sort).
- **Carte, radar et montre** : le coéquipier y apparaît en flèche de sa couleur avec son nom (sur le radar, un point au bord indique sa direction quand il est loin).

Réseau : port **TCP 50777**. Sur le même réseau local (Wi-Fi / box), l'adresse affichée suffit. À distance, le plus simple est un VPN de jeu (Radmin VPN, ZeroTier, Tailscale) : utiliser l'adresse du VPN ; sinon ouvrir le port 50777 sur la box de l'hôte. Le pare-feu Windows de l'hôte peut demander d'autoriser Python à la première partie. Les deux joueurs doivent avoir la même version du jeu.

## Fin de jeu et nouvelle partie

- Musique de fin (`resources/music/fin.ogg`, composée par `tools/musique.py fin`) : elle commence avec l'épilogue après la mort du Dévoreur et continue sur l'écran de victoire.
- JOUER / NOUVELLE PARTIE efface la dernière sauvegarde et les trésors de collection, après une confirmation (OUI, TOUT EFFACER / NON, ANNULER ; Échap annule).

## Niveaux

Les cartes sont construites dans `map.py` avec un petit constructeur (salles, estrades, escaliers, fosses toxiques).
Chaque image murale (tableau, portraits, cages, cellules) n'apparaît qu'une fois et sur une seule face ;
chaque levier est placé juste à côté de ce qu'il ouvre ou éteint.

1. **Secteur A - Quartiers de la colonie** : bureau du docteur, grand hall à estrade, salle des déchets toxiques, couloir des portraits, galerie des cellules (levier + herse de l'escalier du labo), réserve.
2. **Salle de contrôle** (tunnel) : arène à plateforme centrale, cuves toxiques, porte verrouillée par la carte d'accès, interrupteur final (tous les ennemis doivent être morts).
3. **Sous-sol technique** (porte verte) : salle des pompes traversée par un canal toxique (passerelle), galeries basses, herse de l'escalier du réacteur.
4. **Niveau -2 - Réacteur** : mur de flammes, escalier vers la plateforme du cœur entourée de liquide de refroidissement, levier du cœur qui ouvre la chambre forte (carte d'accès).
5. **Niveau -1 - Laboratoire biologique** (bonus) : 8 cages de spécimens, plateforme d'observation, armurerie (fusil à pompe).
6. **Niveau +1 - Infirmerie** (bonus, escalier au bout du couloir des quartiers) : palier, infirmerie, 4 dortoirs, réserve médicale (levier du dernier dortoir).
7. **Niveau +2 - Observatoire** (bonus, au-dessus de l'infirmerie) : grand dôme et télescope, salle radio, local d'armes.

## Campagne

Sauvegarde automatique à chaque point de passage : **CONTINUER** (menu principal) reprend la partie là où tu l'as laissée, même après avoir fermé le jeu (`sauvegarde.json`).

Le menu **CHAPITRES** donne accès à chaque chapitre et à chaque étage. Pendant la phase de test, tout est déverrouillé (`Game.TEST_ALL_LEVELS = True` dans `main.py` ; à remettre à `False` pour ne débloquer les chapitres qu'au fil de la campagne).

1. **La colonie** : les niveaux ci-dessus. L'interrupteur final de la salle de contrôle ouvre la colonie sur l'extérieur.
2. **La fuite** (niveau 10, surface de la planète) : ciel rouge, falaises, champ de cratères. Les monstres arrivent sans cesse (vagues hors de vue) : il faut activer la tour de contrôle (au nord) pour ouvrir la barrière du spatioport, puis monter à bord du vaisseau (`[E]` sur la rampe).
3. **L'évasion** (`ship.py`) : pilotage en vue cockpit. Souris = viser, clic gauche = canons laser, ZQSD / flèches = esquiver. Démons volants et démon cuirassé dans l'atmosphère, poursuivants dans l'espace, saut hyperespace, arrivée au système Kepler.
   Briefing à la station orbitale : nouveaux ordres et nouvel équipement (**fusil à plasma**, touche 3, tir continu ; armure MK-V).
4. **Thalassa** (niveaux 20, 21, 22 reliés par de vrais escaliers) : base sous-marine aux toits arrondis, verrières au toit donnant sur les profondeurs de l'océan, hublots, fissures qui fuient, moisissures, décombres qui barrent le passage et câbles électriques arrachés qui électrocutent. Sous la base, **le Nid** (niveau -3) : un cauchemar de chair dans le noir quasi total (la lampe s'allume d'elle-même), cocons, charniers, mares de sang, murmures. Il faut éliminer **tout** ce qui vit dans la base et le Nid, puis arracher le cocon du Professeur Okafor.

5. **La contre-attaque** (niveaux 30, 31, 32, avec liste de missions à cocher affichée en haut à gauche) :
   - **Station Kepler en perdition** : coque percée, zones sans air (jauge d'OXYGENE, bornes O2 vertes), 3 générateurs à relancer, 2 brèches à colmater en maintenant E, passerelle sous un dôme vitré ouvert sur l'espace.
   - **Hadès, mine de glace** : blizzard, le froid tue (jauge de TEMPERATURE, se réchauffer près des braseros et dans les refuges), 3 mineurs à libérer, 4 cellules d'énergie à récupérer, ascenseur du puits à redémarrer.
   - **Le vaisseau inconnu** : intérieur biomécanique, charges à poser sur 3 coeurs (le dernier gardé par LE GARDIEN), puis évacuation sous compte à rebours, alarme et vagues de monstres jusqu'aux capsules de sauvetage.

6. **Les dunes de sel** (niveau 60) : un désert immense (128 x 104 cases) de dunes, sans aucun obstacle, balayé de tempêtes de sable. Les seuls murs sont trois **grandes centrales électriques** (ALPHA à l'ouest, BETA à l'est, GAMMA au sud) : hall, vestiaires, atelier, grand couloir, salle des turbines et, à l'étage, salle de contrôle et bureau, reliés par un escalier ET un monte-charge (cabine grillagée). Dans chaque salle de contrôle, un sectionneur rallume les **7 générateurs** de la salle des turbines : les tubes se remplissent puis des anneaux de lumière bleue et des bulles y montent sans fin, et la salle s'éclaire en bleu. À l'intérieur : plus de vent ni de sable, pénombre. 4 terriers à sceller (maintenir E). Une fois ALPHA et BETA rallumées, la grille de GAMMA s'ouvre : il faut y relancer le réacteur.
   **Jeep** (`vehicle.py`, images `resources/sprites/jeep/`) : vue du poste de pilotage par défaut (le volant braque avec les mains, vitesse sur l'écran de l'autoradio, l'habitacle tressaute sur les dunes) ; les **deux rétroviseurs** montrent l'arrière en temps réel (dunes qui défilent, bâtiments, monstres qui te poursuivent, sable soulevé par les roues). Touche C : vue extérieure, où l'on voit les roues tourner et la caisse monter et descendre sur ses suspensions. Foncer dans un monstre l'écrase.
7. **Le Léviathan** (niveau 70) : l'épave flotte dans le vide. Quatre modules isolés (sas, pont de navigation, soute, infirmerie) : pour aller de l'un à l'autre, on sort par un sas et on marche sur la coque et les passerelles, **sans aucun mur autour**, sous les étoiles et devant la planète (le vide spatial est infranchissable). Bornes O2 détaillées le long du chemin, 3 brèches à colmater au soudeur, noyau de navigation sur le pont, passerelle d'observation surélevée. L'infirmerie et la navette se rejoignent par l'ascenseur à cabine du sas ; un levier près de la navette lève sa herse.
8. **L'asile Kronos** (niveaux 80 et 81, reliés par un vrai escalier) : asile plongé dans le noir, carrelage taché de sang, cellules capitonnées, lits de contention, galerie des gardiens au-dessus de la salle de soins. Levier de la grille de l'escalier, puis à l'étage des damnés (chapelle et bureau du directeur encore un demi-étage plus haut : escalier de service ou ascenseur) : 3 fragments du sceau à retrouver et une charge à poser sur l'autel.
9. **La ruche** (niveau 90) : galeries de chair, terrasses et surplomb de la reine, **oeufs** (`resources/sprites/oeuf/`) qui palpitent ; quand on s'approche, certains éclosent : la coquille se fend, la glaire gicle et une créature en sort. 6 nids à sceller puis purger la ruche (plus aucun monstre vivant).
10. **L'antre du Dévoreur** (niveau 100) : le boss final, dans une arène bordée de deux balcons d'os (escaliers) où l'on échappe à son piétinement. Un colosse de près de trois fois la taille d'un démon, barre de vie à l'écran, salves de boules de feu en éventail, piétinement qui fait trembler le sol, renforts appelés à 75 / 50 / 25 % de vie, puis **rage** (il rougit et tire en salves de 7) sous 40 %. Sa mort mène à l'épilogue et à l'écran de VICTOIRE.

Ascenseurs (désert, Léviathan, asile) : la même cabine que le puits de Hadès (parois grillagées où le puits défile, plafond grillagé, cadran d'étage à aiguille, portes qui se referment, secousses et grincements). On entre dans la cabine, E sur le panneau à boutons (à côté de la porte) ou sur le cadran : elle descend (ou monte), puis la porte s'ouvre à l'autre étage (`LevelBuilder.cabin` et `elevators` dans la configuration d'un niveau).

Décors : bornes O2 (3 bouteilles, robinets de laiton, manomètre, écran de niveau, voyant ; le gaz fuse pendant la recharge), terminaux à écran animé, faisceaux de tuyaux avec vanne et manomètre, caisses de fret.

Fin de niveau (chapitres 5 à 10) : une fois les objectifs accomplis, il faut actionner le gros bouton mural de fin de niveau (marqueur BOUTON), comme au premier chapitre.

Sas de décompression (Léviathan) : avant chaque sortie dans l'espace, une petite pièce avec le panneau « SAS - SORTIE DANS L'ESPACE ». La porte se referme, gyrophare rouge et alarme, la pression chute (jauge), la brume est aspirée, puis la lumière passe au vert et la porte s'ouvre sur le vide (et l'inverse en rentrant : repressurisation). Dehors : étoiles filantes, débris en apesanteur, étincelles de la coque.

Nids : butte de chair veinée qui palpite, double rangée de crocs, gorge qui luit, bave, tentacules à ventouses, spores. Scellé, le nid explose en chapelet (braises, chair projetée, flash) et reste un cratère carbonisé qui fume et rougeoie.

Plus de lampes ni de candélabres à flamme : les lumières éclairent sans objet visible. Les ennemis et objets situés sous le rebord d'un étage, derrière une plateforme ou une dune sont réellement cachés (chaque sprite est découpé selon le relief). Tous les toits des bâtiments sont dessinés, même vus de dehors par une porte. Décors au sol semés dans tous les niveaux selon le lieu (grilles, flaques d'huile, câbles, papiers, verre brisé, plaques de coque, cailloux, os, glaire, givre...). Plancher d'étage en tôle larmée rivetée. Le chapitre 9 commence par la cinématique `resources/videos/oeuf.mp4`. Pas d'ascenseur là où il y a un escalier ; dans les cabines, le panneau à boutons et le cadran ne sont visibles que de l'intérieur.

Les étages et plateformes surélevés sont texturés et éclairés comme le sol (plus de couleur unie). Le chapitre 6 commence par la cinématique `resources/videos/desert.mp4` (son : `resources/sound/arrivee_desert.ogg`).

Leviers : sectionneurs haute tension (armoire rivetée, grosse poignée en T, contacts de cuivre, voltmètre, voyants) ; poignée levée et arc bleu une fois actionnés.

Les récits entre les chapitres s'affichent désormais sur un fond sombre de braises (plus d'image derrière le texte).

Cachettes secrètes : dans chaque niveau, une paroi qui « sonne creux » (joints de panneau, éraflures, trace de main) s'ouvre avec E et cache un trésor de collection (20 au total : plaque d'identité, journal du Dr Trac, fossile extraterrestre, montre à gousset...). La collection est gardée d'une partie à l'autre et affichée dans le menu pause.

Ambiance sonore : de temps en temps, des hurlements de monstres et des bruits de monstres qui dévorent résonnent au loin, avec écho et réverbération (volume AMBIANCE). Base sous-marine : grincements de coque, gouttes, fuites d'eau. Le Nid : murmures.

Musiques : le premier niveau garde `resources/sound/theme.mp3`. Chaque autre niveau a sa propre musique sombre, qui évoque son lieu (`resources/music/*.ogg` : ostinato d'alarme pour la salle de contrôle, tuyaux et gouttes au sous-sol, rythme de machine au réacteur, boîte à musique désaccordée à l'infirmerie, sonar et baleines à Thalassa, coeur et murmures dans le Nid, carillons de glace à Hadès, percussions rituelles dans le vaisseau inconnu, gamme orientale et vent dans le désert, nappes glaciales et signaux radio fantômes dans l'épave, piano désaccordé et comptine dans l'asile, battement organique et bourdonnement dans la ruche, choeur massif et percussions de guerre contre le Dévoreur...). Elles sont composées par `tools/musique.py` (`python tools/musique.py` pour les régénérer, `python tools/musique.py nid` pour une seule) et changent en direct, même en prenant un escalier.

Fusil à plasma : arme énergétique dessinée (bobines d'induction, émetteur, cellule d'énergie), éclair bleu à arcs électriques, traçant jusqu'au viseur, impacts bleus, ronronnement au repos et **surchauffe** (jauge CHALEUR : les bobines passent du cyan à l'orange puis au rouge ; à 100 %, l'arme se bloque et purge sa vapeur ~2 s).

Images : `resources/sprites/vaisseau/` (le vaisseau vu de face, de dos, de chaque flanc, porte ouverte), `resources/sprites/cockpit/`, `resources/sprites/planetes/`, `resources/textures/hublot.png`. Les récits entre chapitres utilisent aussi les images de `resources/scenario/`. Cinématique de l'arrivée sur la planète océanique : `resources/videos/arrivee_thalassa.mp4` (bande-son générée : `resources/sound/arrivee_thalassa.ogg`, voir `procedural.thalassa_arrival_track`), jouée pendant le briefing du chapitre 4 (passée automatiquement si OpenCV n'est pas installé).

Un point de passage est enregistré à chaque changement de niveau.

## Nouveautés

- Moteur à hauteurs : escaliers à gravir, estrades, fosses de liquide toxique (dégâts + ralentissement), plafonds hauts.
- Vrais escaliers entre étages (cellules ↔ laboratoire, sous-sol ↔ réacteur) : on les descend et on les monte à pied, sans écran de chargement. La cage d'escalier en L existe à l'identique dans les deux niveaux (`LevelBuilder.stairwell` dans `map.py`) ; à mi-hauteur, le jeu bascule d'un niveau à l'autre en gardant position, regard et élan. Tous les niveaux sont préparés pendant l'écran de consignes pour éviter tout à-coup.
- Séquence d'ouverture : le soldat enfile son casque, la visière démarre et l'interface holographique apparaît.
- Barils explosifs, gore (giclées, flaques, démembrement, sang sur les murs, corps pendus), décors placés à la main.
- Soldat d'élite, armure, séries de frags, étincelles sur les murs.
- Visée précise : le tir touche là où est le viseur (hauteur comprise) ; on peut déchiqueter les cadavres.
- Visière du casque : sang qui coule après un frag au corps à corps, fissures quand la santé est basse, indicateur de direction des tirs reçus.
- Lampe torche (cône lumineux), bruits de pas, monstres blessés qui laissent une traînée de sang.
- Munitions récupérées en fouillant les corps des monstres (passer dessus) ; corps à fouiller en jaune sur le radar.
- Tirs en pleine tête (dégâts x2,2, la tête explose), fusil à pompe à bout portant qui déchiquette.
- Marqueur d'objectif holographique (distance, flèche hors champ, repère sur la boussole) ; portes qui restent ouvertes.
- Sols et plafonds texturés en perspective, éclairés par les lampes, les feux et la lampe torche.
- Menu PARAMETRES (menu principal ou pause), sauvegardé dans `options.json` :
  - AUDIO : volume général, musique, effets, ambiance, battements de coeur.
  - CONTROLES : sensibilité souris (horizontale / verticale), axe Y inversé, mode souris, course maintenir / basculer.
  - VIDEO : plein écran, qualité (AUTO / HAUTE / RAPIDE), luminosité, champ de vision (au prochain lancement), limite FPS, compteur FPS.
  - CONFORT : tremblements d'écran, balancement de la marche, viseur et sa couleur, sang sur la visière, passer l'intro.
- QUALITE : RAPIDE désactive les sols texturés sur les PC modestes.
- Souris en mode relatif (standard des FPS) avec bascule automatique en mode « recentrage » si la machine ne le gère pas (réglable dans PARAMETRES).

## Structure du code

| Fichier | Rôle |
|---|---|
| `main.py` | boucle de jeu, menus, transitions, points de passage |
| `map.py` | cartes et configuration des niveaux (leviers, herses, feux, lumières, objets) |
| `raycasting.py` | lancer de rayons vectorisé (numpy) + éclairage / brouillard |
| `object_renderer.py` | fond, effets, HUD, radar, carte, dialogue |
| `procedural.py` | textures (levier, herse, roche, coque, base sous-marine), feu animé, médikit, sons générés (ambiance lointaine, plasma, laser, réacteurs) |
| `campaign.py` | chapitres, écrans de récit, briefing |
| `ship.py` | chapitre 3 : pilotage du vaisseau |
| `vehicle.py` | chapitre 6 : jeep pilotable (physique, suspensions, caméra, tableau de bord) |
| `tools/musique.py` | compositeur des musiques de niveaux (outil de développement) |
| `missions.py` | missions des niveaux (liste d'objectifs) et dangers : oxygène, froid, compte à rebours |
| `options.py` | menu PARAMETRES et sauvegarde des réglages |
| `npc.py` / `object_handler.py` | IA des monstres, placement, butin |
| `player.py` / `weapon.py` | contrôles, tir, interactions, arme |

Réglage performance : `SCALE` dans `settings.py` (2 = net, 3 = plus rapide).
