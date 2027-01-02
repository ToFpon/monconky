# L’atelier de Monconky

Lance `./bin/monconky-atelier`. **Pulsar** s’ouvre avec des valeurs d’exemple. Clique sur ▶ sous le dessin. Les traits autour de l’heure montrent l’historique du processeur. Dans **Modèles**, essaie aussi les pétales de **Dahlia** et le paysage de **Lagune**. Les trois dessins se démontent calque par calque.

![Simulation des trois modèles](mouvement.webp)

## Transformer un dessin en indicateur

1. Choisis **Modèles → Surface vierge** et garde le rendu **Lua · Cairo**. Avec **Tracé libre**, dessine quelques sommets de montagne. Termine par un clic droit pour garder la ligne ouverte.
2. À droite, sous **Réaction aux données**, choisis **Tracé lumineux**, puis **Processeur**. Garde 0 et 100 comme limites. Déplace le curseur **Simuler** sous le dessin. À 50 %, la lumière a parcouru la moitié de la longueur réelle du tracé.
3. Essaie **Historique** sur la même ligne. Pour en faire une fleur, dessine plutôt un pétale, ferme-le avec **Entrée**, puis choisis **Rosace**. Règle le nombre de pétales, leur largeur et leur inclinaison.

Les tuiles de gauche donnent des exemples prêts à déposer. Le panneau de droite permet de changer de réaction en conservant la forme.

| Tuile | Réaction | Rôle de la mesure |
|---|---|---|
| Sillage | Tracé lumineux | Allonge le trait le long du contour |
| Satellite | Satellite | Place un point lumineux sur le parcours |
| Segments | Graduations | Allume les traits un à un |
| Onde | Historique | Ajoute un relevé à la suite des précédents |
| Marée | Niveau liquide | Remplit la silhouette à hauteur de la valeur |
| Rosace | Rosace | Ouvre les pétales dessinés autour du centre |

Le curseur agit sur tous les objets liés à la même donnée. La flèche de retour à droite rétablit les mesures normales. Le projet et l’export ne mémorisent aucune valeur simulée. Dans Conky, l’animation suit l’intervalle choisi dans **Surface** et l’historique se remplit à chaque relevé. La démonstration ci-dessus est accélérée.

## Constituer sa bibliothèque

Sélectionne par exemple l’horloge et un anneau avec **Maj + clic**. Dans **Motifs**, clique sur **Garder la sélection**, choisis un nom et enregistre. Dépose le motif dans un autre dessin. Chaque calque reste modifiable séparément.

Les motifs sont de petits projets conservés dans le dossier de données de Monconky, normalement `~/.local/share/monconky/motifs`. Le bouton dossier de l’onglet **Motifs** l’ouvre. Les images et expressions sont conservées. Les scripts Lua importés restent dans le projet d’origine.

## Composer sa première jauge

1. **Modèles → Surface vierge**. Règle la largeur à 260 et la hauteur à 160. Chaque unité du dessin correspond à un pixel de la configuration.
2. Glisse **Jauge** à gauche. Dans le panneau de droite, règle X sur 70, Y sur 80, le rayon sur 46 et l’épaisseur sur 8. Les angles des jauges partent du haut. Essaie −140° et 140° pour ménager une ouverture en bas.
3. Choisis **Processeur** et inscris CPU en libellé. Les seuils de la jauge s’expriment dans l’unité de la donnée. Pour une donnée autre qu’un pourcentage, adapte aussi le maximum et l’unité affichée.
4. Appuie sur **Ctrl+D**. Déplace la copie à droite, mets X à 190 et Y à 80, choisis **Mémoire vive** et inscris RAM. Un clic sur **Direct** permet de vérifier les valeurs disponibles sur la machine. Les valeurs de Conky peuvent différer de l’estimation de l’atelier.
5. Ouvre **Sources** pour voir le code. Dans un dessin composé exclusivement de jauges, le fichier Lua généré contient une table `system_rings` que l’atelier sait rouvrir seule. Garde aussi le projet pour conserver les noms de calques, les objets masqués, les verrous et les réglages de la surface.

**Anneau** est l’indicateur simple, **Jauge** inclut la valeur, le libellé, les couleurs à plusieurs seuils et les extrémités arrondies. Les modules comme **Ressources** déposent plusieurs calques sélectionnés ensemble. Les données de chaque calque restent indépendantes.

Un texte peut mélanger contenu fixe et variables, par exemple `Mémoire  ${mem} / ${memmax}`. Pour les indicateurs, utilise une valeur numérique telle que `${cpu cpu1}`. Les noms des interfaces réseau et des batteries dépendent de la machine. Le menu propose les périphériques repérés localement. Adapte les exemples qui mentionnent `eth0` ou `BAT0`.

## Dessiner à la souris

