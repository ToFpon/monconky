# Monconky — notes de travail

Gestionnaire de Conky GTK4 / libadwaita en Python, famille d'Odysseus. Idée de Tof : « ton humeur change, ton Conky en 2 clics
aussi » ; pas un bouton pour éditer du code.

## Règles

- Répondre à Tof en français, tutoiement, avis francs. Commits en français. Cible : Zorin OS 18.1 (GTK 4.14, libadwaita 1.5),
  Conky 1.19, X11 seulement.
- **Les fichiers de l'utilisateur ne sont jamais modifiés** : tout se fait sur des copies (~/.local/share/monconky/habits).
- **Dépôt PUBLIC** : rien des Conky de Tof (clés météo, position, captures, fond d'écran). Exemples et captures : les nôtres.
- On ne lance jamais un Conky inconnu : seulement ceux qui tournent déjà (l'aperçu en lance une copie).
- `python3.12` dans le bac à sable (le `python3` n'a pas `gi`).

## Architecture

- `skin.py` (pur) : `Zone` = ce qu'il y a derrière un Conky ; `hues` = teintes du fond ; `Mood.accents` ; `swap` remplace les
  couleurs d'un .conf ou .lua sans toucher au reste ; `Dress` = le rôle de chaque couleur (écriture, rail, accent, alerte).
  Rouge, orange, jaune = alertes, jamais pour une jauge ; exception, un thème tout orange (`Dress.main`).
- `conkys.py` : `running` lit /proc ; `write_copy` ajoute les réglages à la FIN du .conf (c'est du Lua, le dernier gagne) ;
  `apply` : l'original est relancé si la copie ne tient pas. `origine.json` dit de quel Conky un habit est la copie.
  Le numéro du Conky se cherche après coup (`_pid_of`) : « background = true » en change.
- `preview.py` : un Xvfb à la taille de l'écran, le fond posé dessus par libX11, les Conky dedans, l'image lue dans son fichier
  (-fbdir). Un dossier qui contient « essai » est un aperçu, jamais pris pour un Conky du bureau ; verrou `flock` = encore vivant.
  PIÈGE : PR_SET_PDEATHSIG se déclenche à la fin du FIL qui a lancé le programme → un seul fil d'aperçu, aussi long que la fenêtre.
- `checks.py` : ce qui cloche avec la machine ; un VPN coupé (tun0) n'est pas une erreur.

## Tests

`python3.12 -m unittest discover -s tests` (vrais Conky ; il faut conky-all et xvfb).
Pour la fenêtre : MONCONKY_FOND (image) et MONCONKY_ECRAN (1920x1200) remplacent le fond de GNOME et la taille de l'écran.

## Idées validées, pas faites

Placer à la souris, régler un anneau en cliquant dessus, historique, export sans clés ni position, habit gardé au démarrage.

## Atelier graphique

Tof a demandé un éditeur en complément des humeurs. Le bouton Atelier et `bin/monconky-atelier [fichier]` ouvrent une fenêtre indépendante. Cible GTK 4.14, libadwaita 1.5, X11, Conky 1.19. Ajouter `python3-gi-cairo` aux dépendances.

- `atelier/document.py` décrit les projets, les modèles et l’historique. `canvas.py`, `inspector.py` et `window.py` portent les interactions. Garder les dessins de `render.py` et `dessin.lua` cohérents.
- `rings.py` lit les tables littérales `system_rings` sans exécution. Le numéro de ligne logique `slot` sert à retrouver les emplacements des valeurs dans le texte original. Les fonctions et les champs inconnus restent dans la copie. Si le format est calculé ou ambigu, conserver la source. Ne jamais mettre de Lua personnel dans les tests ou les captures.
- `storage.py` écrit un projet JSON et exporte dans un dossier privé neuf. `safe_preview` réserve l’essai aux objets et expressions autorisés. `rehearsal` retire entièrement les sources liées pour l’essai. Xvfb isole l’affichage uniquement. Ne jamais lui confier de code inconnu.
- Les tracés libres sont des points normalisés et un lissage facultatif. En mode natif, les décors deviennent un PNG. Conky 1.19 accepte `swapbar` et ignore `swapgraph`.
- `motion.py` mesure les distances sur le tracé Cairo. `effets.lua` utilise le même contour à l’export. Garder les six réactions synchronisées. `document.upgrade` complète les anciens calques avec une réaction inactive.
- `scenes.py` décrit les modèles en calques ordinaires. La simulation reste dans la fenêtre. `patterns.py` conserve les motifs personnels sans les scripts importés, mais leurs images et expressions peuvent être privées.
- Tests avec `/usr/bin/python3 -m unittest discover -s tests -v`. L’essai réel de l’atelier utilise exclusivement des dessins synthétiques. Parcours manuels dans `docs/atelier.md`.