- **Tracé libre** accepte les clics successifs et le dessin à main levée. **Entrée** ou un clic sur le premier point ferme la forme. Un clic droit termine une ligne ouverte. **Retour arrière** retire un point, **Échap** abandonne le tracé.
- Dans ses propriétés, active **Lisser les courbes** pour arrondir les passages par les sommets. **Modifier les sommets** permet de déplacer les points verts. Les poignées blanches règlent le rectangle d’ensemble.
- Dépose directement une image PNG sur la surface. Elle sera intégrée au projet. La taille maximale d’une image est de 12 Mio et 16 mégapixels. Un projet contient jusqu’à 512 calques et pèse au maximum 24 Mio.
- Dans **Surface**, les palettes recolorent les calques déverrouillés. Les couleurs de seuil restent distinctes.

| Geste | Effet |
|---|---|
| Maj + clic ou rectangle depuis le vide | Sélectionner plusieurs objets, puis aligner ou espacer |
| Maj pendant le redimensionnement | Conserver les proportions |
| Alt pendant le déplacement | Ignorer les repères |
| Molette, bouton du milieu, touche 0 | Zoomer, déplacer la vue, recadrer |
| Flèches, Maj + flèches | Déplacer de 1 ou 10 pixels |
| Page haut / Page bas | Avancer ou reculer les calques sélectionnés |
| Ctrl+A, C, X, V, D | Tout sélectionner, copier, couper, coller, dupliquer dans l’atelier |
| Ctrl+Z, Ctrl+Maj+Z | Annuler, rétablir |
| Ctrl+N, Ctrl+O | Choisir un modèle, ouvrir un fichier |
| Ctrl+S, Ctrl+Maj+S, Ctrl+E | Enregistrer, enregistrer sous, exporter |

## Reprendre un Conky

Ouvre ou dépose un `.monconky`, un fichier de configuration Conky 1.10+ ou un `.lua` sur la surface. La commande accepte aussi un chemin en argument. L’ouverture lit le texte sans l’exécuter.

**Jauges liées.** Une table littérale `system_rings` compatible devient un ensemble de jauges modifiables. L’atelier reconnaît notamment le centre, le rayon, l’épaisseur, les angles, les couleurs, les opacités, les seuils et le couple `name` / `arg`. Modifie une valeur puis ouvre **Sources** et choisis le script dans la liste pour contrôler la modification. Les fonctions restent dans le Lua exporté. Elles peuvent imposer leur propre police, leurs couleurs ou leurs effets. Masquer une jauge la retire de la table exportée, tout en la gardant dans le projet. Si tu ajoutes d’autres formes, le moteur de l’atelier utilise le second emplacement de dessin disponible dans la configuration. Les jauges liées restent dessinées ensemble.

**Surface → Détacher les jauges** garde les calques et les expressions tout en remplaçant le programme importé par celui de l’atelier. Utilise cette option pour repartir du dessin et changer aussi la typographie ou l’unité. Ctrl+Z restaure le lien.

**Autres configurations.** Dans **Sources**, tu peux modifier la copie de la configuration et les scripts voisins indiqués par un `lua_load` littéral simple. Seuls les fichiers Lua ordinaires situés à côté du fichier ouvert sont incorporés automatiquement. Pour un Lua seul, l’atelier propose comme point d’entrée la première fonction `conky_…` détectée. Vérifie le nom dans la configuration.

- **Garder la source** conserve le code et permet d’ajouter des calques. Le canevas ne dessine que les objets compris par l’atelier.
- **Récupérer les objets** propose une conversion approximative de lignes de texte, de polices, couleurs, décalages, barres, courbes et de certaines tables d’anneaux. Elle demande confirmation avant de retirer la source du projet. Les conditions, boucles et autres calculs Lua ne sont pas convertis. Ctrl+Z restaure la source.
- Essaie les deux exemples du dépôt dans `exemples/heure` et `exemples/anneaux`.

## Essai et export

Le rendu **Lua · Cairo** permet les formes et les données dynamiques. **Natif · sans script** regroupe les décors fixes sous les textes et les indicateurs dans un fond PNG. Les textes, barres et courbes compatibles sont confiés à Conky, qui contrôle leur typographie et leur style. Les positions peuvent varier légèrement. Les six réactions, les jauges circulaires et le cadran demandent Lua. La barre d’état signale les calques incompatibles avant l’export.

**Essayer** utilise Conky et Xvfb avec le moteur fourni et les variables autorisées. Les jauges liées sont reconstituées sans exécuter le programme importé. Un tiret remplace une expression de jauge non prise en charge. Pour les autres sources importées ou expressions libres non reconnues, l’essai automatique est indisponible.

**Exporter** crée un nouveau dossier contenant `projet.monconky`, `conky.conf` et les ressources nécessaires au dessin. Pour le retrouver avec tous ses calques, rouvre le projet. Les chemins externes, polices, services et commandes d’un script importé restent à ta charge. Vérifie le code avant tout lancement manuel. Depuis le dossier exporté, utilise `conky -c ./conky.conf`. L’atelier ne change ni les Conky en cours ni le démarrage de ta session.

**Avant de partager** un projet, vérifie les expressions, les chemins et les sources incorporées. Ils peuvent contenir des données personnelles, y compris dans un calque masqué.
